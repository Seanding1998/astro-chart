"""运行时**产物完整性闸门**（⑧ 交付前自检）。

## 为什么要有它

`tests/test_output_stability.py` 那套逐字节基线是 **test-time** 的：它保证「输出没变」，
但不保证「输出是完整的」。于是在交付前存在一个真空——**空报告、截断报告、占位文本、
降级没留痕**，全都能一路走到用户手里。所以在运行时加一道闸门：
产物写完先自己查一遍结构与留痕，再决定交不交。

## 设计原则

只做**结构性**检查，不做语义判断：宁可漏报，也不误报。因为误报的代价是「正常产物被
判不通过」——`forecast.py` / `chart.py` 写完产物就调它，误报会让正常产物被判成不合格、交不出去。

检查四类：

1. **文件齐全**：该有的产物都在，且非空
2. **结构完整**：报告的必备小节都在、每月小节约有内容（防截断）
3. **无占位文本**：`None` / `nan` / `待补充` / `TODO` 之类不许出现
4. **留痕自洽**：`degraded` 必须在三处同真同假（报告抬头 / `_params.json` /
   `_provenance.json`）；`_provenance.json` 的必需键必须闭合
"""
from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

__all__ = ["Report", "check_products", "render", "PLACEHOLDERS"]

# 占位文本黑名单。刻意保守：只放「一定不该出现在成品里」的串。
# v1.6.0（C6 / P1-6）：改成**词边界正则**——v1.5.0 用裸子串 `"nan"`，
# 于是 `--name tainan` / `Anand` / `Fernando` 这类合法名字被判不合格
# （「宁可漏报也不误报」原则在占位串这一条上被破）。
PLACEHOLDERS = ("None", "nan", "NaN", "待补充", "占位符", "TODO", "TODO:", "PLACEHOLDER")
#: 实际用于扫描的正则（词边界；中文串按原样子串）。
#: 注意：**不要**退回成裸中缀 `占位`——闸门自己的说明文字里就有「无占位文本」，
#: 那会把正常产物判成不合格（正是 C6 要修的那类误报）。
PLACEHOLDER_PATTERNS = (
    r"\bNone\b", r"\bnan\b", r"\bNaN\b", r"\bTODO\b:?", r"\bPLACEHOLDER\b",
    r"待补充", r"占位符",
)
#: 扫描 JSON 时**跳过**的键：这些是机器写的校验信息，本身就会描述占位串，
#: 扫它等于自己举报自己（v1.5.0 没这个问题，因为没有这类字段）。
PLACEHOLDER_SKIP_KEYS = ("validation",)

# 完整报告里必须出现的本命段小节
NATAL_SECTIONS = ("【行星与虚点】", "【宫位 / 四轴】", "【本命相位】")
TRANSIT_HEADER = "逐 月 天 象"
DEGRADE_MARK = "数据降级"

# v1.2.0 新增的「古典技法」段（缺一段即产物不合格）。
# 两个入口的标题风格不同：forecast 用【】包裹，chart 用纯文本。
CLASSICAL_SECTIONS_FORECAST = (
    "【宫主星与接纳互容（古典技法）】",
    "【古典判定（得宗派·生命主·气质）】",
    "【古典判定（围攻·传光·东西方与速度·月亮空亡）】",
    "【应期节点（主星限·月限·法达·太阳弧·ZR·主限）】",
    "【留与逆行段（行运）】",
    "【三限（tertiary progression）】",
    "【太阳返照盘（逐年）】",
    "【月亮返照盘（逐月）】",
    "【断语模板索引（模板全文见 references/09）】",
)
CLASSICAL_SECTIONS_CHART = (
    "宫主星与接纳互容（古典技法）",
    "古典判定（得宗派·生命主·气质）",
    "古典判定（围攻·传光·东西方与速度·月亮空亡）",
    "断语模板索引（模板全文见 references/09）",
)
#: 古典技法段必须印出的口径声明（口径不许藏在代码里）
#: v1.12.0 追加：五生命点计分、sect 三层次（hayz）、气质取点、围攻判据、传光前提、空亡定义
CLASSICAL_METHOD_MARKS = ("古典庙主", "埃及界", "Lilly 互容计分", "存在", "生效",
                          "五生命点", "hayz", "气质", "围攻", "传光", "月亮空亡")
#: 只有流年产物才有的口径声明（本命盘不产月返，故不能进上面那个共用元组）
FORECAST_METHOD_MARKS = ("月返", "27.3 天", "转逆", "转顺", "三限", "朔望月", "紧容许度")

# ── v1.3.0 分层交付（00-目录 / 分步 md / JSON / HTML）───────────────────
# 清单与键名的**单一权威在 `lib/layers.py`**（渲染层与闸门共用一份，避免两处漂移）。
from lib.layers import (  # noqa: E402
    APPENDIX_FILE,
    DATA_FILE,
    DATA_REQUIRED,
    DATA_SCHEMA,
    HTML_FILE,
    LAYERED_BLOCK_KEYS,
    LAYERED_COMMON,
    LAYERED_STEPS_BY_KIND,
    TOC_FILE,
)
# v1.6.0：报告 schema 数据（`报告数据.json`）是 `report.html` 的唯一输入，
# 因此它必须与其它分层产物同等对待——缺它/坏它就是交付不完整。
from lib.report_render import (  # noqa: E402
    REPORT_FILE,
    REPORT_SCHEMA,
    html_review_errors,
    review_source_errors,
    stale_steps,
    validate as validate_report,
)


