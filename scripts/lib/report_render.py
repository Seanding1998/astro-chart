"""schema 驱动报告渲染（v1.6.0 · 目标书 A 线 / 方法论 M-1）。

## 为什么要有它

v1.5.0 及以前，`report.html` 由 `layers.write_layered()` **把 agent 手写的 md 原文内嵌**拼出来，
于是：① agent 补齐 `06-断语与解读.md` 之后 HTML 变成陈旧副本（F-20，无重生成入口）；
② 没有样式层，agent 的自由文本直接决定观感（实测 class/id 选择器 **0 个**、CSS 1.4 KB）；
③ `00-目录.md` 的行数登记与实际脱节（F-24）。

本模块把这条链改成**四家 skill（六爻/八字/阳宅/吠陀）通行的形态**：
**先定固定 schema → 只往 schema 里填字段 → 由脚本渲染 HTML**。

## 输入契约（`报告数据.json`，`schema = astro-chart/report/1`）

顶层**固定五个域，字段名固定、不得随意增删**：

| 域 | 内容 | 数据来源 |
|---|---|---|
| `meta` | 标题/副标题/命令/降级/终审结论/口径声明 | 入口脚本参数 + `07-独立校验.md` + 附论口径表 |
| `natal` | 出生信息、配置、四轴、行星表、宫位表、相位表、古典技法 | `chart-data.json#/params`、`#/aspects`、`#/classical` |
| `transit` | 年份区间、计数、应期技法表、应期窗口 | `chart-data.json#/timing`、`#/range` |
| `steps` | 每一步的 key/标题/文件名/行数/生成者/摘要/加载的 references | `chart-data.json#/files` + 分步 md 首部 |
| `md_full` | **每一步 md 全文，逐字**（禁止凭记忆重写、禁止压缩） | 磁盘上的 `NN-*.md` 原样 |

## 渲染器故意做窄（照吠陀 `build_report_html.py` 的 input contract 写法）

支持且仅支持这个 markdown 子集：**标题（#–####）／段落／加粗 `**`／行内码 `` ` ``／
有序列表／无序列表／引用（`>`）／表格（管道表）／围栏代码块（```）／分隔线**，
外加一条本项目特有的扩展：**定宽对齐块**（列间两个以上空格的行、规则线、缩进两格的行）
整块进 `<pre>`——因为本项目的报告正文大量使用空格对齐的固定宽度表，当段落渲染会丢掉全部对齐。

**不在子集内的写法一律当段落原样转义输出**，不报错、不猜测。

## 校验（`--validate`）

`validate()` 返回 `(errors, warnings, stats)`：`errors` 非空即**阻断**（`--validate` exit 1）。
判据见 `_validate_*` 各函数：顶层域齐全 / `md_full` 长度下限（防压缩）/ 占位文本 /
数值范围（`0 ≤ 度 < 360`、`1 ≤ 宫 ≤ 12`、`orb ≥ 0`）/ **口径串与实际相位种类一致**。

## 确定性

`报告数据.json` 与 `report.html` **不含时间戳**，可做逐字节断言（与 `chart-data.json` 同规矩）。
"""
from __future__ import annotations

import hashlib

import json
import re
from pathlib import Path

from lib import verdicts as _vd

# ── 契约常量 ───────────────────────────────────────────────────────
REPORT_SCHEMA = "astro-chart/report/1"
REPORT_FILE = "报告数据.json"
DATA_FILE = "chart-data.json"
TOC_FILE = "00-目录.md"
HTML_FILE = "report.html"
APPENDIX_FILE = "附论-精度与不确定性.md"
STEP06_FILE = "06-断语与解读.md"
REVIEW_HEADING = "## 独立审查结论"

#: v1.7.0：报告首页要放星盘图。按这个顺序挑产物目录里的 SVG（合盘优先双轮盘）
CHART_SVG_PRIORITY = ("*双轮盘*.svg", "*本命盘*.svg", "*_natal.svg", "*.svg")
#: SVG 里**不允许**出现的构造（引擎自己画的图也照查不误——报告是自包含 HTML）
_SVG_FORBIDDEN = (
    (re.compile(r"<\s*script\b[^>]*>", re.I), "script"),
    (re.compile(r"<\s*foreignObject\b", re.I), "foreignObject"),
    (re.compile(r"\son[a-z]+\s*=", re.I), "on* 事件属性"),
)

#: 观感判据（G5 机器侧）：`report.html` 里**不同**的 class/id 名 ≥ 40；内嵌 CSS ≥ 6 KB
MIN_SELECTORS = 40
MIN_CSS_BYTES = 6000

#: `md_full` 每步字符数下限（防「只贴文件名不摘正文」的压缩）
MIN_STEP_CHARS = {"01": 600, "02": 600, "03": 300, "04": 300, "05": 300,
                  "06": 800, "07": 200}
MIN_STEP_CHARS_DEFAULT = 200
#: 全部 `md_full` 合计下限
MIN_MD_TOTAL_CHARS = 2500

#: 占位文本（**报错级**）：成品里一定不该出现
PLACEHOLDER_PATTERNS = (
    r"待补充", r"\bTODO\b", r"\bPLACEHOLDER\b", r"未做分析", r"仅含排盘信息",
)
#: 骨架标记（**警告级**）：`06` 还没被 agent 补齐时的正常中间态
SKELETON_PATTERNS = (r"⛔\s*待\s*agent",)

#: 口径表里「相位种类」一行声明的种类名 → 引擎相位名
_LOGICAL_TO_ENGINE = {
    "合": "conjunction", "冲": "opposition", "刑": "square",
    "三合": "trine", "六合": "sextile",
    "半六合": "semi_sextile", "梅花": "quincunx",
    "半刑": "semi_square", "补十二": "sesquiquadrate",
}
_ASPECT_CN = {
    "conjunction": "合", "opposition": "冲", "square": "刑", "trine": "三合",
    "sextile": "六合", "semi_sextile": "半六合", "quincunx": "梅花",
    "semi_square": "半刑", "sesquiquadrate": "补十二", "quintile": "五分",
    "bi_quintile": "双五分",
}


# ── 窄渲染器 ────────────────────────────────────────────────────────
_ESC = {"&": "&amp;", "<": "&lt;", ">": "&gt;"}


def _esc(s: str) -> str:
    return "".join(_ESC.get(c, c) for c in s)


def _inline(s: str) -> str:
    s = _esc(s)
    s = re.sub(r"\*\*(.+?)\*\*", r'<strong class="md-strong">\1</strong>', s)
    s = re.sub(r"`(.+?)`", r'<code class="md-code">\1</code>', s)
    return s


_RULE_RE = re.compile(r"^\s*[-=═─]{3,}\s*$")
_ALIGNED_RE = re.compile(r"\S {2,}\S")


# ── 定宽文本表 → 真表格（v1.8.2）──────────────────────────────────────────
_NOTE_LEAD = ("口径：", "用法：", "读法", "注：", "说明", "图例", "约束", "边界", "判定")


def _cells(ln: str) -> list[tuple[int, str]]:
    """按 2+ 空格切列，返回 [(列位, 文本), …]。"""
    s = ln.strip()
    out: list[tuple[int, str]] = []
    pos = 0
    for part in re.split(r"(\s{2,})", s):
        if not part:
            continue
        if re.fullmatch(r"\s{2,}", part):
            pos += len(part)
            continue
        out.append((pos, part))
        pos += len(part)
    return out


def _header_cells(header: str, ncol: int) -> list[str] | None:
    """表头列数必须与数据行**完全一致**才转表（v1.8.2 收紧）。

    定宽表里有「靠位置对齐、表头跨列」的写法（`主星落座 落宫` 只隔一个空格），硬按分隔符切
    会把表头切错——**错表比不转更糟**：宁可原样保留，也不给错列名。
    """
    cells = _cells(header)
    if len(cells) != ncol:
        return None
    return [c[1] for c in cells]


def _rows_to_table(rows: list[str]) -> str | None:
    """一组定宽行 → `<table>`；不像表就返回 None（调用方退回 `<pre>`）。"""
    if len(rows) < 2:
        return None
    counted = [_cells(r) for r in rows]
    counts = [len(c) for c in counted]
    if max(counts) < 3:
        return None
    body_rows = rows[1:]
    body_counts = [len(_cells(r)) for r in body_rows]
    ncol = max(set(body_counts), key=body_counts.count) if body_counts else 0
    if ncol < 3:
        return None
    keep = [r for r in body_rows if len(_cells(r)) == ncol]
    if len(keep) < max(1, int(len(body_rows) * 0.6)):
        return None
    head = _header_cells(rows[0], ncol)
    if head is None:
        return None                      # 表头列数对不上 → 保守留定宽块
    if head[0] and re.fullmatch(r"\d+", head[0]):
        return None                      # 首行就是数据行 → 这张表没有表头，保守放弃
    data = [_cells(r) for r in keep]
    parts = ['<div class="md-table-wrap"><table class="md-table">',
             "<thead><tr>", *(f"<th>{_inline(c)}</th>" for c in head), "</tr></thead><tbody>"]
    for cells in data:
        parts += ["<tr>", *(f"<td>{_inline(c[1])}</td>" for c in cells), "</tr>"]
    parts += ["</tbody></table></div>"]
    return "".join(parts)


def _fixed_block_html(lines: list[str]) -> str:
    """定宽块 → HTML：能转表的转表，标题/口径行按段落排版，转不了的原样进 `<pre>`。"""
    out: list[str] = []
    seg: list[str] = []

    def flush() -> None:
        if not seg:
            return
        rows = [x for x in seg if x.strip()]
        seg.clear()
        if not rows:
            return
        table = _rows_to_table(rows)
        if table is not None:
            out.append(table)
            return
        # 转不了：标题/口径行仍按段落排版，其余原样保留（不许错表）
        if len(rows) < 3:
            # v1.8.3：1–2 行的片段其实都是**标题/说明/散文**（实测 155 个里只有 4 个含对齐空格），
            # 塞进定宽块只会显得"没排版" → 一律按段落渲染
            for r in rows:
                s = r.strip()
                out.append(f'<p class="md-p md-note">{_inline(s)}</p>')
            return
        pre: list[str] = []
        for r in rows:
            s = r.strip()
            # v1.8.3：标题行 → 小标题；散文行（列间没有对齐空格）→ 段落；
            # 只有真正需要等宽的行（列对齐的）才留在 <pre> 里。
            is_prose = not _ALIGNED_RE.search(s)
            if s.startswith("【") or (is_prose and len(s) > 24 and not s.startswith(_NOTE_LEAD)):
                if pre:
                    out.append(f'<div class="md-table-wrap"><pre class="md-fixed">'
                               f'{_esc(chr(10).join(pre))}</pre></div>')
                    pre = []
                if s.startswith("【") and len(s) <= 40:
                    out.append(f'<h4 class="md-h4">{_inline(s)}</h4>')
                else:
                    out.append(f'<p class="md-p{" md-note" if s.startswith(_NOTE_LEAD) else ""}">'
                               f'{_inline(s)}</p>')
            else:
                pre.append(_strip_inline_marks(r))
        if pre:
            out.append(f'<div class="md-table-wrap"><pre class="md-fixed">'
                       f'{_esc(chr(10).join(pre))}</pre></div>')

    for ln in lines:
        if set(ln.strip()) == {"-"} and len(ln.strip()) >= 3:      # 分隔线：切段
            flush()
            continue
        seg.append(_strip_inline_marks(ln))
    flush()
    return "\n".join(out)


def _looks_pre(ln: str) -> bool:
    """这行像**定宽对齐表**吗？（本项目特有扩展，理由见模块 docstring）"""
    if not ln.strip():
        return False
    if _RULE_RE.match(ln):
        return True
    if ln.startswith("  ") and ln.strip():
        return True
    return bool(_ALIGNED_RE.search(ln))


#: 给执行者看的过程提示行（**不进对外 HTML**；见 `strip_scaffold`）
_SCAFFOLD_RE = re.compile(r"⛔\s*待\s*(?:agent|LLM)|防假读门禁|供人话层解读用")


def strip_scaffold(md: str) -> str:
    """**对外 HTML 不渲染 agent 脚手架行**（v1.8.0；首轮独立审查附注）。

    分步 md 里给 agent 看的「⛔ 待 agent 完成」与内部流程语（如「防假读门禁：只写文件名不算」）
    是**过程提示**，不该出现在交付给客户的 `report.html` 里——v1.7.0 之前它们会原样渲染进附录。
    只丢这些行，md 原文（`md_full` / 磁盘文件）保持逐字不动。
    """
    return "\n".join(ln for ln in md.splitlines() if not _SCAFFOLD_RE.search(ln))


#: 「工程信息」引文：本节由脚本/agent 生成的说明、数据来源与加载清单（正文里不该铺开）
_ENG_QUOTE_RE = re.compile(r"^\s*>\s*本节.{0,40}(脚本|agent).{0,60}(references|数据来源)")


def _strip_inline_marks(s: str) -> str:
    """固定宽度块里不做内联渲染，所以要把 `**x**` 与 `` `x` `` 还原成纯文本（v1.8.1）。

    之前这些标记会原样印在报告里（`**解读本层时必须**`、`` `SKILL.md` ``），很难看。
    """
    s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
    return s.replace("`", "")


def _extract_eng_info(md: str, *, skip_title: str | None = None) -> tuple[str, list[tuple[str, str, str]]]:
    """把「不该铺在正文里」的块摘出来，返回（正文 md，[(组, 小标题, 内容), …]）。

    v1.8.1——报告正文只留给人看的东西；机器件一律收进本节末尾的折叠区：
      eng   组：① `` ```text 【本节·输出】… `` ② 「本节由脚本/agent 生成…」引文
                ③ 「断语模板索引」固定宽度块
      draft 组：④ 「══ 主题 · 吉凶 ══」评分块（`narrative` 写的机器腔，人话层已经覆盖它）
                ⑤ 「#### 底稿」五段式判据与算式
    同时把标题理顺：残留的裸 `## 正文` 去掉，把承载人话层的那个标题改名为正文。
    """
    lines = md.splitlines()
    out: list[str] = []
    eng: list[tuple[str, str, str]] = []
    seen: set[str] = set()

    def add(group: str, label: str, body: str) -> None:
        key = re.sub(r"\s+", "", body)[:60]
        if key and key not in seen:
            seen.add(key)
            eng.append((group, label, _strip_inline_marks(body)))

    i = 0
    while i < len(lines):
        ln = lines[i]
        # ① 围栏块里的 【本节·输出】
        if ln.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            body = "\n".join(lines[i + 1:j])
            if "【本节·输出】" in body:
                add("eng", "本节·输出（脚本写入，供 agent 复核）", body)
                i = j + 1
                continue
        # ② 本节说明引文
        if _ENG_QUOTE_RE.match(ln):
            add("eng", "本步说明（脚本生成）", ln.lstrip("> ").strip())
            i += 1
            continue
        # ③ 断语模板索引固定宽度块：分隔线 + 【断语模板索引…】
        if (set(ln.strip()) == {"-"} and i + 1 < len(lines)
                and any(label in lines[i + 1] for label in ("【断语模板索引", "【主题依据索引"))):
            k = i
            block = []
            while k < len(lines) and lines[k].strip():
                block.append(lines[k])
                k += 1
            add("draft", "主题依据索引（本盘的关键点）", "\n".join(block))
            i = k
            continue
        # ④ 评分块：══ 主题 · 吉凶 ══ …（到下一个标题或下一个评分块）
        if re.match(r"^══.*══$", ln.strip()):
            k = i + 1
            while k < len(lines) and not re.match(r"^(══|#{1,4} )", lines[k].strip()):
                k += 1
            add("draft", f"评分与依据：{ln.strip().strip('═ ')}", "\n".join(lines[i:k]).rstrip())
            i = k
            continue
        # ⑤ 底稿块：#### 底稿（…）…（到下一个标题）
        if ln.startswith("#### 底稿"):
            k = i + 1
            while k < len(lines) and not re.match(r"^#{2,4} ", lines[k]):
                k += 1
            add("draft", "五段式底稿（判据、强度算式与锚点）", "\n".join(lines[i:k]).rstrip())
            i = k
            continue
        out.append(ln)
        i += 1

    text = "\n".join(out)
    # 标题理顺：内容被摘走后的空标题（下一个标题紧跟其后）合并掉——
    # v1.8.1 生成端已把顺序定成「解读在前、复核在后」，这里只清空壳。
    text = re.sub(r"(?m)^(#{2,4} [^\n]+)\n\s*\n(?=#{2,4} )", "", text)
    if skip_title:
        # 节外壳已经印了「06 · 断语与解读」，md 里再来一个一模一样的很丑
        m = re.match(r"\s*#{1,4}\s*(.+?)\s*\n", text)
        if m and (skip_title in m.group(1) or m.group(1) in skip_title):
            text = text[m.end():]
    return text, eng


