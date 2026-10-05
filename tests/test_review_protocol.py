"""v1.8.6（子代理实跑 A1/B4/B5/Q1）：审查协议的机器行为。

子代理实跑暴露的问题：单轮制下 `verdict` 只能停在 FAIL，而 `remediated` 根本不参与渲染；
结论小节还会出现两份互相冲突的 verdict；`remediated` 的缩进续行被丢掉。
这组测试把这些行为固化成判据。
"""
from __future__ import annotations

# report_render 从 tests/conftest.py 已把 scripts 加入 sys.path
from lib import report_render as rr


def _review(md: str) -> dict:
    return rr._parse_review(md)


def test_final_status_is_the_gate_while_verdict_stays_a_snapshot():
    """原始 verdict 可为 FAIL；闸门读 `final_status`（修正后状态）。"""
    rv = _review("## 独立审查结论\n\n- verdict: FAIL\n- final_status: PASS（有保留）\n")
    errors, warnings = rr._validate_review({"meta": {"review": rv}})
    assert errors == []
    assert all("未审查" not in w for w in warnings), warnings
    assert rv["verdict"] == "FAIL" and rv["final_status"] == "PASS（有保留）"


def test_fail_without_final_status_gets_a_pointer():
    """只有 FAIL、又没写 final_status → 提示补写（而不是让人以为审查白做）。"""
    rv = _review("## 独立审查结论\n\n- verdict: FAIL\n- remediated: 已逐条修正\n")
    _errors, warnings = rr._validate_review({"meta": {"review": rv}})
    assert any("final_status" in w for w in warnings), warnings


def test_review_section_must_appear_exactly_once():
    """两份结论小节会造成冲突 verdict → 直接报错。"""
    rv = _review("## 独立审查结论\n\n- verdict: PASS\n\n## 独立审查结论\n\n- verdict: FAIL\n")
    errors, _w = rr._validate_review({"meta": {"review": rv}})
    assert errors and "只许一份" in errors[0], errors


def test_remediated_and_findings_keep_continuation_lines():
    """缩进的编号续行必须收进同一个条目（B5）。"""
    rv = _review("## 独立审查结论\n\n- verdict: FAIL\n"
                 "- remediated: 第一条修正\n  1）细节 A\n  2）细节 B\n"
                 "- remediated: 第二条修正\n- findings: S1 某问题\n  续行说明\n")
    assert rv["remediated"] == ["第一条修正 1）细节 A 2）细节 B", "第二条修正"]
    assert rv["findings"] == ["S1 某问题 续行说明"]


def test_review_panel_renders_both_states():
    """HTML 面板要同时渲染原始结论与修正后状态（不能只留一个）。"""
    rv = _review("## 独立审查结论\n\n- verdict: FAIL\n- final_status: PASS（有保留）\n"
                 "- remediated: 已逐条修正\n")
    html = rr._review_panel({"meta": {"review": rv}})
    assert "独立审查原始结论" in html and "FAIL" in html
    assert "修正后状态" in html and "PASS（有保留）" in html
    assert "已逐条修正" in html


# ── Q1：人话层必须交代不确定性 ────────────────────────────────────────────

def _plain_errors(human: str) -> list[str]:
    draft = "- （已触发〔ruler_retrograde〕）反复、先得后失"
    md = ("### 测试\n\n**人话解读**：" + human
          + "\n\n#### 底稿（脚本生成：判据、强度算式与锚点）\n" + draft + "\n")
    return rr._validate_plain_layer({"md_full": {"06": md}})[0]


def test_plain_layer_must_state_uncertainty():
    body = "这条线反复、先得后失的节奏已经触发（逆行），按此改写；本条是盘象材料。"
    assert any("不确定" in e for e in _plain_errors(body)), "缺撤回说明时要拦"
    ok = body + "出生时间误差超过 ±15 分钟时，本条整体撤回。"
    assert not [e for e in _plain_errors(ok) if "不确定" in e], "有了撤回说明就不该拦"
