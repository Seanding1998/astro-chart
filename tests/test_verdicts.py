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

from lib import anchors, verdicts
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
    """v1.8.0：出处改成**库内锚点**（外链与来源出处已退役）——每条断语都必须带可解析锚点。"""
    md = "\n".join(verdicts.render(verdicts.build(ben.subject)))
    assert md.count("锚点") >= 6
    assert anchors.problems(md) == [], anchors.problems(md)
    assert len(anchors.found(md)) >= 5, anchors.found(md)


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
    """回归：曾经把「上升」写成宫主星所在星座（木星在巨蟹→写成上升巨蟹）。"""
    self_v = [v for v in verdicts.build(ben.subject) if v.topic.key == "self"][0]
    assert "上升双鱼" in self_v.reading
    assert "上升巨蟹" not in self_v.reading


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
    # 至少有一个主题出现「两套同指」窗口（本盘是 自身与性情 / 健康）
    assert any("年度背景叠加" in x
               for v in vs for x in v.p4), [v.p4 for v in vs]


def test_natal_only_says_no_timing_range(ben):
    vs = verdicts.build(ben.subject)          # 不给年份 = 本命盘产物
    assert all(any("本命盘" in x for x in v.p4) for v in vs)


def test_report_section_is_a_narrative_report(ben):
    """报告那一节必须是**剖析段落**：点行业、给吉凶等级、列事件候选，而不是证据清单。"""
    from lib import narrative

    lines = narrative.report_section(ben.subject, start_year=2026, end_year=2028)
    text = "\n".join(lines)
    assert "【断语 · 剖析】" in text
    assert "盘内强度：" in text and "事件候选" in text
    assert "行业清单（" in text               # 事业/财/学业会点行业
    assert "行业性质" in text                 # v1.8.6：清单与性质是两条独立输入
    assert "**" not in text                   # 报告是定宽纯文本，不许漏 markdown 标记
    assert "P1 取用神" not in text            # 五段式收在分层交付的附录里，不占正文
    # 每一节都要有「强度依据」与「限度」，否则就不像报告了
    assert text.count("强度依据：") >= 6
    assert text.count("限度：") >= 6


def test_evidence_appendix_keeps_five_sections(ben):
    from lib import narrative

    text = "\n".join(narrative.evidence_appendix(ben.subject))
    for mark in ("P1 取用神", "P2 盘面事实", "P4 应期（区间）", "P5 依据与反证", "**断语**", "成色"):
        assert mark in text, mark
    # N6：执行者内部指令不再进入证据附录/交付正文
    assert "agent 复核项" not in text
    assert "防假读门禁" not in text


# ── 端到端：断语真的进了交付物 ──────────────────────────────────
def test_chart_report_contains_verdicts(tmp_path):
    out = tmp_path / "c"
    from conftest import cached_run
    r = cached_run("chart", ["scripts/chart.py"] + CHART_CMDS["本人"]
                   + ["--outdir", str(out)], out,
                   {"name": "本人", "cmds": CHART_CMDS["本人"]})
    assert r.returncode == 0, r.stderr[-1500:]
    report = (out / "本人_report.md").read_text(encoding="utf-8")
    assert "【断语 · 剖析】" in report
    for topic in ("自身与性情", "求财", "事业", "感情"):
        assert f"══ {topic} · 盘内强度：" in report, topic
    assert "事件候选：" in report and "强度依据：" in report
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
    report = (out / "完整报告.md").read_text(encoding="utf-8")
    assert "【断语 · 剖析】" in report
    assert "时间线：" in report and "事件候选" in report


# ── v1.6.0（D11 / F-15、F-16）：行业定性与年龄分层 ──────────────────────

def test_industry_is_not_determined_when_mars_equals_venus(ben, monkeypatch):
    """火/金强度相等时**不作行业定性**（`references/09 §4.2` 的决断条件不成立）。

    v1.5.0 会硬造一个「火金相当所主的行当」并配上三组行业词，在求财/事业/学业三条线里
    逐字重复三次——这是「不许给无依据断语」的反面。
    """
    from lib import narrative

    subj = ben.subject          # 断语层吃的是引擎的原始 subject（不是 NatalChart 包装）
    topic = next(t for t in verdicts.TOPICS if t.key == "career")
    states = narrative._states(subj, topic)
    assert states, "测试盘应有主象征星"

    real_strength = narrative.vd._strength

    def fake_strength(st):
        # 让火星与金星强度**相等**（`_para_industry` 只读 mars/venus 两颗）
        if st.get("cn") in ("火星", "金星"):
            return (2, ["测试桩"])
        return real_strength(st)

    monkeypatch.setattr(narrative.vd, "_strength", fake_strength)
    lines = narrative._para_industry(subj, topic, states)
    text = "\n".join(lines)
    assert "不作行业定性" in text, text
    assert "火金相当" in text
    # 不许再出现「火金相当所主的行当」这种自造定性
    assert "火金相当所主的行当" not in text


def test_events_are_stratified_by_age():
    """事件候选按年龄段分层：70 岁不该读到「开始独立/跳槽转岗」（F-16）。"""
    from lib import narrative

    assert narrative._age_band(28) == "young"
    assert narrative._age_band(45) == "mid"
    assert narrative._age_band(70) == "senior"

    senior = narrative._events_for("career", 70)
    assert not any(("跳槽" in x) or ("自立门户" in x) for x in senior), senior
    assert any("跳槽" in x for x in narrative._events_for("career", 28))
    assert not any("开始独立" in x for x in narrative._events_for("self", 70))
    assert any("开始独立" in x for x in narrative._events_for("self", 28))
    assert senior != narrative._events_for("career", 45) != \
        narrative._events_for("career", 28)


