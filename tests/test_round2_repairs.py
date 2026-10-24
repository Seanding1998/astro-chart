"""v1.27 第二轮修复（N1–N14）的行为回归。

覆盖：源 07 ↔ 派生 JSON ↔ HTML 一致性、finding 编号契约、畸形 confirmation、
正文内部指令清理、三限能力声明、角色重合措辞、四轴跨 0° 敏感性、锚点结构与
继续深测命令保留实际流派/宫制。
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from lib import layers, narrative, render_classical, report_render as rr
from lib import birth_sensitivity as bs
from lib.engine import NatalChart
from conftest import SKILL_ROOT


def _failing_07() -> str:
    return ("## 独立审查结论\n\n- verdict: FAIL\n- reviewer: 甲\n"
            "- reviewed_at: 2026-10-23T11:00:00+08:00\n"
            "- findings: F1 S2 scripts/lib/frames.py:310：方向错误\n"
            "- remediated: F1 已修\n- final_status: PASS\n")


def _minimal_rd(review: dict | None) -> dict:
    return {"steps": {"07": {"file": "07-独立校验.md"}}, "meta": {"review": review}}


# ── N2：源记录 / 派生 JSON / HTML 一致性 ─────────────────────────────
def test_review_source_errors_accepts_consistent_rebuild(tmp_path):
    d = tmp_path
    text = _failing_07()
    (d / "07-独立校验.md").write_text(text, encoding="utf-8")
    rd = _minimal_rd(rr._parse_review(text))
    assert rr.review_source_errors(rd, d) == []


def test_review_source_errors_blocks_json_only_tamper(tmp_path):
    """只改报告数据.json 的 review（07 仍是 FAIL）必须被识别。"""
    d = tmp_path
    text = _failing_07()
    (d / "07-独立校验.md").write_text(text, encoding="utf-8")
    tampered = copy.deepcopy(rr._parse_review(text))
    tampered.update({"verdict": "PASS", "final_status": "",
                     "reviewer": "独立审查者甲",
                     "reviewed_at": "2026-10-23T11:00:00+08:00"})
    errors = rr.review_source_errors(_minimal_rd(tampered), d)
    assert errors and "不一致" in errors[0]


def test_review_source_errors_blocks_07_changed_without_rebuild(tmp_path):
    d = tmp_path
    text = _failing_07()
    (d / "07-独立校验.md").write_text(text, encoding="utf-8")
    rd = _minimal_rd(rr._parse_review(text))
    # 模拟 07 事后被改、报告数据未重建：源与派生必须不一致
    (d / "07-独立校验.md").write_text(text.replace("- verdict: FAIL", "- verdict: PASS"),
                                      encoding="utf-8")
    assert rr.review_source_errors(rd, d)


def test_review_source_errors_old_products_without_07_are_not_broken(tmp_path):
    """没有 07 的旧产物不因缺源文件被动加错；仍由状态校验按数据契约处理。"""
    rd = _minimal_rd({"verdict": "PASS", "reviewer": "甲",
                      "reviewed_at": "2026-10-23T11:00:00+08:00"})
    assert rr.review_source_errors(rd, tmp_path) == []


def test_html_review_errors_badge_mismatch_and_valid():
    review = {"verdict": "FAIL", "final_status": "PASS", "reviewer": "甲",
              "reviewed_at": "2026-10-23T11:00:00+08:00",
              "findings": ["F1 S2 问题"], "remediated": ["F1 已修"]}
    rd = {"meta": {"review": review}}
    bad = ('<span class="badge badge-review">终审：已通过</span>'
           '<p>独立审查原始结论：FAIL</p>')
    # 新契约要求完整面板同源；旧桩只含标题，不能作为有效面板。
    good = ('<span class="badge badge-review-pending">终审：待确认修正</span>'
            + rr._review_panel(rd))
    assert rr.html_review_errors(rd, bad)
    assert rr.html_review_errors(rd, good) == []


# ── N5：畸形 confirmation 类型不能崩溃 ──────────────────────────────
@pytest.mark.parametrize("conf", [[], [1, 2], "PASS", 42, {"items": "bad"}])
def test_confirmation_non_dict_types_block_without_crashing(conf):
    review = {"verdict": "FAIL", "final_status": "PASS", "reviewer": "甲",
              "reviewed_at": "2026-10-23T11:00:00+08:00",
              "findings": ["F1 S2 问题"], "remediated": ["F1 已修"],
              "confirmation": conf}
    errors, _ = rr._validate_review({"meta": {"review": review}}, stage="delivery")
    assert errors
    assert rr._review_state(review) == "待确认修正"


# ── N4：F 编号唯一 + 逐项覆盖 ──────────────────────────────────────
def test_finding_id_contract_and_confirmation_coverage():
    base = {"verdict": "FAIL", "final_status": "PASS", "reviewer": "甲",
            "reviewed_at": "2026-10-23T11:00:00+08:00",
            "remediated": ["F1 已修"],
            "confirmation": {"status": "PASS", "reviewer": "甲",
                             "confirmed_at": "2026-10-23T12:00:00+08:00",
                             "items": [{"id": "F1", "status": "PASS", "evidence": "重算"}]}}
    ok = {**base, "findings": ["F1 S2 问题（另见 F2 的定义）"]}
    assert rr._validate_review({"meta": {"review": ok}}, stage="delivery")[0] == []
    missing = {**base, "findings": ["F1 S2 a", "F2 S2 b"]}
    assert rr._validate_review({"meta": {"review": missing}}, stage="delivery")[0], \
        "F2 未被 confirmation 覆盖时不得通过"
    dup = {**base, "findings": ["F1 S2 a", "F1 S2 b"]}
    assert rr._validate_review({"meta": {"review": dup}}, stage="delivery")[0]


# ── N11：HTML 内部锚点结构 ─────────────────────────────────────────
def test_html_anchor_errors():
    assert rr._html_anchor_errors('<a href="#a">x</a><div id="a"></div>') == []
    assert rr._html_anchor_errors('<a href="#missing">x</a>')


# ── N9：角色重合 ≠ 两宫共主 ────────────────────────────────────────
def test_role_overlap_wording_distinguishes_shared_ruler(monkeypatch):
    """同主→两宫共主；只是上升主兼任第一象征星→角色重合。"""
    monkeypatch.setattr(narrative, "_shared_ruler", lambda _s, _st: True)
    monkeypatch.setattr(narrative.vd, "_strength", lambda _st: (0, []))
    # 真两宫共主：两条主星是同名星
    _g, why = narrative._grade(None, None,
                               [("Venus", {}, ""), ("Venus", {}, "")],
                               None, False, [])
    assert any("两宫共主" in w for w in why)
    # 角色重合：两条主星不同，只是第一条正是上升宫主
    _g, why = narrative._grade(None, None,
                               [("Venus", {}, ""), ("Jupiter", {}, "")],
                               None, False, [])
    text = "；".join(why)
    assert "兼任第一象征星" in text
    assert "两宫共主" not in text


# ── N8：三限声明 ───────────────────────────────────────────────────
def test_tertiary_is_declared_self_developed_not_unwired():
    assert not any("三限" in x for x in layers.NOT_IMPLEMENTED_ENGINE)
    assert any("三限" in x for x in layers.SELF_DEVELOPED_ENGINE)
    assert any("已自研接入" in x for x in layers.SELF_DEVELOPED_ENGINE)


# ── N14：四轴跨 0° 偏移 + 旧结果兼容 ──────────────────────────────
def test_angle_delta_handles_wraparound():
    assert abs(bs.angle_delta(359.0, 1.0) - (-2.0)) < 1e-9
    assert abs(bs.angle_delta(1.0, 359.0) - 2.0) < 1e-9
    assert abs(bs.max_angle_span([359.0, 0.0, 1.0]) - 2.0) < 1e-9


def _sensitivity_result(with_angle_fields: bool) -> dict:
    angles = {"ASC 上升": 190.0, "MC 天顶": 100.0, "DSC 下降": 10.0, "IC 天底": 280.0}
    scenarios = []
    for off in (-15, 0, 15):
        s = {"offset_minutes": off, "asc_sign": "Lib", "angles": dict(angles),
             "engine_houses": {}, "whole_sign_houses": {}, "engine_rulers": [],
             "whole_sign_rulers": [], "aspects": []}
        scenarios.append(s)
    result = {"status": "computed", "scenario_minutes": [-15, 0, 15],
              "user_time_uncertainty": None, "scenarios": scenarios,
              "changed": {"asc_sign": False, "engine_houses": False,
                          "whole_sign_houses": False, "engine_rulers": False,
                          "whole_sign_rulers": False, "angles": True,
                          "angle_axes": ["ASC 上升"], "aspect_membership": False}}
    if with_angle_fields:
        result["angle_span"] = {"ASC 上升": 2.0, "MC 天顶": 0.0,
                                "DSC 下降": 2.0, "IC 天底": 0.0}
        for s in scenarios:
            s["angle_offset_from_base"] = {"ASC 上升": 0.0, "MC 天顶": 0.0,
                                           "DSC 下降": 0.0, "IC 天底": 0.0}
    return result


def test_sensitivity_markdown_reports_axes_and_marks_old_missing():
    md = bs.markdown(_sensitivity_result(True))
    assert "DSC 下降" in md and "IC 天底" in md and "四轴偏移" in md
    old = bs.markdown(_sensitivity_result(False))
    assert "未记录" in old


# ── N12：继续深测命令保留实际参数/流派/宫制 ─────────────────────
def test_guide_commands_keep_actual_tradition_and_house_system():
    ctx = {"name": "叶", "date": "1995-03-06", "time": "20:15",
           "lat": 29.7954, "lng": 119.68732, "tz": "Asia/Shanghai",
           "tradition": "dual", "house_system": "K"}
    text = layers.guide_md(kind="forecast", start_year=2026, end_year=2029,
                           cmd_context=ctx)
    assert "--tradition dual" in text and "--house-system K" in text
    assert "--lat 29.7954" in text and "--lng 119.68732" in text
    assert "--tz Asia/Shanghai" in text
    for line in text.splitlines():
        if "scripts/chart.py --name 叶 --date 1995-03-06" in line:
            assert "--city" not in line


# ── N10：附论口径说明与实际表格一致 ───────────────────────────────
def test_appendix_whole_sign_wording_is_kind_aware():
    from lib import frames
    old = frames.get_tradition()
    try:
        frames.set_tradition("dual")
        chart_ap = layers.appendix_md(params={"birth": {}, "config": {}},
                                      kind="chart", version="test")
        forecast_ap = layers.appendix_md(params={"birth": {}, "config": {}},
                                         kind="forecast", version="test")
    finally:
        frames.set_tradition(old)
    assert "本命表（01）追加整宫宫位列" in chart_ap
    assert "本命表（01）追加整宫宫位列" not in forecast_ap
    assert "整宫归属见" in forecast_ap


# ── N3：真实 07 格式：冒号/文件名 + confirmation 单行 JSON ─────────
def test_real_review_payload_with_confirmation_line():
    conf = {"status": "PASS", "reviewer": "甲",
            "confirmed_at": "2026-10-23T12:00:00+08:00",
            "items": [{"id": "F1", "status": "PASS", "evidence": "重算：310 行方向正确"}]}
    md = ("## 独立审查结论\n- verdict: FAIL\n- reviewer: 甲\n"
          "- reviewed_at: 2026-10-23T11:00:00+08:00\n"
          "- findings: F1 S2 scripts/lib/frames.py:310–311：中文冒号也在正文里。\n"
          "- remediated: F1 修正：见 scripts/lib/frames.py:310。\n"
          "- final_status: PASS\n"
          f"- confirmation: {json.dumps(conf, ensure_ascii=False)}\n"
          "\n### 独立核查范围与证据\n\nA完整性：正文。\n")
    rv = rr._parse_review(md)
    assert rv["findings"] == ["F1 S2 scripts/lib/frames.py:310–311：中文冒号也在正文里。"]
    assert rv["remediated"] == ["F1 修正：见 scripts/lib/frames.py:310。"]
    assert rv["confirmation"]["items"][0]["id"] == "F1"
    assert rr._review_state(rv) == "已通过"
    assert rr._validate_review({"meta": {"review": rv}}, stage="delivery")[0] == []


# ── F4：失物索引不再把月亮写成主判断依据 ─────────────────────────
def test_lost_index_matches_natal_rulers_not_horary_moon():
    desc = dict((name, why) for name, _houses, why in render_classical.TEMPLATE_KEYS)["失物"]
    assert "主象征＝月亮" not in desc
    assert "提问时刻盘" in desc and "本命" in desc


# ── F5/N6：模板与门禁说明 ─────────────────────────────────────────
def test_review_template_has_reviewer_and_confirmation_fields():
    text = "\n".join(rr._review_section_template())
    for mark in ("- reviewer:", "- confirmation:", "confirmation.reviewer", "items"):
        assert mark in text, mark


def test_delivery_gate_note_is_shared_by_three_entries():
    for name in ("chart.py", "forecast.py", "synastry.py"):
        src = (SKILL_ROOT / "scripts" / name).read_text(encoding="utf-8")
        assert "DELIVERY_GATE_NOTE" in src, name


def test_verdict_body_has_no_executor_instructions():
    ben = NatalChart.from_params(SKILL_ROOT / "tests" / "baseline" / "charts" / "本人"
                                 / "本人_params.json")
    text = "\n".join(narrative.verdict_body(ben.subject))
    for bad in ("agent 复核项", "防假读门禁", "供人话层解读用", "两套技法同指"):
        assert bad not in text, bad
