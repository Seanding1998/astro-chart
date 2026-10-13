#!/usr/bin/env python3
"""发布治理①：文档里的数字 ↔ 代码里的常量，逐条核对。

**为什么要有这个脚本**：上一版最真实的问题是「事实层很硬、文档层全靠手写」——
SKILL.md 里写死了 `0.0065 角分`、`3 年分块`、`1200 天`、`日月 8°`、
`≤ 0.05 角分`、星历文件大小、引擎版本……这些数字**没有一个被测试锁住**。
改一行代码，它们就静默变成谎话，而没有任何机制会报错。

这里把「会漂移的数字」全部变成 machine-checked：

- 版本：`SKILL.md metadata.version` 是唯一权威 → CHANGELOG 顶部、README 当前版本
- 引擎：SKILL.md 声明的 kerykeion / libephemeris / pyswisseph 版本 ↔ `requirements.txt` 钉的版本
- 分块：`3 年分块`/`单块上限 1200 天` ↔ `lib.ephemeris.BLOCK_YEARS/BLOCK_DAYS`
- 容许度：`日月容许度 8°、其余 6°` ↔ `lib.contexts.ORB_LUM/ORB_OTHER`
- 自检阈值：`≤ 0.05 角分` / `凯龙 ≤ 0.5 角分` ↔ `lib.selfcheck.MAIN_TOL_ARCMIN/CHIRON_TOL_ARCMIN`
- 点位：`十大行星 + 凯龙 + 北交点 + 上升 + 天顶` ↔ `len(lib.contexts.KEY_CN) == 14`
- 相位：`主相位 + 半六合/梅花` ↔ `lib.contexts.MAJOR/MINOR`
- 星历：`docs/troubleshooting.md` 里的字节数 ↔ `lib.ephemeris.EPHE_FILES`
- 产物目录：三个入口脚本的 `--outdir` 可选，不给时经 `inputs.resolve_outdir()` 默认落桌面产出目录
- 许可证：frontmatter `license` ↔ `lib.report.provenance()` 里的 license 段 ↔ `LICENSE` 文件

**只读，不改任何文件。** 退出码 0 = 全过，1 = 有漂移（`scripts/release_check.py`
把它当发布闸门的一部分）。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, asdict
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

from lib import SKILL_ROOT                          # noqa: E402
from lib import contexts, ephemeris, report       # noqa: E402
from lib import selfcheck                         # noqa: E402
from lib.version import skill_version, skill_license   # noqa: E402


@dataclass(frozen=True)
class Check:
    name: str
    expected: str
    actual: str
    ok: bool
    where: str

    def as_dict(self) -> dict:
        return asdict(self)


def _read(rel: str) -> str:
    return (SKILL_ROOT / rel).read_text(encoding="utf-8")


def _search(pattern: str, text: str, flags: int = 0) -> str | None:
    m = re.search(pattern, text, flags)
    return m.group(1).strip() if m else None


def _mk(name: str, expected, actual, where: str) -> Check:
    e, a = str(expected), "<找不到>" if actual is None else str(actual)
    return Check(name, e, a, e == a, where)


def _bool(name: str, expected: str, actual, where: str, ok: bool) -> Check:
    return Check(name, expected, "<找不到>" if actual is None else str(actual), ok, where)


# ── v1.7.0（结构治理）用的小工具 ─────────────────────────────────────
_CN_DIGITS = "一二三四五六七八九十"
#: 非「第X节」形式的正文章节 → 它在路由表里必须出现的字样（**显式列出，不靠猜**）
NON_NUMBERED_OK = {"附：一页速查卡": "速查卡"}
#: v1.8.0：来源材料移档到 `_archive/`（不参与加载、不在 references 下）
ARCHIVE_SOURCES = "_archive/sources"
#: v1.8.0：来源可信度标签（已退役；正文里出现即 FAIL）
RETIRED_GRADES = ("共识", "主流", "分歧", "单一来源", "无可靠来源", "内部推得", "存疑")
#: 命名空间 URI 不是外链（内嵌 SVG 的 `xmlns` 是标识符，不发请求）
NAMESPACE_URIS = ("http://www.w3.org/2000/svg", "http://www.w3.org/1999/xhtml",
                  "http://www.w3.org/1999/xlink", "http://www.w3.org/XML/1998/namespace")


def _ordinal(tok: str) -> int | None:
    """`第八` → 8、`十` → 10、`十一` → 11；认不出来返回 None。"""
    t = tok.strip("第")
    if not t or any(c not in _CN_DIGITS for c in t):
        return None
    if len(t) == 1:
        return _CN_DIGITS.index(t) + 1
    if t.startswith("十") and len(t) == 2:
        return 10 + _CN_DIGITS.index(t[1]) + 1
    if t.endswith("十") and len(t) == 2:
        return (_CN_DIGITS.index(t[0]) + 1) * 10
    return None


def _ordinals(text: str) -> set[int]:
    """从文本里抽出全部节号。

    **必须处理「第三、四节」这种共用「第」的写法**——路由表里到处是它，
    只匹配 `第X节` 会漏掉「第三」和「四」（v1.7.0 第一版检查就栽在这里）。
    """
    out: set[int] = set()
    for m in re.finditer(r"第([一二三四五六七八九十、]+)节", text):
        for part in m.group(1).split("、"):
            o = _ordinal(part)
            if o:
                out.add(o)
    return out


def _ref_files() -> list[Path]:
    """10 篇领域知识（`references/01-*.md` … `references/10-*.md`）。

    注意：不能用 `glob("[01][0-9]-*.md")` 就完事——`[01]` 会匹配 `0`，
    所以仍需 `1 <= 节号 <= 10` 的过滤（v1.8.0 起 `00` 槽位给「知识库总则」）。
    """
    out = []
    for p in sorted((SKILL_ROOT / "references").glob("[0-9][0-9]-*.md")):
        if 1 <= int(p.name[:2]) <= 10:
            out.append(p)
    return out


def _ref_text(rel: str) -> str:
    """正文（v1.8.0 起来源/存疑材料已移出知识库，按篇的 token 检查只看正文）。"""
    p = SKILL_ROOT / rel
    return p.read_text(encoding="utf-8") if p.is_file() else ""


# ── v1.7.0：三个可被测试直接调用的「体检函数」（collect() 只是把它们变成 Check）──
def routing_coverage(skill: str) -> dict:
    """节级加载入口覆盖：路由表 ↔ 每篇的 `## 节`。

    返回 `{"region_chars", "total", "uncovered": [..]}`。
    """
    region_m = re.search(r"(?ms)^## 参考资料加载条件表（唯一源点）.*?(?=^## |\Z)", skill)
    region = region_m.group(0) if region_m else ""
    per_file: dict[str, set[int]] = {}
    global_ord: set[int] = set()
    for ln in region.splitlines():
        if not ln.startswith("|"):
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) < 3 or set(cells[0]) <= set("-: "):
            continue
        ords = _ordinals(ln)
        for m in re.finditer(r"references/(\d\d)-", ln):
            per_file.setdefault(m.group(1), set()).update(ords)
        if "各篇" in ln:
            global_ord |= ords
    uncovered: list[str] = []
    total = 0
    for rf in _ref_files():
        have = per_file.get(rf.name[:2], set()) | global_ord
        for ln in rf.read_text(encoding="utf-8").splitlines():
            if not ln.startswith("## "):
                continue
            title = ln[3:].strip()
            total += 1
            m = re.match(r"第([一二三四五六七八九十]+)节", title)
            if m:
                if _ordinal(m.group(1)) not in have:
                    uncovered.append(f"{rf.name}:{title}")
            else:
                tok = NON_NUMBERED_OK.get(title)
                if tok is None or tok not in region:
                    uncovered.append(f"{rf.name}:{title}（非编号节且无规则）")
    return {"region_chars": len(region), "total": total, "uncovered": uncovered}



def section_refs_valid() -> dict:
    """v1.8.6（子代理实跑 A3）：**反向**核对「第 N 节」引用。

    路由表与篇内自述里写到的每个「第 N 节」，在被引文件里都必须真的存在。
    与 `routing_coverage()` 互补：那一条查「有节漏没漏覆盖」，这一条查「引了不存在的节」。
    """
    skill = _read("SKILL.md")
    region_m = re.search(r"(?ms)^## 参考资料加载条件表（唯一源点）.*?(?=^## |\Z)", skill)
    region = region_m.group(0) if region_m else ""
    have: dict[str, set[int]] = {}
    # 覆盖 references 下**所有** md（含 00-知识库总则、格局速查、独立审查协议等）——
    # 这些文件也在路由表里被引用，`_ref_files()` 只含 01–10，不够。
    all_refs = sorted((SKILL_ROOT / "references").glob("*.md"))
    for rf in all_refs:
        nums: set[int] = set()
        for ln in rf.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^#{2,3}\s*第([一二三四五六七八九十]+)节", ln.strip())
            if m:
                o = _ordinal(m.group(1))
                if o:
                    nums.add(o)
        have[rf.name] = nums

    bad: list[str] = []
    total = 0
    # ① 路由表：同一行里出现的 references/xx-*.md 与「第 N 节」必须对得上
    for ln in region.splitlines():
        if not ln.startswith("|"):
            continue
        files = {name for name in re.findall(r"references/([^`|\s]+\.md)", ln)}
        for tok in re.findall(r"第([一二三四五六七八九十]+)节", ln):
            n = _ordinal(tok)
            total += 1
            for f in files:
                if f in have and n and n not in have[f]:
                    bad.append(f"SKILL 路由表：引用 {f} 第{tok}节，但该篇没有这一节")
    # ② 篇内自述：只扫**自指**句子（本文件/本篇/最小必读/本文件共），避免误判跨篇引用
    for rf in all_refs:
        nums = have[rf.name]
        for i, ln in enumerate(rf.read_text(encoding="utf-8").splitlines(), 1):
            if not any(k in ln for k in ("本文件", "本篇", "最小必读", "本文件共")):
                continue
            stripped = re.sub(r"`?references/[^`\s，。]+`?", "", ln)
            # 否定句不算引用（「本文件没有第八节」这类更正说明）
            if any(k in ln for k in ("没有第", "不存在第", "无第", "曾写成", "多写了")):
                continue
            for tok in re.findall(r"第([一二三四五六七八九十]+)节", stripped):
                n = _ordinal(tok)
                total += 1
                if n and n not in nums:
                    bad.append(f"{rf.name}:{i} 自述引用第{tok}节，但该篇没有这一节")
    return {"total": total, "bad": bad}



def references_hygiene() -> dict:
    """v1.8.0：知识库自立化体检。

    口径变更（用户 2026-10-05）：知识库里**不留外链、不留来源出处**，陈述即规则本身；
    原来源清单/存疑未决移档到 `_archive/sources/`（可回查、**不参与加载**），
    来源可信度标签（`[共识]/[主流]/[分歧]/[单一来源]/[无可靠来源]/[内部推得]/[存疑]`）退役。

    返回 `{"http", "grade", "src_in_refs", "archive_files", "skill_mentions_sources",
            "skill_mentions_archive", "body_chars"}`。
    """
    refs_dir = SKILL_ROOT / "references"
    http: list[str] = []
    grade: list[str] = []
    for p in sorted(refs_dir.rglob("*.md")):
        txt = p.read_text(encoding="utf-8", errors="replace")
        for uri in NAMESPACE_URIS:                     # 命名空间不是外链
            txt = txt.replace(uri, "")
        n = len(re.findall(r"https?://", txt))
        if n:
            http.append(f"{p.name}×{n}")
        for m in re.finditer(r"\[([^\]\n]+)\]", txt):
            if any(g in m.group(1) for g in RETIRED_GRADES):
                grade.append(f"{p.name}:[{m.group(1)[:18]}]")
    archive = SKILL_ROOT / ARCHIVE_SOURCES
    skill = _read("SKILL.md")
    general = refs_dir / "00-知识库总则.md"
    missing_ptr = [p.name for p in _ref_files()
                   if "references/00-知识库总则.md" not in p.read_text(encoding="utf-8")]
    return {
        "http": http,
        "grade": sorted(set(grade)),
        "src_in_refs": (refs_dir / "sources").exists(),
        "archive_files": len(list(archive.glob("*.md"))) if archive.is_dir() else 0,
        "skill_mentions_sources": "references/sources" in skill,
        "skill_mentions_archive": "_archive" in skill,
        "body_chars": sum(len(p.read_text(encoding="utf-8")) for p in _ref_files()),
        "general_exists": general.is_file(),
        "general_sections": (len(re.findall(r"(?m)^##\s", general.read_text(encoding="utf-8")))
                             if general.is_file() else 0),
        "missing_ptr": missing_ptr,
        "general_routed": "references/00-知识库总则.md" in skill,
    }




def _block(text: str, head: str) -> str:
    """截出一个 `### 标题` 到下一个标题之间的块（找不到返回空串）。"""
    m = re.search(r"(?ms)^" + re.escape(head) + r".*?(?=^#{2,3} |\Z)", text)
    return m.group(0) if m else ""


def d5_report() -> dict:
    """v1.8.0（D5）：四处「纯条目块」必须逐条有「为什么／适用／失效」说明。

    判据是**编号一一对应**——表里有、说明里没有（或反过来）都算漂移。
    表格里的「怎么声明」不够用：D5 要的是每条讲清由来与失效条件（用户 2026-10-05 口径）。
    """
    problems: list[str] = []
    counts: dict[str, int] = {}

    def pair(name: str, text: str, row_pat: str, ent_pat: str) -> None:
        rows = set(re.findall(row_pat, text, re.M))
        ents = set(re.findall(ent_pat, text, re.M))
        counts[name] = len(ents)
        if rows != ents:
            problems.append(f"{name}：表 {len(rows)} 条 / 说明 {len(ents)} 条"
                            f"（不一致 {sorted(rows ^ ents)[:6]}）")

    t02 = _read("references/02-相位与容许度.md")
    pair("02 分歧", t02, r"^\|\s*(D\d+)\s*\|", r"^#{3,4}\s*(D\d+)\s*·")
    t04 = _read("references/04-次限.md")
    pair("04 误读", t04, r"^\|\s*(M\d+)\s*\|", r"^#{3,4}\s*(M\d+)\s*·")
    t07 = _read("references/07-宫主星与接纳互容.md")
    use_tbl = _block(t07, "### 7.6 常见误用清单")
    use_ent = _block(t07, "### 7.9 逐条说明：20 条误用为什么错")
    rows7 = set(re.findall(r"^\|\s*(\d+)\s*\|", use_tbl, re.M))
    ents7 = set(re.findall(r"^#{3,4}\s*误用\s*(\d+)\s*·", use_ent, re.M))
    counts["07 误用"] = len(ents7)
    if rows7 != ents7:
        problems.append(f"07 误用：表 {len(rows7)} 条 / 说明 {len(ents7)} 条"
                        f"（不一致 {sorted(rows7 ^ ents7)[:6]}）")
    # 07 的「分歧」四项与 7.5 索引五项也要各有说明（只数条数）
    counts["07 分歧"] = len(re.findall(r"(?m)^#{3,4}\s*分歧[一二三四]", t07))
    counts["07 索引"] = len(re.findall(
        r"(?m)^#{3,4}\s*(?:现代守护星|截夺宫|宫头末尾|接纳失效|互容是否)", t07))
    if counts["07 分歧"] < 4:
        problems.append(f"07 分歧说明只有 {counts['07 分歧']} 条（应 4 条）")
    if counts["07 索引"] < 5:
        problems.append(f"07 索引说明只有 {counts['07 索引']} 条（应 5 条）")

    t10 = _read("references/10-盘型选择与优先级.md")
    rows10 = re.findall(r"(?m)^\|\s*([^|]+?)\s*\|", "".join(
        _block(t10, f"### 3.{i} ") for i in (1, 2, 3)))
    rows10 = [r for r in rows10 if r and r != "盘型" and not set(r) <= set("- :")]
    ents10 = [e.strip() for e in re.findall(r"(?m)^#{4}\s*(.+)$", _block(t10, "### 3.4 "))]
    counts["10 盘型"] = len(ents10)
    miss = [r for r in rows10 if not any(e.startswith(r) for e in ents10)]
    if miss:
        problems.append(f"10 盘型：这些行没有对应说明 {miss[:6]}")
    if len(rows10) != len(ents10):
        problems.append(f"10 盘型：表 {len(rows10)} 行 / 说明 {len(ents10)} 条")
    return {"problems": problems, "counts": counts}


def index_report() -> dict:
    """v1.8.0：规则编号注册表 + 锚点体检（唯一实现 `lib/anchors.py`）。

    - 四族编号（AR/WF/PR/GK）齐备、GK 与 `lib/patterns.py` 一致
    - 每行「定义源」里的锚点/文件**真实存在**（指到空房子比不写更坏）
    - `scripts/**/*.py` 与 `references/**/*.md` 里出现的**每一个锚点**都必须可解析
    """
    from lib import anchors  # noqa: PLC0415（脚本内延迟导入，避免测试收集时循环）

    problems: list[str] = []
    idx = _read("references/rule-index.md")
    fams: dict[str, list[str]] = {}
    for p in ("AR", "WF", "PR", "GK"):
        fams[p] = re.findall(rf"\b{p}-(\d{{2}})\b", idx)
    counts = {k: len(set(v)) for k, v in fams.items()}
    if counts["AR"] < 12:
        problems.append(f"AR 段只有 {counts['AR']} 条（应 ≥12）")
    if counts["WF"] < 12:
        problems.append(f"WF 段只有 {counts['WF']} 条（应 ≥12）")
    if counts["PR"] < 15:
        problems.append(f"PR 段只有 {counts['PR']} 条（应 ≥15）")
    if sorted(f"GK-{n}" for n in fams["GK"]) != [f"GK-{i:02d}" for i in range(1, 9)]:
        problems.append(f"GK 段不是 GK-01…GK-08：{sorted(fams['GK'])}")
    # 每行的「定义源」必须指得实
    for row in idx.splitlines():
        if not row.startswith("|"):
            continue
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        if len(cells) < 4 or cells[0] in ("ID",) or set(cells[0]) <= set("-: "):
            continue
        src = cells[3]
        for m in re.finditer(r"references/(\d\d)-[^`\s]*\.md\s*§\s*([0-9]+)(?:\.([0-9]+))?", src):
            num, sec, sub = m.group(1), int(m.group(2)), m.group(3)
            ok_src = (anchors.resolve(f"{num}-{sec}.{sub}") if sub is not None
                      else anchors.resolve_section(num, sec))
            if not ok_src:
                problems.append(f"{cells[0]} 定义源小节不存在：{num} § {sec}"
                                + (f".{sub}" if sub else ""))
        for m in re.finditer(r"`([^`]+\.(?:py|md|json))`", src):
            if not (SKILL_ROOT / m.group(1)).exists():
                problems.append(f"{cells[0]} 定义源文件不存在：{m.group(1)}")
    # 锚点：脚本与知识库里的都必须可解析
    bad: list[str] = []
    for p in sorted((SKILL_ROOT / "scripts").rglob("*.py")):
        if p.name == "anchors.py":
            continue
        bad += [f"{p.name}:{a}" for a in anchors.problems(p.read_text(encoding="utf-8"))]
    for p in sorted((SKILL_ROOT / "references").rglob("*.md")):
        bad += [f"{p.name}:{a}" for a in anchors.problems(p.read_text(encoding="utf-8"))]
    problems += [f"锚点不存在：{x}" for x in dict.fromkeys(bad)]
    return {"problems": problems, "counts": counts,
            "ids": counts and {k: len(v) for k, v in fams.items()},
            "anchors_in_code": len(anchors.found(
                "\n".join(p.read_text(encoding="utf-8")
                          for p in sorted((SKILL_ROOT / "scripts").rglob("*.py")))))}


def requirements_pins() -> dict[str, str]:
    text = _read("requirements.txt")
    return {m.group(1).lower(): m.group(2)
            for m in re.finditer(r"(?m)^\s*([A-Za-z0-9_.\-]+)\s*==\s*([0-9][^\s#]*)",
                                 text)}


def collect() -> list[Check]:
    skill = _read("SKILL.md")
    readme = _read("README.md")
    changelog = _read("CHANGELOG.md")
    trouble = _read("docs/troubleshooting.md")
    pins = requirements_pins()
    version = skill_version()
    checks: list[Check] = []

    v = f"v{version}"

    # ---- 版本：唯一权威在 SKILL.md，其它地方必须跟它一致
    checks.append(_mk("版本 / CHANGELOG 顶部条目", v,
                      _search(r"(?m)^##\s+(v\d+\.\d+\.\d+)", changelog),
                      "CHANGELOG.md 第一个 `## vX.Y.Z` 标题"))
    checks.append(_mk("版本 / README 当前版本", v,
                      _search(r"当前版本[：:]?\s*\**\s*(v\d+\.\d+\.\d+)", readme),
                      "README.md 的「当前版本」行（冒号可有可无）"))
    checks.append(_bool(
        "版本 / SKILL.md 声明自己是唯一权威",
        "SKILL.md 里出现「唯一权威」+「metadata.version」",
        "唯一权威" if "唯一权威" in skill else None,
        "SKILL.md 版本段", "唯一权威" in skill and "metadata.version" in skill))

    # ---- v1.18.1：README **不再承载内部待办清单**（只在开头交代定位与版本）。
    # 能力现状的唯一权威是 `references/10` §7.1 的支持现状表；README 里再挂一份待办清单，
    # 只会在两处各说各话（v1.11.0–v1.18.0 期间就是一份可勾选清单）。
    checks.append(_bool(
        "README / 不再挂内部待办清单（能力现状以 references/10 §7.1 为准）",
        "README 不含「待补」清单与 `- [ ]` 勾选框",
        ("仍含「待补」字样" if "待补" in readme else
         "仍含 `- [ ]` 勾选框" if "- [ ]" in readme else None),
        "README.md", "待补" not in readme and "- [ ]" not in readme))
    _ref10 = _read("references/10-盘型选择与优先级.md")
    checks.append(_bool(
        "能力现状 / 时空次限已接入，组合次限与马盘仍未接入",
        "references/10 §7.1 登记各自的真实状态",
        "缺登记" if not all(x in _ref10 for x in ("时空次限（给年份才出）", "组合次限", "马盘")) else None,
        "references/10-盘型选择与优先级.md",
        all(x in _ref10 for x in ("时空次限（给年份才出）", "组合次限", "马盘"))))
    _syn = _read("scripts/synastry.py")
    for rel, token in (("references/10-盘型选择与优先级.md", "时空次限 ↔ 时空盘本命"),
                       ("references/05-合盘.md", "时空次限 ↔ 时空盘本命"),
                       ("scripts/lib/composite_progression.py", "时空次限 ↔ 时空盘本命"),
                       ("README.md", "--start-year 2027 --end-year 2029"),
                       ("SKILL.md", "--start-year 2027 --end-year 2029"),
                       ("scripts/lib/layers.py", "--start-year <起年> --end-year <止年>"),
                       ("scripts/lib/product_check.py", "composite_progression"),
                       ("docs/maintenance.md", "composite_progression.py"),
                       ("docs/audit/交付说明.md", "composite_progression")):
        checks.append(_bool(f"时空次限 / {rel} 已同步", token,
                            token if token in _read(rel) else None, rel,
                            token in _read(rel)))
    checks.append(_bool("时空次限 / CLI 成对年份参数", "两个参数均存在",
                        "两个参数均存在" if all(x in _syn for x in ('--start-year', '--end-year')) else None,
                        "scripts/synastry.py", all(x in _syn for x in ('--start-year', '--end-year'))))
    _prog = _read("scripts/lib/composite_progression.py")
    checks.append(_bool("时空次限 / 十大行星位置与误差排序", "POINTS 与 sorted 均接线",
                        "POINTS 与 sorted 均接线" if "for key in POINTS" in _prog
                        and "tight = sorted" in _prog else None,
                        "scripts/lib/composite_progression.py",
                        "for key in POINTS" in _prog and "tight = sorted" in _prog))
    checks.append(_bool("时空次限 / 05-7.2 锚点真实存在", "05-7.2 可解析",
                        "05-7.2 可解析" if "### 7.2 时空次限" in _read("references/05-合盘.md")
                        and '"05-7.2"' in _prog else None,
                        "references/05-合盘.md ↔ scripts/lib/composite_progression.py",
                        "### 7.2 时空次限" in _read("references/05-合盘.md")
                        and '"05-7.2"' in _prog))

    # ---- 引擎版本：文档声明 vs requirements 钉子
    checks.append(_mk("引擎 / kerykeion（SKILL.md ↔ requirements.txt）",
                      pins.get("kerykeion"),
                      _search(r"Kerykeion\s+(\d+\.\d+\.\d+)", skill),
                      "SKILL.md 数据可信度段"))
    checks.append(_mk("引擎 / libephemeris（SKILL.md ↔ requirements.txt）",
                      pins.get("libephemeris"),
                      _search(r"libephemeris`?\s*(\d+\.\d+\.\d+)", skill),
                      "SKILL.md 数据可信度段"))
    checks.append(_mk("引擎 / pyswisseph（SKILL.md ↔ requirements.txt）",
                      pins.get("pyswisseph"),
                      _search(r"Ephemeris\s+(\d+(?:\.\d+)+)", skill),
                      "SKILL.md 数据可信度段"))

    # ---- 分块参数
    checks.append(_mk("分块 / 年数（SKILL.md ↔ ephemeris.BLOCK_YEARS）",
                      str(ephemeris.BLOCK_YEARS),
                      _search(r"按\s*(\d+)\s*年分块", skill),
                      "SKILL.md 其它参数表"))
    checks.append(_mk("分块 / 单块天数（SKILL.md ↔ ephemeris.BLOCK_DAYS）",
                      str(ephemeris.BLOCK_DAYS),
                      _search(r"上限\s*(\d+)\s*天", skill),
                      "SKILL.md 其它参数表"))

    # ---- 容许度
    lum = _search(r"日月容许度\s*(\d+)°", skill)
    other = _search(r"其余\s*(\d+)°", skill)
    checks.append(_mk("容许度 / 日月（SKILL.md ↔ contexts.ORB_LUM）",
                      f"{contexts.ORB_LUM:g}", lum, "SKILL.md 合盘口径段"))
    checks.append(_mk("容许度 / 其余（SKILL.md ↔ contexts.ORB_OTHER）",
                      f"{contexts.ORB_OTHER:g}", other, "SKILL.md 合盘口径段"))

    # ---- 自检阈值
    checks.append(_mk("自检阈值 / 主行星宫头（SKILL.md ↔ selfcheck）",
                      f"{selfcheck.MAIN_TOL_ARCMIN:g}",
                      _search(r"主行星/宫头\s*≤\s*([\d.]+)\s*角分", skill),
                      "SKILL.md 数据可信度段"))
    checks.append(_mk("自检阈值 / 凯龙（SKILL.md ↔ selfcheck）",
                      f"{selfcheck.CHIRON_TOL_ARCMIN:g}",
                      _search(r"凯龙\s*≤\s*([\d.]+)\s*角分", skill),
                      "SKILL.md 数据可信度段"))

    # ---- 点位与相位集合
    checks.append(_bool("点位 / 14 点（contexts.KEY_CN）", "14",
                        str(len(contexts.KEY_CN)),
                        "SKILL.md 合盘口径段",
                        len(contexts.KEY_CN) == 14
                        and "十大行星" in skill and "北交点" in skill))
    minor_cn = {report.ASPECT_CN.get(k, k) for k, _ in contexts.MINOR}
    checks.append(_bool(
        "相位 / 次相位集合（contexts.MINOR ↔ SKILL.md）",
        "SKILL.md 同时提到 " + "/".join(sorted(minor_cn)),
        "/".join(sorted(minor_cn)),
        "SKILL.md 合盘口径段",
        all(cn in skill for cn in minor_cn)))

    # ---- 星历文件字节数（troubleshooting 里写死的三行）
    for fname, size in ephemeris.EPHE_FILES.items():
        checks.append(_mk(f"星历 / {fname} 字节数（troubleshooting ↔ EPHE_FILES）",
                          str(size),
                          _search(rf"{re.escape(fname)}\s+(\d+)\s*B", trouble),
                          "docs/troubleshooting.md 冷装段"))

    # ---- 产物目录（v1.10.0）：--outdir 可选，不给时默认落桌面产出目录；**三个入口都必须
    #      走 inputs.resolve_outdir()**（口径单一），且不再引用已删除的任务目录协议。
    for script, rel in ((_read("scripts/chart.py"), "scripts/chart.py"),
                        (_read("scripts/forecast.py"), "scripts/forecast.py"),
                        (_read("scripts/synastry.py"), "scripts/synastry.py")):
        checks.append(_bool(
            f"产物目录 / {rel} 走 resolve_outdir（不给就近桌面默认）",
            'resolve_outdir(',
            'resolve_outdir(' if 'resolve_outdir(' in script else None,
            rel, 'resolve_outdir(' in script))
        checks.append(_bool(
            f"产物目录 / {rel} 的 --outdir 不再是硬盘要求",
            'ap.add_argument("--outdir", default=None',
            'ap.add_argument("--outdir", default=None'
            if 'ap.add_argument("--outdir", default=None' in script else None,
            rel, 'ap.add_argument("--outdir", default=None' in script))
        checks.append(_bool(
            f"产物目录 / {rel} 不再引用已删除的任务目录协议",
            "无 case_dir / create_temp_case / finalize_case",
            "clean" if not any(t in script for t in
                               ("case_dir", "create_temp_case", "finalize_case")) else "❌ 仍有残留",
            rel, not any(t in script for t in
                         ("case_dir", "create_temp_case", "finalize_case"))))
    for dead in ("scripts/case.py", "scripts/lib/case_dir.py", "tests/test_case_dir.py"):
        checks.append(_bool(f"产物目录 / 已删除的协议文件 {dead} 不该复活",
                            "文件不存在", "缺失" if not (SKILL_ROOT / dead).exists() else "❌ 又出现了",
                            dead, not (SKILL_ROOT / dead).exists()))
    # 桌面覆盖点必须**harness 中立**：不许出现钉死某个 harness 的名字（如 ZCODE_/CODEX_/CLAUDE_）
    inputs_src = _read("scripts/lib/inputs.py")
    harness_hits = [t for t in ("ZCODE_", "CODEX_", "CLAUDE_", "CURSOR_", "DEEPSEEK_")
                    if t in inputs_src]
    checks.append(_bool("产物目录 / 桌面覆盖点是 harness 中立的（非某家专名）",
                        "ASTRO_CHART_DESKTOP / XDG_DESKTOP_DIR",
                        "、".join(harness_hits) if harness_hits else "OK",
                        "scripts/lib/inputs.py::desktop_dir",
                        not harness_hits and "ASTRO_CHART_DESKTOP" in inputs_src
                        and "XDG_DESKTOP_DIR" in inputs_src))
    for doc, rel in ((skill, "SKILL.md"), (readme, "README.md")):
        # 允许一行**解释为什么删掉**的说明（含「旧版」字样），其余一律不许再提这套协议
        body = "\n".join(ln for ln in doc.splitlines() if "旧版" not in ln)
        bad = re.search(r"临时名|任务文件夹协议", body)
        checks.append(_bool(f"产物目录 / {rel} 不再提「临时名/任务文件夹协议」",
                            "无这类说法（解释性的一行除外）", "❌ 仍提到" if bad else "clean",
                            rel, bad is None))

    # ---- v1.6.0（D8 / F-13）：**看守面必须扩到「代码里的用户可见文本」**。
    # v1.5.0 的排除判据只扫 SKILL.md / README，于是三个入口仍把「未通过则任务停在临时名上」
    # 写进每一份 07-独立校验.md——用户拿到的文本没人守。这就是文档腐烂的机制性原因。
    USER_TEXT_FILES = ("scripts/chart.py", "scripts/forecast.py", "scripts/synastry.py",
                       "scripts/lib/layers.py", "scripts/lib/verdicts.py",
                       "scripts/lib/narrative.py", "scripts/lib/report_render.py")
    banned_user_text = ("临时名", "任务文件夹协议", "复审", "重新委派")
    for rel in USER_TEXT_FILES:
        src = _read(rel)
        hit = re.search("|".join(banned_user_text), src)
        checks.append(_bool(
            f"用户可见文本 / {rel} 不再出现已删协议或复审语义",
            "无 临时名 / 任务文件夹协议 / 复审 / 重新委派",
            "clean" if not hit else f"❌ {hit.group(0)}",
            rel, hit is None))

    # ---- v1.6.0（C7 的机器守卫）：本命口径不许再写成 8°/6°。
    # 8°/6° 只属于 lib/contexts.py 的合盘/敏感度路径；附论口径表与 06 报告口径边界
    # 都曾被写成「本命 日月 8°/其余 6°」（F-05：要求随每份报告打印的错误技术前提）。
    apx = _read("scripts/lib/layers.py")
    natal_orb_claim = re.search(r"本命[^\n]{0,60}?8\s*°", apx)
    checks.append(_bool(
        "口径 / 附论口径表不把合盘 8°/6° 写成本命口径",
        "layers.appendix_md 按 kind 分支，本命标「引擎默认」",
        "❌ 仍把 8° 写成本命口径" if natal_orb_claim else "clean",
        "scripts/lib/layers.py", natal_orb_claim is None))
    ref06 = _read("references/06-报告口径与边界.md")
    checks.append(_bool(
        "口径 / references/06 不再断言「本 skill 固定日月 8°、其余 6°」",
        "分产出声明（本命=引擎默认；合盘/敏感度=8°/6°）",
        "clean" if "固定日月 8°、其余 6°" not in ref06 else "❌ 仍有绝对化断言",
        "references/06-报告口径与边界.md", "固定日月 8°、其余 6°" not in ref06))

    # ---- v1.6.0（A 线）：报告脚本化与 schema 的存在性
    checks.append(_bool("报告 / scripts/generate_report.py 存在",
                        "存在", "generate_report.py"
                        if (SCRIPTS / "generate_report.py").is_file() else None,
                        "scripts/", (SCRIPTS / "generate_report.py").is_file()))
    checks.append(_bool("报告 / references/html-report-guide.md 存在",
                        "存在",
                        "html-report-guide.md"
                        if (SKILL_ROOT / "references" / "html-report-guide.md").is_file() else None,
                        "references/",
                        (SKILL_ROOT / "references" / "html-report-guide.md").is_file()))
    checks.append(_bool("报告 / references/独立审查协议.md 存在",
                        "存在",
                        "独立审查协议.md"
                        if (SKILL_ROOT / "references" / "独立审查协议.md").is_file() else None,
                        "references/",
                        (SKILL_ROOT / "references" / "独立审查协议.md").is_file()))
    report_data = _read("scripts/lib/report_render.py")
    checks.append(_bool("报告 / schema 常量与渲染器同源",
                        'REPORT_SCHEMA = "astro-chart/report/1"',
                        'REPORT_SCHEMA = "astro-chart/report/1"'
                        if 'REPORT_SCHEMA = "astro-chart/report/1"' in report_data else None,
                        "scripts/lib/report_render.py",
                        'REPORT_SCHEMA = "astro-chart/report/1"' in report_data))
    checks.append(_bool("报告 / 三个入口都接上 --republish-layers（F-20 的重渲染入口）",
                        "三个入口各一次",
                        "、".join(r for r in ("scripts/chart.py", "scripts/forecast.py",
                                              "scripts/synastry.py")
                                  if "--republish-layers" in _read(r)) or None,
                        "scripts/{chart,forecast,synastry}.py",
                        all("--republish-layers" in _read(r)
                            for r in ("scripts/chart.py", "scripts/forecast.py",
                                      "scripts/synastry.py"))))
    checks.append(_bool("报告 / 07 的独立审查结论小节由渲染器统一提供（B2 落盘槽位）",
                        "report_render.REVIEW_HEADING",
                        "REVIEW_HEADING" if "REVIEW_HEADING" in report_data else None,
                        "scripts/lib/report_render.py",
                        "REVIEW_HEADING" in report_data))

    # ---- 许可证三方一致
    prov_license = report.provenance({}, {}, None, {})["license"]["skill"]
    checks.append(_mk("许可证 / frontmatter ↔ _provenance.license.skill",
                      skill_license(), prov_license,
                      "SKILL.md frontmatter ↔ lib/report.py"))
    lic_file = SKILL_ROOT / "LICENSE"
    head = lic_file.read_text(encoding="utf-8", errors="replace")[:2000] if lic_file.is_file() else ""
    # 许可证全文里不会出现缩写 "AGPL"，只会写全称
    has_agpl = "AFFERO GENERAL PUBLIC LICENSE" in head.upper()
    checks.append(_bool("许可证 / LICENSE 文件存在且是 AGPL 全文",
                        "存在且含 AFFERO GENERAL PUBLIC LICENSE",
                        "AFFERO GENERAL PUBLIC LICENSE" if has_agpl else None,
                        "LICENSE", lic_file.is_file() and has_agpl))

    # ---- 发布入口存在（②）
    rc = SCRIPTS / "release_check.py"
    checks.append(_bool("发布入口 / scripts/release_check.py 存在",
                        "存在", rc.name if rc.is_file() else None,
                        "scripts/", rc.is_file()))

    # ---- 流年 CSV 的列：文档不许写错（曾写「含入相/出相」，实际没有那列）
    import forecast as forecast_mod
    cols = ",".join(forecast_mod.EVENT_COLUMNS)
    for where, text in (("SKILL.md", skill), ("README.md", readme)):
        checks.append(_bool(
            f"流年 CSV 列 / {where} 与 forecast.EVENT_COLUMNS 一致",
            cols, cols if cols in text else None, where, cols in text))

    # ---- 解读层口径总表必须还在（它是「不是一套 orb 走天下」的唯一说明）
    checks.append(_bool(
        "口径 / SKILL.md 保留「各产物的相位口径」表",
        "存在", "各产物的相位口径" if "各产物的相位口径" in skill else None,
        "SKILL.md 第 3 层", "各产物的相位口径" in skill))

    # ---- 第 5 层强制加载路由表指向的 references 必须真实存在
    #      （防「文档指向不存在的知识文件」——那种文档比没有更坏）
    #      v1.8.0：知识库只剩 `references/` 顶层的 10 篇 + 3 篇规程（sources/ 已移档）
    routed = re.findall(r"`references/((?:sources/)?[0-9A-Za-z\u4e00-\u9fa5\-/]+\.md)`", skill)
    missing = [f for f in dict.fromkeys(routed) if not (SKILL_ROOT / "references" / f).is_file()]
    checks.append(_bool(
        "解读层 / 路由表里的 references 文件都存在",
        f"{len(set(routed))} 个文件都在",
        "缺失: " + ", ".join(missing) if missing else f"{len(set(routed))} 个都在",
        "SKILL.md 第 5 层 ↔ references/", not missing and bool(routed)))

    # ---- 退出码契约：SKILL.md 的处置表必须与 lib/exitcodes.py 逐码一致
    #      （终审实测的教训：原先 exitcodes.py 声称「本表由检查脚本核对」，
    #        但脚本里 0 处引用它——声称的机器校验根本不存在。）
    from lib import exitcodes
    for code in (exitcodes.OK, exitcodes.FAIL, exitcodes.ENV, exitcodes.INPUT):
        label = f"{code} {exitcodes.NAME[code]}"
        checks.append(_bool(f"退出码 / SKILL.md 列出「{label}」", label,
                            label if label in skill else None,
                            "SKILL.md 非 0 退出码处置表", label in skill))
        meaning = exitcodes.MEANING[code]
        checks.append(_mk(f"退出码 / 「{label}」的含义与 exitcodes 一致", meaning,
                          meaning if meaning in skill else None,
                          "SKILL.md 非 0 退出码处置表"))

    # ---- 产物清单：这两个产物最容易被漏写（终审 N6）
    for token, where in (("_llm_report.md", "chart.py 的第 5 个产物"),
                         ("流年相位_日月水金细相位.csv", "forecast 的细相位 CSV")):
        checks.append(_bool(f"产物清单 / SKILL.md 写明 {token}", token,
                            token if token in skill else None,
                            f"SKILL.md 第 3 层（{where}）", token in skill))

    # ---- 本命相位实测最大 orb：文档里的三个数字必须与基线 fixture 一致
    import json as _json
    for who in ("本人", "叶", "张"):
        p = SKILL_ROOT / "tests" / "baseline" / "charts" / who / f"{who}_params.json"
        try:
            asp = _json.loads(p.read_text(encoding="utf-8"))["aspects"]
            mx = f"{max(a['orb'] for a in asp):.2f}"
        except (OSError, ValueError, KeyError, TypeError):
            mx = None
        checks.append(_bool(
            f"口径 / {who} 的最大 orb {mx}° 出现在 SKILL.md",
            mx, mx if mx and mx in skill else None,
            f"SKILL.md 口径总表 ↔ tests/baseline/charts/{who}",
            bool(mx) and mx in skill))

    # ---- 目录职责（v1.1.2 重排）：references/ = 解读知识、docs/ = 维护材料。
    #      两个目录都得在，且 SKILL.md 不许再指向已经搬走的旧路径。
    for rel in ("docs/maintenance.md", "docs/api-notes.md", "docs/troubleshooting.md"):
        p = SKILL_ROOT / rel
        checks.append(_bool(f"文档结构 / {rel} 存在", rel,
                            rel if p.is_file() else None,
                            "docs/（维护材料）", p.is_file()))
    for stale in ("references/troubleshooting.md", "references/api-notes.md"):
        checks.append(_bool(f"文档结构 / SKILL.md 不再指向旧路径 {stale}",
                            "无引用",
                            "仍有引用" if stale in skill else None,
                            "SKILL.md 参考文档段", stale not in skill))

    # ---- v1.2.0 古典技法：references 07–10 必须存在、进路由表，且关键口径与代码一致。
    ref_requirements = {
        "references/07-宫主星与接纳互容.md": ("古典庙主", "埃及界", "Lilly", "生效",
                                            "参与主不计分", "triplicity_rows"),
        "references/08-应期与断事.md": ("75 年", "阿布·马谢尔", "真实太阳弧",
                                       "年 ÷ 12", "0.98564733"),
        "references/09-断语模板与判断流程.md": ("反证条件", "references/08"),
        "references/10-盘型选择与优先级.md": ("本版未接入", "三限", "马盘", "6.3.1",
                                            "SYNODIC_MONTH"),
        "references/11-sect昼夜与得宗派.md": ("hayz", "阳性星座", "夜盘"),
        "references/12-almuten与生命点.md": ("五生命点", "Almuten", "出生前朔望"),
        "references/13-围攻与传光.md": ("围攻", "传递", "收集"),
        "references/14-气质与体液.md": ("体液", "加总分"),
        "references/03-行运.md": ("留与逆行段", "转逆", "转顺"),
    }
    for rel, tokens in ref_requirements.items():
        p = SKILL_ROOT / rel
        ok_exists = p.is_file()
        checks.append(_bool(f"古典技法 / {rel} 存在", "存在",
                            rel if ok_exists else None, "references/", ok_exists))
        short = rel.split("/")[-1]
        checks.append(_bool(f"路由表 / SKILL.md 列出 {short}", "已列",
                            short if rel in skill else None,
                            "SKILL.md 第 5 层强制加载路由表", rel in skill))
        if ok_exists:
            text = _ref_text(rel)          # v1.8.0：token 一律在正文里（外挂已移出）
            for token in tokens:
                checks.append(_bool(f"古典技法 / {short} 含「{token}」", "含",
                                    token if token in text else None, rel, token in text))

    # 口径常量必须写在代码里（改口径就要改这里，改不动就说明口径被藏了）
    for rel, decl, why in (
        ("scripts/lib/timing.py", 'SOLAR_ARC_METHOD = "true_solar_arc_longitude"',
         "太阳弧用真实太阳弧·黄经度量"),
        ("scripts/lib/timing.py", 'FIRDARIA_NODE_POLICY = "abu_mashar"',
         "法达采用阿布·马谢尔版（交点 70–75）"),
        ("scripts/lib/timing.py", 'NAIBOD_PER_YEAR = 0.98564733',
         "Naibod 常量（仅作对照）"),
        ("scripts/lib/dignity.py", 'RECEPTION_OPERATIONAL_REQUIRES_ASPECT = True',
         "接纳「生效」要求两星之间有相位"),
        ("scripts/lib/dignity.py", 'LILLY_MR_BONUS = {"domicile": 5, "exaltation": 4}',
         "Lilly 互容计分（庙+5／旺+4）"),
        ("scripts/lib/dignity.py", 'TRIPLICITY_SYSTEM = "dorothean"',
         "三分性用 Dorothean 体系"),
        ("scripts/lib/dignity.py", 'TERMS_SYSTEM = "egyptian"',
         "界用埃及界"),
        ("scripts/lib/classical.py", "BESIEGE_ORB_DEG = 7.0",
         "围攻夹持夹角 7° 为强判（references/13 §1）"),
        ("scripts/lib/classical.py",
         'LILLY_SPEED_POINTS = {"fast": 2.0, "slow": -2.0, "average": 0.0}',
         "Lilly 偶然尊贵表：偏快 +2／偏慢 −2"),
        ("scripts/lib/classical.py", "ASC_EARLY_DEG = 15.0",
         "气质主档取上升星座（前 15° 最明确，references/14 §2）"),
        ("scripts/lib/classical.py", "DIURNAL_PLANETS = (\"Sun\", \"Jupiter\", \"Saturn\")",
         "派系成分：日派＝日/木/土，夜派＝月/金/火（references/11 §2）"),
        ("scripts/lib/returns.py", 'return_type="Lunar"',
         "月返取引擎的 Lunar 返回类型（references/10 §3.4 月返条）"),
        ("scripts/lib/returns.py", "RETURN_KINDS",
         "日返/月返的标题与有效期只在类型表里写一份"),
        ("scripts/lib/relocated.py", 'INVARIANT_CN = "行星黄经不变"',
         "重置盘的核心口径：行星黄经不变（references/10 §3.4 重置盘条）"),
        ("scripts/lib/timing.py", 'STATION_CN = {"SR": "转逆", "SD": "转顺"}',
         "留的类型口径：SR＝转逆、SD＝转顺（references/03 §4.3）"),
        ("scripts/lib/dignity.py", "def triplicity_rows",
         "三分性主星落盘到每颗星（references/07 §8.1）"),
        ("scripts/lib/composite.py", "MAX_ELONGATION",
         "抽象盘「不可能位置」的判据（水星/金星与太阳的最大距角，references/05 §7.1）"),
        ("scripts/lib/composite_progression.py", "TIGHT_ORB = 1.0",
         "时空次限紧容许度 1.0°（references/10 §5.1）"),
        ("scripts/lib/composite_progression.py", "FACT_ORB = 3.0",
         "时空次限引擎事实层容许度 3.0°（references/05 §7.2）"),
        ("scripts/lib/tertiary.py", "SYNODIC_MONTH = 29.530588853",
         "三限换算的朔望月常量（references/10 §6.3.1）"),
        ("scripts/lib/tertiary.py", 'TERTIARY_SYSTEM = "T1"',
         "三限主用 T I（references/10 §6.3.1 第 1 条）"),
        ("scripts/lib/tertiary.py", "TROPICAL_MONTH = 27.32158218",
         "月长分歧的另一套通行口径（回归月）也写死在代码里（references/10 §6.3.1 第 2 条）"),
    ):
        src = _read(rel)
        checks.append(_bool(f"口径 / {why}", decl, decl if decl in src else None, rel,
                            decl in src))

    # 报告段标题必须两处一致（渲染层印的 = 产物闸门查的），否则闸门会误报
    # v1.12.0：日返段标题在 `lib/solar_return.py`（它复用 render_classical 的标题风格），
    # v1.13.0：该文件改名为 `lib/returns.py`（日返 + 月返同处），
    # v1.14.0：重置盘段标题在 `lib/relocated.py`，所以「渲染层」这一侧取三者的并集。
    rc_src, pc_src = _read("scripts/lib/render_classical.py"), _read("scripts/lib/product_check.py")
    rc_src = (rc_src + _read("scripts/lib/returns.py")
              + _read("scripts/lib/relocated.py")
              + _read("scripts/lib/composite.py")
              + _read("scripts/lib/composite_progression.py")
              + _read("scripts/lib/tertiary.py"))
    for title in ("宫主星与接纳互容（古典技法）",
                  "应期节点（主星限·月限·法达·太阳弧·ZR·主限）",
                  "古典判定（得宗派·生命主·气质）",
                  "古典判定（围攻·传光·东西方与速度·月亮空亡）",
                  "太阳返照盘（逐年）",
                  "月亮返照盘（逐月）",
                  "重置盘（relocated）",
                  "留与逆行段（行运）",
                  "组合盘（中点盘）",
                  "时空盘（Davison）",
                  "时空次限（Davison 的次限）",
                  "三限（tertiary progression）",
                  "断语模板索引"):
        checks.append(_bool(f"报告段 / 标题两处一致：{title}", "一致",
                            title if (title in rc_src and title in pc_src) else None,
                            "render_classical.py ↔ product_check.py",
                            title in rc_src and title in pc_src))

    # ---- v1.3.0 分层交付：清单与键名的单一权威在 lib/layers.py，
    #      产物闸门必须**导入**它而不是另写一份；README/SKILL 必须登记新产物。
    layers_src = _read("scripts/lib/layers.py")
    for decl, why in (
        ("LAYERED_STEPS_FORECAST = STEP_ORDER", "分层：forecast 的 8 步清单"),
        ('LAYERED_STEPS_CHART = ("01", "04", "06", "07", "08")', "分层：chart 的 5 步清单"),
        ('LAYERED_COMMON = (TOC_FILE, APPENDIX_FILE, DATA_FILE, HTML_FILE)', "分层：公共产物"),
    ):
        checks.append(_bool(f"分层 / {why}", decl, decl if decl in layers_src else None,
                            "scripts/lib/layers.py", decl in layers_src))
    for decl in ('OUTPUT_BLOCK_KEYS = ("本步：", "数据来源：", "已加载 references：", "门禁自检：")',
                 'DATA_SCHEMA = SCHEMA',
                 'SCHEMA = "astro-chart/data/1"'):
        checks.append(_bool(f"分层 / 常量 {decl.split(' =')[0]}", decl,
                            decl if decl in layers_src else None,
                            "scripts/lib/layers.py", decl in layers_src))
    pc_src2 = _read("scripts/lib/product_check.py")
    checks.append(_bool("分层 / 产物闸门从 layers 导入清单（不另写一份）",
                        "from lib.layers import", 
                        "from lib.layers import" if "from lib.layers import" in pc_src2 else None,
                        "lib/product_check.py", "from lib.layers import" in pc_src2))
    for doc, rel in ((skill, "SKILL.md"), (readme, "README.md")):
        for token in ("00-目录.md", "chart-data.json", "report.html"):
            checks.append(_bool(f"分层 / {rel} 登记 {token}", "已登记",
                                token if token in doc else None, rel, token in doc))
    checks.append(_bool("分层 / SKILL.md 说明分步模板含四键", "【本节·输出】",
                        "【本节·输出】" if "【本节·输出】" in skill else None,
                        "SKILL.md 第 7 层", "【本节·输出】" in skill))

    # ---- v1.3.0 终审后追加：合盘也要分层（否则与排盘/推运不一致）
    checks.append(_bool("分层 / 合盘分步清单（LAYERED_STEPS_SYNASTRY）",
                        'LAYERED_STEPS_SYNASTRY = ("01", "02", "03", "04", "05", "06")',
                        None, "scripts/lib/layers.py",
                        'LAYERED_STEPS_SYNASTRY = ("01", "02", "03", "04", "05", "06")' in layers_src))
    checks.append(_bool("分层 / 合盘用哪套 references（REF_GUIDE_SYNASTRY）",
                        "REF_GUIDE_SYNASTRY",
                        "REF_GUIDE_SYNASTRY" if "REF_GUIDE_SYNASTRY" in layers_src else None,
                        "scripts/lib/layers.py", "REF_GUIDE_SYNASTRY" in layers_src))
    checks.append(_bool("分层 / 产物闸门也查合盘分层",
                        '_check_layered(d, rep, "synastry")',
                        None, "lib/product_check.py",
                        '_check_layered(d, rep, "synastry")' in pc_src2))
    checks.append(_bool("分层 / 跨目录可复现（paths 统一相对化）",
                        "paths: tuple = ()",
                        "paths: tuple = ()" if "paths: tuple = ()" in layers_src else None,
                        "scripts/lib/layers.py", "paths: tuple = ()" in layers_src))

    # ---- 宫位制：文档承诺的 id 必须与引擎实际接受的一致（终审 🟠3）
    inputs_src = _read("scripts/lib/inputs.py")
    checks.append(_bool("宫位制 / 有校验函数（非法 id → INPUT 而非裸 traceback）",
                        "def house_system(", "def house_system(" if "def house_system(" in inputs_src else None,
                        "scripts/lib/inputs.py", "def house_system(" in inputs_src))
    # 只解析 HOUSE_SYSTEMS 那个字典（别名的 `E` 不算清单成员）
    m = re.search(r"HOUSE_SYSTEMS\s*=\s*\{(.*?)\}", inputs_src, re.S)
    listed_ids = re.findall(r'"([A-Z])":', m.group(1)) if m else []
    checks.append(_bool("宫位制 / 清单里没有引擎不认的 E（E 只能做别名）",
                        "E 不在 HOUSE_SYSTEMS 里",
                        f"清单={listed_ids}" if "E" not in listed_ids else f"❌ 含 E：{listed_ids}",
                        "scripts/lib/inputs.py",
                        bool(listed_ids) and "E" not in listed_ids))
    for doc, rel in ((skill, "SKILL.md"), (readme, "README.md")):
        bad = re.search(r"等分\s*[（(]?\s*E", doc) or re.search(r"等分 E", doc)
        checks.append(_bool(f"宫位制 / {rel} 不再把等分写成 E",
                            "等分用 A（E 为别名）", "❌ 仍写等分 E" if bad else "无",
                            rel, bad is None))

    # ---- v1.4.0 城市 → 经纬度/时区（数据有来源、可复现；查不到要反问）
    cities_src = _read("scripts/lib/cities.py")
    data_tsv = SKILL_ROOT / "scripts" / "lib" / "city_data.tsv"
    checks.append(_bool("城市 / 数据文件存在", "scripts/lib/city_data.tsv",
                        "存在" if data_tsv.is_file() else None, "scripts/lib/city_data.tsv",
                        data_tsv.is_file()))
    if data_tsv.is_file():
        head = data_tsv.read_text(encoding="utf-8", errors="replace")[:800]
        rows = [l for l in data_tsv.read_text(encoding="utf-8", errors="replace").splitlines()
                if l and not l.startswith("#")]
        checks.append(_bool("城市 / 数据署名 GeoNames + CC BY 4.0", "头部写明来源与许可",
                            "GeoNames" if "GeoNames" in head else "❌ 缺", "city_data.tsv 头部",
                            "GeoNames" in head and "CC BY 4.0" in head))
        checks.append(_bool("城市 / 数据量 ≥ 3000 行", f"实际 {len(rows)}", f"{len(rows)} 行",
                            "city_data.tsv", len(rows) >= 3000))
    gen = SKILL_ROOT / "scripts" / "build_city_data.py"
    checks.append(_bool("城市 / 有可复现的生成脚本", "scripts/build_city_data.py",
                        "存在" if gen.is_file() else None, "scripts/build_city_data.py",
                        gen.is_file()))
    for token, why in (("def resolve(", "城市/经纬度/时区的合成入口"),
                       ("def lookup(", "查表入口"),
                       ("class NeedInput", "查不到时的反问通道"),
                       ("BEIJING_TZ", "北京时间假定的常量")):
        checks.append(_bool(f"城市 / {why}", token,
                            token if token in cities_src else None,
                            "scripts/lib/cities.py", token in cities_src))
    for rel in ("scripts/chart.py", "scripts/forecast.py"):
        src = _read(rel)
        checks.append(_bool(f"城市 / {rel} 支持只给 --city（--lat/--lng/--tz 可选）",
                            'ap.add_argument("--lat", type=float, default=None',
                            None, rel,
                            'ap.add_argument("--lat", type=float, default=None' in src))
        checks.append(_bool(f"城市 / {rel} 支持 --assume-beijing-time",
                            "--assume-beijing-time",
                            None, rel, "--assume-beijing-time" in src))
    for doc, rel in ((skill, "SKILL.md"), (readme, "README.md")):
        checks.append(_bool(f"城市 / {rel} 说明「只给 --city 即可」",
                            "--city", "--city" if "--city" in doc else None, rel,
                            "--city" in doc and "GeoNames" in doc))

    # ---- v1.5.0 断语层（报告不许只有星盘信息）
    vd = _read("scripts/lib/verdicts.py")
    nd = _read("scripts/lib/narrative.py")
    for token, why in (("INDUSTRY_LILLY", "行业表（Lilly）"),
                       ("GRADES = (", "吉凶等级刻度"),
                       ("EVENTS = {", "事件候选表"),
                       ("def report_section(", "报告正文入口")):
        checks.append(_bool(f"断语 / {why}（narrative）", token,
                            token if token in nd else None,
                            "scripts/lib/narrative.py", token in nd))
    for token, why in (("TOPICS: tuple[Topic, ...]", "主题表"),
                       ("def report_section(", "报告正文的【断语】节"),
                       ("def render(", "断语渲染"),
                       ("def _reading(", "人生层面的解读句"),
                       ("\\u4e94\\u6bb5" .replace("\\u4e94\\u6bb5", "P5 依据与反证"), "五段式标记")):
        checks.append(_bool(f"断语 / {why}", token, token if token in vd else None,
                            "scripts/lib/verdicts.py", token in vd))
    for token in ("自身与性情", "求财", "事业", "感情", "健康", "学业",
                  "家宅与家庭", "子女", "人际与贵人", "搬迁与迁移",
                  "出行与远行", "词讼与争议", "失物与寻回"):
        checks.append(_bool(f"断语 / 覆盖主题「{token}」", token,
                            token if token in vd else None, "scripts/lib/verdicts.py",
                            token in vd))
    for rel in ("scripts/chart.py", "scripts/forecast.py"):
        src = _read(rel)
        checks.append(_bool(f"断语 / {rel} 把断语接进报告",
                            "narrative_mod.report_section(",
                            None, rel, "narrative_mod.report_section(" in src))
    pc = _read("scripts/lib/product_check.py")
    checks.append(_bool("断语 / 产物闸门要求 06 含断语五段", "P1 取用神",
                        None, "lib/product_check.py", "P1 取用神" in pc))
    ref09 = _ref_text("references/09-断语模板与判断流程.md")
    checks.append(_bool("断语 / references/09 写明引擎已实现该模板", "lib/verdicts.py",
                        None, "references/09", "lib/verdicts.py" in ref09))
    for doc, rel in ((skill, "SKILL.md"), (readme, "README.md")):
        checks.append(_bool(f"断语 / {rel} 说清楚 06 是断语而非空骨架", "断语",
                            "断语" if "断语" in doc else None, rel, "断语" in doc))

    # ---- v1.5.0 产物缓存：键必须含源码指纹，否则会拿旧产物冒充新结果
    pc_src = _read("scripts/lib/product_cache.py")
    for token, why in (("def make_key(", "缓存键构造"),
                       ("def code_digest(", "源码指纹"),
                       ("MARKER = \".complete\"", "完整性标记"),
                       ("RUN_FILE = \"_run.json\"", "运行输出重放")):
        checks.append(_bool(f"产物缓存 / {why}", token, token if token in pc_src else None,
                            "scripts/lib/product_cache.py", token in pc_src))
    checks.append(_bool("产物缓存 / 键里确实混入了 code_digest()",
                        '"code": code_digest()',
                        None, "scripts/lib/product_cache.py",
                        '"code": code_digest()' in pc_src))
    conf = _read("tests/conftest.py")
    checks.append(_bool("产物缓存 / 测试有公共 cached_run", "def cached_run(",
                        None, "tests/conftest.py", "def cached_run(" in conf))
    md = _read("docs/maintenance.md")
    checks.append(_bool("产物缓存 / maintenance 写明键的构成", "源码指纹",
                        None, "docs/maintenance.md", "源码指纹" in md))

    # ---- 独立性：本 skill 不许引用别的 skill（用户 2026-10-04 明确要求）
    banned = ("六爻", "liuyao", "卦例", "摇卦", "占卦", "问卦", "paipan", "--from-json", "铁律")
    scanned = ["SKILL.md", "README.md", "CHANGELOG.md", "docs/maintenance.md",
               "docs/api-notes.md", "docs/troubleshooting.md", "scripts/product_check.py",
               "scripts/lib/product_check.py", "scripts/lib/layers.py",
               "scripts/lib/product_cache.py", "scripts/lib/console.py",
               "scripts/lib/exitcodes.py", "scripts/chart.py", "scripts/forecast.py",
               "scripts/synastry.py", "tests/test_layers.py", "tests/conftest.py"]
    hits: list[str] = []
    for rel in scanned:
        try:
            body = _read(rel)
        except OSError:
            continue
        for token in banned:
            if token in body:
                hits.append(f"{rel}:{token}")
    checks.append(_bool("独立性 / 全库不引用别的 skill（六爻/liuyao/卦例…）",
                        "0 处命中", "、".join(hits[:6]) if hits else "0 处",
                        "SKILL/README/CHANGELOG/docs/scripts/tests", not hits))
    refs_dir = SKILL_ROOT / "references"
    ref_hits = []
    # v1.8.0：references/ 下只剩知识文件（但仍递归，防止以后又长出子目录）
    for ref in sorted(refs_dir.rglob("*.md")):
        body = ref.read_text(encoding="utf-8", errors="replace")
        for token in banned:
            if token in body:
                ref_hits.append(f"{ref.relative_to(refs_dir)}:{token}")
    checks.append(_bool("独立性 / references 也不引用别的 skill",
                        "0 处命中", "、".join(ref_hits[:6]) if ref_hits else "0 处",
                        "references/**/*.md", not ref_hits))

    # ══ v1.7.0（结构治理 / 报告星盘图 / LMT 口径 / tag 纪律）══════════════
    # ‥ 1) 节级加载入口：**每一节都要有入口**（v1.6.0 审计实测 38.9% 字符无入口）
    cov = routing_coverage(skill)
    checks.append(_bool(
        "结构 / 每一节都有加载入口（0 个无入口）",
        f"0 / {cov['total']} 节未覆盖",
        "、".join(cov["uncovered"][:6]) if cov["uncovered"] else f"0 / {cov['total']} 节未覆盖",
        "SKILL.md 第 5 层路由表 ↔ references/NN-*.md 的 ## 节",
        not cov["uncovered"] and cov["total"] >= 70))
    # ‥ 1b) 反查：写到的「第 N 节」必须真的存在（v1.8.6 / 子代理实跑 A3）
    srv = section_refs_valid()
    checks.append(_bool(
        "结构 / 引用的「第 N 节」都存在（0 处引用不存在）",
        "0 处引用不存在的节",
        "、".join(srv["bad"][:4]) if srv["bad"] else "0 处引用不存在的节",
        "SKILL.md 路由表 + references 各篇的自指句",
        not srv["bad"]))
    checks.append(_bool(
        "结构 / 加载条件只有一处源点（文末），且没有第二份重复清单",
        "文末「参考资料加载条件表（唯一源点）」+ 第 5 层只有指针",
        "有" if "## 参考资料加载条件表（唯一源点）" in skill else None,
        "SKILL.md 文末 / 第 5 层",
        "## 参考资料加载条件表（唯一源点）" in skill
        and "### 强制加载路由表（单一权威）" not in skill
        and "`references/04-次限.md` — 次限的权重" not in skill))
    checks.append(_bool(
        "结构 / 08 的自带必读节清单已让位给路由表",
        "「唯一权威是 SKILL.md 第 5 层」",
        None, "references/08-应期与断事.md §1.1",
        "唯一权威是 `SKILL.md` 第 5 层" in _ref_text("references/08-应期与断事.md")))

    # ‥ 2) v1.8.0：知识库自立化（零外链 / 零来源标签 / 来源材料已移档）
    hyg = references_hygiene()
    checks.append(_bool("结构 / references 零外链", "0 处",
                        "、".join(hyg["http"][:5]) if hyg["http"] else "0 处",
                        "references/**/*.md", not hyg["http"]))
    checks.append(_bool("结构 / references 零来源标签（v1.8.0 退役）", "0 个",
                        "、".join(hyg["grade"][:5]) if hyg["grade"] else "0 个",
                        "references/**/*.md", not hyg["grade"]))
    checks.append(_bool("结构 / 来源材料已移档：references 下无 sources/", "无",
                        "有 references/sources" if hyg["src_in_refs"] else "无",
                        "references/", not hyg["src_in_refs"]))
    checks.append(_bool("结构 / 归档材料在位（_archive/sources 10 份）", "10",
                        str(hyg["archive_files"]), f"{ARCHIVE_SOURCES}/",
                        hyg["archive_files"] == 10))
    checks.append(_bool("结构 / SKILL.md 不再指向 references/sources（也绝不加载 _archive）", "0 处",
                        ("仍指着 sources" if hyg["skill_mentions_sources"]
                         else "指向 _archive" if hyg["skill_mentions_archive"] else "0 处"),
                        "SKILL.md",
                        not hyg["skill_mentions_sources"] and not hyg["skill_mentions_archive"]))
    checks.append(_bool("结构 / references 正文体量在合理区间（防压缩/防膨胀）",
                        "200000 ≤ n ≤ 330000", str(hyg["body_chars"]), "references/NN-*.md",
                        200_000 <= hyg["body_chars"] <= 330_000))
    subdirs = [p.name for p in (SKILL_ROOT / "references").iterdir() if p.is_dir()]
    checks.append(_bool("结构 / references 下不再有子目录（来源类材料不许回流）", "无",
                        "、".join(sorted(subdirs)) if subdirs else "无", "references/",
                        not subdirs))
    checks.append(_bool("结构 / 10 篇都指向 00-知识库总则.md（定义声明单一权威）", "10 篇都有指针",
                        "缺：" + "、".join(hyg["missing_ptr"]) if hyg["missing_ptr"] else "10 篇都有",
                        "references/NN-*.md ← references/00-知识库总则.md", not hyg["missing_ptr"]))
    checks.append(_bool("结构 / 00-知识库总则.md 在位、有六节、且被路由表引用",
                        "存在 + 6 节 + 已路由",
                        f"存在={hyg['general_exists']} 节数={hyg['general_sections']} "
                        f"路由={hyg['general_routed']}",
                        "references/00-知识库总则.md",
                        hyg["general_exists"] and hyg["general_sections"] >= 6
                        and hyg["general_routed"]))

    # ‥ 4) 报告首页星盘图
    rr = _read("scripts/lib/report_render.py")
    checks.append(_bool("报告 / 星盘图内嵌进 report.html（首页）",
                        "CHART_SVG_PRIORITY + natal.chart",
                        "CHART_SVG_PRIORITY" if "CHART_SVG_PRIORITY" in rr else None,
                        "scripts/lib/report_render.py",
                        "CHART_SVG_PRIORITY" in rr and '"chart": chart' in rr))
    order_bad: list[str] = []
    for rel in ("scripts/chart.py", "scripts/forecast.py", "scripts/synastry.py"):
        src = _read(rel)
        i_svg, i_lay = src.find("save_svg("), src.find("write_layered(")
        if i_svg < 0 or i_lay < 0 or i_svg > i_lay:
            order_bad.append(rel)
    checks.append(_bool("报告 / 星盘图先于分层交付落盘（否则报告里没图）", "0 处顺序不对",
                        "、".join(order_bad) if order_bad else "0 处",
                        "scripts/{chart,forecast,synastry}.py", not order_bad))
    guide = _read("references/html-report-guide.md")
    checks.append(_bool("报告 / 契约文档写明 natal.chart 与星盘图判据",
                        "字段表 + 判据 #10",
                        None, "references/html-report-guide.md",
                        "| `chart` | object |" in guide and "星盘图（v1.7.0）" in guide))

    # ‥ 4b) v1.8.0：格局能力（唯一实现 + 文档与代码互查）
    pat = _read("scripts/lib/patterns.py")
    quick = _read("references/格局速查.md")
    code_ids = set(re.findall(r'"(GK-\d{2})"', pat))
    doc_ids = set(re.findall(r"\|\s*(GK-\d{2})\s*\|", quick))
    want_ids = {f"GK-{i:02d}" for i in range(1, 9)}
    checks.append(_bool("格局 / lib/patterns.py 定义 GK-01…GK-08", "8 个",
                        f"{len(code_ids)} 个", "scripts/lib/patterns.py", code_ids == want_ids))
    checks.append(_bool("格局 / 速查表与代码 id 一一对应（防两套口径）", "完全一致",
                        f"代码 {len(code_ids)} / 文档 {len(doc_ids)}",
                        "references/格局速查.md ↔ scripts/lib/patterns.py",
                        doc_ids == code_ids))
    checks.append(_bool("格局 / 两个入口都调用 detect()（唯一实现，不各写一套）",
                        "chart + forecast",
                        "、".join(x for x in ("chart", "forecast")
                                  if "patterns_mod.detect" in _read(f"scripts/{x}.py")) or "都没有",
                        "scripts/chart.py + scripts/forecast.py",
                        all("patterns_mod.detect" in _read(f"scripts/{x}.py")
                            for x in ("chart", "forecast"))))
    checks.append(_bool("格局 / 机读产物带 patterns（chart-data + 报告数据 natal.patterns）",
                        "两处都有",
                        "report_render=" + ("有" if '"patterns": data.get("patterns")' in rr
                                            else "缺"),
                        "scripts/lib/report_render.py + scripts/{chart,forecast}.py",
                        '"patterns": data.get("patterns")' in rr
                        and all('"patterns": patterns' in _read(f"scripts/{x}.py")
                                for x in ("chart", "forecast"))))
    checks.append(_bool("格局 / 速查表写明「以 #/patterns 为权威、禁止手动判定」",
                        "含该句", "含" if "禁止手动判定" in quick else None,
                        "references/格局速查.md", "禁止手动判定" in quick))

    # ‥ 4c) v1.8.0（D5）：四处纯条目逐条有说明（编号一一对应）
    d5 = d5_report()
    c = d5["counts"]
    checks.append(_bool("D5 / 02 分歧 15 条逐条有说明", "15",
                        str(c.get("02 分歧", 0)), "references/02 §5.5↔§5.6",
                        c.get("02 分歧") == 15 and not any("02" in p for p in d5["problems"])))
    checks.append(_bool("D5 / 04 误读 14 条逐条有说明", "14",
                        str(c.get("04 误读", 0)), "references/04 §6-5↔§6-6",
                        c.get("04 误读") == 14 and not any("04" in p for p in d5["problems"])))
    checks.append(_bool("D5 / 07 四条分歧 + 五项索引 + 20 条误用都有说明",
                        "4 + 5 + 20",
                        f"{c.get('07 分歧')} + {c.get('07 索引')} + {c.get('07 误用')}",
                        "references/07 §7.1–7.6 ↔ §7.7–7.9",
                        c.get("07 误用") == 20 and c.get("07 分歧") == 4
                        and c.get("07 索引") == 5 and not any("07" in p for p in d5["problems"])))
    checks.append(_bool("D5 / 10 三档表每行都有「为什么是这一档」", "21 行 ↔ 21 条",
                        f"{c.get('10 盘型')} 条说明",
                        "references/10 §3.1–3.3 ↔ §3.4",
                        c.get("10 盘型") == 21 and not any("10" in p for p in d5["problems"])))
    checks.append(_bool("D5 / 四处表与说明一一对应（无孤儿条目）", "0 问题",
                        "；".join(d5["problems"][:4]) if d5["problems"] else "0 问题",
                        "references/02/04/07/10", not d5["problems"]))

    # ‥ 4d) v1.8.0：规则编号注册表 + 锚点（加载条件唯一源点见文末）
    idx = index_report()
    ic = idx["counts"]
    checks.append(_bool("索引 / references/rule-index.md 四族齐备（AR/WF/PR/GK）",
                        "AR≥12 WF≥12 PR≥15 GK=8",
                        f"AR={ic['AR']} WF={ic['WF']} PR={ic['PR']} GK={ic['GK']}",
                        "references/rule-index.md",
                        ic["AR"] >= 12 and ic["WF"] >= 12 and ic["PR"] >= 15
                        and ic["GK"] == 8))
    checks.append(_bool("索引 / 每行的「定义源」都指得实（锚点/文件存在）", "0 问题",
                        "；".join(p for p in idx["problems"] if "定义源" in p)[:90] or "0 问题",
                        "references/rule-index.md",
                        not any("定义源" in p for p in idx["problems"])))
    checks.append(_bool("锚点 / 脚本与知识库里的每个锚点都能解析", "0 个坏锚点",
                        "；".join(p for p in idx["problems"] if "锚点" in p)[:120] or "0 个",
                        "scripts/**/*.py + references/**/*.md",
                        not any("锚点" in p for p in idx["problems"])))
    checks.append(_bool("锚点 / 唯一实现 lib/anchors.py 存在且被产物引用", "存在 + 被引用",
                        None, "scripts/lib/anchors.py",
                        (SKILL_ROOT / "scripts" / "lib" / "anchors.py").is_file()
                        and "anchors" in _read("scripts/lib/verdicts.py")))
    checks.append(_bool("加载 / 第 5 层不再自带清单、源点只在文末一处",
                        "第 5 层有指针 + 文末有节",
                        f"指针={skill.count('### 加载条件：源点在文末')} "
                        f"文末={skill.count('## 参考资料加载条件表（唯一源点）')}",
                        "SKILL.md",
                        "### 加载条件：源点在文末" in skill
                        and "## 参考资料加载条件表（唯一源点）" in skill
                        and "### 强制加载路由表（单一权威）" not in skill))

    # ‥ 4e) v1.8.0（批次 6）：三处下沉——算法进代码、算例进测试、范例进 examples/
    ex_dir = SKILL_ROOT / "examples"
    ex_files = sorted(p.name for p in ex_dir.glob("*.md")) if ex_dir.is_dir() else []
    tm = _read("scripts/lib/timing.py")
    sec08 = _block(_read("references/08-应期与断事.md"), "## 第五节")
    sec09 = _block(_read("references/09-断语模板与判断流程.md"), "## 第五节")
    sec03 = _block(_read("references/03-行运.md"), "### 4.1 ")
    checks.append(_bool("下沉 / examples/ 骨架 + README 在位", "README + 骨架",
                        f"{len(ex_files)} 个：{'、'.join(ex_files)}", "examples/",
                        (ex_dir / "范例骨架.md").is_file() and (ex_dir / "README.md").is_file()))
    checks.append(_bool("下沉 / 08 §5 只剩指针（算法进了 lib/timing.py）", "≤900 字符且指向 timing.py",
                        f"{len(sec08)} 字符", "references/08-应期与断事.md",
                        bool(sec08) and len(sec08) <= 900 and "timing.py" in sec08))
    checks.append(_bool("下沉 / 09 §5 只剩指针（范例进了 examples/）", "≤700 字符",
                        f"{len(sec09)} 字符", "references/09-断语模板与判断流程.md",
                        bool(sec09) and len(sec09) <= 700 and "examples/" in sec09))
    checks.append(_bool("下沉 / 03 §4.1 只剩指针（表进了 AGE_BANDS）", "≤700 字符",
                        f"{len(sec03)} 字符", "references/03-行运.md",
                        bool(sec03) and len(sec03) <= 700 and "AGE_BANDS" in sec03))
    checks.append(_bool("下沉 / lib/timing.py 承接算法与年龄量级", "docstring 两节 + AGE_BANDS",
                        None, "scripts/lib/timing.py",
                        "逐技法算法与阈值" in tm and "生命阶段性的行运量级" in tm
                        and "AGE_BANDS" in tm))
    checks.append(_bool("下沉 / 三个可复算算例成了测试断言", "tests/test_timing_knowledge.py 存在",
                        None, "tests/",
                        (SKILL_ROOT / "tests" / "test_timing_knowledge.py").is_file()))

    # ‥ 5) 历史地方时（LMT）口径
    ct_src = _read("scripts/lib/civil_time.py")
    checks.append(_bool("口径 / lib/civil_time.py 政策为 tzdata", 'POLICY = "tzdata"',
                        'POLICY = "tzdata"' if 'POLICY = "tzdata"' in ct_src else None,
                        "scripts/lib/civil_time.py", 'POLICY = "tzdata"' in ct_src))
    no_install = [rel for rel in ("scripts/chart.py", "scripts/forecast.py", "scripts/synastry.py")
                  if "civil_time.install()" not in _read(rel)]
    checks.append(_bool("口径 / 三个入口都装 LMT 补丁（不静默退回经度/15）", "3 处",
                        "、".join(no_install) if no_install else "3 处",
                        "scripts/{chart,forecast,synastry}.py", not no_install))
    sc_src = _read("scripts/lib/selfcheck.py")
    checks.append(_bool("口径 / 自检「时区」项并列打印两种口径", "civil_time.describe",
                        "civil_time.describe" if "civil_time.describe" in sc_src else None,
                        "scripts/lib/selfcheck.py", "civil_time.describe" in sc_src))
    ly_src = _read("scripts/lib/layers.py")
    checks.append(_bool("口径 / 附论口径表有「历史地方时（LMT）」一行", "civil_time.POLICY_ROW",
                        "civil_time.POLICY_ROW" if "civil_time.POLICY_ROW" in ly_src else None,
                        "scripts/lib/layers.py", "civil_time.POLICY_ROW" in ly_src))
    try:
        from datetime import datetime as _dt

        from lib import civil_time as _ct
        probe = _dt(1900, 1, 1, 0, 30)
        off = _ct.civil_offset_seconds("Asia/Shanghai", probe)
        alt = _ct.longitude_lmt_seconds(121.47)
        is_lmt = _ct.is_synthetic_lmt("Asia/Shanghai", probe)
        checks.append(_bool(
            "口径 / 1900 上海：tzdata 记录 +08:05:43、经度口径 +08:05:53（差 10 秒）",
            "29143 / 29153 / 属 LMT 段",
            f"{off} / {alt} / {is_lmt}",
            "scripts/lib/civil_time.py ↔ zoneinfo", off == 29143 and alt == 29153 and is_lmt))
        inst = _ct.install()
        checks.append(_bool(
            "口径 / civil_time.install() 在钉住的 kerykeion 上装得上（4 个调用点）",
            "installed=True / 4 个",
            f"installed={inst['installed']} / {len(inst['replaced'])} 个",
            "scripts/lib/civil_time.py ↔ kerykeion 6.0.2",
            bool(inst["installed"]) and len(inst["replaced"]) == 4))
    except Exception as exc:                                  # pragma: no cover
        checks.append(_bool("口径 / 1900 上海 LMT 口径可计算", "可计算", f"{type(exc).__name__}: {exc}",
                            "scripts/lib/civil_time.py", False))

    # ‥ 6) 平台（CI runner）与 tag 纪律
    wf = _read(".github/workflows/astro-chart.yml")
    checks.append(_bool("CI / runner 只用 Windows", "runs-on: windows-latest",
                        "runs-on: windows-latest" if "runs-on: windows-latest" in wf else None,
                        ".github/workflows/astro-chart.yml",
                        "runs-on: windows-latest" in wf))
    import subprocess
    tag_ok, tag_actual = True, "非 git 检出（跳过）"
    if (SKILL_ROOT / ".git").exists():
        try:
            r = subprocess.run(["git", "-C", str(SKILL_ROOT), "rev-list", "-n", "1", "v1.6.0"],
                               capture_output=True, text=True, timeout=20)
            tag_actual = (r.stdout or r.stderr).strip()[:60] or "<空>"
            tag_ok = tag_actual.startswith("d99fef8")
        except Exception as exc:                              # pragma: no cover
            tag_actual, tag_ok = f"git 调用失败：{exc}", False
    checks.append(_bool("治理 / v1.6.0 tag 冻结在 d99fef8（重建 tag 纪律）",
                        "d99fef8…", tag_actual, "git rev-list -n 1 v1.6.0", tag_ok))

    # ‥ 7) 首轮独立审查（S1 + S3）的回归看守：这几条都是「渲染层读了不存在的键」类缺陷
    vd = _read("scripts/lib/verdicts.py")
    checks.append(_bool("审查回归 / 生成命令进 chart-data.json 且有非空+可复跑判据（S3.2）",
                        '"command": _relativize' + " + _validate_command",
                        None, "scripts/lib/layers.py + scripts/lib/report_render.py",
                        '"command": _relativize' in ly_src and "_validate_command" in rr
                        and '"--outdir" not in cmd' in rr))
    checks.append(_bool("审查回归 / 流年计数与应期窗口有阻断判据（S3.4）",
                        "_validate_transit + range.events",
                        None, "scripts/lib/report_render.py",
                        "_validate_transit" in rr and 'rng.get("events")' in rr))
    checks.append(_bool("审查回归 / 主星限取 lord_cn（S3.3）", "lord_cn",
                        None, "scripts/lib/report_render.py", 'r.get("lord_cn")' in rr))
    checks.append(_bool("审查回归 / 三入口的生成命令都带 --outdir（S3.1）", "3 处",
                        "、".join(rel for rel in ("scripts/chart.py", "scripts/forecast.py",
                                                  "scripts/synastry.py")
                                  if '--outdir "<产物目录>"' not in _read(rel)) or "3 处",
                        "scripts/{chart,forecast,synastry}.py",
                        all('--outdir "<产物目录>"' in _read(rel)
                            for rel in ("scripts/chart.py", "scripts/forecast.py",
                                        "scripts/synastry.py"))))
    checks.append(_bool("审查回归 / 两宫共主不再写「没有接触管道」（S1）",
                        "与本题**主象征星是同一颗星**",
                        None, "scripts/lib/verdicts.py",
                        "与本题**主象征星是同一颗星**" in vd))
    checks.append(_bool("审查回归 / P4 应期的复核入口指到 #/timing（S3.5）",
                        "P4 应期来自 `chart-data.json#/timing`",
                        None, "scripts/lib/verdicts.py",
                        "P4 应期**来自 `chart-data.json#/timing`" in vd))

    return checks


def main(argv: list[str] | None = None) -> int:
    from lib import console
    console.utf8_console()
    ap = console.parser("文档数字 ↔ 代码常量一致性检查（只读）")
    ap.add_argument("--json", action="store_true", help="机读输出")
    args = console.parse(ap, argv)

    checks = collect()
    bad = [c for c in checks if not c.ok]

    if args.json:
        print(json.dumps({"version": skill_version(),
                          "checks": [c.as_dict() for c in checks],
                          "failed": len(bad)},
                         ensure_ascii=False, indent=2))
        return 1 if bad else 0

    print(f"版本权威: SKILL.md metadata.version = {skill_version()}")
    print()
    for c in checks:
        print(f"[{'PASS' if c.ok else 'FAIL'}] {c.name}")
        if not c.ok:
            print(f"       期望: {c.expected}")
            print(f"       实际: {c.actual}")
            print(f"       位置: {c.where}")
    print()
    if bad:
        print(f"一致性检查失败：{len(bad)}/{len(checks)} 项漂移。"
              f"要么改文档，要么改代码——不许两边各说各话。")
        return 1
    print(f"一致性检查通过：{len(checks)}/{len(checks)} 项一致。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