def _toc_rows(text: str) -> set[str]:
    """取出 `00-目录.md` **文件清单表**里第一列登记的文件名。

    为什么不用「整文件子串匹配」：终审实测——只把表里 `07` 那行删掉、保留阅读顺序里对它
    的提及，子串匹配照样通过（假阴性）。所以必须**按表格行**解析。
    """
    rows: set[str] = set()
    for ln in text.splitlines():
        s = ln.strip()
        if not s.startswith("|"):
            continue
        first = s.strip("|").split("|")[0].strip()
        if first.startswith("`") and first.endswith("`"):
            rows.add(first.strip("`"))
    return rows


def _output_block(text: str) -> str:
    """取出 `【本节·输出】` 所在的**围栏代码块**内容（只查块内，不查全文）。"""
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        if ln.strip().startswith("```"):
            for j in range(i + 1, len(lines)):
                if lines[j].strip().startswith("```"):
                    block = "\n".join(lines[i + 1:j])
                    if "【本节·输出】" in block:
                        return block
                    break
    # 没有围栏时退回：从标题到下一个二级标题
    idx = text.find("【本节·输出】")
    if idx < 0:
        return ""
    return text[idx:text.find("\n## ", idx) if text.find("\n## ", idx) > 0 else len(text)]


def _check_layered(d: Path, rep: Report, kind: str) -> None:
    """分层交付的机器判据：文件齐全 / 目录表↔磁盘双向一致 / **块内**四键 / JSON / HTML。"""
    from lib.layers import (AGENT_TODO_MARK, DATA_SCHEMA, LAYERED_BLOCK_KEYS,
                            LAYERED_COMMON, step_filename, step_keys)

    keys = step_keys(kind)
    want = [step_filename(k, kind) for k in keys]
    for f in list(LAYERED_COMMON) + [REPORT_FILE] + want:
        p = d / f
        if not p.is_file():
            rep.bad(f"缺分层产物: {f}")
        elif p.stat().st_size == 0:
            rep.bad(f"空分层产物: {f}")
    rep.facts["分层分步数"] = len([f for f in want if (d / f).is_file()])

    toc = d / TOC_FILE
    if toc.is_file():
        text = _read(toc)
        rows = _toc_rows(text)
        for f in want + [APPENDIX_FILE, DATA_FILE, HTML_FILE, REPORT_FILE]:
            if f not in rows:
                rep.bad(f"{TOC_FILE} 的文件清单表**没有登记** {f}")
        for name in rows:
            if name.endswith(".md") and not (d / name).is_file():
                rep.bad(f"{TOC_FILE} 登记了不存在的文件: {name}")
        # v1.8.4：反向也要查——磁盘上的**每个**产物都要在目录里登记（漏登记是结构问题的高发项）
        # v1.8.6：加上目录卫生——备份/临时文件必须清走；子目录必须声明（`_scratch\` 例外）
        from lib.layers import _is_scratch_name
        for p in sorted(d.iterdir()):
            if p.is_file():
                if p.name == TOC_FILE:
                    continue
                if _is_scratch_name(p.name):
                    rep.bad(f"交付目录里有临时/备份文件：{p.name}"
                            "——请删掉，或移入 `_scratch/`（该目录不参与交付）")
                elif p.name not in rows:
                    rep.bad(f"{TOC_FILE} 没有登记产物文件: {p.name}（分层交付要求「目录 = 磁盘」）")
            elif p.is_dir() and not p.name.startswith("_"):
                if f"{p.name}/" not in rows:
                    rep.bad(f"{TOC_FILE} 没有登记子目录: {p.name}/"
                            "（内部工作目录请用 `_` 前缀，如 `_scratch/`）")

    for k in keys:
        f = step_filename(k, kind)
        p = d / f
        if not p.is_file():
            continue
        t = _read(p)
        block = _output_block(t)
        if "【本节·输出】" not in block:
            rep.bad(f"{f} 缺【本节·输出】块")
            continue
        for key in LAYERED_BLOCK_KEYS:
            if key not in block:
                rep.bad(f"{f} 的【本节·输出】块内缺键: {key}")
        # v1.8.0（首轮独立审查附注）：生成器写的是「⛔ 待 agent 完成」，而常量是「⛔ 待 agent 填写」
        # → 精确子串永不命中，骨架只剩 report_render 那条兜底。这里用正则兼容两种写法。
        if k == "06" and re.search(r"⛔\s*待\s*(?:agent|LLM)", t):
            # v1.8.6（回归实测）：整篇正则会把**脚本自己写在【本节·输出】里的自检行**也算进来
            # （「- 门禁自检：⛔ 待 agent 完成：references 关键句摘录」），于是人话层补齐后仍报
            # 「待人话层改写」，指错了地方。这里拆开判：正文里的 ⛔ = 槽位没填；
            # 只在输出块里的 ⛔ = 自检行没更新。
            _body = t.split("```", 2)[2] if t.count("```") >= 2 else t
            # （`06` 的第一段 ```text 块就是【本节·输出】；之后才是正文）
            if re.search(r"⛔\s*待\s*(?:agent|LLM)", _body):
                rep.warn(f"{f} 的**底稿已生成**；待人话层改写与 references 摘录"
                         f"（{AGENT_TODO_MARK}）：对外交付前必须由 agent 补齐"
                         f"断语依据 / 成立条件 / 反证条件 / references 关键句摘录（第 6 层独立审查把关）")
            else:
                rep.warn(f"{f} 的【本节·输出】里**门禁自检行还没更新**（仍写 ⛔ 待 agent）："
                         "把该行改成实测结论（例如「已按 `--validate` 复跑，exit=0」）——"
                         "正文的人话层与摘录已看不出缺口")
        if k == "06" and kind in ("chart", "forecast"):
            # v1.5.0：chart/forecast 的 `06-断语与解读.md` 必须**真的含断语**（五段式），
            # 否则报告又退回「只有星盘信息」——这是用户点名的失败模式。
            # 合盘的分步号是 01–05、断语档在 `04-断语与解读.md`，且尚未自动化（由上面的
            # 「空骨架」警告覆盖），所以这里只对 chart/forecast 判死。
            for mark in ("**断语**", "P1 取用神", "P2 盘面事实", "P5 依据与", "成色"):
                if mark not in t:
                    rep.bad(f"{f} 缺断语要素: {mark}（报告不许只有星盘信息）")

    jp = d / "chart-data.json"
    if jp.is_file():
        try:
            data = json.loads(_read(jp))
        except ValueError as exc:
            rep.bad(f"chart-data.json 不是合法 JSON: {exc}")
            data = {}
        for key in DATA_REQUIRED:
            if key not in data:
                rep.bad(f"chart-data.json 缺键: {key}")
        if data.get("schema") != DATA_SCHEMA:
            rep.bad(f"chart-data.json schema 应为 {DATA_SCHEMA}，实际 {data.get('schema')!r}")
        if data.get("kind") != kind:
            rep.bad(f"chart-data.json kind 应为 {kind}，实际 {data.get('kind')!r}")
        steps_in_json = data.get("layered", {}).get("steps")
        if steps_in_json != list(keys):
            rep.bad(f"chart-data.json layered.steps 应为 {list(keys)}，实际 {steps_in_json!r}")

    hp = d / "report.html"
    if hp.is_file():
        h = _read(hp)
        if 'href="#' not in h:
            rep.bad("report.html 没有目录锚点（`href=\"#…\"`）")
        # v1.6.0：渲染器给元素加了 class，判据跟着放宽成前缀匹配
        if "<table" not in h and "<pre" not in h:
            rep.bad("report.html 没有任何表格或定宽块——渲染可能失败")

    # v1.6.0（A3/A4/D7）：报告 schema 数据的校验结论必须进闸门——
    # v1.5.0 的闸门对「报告与 params 互相矛盾」「口径串与产物不符」零防御（13 组注入 7 组全过）。
    rp = d / REPORT_FILE
    if rp.is_file():
        try:
            rdata = json.loads(_read(rp))
        except ValueError as exc:
            rep.bad(f"{REPORT_FILE} 不是合法 JSON: {exc}")
            rdata = None
        if isinstance(rdata, dict):
            # v1.8.5：`报告数据.json` 只存 `md_digest`，正文在磁盘 md 上——
            # 先经 `load_report()` 把全文补回来，再做后续校验（否则「缺 md_full」会误报）。
            from lib import report_render as _rr
            rdata = _rr.load_report(d) or rdata
            if rdata.get("schema") != REPORT_SCHEMA:
                rep.bad(f"{REPORT_FILE} schema 应为 {REPORT_SCHEMA}，"
                        f"实际 {rdata.get('schema')!r}")
            # v1.8.5：`报告数据.json` 只存 `md_digest`（正文以磁盘 md 为源）；旧产物可能还是 `md_full`
            for dom in ("meta", "natal", "transit", "steps"):
                if dom not in rdata:
                    rep.bad(f"{REPORT_FILE} 缺顶层域: {dom}")
            if not (rdata.get("md_digest") or rdata.get("md_full")):
                rep.bad(f"{REPORT_FILE} 既没有 `md_digest` 也没有 `md_full`（正文与哈希都缺）")
            rv = validate_report(rdata, html=_read(hp) if hp.is_file() else None,
                                 strict_look=False, stage=rep.stage)
            for e in rv["errors"]:
                rep.bad(f"{REPORT_FILE} 校验未过: {e}")
            for w in rv["warnings"]:
                rep.warn(f"{REPORT_FILE} 校验警告: {w}")
            # F-20：agent 补齐分步 md 后 `report.html` 会变成陈旧副本——这里判死
            for s in stale_steps(rdata, d):
                rep.bad(f"报告陈旧: {s}")
            # v1.27-N2：源 07、派生 JSON、HTML 三者必须同源；delivery 阻断，draft 提示。
            for s in review_source_errors(rdata, d):
                (rep.bad if rep.stage == "delivery" else rep.warn)(s)
            if hp.is_file():
                for s in html_review_errors(rdata, _read(hp)):
                    (rep.bad if rep.stage == "delivery" else rep.warn)(s)
            # v1.7.0：报告首页的星盘图——目录里有 SVG 就必须真渲染进 report.html
            svg_files = sorted(p.name for p in d.glob("*.svg"))
            chart = ((rdata.get("natal") or {}).get("chart") or {})
            if svg_files and hp.is_file() and "<svg" not in _read(hp):
                rep.bad(f"目录里有星盘图 {svg_files[:2]}，但 report.html 里没有 <svg"
                        f"（`报告数据.json#/natal/chart` 里的 file="
                        f"{chart.get('file')!r}）")
            if svg_files and not chart.get("svg"):
                rep.warn("目录里有 SVG，但 `报告数据.json#/natal/chart` 是空的"
                         "（老产物或画图路径没接上）")


