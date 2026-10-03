"""分层交付（v1.3.0）：把一次排盘的产物拆成**带编号的分步文件** + 机器可读 JSON + 带目录的 HTML。

## 为什么这么做

用户要求（2026-10-03）：「要有生成的报告啊，输出也要有层次的目录，而不是你现在直接平铺」。
参照物是 liuyao：`步骤0-自动排盘.md` … `步骤8-断后校验.md` + `liuyao-data.json` +
`liuyao-report.html`，每步一个固定模板，块内列明「本步已加载 references 清单 + 关键句摘录」。

## 硬约束：不重写内容、不动 `完整报告.txt` 一个字节

分步 md 的正文**复用调用方传入的同一批小节文本**（chart.py 的 `render_text`、forecast.py 的
`natal_section`/`monthly_section`/`progression_section`、`render_classical` 的 blocks）。
本模块**只做包装与渲染**：不重新计算、不改口径、不复制一份实现（否则就是两处漂移）。

## 确定性

分步 md 与 `chart-data.json` 里**不放时间戳**，这样测试可以对它们做逐字节断言；
`report.html` 页脚可以带生成时间（HTML 不做逐字节断言）。
"""
from __future__ import annotations

import html as _html
import json
import re
from pathlib import Path

SCHEMA = "astro-chart/data/1"
DATA_SCHEMA = SCHEMA

#: 分步编号 → 标题（文件名 = `NN-标题.md`）
STEP_TITLES = {
    "01": "本命盘",
    "02": "流年天象",
    "03": "次限",
    "04": "宫主星与接纳互容",
    "05": "应期节点",
    "06": "断语与解读",
    "07": "独立校验",
}
STEP_ORDER = tuple(STEP_TITLES)
TOC_FILE = "00-目录.md"
APPENDIX_FILE = "附论-精度与不确定性.md"
DATA_FILE = "chart-data.json"
HTML_FILE = "report.html"

GENERATOR_SCRIPT = "脚本"
GENERATOR_AGENT = "agent"

#: 各步「解读时必须加载」的 references（内容与 `SKILL.md` 第 5 层路由表一致）。
#: 脚本步的事实层**不加载**解读 references，但必须在【本节·输出】里写明解读该段时的加载要求——
#: 这就是防「假读」的第一道门：加载要求是可核对的，而不是「我读了」。
REF_GUIDE: dict[str, list[tuple[str, str]]] = {
    "01": [("references/01-行星星座宫位.md", "第三、四节（最小必读）；第五节（要声明流派分歧）"),
           ("references/06-报告口径与边界.md", "第三、四、七节（任何对外解读无条件）")],
    "02": [("references/03-行运.md", "第三、四节；第七节为字段限制（本产物无本命宫位列）"),
           ("references/06-报告口径与边界.md", "第三、四、七节")],
    "03": [("references/04-次限.md", "第三、四节 + 第七节"),
           ("references/06-报告口径与边界.md", "第三、四、七节")],
    "04": [("references/07-宫主星与接纳互容.md", "第三、四、五节 + 第八节（与引擎对齐）"),
           ("references/06-报告口径与边界.md", "第三、四、七节")],
    "05": [("references/08-应期与断事.md", "第三、四节（层级与叠加规则）+ 第八节"),
           ("references/07-宫主星与接纳互容.md", "第三、四节")],
    "06": [("references/09-断语模板与判断流程.md", "第三节（判断流程）+ 第七节（与引擎对齐）；第四节为模板"),
           ("references/06-报告口径与边界.md", "第三、四、七节")],
    "07": [],
}

#: 未验证边界（与 README / SKILL.md 一致；改动要同步）
UNVERIFIED = (
    "macOS / Linux 未在非 Windows 实机运行过（`pyswisseph` / `sxtwl` 需编译）",
    "南半球与高纬度（>66°，Placidus 在极圈内会退化）未排过盘",
    "Sidereal 黄道与 Placidus 以外的宫位制（W/E）只测了很少",
    "夏令时地区的整套流年实盘只验证了偏移换算",
    "1850 年前 / 2150 年后未测（预期报错而非降级）",
    "**中国时区历史**（1949 年前地方时、1986–1991 夏令时、新疆/西藏作息）未核实",
)

