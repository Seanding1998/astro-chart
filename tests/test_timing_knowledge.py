"""v1.8.0：应期算法的**可复算算例**（原 `references/08` 第五节 §5.1.4／§5.2.3／§5.3.4 下沉）。

为什么把这些数字变成测试：它们是**确定性换算**——手算结果与引擎输出必须逐项吻合。
放在知识库里只能靠人读；放在测试里，口径一改（公式、起算点、速率）当场变红。

基线盘：`tests/baseline/charts/本人/本人_params.json`
（1990-01-20 12:07 +08:00，彭泽；上升金牛 19°28′；日生盘）。
"""
from __future__ import annotations

import pytest

from conftest import SKILL_ROOT
from lib import timing
from lib.engine import NatalChart

WHEN = "2026-06-01"
YEAR = 2026


@pytest.fixture(scope="module")
def ben():
    return NatalChart.from_params(SKILL_ROOT / "tests" / "baseline" / "charts" / "本人"
                                  / "本人_params.json")


def test_profection_matches_hand_calculation(ben):
    """主星限：年界＝生日；(age mod 12)+1 宫；被限星座从上升顺行数 (宫序号−1) 个；主星＝古典庙主。

    手算（`references/08` 原 §5.1.4）：2026-06-01 → age 28 → 第 5 宫 → 处女 → 水星；
    年界 2026-01-29 → 2027-01-29。
    """
    got = timing.profection(ben.subject, WHEN)
    assert got["age"] == 28, got
    assert got["house"] == 5, got
    assert got["sign"] == "Vir" and got["sign_cn"] == "处女", got
    assert got["lord"] == "Mercury" and got["lord_cn"] == "水星", got
    assert str(got["year_start"])[:10] == "2026-01-29", got
    assert str(got["year_end"])[:10] == "2027-01-29", got


def test_month_lord_matches_hand_calculation(ben):
    """月限：整宫推进、生日为起点、月长＝年 ÷ 12 等分。

    手算：2026-01-29 → 06-01 共 123 天；123 ÷ (365/12) = 4.04 → 取整 4（对外第 5 个月）；
    处女起再推 4 宫 → 摩羯 → 土星。
    """
    got = timing.month_lord(ben.subject, WHEN)
    assert got["house"] == 9, got
    assert got["sign_cn"] == "摩羯", got
    assert got["lord"] == "Saturn" and got["lord_cn"] == "土星", got


def test_firdaria_matches_hand_calculation(ben):
    """法达（阿布·马谢尔版）：日生序列；水星段 18–31；段内第 6 个子段＝太阳。

    手算：28.34 岁 → 水星段；偏移 10.34 年 ÷ (13/7 = 1.8571) = 5.57 → 索引 5 → 第 6 位＝太阳。
    """
    got = timing.firdaria(ben.subject, WHEN)
    assert got["major_lord"] == "Mercury", got
    assert got["sub_lord"] == "Sun", got
    assert str(got["sub_start"])[:10] == "2025-05-13", got
    assert str(got["sub_end"])[:10] == "2027-03-22", got


def test_solar_arc_engine_matches_independent_recompute(ben):
    """太阳弧：引擎给的弧必须等于「次限太阳 − 本命太阳」的独立复算（差 < 0.01°）。

    这条是本库的**口径自证**：引擎自述用的是真实太阳弧，这里用另一条路复算一遍去验证它，
    而不是采信它的自述。同时把三种算法并列，差 1° 以上足以错判月份。
    """
    got = timing.solar_arc_variants(ben.subject, YEAR)
    assert got["engine_matches_true"] is True, got
    assert abs(got["engine"] - 28.2339) < 0.001, got
    assert abs(got["true_from_progressed_sun"] - 28.2339) < 0.001, got
    # 另两种算法的差 ≥ 1°（1°/年 = 27.0；Naibod = 26.6125）——足以错判月份
    assert abs(got["one_degree_per_year"] - got["engine"]) > 1.0, got
    assert abs(got["naibod"] - got["engine"]) > 1.0, got
    # 弧率 = 弧 ÷ 年龄（2026 − 1998 = 28）：手算 1.0084°/年
    assert got["engine"] / 28 == pytest.approx(1.0084, abs=0.0005), got


def test_solar_arc_contact_windows_are_days_not_years(ben):
    """弧→时间：orb ÷ 弧率 × 365.2422 天（相对该年 1 月 1 日）。

    手算头两条：月亮六合金星 orb 0.0108° ≈ 4 天；北交点三合太阳 orb 0.0496° ≈ 18 天。
    判据用途：**窗口是「天」级**——这正是太阳弧能补次限（年级）与流年（日级）之间那一档的原因。
    """
    got = timing.solar_arc(ben.subject, YEAR, orb=1.0)
    assert got["arc"] == pytest.approx(28.2339, abs=0.001), got
    assert got["arc_per_year"] == pytest.approx(1.0084, abs=0.0005), got
    assert got["method_key"] == "true_solar_arc_longitude", got
    top = got["contacts"][0]
    assert (top["directed_cn"], top["aspect_cn"], top["natal_cn"]) == ("月亮", "六合", "金星"), top
    assert top["orb"] == pytest.approx(0.0108, abs=0.0002), top
    days = top["orb"] / got["arc_per_year"] * 365.2422
    assert 3 <= days <= 5, (top, days)
    # 接触点按 orb 升序（报告用法：先看最近的）
    orbs = [c["orb"] for c in got["contacts"]]
    assert orbs == sorted(orbs), orbs[:5]


def test_age_bands_constant_is_wired():
    """年龄量级（`references/03` §4.1 下沉）：常量必须在代码里，且关键行在。"""
    assert len(timing.AGE_BANDS) >= 14, len(timing.AGE_BANDS)
    saturn = timing.AGE_BANDS["土星回归（一/二/三次）"]
    assert "29.5" in saturn[1] and "29.46" in saturn[0], saturn
    assert "36–52" in timing.AGE_BANDS["冥王星刑（上弦）"][1]
