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
SECTION_RULERS = "宫主星与接纳互容（古典技法）"
SECTION_TIMING = "应期节点（主星限·月限·法达·太阳弧·ZR·主限）"
SECTION_TEMPLATE = "断语模板索引"


@pytest.fixture(scope="module")
def chart_report(tmp_path_factory):
    out = tmp_path_factory.mktemp("classical_chart")
    r = run(["scripts/chart.py"] + CHART_CMDS["本人"] + ["--outdir", str(out)])
    assert r.returncode == 0, r.stderr[-2000:]
    return (out / "本人_report.txt").read_text(encoding="utf-8")


def test_chart_report_has_classical_sections(chart_report):
    assert SECTION_RULERS in chart_report
    assert SECTION_TEMPLATE in chart_report
    assert "接纳与互容" in chart_report
    # 应期段只属于 forecast（chart 不给年份范围）
    assert SECTION_TIMING not in chart_report


def test_house_ruler_table_is_complete(chart_report):
    """12 行宫主星；现代守护星只在三个星座上与古典不同（天蝎/水瓶/双鱼）。

    注意按**列**解析：不能用 `"水瓶" in line` 找行——「水瓶」也会出现在「主星落座」列里。
    """
    lines = chart_report.splitlines()
    head = next(i for i, l in enumerate(lines) if l.strip().startswith("宫  宫头"))
    rows = []
    for l in lines[head + 1: head + 13]:
        m = re.match(r"^\s*(\d+)\s+(\S+)\s+(\S+)\s+(\S+)", l)
        assert m, l
        rows.append(m.groups())          # (宫, 宫头星座, 古典主星, 现代守护星)
    assert len(rows) == 12, rows
    sign = {int(a): b for a, b, _c, _d in rows}
    classical = {int(a): c for a, _b, c, _d in rows}
    modern = {int(a): d.replace("（同）", "") for a, _b, _c, d in rows}
    assert sign[1] == "金牛" and classical[1] == modern[1] == "金星"
    assert sign[7] == "天蝎" and classical[7] == "火星" and modern[7] == "冥王星"
    assert sign[10] == "水瓶" and classical[10] == "土星" and modern[10] == "天王星"
    assert sign[11] == "双鱼" and classical[11] == "木星" and modern[11] == "海王星"
    differ = [h for h in range(1, 13) if classical[h] != modern[h]]
    assert differ == [7, 10, 11], differ


def test_report_prints_declared_methods(chart_report):
    """口径必须出现在报告里（否则等于藏在代码里）。"""
    assert "古典庙主" in chart_report
    assert "埃及界" in chart_report
    assert "Lilly 互容计分" in chart_report
    assert "存在" in chart_report and "生效" in chart_report


FROZEN = SKILL_ROOT / "tests" / "frozen"


def _cut_index(lines: list[str]) -> int:
    """新段落真正的起点：渲染器在段落标题前固定插「空行 + 分隔线」，那两行属于新段落。"""
    label = next(i for i, l in enumerate(lines) if SECTION_RULERS in l)
    assert lines[label - 1].startswith("-"), lines[label - 1]
    assert lines[label - 2].strip() == "", repr(lines[label - 2])
    return label - 2


def _norm(text: str) -> list[str]:
    """归一化：去行尾空格（表格右对齐会留），并忽略凯龙行（se1 前后有已知漂移）。"""
    return [l.rstrip() for l in strip_chiron_lines(text)]


def test_appended_sections_do_not_touch_old_lines(chart_report):
    old = (FROZEN / "v1.1.0_本人报告.txt").read_text(encoding="utf-8")
    new_lines = chart_report.splitlines()
    cut = _cut_index(new_lines)
    assert _norm("\n".join(new_lines[:cut])) == _norm(old), \
        "新段落之外的内容被改动了（应只追加）"


def test_template_index_points_to_references(chart_report):
    assert "references/09" in chart_report
    for topic in ("求财", "事业", "感情", "健康"):
        assert topic in chart_report