#: 本版未接入 / 引擎无实现（用词纪律：引擎有而未接线只能写「本版未接入」）
NOT_WIRED = (
    "日返 / 月返（引擎 `planetary_returns` 有实现）",
    "重置盘（引擎 `relocated_chart` 有实现）",
    "组合盘（中点盘）与时空盘（Davison）：引擎 `composite_subject` 有实现",
    "时空次限（Davison 可推进，引擎有实现）",
)
NOT_IMPLEMENTED_ENGINE = (
    "**三限（tertiary progression）**：引擎无实现，需自研",
    "**马盘（Marks chart）**：引擎无实现；来源薄弱（提出者本人承认非统计样本），文档标 `[无可靠来源]`",
    "组合次限：中点盘没有独立儒略日，**不能直接推进**；正确路子是「双方各自次限 → 再取中点」",
)

OUTPUT_BLOCK_KEYS = ("本步：", "数据来源：", "已加载 references：", "门禁自检：")

#: 各任务类型实际会写出的分步（**单一权威**：`lib/product_check.py` 从这里导入，
#: 报告渲染与产物闸门都按同一份清单判定，避免两处漂移）
LAYERED_STEPS_FORECAST = STEP_ORDER                       # 01..07 全有
LAYERED_STEPS_CHART = ("01", "04", "06", "07")            # 本命盘无 02/03/05
LAYERED_COMMON = (TOC_FILE, APPENDIX_FILE, DATA_FILE, HTML_FILE)
LAYERED_BLOCK_KEYS = OUTPUT_BLOCK_KEYS
#: `chart-data.json` 必需键
DATA_REQUIRED = ("schema", "skill_version", "kind", "params", "classical", "validation",
                 "files", "layered")


def step_filename(key: str) -> str:
    return f"{key}-{STEP_TITLES[key]}.md"


def _fence(lines: list[str]) -> list[str]:
    return ["```text", *lines, "```"]


def _plain(s: str) -> str:
    """去掉反引号：本模块会把某些字段再包一层反引号，嵌套会破坏 Markdown。"""
    return s.replace("`", "")


def step_md(key: str, *, body: list[str], command: str, data_source: str,
            selfcheck: list[str], generator: str = GENERATOR_SCRIPT,
            title_note: str = "", extra_refs: list[str] | None = None) -> str:
    """渲染一个分步 md：标题 + 【本节·输出】块 + 正文 + 口径与不确定。"""
    title = f"# {key} · {STEP_TITLES[key]}"
    L = [title, ""]
    if title_note:
        L += [f"> {title_note}", ""]
    L += [f"> 本节由 `{generator}` 生成；数据来源：`{_plain(data_source)}`；"
          f"口径见 `SKILL.md` 第 3 层与 `references/`。", ""]

    refs = REF_GUIDE.get(key, [])
    if refs:
        ref_lines = [f"- 已加载 references：解读本段时**必须**按 `SKILL.md` 第 5 层路由表加载："]
        ref_lines += [f"  - `{f}` · {where}" for f, where in refs]
        if key == "06":
            ref_lines.append("  - ⛔ **本节的 references 摘录由 agent 补齐**：只写文件名不算，"
                             "必须逐条摘 1–2 句关键句（对齐 liuyao 铁律 15 的防假读门禁）")
        else:
            ref_lines.append("  - （本步是**事实层**，脚本不加载解读 references；"
                             "上面的加载要求是给解读步用的）")
    else:
        ref_lines = ["- 已加载 references：无（本步为数据校验，不涉及解读）"]
    if extra_refs:
        ref_lines += [f"  - {x}" for x in extra_refs]

    out = ["【本节·输出】",
           f"- 本步：{STEP_TITLES[key]}",
           f"- 命令：{_plain(command)}",
           f"- 数据来源：{data_source}",
           *ref_lines,
           *(f"- 门禁自检：{s}" for s in selfcheck)]
    L += _fence(out)
    L += ["", "## 正文", ""]
    L += body
    L += ["", "## 口径与不确定", "",
          "本步数据来自脚本产出，可回到 `chart-data.json` 与 `完整报告.txt` 逐项复核；"
          "本步用到的口径见 `附论-精度与不确定性.md` 的口径表。"]
    return "\n".join(L) + "\n"


