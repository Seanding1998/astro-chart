"""v1.8.6（子代理实跑 A1/B4/B5/Q1）：审查协议的机器行为。

子代理实跑暴露的问题：单轮制下 `verdict` 只能停在 FAIL，而 `remediated` 根本不参与渲染；
结论小节还会出现两份互相冲突的 verdict；`remediated` 的缩进续行被丢掉。
这组测试把这些行为固化成判据。
"""
from __future__ import annotations

from pathlib import Path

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
    md = ("### 测试\n\n**AI解读**：" + human
          + "\n\n#### 底稿（脚本生成：判据、强度算式与锚点）\n" + draft + "\n")
    return rr._validate_plain_layer({"md_full": {"06": md}})[0]


def test_plain_layer_must_state_uncertainty():
    body = "这条线反复、先得后失的节奏已经触发（逆行），按此改写；本条是盘象材料。"
    assert any("不确定" in e for e in _plain_errors(body)), "缺撤回说明时要拦"
    ok = body + "出生时间误差超过 ±15 分钟时，本条整体撤回。"
    assert not [e for e in _plain_errors(ok) if "不确定" in e], "有了撤回说明就不该拦"


# ── v1.8.8（验收跑盘实测）：五条工程问题的回归 ─────────────────────────────

_CARD_WITH_SCAFFOLD = """# 06

## 解读（人话层）

### 求财

**AI解读**：钱这条线靠自己搭桥，本命里没有自动送钱的机制，得主动去接；
体质偏弱、与环境的摩擦也比一般人大一些，所以前期以稳为主、别指望一次到位。
进项与支出都会在这两年里出现明显变化，具体决定请找持牌的专业人士一起看；
出生时间误差超过 ±15 分钟则本条整体撤回——这条线的判断全压在宫头上，宫头一移结论就变。

> **改写要求（LLM 必做）**
> 1. 不写元话语（不写「底稿」「判据」「成色」这类内部流程词）
> 2. 术语首次出现就地解释
>
> **术语对照（改写时用；不许直接抛行话）**
>
> | 行话 | 说人话 |
> |---|---|
> | 底稿 | 脚本给的原始依据 |
> | 成色 | 成事程度 |

#### 底稿（脚本生成：判据、强度算式与锚点）

- （已触发〔ruler_harm〕）体质偏弱或与环境的摩擦大
"""


def test_scaffold_in_first_card_is_not_treated_as_human_text():
    """**验收跑盘的阻断项**：首张卡里的「改写要求 + 术语对照」样板不是人写正文。

    旧实现只按 `#### 底稿` 切，于是样板里的「底稿/判据/成色」被当成禁语 → 一次 9 条假 error，
    `--validate` exit 1 把交付拦死。正文必须止于下一个标题、且不含引用块与表格。
    """
    from lib import report_render as rr

    errors, _w = rr._validate_plain_layer({"md_full": {"06": _CARD_WITH_SCAFFOLD}})
    # 关键是**不能因为样板里的「底稿/判据/成色」而报禁语**（旧实现一次报 9 条，把交付拦死）
    assert not any("内部流程词" in e for e in errors), errors
    # 正文里不该出现样板内容
    human = rr._card_human("\n> 引用块\n> | 表格 |\n正文一行\n\n#### 底稿（脚本生成）\n")
    assert human.strip() == "正文一行", human


def test_jargon_must_use_footnote_notes():
    """v1.24.0：术语说明走「正文 [n] + 卡末 **注释**」；括号夹注要被提醒改用注释。"""
    from lib import report_render as rr

    def warns(human: str) -> list[str]:
        md = ("### 求财\n\n**AI解读**：" + human
              + "\n\n#### 底稿（脚本生成：判据、强度算式与锚点）\n")
        return [w for w in rr._validate_plain_layer({"md_full": {"06": md}})[1]
                if "注释" in w or "括号夹注" in w]

    tail = "，这条线要靠自己搭桥，具体以专业人士意见为准，出生时间误差超 ±15 分钟则本条撤回。"
    noted = ("这一年主星限[1]指向互容[2]" + tail
             + "\n\n**注释**\n\n- [1] 主星限：按年推进的推运法\n"
               "- [2] 互容：两颗星互相落在对方家里\n")
    inline = "这一年主星限（按年推进的推运法）指向互容（两颗星互相落在对方家里）" + tail
    assert warns(noted) == [], warns(noted)
    assert warns(inline), "括号夹注要提示改用 [n]＋注释"


def test_skeleton_scan_ignores_quoted_placeholder_lines():
    """07 里**引用**旧占位行（blockquote）不算「骨架未填」，别报假警告。"""
    from lib import report_render as rr

    quoted = ("## 独立校验\n\n> 旧产物此处写着「⛔ 待 agent 完成」——本轮已补齐，原文留档。\n"
              + "补齐后的正文。" * 40)
    errs, warns = rr._validate_step_text({"steps": {"07": {"file": "07-独立校验.md"}},
                                          "md_full": {"07": quoted}})
    assert not any("底稿已生成" in w for w in warns), warns
    live = "## 独立校验\n\n- 门禁自检：⛔ 待 agent 完成：references 摘录\n" + "正文。" * 80
    errs2, warns2 = rr._validate_step_text({"steps": {"07": {"file": "07-独立校验.md"}},
                                            "md_full": {"07": live}})
    assert any("底稿已生成" in w for w in warns2), warns2


def test_fill_tool_uses_an_existing_exit_code():
    """`exitcodes` 只有 OK/FAIL/ENV/INPUT——写 `VERIFY` 会 AttributeError（验收跑盘实测）。"""
    src = (Path(__file__).resolve().parents[1] / "scripts" / "fill_plain_layer.py").read_text(
        encoding="utf-8")
    assert "return exitcodes.VERIFY" not in src          # 注释里会提到旧写法，只锁代码行
    assert "exitcodes.FAIL" in src


def test_age_band_uses_the_real_birthday():
    """生日在一月下旬：该年生日前仍算上一岁，生日当天才进位——分档边界取生日当天。"""
    from conftest import SKILL_ROOT
    from lib import narrative as n
    from lib.engine import NatalChart

    ch = NatalChart.from_params(SKILL_ROOT / "tests" / "baseline" / "charts" / "本人"
                                / "本人_params.json")
    # 基线盘是 1990-01-20：用同一颗 subject 换算出「生日在年内之后」的语义即可
    assert n._age_on(ch.subject, 2027, 1, 1) == 2027 - 1990 - 1      # 生日还没到
    assert n._age_on(ch.subject, 2027, 1, 20) == 2027 - 1990         # 生日当天
    assert n._age_on(ch.subject, 2027, 12, 31) == 2027 - 1990