#: 断语主题的固定顺序（`references/09` 第四节）——报告里每个主题各自成卡，不摊成一片。
#: v1.11.0：**从 `verdicts.TOPICS` 派生**，不再手抄——否则加主题时这里先落后（13 个主题漏同步过）。
_TOPIC_ORDER = tuple(t.name for t in _vd.TOPICS)


def _wrap_topic_cards(html: str) -> str:
    """把每个解读主题包成**独立卡片**（v1.8.1）。

    用户反馈：自身/求财/事业/感情… 早期几个主题连成一片「摊大饼」，找不着边界。
    这里按主题标题切分，各自 `section.topic-card`，带标题栏与锚点（`#topic-3` 可直接跳转）。
    """
    pat = re.compile(r'<h([34]) class="md-h\1">(' + "|".join(map(re.escape, _TOPIC_ORDER)) + r')</h\1>')
    hits = list(pat.finditer(html))
    if not hits:
        return html
    parts = [html[:hits[0].start()]]
    last_end = len(html)
    for n, m in enumerate(hits):
        end = hits[n + 1].start() if n + 1 < len(hits) else len(html)
        # 卡片后面若还有非主题标题（agent 复核项 / 口径与不确定），把那段留给正文
        tail = html[m.end():end]
        nxt = re.search(r'<h[34] class="md-h[34]">', tail)
        if nxt:
            end = m.end() + nxt.start()
        parts.append(f'<section class="topic-card" id="topic-{n + 1}">'
                     f'<h3 class="topic-title">{m.group(2)}</h3>'
                     f'{html[m.end():end]}</section>')
        last_end = end
    parts.append(html[last_end:])
    return "\n".join(parts)


def md_to_html(md: str, *, skip_title: str | None = None) -> str:
    """极简 Markdown → HTML（子集见模块 docstring）。

    只支持子集内的结构；其余一律当段落转义输出。**故意不做**：嵌套列表、内联 HTML、
    链接、图片、脚注——不做就不会猜错。

    v1.8.1：「工程信息」（本节·输出、本步说明、断语模板索引）摘出来收进本节末尾的**折叠块**，
    正文只留给人看的内容；固定宽度块里的 `**` 与反引号还原成纯文本。
    """
    md, eng = _extract_eng_info(md, skip_title=skip_title)
    out: list[str] = []
    lines = md.splitlines()
    i = 0
    in_code = False
    in_pre = False
    in_table = False
    list_tag: str | None = None

    pre_buf: list[str] = []

    def close_pre() -> None:
        nonlocal in_pre
        if in_pre:
            # v1.8.2：定宽块先试着转成真表格，转不了才原样保留
            out.append(_fixed_block_html(pre_buf) if pre_buf else "")
            pre_buf.clear()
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
                out.append('<pre class="md-fence">')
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
            out.append(f'<h{lvl} class="md-h{lvl}">{_inline(m.group(2))}</h{lvl}>')
            i += 1
            continue
        if ln.lstrip().startswith("|") and i + 1 < len(lines) and \
                re.match(r"^\s*\|[\s:\-|]+\|\s*$", lines[i + 1]):
            close_list(); close_pre()
            out.append('<table class="md-table"><thead><tr>')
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
                in_pre = True
            pre_buf.append(ln)
            i += 1
            continue
        close_pre()
        # v1.26.0：行动段块——`**能做的方向**：` 单独一行 + 后续短行（每行一条建议），
        # 整块渲染成加粗、字号略大的建议框；不确定/撤回另起一段，不混进这里。
        if re.match(r"^\*\*能做的方向\*\*[：:]\s*$", ln.strip()):
            close_list()
            j = i + 1
            items: list[str] = []
            while (j < len(lines) and lines[j].strip()
                   and not lines[j].lstrip().startswith("#")):
                item = re.sub(r"^[-*]\s*", "", lines[j].strip())
                if item:
                    items.append(item)
                j += 1
            lis = "".join(f"<li>{_inline(x)}</li>" for x in items)
            out.append('<div class="md-advice"><p class="md-advice-title">能做的方向</p>'
                       f'<ul class="md-advice-list">{lis}</ul></div>')
            i = j
            continue
        if ln.startswith(">"):
            close_list()
            out.append(f'<blockquote class="md-quote">{_inline(ln.lstrip("> "))}</blockquote>')
            i += 1
            continue
        m = re.match(r"^\s*[-*] (.*)$", ln)
        if m:
            if list_tag != "ul":
                close_list(); out.append('<ul class="md-list">'); list_tag = "ul"
            out.append(f"<li>{_inline(m.group(1))}</li>")
            i += 1
            continue
        m = re.match(r"^\s*\d+\. (.*)$", ln)
        if m:
            if list_tag != "ol":
                close_list(); out.append('<ol class="md-list md-list-ordered">'); list_tag = "ol"
            out.append(f"<li>{_inline(m.group(1))}</li>")
            i += 1
            continue
        close_list()
        _advice = ln.lstrip().startswith(("**能做的方向**", "能做的方向"))
        out.append(f'<p class="md-p{" md-advice" if _advice else ""}">{_inline(ln)}</p>')
        i += 1
    close_table(); close_list(); close_pre()
    if in_code:
        out.append("</pre>")
    html = "\n".join(out)
    html = _wrap_topic_cards(html)
    if eng:
        # v1.8.1：工程信息与底稿分两组收进本节末尾的折叠块——正文只留给人看的内容
        for group, title in (("eng", "工程信息（加载清单 / 本步输出 / 模板索引）"),
                             ("draft", "复核底稿（评分与依据 · 五段式判据）")):
            items = [x for x in eng if x[0] == group]
            if not items:
                continue
            html += (f'\n<details class="eng-info"><summary>{_esc(title)}'
                     f' · {len(items)} 项</summary>')
            for _g, label, body in items:
                html += (f'<p class="eng-label">{_esc(label)}</p>'
                         f'<pre class="md-fence">{_esc(body)}</pre>')
            html += "</details>"
    return html


# ── 内嵌模板与 CSS（G5：class/id ≥ 40、CSS ≥ 6 KB）────────────────────
_CSS = """
/* ── astro-chart 报告样式（v1.6.0）────────────────────────────────
   自建 class 体系。这些 class 不是审美偏好，是**信息层级**：
   用户应当一眼分出「盘面 / 断语 / 应期窗口 / 风险 / 附录全文」五层。
   ─────────────────────────────────────────────────────────────── */
:root{
  --fg:#1b1f24; --muted:#5b6673; --line:#d8dee4; --bg:#fbfcfd; --card:#fff;
  --code:#f2f5f8; --accent:#0b5fa5; --accent-soft:#e8f1fa;
  --warn:#8a5a00; --warn-soft:#fff6e0; --bad:#8d2b2b; --bad-soft:#fdeeee;
  --ok:#1c6b3c; --ok-soft:#eaf7ef; --gold:#8a6d1f; --gold-soft:#fbf4df;
  --radius:10px; --shadow:0 1px 2px rgba(27,31,36,.06);
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--fg);
  font:15px/1.75 -apple-system,"Segoe UI","Noto Sans CJK SC","Microsoft YaHei",sans-serif}
a{color:var(--accent)}
code,.md-code{background:var(--code);border-radius:4px;padding:1px 5px;
  font-family:ui-monospace,Consolas,"Cascadia Mono",monospace;font-size:13px}
.md-fence code{background:none;padding:0}

/* 顶部：标题 + 徽章 + 目录导航 */
.report-header{position:sticky;top:0;z-index:9;background:var(--card);
  border-bottom:1px solid var(--line);padding:14px 24px;box-shadow:var(--shadow)}
.report-title{margin:0 0 4px;font-size:19px;letter-spacing:.2px}
.report-meta{color:var(--muted);font-size:13px}
.badge-row{margin:8px 0 2px;display:flex;flex-wrap:wrap;gap:6px}
.badge{display:inline-block;border:1px solid var(--line);border-radius:999px;
  padding:1px 10px;font-size:12px;background:var(--code);color:var(--muted)}
.badge-kind{background:var(--accent-soft);color:var(--accent);border-color:#c3ddf3}
.badge-version{background:var(--accent-soft);color:var(--accent)}
.badge-degraded{background:var(--warn-soft);color:var(--warn);border-color:#f0d9a8;font-weight:600}
.badge-review{background:var(--ok-soft);color:var(--ok);border-color:#bfe3cd}
.badge-review-pending{background:var(--warn-soft);color:var(--warn);border-color:#f0d9a8}
.toc-nav{margin-top:8px;display:flex;flex-wrap:wrap;gap:4px 14px}
.toc-link{font-size:13.5px;text-decoration:none;border-bottom:1px dotted transparent}
.toc-link:hover{border-bottom-color:var(--accent)}

/* 主体 */
.report-main{max-width:1120px;margin:0 auto;padding:22px 24px 8px}
.report-section{border-top:1px solid var(--line);padding:20px 0 10px}
.report-section:first-of-type{border-top:none}
.section-title{margin:0 0 4px;font-size:17px}
.section-note{color:var(--muted);font-size:13px;margin:0 0 12px}
.layer-facts{border-left:3px solid #c3ddf3;padding-left:14px}
.layer-transit{border-left:3px solid #cfe6d8;padding-left:14px}
.layer-verdict{border-left:3px solid #e6d3a3;padding-left:14px}
.layer-risk{border-left:3px solid #eec9c9;padding-left:14px}
.layer-appendix{border-left:3px solid var(--line);padding-left:14px}
.layer-guide{border-left:3px solid #bde3c8;padding-left:14px}

/* 盘面三栏 */
.chart-panel{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));
  gap:14px;margin:10px 0 6px}
.panel-col{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);
  padding:10px 12px;box-shadow:var(--shadow)}
.panel-planets{border-top:3px solid #6f9fd0}
.panel-houses{border-top:3px solid #79b489}
.panel-angles{border-top:3px solid #c9a24a}
.panel-title{margin:0 0 8px;font-size:14px;color:var(--muted);letter-spacing:.4px}
.planet-table,.house-table,.angle-table,.aspect-table,.timing-table{width:100%;
  border-collapse:collapse;font-size:13.5px}
.planet-table th,.house-table th,.angle-table th,.aspect-table th,.timing-table th,.pattern-table th{
  background:var(--code);border-bottom:1px solid var(--line);padding:5px 6px;text-align:left}
.planet-table td,.house-table td,.angle-table td,.aspect-table td,.timing-table td,.pattern-table td{
  border-bottom:1px solid #eef1f4;padding:4px 6px;vertical-align:top}
.aspect-grid{margin:10px 0 4px}
.aspect-table td.orb,.timing-table td.orb,.pattern-table td.orb{
  font-variant-numeric:tabular-nums;text-align:right}
.pattern-grid{margin:10px 0 4px}
.pattern-table td.pat-id{color:var(--muted);font-size:11.5px}

/* 标签（逆行/燃烧/尊贵） */
.tag{display:inline-block;border-radius:4px;padding:0 6px;font-size:11.5px;margin-right:3px}
.tag-retro{background:var(--bad-soft);color:var(--bad)}
.tag-combust{background:var(--warn-soft);color:var(--warn)}
.tag-dignity{background:var(--ok-soft);color:var(--ok)}
.tag-speed{background:var(--accent-soft);color:var(--accent)}
.tag-legend{margin-top:10px;color:var(--muted);font-size:12.5px;
  border-top:1px dashed var(--line);padding-top:8px}

/* 应期窗口卡 */
.window-card{background:var(--card);border:1px solid var(--line);border-left:4px solid #b9a06a;
  border-radius:var(--radius);padding:10px 14px;margin:10px 0;box-shadow:var(--shadow)}
.window-card .window-title{font-weight:600;margin:0 0 4px}
.window-card .window-range{color:var(--muted);font-size:13px;font-variant-numeric:tabular-nums}
.window-card .window-theme{margin:6px 0 0}
.timing-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}
.timing-row{border-bottom:1px dashed var(--line);padding:4px 0;font-size:13.5px}

/* 断语框 */
.verdict-box{background:var(--gold-soft);border:1px solid #ecdcb0;border-radius:var(--radius);
  padding:12px 14px;margin:10px 0}
.verdict-box .verdict-head{font-weight:600;margin:0 0 6px}
.verdict-severity{display:inline-block;border-radius:4px;padding:0 7px;font-size:12px;
  background:var(--warn-soft);color:var(--warn);margin-left:6px}
.verdict-item{margin:6px 0}
.verdict-item .verdict-label{color:var(--muted);font-size:12.5px}

/* 风险与反证 */
.risk-card{background:var(--bad-soft);border:1px solid #f0d6d6;border-radius:var(--radius);
  padding:10px 14px;margin:10px 0}
.risk-list{margin:6px 0 0;padding-left:18px}
.risk-list li{margin:3px 0}

/* 附录全文 */
.appendix-md{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);
  padding:12px 16px}
.appendix-md .md-fixed{font-size:12.5px}

/* 独立审查结论 */
.review-summary{background:var(--ok-soft);border:1px solid #bfe3cd;border-radius:var(--radius);
  padding:10px 14px;margin:8px 0}
.review-summary.review-pending{background:var(--warn-soft);border-color:#f0d9a8}
.review-confirmation{margin-top:10px;padding:8px 10px;background:var(--ok-soft);
  border:1px solid #bfe3cd;border-radius:var(--radius)}
.review-list{margin:6px 0 0 18px;padding:0;font-size:13px;line-height:1.6}
.review-list li{margin:2px 0}
.review-finding{font-size:13px;margin:4px 0}
.severity{font-weight:600}
.severity-s0{color:#7a1f1f}.severity-s1{color:var(--bad)}.severity-s2{color:var(--warn)}
.severity-s3{color:#4a5560}.severity-s4{color:var(--muted)}

/* 机器可读条与页脚 */
.provenance-strip{margin-top:14px;color:var(--muted);font-size:12.5px;
  border-top:1px dashed var(--line);padding-top:8px;word-break:break-all}
.degraded-strip{background:var(--warn-soft);border:1px solid #f0d9a8;border-radius:var(--radius);
  padding:8px 12px;margin:10px 0;color:var(--warn);font-size:13.5px}
.report-footer{border-top:1px solid var(--line);margin-top:18px;padding:14px 24px;
  color:var(--muted);font-size:13px}
.footer-note{margin:2px 0}

/* markdown 子集渲染出来的元素 */
.md-h2,.md-h3,.md-h4{line-height:1.35;margin:14px 0 6px}
.md-h5,.md-h6{line-height:1.35;margin:12px 0 6px;color:var(--muted)}
.md-p{margin:6px 0}
.md-fixed,.md-fence{background:var(--code);border:1px solid var(--line);border-radius:6px;
  padding:10px 12px;overflow:auto;font:12.5px/1.55 ui-monospace,Consolas,monospace;
  white-space:pre-wrap}
.md-table{width:100%;border-collapse:collapse;margin:8px 0;font-size:13.5px}
.md-table th,.md-table td{border:1px solid var(--line);padding:5px 7px;text-align:left;vertical-align:top}
.md-table th{background:var(--code)}
/* v1.8.2：定宽文本表转成的真表格——窄屏横向滚动，说明行单独排版 */
.md-table-wrap{overflow-x:auto;margin:8px 0}
.md-table-wrap .md-table{margin:0;min-width:100%}
.md-note{color:var(--muted);font-size:13px;margin:6px 0}
.md-quote{margin:8px 0;padding:6px 12px;border-left:3px solid var(--line);color:var(--muted);
  background:#f7f9fb}
.md-list{margin:6px 0 6px 4px;padding-left:20px}
.md-list-ordered{list-style:decimal}
.md-strong{font-weight:600}
.md-advice{font-size:15px;font-weight:600;line-height:1.75;background:var(--code);
  border-left:3px solid var(--accent);border-radius:6px;padding:9px 13px;margin:12px 0}
.md-advice-title{margin:0 0 4px;font-size:15px;font-weight:700}
.md-advice-list{margin:2px 0 0;padding-left:18px}
.md-advice-list li{margin:3px 0}
.step-meta{color:var(--muted);font-size:12.5px;margin:0 0 8px}
/* v1.8.1：工程信息（加载清单 / 本节·输出 / 模板索引）默认收起，不占正文视线 */
.eng-info{margin:14px 0 0;border:1px solid var(--line);border-radius:var(--radius);background:var(--card)}
.eng-info>summary{cursor:pointer;padding:7px 10px;font-size:12.5px;color:var(--muted);user-select:none}
.eng-info>summary:hover{color:var(--ink)}
.eng-info .eng-label{margin:8px 10px 4px;font-size:12px;color:var(--muted)}
.eng-info pre{margin:0 10px 8px;font-size:12px;max-height:280px;overflow:auto}
/* v1.8.1：解读主题各自成卡（每个主题一张），不摊成一片 */
.topic-card{background:var(--card);border:1px solid var(--line);border-left:3px solid var(--accent);
  border-radius:var(--radius);padding:12px 16px 14px;margin:14px 0;scroll-margin-top:12px}
.topic-card .topic-title{margin:0 0 8px;font-size:17px;font-weight:600;color:var(--ink);
  padding-bottom:6px;border-bottom:1px dashed var(--line)}
.topic-card .md-p:first-of-type{margin-top:0}
.topic-card .eng-info{margin-top:10px;background:transparent}
.empty-note{color:var(--muted);font-style:italic}

/* v1.7.0：星盘图（报告首页，图在 `盘面（本命）` 之前） */
.layer-chart{border-left-color:#8a6d3b}
.chart-figure{margin:0;display:grid;grid-template-columns:minmax(320px,1.15fr) minmax(230px,0.85fr);
  gap:16px;align-items:start;background:#fff;border:1px solid var(--line);border-radius:10px;padding:14px}
.chart-svg-frame{background:#fff;border:1px solid var(--line);border-radius:8px;padding:6px;overflow:auto}
.chart-svg-frame svg{display:block;width:100%;height:auto;max-width:640px;margin:0 auto}
.chart-facts{list-style:none;margin:0;padding:0;font-size:13px}
.chart-facts li{margin:0 0 6px;line-height:1.55}
.chart-facts .cf-k{display:inline-block;min-width:56px;color:var(--muted)}
.chart-caption{grid-column:1 / -1;color:var(--muted);font-size:12.5px;line-height:1.6;
  border-top:1px dashed var(--line);padding-top:8px}
.chart-chip{display:inline-block;padding:1px 8px;border-radius:10px;background:var(--code);
  border:1px solid var(--line);margin-right:6px;font-size:12px}
.chart-note{color:var(--muted);font-size:12.5px;margin:8px 0 0}
.chart-missing{background:#fff8e1;border:1px solid #e0c97f;border-radius:8px;padding:10px 12px;
  color:#6b5a17;font-size:13px}
@media (max-width:900px){.chart-figure{grid-template-columns:1fr}}

@media print{
  .report-header{position:static}
  .report-section{break-inside:avoid}
  .toc-nav{display:none}
}
"""
#: 公开别名（`lib/layers.py` 的兼容渲染路径与一致性检查会引用）
CSS = _CSS


