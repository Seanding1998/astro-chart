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
from dataclasses import dataclass, field
from pathlib import Path

__all__ = ["Report", "check_products", "render", "PLACEHOLDERS"]

# 占位文本黑名单。刻意保守：只放「一定不该出现在成品里」的串。
PLACEHOLDERS = ("None", "nan", "NaN", "待补充", "TODO", "TODO:", "占位", "PLACEHOLDER")

# 完整报告里必须出现的本命段小节
NATAL_SECTIONS = ("【行星与虚点】", "【宫位 / 四轴】", "【本命相位】")
TRANSIT_HEADER = "逐 月 天 象"
DEGRADE_MARK = "数据降级"

# v1.2.0 新增的「古典技法」段（缺一段即产物不合格）。
# 两个入口的标题风格不同：forecast 用【】包裹，chart 用纯文本。
CLASSICAL_SECTIONS_FORECAST = (
    "【宫主星与接纳互容（古典技法）】",
    "【应期节点（主星限·月限·法达·太阳弧·ZR·主限）】",
    "【断语模板索引（模板全文见 references/09）】",
)
CLASSICAL_SECTIONS_CHART = (
    "宫主星与接纳互容（古典技法）",
    "断语模板索引（模板全文见 references/09）",
)
#: 古典技法段必须印出的口径声明（口径不许藏在代码里）
CLASSICAL_METHOD_MARKS = ("古典庙主", "埃及界", "Lilly 互容计分", "存在", "生效")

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
    for f in list(LAYERED_COMMON) + want:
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
        for f in want + [APPENDIX_FILE, DATA_FILE, HTML_FILE]:
            if f not in rows:
                rep.bad(f"{TOC_FILE} 的文件清单表**没有登记** {f}")
        for name in rows:
            if name.endswith(".md") and not (d / name).is_file():
                rep.bad(f"{TOC_FILE} 登记了不存在的文件: {name}")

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
        if k == "06" and AGENT_TODO_MARK in t:
            rep.warn(f"{f} 仍是**空骨架**（{AGENT_TODO_MARK}）：对外交付前必须由 agent 补齐"
                     f"断语依据 / 成立条件 / 反证条件 / references 关键句摘录（第 6 层独立审查把关）")
        if k == "06" and kind in ("chart", "forecast"):
            # v1.5.0：chart/forecast 的 `06-断语与解读.md` 必须**真的含断语**（五段式），
            # 否则报告又退回「只有星盘信息」——这是用户点名的失败模式。
            # 合盘的分步号是 01–05、断语档在 `04-断语与解读.md`，且尚未自动化（由上面的
            # 「空骨架」警告覆盖），所以这里只对 chart/forecast 判死。
            for mark in ("**断语**", "P1 取用神", "P2 盘面事实", "P5 依据与反证", "成色"):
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
        if "<table>" not in h and "<pre>" not in h:
            rep.bad("report.html 没有任何表格或定宽块——渲染可能失败")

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
    return (d / "完整报告.txt").is_file() and (d / "流年相位.csv").is_file()


def _looks_like_synastry(d: Path) -> bool:
    return (d / "合盘_跨盘相位.csv").is_file()


def check_products(path: str | Path) -> Report:
    """检查一个任务文件夹里的产物是否完整。"""
    d = Path(path)
    rep = Report(path=str(d))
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
        rep.bad("认不出这是什么产物目录（既没有 完整报告.txt / 合盘_跨盘相位.csv，"
                "也没有 *_params.json）")

    _check_placeholders(d, rep)
    return rep


# ─────────────────────────── forecast（本命+流年+次限）

def _check_forecast(d: Path, rep: Report) -> None:
    report_path = d / "完整报告.txt"
    text = _read(report_path)
    lines = text.splitlines()
    rep.facts["报告行数"] = len(lines)

    for fname in ("完整报告.txt", "流年相位.csv", "流年相位.json", "_provenance.json"):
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
            rep.bad(f"完整报告.txt 缺小节: {sec}")

    # 1b) v1.2.0 古典技法段（forecast 用【】标题）
    wanted = CLASSICAL_SECTIONS_FORECAST
    for sec in wanted:
        if sec not in text:
            rep.bad(f"完整报告.txt 缺古典技法段: {sec}")
    for mark in CLASSICAL_METHOD_MARKS:
        if mark not in text:
            rep.bad(f"古典技法段缺口径声明: {mark}")

    # 1c) v1.3.0 分层交付
    _check_layered(d, rep, "forecast")

    # 2) 流年段：月份数与每月内容量
    if TRANSIT_HEADER not in text:
        rep.bad(f"完整报告.txt 缺流年段标题: {TRANSIT_HEADER}")
    import re
    months = re.findall(r"【(\d{4}) 年 (\d{1,2}) 月】", text)
    rep.facts["月份小节数"] = len(months)
    if not months:
        rep.bad("完整报告.txt 里没有任何【YYYY 年 M 月】小节")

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
    report_path = d / f"{stem}_report.txt"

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
            if sec not in text:
                rep.bad(f"{report_path.name} 缺古典技法段: {sec}")
        for mark in CLASSICAL_METHOD_MARKS:
            if mark not in text:
                rep.bad(f"古典技法段缺口径声明: {mark}")
    # v1.3.0 分层交付（chart 版：无 02/03/05）
    _check_layered(d, rep, "chart")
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


# ─────────────────────────── synastry（合盘）

def _check_synastry(d: Path, rep: Report) -> None:
    from lib import contexts
    for fname in ("合盘_跨盘相位.csv", "合盘_叠宫.csv", "合盘_报告.txt"):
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

    # v1.3.0 分层交付：合盘与排盘/推运同形态（终审 🟠4）
    _check_layered(d, rep, "synastry")


# ─────────────────────────── 通用：占位文本

def _check_placeholders(d: Path, rep: Report) -> None:
    hits: list[str] = []
    for p in sorted(d.iterdir()):
        if not p.is_file() or p.suffix.lower() not in (".txt", ".csv", ".json"):
            continue
        # 跳过引擎自己生成的 `_llm_report.txt`：那是第三方文本，不归我们管，
        # 扫它会把「正常产物」误判成不通过（闸门宁可漏报也不许误报）。
        if "llm" in p.name.lower():
            continue
        text = _read(p)
        for token in PLACEHOLDERS:
            if token in text:
                hits.append(f"{p.name} 出现占位串「{token}」")
    if hits:
        rep.bad("; ".join(hits[:5]) + (f"（共 {len(hits)} 处）" if len(hits) > 5 else ""))


def render(rep: Report) -> str:
    line = "=" * 68
    out = [line, f"产物完整性检查：{rep.path}", f"类型: {rep.kind}", line]
    for k, v in rep.facts.items():
        out.append(f"  {k}: {v}")
    if rep.problems:
        out += ["", f"❌ 不通过（{len(rep.problems)} 项）:"]
        out += [f"  - {m}" for m in rep.problems]
    else:
        out += ["", "✅ 通过：文件齐全、结构完整、无占位文本、留痕自洽"]
    if rep.warnings:
        out += ["", f"⚠ 警告（{len(rep.warnings)} 项）:"]
        out += [f"  - {m}" for m in rep.warnings]
    out += ["", "说明：本检查只看结构，不看结论对不对（那是 verify.py 与逐字节基线的事）。"]
    return "\n".join(out)
