"""v1.2.0 古典技法段落的验收测试。

三条不动摇的原则：
1. **新段落必须在**：宫主星与接纳互容、应期节点、断语模板索引——缺一段即产物不合格。
2. **旧行一个字节不动**：新段落是**追加**，追加点之前的内容必须与基线逐行一致（这条比慢测
   更早报警，属于「输出中立性」的快速版）。
3. **口径必须印在报告里**：太阳弧用哪套算法、法达用哪个版本、月限起算口径——不许藏在代码里。
"""
import json
import re
from pathlib import Path

import pytest

from conftest import CHART_CMDS, SKILL_ROOT, run, strip_chiron_lines

BASELINE = SKILL_ROOT / "tests" / "baseline"
CHARTS = {n: BASELINE / "charts" / n / f"{n}_params.json"
          for n in ("本人", "叶", "张")}
SECTION_RULERS = "宫主星与接纳互容（古典技法）"
SECTION_TIMING = "应期节点（主星限·月限·法达·太阳弧·ZR·主限）"
SECTION_TEMPLATE = "断语模板索引"
#: v1.8.0：格局段也是**追加**的新段落（插在本命段之后、古典技法段之前）
SECTION_PATTERNS = "格局（引擎检测"


@pytest.fixture(scope="module")
def chart_report(tmp_path_factory):
    out = tmp_path_factory.mktemp("classical_chart")
    r = run(["scripts/chart.py"] + CHART_CMDS["本人"]
            + ["--tradition", "dual", "--outdir", str(out)])
    assert r.returncode == 0, r.stderr[-2000:]
    return (out / "本人_report.md").read_text(encoding="utf-8")


def test_chart_report_has_classical_sections(chart_report):
    assert SECTION_RULERS in chart_report
    assert SECTION_TEMPLATE in chart_report
    assert "接纳与互容" in chart_report
    # 应期段只属于 forecast（chart 不给年份范围）
    assert SECTION_TIMING not in chart_report


def test_house_ruler_table_is_complete(chart_report):
    """12 行宫主星；现代守护星只在三个星座上与古典不同（天蝎/水瓶/双鱼）。

    v1.8.3：宫主星表由「空格对齐的定宽文本」改成 **Markdown 表格**（生成端直接输出），
    所以这里按 `| 宫 | 宫头 | 古典主星 | 现代守护星 | … |` 解析；仍然按**列**取，
    不能用 `"水瓶" in line` 找行——「水瓶」也会出现在「主星落座」列里。
    """
    lines = chart_report.splitlines()
    head = next(i for i, l in enumerate(lines)
                if l.lstrip().startswith("| 宫 ") and "宫头" in l and "古典主星" in l)
    rows = []
    for l in lines[head + 2: head + 14]:                 # +2：跳过表头与分隔行
        cells = [c.strip() for c in l.strip().strip("|").split("|")]
        assert len(cells) >= 4, l
        assert cells[0].isdigit(), l
        rows.append(tuple(cells[:4]))                    # (宫, 宫头星座, 古典主星, 现代守护星)
    assert len(rows) == 12, rows
    sign = {int(a): b for a, b, _c, _d in rows}
    classical = {int(a): c for a, _b, c, _d in rows}
    modern = {int(a): d.replace("（同）", "") for a, _b, _c, d in rows}
    assert sign[1] == "双鱼" and classical[1] == "木星" and modern[1] == "海王星"
    assert sign[7] == "处女" and classical[7] == modern[7] == "水星"
    assert sign[9] == "天蝎" and classical[9] == "火星" and modern[9] == "冥王星"
    assert sign[12] == "水瓶" and classical[12] == "土星" and modern[12] == "天王星"
    differ = [h for h in range(1, 13) if classical[h] != modern[h]]
    assert differ == [1, 9, 12], differ


def test_report_prints_declared_methods(chart_report):
    """口径必须出现在报告里（否则等于藏在代码里）。"""
    assert "古典庙主" in chart_report
    assert "埃及界" in chart_report
    assert "Lilly 互容计分" in chart_report
    assert "存在" in chart_report and "生效" in chart_report


FROZEN = SKILL_ROOT / "tests" / "frozen"