def outline_md(entries: list[dict], *, kind: str, version: str, absent: dict[str, str],
               command: str, appendix_lines: int = 0) -> str:
    """`00-目录.md`：层次目录 + 阅读顺序 + 口径与未接入清单。"""
    L = ["# 00 · 目录（分层交付）", "",
         f"> 本任务类型：**{kind}**；skill 版本 `{version}`；数据汇总见 `{DATA_FILE}`；"
         f"可交付 HTML 见 `{HTML_FILE}`。", "",
         "## 文件清单", "",
         "| 文件 | 内容（一句话） | 行数 | 生成者 | 解读时加载的 references |",
         "|---|---|---|---|---|"]
    for e in entries:
        refs = "、".join(f"`{f}`" for f, _ in REF_GUIDE.get(e["key"], [])) or "—"
        L.append(f"| `{e['file']}` | {e['summary']} | {e['lines']} | {e['generator']} | {refs} |")
    for e in entries:
        pass
    L += [f"| `{APPENDIX_FILE}` | 口径表、未验证边界、本版未接入清单 | "
          f"{appendix_lines} | {GENERATOR_SCRIPT} | — |",
          f"| `{DATA_FILE}` | 机器可读汇总（params/aspects/古典技法/应期/校验/文件清单） | — | "
          f"{GENERATOR_SCRIPT} | — |",
          f"| `{HTML_FILE}` | 自包含 HTML：顶部目录 + 逐节内嵌上述 md 全文 | — | "
          f"{GENERATOR_SCRIPT} | — |", ""]

    L += ["## 建议阅读顺序", "",
          f"1. 本文件（`{TOC_FILE}`）——先看有哪些节、口径是什么、本版没接入什么",
          "2. 事实层：本命盘 → 流年天象 → 次限 → 宫主星与接纳互容 → 应期节点",
          "3. 解读层：`06-断语与解读.md`（依据 / 成立条件 / 反证条件）",
          "4. 复核：`07-独立校验.md` → `附论-精度与不确定性.md` → `完整报告.txt`（逐行可查）", ""]

    if absent:
        L += ["## 本任务未包含的节", ""]
        L += [f"- `{k}` {STEP_TITLES.get(k, '')}：{v}" for k, v in sorted(absent.items())]
        L += [""]

    L += ["## 口径声明（本产物实际使用）", "",
          f"- 生成命令：`{command}`",
          "- 宫位制 / 黄道 / 容许度 / 参与点：见 `附论-精度与不确定性.md` 口径表（与 `_params.json` 同源）",
          "- 古典技法口径：宫主星取**宫头星座的古典庙主**（现代守护星仅说明）；三分性 Dorothean；"
          "界为**埃及界**；主星限/月限为**整宫推进**；法达为**阿布·马谢尔版**；"
          "太阳弧为**真实太阳弧（黄经度量）**", ""]

    L += ["## 本版未接入（引擎有实现，只是没接线）", ""]
    L += [f"- {x}" for x in NOT_WIRED]
    L += ["", "## 引擎无实现（需自研）", ""]
    L += [f"- {x}" for x in NOT_IMPLEMENTED_ENGINE]
    L += ["", "> 用词纪律：以上一律写「本版未接入」或「引擎无实现，需自研」，**不写「不支持」**。", ""]

    L += ["## 未验证边界（别当已知可靠）", ""]
    L += [f"- {x}" for x in UNVERIFIED]
    return "\n".join(L) + "\n"