# ── 由产物目录构建 schema 数据（A2：数据源 = chart-data.json + md 全文）──
def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def _digest(text: str) -> dict:
    """分步 md 的指纹（v1.8.5）：`报告数据.json` 只存它，正文以磁盘 md 为唯一源。"""
    return {"sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "chars": len(text), "lines": len(text.splitlines())}


def _step_files(d: Path, data: dict) -> dict[str, str]:
    """从 `chart-data.json#/files` 取分步 md 文件名（含 00-目录/附论之外的 NN-*.md）。"""
    got: dict[str, str] = {}
    for name in (data.get("files") or {}):
        m = re.match(r"^(\d\d)-.+\.md$", str(name))
        if m:
            got[m.group(1)] = str(name)
    if got:
        return dict(sorted(got.items()))
    # 回退：直接扫磁盘（chart-data.json 缺 files 时的容错路径）
    for p in sorted(d.glob("[0-9][0-9]-*.md")):
        got[p.name[:2]] = p.name
    return got


def _parse_appendix_declared(text: str) -> dict:
    """从附论口径表里读出**被声明的**口径（口径串一致性判据的数据源）。

    只有写成 `N 种（甲/乙/丙）` 才算「对相位种类做了声明」——没写数字就是**不声明**，
    此时不做一致性判据（本命口径的权威是引擎默认值，不由附论自述）。
    """
    declared: dict = {"aspect_kinds": [], "aspect_kind_count": None, "orb_note": "",
                      "participants": "", "house_system": "", "kind_text": ""}
    for ln in text.splitlines():
        s = ln.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 2:
            continue
        key, val = cells[0], cells[1]
        if key == "相位种类":
            declared["kind_text"] = val
            # 只有 `N 种（甲/乙/丙）` 这种显式声明才被当作口径声明；
            # 括注里点到的种类才算声明，正文里一句「不套用 X」不构成声明。
            m = re.search(r"(\d+)\s*种\s*[（(]([^）)]*)[）)]", val)
            if m:
                declared["aspect_kind_count"] = int(m.group(1))
                inner = m.group(2)
                declared["aspect_kinds"] = [cn for cn in _LOGICAL_TO_ENGINE if cn in inner]
        elif key == "容许度":
            declared["orb_note"] = val
        elif key == "参与点":
            declared["participants"] = val
        elif key == "宫位制":
            declared["house_system"] = val
    return declared


def _parse_review(text: str) -> dict | None:
    """读 `07-独立校验.md` 的 `## 独立审查结论`（B2 的落盘槽位）。"""
    idx = text.find(REVIEW_HEADING)
    if idx < 0:
        return None
    body = text[idx + len(REVIEW_HEADING):]
    nxt = body.find("\n## ")
    if nxt >= 0:
        body = body[:nxt]
    out: dict = {"verdict": "", "final_status": "", "reviewed_at": "", "findings": [],
                 "remediated": [], "sections": text.count(REVIEW_HEADING),
                 "raw": body.strip(), "scalar_errors": []}
    for key in ("verdict", "final_status", "reviewer", "reviewed_at", "confirmation"):
        if len(re.findall(r"^-\s*" + key + r"\s*[:：]", body, re.M)) > 1:
            out["scalar_errors"].append(f"审查字段 {key} 重复：禁止首次或末次覆盖")
    m = re.search(r"^-\s*verdict\s*[:：]\s*(.*)$", body, re.M)
    if m:
        out["verdict"] = m.group(1).strip().strip("`")
    # 审查快照与修正状态是两件事；v1.27 起修正状态还须同一 reviewer 的 confirmation 才有效。
    # `verdict` 逐字保留 FAIL/PASS 快照；`final_status` 由主流程在逐条修正后写。闸门读 final_status。
    m = re.search(r"^-\s*final_status\s*[:：]\s*(.*)$", body, re.M)
    if m:
        out["final_status"] = m.group(1).strip().strip("`")
    m = re.search(r"^-\s*reviewed_at\s*[:：]\s*(.*)$", body, re.M)
    if m:
        out["reviewed_at"] = m.group(1).strip().strip("`")
    m = re.search(r"^-\s*reviewer\s*[:：]\s*(.*)$", body, re.M)
    if m:
        out["reviewer"] = m.group(1).strip().strip("`")
    # 逐行收集 findings / remediated：**续行（缩进的编号行）要收进去**（B5）
    #
    # 边界规则（v1.27-N3）：续行只在“同一个字段条目”的普通正文里生效。
    # 遇到 Markdown 标题、引用块、表格、代码围栏、其他字段，一律结束续行；
    # 否则审查记录后面的「### 独立核查范围与证据」会被吞进最后一条 remediated。
    field: str | None = None
    for ln in body.splitlines():
        raw = ln
        s = ln.strip()
        if not s:
            continue
        indented = bool(raw[:1].isspace())
        if s.startswith("- findings") or s.startswith("- remediated"):
            field = "findings" if s.startswith("- findings") else "remediated"
            # 仅拆字段分隔符；问题正文可能还含文件行号及中文冒号。
            out[field].append(re.split(r"[:：]", s, maxsplit=1)[-1].strip())
        elif s.startswith(("#", ">", "|", "```")):
            field = None                      # 标题/引用/表格/围栏：结束续行
        elif s.startswith("- ") and not indented:
            field = None                      # 其他字段：结束续行
        elif field:
            out[field][-1] = (out[field][-1] + " " + s).strip()
    # confirmation：允许写成单行 JSON；解析失败或类型不对时保留诊断信息，
    # 交给 _review_state/_validate_review 做 fail-closed 处理，不能在这里静默清空。
    m = re.search(r"^-\s*confirmation\s*[:：]\s*(.+)$", body, re.M)
    if m:
        raw_conf = m.group(1).strip()
        try:
            out["confirmation"] = json.loads(raw_conf)
        except (ValueError, TypeError):
            out["confirmation"] = None
            out["confirmation_note"] = "confirmation 不是合法 JSON（须为单行 JSON 对象）"
        else:
            if not isinstance(out["confirmation"], dict):
                out["confirmation_note"] = (
                    "confirmation 顶层必须是 JSON 对象（含 status/reviewer/confirmed_at/items）")
    return out


def _find_chart_svg(d: Path) -> Path | None:
    """按 `CHART_SVG_PRIORITY` 挑一个星盘 SVG；没有就 None。"""
    for pat in CHART_SVG_PRIORITY:
        hits = sorted(p for p in d.glob(pat) if p.is_file())
        if hits:
            return hits[0]
    return None


def _sanitize_svg(text: str) -> tuple[str, list[str]]:
    """清掉声明/注释 + 逐项查危险构造。返回 (SVG 文本, 问题列表)。

    SVG 是**引擎自己**用 `ChartDrawer` 画的，但仍然不信任：报告要当自包含 HTML 交付，
    里面塞进 `<script>`/事件属性就是把报告变成可执行文件。
    """
    problems: list[str] = []
    t = text.lstrip("\ufeff")
    t = re.sub(r"^\s*<\?xml[^>]*\?>\s*", "", t)
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    for rx, name in _SVG_FORBIDDEN:
        if rx.search(t):
            problems.append(f"星盘图里出现不允许的构造：{name}")
            t = rx.sub(" ", t)
    if not re.search(r"<\s*svg\b", t):
        problems.append("星盘图不是 <svg>（首 80 字符：" + t[:80].replace("\n", " ") + "）")
    return t, problems


def load_chart_svg(outdir: str | Path, *, fallback_rd: dict | None = None) -> dict:
    """读产物目录里的星盘 SVG（v1.7.0：报告首页要用）。

    目录里没有 SVG 文件时，**沿用** `报告数据.json#/natal/chart` 里已内嵌的那份——
    `--republish-layers` 的语义是「只重渲染、不重算」，不能因为文件被挪走就把图丢了。
    """
    d = Path(outdir)
    p = _find_chart_svg(d)
    if p is None:
        old = ((fallback_rd or {}).get("natal") or {}).get("chart") or {}
        if old.get("svg"):
            return {"file": old.get("file"), "bytes": len(str(old["svg"]).encode("utf-8")),
                    "svg": old["svg"], "problems": [],
                    "note": "目录里已找不到 SVG 文件，沿用 `报告数据.json` 里已内嵌的那份（没有重算）"}
        return {"file": None, "bytes": 0, "svg": "", "problems": [], "note": ""}
    try:
        raw = p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return {"file": p.name, "bytes": 0, "svg": "", "problems": [f"读不出星盘图：{exc}"],
                "note": ""}
    svg, problems = _sanitize_svg(raw)
    return {"file": p.name, "bytes": len(svg.encode("utf-8")), "svg": svg,
            "problems": problems, "note": ""}


def _natal_block(data: dict, *, chart: dict | None = None) -> dict:
    params = (data.get("params") or {})
    aspects = data.get("aspects") or []
    planets = []
    for key, p in (params.get("planets") or {}).items():
        tags: list[str] = []
        if p.get("retrograde"):
            tags.append("tag-retro")
        if p.get("precision_class") == "approximate":
            tags.append("tag-speed")
        planets.append({
            "key": key,
            "name": p.get("name"),
            "name_cn": p.get("name_cn") or p.get("name"),
            "sign": p.get("sign"),
            "sign_cn": p.get("sign_cn"),
            "degree_in_sign": p.get("degree_in_sign"),
            "absolute_degree": p.get("absolute_degree"),
            "house": p.get("house"),
            "retrograde": bool(p.get("retrograde")),
            "precision_class": p.get("precision_class"),
            "tags": tags,
        })
    houses = []
    for i in range(1, 13):
        h = (params.get("houses") or {}).get(f"{i}宫")
        if not h:
            continue
        houses.append({"index": i, "label": h.get("label") or "",
                       "sign": h.get("sign"), "sign_cn": h.get("sign_cn"),
                       "cusp_absolute_degree": h.get("cusp_absolute_degree")})
    norm_aspects = []
    from lib.report import ASPECT_CN, POINT_CN
    for a in aspects:
        name = a.get("aspect") or a.get("aspect_cn") or ""
        norm_aspects.append({
            # 星名一律映射成中文（chart/forecast 的 `aspects` 里存的是引擎英文名）
            "p1": a.get("p1_cn") or POINT_CN.get(a.get("p1"), a.get("p1")),
            "p2": a.get("p2_cn") or POINT_CN.get(a.get("p2"), a.get("p2")),
            "aspect": name,
            "aspect_cn": a.get("aspect_cn") or ASPECT_CN.get(name, _ASPECT_CN.get(name, name)),
            "orb": a.get("orb"),
            "aspect_degrees": a.get("aspect_degrees"),
            "movement": a.get("movement"),
        })
    from lib.report import HOUSE_LABEL_CN  # 单一权威：宫位中文名只在 lib/report.py 定义
    for p in planets:
        p["house_cn"] = HOUSE_LABEL_CN.get(p.get("house") or "",
                                           (p.get("house") or "").replace("_", " "))
    return {
        "birth_time_sensitivity": data.get("birth_time_sensitivity") or {"status":"not_computed","note":"未计算"},
        "birth": params.get("birth") or {},
        "config": params.get("config") or {},
        "angles": params.get("angles") or {},
        "diurnal": params.get("diurnal"),
        "planets": planets,
        "houses": houses,
        "aspects": norm_aspects,
        "classical": data.get("classical") or {},
        # v1.8.0：格局检测结果（唯一实现在 `lib/patterns.py`；缺字段＝该产物没有格局段，
        # 不是「没有格局」——报告里印的永远是这份列表本身）
        "patterns": data.get("patterns") or [],
        # v1.7.0：报告首页的星盘图（内嵌 SVG；没有图时是空对象，不是缺字段）
        "chart": chart or {"file": None, "bytes": 0, "svg": "", "problems": [], "note": ""},
    }


def _transit_block(data: dict) -> dict:
    """流年块：区间、计数、应期窗口。

    v1.7.0（首轮独立审查 S3.4）：**这里原来读的全是不存在的键**——`range` 里只有
    `{start_year, end_year, events}`，`solar_arc_by_year` 是 `{年份: 度数}` 的 dict 而不是
    list，于是报告里「精准成相/流年事件」全印「—」、应期窗口一张卡都没有（而 `06` 的正文明明
    写了可用窗口）。现在按**真实字段**取值，窗口用 `timing.profection` 的年段（它本来就是
    「年主星窗口」），并容忍上游以后给出结构化 `windows`。
    """
    timing = data.get("timing") or {}
    rng = data.get("range") or {}
    windows: list[dict] = []
    for row in (timing.get("profection") or []):
        if not isinstance(row, dict):
            continue
        start, end = str(row.get("year_start") or ""), str(row.get("year_end") or "")
        if not (start and end):
            continue
        windows.append({
            "title": (f"第 {row.get('house')} 宫 · 年主星 "
                      f"{row.get('lord_cn') or row.get('lord') or '—'}"),
            "start": start, "end": end, "techniques": ["主星限（整宫年）"],
            "theme": f"{row.get('sign_cn') or ''}（{row.get('age', '—')} 岁）",
        })
    for row in (data.get("windows") or []):
        if isinstance(row, dict) and row.get("start"):
            windows.append(row)
    events = rng.get("events")
    return {
        "range": rng or None,
        "counts": {"event_count": events,
                   "exact_count": events,
                   "eclipse_count": rng.get("eclipses")},
        "timing": timing if isinstance(timing, dict) else {},
        "windows": windows,
    }


def _review_section_template() -> list[str]:
    """三个入口写进 `07-独立校验.md` 的固定小节（B2：终审落盘槽位）。

    字段契约（v1.27）：
    - 初始审查：verdict / reviewer / reviewed_at / findings / remediated；
    - 初审 FAIL 后修正：原 verdict 保留，另写 `- final_status: PASS`，
      并由**同一 reviewer** 写一行 `- confirmation: <JSON>`（status/reviewer/
      confirmed_at/items，items 每项含 id/status/evidence）。
    """
    return [
        "", REVIEW_HEADING, "",
        "- verdict: 未审查",
        "- reviewer: —",
        "- reviewed_at: —",
        "- findings: 无",
        "- remediated: 无",
        "- final_status: —",
        "",
        "> 修正确认（仅在初审 FAIL 后、由同一独立审查者逐项确认修改时使用）：把下一行"
        "从引用块中的示例改成单行 JSON；confirmation.reviewer 必须与原 reviewer 相同，"
        "confirmed_at 为带时区 ISO 时间且不早于 reviewed_at，items 必须覆盖全部 finding 编号。",
        '> `- confirmation: {"status":"PASS","reviewer":"<原 reviewer>","confirmed_at":"2026-10-23T12:00:00+08:00",'
        '"items":[{"id":"F1","status":"PASS","evidence":"<独立核对依据>"}]}`',
        "",
        "> 第 6 层「审查不可代」：对外交付前必须由**上下文隔离的独立子代理**执行一次独立审查，"
        "把结论按本小节字段写回。初审 PASS 可直接交付；初审 FAIL 时，执行者修正后必须由"
        "**同一审查者定向确认修改项**（confirmation 见上一行示例），执行者的 `final_status` "
        "不能替代独立确认。审查协议见 `references/独立审查协议.md`。",
    ]


def build_from_dir(outdir: str | Path, *, title: str = "", subtitle: str = "") -> dict:
    """读产物目录里的 `chart-data.json` + 分步 md，组装 `报告数据.json`（A2）。

    **禁止凭记忆重写**：`md_full` 一律是磁盘文件原文（逐字）。
    """
    d = Path(outdir)
    data = json.loads(_read(d / DATA_FILE))
    steps: dict[str, dict] = {}
    md_full: dict[str, str] = {}
    for key, fname in _step_files(d, data).items():
        p = d / fname
        md = _read(p) if p.is_file() else ""
        md_full[key] = md
        first = ""
        m = re.search(r"^> (.*)$", md, re.M)
        if m:
            first = m.group(1)
        steps[key] = {
            "key": key,
            "file": fname,
            "lines": len(md.splitlines()),
            "generator": (data.get("files") or {}).get(fname, {}).get("generator", "脚本"),
            "summary": "",
            "note": first,
        }
    ap = d / APPENDIX_FILE
    appendix_text = _read(ap) if ap.is_file() else ""
    v07 = d / next((f for k, f in _step_files(d, data).items() if k == "07"), "07-独立校验.md")
    review = _parse_review(_read(v07)) if v07.is_file() else None
    params = data.get("params") or {}
    # 重发布时沿用已落盘的报告标题，避免"重渲染把标题改了"
    old_rd: dict = {}
    old_rp = d / REPORT_FILE
    if old_rp.is_file():
        try:
            old_rd = json.loads(_read(old_rp)) or {}
        except ValueError:
            old_rd = {}
    old_meta = old_rd.get("meta") or {}
    # v1.7.0：星盘图（目录里的 SVG → 内嵌进报告；文件被挪走时沿用旧 JSON 里那份）
    chart = load_chart_svg(d, fallback_rd=old_rd)
    return {
        "schema": REPORT_SCHEMA,
        "skill_version": data.get("skill_version", ""),
        "kind": data.get("kind", ""),
        "meta": {
            "title": (title or old_meta.get("title")
                      or f"星盘报告 · {(params.get('birth') or {}).get('name', '')}"),
            "subtitle": (subtitle or old_meta.get("subtitle")
                         or f"{data.get('kind', '')} · astro-chart v{data.get('skill_version', '')}"),
            "command": ((data.get("command")
                         or (data.get("location") or {}).get("command")
                         or (data.get("layered") or {}).get("command") or "")),
            "generated_from": {"data": DATA_FILE, "steps": list(steps.values())},
            "degraded": data.get("degraded"),
            "review": review,
            "declared": _parse_appendix_declared(appendix_text),
            "generation": data.get("generation") or {},
            "revision": data.get("revision") or {},
            "content_contract": data.get("content_contract"),
            "content_source": {k: data.get(k) for k in ("params", "classical", "timing", "range", "timing_evidence", "aspects", "patterns", "solar_returns", "lunar_returns", "tertiary", "skill_version")},
        },
        "natal": _natal_block(data, chart=chart),
        "transit": _transit_block(data),
        "steps": steps,
        # 内存里带全文（渲染与校验用）；**落盘时不写它**，只写 md_digest（v1.8.5）
        "md_full": md_full,
        "md_digest": {k: _digest(v) for k, v in md_full.items()},
    }


# ── 校验器 ──────────────────────────────────────────────────────────
def _validate_domains(rd: dict) -> list[str]:
    bad = []
    if rd.get("schema") != REPORT_SCHEMA:
        bad.append(f"schema 应为 {REPORT_SCHEMA}，实际 {rd.get('schema')!r}")
    for dom in ("meta", "natal", "transit", "steps"):
        if dom not in rd:
            bad.append(f"缺顶层域: {dom}")
    # v1.8.5：正文域改成「`md_full`（内存/旧产物）或 `md_digest`（落盘的新形态）」二者有其一。
    # `load_report()` 会从磁盘把 `md_full` 补回来，所以对外的校验路径拿到的仍是全文。
    if not (rd.get("md_full") or rd.get("md_digest")):
        bad.append("缺顶层域: md_full / md_digest（正文与哈希都缺）")
    return bad


def _validate_step_text(rd: dict) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    steps = rd.get("steps") or {}
    md_full = rd.get("md_full") or {}
    if not md_full:
        # v1.8.5：落盘的 `报告数据.json` 只有 `md_digest`（正文在磁盘 md 上）。
        # 只拿到摘要时无法做文本级检查（长度/占位/骨架）——那部分由
        # 「先 `load_report()` 补回全文」的路径负责，这里不误报。
        if rd.get("md_digest"):
            return errors, warnings
        errors.append("md_full 为空（报告不许只有骨架）")
        return errors, warnings
    if set(steps) != set(md_full):
        errors.append(f"steps 与 md_full 的键不一致：{sorted(set(steps) ^ set(md_full))}")
    total = 0
    for key, md in sorted(md_full.items()):
        total += len(md)
        lower = MIN_STEP_CHARS.get(key, MIN_STEP_CHARS_DEFAULT)
        # v1.8.8（验收跑盘实测）：07 里**引用**旧占位行（blockquote）不算骨架未填
        _scan = "\n".join(x for x in md.splitlines()
                           if not x.lstrip().startswith(">"))
        skeleton = any(re.search(p, _scan) for p in SKELETON_PATTERNS)
        if len(md) < lower:
            msg = (f"md_full[{key}] 只有 {len(md)} 字符（下限 {lower}）——"
                   f"疑似被压缩/截断，报告不许只贴文件名")
            (warnings if skeleton else errors).append(msg)
        for pat in PLACEHOLDER_PATTERNS:
            if re.search(pat, md):
                errors.append(f"md_full[{key}] 出现占位文本：「{pat}」")
        if skeleton:
            warnings.append(f"「{key}」的**底稿已生成**；待人话层改写与 references 关键句摘录"
                            "（⛔ 待 agent／LLM）：对外交付前必须补齐")
    if total < MIN_MD_TOTAL_CHARS:
        errors.append(f"md_full 合计只有 {total} 字符（下限 {MIN_MD_TOTAL_CHARS}）")
    return errors, warnings


def _validate_numbers(rd: dict) -> list[str]:
    bad: list[str] = []
    natal = rd.get("natal") or {}
    for p in natal.get("planets") or []:
        deg = p.get("absolute_degree")
        if deg is None:
            continue
        if not (0 <= float(deg) < 360):
            bad.append(f"行星 {p.get('name_cn') or p.get('key')} 绝对黄经越界：{deg}（应 0 ≤ 度 < 360）")
    for h in natal.get("houses") or []:
        idx = h.get("index")
        if not isinstance(idx, int) or not (1 <= idx <= 12):
            bad.append(f"宫号越界：{idx!r}（应 1 ≤ 宫 ≤ 12）")
        cusp = h.get("cusp_absolute_degree")
        if cusp is not None and not (0 <= float(cusp) < 360):
            bad.append(f"{idx} 宫头越界：{cusp}（应 0 ≤ 度 < 360）")
    for a in natal.get("aspects") or []:
        orb = a.get("orb")
        if orb is None:
            continue
        if float(orb) < 0:
            bad.append(f"相位 orb 为负：{a.get('p1')}–{a.get('aspect_cn')}–{a.get('p2')} {orb}")
    tr = rd.get("transit") or {}
    rng = tr.get("range") or {}
    for k in ("start_year", "end_year"):
        v = rng.get(k)
        if v is not None and not (1 < int(v) < 3000):
            bad.append(f"transit.range.{k} 越界：{v}")
    return bad


def _validate_caliber(rd: dict) -> list[str]:
    """口径串 ↔ 实际相位种类（A4；对应 F-05：附论写 7 种而正文只有 5 种）。"""
    bad: list[str] = []
    natal = rd.get("natal") or {}
    declared = (rd.get("meta") or {}).get("declared") or {}
    actual_names = []
    for a in natal.get("aspects") or []:
        nm = a.get("aspect") or a.get("aspect_cn")
        if nm and nm not in actual_names:
            actual_names.append(nm)
    if not actual_names:
        return bad
    declared_kinds = declared.get("aspect_kinds") or []
    declared_count = declared.get("aspect_kind_count")
    if declared_kinds:
        declared_engine = [_LOGICAL_TO_ENGINE[c] for c in declared_kinds
                           if c in _LOGICAL_TO_ENGINE]
        missing = [k for k in declared_engine if k not in actual_names]
        if missing:
            bad.append(f"口径串声明的相位种类 {missing} 在本盘相位表里一条都没有"
                       f"（实际：{actual_names}）——口径串与产物不符")
    if declared_count is not None and declared_count > len(actual_names):
        bad.append(f"口径串声明「{declared_count} 种相位」，本盘实际只有 {len(actual_names)} 种"
                   f"（{actual_names}）——口径串与产物不符")
    orb_note = declared.get("orb_note") or ""
    if re.search(r"本命[^|]{0,60}?8\s*°", orb_note):
        # 本命口径由引擎默认决定，禁止把合盘的 8°/6° 写成必须随报告打印的技术前提（F-05）
        bad.append("附论口径表把合盘口径当成本命口径（出现「本命…8°」字样）："
                   "本命容许度由引擎默认决定，见 references/06")
    return bad


def _validate_degraded(rd: dict) -> list[str]:
    bad: list[str] = []
    deg = (rd.get("meta") or {}).get("degraded")
    if not deg:
        return bad
    joined = "\n".join((rd.get("md_full") or {}).values())
    if "数据降级" not in joined:
        bad.append("meta.degraded 非空但报告正文里没有「数据降级」字样——三处留痕不自洽")
    return bad


def _review_timestamp(value):
    """确认记录须为带时区的ISO时间；实际作者身份仍由审查过程保证。"""
    from datetime import datetime
    try:
        result=datetime.fromisoformat(str(value).replace("Z","+00:00"))
        return result if result.tzinfo is not None and result.utcoffset() is not None else None
    except (ValueError,TypeError,OverflowError):
        return None


def _review_state(review: dict | None) -> str:
    """原始独立结论和执行者修正声明不能混为一次通过。"""
    if not isinstance(review, dict) or not review.get("verdict") or review.get("verdict") in ("未审查", "—", "-"):
        return "待审查"
    if review.get("scalar_errors"):
        return "未通过"
    verdict = str(review.get("verdict", "")).strip()
    final = str(review.get("final_status", "")).strip()
    valid = lambda x: bool(re.fullmatch(r"PASS(?:[（(]有保留[）)])?", x))
    reviewer = str(review.get("reviewer") or "").strip()
    reviewed_at = _review_timestamp(review.get("reviewed_at"))
    identified = bool(reviewer and reviewer not in ("—", "-", "未审查") and reviewed_at)
    if valid(verdict) and (not final or valid(final)):
        return "已通过" if identified else "未通过"
    if verdict == "FAIL" and valid(final):
        confirmation = review.get("confirmation")
        findings = _finding_entries(review)
        ids, id_errs = _finding_ids(review)
        if not isinstance(confirmation, dict):
            return "待确认修正"
        items = confirmation.get("items")
        items = items if isinstance(items, list) else []
        closed = {str(i.get("id")).strip() for i in items
                  if isinstance(i, dict) and i.get("status") == "PASS"
                  and str(i.get("evidence") or "").strip()}
        confirmed_at = _review_timestamp(confirmation.get("confirmed_at"))
        conf_reviewer = str(confirmation.get("reviewer") or "").strip()
        base_ok = (identified and not id_errs and ids
                   and confirmation.get("status") == "PASS"
                   and conf_reviewer == reviewer
                   and confirmed_at is not None and reviewed_at is not None
                   and confirmed_at >= reviewed_at
                   and findings and all(m in closed for m in ids)
                   and any(str(x).strip() not in ("无", "") for x in (review.get("remediated") or [])))
        if base_ok and not _confirmation_diagnostics(review):
            return "已通过"
        return "待确认修正"
    return "未通过"


# ── 审查记录结构校验（v1.27-N3/N4/N5）────────────────────────────────
_REVIEW_FIELD_PREFIX = r"^-\s*(verdict|final_status|reviewed_at|reviewer|findings|remediated|confirmation)\s*[:：]"


def _finding_entries(review: dict | None) -> list[str]:
    """findings 里真正要关闭的条目（排除「无」与空）。"""
    if not isinstance(review, dict):
        return []
    return [str(f).strip() for f in (review.get("findings") or [])
            if str(f).strip() not in ("无", "")]


def _finding_ids(review: dict | None) -> tuple[list[str], list[str]]:
    """提取 finding 的**主编号**；一条 finding 只允许一个主编号。

    返回 (主编号列表, 格式错误列表)。编号契约：
    - 每条 finding 必须以 `F<数字>` 开头（主编号）；
    - 主编号在本记录内唯一；
    - “F1、F2 两个问题”这类合并写法报错，要求拆成两条；
    - 正文中后置的“另见 F2”属于交叉引用，不算第二个待关闭编号。
    """
    ids: list[str] = []
    errs: list[str] = []
    for text in _finding_entries(review):
        m = re.match(r"^(F[0-9]+)\b", text)
        if not m:
            errs.append(f"finding 缺少主编号（须以 F1、F2… 开头）：{text[:60]}")
            continue
        fid = m.group(1)
        ids.append(fid)
        # 合并编号：主编号后**紧接**分隔符和第二个编号才判为合并；
        # “另见 F2”出现在正文后部，不受此规则影响。
        rest = text[m.end():]
        if re.match(r"\s*[、,，/&及和]\s*F[0-9]+\b", rest):
            errs.append(f"finding {fid} 同时写了多个主编号，请拆成一条一个编号：{text[:80]}")
    dup = sorted({x for x in ids if ids.count(x) > 1})
    if dup:
        errs.append("finding 主编号重复：" + "、".join(dup))
    return ids, errs


def _confirmation_diagnostics(review: dict | None) -> list[str]:
    """confirmation 的类型/逐项/证据/身份/时间检查（只报告问题，不改数据）。"""
    errs: list[str] = []
    if not isinstance(review, dict):
        return errs
    note = str(review.get("confirmation_note") or "").strip()
    if note:
        errs.append(note)
    conf = review.get("confirmation")
    if conf is None:
        return errs
    if not isinstance(conf, dict):
        errs.append("confirmation 顶层必须是 JSON 对象"
                    "（含 status/reviewer/confirmed_at/items），不能是数组/字符串/数字")
        return errs
    items = conf.get("items")
    if not isinstance(items, list):
        errs.append("confirmation.items 必须是数组")
        items = []
    known_ids, _ = _finding_ids(review)
    known = set(known_ids)
    seen: set[str] = set()
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            errs.append(f"confirmation.items[{idx}] 必须是对象")
            continue
        iid = item.get("id")
        if not isinstance(iid, str) or not re.fullmatch(r"F[0-9]+", iid.strip()):
            errs.append(f"confirmation.items[{idx}].id 非法（须为 F1、F2…）")
            continue
        iid = iid.strip()
        if iid in seen:
            errs.append(f"confirmation 重复确认项：{iid}")
        seen.add(iid)
        if iid not in known:
            errs.append(f"confirmation 含 findings 未定义的编号：{iid}")
        if item.get("status") != "PASS":
            errs.append(f"confirmation 项 {iid} 的 status 不是 PASS")
        ev = item.get("evidence")
        if not isinstance(ev, str) or not ev.strip():
            errs.append(f"confirmation 项 {iid} 缺少 evidence（确认证据）")
    missing = sorted(known - seen)
    if known and missing:
        errs.append("confirmation 未覆盖 finding 编号：" + "、".join(missing))
    if conf.get("status") != "PASS":
        errs.append("confirmation.status 必须为 PASS")
    reviewer = str((review or {}).get("reviewer") or "").strip()
    conf_reviewer = conf.get("reviewer")
    if not isinstance(conf_reviewer, str) or not conf_reviewer.strip():
        errs.append("confirmation.reviewer 缺失")
    elif reviewer and conf_reviewer.strip() != reviewer:
        errs.append("confirmation.reviewer 与原 reviewer 不一致")
    confirmed_at = _review_timestamp(conf.get("confirmed_at"))
    if confirmed_at is None:
        errs.append("confirmation.confirmed_at 不是带时区的 ISO 时间")
    reviewed_at = _review_timestamp((review or {}).get("reviewed_at"))
    if confirmed_at is not None and reviewed_at is not None and confirmed_at < reviewed_at:
        errs.append("confirmation.confirmed_at 早于 reviewed_at")
    return errs


def _review_record_diagnostics(review: dict | None) -> list[str]:
    """审查记录的结构性错误（交付阶段作为 error，草稿阶段作为 warning）。"""
    if not isinstance(review, dict):
        return []
    _ids, finding_errs = _finding_ids(review)
    return list(review.get("scalar_errors") or []) + finding_errs + _confirmation_diagnostics(review)


def _validate_review(rd: dict, *, stage: str = "delivery") -> tuple[list[str], list[str]]:
    """交付阶段失败关闭；生成阶段只给草稿提示。"""
    if stage not in ("draft", "delivery"):
        raise ValueError("校验阶段必须为 draft 或 delivery")
    review = (rd.get("meta") or {}).get("review")
    if not isinstance(review, dict):
        review = None
    errors: list[str] = []
    warnings: list[str] = []
    if review and int(review.get("sections") or 1) > 1:
        errors.append("独立审查结论小节只许一份")
    diagnostics = _review_record_diagnostics(review)
    (errors if stage == "delivery" else warnings).extend(diagnostics)
    state = _review_state(review)
    if state != "已通过":
        message = f"独立审查{state}：交付前须有独立 PASS；FAIL 的 final_status 不能替代逐项确认（未审查亦阻断）"
        (errors if stage == "delivery" else warnings).append(message)
    return errors, warnings


# ── 源记录 ↔ 派生数据 ↔ HTML 的一致性（v1.27-N2）──────────────────

def _review_record_norm(review: dict | None) -> dict:
    """把 review 规范化为可比较结构；忽略 sections/raw/confirmation_note 等留痕字段。"""
    review = review if isinstance(review, dict) else {}

    def _list(xs) -> list[str]:
        return [re.sub(r"\s+", " ", str(x).strip()) for x in (xs or [])
                if str(x).strip() not in ("无", "")]

    conf = review.get("confirmation")
    conf_norm = None
    if isinstance(conf, dict):
        items = conf.get("items")
        items = items if isinstance(items, list) else []
        conf_norm = {
            "status": conf.get("status"),
            "reviewer": conf.get("reviewer"),
            "confirmed_at": str(conf.get("confirmed_at") or ""),
            "items": [{
                "id": str(i.get("id") or "").strip(),
                "status": i.get("status"),
                "evidence": re.sub(r"\s+", " ", str(i.get("evidence") or "").strip()),
            } for i in items if isinstance(i, dict)],
        }
    return {
        "verdict": str(review.get("verdict") or "").strip(),
        "final_status": str(review.get("final_status") or "").strip(),
        "reviewed_at": str(review.get("reviewed_at") or "").strip(),
        "reviewer": str(review.get("reviewer") or "").strip(),
        "findings": _list(review.get("findings")),
        "remediated": _list(review.get("remediated")),
        "confirmation": conf_norm,
    }


def review_source_errors(rd: dict, outdir: str | Path) -> list[str]:
    """核对 07 源审查记录与 报告数据.json 派生 review 是否一致（交付硬判据）。

    兼容性：找不到任何「独立审查结论」小节的旧产物不因此报错——仍由
    `_validate_review` 按其实际 review 数据做状态校验。只要源小节存在，
    就必须与派生数据一致，否则阻断交付。
    """
    d = Path(outdir)
    steps = rd.get("steps") or {}
    candidates: list[tuple[str, str, str]] = []
    for key, st in steps.items():
        fname = (st or {}).get("file")
        if not fname:
            continue
        p = d / fname
        if p.is_file():
            text = _read(p)
            if REVIEW_HEADING in text:
                candidates.append((str(key), str(fname), text))
    if not candidates:
        p = d / "07-独立校验.md"
        if p.is_file():
            text = _read(p)
            if REVIEW_HEADING in text:
                candidates.append(("07", p.name, text))
    if not candidates:
        return []
    if len(candidates) > 1:
        return ["独立审查结论小节出现在多个分步文件："
                + "、".join(f"{k}:{f}" for k, f, _ in candidates)
                + "（只允许一份）"]
    key, fname, text = candidates[0]
    src = _parse_review(text)
    derived = (rd.get("meta") or {}).get("review")
    if src is None and not derived:
        return []
    if src is None or not isinstance(derived, dict):
        return [f"审查记录与源记录不一致：{fname}/报告数据.json 有一侧缺独立审查结论——"
                "请用 `generate_report.py --republish-layers` 重建，禁止手改报告数据.json"]
    if src.get("scalar_errors"):
        return src["scalar_errors"]
    a, b = _review_record_norm(src), _review_record_norm(derived)
    diffs = [k for k in a if a[k] != b[k]]
    if diffs:
        return [f"审查记录与源记录不一致（字段：{'、'.join(diffs)}）：请用 "
                "`generate_report.py --republish-layers` 从 07 重建报告数据，"
                "禁止手改报告数据.json/HTML"]
    return []


def _review_panel_tokens(html: str) -> list:
    """提取实际面板的结构及文本；拒绝缺失和重复面板。"""
    from html.parser import HTMLParser
    class PanelParser(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.depth = 0
            self.tokens = []
        def handle_starttag(self, tag, attrs):
            classes = dict(attrs).get("class", "").split()
            if self.depth or "review-summary" in classes:
                self.tokens.append(("start", tag))
                if tag not in ("br", "hr", "img", "input", "meta", "link"):
                    self.depth += 1
        def handle_endtag(self, tag):
            if self.depth:
                self.tokens.append(("end", tag))
                self.depth -= 1
        def handle_data(self, data):
            if self.depth and data.strip():
                self.tokens.append(("text", re.sub(r"\s+", " ", data.strip())))
    parser = PanelParser()
    parser.feed(html)
    return parser.tokens


def html_review_errors(rd: dict, html: str | None) -> list[str]:
    """核对 report.html 的审查徽章/确认展示是否与派生 review 的有效状态一致。"""
    if not html:
        return []
    review = (rd.get("meta") or {}).get("review")
    if not isinstance(review, dict) or not str(review.get("verdict") or "").strip():
        return []                                    # 无审查数据的旧产物：不在此处加码
    state = _review_state(review)
    errors: list[str] = []
    badge = re.search(r'<span class="badge badge-review[^"]*">终审：([^<]+)</span>', html)
    if not badge:
        errors.append("report.html 缺少审查徽章（终审状态）——HTML 可能是旧副本/手改副本")
    elif badge.group(1).strip() != state:
        errors.append(f"report.html 审查徽章「{badge.group(1).strip()}」与报告数据有效状态"
                      f"「{state}」不一致——HTML 是陈旧/手改副本，请重建")
    if "独立审查原始结论" not in html:
        errors.append("report.html 缺少独立审查面板——HTML 是陈旧/手改副本")
    # 对整个审查面板按 DOM 顺序比较，包含身份、有效状态及逐项确认证据。
    # 不在整页搜索 token，避免别处的身份或历史 PASS 掩盖当前面板篡改。
    panels = _review_panel_tokens(html)
    expected = _review_panel_tokens(_review_panel(rd))
    if panels != expected:
        errors.append("report.html 独立审查面板与源记录不一致（有效状态/确认项目/证据/身份）")
    return errors


def _validate_anchors(rd: dict) -> tuple[list[str], list[str]]:
    """v1.8.0：产物里出现的**每个锚点**都必须能在知识库里解析。

    锚点是产物与知识库之间**唯一的指针**（库内已无外链与来源出处）——写错锚点等于指路指到
    空房子，比不写更坏。这里扫分步 md 原文（`md_full`）与产出的锚点；解析实现只有
    `lib/anchors.py` 一处（判据与产物共用，避免两套规则）。
    """
    from lib import anchors
    text = "\n".join(str(v) for v in (rd.get("md_full") or {}).values())
    bad = anchors.problems(text)
    if not bad:
        return [], []
    return [f"产物里有指不到的锚点：{'、'.join(bad[:6])}"
            "（锚点必须能在 `references/` 里解析，见 `lib/anchors.py`）"], []


def _card_human(tail: str) -> str:
    """卡片里的**人写正文**（v1.8.8 验收跑盘实测的阻断项）。

    旧实现只按 `#### 底稿` 切，于是脚本自己写在卡片里的「> **改写要求**」与「> 术语对照」
    样板块被当成**人写正文**去查禁语 → 一次报 9 条假 error（「底稿」「判据」「成色」都在样板里），
    `--validate` exit 1 把交付拦死。真正的正文止于下一个标题，且不含引用块/表格/样板。
    """
    out: list[str] = []
    for ln in tail.splitlines():
        s = ln.strip()
        if s.startswith(("#### ", "### ", "## ")):
            break
        if s.startswith((">", "|")) or s.startswith("**改写要求"):
            continue
        out.append(ln)
    return "\n".join(out)


def _validate_plain_layer(rd: dict) -> tuple[list[str], list[str]]:
    """v1.8.1：**人话层**（由 LLM 改写）的要素完整性判据。

    分工：脚本给结构化底稿与槽位；LLM 读底稿 + `references/` 规则改写成普通人能读的话。
    所以这里**不判断写得好不好**（那是第 6 层审查的事），只查两件确定的事：
    ① **要素有没有丢**：可用时间窗、已触发的改判、转介提醒；槽位是否还挂着 ⛔；
    ② **禁语**：AI解读里不许出现内部流程词与元话语（「底稿」「判据」「白话就是」…）；
    ③ **重点加粗**：每张卡至少 3 处 `**…**`（结论/关键依据/时间窗或撤回），只给 warning。
    """
    errors: list[str] = []
    warnings: list[str] = []
    # 来源快照也带版本，删去顶层版本不能把新稿降级为旧报告读取路径。
    source_version = ((rd.get("meta") or {}).get("content_source") or {}).get("skill_version")
    versions = [tuple(int(x) for x in str(v or "0").split(".")[:2] if x.isdigit())
                for v in (rd.get("skill_version"), source_version)]
    modern_contract = max(versions) >= (1, 28)
    if (rd.get("meta") or {}).get("content_contract") is not None or (modern_contract and rd.get("kind") in ("chart", "forecast")):
        from lib.content_contract import validate_report_content
        if (rd.get("meta") or {}).get("content_contract") is None:
            return ["v1.28 新报告缺判断链，禁止降级为旧报告兼容路径"], []
        return validate_report_content(rd)
    md = (rd.get("md_full") or {}).get("06") or ""
    if not md:
        return errors, warnings
    # v1.8.6（回归子代理实测）：**不再依赖字段标记这几个字**。旧实现只要这句话不在文件里
    # 就整体短路——而 `fill_plain_layer` 早期版本正好把字段标记一起替换掉，于是卡片填满后
    # 判据空跑（「填了卡但漏了窗口/转介/撤回」全都查不出来）。现在按**已知主题名**定位卡片。
    # v1.23.0：字段标签由「人话解读」改为「AI解读」；旧产物仍兼容「人话解读」。
    from lib.verdicts import PLAIN_TOPICS, TOPICS
    known = {t.name for t in TOPICS if t.key in PLAIN_TOPICS}
    blocks = re.split(r"(?m)^### ", md)
    for blk in blocks:
        # v1.8.1：主题块到下一个二级标题为止——「复核（评分与依据 · 五段式底稿）」排在主题之后，
        # 不切断的话最后一个主题会把复核段整段吞进来，误报「丢了窗口/丢了转介」。
        blk = re.split(r"(?m)^## ", blk)[0]
        topic = blk.splitlines()[0].strip() if blk.splitlines() else ""
        _m = re.search(r"(?:AI解读|人话解读)(?:\*\*)?：", blk)
        _marker = _m.group(0) if _m else ""
        # 卡片带字段标记 → 一律查（兼容旧产物/测试桩的任意主题名）；
        # 没有标记时，只有**已知主题名**才认（否则会把 04/05 等小节误当 AI 解读卡）
        if topic not in known and not _marker:
            continue
        if _marker:
            head, tail = re.split(r"(?:AI解读|人话解读)(?:\*\*)?：", blk, maxsplit=1)
            human = _card_human(tail)
            draft = tail.split("#### 底稿", 1)[1] if "#### 底稿" in tail else ""
        else:
            # 卡片正文没有字段标记（手工改过 / 早期工具写的）→ 取标题之后的部分
            body = "\n".join(blk.splitlines()[1:])                # 去掉标题行
            human = _card_human(body)
            head, draft = "", blk.split("#### 底稿", 1)[1] if "#### 底稿" in blk else ""
        if "⛔" in human:
            warnings.append(f"「{topic}」的**底稿已生成**；AI解读仍待 LLM 改写"
                            "（⛔ 槽位，交付前必须改写）")
            continue
        plain = human.strip()
        _bold = plain.count("**") // 2
        if _bold < 3:
            warnings.append(f"「{topic}」的 AI解读加粗重点只有 {_bold} 处（要求 ≥3："
                            "结论 / 关键盘面依据 / 时间窗或撤回条件）")
        if topic in known and "**能做的方向**" not in plain:
            warnings.append(f"「{topic}」的 AI解读缺「**能做的方向**：」段"
                            "（报告会把它整段加粗、字号略大）")
        if topic in known:
            _m_adv = re.search(r"\*\*能做的方向\*\*[：:]\s*(.*?)(?=\n\s*\n|\Z)", plain, re.S)
            if _m_adv:
                _adv = _m_adv.group(1)
                if any(w in _adv for w in ("撤回", "出生时间", "误差", "15 分钟", "±15")):
                    warnings.append(f"「{topic}」的「能做的方向」混进了不确定/撤回："
                                    "另起一段 `**不确定与撤回**：` 写，别放进行动段")
                _bullets = [x for x in _adv.splitlines() if x.strip().startswith("-")]
                if len(_bullets) < 2:
                    warnings.append(f"「{topic}」的「能做的方向」建议拆成 ≥2 条分行（每条一个动作），"
                                    "不要写成一大段")
            if not any(label in plain for label in ("适用范围", "相反条件", "不确定与撤回", "敏感性分析")):
                warnings.append(f"「{topic}」应说明适用范围或相反条件，可引用集中敏感性分析")
        if len(plain) < 150:
            errors.append(f"「{topic}」的 AI解读只有 {len(plain)} 字符：改写要成段，不能一句话打发")
        def _norm(s: str) -> str:
            return re.sub(r"[\s*＊`、,，]", "", s)
        win = re.search(r"可用应期窗口[*＊]{0,2}[：:]\s*[*＊`]{0,2}([0-9]{4}-[0-9]{2}-[0-9]{2}\s*→\s*[0-9]{4}-[0-9]{2}-[0-9]{2})", draft + head)
        if win:
            # v1.8.1：窗口可以写成「2026-10-01→2027-10-01」，也可以写成「2026年10月至2027年10月」
            # ——判据要认等价写法（信息在就算写了），只卡「信息没写」而不是「格式不对」。
            ends = re.findall(r"([0-9]{4})-([0-9]{2})-", win.group(1))
            _np = _norm(plain)
            for _y, _m in ends:
                forms = (f"{_y}-{_m}", f"{_y}年{int(_m)}月", f"{_y}年{_m}月",
                         f"{_y}/{int(_m)}", f"{_y}.{int(_m)}")
                if not any(f in _np for f in forms):
                    errors.append(f"「{topic}」的人话解读丢了可用时间窗 {_y} 年 {int(_m)} 月"
                                  "（底稿里有这个窗口，必须写进去：写成「年-月」或「X 年 X 月」都算）")
                    break
        # v1.8.6（B1 修复）：改判判据按**确定的关键词组**比对。
        # 旧实现在原文无标点时只切出一个整句词元 → 等于要求逐字抄原句，会误伤正确改写
        # （子代理实跑抓到：语义正确的「体质偏弱，与环境的摩擦…」被判不合格）。
        # v1.8.6（回归实测 P0-2）：按 **(主题键, 条件键)** 取词表——同一条件在不同主题下改判词不同
        from lib.verdicts import TOPICS, falsify_keywords
        _tkey = next((t.key for t in TOPICS if t.name == topic), "")
        _np = _norm(plain)
        for key, trig in re.findall(r"（已触发〔([a-z_]+)〕）([^\n]*)", draft):
            words = falsify_keywords(_tkey, key)
            if words and not any(_norm(w) in _np for w in words):
                errors.append(f"「{topic}」的人话解读没体现已触发的改判「{trig.strip()[:18]}」"
                              f"——至少要说清：{'、'.join(words[:4])}")
        # 兼容没有键标记的旧文本：先按标点/连接词切，再按 3 字子串兜底（都不再要求整句照抄）
        for trig in re.findall(r"（已触发）([^\n]+)", draft):
            frags = [x for x in re.split(r"[、,，/（）()；;或与和]", trig) if len(x.strip()) >= 2]
            hit = any(_norm(f) in _np for f in frags)
            if not hit:
                hit = any(_norm(trig.strip()[i:i + 3]) in _np
                          for i in range(0, max(1, len(trig.strip()) - 2)))
            if not hit:
                errors.append(f"「{topic}」的人话解读没体现已触发的改判「{trig.strip()[:20]}」"
                              "（底稿标了已触发，改写不得漏、更不得写反）")
        # 转介：只要求在**语义**上保留（改写会用同义说法，如「以专业理财意见为准」）
        _REFERRAL = ("专业人士", "专业理财", "专业意见", "专业机构", "医生", "律师", "心理咨询")
        if "专业人士" in draft and not any(w in plain for w in _REFERRAL):
            errors.append(f"「{topic}」的人话解读丢了转介提醒（可用同义说法）")
        # 统一敏感性说明允许集中呈现，不再强迫每卡重复撤回词。
        if not any(w in plain for w in ("条件", "范围", "倾向", "敏感性", "不确定", "不能", "不等于")):
            warnings.append(f"「{topic}」需明确结论适用范围或相反条件")
        for bad in ("行星位置不随出生时刻改变", "早期比同龄人慢", "缺第三套", "健康这条线**断「成」"):
            if bad in plain:
                errors.append(f"「{topic}」含已知错误表述：{bad}")
        # v1.24.0：术语解释改用「正文 [n] + 卡末 **注释** 列表」（IEEE 式参考文献），
        # 不再用括号夹注（用户 2026-10-23 口径）。文风类问题只给 warning（不阻断）。
        from lib.verdicts import JARGON_NEEDS_GLOSS
        _notes = ""
        _note_m = re.search(r"\*\*(?:注释|术语说明)\*\*", plain)
        if _note_m:
            _notes = plain[_note_m.end():]
        _old_style = re.search(r"（[^）]{1,24}[＝=][^）]{1,120}）", plain)
        if _old_style:
            warnings.append(f"「{topic}」的 AI解读仍有括号夹注「{_old_style.group(0)[:18]}…」："
                            "请改为正文 [n] ＋ 卡末「**注释**」列表（IEEE 式）")
        _missing: list[str] = []
        for _term in JARGON_NEEDS_GLOSS:
            _k = plain.find(_term)
            if _k < 0:
                continue
            _near = plain[max(0, _k - 4): _k + len(_term) + 18]
            if re.search(r"\[\d+\]", _near) or _term in _notes:
                continue
            _missing.append(_term)
        if _missing and not _old_style:
            warnings.append(f"「{topic}」的 AI解读里「{'、'.join(_missing[:3])}」"
                            "未按 [n]＋卡末「**注释**」说明（改写要求 6）")
        # v1.8.1：独立「证据」段不强制——紧随其后的底稿就是证据来源（用户认可的那版没有独立证据段）
        for _bad in ("底稿", "判据", "白话就是", "是方向，不是命令", "本库", "综上所述",
                     "值得一提的是", "成色"):
            if _bad in plain:
                errors.append(f"「{topic}」的 AI解读出现内部流程词/元话语「{_bad}」"
                              "——那是工作语言，读报告的人不该看到")
    return errors, warnings


def _validate_patterns(rd: dict) -> tuple[list[str], list[str]]:
    """v1.8.0：格局段的结构判据（HTML ↔ JSON 的同源检查在 `validate()` 里做）。

    - 缺 `patterns` 字段：不阻断（老产物没有这一段）
    - 有 `patterns` 但 id/status 非法、或缺 name_cn/detail：阻断（那是渲染层读了脏数据）
    """
    errors: list[str] = []
    items = (rd.get("natal") or {}).get("patterns")
    if items is None:
        return errors, []
    if not isinstance(items, list):
        return [f"`natal.patterns` 类型应为 array，实际 {type(items).__name__}"], []
    want = {f"GK-{i:02d}" for i in range(1, 9)}
    for p in items:
        pid = str(p.get("id") or "")
        if pid not in want:
            errors.append(f"`natal.patterns` 里的 id 不在 GK-01…GK-08：{pid or '(空)'}")
        if p.get("status") not in ("严格成局", "成局"):
            errors.append(f"格局 {pid} 的 status 非法：{p.get('status')}")
        if not p.get("name_cn") or not p.get("detail"):
            errors.append(f"格局 {pid} 缺 name_cn 或 detail")
    return errors, []


def _validate_chart(rd: dict) -> tuple[list[str], list[str]]:
    """v1.7.0：报告首页星盘图。

    判据分级：**有图但图坏了** = errors（阻断）；**只是没有图** = warning
    （文字报告仍是完整可交付的——与 `product_check` 对 SVG 缺失只 warn 的口径一致）。
    """
    errors: list[str] = []
    warnings: list[str] = []
    chart = (rd.get("natal") or {}).get("chart")
    if chart is None:
        errors.append("`natal` 缺 `chart` 字段（v1.7.0 起必须有；没图时也要是空对象）")
        return errors, warnings
    if not isinstance(chart, dict):
        errors.append(f"`natal.chart` 类型应为 object，实际 {type(chart).__name__}")
        return errors, warnings
    svg = str(chart.get("svg") or "")
    if svg and not re.search(r"<\s*svg\b", svg):
        errors.append("`natal.chart.svg` 不是 SVG")
    errors += [f"星盘图：{p}" for p in (chart.get("problems") or [])]
    if not svg:
        warnings.append("本产物没有星盘图（图画失败或未生成）——文字报告不受影响")
    if chart.get("note"):
        warnings.append(f"星盘图：{chart['note']}")
    return errors, warnings


def _validate_command(rd: dict) -> tuple[list[str], list[str]]:
    """v1.7.0（首轮独立审查 S3.2）：**生成命令必须进机器可读文件，且必须能复跑**。

    原来 `chart-data.json` 里根本没有 command 字段，`build_from_dir` 读 `location.command`
    拿到空串 → 报告顶部与 `报告数据.json#/meta.command` 印空命令（而契约文档规定它必填）。
    """
    kind = rd.get("kind")
    cmd = str(((rd.get("meta") or {}).get("command") or "")).strip()
    if kind in ("chart", "forecast", "synastry") and not cmd:
        return ["`meta.command` 为空——生成命令必须由 `layers.write_layered` 写进 "
                "`chart-data.json`，否则报告顶部印空命令、用户无法复跑"], []
    if cmd and "--outdir" not in cmd:
        return ["`meta.command` 里没有 `--outdir`——照抄会 exit 3（INPUT），不算「可复跑」"], []
    config=(rd.get("natal") or {}).get("config") or {}
    if kind in ("chart","forecast") and config.get("tradition"):
        from lib import frames
        match=re.search(r"--tradition(?:=|\s+)([a-z]+)",cmd)
        actual=match.group(1) if match else frames.DEFAULT_TRADITION
        if actual!=config["tradition"]:
            return ["复跑命令流派与params.config.tradition不符（缺参会回到modern）"],[]
        match=re.search(r"--house-system(?:=|\s+)([A-Za-z])(?:\s|$)",cmd)
        actual_hs=match.group(1) if match else frames.default_house_system(actual)
        if config.get("house_system_id") and actual_hs!=config["house_system_id"]:
            return ["复跑命令宫位制与params.config.house_system_id不符"],[]
    return [], []


def _validate_transit(rd: dict) -> tuple[list[str], list[str]]:
    """v1.7.0（首轮独立审查 S3.3/S3.4）：流年块的**计数与窗口**不许是空壳。

    原来 `_transit_block` 读的是不存在的键（`event_count`、把 `solar_arc_by_year` 当 list），
    于是「精准成相/流年事件」印「—」、窗口卡一张都没有；年主星又取了不存在的 `lord`
    → 「主星限（年）」整列空白。这里把「有没有真的取到」变成可阻断的判据。
    """
    errors: list[str] = []
    if rd.get("kind") != "forecast":
        return errors, []
    tr = rd.get("transit") or {}
    counts = tr.get("counts") or {}
    if counts.get("event_count") is None:
        errors.append("流年报告 `transit.counts.event_count` 为空"
                      "（应取 `chart-data.json#/range.events`）")
    if not (tr.get("windows") or []):
        errors.append("流年报告没有任何应期窗口卡（`timing.profection` 的年段应能生成窗口）")
    for row in ((tr.get("timing") or {}).get("profection") or []):
        if isinstance(row, dict) and not (row.get("lord_cn") or row.get("lord")):
            errors.append(f"主星限第 {row.get('house')} 宫缺年主星（`lord_cn`）")
    rng = tr.get("range") or {}
    if rng and not (rng.get("start_year") and rng.get("end_year")):
        errors.append("`transit.range` 缺 `start_year`/`end_year`")
    return errors, []


def selector_stats(html: str) -> dict:
    """统计 `report.html` 的 class/id 选择器与内嵌 CSS 体量（G5 机器判据）。"""
    classes: set[str] = set()
    ids: set[str] = set()
    for m in re.finditer(r'class="([^"]+)"', html):
        classes.update(t for t in m.group(1).split() if t)
    for m in re.finditer(r'id="([^"]+)"', html):
        ids.add(m.group(1))
    m = re.search(r"<style>(.*?)</style>", html, re.S)
    css_bytes = len(m.group(1).encode("utf-8")) if m else 0
    return {"classes": len(classes), "ids": len(ids), "selectors": len(classes) + len(ids),
            "css_bytes": css_bytes, "class_names": sorted(classes), "id_names": sorted(ids)}


def _html_anchor_errors(html: str | None) -> list[str]:
    """所有内部链接（href="#id"）都必须有对应 id（v1.27-N11）。"""
    if not html:
        return []
    ids = set(re.findall(r'id="([^"]+)"', html))
    links = set(re.findall(r'href="#([^"]+)"', html))
    missing = sorted(links - ids)
    if not missing:
        return []
    return ["report.html 存在失效内部锚点：" + "、".join("#" + x for x in missing[:8])
            + ("…" if len(missing) > 8 else "") + "——导航/风险区链接必须指向真实存在的元素"]


def validate(rd: dict, *, html: str | None = None, strict_look: bool = True, stage: str = "delivery") -> dict:
    """返回 `{"errors": [...], "warnings": [...], "stats": {...}}`。errors 非空即阻断。"""
    errors = _validate_domains(rd)
    if not errors:
        e2, w2 = _validate_step_text(rd)
        errors += e2
        warnings = w2
        if stage == "delivery":
            errors += [w for w in w2 if "⛔" in w]
        errors += _validate_numbers(rd)
        errors += _validate_caliber(rd)
        errors += _validate_degraded(rd)
        e3, w3 = _validate_review(rd, stage=stage)
        errors += e3
        warnings += w3
        e4, w4 = _validate_chart(rd)
        errors += e4
        warnings += w4
        e5, w5 = _validate_command(rd)
        errors += e5
        warnings += w5
        e6, w6 = _validate_transit(rd)
        errors += e6
        warnings += w6
        e7, w7 = _validate_patterns(rd)
        errors += e7
        warnings += w7
        e8, w8 = _validate_anchors(rd)
        errors += e8
        warnings += w8
        e9, w9 = _validate_plain_layer(rd)
        if stage == "delivery":
            errors += [w for w in w9 if "⛔" in w]
        errors += e9
        warnings += w9
    else:
        warnings = []
    stats: dict = {}
    if html is not None:
        stats = selector_stats(html)
        errors += _html_anchor_errors(html)
        if (rd.get("meta") or {}).get("content_contract"):
            # 06 是唯一文字权威，实际 HTML 必须消费同一正文。
            content = (rd.get("md_full") or {}).get("06", "")
            expected_content = md_to_html(strip_scaffold(content), skip_title="断语与解读")
            if expected_content and expected_content not in html:
                errors.append("HTML 解读正文与 06 不一致，请统一重建")
        e_rev = html_review_errors(rd, html)
        if stage == "delivery":
            errors += e_rev
        else:
            warnings += e_rev
        # v1.7.0：JSON 里有图，HTML 就必须真渲染出来（防「报告数据.json 更新了、
        # report.html 还是旧的」这种陈旧副本；F-20 的同类问题在图上的一版）
        has_svg = "<svg" in html
        want_svg = bool(((rd.get("natal") or {}).get("chart") or {}).get("svg"))
        if want_svg and not has_svg:
            errors.append("`报告数据.json#/natal/chart` 里有星盘图，但 `report.html` 里没有 `<svg`"
                          "——HTML 是陈旧副本，跑一次 `generate_report.py --republish-layers`")
        if has_svg and not want_svg:
            errors.append("`report.html` 里有 `<svg`，但 `报告数据.json` 里没有星盘图数据"
                          "——两边不同源，重渲染一次")
        # v1.8.0：同理，格局有数据就必须真渲染出来（防陈旧副本）
        want_pat = bool(((rd.get("natal") or {}).get("patterns") or []))
        has_pat = 'class="pattern-table"' in html
        if want_pat and not has_pat:
            errors.append("`报告数据.json#/natal/patterns` 里有格局，但 `report.html` 里没有"
                          " `class=\"pattern-table\"`——HTML 是陈旧副本，"
                          "跑一次 `generate_report.py --republish-layers`")
        if has_pat and not want_pat:
            errors.append("`report.html` 里有格局表，但 `报告数据.json` 里没有 `natal.patterns`"
                          "——两边不同源，重渲染一次")
        if strict_look:
            if stats["selectors"] < MIN_SELECTORS:
                errors.append(f"report.html 的 class/id 选择器只有 {stats['selectors']} 个"
                              f"（下限 {MIN_SELECTORS}）")
            if stats["css_bytes"] < MIN_CSS_BYTES:
                errors.append(f"report.html 内嵌 CSS 只有 {stats['css_bytes']} 字节"
                              f"（下限 {MIN_CSS_BYTES}）")
    return {"errors": errors, "warnings": warnings, "stats": stats}


# ── HTML 渲染 ───────────────────────────────────────────────────────
def _tag_spans(tags: list[str]) -> str:
    label = {"tag-retro": "逆行", "tag-combust": "燃烧", "tag-dignity": "尊贵",
             "tag-speed": "近似"}
    return "".join(f'<span class="tag {t}">{label.get(t, t)}</span>' for t in tags)


def _natal_panel(natal: dict) -> str:
    planets = natal.get("planets") or []
    rows = []
    for p in planets:
        rows.append(
            "<tr>"
            f'<td class="p-name">{_esc(str(p.get("name_cn") or ""))}</td>'
            f'<td class="p-sign">{_esc(str(p.get("sign_cn") or ""))}</td>'
            f'<td class="p-deg">{p.get("degree_in_sign") if p.get("degree_in_sign") is not None else ""}</td>'
            f'<td class="p-house">{_esc(str(p.get("house_cn") or ""))}</td>'
            f'<td class="p-tags">{_tag_spans(p.get("tags") or [])}</td>'
            "</tr>")
    houses = "".join(
        f'<tr><td>{h.get("index")}</td><td>{_esc(str(h.get("sign_cn") or ""))}</td>'
        f'<td class="orb">{h.get("cusp_absolute_degree")}</td>'
        f'<td>{_esc(str(h.get("label") or ""))}</td></tr>'
        for h in (natal.get("houses") or []))
    angles = natal.get("angles") or {}
    angle_rows = "".join(
        f'<tr><td>{_esc(k)}</td><td class="orb">{v}</td></tr>'
        for k, v in angles.items())
    aspects = "".join(
        f'<tr><td>{_esc(str(a.get("p1") or ""))}</td>'
        f'<td class="a-name">{_esc(str(a.get("aspect_cn") or ""))}</td>'
        f'<td>{_esc(str(a.get("p2") or ""))}</td>'
        f'<td class="orb">{a.get("orb")}°</td></tr>'
        for a in (natal.get("aspects") or []))
    # v1.8.0：格局（唯一权威是 `chart-data.json#/patterns`；这里只做展示，不重判）
    pats = natal.get("patterns") or []
    if pats:
        pat_rows = "".join(
            f'<tr><td class="p-name">{_esc(str(p.get("name_cn") or ""))}</td>'
            f'<td class="a-name">{_esc("、".join(p.get("members_cn") or []))}</td>'
            f'<td class="orb">{"—" if p.get("orb_max") is None else p["orb_max"]}</td>'
            f'<td>{_esc(str(p.get("status") or ""))}</td>'
            f'<td class="pat-id">{_esc(str(p.get("id") or ""))}</td></tr>'
            for p in pats)
        pat_block = (
            '<div class="pattern-grid">'
            f'<h3 class="panel-title">格局（{len(pats)} 项；判据与读法见 '
            '<code>references/格局速查.md</code>）</h3>'
            '<table class="pattern-table"><thead><tr><th>格局</th><th>成员</th>'
            '<th>最大 orb</th><th>成局</th><th>编号</th></tr></thead>'
            f'<tbody>{pat_rows}</tbody></table>'
            '<div class="tag-legend">本工具不判 Jones 图形格局与合盘跨盘格局；'
            '有没有这个格局一律以 <code>chart-data.json#/patterns</code> 为准，禁止手动判定。'
            '</div></div>')
    else:
        pat_block = ""
    return f"""<div class="chart-panel">
  <div class="panel-col panel-planets">
    <h3 class="panel-title">行星 / 虚点</h3>
    <table class="planet-table"><thead><tr><th>天体</th><th>星座</th><th>度数</th><th>宫位</th><th>标记</th></tr></thead>
    <tbody>{''.join(rows)}</tbody></table>
  </div>
  <div class="panel-col panel-houses">
    <h3 class="panel-title">宫位</h3>
    <table class="house-table"><thead><tr><th>宫</th><th>宫头星座</th><th>宫头黄经</th><th>四轴</th></tr></thead>
    <tbody>{houses}</tbody></table>
  </div>
  <div class="panel-col panel-angles">
    <h3 class="panel-title">四轴</h3>
    <table class="angle-table"><thead><tr><th>轴</th><th>黄经</th></tr></thead>
    <tbody>{angle_rows}</tbody></table>
    <div class="tag-legend">标记含义：<span class="tag tag-retro">逆行</span>
      <span class="tag tag-combust">燃烧</span><span class="tag tag-dignity">尊贵</span>
      <span class="tag tag-speed">近似</span>（凯龙等走 Keplerian 近似的点位）</div>
  </div>
</div>
{pat_block}
<div class="aspect-grid">
  <h3 class="panel-title">本命相位（{len(natal.get('aspects') or [])} 条，按误差排序）</h3>
  <table class="aspect-table"><thead><tr><th>星 A</th><th>相位</th><th>星 B</th><th>误差</th></tr></thead>
  <tbody>{aspects}</tbody></table>
</div>"""


def _chart_section(natal: dict, chart: dict) -> str:
    """报告首页的「星盘图」版块（v1.7.0）：内嵌 SVG + 关键出生参数 + 口径 caption。

    图**内嵌**而不外链：`report.html` 一直是自包含单文件（复制出去也能看），
    外链 `<img src="xxx.svg">` 会让单文件交付丢图。
    """
    birth = natal.get("birth") or {}
    config = natal.get("config") or {}
    angles = natal.get("angles") or {}
    svg = str(chart.get("svg") or "")
    facts = [
        ("出生", f"{birth.get('local_datetime') or '—'}（UTC {birth.get('utc_datetime') or '—'}）"),
        ("地点", f"{birth.get('city') or '—'}　{birth.get('latitude')} / {birth.get('longitude')}"),
        ("时区", str(birth.get("timezone") or "—")),
        ("宫位制", str(config.get("house_system") or "—")
         + (f"（{config.get('house_system_id')}）" if config.get("house_system_id") else "")),
        ("黄道", str(config.get("zodiac_type") or "—")),
        ("盘性", "日盘" if natal.get("diurnal") else "夜盘"),
        ("四轴", "；".join(f"{k} {v}°" for k, v in angles.items()) or "—"),
    ]
    facts_html = "".join(
        f'<li><span class="cf-k">{_esc(k)}</span>{_esc(str(v))}</li>' for k, v in facts)

    if not svg:
        return ('<section class="report-section layer-chart" id="sec-chart">'
                '<h2 class="section-title">星盘图</h2>'
                '<div class="chart-missing">本产物<strong>没有</strong>星盘图：图画失败或本次未请求'
                '（`synastry.py` 要显式加 `--chart`）。文字报告与表格不受影响。</div>'
                '</section>')

    caption = (f'<figcaption class="chart-caption"><span class="chart-chip">星盘图</span>'
               f'图片由引擎 <code>ChartDrawer</code> 生成（<code>{_esc(str(chart.get("file") or ""))}</code>，'
               f'{int(chart.get("bytes") or 0)} 字节，已内嵌进本 HTML）；'
               f'图里的度数与下面「盘面（本命）」表格 <strong>同源</strong>，'
               f'都来自 <code>{DATA_FILE}</code>，不是两次计算。</figcaption>')
    return ('<section class="report-section layer-chart" id="sec-chart">'
            '<h2 class="section-title">星盘图</h2>'
            '<figure class="chart-figure" id="chart-figure">'
            f'<div class="chart-svg-frame">{svg}</div>'
            f'<ul class="chart-facts">{facts_html}</ul>'
            f'{caption}</figure>'
            '<p class="chart-note">看不清时用浏览器缩放；图上文字取的是引擎的中文标签。'
            '这张图<strong>只画盘面事实</strong>，不含任何断语。</p>'
            '</section>')


def _transit_panel(tr: dict) -> str:
    rng = tr.get("range") or {}
    counts = tr.get("counts") or {}
    if not rng and not counts.get("event_count"):
        return '<p class="empty-note">本产物不含流年段（用 <code>scripts/forecast.py</code> 生成）。</p>'
    cards = []
    for w in tr.get("windows") or []:
        cards.append(
            '<div class="window-card">'
            f'<p class="window-title">{_esc(str(w.get("title") or ""))}</p>'
            f'<p class="window-range">{_esc(str(w.get("start") or ""))} → {_esc(str(w.get("end") or ""))}'
            f' · 技法：{"、".join(w.get("techniques") or []) or "—"}</p>'
            f'<p class="window-theme">{_esc(str(w.get("theme") or ""))}</p></div>')
    prof = (tr.get("timing") or {}).get("profection") or []
    # v1.7.0（首轮独立审查 S3.3）：年主星的字段是 `lord_cn`（`lord` 是英文名，从来不存在于
    # `timing.profection[]`）——原来取 `lord`，于是「主星限（年）」四行全部印成空串。
    prof_rows = "".join(
        f'<div class="timing-row">{_esc(str(r.get("year_start") or r.get("year") or ""))}'
        f' → {_esc(str(r.get("year_end") or ""))} · '
        f'{_esc(str(r.get("lord_cn") or r.get("lord") or "—"))}</div>'
        for r in prof if isinstance(r, dict))
    eclipse = counts.get('eclipse_count')
    return f"""<div class="timing-grid">
  <div class="panel-col">
    <h3 class="panel-title">区间与计数</h3>
    <table class="timing-table"><tbody>
      <tr><td>年份区间</td><td class="orb">{rng.get('start_year', '—')}–{rng.get('end_year', '—')}</td></tr>
      <tr><td>精准成相</td><td class="orb">{counts.get('exact_count') if counts.get('exact_count') is not None else '—'}</td></tr>
      <tr><td>流年事件</td><td class="orb">{counts.get('event_count') if counts.get('event_count') is not None else '—'}</td></tr>
      <tr><td>日月食</td><td class="orb">{eclipse if eclipse is not None else '见 <code>02-流年天象.md</code> 的日月食段'}</td></tr>
    </tbody></table>
    <p class="section-note">「精准成相」与「流年事件」是同一批成相时刻（<code>chart-data.json#/range.events</code>）；
      窗口卡取的是主星限的年段。</p>
  </div>
  <div class="panel-col">
    <h3 class="panel-title">主星限（年）</h3>
    {prof_rows or '<p class="empty-note">—</p>'}
  </div>
</div>
{''.join(cards)}"""


def _review_panel(rd: dict) -> str:
    review = (rd.get("meta") or {}).get("review")
    review = review if isinstance(review, dict) else {}
    verdict = str(review.get("verdict") or "未审查").strip()
    reviewer = str(review.get("reviewer") or "").strip()
    final = str(review.get("final_status") or "").strip()
    state = _review_state(review)
    pending = state != "已通过"
    cls = "review-summary review-pending" if pending else "review-summary"
    findings = "".join(
        f'<p class="review-finding"><span class="severity severity-s2">•</span> {_inline(str(f))}</p>'
        for f in (review.get("findings") or []) if str(f).strip() not in ("无", ""))
    remediated = "".join(
        f'<p class="review-finding"><span class="severity severity-s0">✓</span> {_inline(str(f))}</p>'
        for f in (review.get("remediated") or []) if str(f).strip() not in ("无", ""))
    final_line = (f'<p class="verdict-head">执行者修正声明（不是独立通过）：'
                  f'<span class="verdict-severity">{_esc(final)}</span></p>' if final else "")
    reviewer_line = (f'<p class="section-note">reviewer: {_esc(reviewer)}</p>' if reviewer else "")
    note = ('<p class="section-note">有效状态以本面板顶部徽章与“有效状态”行为准：'
            '原始 verdict 只作审查当时的快照保留；`remediated` 是执行者修正声明；'
            '初审 FAIL 经修正后，必须有同一 reviewer 的逐项 confirmation 才可交付。</p>')
    confirmation = review.get("confirmation")
    conf_html = ""
    if isinstance(confirmation, dict):
        conf_reviewer = str(confirmation.get("reviewer") or "").strip()
        conf_time = str(confirmation.get("confirmed_at") or "").strip()
        items = confirmation.get("items")
        items = items if isinstance(items, list) else []
        li = "".join(
            f'<li>{_esc(str(i.get("id") or ""))}：{_esc(str(i.get("status") or ""))}；'
            f'证据：{_inline(str(i.get("evidence") or ""))}</li>'
            for i in items if isinstance(i, dict))
        conf_html = (f'<div class="review-confirmation"><p class="section-note">'
                     f'独立确认：reviewer {_esc(conf_reviewer)} · '
                     f'confirmed_at {_esc(conf_time)}</p>'
                     + (f'<ul class="review-list">{li}</ul>' if li else "")
                     + "</div>")
    return f"""<div class="{cls}">
  <p class="verdict-head">独立审查原始结论：<span class="verdict-severity">{_esc(verdict)}</span></p>
  <p class="section-note">有效状态：{_esc(state)}</p>
  {final_line}
  {reviewer_line}
  <p class="section-note">reviewed_at: {_esc(str(review.get('reviewed_at') or '—'))}</p>
  {note}
  {findings or '<p class="review-finding">findings：无</p>'}
  {remediated or '<p class="review-finding">remediated：无</p>'}
  {conf_html}
</div>"""


def render_html(rd: dict) -> str:
    """把 `报告数据.json` 渲染成自包含 HTML（A1/A5/A6）。"""
    meta = rd.get("meta") or {}
    natal = rd.get("natal") or {}
    tr = rd.get("transit") or {}
    md_full = rd.get("md_full") or {}
    steps = rd.get("steps") or {}
    from lib import layers as _layers                     # 延迟导入（layers 顶层 import 本模块，避免环）
    titles = dict(_layers.STEP_TITLES_BY_KIND.get(rd.get("kind"), _layers.STEP_TITLES))
    order = sorted(md_full)
    is_syn = rd.get("kind") == "synastry"
    # 合盘的断语档在 04、继续深测在 06；本命/流年断语在 06、继续深测在 08
    verdict_keys = [k for k in order if k == "04"] if is_syn else [k for k in order if k == "06"]
    # v1.11.0：继续深测单独成节、进导航，不混进事实层
    _guide_key = "06" if is_syn else "08"
    guide_keys = [k for k in order if k == _guide_key]
    other_keys = [k for k in order
                  if k not in verdict_keys and k not in guide_keys and k != "07"]

    nav = ['<a class="toc-link" href="#sec-chart">星盘图</a>',
           '<a class="toc-link" href="#sec-natal">盘面</a>']
    if tr.get("range") or (tr.get("counts") or {}).get("event_count"):
        nav.append('<a class="toc-link" href="#sec-transit">流年与应期窗口</a>')
    if verdict_keys:
        nav.append('<a class="toc-link" href="#sec-verdict">断语</a>')
    for k in other_keys:
        nav.append(f'<a class="toc-link" href="#step-{k}">{_esc(titles.get(k, k))}</a>')
    if any("反证" in md_full[k] for k in order):
        nav.append('<a class="toc-link" href="#sec-risk">风险与反证</a>')
    nav.append('<a class="toc-link" href="#sec-review">独立审查结论</a>')
    if guide_keys:
        nav.append('<a class="toc-link" href="#sec-guide">继续深测</a>')
    nav.append('<a class="toc-link" href="#sec-appendix">附录全文</a>')

    badges = [f'<span class="badge badge-kind">{_esc(str(rd.get("kind") or ""))}</span>',
              f'<span class="badge badge-version">v{_esc(str(rd.get("skill_version") or ""))}</span>']
    degraded = meta.get("degraded")
    if degraded:
        badges.append('<span class="badge badge-degraded">数据降级</span>')
    review = meta.get("review") or {}
    v = (review.get("verdict") or "").strip()
    if _review_state(review) == "已通过":
        badges.append(f'<span class="badge badge-review">终审：已通过</span>')
    else:
        badges.append(f'<span class="badge badge-review-pending">终审：{_review_state(review)}</span>')

    sensitivity = (rd.get("natal") or {}).get("birth_time_sensitivity") or {}
    sensitivity_note = ("" if sensitivity.get("status")=="computed" else
                        '<p class="section-note">出生时间敏感性：未计算，不能据此声称稳定。</p>')
    degraded_strip = sensitivity_note
    if degraded:
        pts = degraded.get("affected_points") or degraded.get("chiron") or "见报告"
        degraded_strip = (f'<div class="degraded-strip">⚠ <strong>数据降级</strong>：'
                          f'{_esc(str(pts))}（{_esc(str(degraded.get("reason") or ""))}）</div>')

    verdict_html = ""
    if verdict_keys:
        inner = "".join(
            f'<section class="report-section layer-verdict" id="step-{k}">'
            f'<h2 class="section-title">{k} · {_esc(titles.get(k, k))}</h2>'
            f'<div class="verdict-box">{md_to_html(strip_scaffold(md_full[k]), skip_title=titles.get(k))}</div></section>'
            for k in verdict_keys)
        verdict_html = f'<div id="sec-verdict">{inner}</div>'
        if not (meta.get("content_contract")):
            verdict_html = '<p class="section-note">判断链未记录（旧报告兼容；不表示内容已通过）</p>' + verdict_html

    steps_html = ""
    for k in other_keys:
        st = steps.get(k) or {}
        cls = "layer-appendix" if k == "07" else ("layer-transit" if k in ("02", "03", "05") else "layer-facts")
        note = f'<p class="step-meta">{_esc(_strip_inline_marks(str(st.get("note") or "")))}</p>'
        steps_html += (f'<section class="report-section {cls}" id="step-{k}">'
                       f'<h2 class="section-title">{k} · {_esc(titles.get(k, k))}</h2>'
                       f'{note}{md_to_html(strip_scaffold(md_full[k]), skip_title=titles.get(k))}</section>')

    appendix_key = "07" if "07" in order else (order[-1] if order else None)
    risk_keys = [k for k in order if "反证" in md_full[k]]
    risk_html = ""
    if risk_keys:
        # v1.27-N11：07 不生成 step-07 节（只作为附录），风险链接必须指向真实存在的锚点，
        # 否则报告里会出现 href="#step-07" 的死链。
        def _risk_href(k: str) -> str:
            return "#sec-appendix" if k == appendix_key else f"#step-{k}"
        items = "".join(f'<li>风险与反证见 <a href="{_risk_href(k)}">{_esc(titles.get(k, k))}</a></li>'
                        for k in risk_keys)
        risk_html = ('<section class="report-section layer-risk" id="sec-risk">'
                     '<h2 class="section-title">风险与反证</h2>'
                     '<div class="risk-card"><ul class="risk-list">'
                     f'{items}</ul></div></section>')

    appendix_html = ""
    if appendix_key:
        appendix_html = ('<section class="report-section layer-appendix" id="sec-appendix">'
                         '<h2 class="section-title">附录全文</h2>'
                         f'<div class="appendix-md">{md_to_html(md_full[appendix_key])}</div></section>')

    # v1.11.0：继续深测（`08`；合盘 `06`）——跑完之后的引导回路，单独成节
    guide_html = ""
    if guide_keys:
        inner = "".join(
            f'{md_to_html(strip_scaffold(md_full[k]), skip_title=titles.get(k))}'
            for k in guide_keys)
        guide_html = ('<section class="report-section layer-guide" id="sec-guide">'
                      '<h2 class="section-title">继续深测</h2>'
                      f'<div class="guide-md">{inner}</div></section>')

    declared = meta.get("declared") or {}
    calibre = ("；".join(x for x in [f"容许度：{declared.get('orb_note')}" if declared.get("orb_note") else "",
                                     f"相位种类：{declared.get('kind_text')}" if declared.get("kind_text") else "",
                                     f"参与点：{declared.get('participants')}" if declared.get("participants") else ""]
                         if x) or "—")
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(str(meta.get('title') or ''))}</title><style>{_CSS}</style></head>
<body>
<header class="report-header" id="report-header">
  <h1 class="report-title">{_esc(str(meta.get('title') or ''))}</h1>
  <div class="report-meta">{_esc(str(meta.get('subtitle') or ''))}　·　{_esc(str(meta.get('command') or ''))}</div>
  <div class="badge-row">{''.join(badges)}</div>
  <nav class="toc-nav">{''.join(nav)}</nav>
</header>
<main class="report-main" id="report-main">
  {degraded_strip}
  {_chart_section(natal, natal.get("chart") or {})}
  <section class="report-section layer-facts" id="sec-natal">
    <h2 class="section-title">盘面（本命）</h2>
    <p class="section-note">事实层：星体位置、宫位与四轴、相位。由脚本从 <code>{DATA_FILE}</code> 渲染，非人工填写。</p>
    {_natal_panel(natal)}
  </section>
  <section class="report-section layer-transit" id="sec-transit">
    <h2 class="section-title">流年与应期窗口</h2>
    {_transit_panel(tr)}
  </section>
  {verdict_html}
  {steps_html}
  {risk_html}
  <section class="report-section" id="sec-review">
    <h2 class="section-title">独立审查结论（第 6 层）</h2>
    {_review_panel(rd)}
  </section>
  {guide_html}
  {appendix_html}
  <div class="provenance-strip">口径声明：{_esc(_strip_inline_marks(calibre))}<br>
    数据来源：<code>{DATA_FILE}</code>（机器权威）+ 分步 md 全文（逐字）；渲染器：<code>scripts/generate_report.py</code>；
    schema：<code>{REPORT_SCHEMA}</code>。本 HTML 由脚本生成、不手工编辑——改了 md 之后用
    <code>--republish-layers</code> 重渲染。</div>
</main>
<footer class="report-footer">
  <p class="footer-note">astro-chart v{_esc(str(rd.get('skill_version') or ''))} · schema 驱动报告（{_esc(str(rd.get('kind') or ''))}）</p>
  <p class="footer-note">机器可读数据见 <code>{DATA_FILE}</code>；改分步 md 后重渲染不会重算任何数值。</p>
</footer>
</body></html>
"""


# ── 落盘与重发布 ────────────────────────────────────────────────────
def review_section() -> list[str]:
    """`07-独立校验.md` 的固定小节（B1/B2：一次独立审查＋定向确认的机器可读落盘槽位）。

    三个入口都调用它，保证「终审到底审了没有」有唯一可查的载体；
    正文里**不再有第二位审查者或多轮全量重审语义**；修正项由同一审查者 confirmation 确认。
    """
    return _review_section_template()


def load_report(outdir: str | Path) -> dict | None:
    """读磁盘上的 `报告数据.json`（`report.html` 的实际输入）；不存在返回 None。"""
    p = Path(outdir) / REPORT_FILE
    if not p.is_file():
        return None
    try:
        obj = json.loads(_read(p))
    except ValueError:
        return None
    if not isinstance(obj, dict):
        return None
    # v1.8.5：`报告数据.json` 只存 `md_digest`，正文从磁盘 md 补回，调用方无需感知
    if not obj.get("md_full"):
        d = Path(outdir)
        full: dict[str, str] = {}
        for key, st in (obj.get("steps") or {}).items():
            fname = (st or {}).get("file")
            if fname and (d / fname).is_file():
                full[key] = _read(d / fname)
        if full:
            obj["md_full"] = full
    return obj


def stale_steps(rd: dict, outdir: str | Path) -> list[str]:
    """`报告数据.json` 与磁盘上的分步 md 是否**已经不同步**（F-20/F-24 的机器判据）。

    agent 补齐 `06-断语与解读.md` 之后忘了重渲染时，`report.html` 就是陈旧副本——
    v1.5.0 没有任何机制能发现这件事。
    """
    d = Path(outdir)
    out: list[str] = []
    if (rd.get("meta") or {}).get("content_contract"):
        data = json.loads(_read(d / DATA_FILE))
        meta = rd.get("meta") or {}
        if meta.get("content_contract") != data.get("content_contract"):
            out.append("判断链与 chart-data.json 不同步")
        expected_source = {k: data.get(k) for k in (meta.get("content_source") or {})}
        if meta.get("content_source") != expected_source:
            out.append("判断链事实源与 chart-data.json 不同步")
        from lib import reading_sources
        out.extend(reading_sources.validate(data, _read(d / STEP06_FILE), d))
    digest = rd.get("md_digest") or {}
    full = rd.get("md_full") or {}
    for key in sorted(set(digest) | set(full)):
        fname = ((rd.get("steps") or {}).get(key) or {}).get("file")
        if not fname:
            continue
        p = d / fname
        if not p.is_file():
            out.append(f"{fname} 在磁盘上不存在，但 {REPORT_FILE} 里记着它")
            continue
        disk = _read(p)
        want = digest.get(key)
        if want:
            # v1.8.5：JSON 里只有哈希 → 比哈希（旧的 md_full 只用于兜底显示）
            if _digest(disk)["sha256"] != want.get("sha256"):
                out.append(f"{fname} 与 {REPORT_FILE} 不同步（内容已变，哈希不符）"
                           f"——跑一次 `generate_report.py --republish-layers` 重渲染")
        elif key in full and disk != full[key]:
            out.append(f"{fname} 与 {REPORT_FILE} 不同步"
                       f"（磁盘 {len(disk)} 字符 / 报告数据 {len(full[key])} 字符）"
                       f"——跑一次 `generate_report.py --republish-layers` 重渲染")
    return out


def write_report(outdir: str | Path, rd: dict, *, validate_look: bool = True) -> dict:
    """写 `报告数据.json` + `report.html`，返回校验结果（errors 非空即未通过）。"""
    d = Path(outdir)
    d.mkdir(parents=True, exist_ok=True)
    html = render_html(rd)
    res = validate(rd, html=html, strict_look=validate_look, stage="draft")
    rd.setdefault("meta", {})["validation"] = {"errors": res["errors"],
                                               "warnings": res["warnings"]}
    # v1.8.5：落盘时**不写 `md_full`**（正文只以磁盘 md 为源），只写 `md_digest`。
    # 渲染与校验已经在上面用内存里的 `md_full` 做完了。
    out_rd = {k: v for k, v in rd.items() if k != "md_full"}
    if not out_rd.get("md_digest"):
        out_rd["md_digest"] = {k: _digest(v) for k, v in (rd.get("md_full") or {}).items()}
    (d / REPORT_FILE).write_text(json.dumps(out_rd, ensure_ascii=False, indent=2),
                                 encoding="utf-8")
    (d / HTML_FILE).write_text(html, encoding="utf-8")
    return res


def publish(outdir: str | Path, *, validate_look: bool = True,
            title: str = "", subtitle: str = "") -> dict:
    """由产物目录现成文件构建 + 渲染（写盘路径调用它，A1/A7）。"""
    rd = build_from_dir(outdir, title=title, subtitle=subtitle)
    return write_report(outdir, rd, validate_look=validate_look)


_ROW_RE = re.compile(r"^\|\s*`([^`]+)`\s*\|(.*)$")


def _rewrite_toc_rows(toc: str, files: dict) -> tuple[str, list[str]]:
    """把 `00-目录.md` 文件清单表的**行数/生成者**按 chart-data.json#/files 回写（A8）。"""
    changed: list[str] = []
    out: list[str] = []
    for ln in toc.splitlines():
        m = _ROW_RE.match(ln.strip())
        if not m:
            out.append(ln)
            continue
        name = m.group(1)
        info = files.get(name)
        if not info:
            out.append(ln)
            continue
        cells = ln.split("|")
        # cells: ['', ' `name` ', ' summary ', ' lines ', ' generator ', ' refs ', '']
        if len(cells) < 6:
            out.append(ln)
            continue
        old_lines, old_gen = cells[3].strip(), cells[4].strip()
        new_lines = str(info.get("lines", old_lines))
        new_gen = str(info.get("generator", old_gen))
        if old_lines != new_lines or old_gen != new_gen:
            changed.append(f"{name}: {old_lines}→{new_lines} 行，生成者 {old_gen}→{new_gen}")
        cells[3] = f" {new_lines} "
        cells[4] = f" {new_gen} "
        if info.get("references") and len(cells) > 6:
            refs = "、".join(f"`{ref}`" for ref in info["references"])
            if cells[5].strip() != refs:
                changed.append(f"{name}: 同步实际规则加载清单")
            cells[5] = f" {refs} "
        out.append("|".join(cells))
    return "\n".join(out) + ("\n" if toc.endswith("\n") else ""), changed


def republish(outdir: str | Path, *, validate_look: bool = True) -> dict:
    """`--republish-layers`：只重渲染、不重算（A7/A8）。

    做的事：① 按磁盘上的分步 md 重算行数，回写 `chart-data.json#/files` 与 `00-目录.md`
    文件清单表；② 重建 `报告数据.json`；③ 重渲染 `report.html`。
    **不调用任何排盘/推运代码**——数值一个不改。
    """
    d = Path(outdir)
    data_path = d / DATA_FILE
    data = json.loads(_read(data_path))
    # 完成内容写入后，重发布也刷新单文件报告的同源解读，避免另存一份过期文字。
    name = ((data.get("params") or {}).get("birth") or {}).get("name", "")
    full = d / ("完整报告.md" if data.get("kind") == "forecast" else f"{name}_report.md")
    marker = "\n<!-- v128统一解读 -->"
    if data.get("content_contract") and full.is_file() and marker in _read(full):
        full.write_text(_read(full).split(marker, 1)[0] + marker + "\n" + _read(d / STEP06_FILE), encoding="utf-8")
    files = data.setdefault("files", {})
    changed: list[str] = []
    for name in list(files):
        p = d / name
        if not p.is_file():
            continue
        n = len(_read(p).splitlines())
        if files[name].get("lines") != n:
            changed.append(f"chart-data.json files[{name}].lines {files[name].get('lines')}→{n}")
            files[name]["lines"] = n
    toc_path = d / TOC_FILE
    if toc_path.is_file():
        toc, ch = _rewrite_toc_rows(_read(toc_path), files)
        if ch:
            toc_path.write_text(toc, encoding="utf-8")
            changed += [f"{TOC_FILE} {c}" for c in ch]
    if changed:
        data_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    res = publish(d, validate_look=validate_look)
    res["republished"] = changed
    return res
