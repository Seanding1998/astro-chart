"""v1.8.0：应期算法的**可复算算例**（原 `references/08` 第五节 §5.1.4／§5.2.3／§5.3.4 下沉）。

为什么把这些数字变成测试：它们是**确定性换算**——手算结果与引擎输出必须逐项吻合。
放在知识库里只能靠人读；放在测试里，口径一改（公式、起算点、速率）当场变红。

基线盘：`tests/baseline/charts/本人/本人_params.json`
（1990-01-20 09:20 +08:00，郑州；上升双鱼 3°46′；日生盘）。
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

    手算（`references/08` 原 §5.1.4）：2026-06-01 → age 36 → 第 1 宫 → 双鱼 → 木星；
    年界 2026-01-20 → 2027-01-20。
    """
    got = timing.profection(ben.subject, WHEN)
    assert got["age"] == 36, got
    assert got["house"] == 1, got
    assert got["sign"] == "Pis" and got["sign_cn"] == "双鱼", got
    assert got["lord"] == "Jupiter" and got["lord_cn"] == "木星", got
    assert str(got["year_start"])[:10] == "2026-01-20", got
    assert str(got["year_end"])[:10] == "2027-01-20", got


def test_month_lord_matches_hand_calculation(ben):
    """月限：整宫推进、生日为起点、月长＝年 ÷ 12 等分。

    手算：2026-01-20 → 06-01 共 132 天；132 ÷ (365/12) = 4.34 → 取整 4（对外第 5 个月）；
    双鱼起再推 4 宫 → 巨蟹 → 月亮。
    """
    got = timing.month_lord(ben.subject, WHEN)
    assert got["house"] == 5, got
    assert got["sign_cn"] == "巨蟹", got
    assert got["lord"] == "Moon" and got["lord_cn"] == "月亮", got


def test_firdaria_matches_hand_calculation(ben):
    """法达（阿布·马谢尔版）：日生序列；月亮段 36–45；段内某子段＝太阳。

    手算：36.36 岁 → 月亮段；该子段起止按引擎实际值核对。
    """
    got = timing.firdaria(ben.subject, WHEN)
    assert got["major_lord"] == "Moon", got
    assert got["sub_lord"] == "Sun", got
    assert str(got["sub_start"])[:10] == "2026-03-13", got
    assert str(got["sub_end"])[:10] == "2027-06-26", got


def test_solar_arc_engine_matches_independent_recompute(ben):
    """太阳弧：引擎给的弧必须等于「次限太阳 − 本命太阳」的独立复算（差 < 0.01°）。

    这条是本库的**口径自证**：引擎自述用的是真实太阳弧，这里用另一条路复算一遍去验证它，
    而不是采信它的自述。同时把三种算法并列，差 1° 以上足以错判月份。
    """
    got = timing.solar_arc_variants(ben.subject, YEAR)
    assert got["engine_matches_true"] is True, got
    assert abs(got["engine"] - 36.4071) < 0.001, got
    assert abs(got["true_from_progressed_sun"] - 36.4071) < 0.001, got
    # 另两种算法的差 ≥ 1°（1°/年 = 35.0；Naibod = 34.4977）——足以错判月份
    assert abs(got["one_degree_per_year"] - got["engine"]) > 1.0, got
    assert abs(got["naibod"] - got["engine"]) > 1.0, got
    # 弧率 = 弧 ÷ 年龄（2026 − 1990 = 36）：手算 1.0113°/年
    assert got["engine"] / 36 == pytest.approx(1.0113, abs=0.0005), got


def test_solar_arc_contact_windows_are_days_not_years(ben):
    """弧→时间：orb ÷ 弧率 × 365.2422 天（相对该年 1 月 1 日）。

    手算头一条：北交点刑火星 orb 0.1179° ≈ 43 天。
    判据用途：**窗口是「天」级**——这正是太阳弧能补次限（年级）与流年（日级）之间那一档的原因。
    """
    got = timing.solar_arc(ben.subject, YEAR, orb=1.0)
    assert got["arc"] == pytest.approx(36.4071, abs=0.001), got
    assert got["arc_per_year"] == pytest.approx(1.0113, abs=0.0005), got
    assert got["method_key"] == "true_solar_arc_longitude", got
    top = got["contacts"][0]
    assert (top["directed_cn"], top["aspect_cn"], top["natal_cn"]) == ("北交点", "刑", "火星"), top
    assert top["orb"] == pytest.approx(0.1179, abs=0.0002), top
    days = top["orb"] / got["arc_per_year"] * 365.2422
    assert 40 <= days <= 45, (top, days)
    # 接触点按 orb 升序（报告用法：先看最近的）
    orbs = [c["orb"] for c in got["contacts"]]
    assert orbs == sorted(orbs), orbs[:5]


def test_age_bands_constant_is_wired():
    """年龄量级（`references/03` §4.1 下沉）：常量必须在代码里，且关键行在。"""
    assert len(timing.AGE_BANDS) >= 14, len(timing.AGE_BANDS)
    saturn = timing.AGE_BANDS["土星回归（一/二/三次）"]
    assert "29.5" in saturn[1] and "29.46" in saturn[0], saturn
    assert "36–52" in timing.AGE_BANDS["冥王星刑（上弦）"][1]