# ── v1.8.6（子代理实跑 B1）：改判判据不许逼人逐字抄原句 ──────────────────────

def _plain_layer_errors(tmp_path, human: str, draft_line: str) -> list[str]:
    """造一份最小 06，跑 `_validate_plain_layer` 的改判检查。"""
    from lib import report_render as rr
    md = ("### 测试主题\n\n**AI解读**：" + human
          + "\n\n#### 底稿（脚本生成：判据、强度算式与锚点）\n" + draft_line + "\n")
    errs, _warns = rr._validate_plain_layer({"md_full": {"06": md}})
    return [e for e in errs if "改判" in e]


def test_triggered_falsify_accepts_semantic_rewrite(tmp_path):
    """**语义正确的改写必须通过**——这正是 B1 那个 bug 的反面。"""
    draft = "- （已触发〔ruler_harm〕）体质偏弱或与环境的摩擦大"
    got = _plain_layer_errors(tmp_path, "体质偏弱，与环境的摩擦也比一般人大一些，按此改写。", draft)
    assert got == [], got


def test_triggered_falsify_blocks_when_the_rewrite_ignores_it(tmp_path):
    """漏写或写反必须拦得住。"""
    draft = "- （已触发〔ruler_retrograde〕）反复、先得后失"
    got = _plain_layer_errors(tmp_path, "这条线整体不错，一次到位就稳了。", draft)
    assert got and "改判" in got[0], got


def test_triggered_falsify_legacy_line_without_key_is_tolerant(tmp_path):
    """旧产物（`（已触发）…` 没有条件键）也要宽容：不要求整句照抄。"""
    draft = "- （已触发）体质偏弱或与环境的摩擦大"
    assert _plain_layer_errors(tmp_path, "体质偏弱，与环境摩擦较大。", draft) == []
    assert _plain_layer_errors(tmp_path, "一切都会很顺利。", draft) != []


def test_every_falsify_condition_has_keywords():
    """每个反证条件都要有词表——否则判据会静默退化成「无法检查」。"""
    from lib import verdicts
    keys = {c for t in verdicts.TOPICS for c, _ in t.falsify}
    missing = sorted(k for k in keys if not verdicts.FALSIFY_KEYWORDS.get(k))
    assert missing == [], f"这些条件缺关键词：{missing}"


def test_draft_marks_triggered_conditions_with_their_key():
    """底稿里的「（已触发）」行必须带条件键（判据据此用确定词表）。"""
    from lib import verdicts
    from lib.engine import NatalChart
    from conftest import SKILL_ROOT
    ch = NatalChart.from_params(SKILL_ROOT / "tests" / "baseline" / "charts" / "本人"
                                / "本人_params.json")
    text = "\n".join(verdicts.render(verdicts.build(ch.subject)))
    for line in text.splitlines():
        if line.lstrip().startswith("- （已触发）"):
            raise AssertionError(f"还有不带条件键的旧写法：{line}")
    assert "（已触发〔" in text, "底稿里应有带条件键的已触发行"


# ── v1.8.7（回归遗留）：同一星座的行业清单只印一次 ─────────────────────────

def test_industry_list_printed_once_per_sign(ben):
    """求财/事业/学业常同宫主同星座——同一份 Lilly 表不许逐字印三遍。"""
    from lib import narrative

    text = "\n".join(narrative.report_section(ben.subject, start_year=2026, end_year=2028))
    full = text.count("照 Lilly 的星座行业表是")
    pointer = text.count("照的是同一份 Lilly 星座表")
    blocks = text.count("行业清单（")
    assert blocks == 3, f"三条线各要有一次「行业清单」字样（实得 {blocks}）"
    assert full + pointer == 3, f"清单 = 完整 {full} + 指路 {pointer}"
    import re
    signs = re.findall(r"行业清单（[^）]*只[^）]*）：(\S+?) →", text)
    assert full == len(set(signs)), f"只有**不同星座**才印完整清单（完整 {full}，星座 {signs}）"
    assert pointer >= 1, "至少有一条线要指路（本盘同星座）"


def test_jargon_must_use_footnote_notes():
    """v1.24.0：术语说明走「正文 [n] + 卡末 **注释**」（IEEE 式）；没标/没注释给 warning。"""
    from lib import report_render as rr

    def warns(human: str) -> list[str]:
        md = ("### 求财\n\n**AI解读**：" + human
              + "\n\n#### 底稿（脚本生成：判据、强度算式与锚点）\n")
        return [w for w in rr._validate_plain_layer({"md_full": {"06": md}})[1]
                if "注释" in w or "括号夹注" in w]

    bare = "这一年年主星走到互容的位置，土星接纳木星，主星限也指向它。" * 3
    noted = ("这一年主星限[1]走到互容[2]的位置，土星接纳[3]木星，主星限也指向它。" * 2
             + "\n\n**注释**\n\n- [1] 主星限：按年推进的推运法\n"
               "- [2] 互容：两颗星互相落在对方家里\n"
               "- [3] 接纳：一颗星落在另一颗星有尊贵的位置上\n")
    old_inline = ("这一年主星限（按年推进的推运法）走到互容"
                  "（两颗星互相落在对方家里）的位置。" * 3)
    assert warns(bare), "没标 [n]、没注释必须报"
    assert warns(noted) == [], warns(noted)
    assert warns(old_inline), "括号夹注要提醒改用 [n]＋注释"
