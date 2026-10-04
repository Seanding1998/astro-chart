"""断语层验收测试（v1.5.0）。

用户的核心批评：「报告里只有星盘信息，没有任何断语」。这一层必须守住：
① 每条断语含五段（P1/P2/P3 成色/P4 应期/P5 依据与反证）；
② 结论能追到盘面事实（强度分项可复核、不许出现没印出来的字段）；
③ 反证条件必须列出，**已触发的必须当场改口**；
④ 应期不许把不连续的时间点硬凑成「窗口」，且单技法必须自认单技法；
⑤ 报告与分层交付里真的出现断语（不是留在骨架里）。
"""
import json
from pathlib import Path

import pytest

from conftest import CHART_CMDS, run

from lib import verdicts
from lib.engine import NatalChart

SKILL_ROOT = Path(__file__).resolve().parent.parent
BASELINE = SKILL_ROOT / "tests" / "baseline"


@pytest.fixture(scope="module")
def ben():
    return NatalChart.from_params(BASELINE / "charts" / "本人" / "本人_params.json")


# ── 单元：五段与证据 ────────────────────────────────────────────
def test_all_topics_have_five_sections(ben):
    vs = verdicts.build(ben.subject, start_year=2026, end_year=2028)
    assert len(vs) >= 6
    for v in vs:
        assert v.reading and len(v.reading) > 40, v.topic.name
        assert v.p3 and v.strength in ("有力", "中等", "无力"), v.topic.name
        assert v.p1 and v.p2, v.topic.name
        assert v.p4, v.topic.name
        assert v.p5_basis and v.p5_falsify, v.topic.name


def test_every_verdict_cites_reference(ben):
    md = "\n".join(verdicts.render(verdicts.build(ben.subject)))
    assert md.count("references/09") >= 6


def test_strength_line_is_recomputable(ben):
    """强度必须写成可复核的加减法（P2 里给出分项），不能只给一个数字。"""
    vs = verdicts.build(ben.subject)
    for v in vs:
        assert any("强度" in x and "=" in x for x in v.p2), (v.topic.name, v.p2)


def test_falsification_lists_are_present_and_triggers_marked(ben):
    vs = verdicts.build(ben.subject)
    for v in vs:
        assert len(v.p5_falsify) >= 2, v.topic.name
    # 本人盘上升宫主逆行 → 「自身」那条必须把已触发的反证写出来
    self_v = [v for v in vs if v.topic.key == "self"][0]
    assert any("已触发" in x for x in self_v.p5_falsify)


def test_reading_uses_ascendant_not_ruler_sign(ben):
    """回归：曾经把「上升」写成宫主星所在星座（金星在摩羯→写成上升摩羯）。"""
    self_v = [v for v in verdicts.build(ben.subject) if v.topic.key == "self"][0]
    assert "上升金牛" in self_v.reading
    assert "上升摩羯" not in self_v.reading


def test_timing_windows_are_contiguous_and_honest(ben):
    """应期：连续月份才合并成区间；单技法必须自认单技法，不许硬凑窗口。"""
    vs = verdicts.build(ben.subject, start_year=2026, end_year=2028)
    for v in vs:
        text = "\n".join(v.p4)
        assert "本命盘" not in text          # 给了年份范围就不该说「没有范围」
        if "只有**单套技法**命中" in text:
            assert "可用应期窗口" not in text
        if "~" in text:                       # 有区间时，端点必须在同一段连续月份里
            assert "月限落本主题宫位的区间" in text
    love = [v for v in vs if v.topic.key == "love"][0]
    assert any("两套同指" in x or "可用应期窗口" in x for x in love.p4), love.p4


def test_natal_only_says_no_timing_range(ben):
    vs = verdicts.build(ben.subject)          # 不给年份 = 本命盘产物
    assert all(any("本命盘" in x for x in v.p4) for v in vs)


def test_report_section_is_a_narrative_report(ben):
    """报告那一节必须是**剖析段落**：点行业、给吉凶等级、列事件候选，而不是证据清单。"""
    from lib import narrative

    lines = narrative.report_section(ben.subject, start_year=2026, end_year=2028)
    text = "\n".join(lines)
    assert "【断语 · 剖析】" in text
    assert "吉凶：" in text and "事件候选：" in text
    assert "行业落点：" in text               # 事业/财/学业会点行业
    assert "**" not in text                   # 报告是定宽纯文本，不许漏 markdown 标记
    assert "P1 取用神" not in text            # 五段式收在分层交付的附录里，不占正文
    # 每一节都要有「吉凶依据」与「限度」，否则就不像报告了
    assert text.count("吉凶依据：") >= 6
    assert text.count("限度：") >= 6


def test_evidence_appendix_keeps_five_sections(ben):
    from lib import narrative

    text = "\n".join(narrative.evidence_appendix(ben.subject))
    for mark in ("P1 取用神", "P2 盘面事实", "P4 应期（区间）", "P5 依据与反证", "**断语**", "成色"):
        assert mark in text, mark
    assert "agent 复核项" in text


# ── 端到端：断语真的进了交付物 ──────────────────────────────────
def test_chart_report_contains_verdicts(tmp_path):
    out = tmp_path / "c"
    from conftest import cached_run
    r = cached_run("chart", ["scripts/chart.py"] + CHART_CMDS["本人"]
                   + ["--outdir", str(out)], out,
                   {"name": "本人", "cmds": CHART_CMDS["本人"]})
    assert r.returncode == 0, r.stderr[-1500:]
    report = (out / "本人_report.txt").read_text(encoding="utf-8")
    assert "【断语 · 剖析】" in report
    for topic in ("自身与性情", "求财", "事业", "感情"):
        assert f"══ {topic} · 吉凶：" in report, topic
    assert "事件候选：" in report and "吉凶依据：" in report
    step06 = (out / "06-断语与解读.md").read_text(encoding="utf-8")
    assert "══ " in step06 and "P1 取用神" in step06 and "P5 依据与反证" in step06
    assert "⛔ 待 agent 填写" not in step06     # 不再留空骨架
    data = json.loads((out / "chart-data.json").read_text(encoding="utf-8"))
    assert data["kind"] == "chart"


@pytest.mark.slow
def test_forecast_report_contains_verdicts_with_windows(tmp_path):
    out = tmp_path / "f"
    from conftest import cached_run
    r = cached_run("forecast", ["scripts/forecast.py"] + CHART_CMDS["本人"]
                   + ["--start-year", "2026", "--end-year", "2026",
                      "--outdir", str(out)], out,
                   {"name": "本人", "y0": 2026, "y1": 2026,
                    "cmds": CHART_CMDS["本人"]})
    assert r.returncode == 0, r.stderr[-1500:]
    report = (out / "完整报告.txt").read_text(encoding="utf-8")
    assert "【断语 · 剖析】" in report
    assert "时间线：" in report and "事件候选：" in report
