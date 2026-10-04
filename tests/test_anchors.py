"""v1.8.0：**锚点**（库内指针）的语法边界与真实性。

知识库已不含外链与来源出处，「这条结论凭什么」只能靠锚点回答，所以锚点判据必须硬：
  1. 语法**宁窄勿滥**——`contexts.py:35-36`（行号区间）、`03-08 21:40`（月-日）、`I.17-18`（古籍章节）
     都不是锚点，不能被当成锚点（否则判据天天误报，然后就没人看）；
  2. 点号锚点 `NN-x.y` 与 `GK-nn` 必须**真的存在**；
  3. 段级引用（`§ n`）走 `resolve_section`，认 `## 第X节` 与 `## x.` 两种写法；
  4. 产物里每条断语都带锚点，且锚点全部可解析。
"""
from __future__ import annotations

import pytest

import check_release_consistency as crc
from conftest import SKILL_ROOT
from lib import anchors, verdicts


def test_anchor_grammar_ignores_line_ranges_and_dates():
    noise = ("常量见 `lib/contexts.py:35-36`；示例 03-08 21:40 成相；"
             "Ptolemy《Tetrabiblos》I.17-18；报告 12-31 那行；orb 1.15-18 不对")
    assert anchors.found(noise) == [], anchors.found(noise)


def test_anchor_grammar_accepts_dotted_and_gk():
    text = "结论见（锚点 09-3.3）、（锚点 04-6-6）与（锚点 GK-05）"
    assert anchors.found(text) == ["09-3.3", "04-6-6", "GK-05"]
    assert anchors.parse("09-3.3") == ("09", 3, 3)
    assert anchors.parse("GK-05") == ("GK", 5, None)
    assert anchors.parse("09-3") is None        # 裸形式不进语法（见模块注释）


@pytest.mark.parametrize("good", ["09-3.3", "09-4.0", "02-5.6", "02-5.5", "04-6-6", "07-7.9",
                                  "08-3.1", "10-3.4", "GK-01", "GK-08"])
def test_known_anchors_resolve(good):
    assert anchors.resolve(good), good


@pytest.mark.parametrize("bad", ["09-9.9", "99-1.1", "04-6-9", "GK-09", "00-9.1", "09-3"])
def test_bad_anchors_do_not_resolve(bad):
    assert not anchors.resolve(bad), bad


def test_section_resolver_accepts_chinese_section_headings():
    assert anchors.resolve_section("09", 4)      # `## 第四节 断语模板…`
    assert anchors.resolve_section("00", 5)      # `## 5. 写作与引用纪律`
    assert not anchors.resolve_section("09", 9)
    assert not anchors.resolve_section("99", 1)


def test_every_anchor_used_in_code_and_knowledge_base_resolves():
    bad = []
    for p in sorted((SKILL_ROOT / "scripts").rglob("*.py")):
        if p.name != "anchors.py":
            bad += [f"{p.name}:{a}" for a in anchors.problems(p.read_text(encoding="utf-8"))]
    for p in sorted((SKILL_ROOT / "references").rglob("*.md")):
        bad += [f"{p.name}:{a}" for a in anchors.problems(p.read_text(encoding="utf-8"))]
    assert bad == [], bad


def test_rule_index_sources_resolve():
    got = crc.index_report()
    assert got["problems"] == [], got["problems"]
    assert got["counts"]["GK"] == 8, got["counts"]


def test_every_topic_has_five_block_anchors():
    for t in verdicts.TOPICS:
        keys = [k for k, _a in t.anchors]
        assert keys == ["P1", "P2", "P3", "P4", "P5"], (t.key, keys)
        for _k, a in t.anchors:
            assert anchors.resolve(a), (t.key, a)


def test_rendered_verdicts_carry_resolvable_anchors():
    from lib.engine import NatalChart
    p = SKILL_ROOT / "tests" / "baseline" / "charts" / "张" / "张_params.json"
    subject = NatalChart.from_params(p).subject
    md = "\n".join(verdicts.render(verdicts.build(subject), markdown=True))
    plain = "\n".join(verdicts.render(verdicts.build(subject), markdown=False))
    for text in (md, plain):
        assert "锚点" in text
        found = anchors.found(text)
        assert found, "断语里必须带锚点"
        assert anchors.problems(text) == [], anchors.problems(text)