# ── v1.6.0（D7）：报告文本 ↔ params 的**语义抽样比对** ──────────────────
#
# 审计的 13 组注入实验里，有 7 组「语义矛盾」全部被放行：最典型的两组是
#   ① 报告里把太阳 9.04° 改成 19.94°（params 仍是 9.0423）
#   ② 报告里把 1 宫头从金牛 49.47° 改成天蝎 229.47°
# 结构闸门当然查不出——所以这里补一条**数值抽样**：把报告正文里印出来的
# 行星度数与宫头度数，与 `_params.json` 里的机器权威逐项比。抽样而不是全量，
# 是为了「宁可漏报也不误报」：只比报告里**确实印出来**的东西。

_PLANET_ROW = re.compile(r"^\s{2}(\S+)\s+(\S+)\s+(\d+\.\d{2})\s")
_HOUSE_ROW = re.compile(r"^\s{2}(\d{1,2})宫\s+(\S+)\s+(\d+\.\d{2})°")


def _check_report_vs_params(d: Path, rep: Report) -> None:
    from lib.report import SIGN_CN  # 单一权威：星座中文名

    pfs = sorted(d.glob("*_params.json"))
    if not pfs:
        return
    pf = pfs[0]
    stem = pf.name[: -len("_params.json")]
    rp = d / f"{stem}_report.md"
    if not rp.is_file():
        return
    try:
        wrapped = json.loads(_read(pf))
    except ValueError:
        rep.bad("_params.json 不是合法 JSON")
        return
    params = wrapped.get("params", wrapped)
    text = _read(rp)

    checked = hits = 0
    for ln in text.splitlines():
        m = _PLANET_ROW.match(ln)
        if m:
            name_cn, sign_cn, deg = m.group(1), m.group(2), float(m.group(3))
            pt = next((v for v in (params.get("planets") or {}).values()
                       if v.get("name_cn") == name_cn), None)
            if not pt:
                continue
            checked += 1
            want_sign = SIGN_CN.get(pt.get("sign"), pt.get("sign"))
            if sign_cn != want_sign:
                hits += 1
                rep.bad(f"报告与 params 不符：{name_cn} 报告写「{sign_cn}」，"
                        f"params 是「{want_sign}」")
            elif abs(deg - float(pt.get("degree_in_sign", 0))) > 0.01:
                hits += 1
                rep.bad(f"报告与 params 不符：{name_cn} 报告写 {deg:.2f}°，"
                        f"params 是 {float(pt.get('degree_in_sign')):.2f}°")
            continue
        m = _HOUSE_ROW.match(ln)
        if m:
            idx, sign_cn, deg = int(m.group(1)), m.group(2), float(m.group(3))
            h = (params.get("houses") or {}).get(f"{idx}宫")
            if not h:
                continue
            checked += 1
            want_sign = SIGN_CN.get(h.get("sign"), h.get("sign"))
            if sign_cn != want_sign:
                hits += 1
                rep.bad(f"报告与 params 不符：{idx} 宫头报告写「{sign_cn}」，"
                        f"params 是「{want_sign}」")
            elif abs(deg - float(h.get("cusp_absolute_degree", 0))) > 0.01:
                hits += 1
                rep.bad(f"报告与 params 不符：{idx} 宫头报告写 {deg:.2f}°，"
                        f"params 是 {float(h.get('cusp_absolute_degree')):.2f}°")
    rep.facts["报告×params 抽样比对"] = f"{checked - hits}/{checked} 一致"
    if checked == 0:
        rep.warn("报告正文里没抽到可比对的行星/宫头行——语义抽样这次没生效")