def _cut_index(lines: list[str]) -> int:
    """新段落真正的起点：渲染器在段落标题前固定插「空行 + 分隔线」，那两行属于新段落。

    v1.8.0：新段落不止一个（格局段 + 古典技法段…），取**最早**的那个——
    「旧行一个字节不动」这条保证说的是「所有追加点之前的内容」，不是「只有第一个追加点」。
    """
    cuts: list[int] = []
    for marker in (SECTION_PATTERNS, SECTION_RULERS):
        hit = next((i for i, l in enumerate(lines) if marker in l), None)
        if hit is None:
            continue
        assert lines[hit - 1].startswith("-"), (marker, lines[hit - 1])
        assert lines[hit - 2].strip() == "", (marker, repr(lines[hit - 2]))
        cuts.append(hit - 2)
    assert cuts, "找不到任何已知的新段落标题"
    cut = min(cuts)
    while cut > 0 and lines[cut - 1].strip() == "":
        cut -= 1                      # 段落之间的连续空行也属于新段落
    return cut


def _norm(text: str) -> list[str]:
    """归一化：去行尾空格（表格右对齐会留），并忽略凯龙行（se1 前后有已知漂移）。"""
    return [l.rstrip() for l in strip_chiron_lines(text)]


def test_appended_sections_do_not_touch_old_lines(chart_report):
    old = (FROZEN / "v1.1.0_本人报告.txt").read_text(encoding="utf-8")
    new_lines = chart_report.splitlines()
    cut = _cut_index(new_lines)
    stripped, dropped_head, stripped_cells = _strip_v120_two_charts(new_lines[:cut])
    # 归零检查：这两处改动必须**真的发生了**，否则下面的比对会因为「什么都没删」而假通过
    assert dropped_head == 3, dropped_head
    assert stripped_cells >= 12, stripped_cells
    assert _norm("\n".join(stripped)) == _norm(old), \
        "新段落之外的内容被改动了（v1.20.0 允许的只有抬头 3 行 + 行星表尾的整宫列）"


#: v1.20.0 有意加在**抬头**的两张盘说明（3 行，逐字）
_V120_HEAD_LINES = ("  现代盘:", "  古典盘:", "  ⓘ 两盘的")


def _strip_v120_two_charts(lines: list[str]) -> tuple[list[str], int, int]:
    """把 v1.20.0「两张盘」在**追加点之前**加的东西去掉，好让「旧行未动」这条继续可判。

    加的两样（都是有意的、已写进 CHANGELOG 的 UX 改动）：
      ① 抬头 3 行：现代盘/古典盘/位置相同提示；
      ② 行星表尾多一列「整宫宫位」（表头多一个词、每行多一个 `第 N 宫` 单元格）。
    其余任何差异都仍然会让断言失败。
    """
    out: list[str] = []
    dropped_head = 0
    stripped_cells = 0
    for line in lines:
        if line.startswith(_V120_HEAD_LINES):
            dropped_head += 1
            continue
        if "整宫宫位" in line:
            line = line.replace("整宫宫位", "")
        new_line = re.sub(r"\s*第 \d+ 宫\s*$", "", line)
        if new_line != line:
            stripped_cells += 1
            line = new_line
        out.append(line)
    return out, dropped_head, stripped_cells


def test_template_index_points_to_references(chart_report):
    assert "references/09" in chart_report
    for topic in ("求财", "事业", "感情", "健康"):
        assert topic in chart_report


def test_lilly_line_is_printed_even_without_mutual_reception(monkeypatch):
    """回归测试（终审 🔴1：闸门误杀正常产物）。

    `Lilly 互容计分` 被 `product_check` 列为必需口径串；如果渲染写成 `if bonus:`，
    **没有庙/旺级互容的盘**就会缺这一行 → chart.py 自己 exit 1 拒绝交付（实测命中率约 1.7%）。
    这里用 monkeypatch 直接构造「无互容加分」的情形，断言该行仍然印出。
    """
    from lib import dignity, render_classical
    from lib.engine import NatalChart

    c = NatalChart.from_params(CHARTS["本人"])
    monkeypatch.setattr(dignity, "_mutual_bonus", lambda subject: {})
    block = "\n".join(render_classical.receptions_block(c.subject))
    assert "Lilly 互容计分（CA p.115，只庙/旺级）" in block
    assert "本盘无庙/旺级互容" in block
    # 与此同时，其余必需口径串也必须在（闸门查的就是这些）
    for mark in ("古典庙主", "埃及界", "存在", "生效"):
        assert mark in "\n".join(render_classical.full_block(
            c.subject, width=66, bracket=False, include_timing=False))