def appendix_md(*, params: dict, kind: str, version: str) -> str:
    """`附论-精度与不确定性.md`：口径表 + 未验证边界 + 未接入清单。"""
    birth = params.get("birth", {})
    config = params.get("config", {})
    L = ["# 附论 · 精度与不确定性", "",
         "> 本节由 `脚本` 生成；数据来源：`chart-data.json#/params`。", "", "## 口径表", "",
         "| 项 | 值 |", "|---|---|",
         f"| 宫位制 | {config.get('house_system', '—')} |",
         f"| 黄道 | {config.get('zodiac_type', '—')} |",
         f"| 容许度 | 日月 8°、其余 6°（含半六合 30°、梅花 150°） |",
         f"| 参与点 | 14 点（十大行星 + 凯龙 + 北交点 + ASC + MC；**无 DSC/IC**） |",
         f"| 相位种类 | 7 种（合/冲/刑/三合/六合 + 半六合 30° + 梅花 150°；**无 45°/135°**） |",
         f"| 出生时间 | {birth.get('local_datetime', '—')}（{birth.get('timezone', '—')}） |",
         f"| 出生地 | {birth.get('city') or '—'}（纬 {birth.get('latitude')}，经 {birth.get('longitude')}） |",
         f"| 凯龙数据源 | se1（`seas_18.se1`）；未过首检时退化为 Keplerian 近似并在报告留痕 |",
         f"| 主星限 / 月限 | **整宫推进**；月限生日为起点、年 ÷ 12 等分（劫夺盘会披露与引擎宫头口径的差异） |",
         f"| 三分性 / 界 | **Dorothean 三分性**（日/夜/参与）＋**埃及界**（引擎只有这套；托勒密界属流派差异，未采用） |",
         f"| 法达 | **阿布·马谢尔版**（交点排在七星之后 = 70–75 岁，一轮 75 年；交点段不分子周期） |",
         f"| 太阳弧 | **真实太阳弧 · 黄经度量**（非 1°/年、非 Naibod 0.98564733） |",
         f"| 主限 | `rate_key = ptolemy`（引擎实现） |",
         f"| 接纳 | 「存在」= 落在对方尊贵里；「生效」= 两星之间还有相位；五档（庙/旺/三分性/界/面） |",
         f"| 互容计分 | Lilly：庙 +5、旺 +4；陷 −5、落 −4（只对古典七曜判尊贵） |", ""]

    L += ["## 不确定与撤回规则", "",
          "- 出生时间精度不足时，按 `SKILL.md` 第 1 层的降级表**撤回**上升/天顶/宫头/宫位归属等结论，"
          "只保留行星位置与行星之间的相位",
          f"- 本产物未提供你未给出的事件信息；任何「具体发生了什么」都不在产物里", "",
          "## 未验证边界", ""]
    L += [f"- {x}" for x in UNVERIFIED]
    L += ["", "## 本版未接入 / 引擎无实现", ""]
    L += [f"- {x}" for x in NOT_WIRED]
    L += [f"- {x}" for x in NOT_IMPLEMENTED_ENGINE]
    L += ["", "## 复核入口", "",
          "- 逐行事实：`完整报告.txt`；精确成相：`流年相位.csv` / `.json`",
          "- 机器可读：`chart-data.json`；数据自检：`scripts/verify.py <params.json>`",
          f"- skill 版本与发布状态：`CHANGELOG.md`（当前 `{version}`）"]
    return "\n".join(L) + "\n"


def _count_lines(entries: list[dict], fname: str) -> int:
    for e in entries:
        if e["file"] == fname:
            return e["lines"]
    return 0


# ─────────────────────────── md → HTML（自包含，无依赖）

_ESC = {"&": "&amp;", "<": "&lt;", ">": "&gt;"}


def _esc(s: str) -> str:
    return "".join(_ESC.get(c, c) for c in s)


def _inline(s: str) -> str:
    s = _esc(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"`(.+?)`", r"<code>\1</code>", s)
    return s


_RULE_RE = re.compile(r"^\s*[-=═─]{3,}\s*$")
_ALIGNED_RE = re.compile(r"\S {2,}\S")


def _looks_pre(ln: str) -> bool:
    """这行像**定宽对齐表**吗？

    报告的表格是空格对齐的固定宽度文本（不是 Markdown 表），HTML 里若当段落渲染会
    丢掉全部对齐。这里识别「规则线」与「列间有两个以上空格」的行，整块塞进 `<pre>`。
    """
    if not ln.strip():
        return False
    if _RULE_RE.match(ln):
        return True
    if ln.startswith("  ") and ln.strip():
        return True
    return bool(_ALIGNED_RE.search(ln))