def _check_deg_ranges(d: Path, rep: Report) -> None:
    """数值范围闸门（D7 的另一半）：`0 ≤ 度 < 360`、`1 ≤ 宫 ≤ 12`。"""
    for name in (d / "chart-data.json", d / "报告数据.json"):
        if not name.is_file():
            continue
        try:
            data = json.loads(_read(name))
        except ValueError:
            continue
        natal = data.get("natal") if name.name == "报告数据.json" else None
        planets = (natal or {}).get("planets") if natal else \
            list(((data.get("params") or {}).get("planets") or {}).values())
        for p in planets or []:
            deg = p.get("absolute_degree")
            if deg is None:
                continue
            if not (0 <= float(deg) < 360):
                rep.bad(f"{name.name}: {p.get('name_cn') or p.get('name')} 黄经越界 {deg}")
        for h in (natal or {}).get("houses") or []:
            if not (1 <= int(h.get("index", 0)) <= 12):
                rep.bad(f"{name.name}: 宫号越界 {h.get('index')}")

# _provenance.json 必需键（缺一个就是结构坏了）
PROV_REQUIRED = ("generated_at", "birth", "config", "engines",
                 "chiron_source", "degraded", "license")
PROV_CONFIG_REQUIRED = ("zodiac_type", "house_system", "start_year", "end_year",
                        "transit_points", "event_count", "chunking")


