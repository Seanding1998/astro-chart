"""产物口径的机器看守（①⑧）。

起因：这次审计发现**同一份产物、同一个 orb 概念，在四个地方口径不同**，而且文档曾经写错：

- 本命相位用的是引擎默认 orb（三盘实测 本人 7.0575 / 叶 7.0888 / 张 6.2690°），**不是**合盘那套 8°/6°
- 合盘的半六合/梅花与主相位共用 6° 上限，比现代惯例（1–3°）宽 3–6 倍
- 流年 CSV 没有本命宫位/逆行/入相出相列，而 README 曾宣称「含入相/出相」
- 四轴的「运动」列是假值（占位速度 360°/天）；而且曾因 `abs()` 之后判 `< 0`，
  95 条跨盘相位的「运动」**全是「出相」**

这类问题「跑一遍慢测」发现不了：慢测只验输出没变，不验输出**对不对**。所以在这里把口径
钉死——代码常量、真实产物、文档三边必须一致，改任一边都会红。
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from conftest import SKILL_ROOT, TESTS_DIR       # noqa: E402

import forecast as forecast_mod                  # noqa: E402
from lib import contexts, exitcodes, report      # noqa: E402

SKILL_MD = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
README = (SKILL_ROOT / "README.md").read_text(encoding="utf-8")
CHARTS = TESTS_DIR / "baseline" / "charts"
FCST = TESTS_DIR / "baseline" / "forecast"
WHOS = ("本人", "叶", "张")


def _params(who: str) -> dict:
    return json.loads((CHARTS / who / f"{who}_params.json").read_text(encoding="utf-8"))


# ─────────────────── 流年 CSV 的列：代码 ↔ 真实产物 ↔ 文档 ───────────────────

def test_event_columns_are_the_documented_seven():
    assert forecast_mod.EVENT_COLUMNS == [
        "北京时间", "年", "月", "流年星", "相位", "本命点", "残余误差"]


def test_baseline_csv_header_matches_event_columns():
    """冻结的产物表头必须和相关代码一致（否则基线锁的是另一套东西）。"""
    for who in WHOS:
        p = FCST / f"{who}_2026_2028" / "流年相位.csv"
        with open(p, encoding="utf-8-sig", newline="") as fh:
            header = next(csv.reader(fh))
        assert header == forecast_mod.EVENT_COLUMNS, (who, header)


def test_docs_state_event_columns_verbatim():
    cols = ",".join(forecast_mod.EVENT_COLUMNS)
    assert cols in SKILL_MD, "SKILL.md 没写明流年 CSV 的列"
    assert cols in README, "README 没写明流年 CSV 的列"


def test_readme_transit_row_does_not_claim_movement_column():
    """回归：README 曾写「流年相位.csv（含 orb、入相/出相）」，实际没有那一列。

    正确写法是「明说不含」——所以这里查两件事：旧错话没了、新写法在。
    """
    assert "含 orb" not in README, "README 还在宣称流年 CSV 含 orb 之外的列"
    row = next(l for l in README.splitlines()
               if "流年相位.csv" in l and l.lstrip().startswith("|"))
    assert "残余误差" in row
    assert "不含" in row, row


def test_skill_md_says_transit_has_no_house_or_retrograde_column():
    assert "没有本命宫位列" in SKILL_MD
    assert "没有逆行列" in SKILL_MD


# ─────────────────── 本命相位：引擎默认系，不是 8°/6° ───────────────────

def test_natal_aspects_are_five_majors_only():
    for who in WHOS:
        types = {a["aspect"] for a in _params(who)["aspects"]}
        assert types <= {"conjunction", "opposition", "trine", "sextile", "square"}, \
            (who, types)
        assert "semi-sextile" not in types and "quincunx" not in types


def test_natal_aspect_orbs_are_wider_than_the_synastry_regime():
    """逐盘钉住实测最大 orb——这条把「本命不是 6°，也不是 8°」这件事钉死。

    实测值（基线三盘）：本人 7.0575、叶 7.0888、张 6.2690。
    如果哪天引擎换了默认口径，这里会红——那时必须同步 SKILL.md 的口径总表。
    （终审抓到过一版文档写成「三盘 7.06–7.09°」，把张盘的 6.27 漏掉了。）
    """
    expected = {"本人": 7.0575, "叶": 7.0888, "张": 6.2690}
    for who, want in expected.items():
        mx = max(a["orb"] for a in _params(who)["aspects"])
        assert abs(mx - want) < 0.01, f"{who}: 最大 orb {mx} != 实测 {want}"


# ─────────────────── 合盘与敏感性：8°/6°，次相位偏宽 ───────────────────

def test_synastry_orb_regime_and_minor_labels():
    assert (contexts.ORB_LUM, contexts.ORB_OTHER) == (8.0, 6.0)
    labels = {report.ASPECT_CN[k] for k, _ in contexts.MINOR}
    assert labels == {"半六合", "梅花"}, labels
    # 次相位与主相位共用同一上限 → 文档必须把它降级为「背景信息」
    assert "偏宽约 3–6 倍" in SKILL_MD
    assert "背景／缀合信息" in SKILL_MD


def test_sensitivity_no_longer_has_its_own_aspect_implementation():
    """v1.6.0（C14 / 审计 P0-1）：敏感性扫描**不许再自算一份相位表**。

    v1.5.0 这里用 `MAJOR_ASPECTS` + `contexts.ORB_LUM/ORB_OTHER`（8°/6°）自算，
    与引擎本命表（主相位 6°、六合 5°、日月 +1.5°）三盘全部对不上——多出来的条目
    被写进同一份 `01-本命盘.md`，与同文件的本命相位表直接矛盾。
    本测试守的是**架构约束**：删掉重复实现，比再写一条「口径一致」的规则管用。
    """
    src = (SKILL_ROOT / "scripts" / "lib" / "sensitivity.py").read_text(encoding="utf-8")
    assert "from lib.contexts import ORB_LUM, ORB_OTHER" not in src, \
        "敏感性扫描不该再持有自己的容许度常量（相位表已改为消费引擎结果）"
    assert "def _planet_aspects(" not in src, "自算相位表的实现必须删除"
    assert "_engine_planet_aspects" in src
    assert "dignity" in src, "必须改为消费引擎本命相位表（dignity._engine_aspects）"


def test_sensitivity_aspects_equal_engine_natal_aspects():
    """**两表集合相等**：敏感性的「时间无关相位」== 引擎本命相位表（C14 的硬断言）。"""
    from lib import dignity, sensitivity
    from lib.engine import NatalChart

    chart = NatalChart.from_birth(name="本人", date="1990-01-20", time="12:07",
                                  lat=34.7466, lng=113.6254, tz="Asia/Shanghai",
                                  city="彭泽", nation="CN", house_system="P")
    engine_pairs = {frozenset(p) for p in dignity._engine_aspects(chart.subject)}
    # 只比「行星×行星」（四轴相位随出生时间移动，敏感性扫描显式排掉它们）
    planet_pairs = {p for p in engine_pairs
                    if not any(x in sensitivity._ANGLE_NAMES for x in p)}
    engine_cn = {frozenset(report.POINT_CN.get(x, x) for x in p) for p in planet_pairs}
    sens = sensitivity._engine_planet_aspects(chart.subject)
    got = {frozenset({report.POINT_CN.get(a, a), report.POINT_CN.get(b, b)})
           for _orb, a, _asp, b in sens}
    assert len(sens) == len(planet_pairs), "两表条数必须相等"
    assert got == engine_cn, f"两表集合不同：多 {got - engine_cn}；少 {engine_cn - got}"


def test_skill_md_keeps_the_orb_regime_table():
    assert "各产物的相位口径" in SKILL_MD


# ─────────────────── 「运动」列：曾静默全错 ───────────────────

def test_movement_column_has_both_directions():
    """回归：`rate = abs(...)` 后判 `rate < 0` 恒为假 → 95 条全是「出相」。"""
    a = contexts.load_chart(CHARTS / "本人" / "本人_params.json", "本人")
    b = contexts.load_chart(CHARTS / "叶" / "叶_params.json", "叶")
    rows = contexts.cross_aspects(a, b)
    moves = {r["运动"] for r in rows}
    assert {"入相", "出相"} <= moves, f"运动列只有 {moves}"


def test_axis_rows_movement_is_marked_unavailable():
    a = contexts.load_chart(CHARTS / "本人" / "本人_params.json", "本人")
    b = contexts.load_chart(CHARTS / "叶" / "叶_params.json", "叶")
    rows = contexts.cross_aspects(a, b)
    axis = [r for r in rows
            if r["A点"] in ("上升", "天顶") or r["B点"] in ("上升", "天顶")]
    assert axis, "样本里应该有四轴参与的相位"
    assert all(r["运动"] == contexts.MOVEMENT_NA for r in axis)
    # 反过来：给了方向的必须都是行星行
    for r in rows:
        if r["运动"] in ("入相", "出相"):
            assert r["A点"] not in ("上升", "天顶")
            assert r["B点"] not in ("上升", "天顶")


# ─────────────────── 次限：报告写的「3° 内」要用数据验 ───────────────────

def test_progression_header_claim_holds_for_baseline():
    text = (FCST / "张_2026_2028" / "完整报告.txt").read_text(encoding="utf-8")
    assert "次限与本命的关键相位（误差 3° 内" in text
    # v1.8.3：次限相位表由定宽文本改成 Markdown 表格 → 按行解析（`| 次限太阳 | 合 | 本命水星 | 0.35 |`）
    orbs = []
    for ln in text.splitlines():
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) == 4 and cells[0].startswith("次限") and cells[2].startswith("本命"):
            try:
                orbs.append(float(cells[3]))
            except ValueError:
                continue
    assert orbs, "基线报告里没有找到次限相位行"
    assert max(orbs) <= 3.0, f"报告声称 3° 内，实测最大 {max(orbs)}°"


# ─────────────────── 防线不许用 assert（python -O 会剥掉） ───────────────────

def test_overlay_guard_is_a_real_raise():
    src = (SKILL_ROOT / "scripts" / "lib" / "contexts.py").read_text(encoding="utf-8")
    assert "assert overlay_is_self_consistent" not in src
    assert "raise RuntimeError" in src
    assert "叠宫自检失败" in src


# ─────────────────── 退出码：一个码一个意思，且文档列出全部 ───────────────────

def test_exitcodes_are_distinct_with_agent_actions():
    assert (exitcodes.OK, exitcodes.FAIL, exitcodes.ENV, exitcodes.INPUT) == (0, 1, 2, 3)
    for code in (exitcodes.FAIL, exitcodes.ENV, exitcodes.INPUT):
        assert exitcodes.AGENT_ACTION[code].strip()
        assert exitcodes.MEANING[code].strip()


def test_skill_md_lists_every_exit_code():
    for label in ("0 OK", "1 FAIL", "2 ENV", "3 INPUT"):
        assert label in SKILL_MD, label