def md_to_html(md: str) -> str:
    """极简 Markdown → HTML（标题/表格/围栏代码/**定宽对齐块**/列表/引用/段落）。"""
    out: list[str] = []
    lines = md.splitlines()
    i = 0
    in_code = False
    in_pre = False
    in_table = False
    list_tag: str | None = None

    def close_pre() -> None:
        nonlocal in_pre
        if in_pre:
            out.append("</pre>")
            in_pre = False

    def close_table() -> None:
        nonlocal in_table
        if in_table:
            out.append("</tbody></table>")
            in_table = False

    def close_list() -> None:
        nonlocal list_tag
        if list_tag:
            out.append(f"</{list_tag}>")
            list_tag = None

    while i < len(lines):
        ln = lines[i]
        if ln.startswith("```"):
            close_table(); close_list(); close_pre()
            if in_code:
                out.append("</pre>")
                in_code = False
            else:
                out.append("<pre>")
                in_code = True
            i += 1
            continue
        if in_code:
            out.append(_esc(ln))
            i += 1
            continue
        if not ln.strip():
            close_table(); close_list(); close_pre()
            i += 1
            continue
        m = re.match(r"^(#{1,4}) (.*)$", ln)
        if m:
            close_table(); close_list(); close_pre()
            lvl = min(6, len(m.group(1)) + 1)
            out.append(f"<h{lvl}>{_inline(m.group(2))}</h{lvl}>")
            i += 1
            continue
        if ln.lstrip().startswith("|") and i + 1 < len(lines) and \
                re.match(r"^\s*\|[\s:\-|]+\|\s*$", lines[i + 1]):
            close_list(); close_pre()
            out.append("<table><thead><tr>")
            for cell in ln.strip().strip("|").split("|"):
                out.append(f"<th>{_inline(cell.strip())}</th>")
            out.append("</tr></thead><tbody>")
            in_table = True
            i += 2
            continue
        if in_table and ln.lstrip().startswith("|"):
            out.append("<tr>")
            for cell in ln.strip().strip("|").split("|"):
                out.append(f"<td>{_inline(cell.strip())}</td>")
            out.append("</tr>")
            i += 1
            continue
        close_table()
        if _looks_pre(ln):
            close_list()
            if not in_pre:
                out.append("<pre>")
                in_pre = True
            out.append(_esc(ln))
            i += 1
            continue
        close_pre()
        if ln.startswith(">"):
            close_list()
            out.append(f"<blockquote>{_inline(ln.lstrip('> '))}</blockquote>")
            i += 1
            continue
        m = re.match(r"^\s*[-*] (.*)$", ln)
        if m:
            if list_tag != "ul":
                close_list(); out.append("<ul>"); list_tag = "ul"
            out.append(f"<li>{_inline(m.group(1))}</li>")
            i += 1
            continue
        m = re.match(r"^\s*\d+\. (.*)$", ln)
        if m:
            if list_tag != "ol":
                close_list(); out.append("<ol>"); list_tag = "ol"
            out.append(f"<li>{_inline(m.group(1))}</li>")
            i += 1
            continue
        close_list()
        out.append(f"<p>{_inline(ln)}</p>")
        i += 1
    close_table(); close_list(); close_pre()
    if in_code:
        out.append("</pre>")
    return "\n".join(out)


_CSS = """
:root{--fg:#1f2328;--muted:#59636e;--line:#d0d7de;--bg:#fff;--code:#f6f8fa}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);
 font:15px/1.7 -apple-system,"Segoe UI","Noto Sans CJK SC",sans-serif}
header{position:sticky;top:0;background:#fff;border-bottom:1px solid var(--line);padding:14px 22px;z-index:5}
header h1{margin:0 0 6px;font-size:18px}
header .meta{color:var(--muted);font-size:13px}
nav a{display:inline-block;margin:6px 12px 0 0;color:#0969da;text-decoration:none;font-size:14px}
main{max-width:1080px;margin:0 auto;padding:22px}
section{border-top:1px solid var(--line);padding:18px 0 6px}
h2,h3,h4{line-height:1.35}
pre{background:var(--code);border:1px solid var(--line);border-radius:6px;padding:10px 12px;
 overflow:auto;font:13px/1.5 ui-monospace,Consolas,monospace;white-space:pre-wrap}
code{background:var(--code);border-radius:4px;padding:1px 4px;font-family:ui-monospace,Consolas,monospace;font-size:13px}
pre code{background:none;padding:0}
table{border-collapse:collapse;width:100%;margin:8px 0;font-size:14px}
th,td{border:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
th{background:var(--code)}
blockquote{margin:8px 0;padding:6px 12px;border-left:3px solid var(--line);color:var(--muted)}
footer{color:var(--muted);font-size:13px;border-top:1px solid var(--line);padding:14px 22px}
"""