@dataclass
class Report:
    path: str
    kind: str = "unknown"
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    facts: dict = field(default_factory=dict)
    stage: str = "delivery"

    @property
    def ok(self) -> bool:
        return not self.problems

    def bad(self, msg: str) -> None:
        self.problems.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _csv_header(path: Path) -> list[str]:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return next(csv.reader(fh), [])


def _csv_rows(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def _looks_like_forecast(d: Path) -> bool:
    return (d / "完整报告.md").is_file() and (d / "流年相位.csv").is_file()


def _looks_like_synastry(d: Path) -> bool:
    return (d / "合盘_跨盘相位.csv").is_file()


def check_products(path: str | Path, *, stage: str = "delivery") -> Report:
    """检查一个任务文件夹里的产物是否完整。"""
    d = Path(path)
    if stage not in ("draft", "delivery"):
        raise ValueError("非法校验阶段")
    rep = Report(path=str(d), stage=stage)
    if not d.is_dir():
        rep.bad(f"任务文件夹不存在: {d}")
        return rep

    if _looks_like_forecast(d):
        rep.kind = "forecast"
        _check_forecast(d, rep)
    elif _looks_like_synastry(d):
        rep.kind = "synastry"
        _check_synastry(d, rep)
    elif list(d.glob("*_params.json")):
        rep.kind = "chart"
        _check_chart(d, rep)
    else:
        rep.bad("认不出这是什么产物目录（既没有 完整报告.md / 合盘_跨盘相位.csv，"
                "也没有 *_params.json）")

    _check_placeholders(d, rep)
    return rep


# ─────────────────────────── forecast（本命+流年+次限）

def _check_forecast(d: Path, rep: Report) -> None:
    report_path = d / "完整报告.md"
    text = _read(report_path)
    lines = text.splitlines()
    rep.facts["报告行数"] = len(lines)

    for fname in ("完整报告.md", "流年相位.csv", "流年相位.json", "_provenance.json"):
        p = d / fname
        if not p.is_file():
            rep.bad(f"缺文件: {fname}")
        elif p.stat().st_size == 0:
            rep.bad(f"空文件: {fname}")
    if not list(d.glob("*_本命盘.svg")):
        rep.warn("没有 *_本命盘.svg（画图失败时会这样，文字报告不受影响）")

    # 1) 本命段小节
    for sec in NATAL_SECTIONS:
        if sec not in text:
            rep.bad(f"完整报告.md 缺小节: {sec}")

    # 1b) v1.2.0 古典技法段（forecast 用【】标题）
    wanted = CLASSICAL_SECTIONS_FORECAST
    for sec in wanted:
        if sec not in text and sec.replace("断语模板索引（模板全文见", "主题依据索引（规则详见") not in text:
            rep.bad(f"完整报告.md 缺古典技法段: {sec}")
    for mark in CLASSICAL_METHOD_MARKS:
        if mark not in text:
            rep.bad(f"古典技法段缺口径声明: {mark}")
    for mark in FORECAST_METHOD_MARKS:
        if mark not in text:
            rep.bad(f"流年段缺口径声明: {mark}")

    # 1c) v1.3.0 分层交付
    _check_layered(d, rep, "forecast")

    # 2) 流年段：月份数与每月内容量
    if TRANSIT_HEADER not in text:
        rep.bad(f"完整报告.md 缺流年段标题: {TRANSIT_HEADER}")
    import re
    months = re.findall(r"【(\d{4}) 年 (\d{1,2}) 月】", text)
    rep.facts["月份小节数"] = len(months)
    if not months:
        rep.bad("完整报告.md 里没有任何【YYYY 年 M 月】小节")

    prov_path = d / "_provenance.json"
    if prov_path.is_file():
        try:
            prov = json.loads(_read(prov_path))
        except ValueError as exc:
            rep.bad(f"_provenance.json 不是合法 JSON: {exc}")
            prov = {}
        _check_provenance(prov, rep)
        y0, y1 = prov.get("config", {}).get("start_year"), prov.get("config", {}).get("end_year")
        if isinstance(y0, int) and isinstance(y1, int):
            want = (y1 - y0 + 1) * 12
            if len(months) and len(months) != want:
                rep.bad(f"月份小节数 {len(months)} != 期望 {want}（{y0}–{y1}）")
            # 次限每年一个切片
            prog = re.findall(r"【(\d{4}) 年次限盘】", text)
            rep.facts["次限切片数"] = len(prog)
            if len(prog) != y1 - y0 + 1:
                rep.bad(f"次限切片数 {len(prog)} != 期望 {y1 - y0 + 1}")
            _check_degraded(prov, text, d, rep)
            _check_events(d, y0, y1, rep)

    # 3) 每个月小节都得有实质内容（防「只留标题」的截断）
    blocks = re.split(r"(?m)^【\d{4} 年 \d{1,2} 月】", text)[1:]
    thin = [i + 1 for i, b in enumerate(blocks)
            if len([l for l in b.splitlines() if l.strip()]) < 3]
    if thin:
        rep.bad(f"有 {len(thin)} 个月份小节内容过少（可能是截断）: 第 {thin[:5]} 个")


def _check_provenance(prov: dict, rep: Report) -> None:
    if not prov:
        rep.bad("_provenance.json 是空的")
        return
    missing = [k for k in PROV_REQUIRED if k not in prov]
    if missing:
        rep.bad(f"_provenance.json 缺必需键: {', '.join(missing)}")
    cfg = prov.get("config")
    if isinstance(cfg, dict):
        miss_cfg = [k for k in PROV_CONFIG_REQUIRED if k not in cfg]
        if miss_cfg:
            rep.bad(f"_provenance.json config 缺键: {', '.join(miss_cfg)}")
    eng = prov.get("engines")
    if isinstance(eng, dict):
        for k in ("kerykeion", "libephemeris", "pyswisseph", "python"):
            if not eng.get(k):
                rep.bad(f"_provenance.json engines.{k} 为空（版本没记上）")


def _check_degraded(prov: dict, text: str, d: Path, rep: Report) -> None:
    """降级必须三处同真同假（⑧：声明要留痕的事，得由机器查真留痕）。"""
    degraded = prov.get("degraded")
    is_deg = bool(degraded)
    marked = DEGRADE_MARK in text
    if is_deg != marked:
        rep.bad(f"降级留痕不一致: _provenance.degraded={is_deg} 但报告抬头标记={marked}")
    params_json = d / "_params.json"
    p_deg = False
    if params_json.is_file():
        try:
            p_deg = bool(json.loads(_read(params_json)).get("degraded"))
        except ValueError:
            rep.bad("_params.json 不是合法 JSON")
    if is_deg != p_deg:
        rep.bad(f"降级留痕不一致: _provenance.degraded={is_deg} 但 _params.json.degraded={p_deg}")
    rep.facts["degraded"] = is_deg


def _check_events(d: Path, y0: int, y1: int, rep: Report) -> None:
    from lib.forecast_consts import EVENT_COLUMNS, EXACT_ORB_LIMIT
    csv_path = d / "流年相位.csv"
    if not csv_path.is_file():
        return
    header = _csv_header(csv_path)
    if header != EVENT_COLUMNS:
        rep.bad(f"流年相位.csv 表头不对: {header}")
        return
    rows = _csv_rows(csv_path)
    rep.facts["流年事件数"] = len(rows)
    if not rows:
        rep.bad("流年相位.csv 没有任何事件")
        return
    bad_orb = [r for r in rows
               if not r.get("残余误差")
               or abs(float(r["残余误差"])) >= EXACT_ORB_LIMIT]
    if bad_orb:
        rep.bad(f"{len(bad_orb)} 条事件的残余误差 ≥ {EXACT_ORB_LIMIT}°（应该是精准成相）")
    out_of_range = [r for r in rows if not (y0 <= int(r["年"] or 0) <= y1)]
    if out_of_range:
        rep.bad(f"{len(out_of_range)} 条事件的年份不在 {y0}–{y1} 内")
    empty = [r for r in rows if not (r.get("流年星") and r.get("本命点") and r.get("相位"))]
    if empty:
        rep.bad(f"{len(empty)} 条事件缺 流年星/相位/本命点")


# ─────────────────────────── chart（单张本命盘）

def _check_chart(d: Path, rep: Report) -> None:
    params_files = sorted(d.glob("*_params.json"))
    if len(params_files) > 1:
        rep.warn(f"目录里有 {len(params_files)} 个 *_params.json，只检查第一个")
    pf = params_files[0]
    stem = pf.name[: -len("_params.json")]
    report_path = d / f"{stem}_report.md"

    wrapped = json.loads(_read(pf))
    p = wrapped.get("params", wrapped)
    rep.facts["名字"] = stem
    rep.facts["行星数"] = len(p.get("planets", {}))
    if not report_path.is_file():
        rep.bad(f"缺文件: {report_path.name}")
    else:
        nlines = len(_read(report_path).splitlines())
        rep.facts["报告行数"] = nlines
        if nlines < 20:
            rep.bad(f"{report_path.name} 只有 {nlines} 行，像被截断")
        # v1.2.0 古典技法段（chart 用纯文本标题；本命盘无流年范围，故不含应期节点段）
        text = _read(report_path)
        for sec in CLASSICAL_SECTIONS_CHART:
            if sec not in text and sec.replace("断语模板索引（模板全文见", "主题依据索引（规则详见") not in text:
                rep.bad(f"{report_path.name} 缺古典技法段: {sec}")
        for mark in CLASSICAL_METHOD_MARKS:
            if mark not in text:
                rep.bad(f"古典技法段缺口径声明: {mark}")
    # v1.3.0 分层交付（chart 版：无 02/03/05）
    _check_layered(d, rep, "chart")
    # v1.6.0（D7）：报告文本 ↔ params 的语义抽样 + 数值范围
    _check_report_vs_params(d, rep)
    _check_deg_ranges(d, rep)
    for key in ("planets", "angles", "houses"):
        if not p.get(key):
            rep.bad(f"params 缺 {key}")
    if len(p.get("angles", {})) < 2:
        rep.bad("params.angles 应该有 ASC 与 MC")
    if len(p.get("houses", {})) != 12:
        rep.bad(f"params.houses 应该有 12 宫，实际 {len(p.get('houses', {}))}")
    degraded = bool(wrapped.get("degraded"))
    rep.facts["degraded"] = degraded
    if degraded and report_path.is_file() and "数据降级" not in _read(report_path):
        rep.bad("params 标了降级，但报告抬头没有降级标记")
    # v1.14.0：重置盘是**按输入决定**的一段——给了 `--relocate-*` 就必须有段与口径，
    # 而且「行星黄经不变」这句要由机器查真（声明过的事不能只写在正文里）。
    relocated = p.get("relocated")
    if relocated:
        if report_path.is_file() and "重置盘（relocated）" not in _read(report_path):
            rep.bad(f"{report_path.name} 有 relocated 字段，但缺【重置盘（relocated）】段")
        for mark in ("行星黄经不变", "同一出生时刻"):
            if report_path.is_file() and mark not in _read(report_path):
                rep.bad(f"重置盘段缺口径声明: {mark}")
        delta = float(relocated.get("max_lon_delta") or 0.0)
        if delta > 0.01:
            rep.bad(f"重置盘声明「行星黄经不变」，但实测各点黄经最大偏差 {delta}°（>0.01°）")


# ─────────────────────────── synastry（合盘）

def _check_synastry(d: Path, rep: Report) -> None:
    from lib import contexts
    for fname in ("合盘_跨盘相位.csv", "合盘_叠宫.csv", "合盘_报告.md"):
        p = d / fname
        if not p.is_file():
            rep.bad(f"缺文件: {fname}")
        elif p.stat().st_size == 0:
            rep.bad(f"空文件: {fname}")

    cross = d / "合盘_跨盘相位.csv"
    if cross.is_file():
        header = _csv_header(cross)
        want = ["p1", "相位", "p2", "误差", "角度", "运动"]
        if header != want:
            rep.bad(f"合盘_跨盘相位.csv 表头不对: {header}")
        rows = _csv_rows(cross)
        rep.facts["跨盘相位条数"] = len(rows)
        if not rows:
            rep.bad("合盘_跨盘相位.csv 没有任何相位")
        axes = {contexts.KEY_CN.get("asc"), contexts.KEY_CN.get("mc")}
        wrong = [r for r in rows
                 if (r.get("p1") in axes or r.get("p2") in axes)
                 and r.get("运动") != contexts.MOVEMENT_NA]
        if wrong:
            rep.bad(f"{len(wrong)} 条四轴相位的「运动」列不是「{contexts.MOVEMENT_NA}」"
                    "（四轴没有可靠日速，不许给方向）")

    overlay = d / "合盘_叠宫.csv"
    if overlay.is_file():
        header = _csv_header(overlay)
        want = ["方向", "点", "落宫", "宫内偏移", "宫宽"]
        if header != want:
            rep.bad(f"合盘_叠宫.csv 表头不对: {header}")
        rows = _csv_rows(overlay)
        rep.facts["叠宫条数"] = len(rows)
        bad = [r for r in rows if not (1 <= int(r["落宫"] or 0) <= 12)]
        if bad:
            rep.bad(f"{len(bad)} 条叠宫的落宫不在 1–12")

    # v1.17.0：关系合成盘两段（组合盘/时空盘）随合盘产物一起交付；口径必须印出来
    report_file = d / "合盘_报告.md"
    progression = None
    requested = False
    chart_data = d / "chart-data.json"
    if chart_data.is_file():
        try:
            payload = json.loads(_read(chart_data))
            progression = payload.get("composite_progression")
            requested = "--start-year" in str(payload.get("command") or "")
        except ValueError:
            pass  # JSON 结构错误由分层闸门单独报告
    if requested and not progression:
        rep.bad("合盘命令给了年份，但 chart-data.json 缺时空次限字段")
    if progression and not requested:
        rep.bad("chart-data.json 有时空次限字段，但生成命令缺年份参数")
    if report_file.is_file():
        text = _read(report_file)
        for sec in ("【组合盘（中点盘）】", "【时空盘（Davison）】"):
            if sec not in text:
                rep.bad(f"合盘_报告.md 缺关系合成盘段: {sec}")
        for mark in ("抽象盘", "没有自己的时刻与纬度", "不能直接拿它做推运", "地理中点"):
            if mark not in text:
                rep.bad(f"关系合成盘段缺口径声明: {mark}")
        title = "【时空次限（Davison 的次限）】"
        if progression:
            if title not in text:
                rep.bad(f"chart-data.json 有时空次限字段，但报告缺段: {title}")
            for mark in ("时空盘是真实盘", "时空次限 ↔ 时空盘本命", "3.0°",
                         "1.0° 紧容许度", "每年一个切片", "组合次限不做"):
                if mark not in text:
                    rep.bad(f"时空次限段缺口径声明: {mark}")
            years = progression.get("years", [])
            if len(years) != progression.get("end_year", 0) - progression.get("start_year", 0) + 1:
                rep.bad("时空次限年份切片数与起止年份不一致")
            for item in years:
                if len(item.get("planets", {})) != 10:
                    rep.bad(f"{item.get('year')} 年时空次限缺十大行星位置")
                for point in item.get("planets", {}).values():
                    if not all(k in point for k in ("sign_cn", "degree_in_sign", "abs_pos", "retrograde")):
                        rep.bad(f"{item.get('year')} 年时空次限行星位置字段不全")
                        break
                if not item.get("progressed_utc_datetime") or not item.get("progressed_datetime"):
                    rep.bad(f"{item.get('year')} 年时空次限缺 UTC 或当地时刻")
                if any(abs(float(x.get("orb", 99))) > 1.0 for x in item.get("tight_aspects", [])):
                    rep.bad(f"{item.get('year')} 年时空次限紧相位超过 1.0°")
                orbs = [abs(float(x.get("orb", 99))) for x in item.get("tight_aspects", [])]
                if orbs != sorted(orbs):
                    rep.bad(f"{item.get('year')} 年时空次限紧相位未按误差升序排列")
        elif title in text:
            rep.bad("报告有时空次限段，但 chart-data.json 缺机读字段")

    # v1.3.0 分层交付：合盘与排盘/推运同形态（终审 🟠4）
    _check_layered(d, rep, "synastry")


# ─────────────────────────── 通用：占位文本

def _strip_keys(obj, drop: tuple[str, ...]):
    """递归删掉指定键（用于跳过机器自述的校验字段）。"""
    if isinstance(obj, dict):
        return {k: _strip_keys(v, drop) for k, v in obj.items() if k not in drop}
    if isinstance(obj, list):
        return [_strip_keys(x, drop) for x in obj]
    return obj


def _check_placeholders(d: Path, rep: Report) -> None:
    import re as _re
    hits: list[str] = []
    for p in sorted(d.iterdir()):
        # v1.8.4：文本类产出统一成 `.md` 之后，这里**必须把 `.md` 也纳入扫描**——
        # 否则「待补充/None/TODO」这类占位串在散文产物里彻底漏检（改名时实测漏了一次）。
        if not p.is_file() or p.suffix.lower() not in (".txt", ".md", ".csv", ".json"):
            continue
        # 跳过引擎自己生成的 `_llm_report.md`：那是第三方文本，不归我们管，
        # 扫它会把「正常产物」误判成不通过（闸门宁可漏报也不许误报）。
        if "llm" in p.name.lower():
            continue
        text = _read(p)
        if p.suffix.lower() == ".json":
            try:
                obj = json.loads(text)
            except ValueError:
                obj = None
            if obj is not None:
                text = json.dumps(_strip_keys(obj, PLACEHOLDER_SKIP_KEYS),
                                  ensure_ascii=False)
        for pat in PLACEHOLDER_PATTERNS:
            m = _re.search(pat, text)
            if m:
                hits.append(f"{p.name} 出现占位串「{m.group(0)}」")
    if hits:
        rep.bad("; ".join(hits[:5]) + (f"（共 {len(hits)} 处）" if len(hits) > 5 else ""))


def render(rep: Report) -> str:
    line = "=" * 68
    out = [line, f"产物完整性检查：{rep.path}", f"类型: {rep.kind}；阶段: {rep.stage}", line]
    for k, v in rep.facts.items():
        out.append(f"  {k}: {v}")
    if rep.problems:
        out += ["", f"❌ 不通过（{len(rep.problems)} 项）:"]
        out += [f"  - {m}" for m in rep.problems]
    else:
        out += ["", ("✅ 交付检查通过：结构与审查状态合格" if rep.stage=="delivery" else "✅ 草稿结构检查通过，尚未确认交付")]
    if rep.warnings:
        out += ["", f"⚠ 警告（{len(rep.warnings)} 项）:"]
        out += [f"  - {m}" for m in rep.warnings]
    out += ["", "说明：本检查核对结构及审查状态；天体数据由 verify.py 核验，解读由独立审查确认，基线仅用于回归。"]
    return "\n".join(out)