def render_html(*, title: str, subtitle: str, steps: list[tuple[str, str, str]],
                footer: str) -> str:
    """自包含 HTML：顶部目录 + 逐节内嵌 md 渲染。steps = [(锚点, 标题, md 文本)]。"""
    nav = "".join(f'<a href="#{a}">{_esc(t)}</a>' for a, t, _ in steps)
    body = []
    for anchor, t, md in steps:
        body.append(f'<section id="{anchor}"><h2>{_esc(t)}</h2>\n{md_to_html(md)}</section>')
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(title)}</title><style>{_CSS}</style></head>
<body>
<header><h1>{_esc(title)}</h1><div class="meta">{_esc(subtitle)}</div><nav>{nav}</nav></header>
<main>
{"".join(body)}
</main>
<footer>{_esc(footer)}</footer>
</body></html>
"""


def write_layered(outdir: str | Path, *, kind: str, version: str, command: str,
                  steps: dict[str, dict], data: dict, title: str, subtitle: str,
                  absent: dict[str, str] | None = None,
                  appendix: str | None = None) -> dict:
    """写出全部分层产物，返回清单（写入 `chart-data.json#/files`）。

    `steps[key]` = {"body": list[str], "summary": str, "command": str, "data_source": str,
                    "selfcheck": list[str], "generator": str, "title_note": str}
    """
    outdir = Path(outdir)
    absent = dict(absent or {})
    entries: list[dict] = []
    payload: list[tuple[str, str, str]] = []

    for key in STEP_ORDER:
        if key not in steps:
            absent.setdefault(key, "本任务未包含该节")
            continue
        s = steps[key]
        md = step_md(key, body=s["body"], command=s.get("command", command),
                     data_source=s.get("data_source", DATA_FILE),
                     selfcheck=s.get("selfcheck", ["数据已过 `scripts/verify.py`"]),
                     generator=s.get("generator", GENERATOR_SCRIPT),
                     title_note=s.get("title_note", ""),
                     extra_refs=s.get("extra_refs"))
        path = outdir / step_filename(key)
        path.write_text(md, encoding="utf-8")
        entries.append({"key": key, "file": path.name, "summary": s["summary"],
                        "lines": len(md.splitlines()),
                        "generator": s.get("generator", GENERATOR_SCRIPT)})
        payload.append((key, f"{key} · {STEP_TITLES[key]}", md))

    appendix_lines = 0
    if appendix is not None:
        (outdir / APPENDIX_FILE).write_text(appendix, encoding="utf-8")
        appendix_lines = len(appendix.splitlines())
        payload.append(("appendix", "附论 · 精度与不确定性", appendix))

    toc = outline_md(entries, kind=kind, version=version, absent=absent, command=command,
                     appendix_lines=appendix_lines)
    (outdir / TOC_FILE).write_text(toc, encoding="utf-8")
    payload.insert(0, ("toc", "00 · 目录（分层交付）", toc))

    data = {**data, "schema": SCHEMA, "skill_version": version, "kind": kind,
            "files": {e["file"]: {"lines": e["lines"], "generator": e["generator"]}
                      for e in entries},
            "layered": {"steps": [e["key"] for e in entries], "absent": absent}}
    (outdir / DATA_FILE).write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    html_doc = render_html(title=title, subtitle=subtitle, steps=payload,
                           footer=f"astro-chart v{version} · 分层交付（{kind}）"
                                  f" · 机器可读数据见 {DATA_FILE}")
    (outdir / HTML_FILE).write_text(html_doc, encoding="utf-8")

    return {"toc": TOC_FILE, "data": DATA_FILE, "html": HTML_FILE,
            "steps": [e["file"] for e in entries], "absent": absent}
