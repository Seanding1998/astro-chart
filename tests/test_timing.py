"""应期技法层（lib/timing.py）的验收测试。

关键原则：**不满足于「跑通」**——主星限用 `(age mod 12) + 1` 手算核对，太阳弧用
「1°/年 与 真实太阳弧」的区间夹逼，法达对周期表与日生顺序核对，主限核对 rate_key。
"""
from pathlib import Path

import pytest

from lib import timing
from lib.engine import CUSP_KEYS, NatalChart

ROOT = Path(__file__).resolve().parent.parent
BEN = ROOT / "tests" / "baseline" / "charts" / "本人" / "本人_params.json"


@pytest.fixture(scope="module")
def ben() -> NatalChart:
    return NatalChart.from_params(BEN)


# ── 主星限 ───────────────────────────────────────────────────────
def test_profection_matches_manual_formula(ben):
    """手算：年宫 = (age mod 12) + 1；主星 = 该宫头星座的古典庙主。"""
    from kerykeion.dignities.rulers import get_domicile_ruler

    for age in range(0, 12):
        p = timing.profection(ben.subject, f"{1998 + age}-06-01")
        assert p["age"] == age
        assert p["house"] == (age % 12) + 1, p
        sign = str(getattr(ben.subject, CUSP_KEYS[p["house"] - 1]).sign)
        assert p["lord"] == get_domicile_ruler(sign), p


def test_profection_year_bounds_are_birthday(ben):
    p = timing.profection(ben.subject, "2026-06-01")
    assert p["age"] == 28 and p["house"] == 5
    assert p["lord"] == "Mercury" and p["lord_cn"] == "水星"
    assert p["year_start"] == "2026-01-29" and p["year_end"] == "2027-01-29"


def test_month_lord_advances_one_house_per_month(ben):
    """月限：生日当天 = 年宫；满一个月（2026-03-01）进一宫；再满一月（2026-04-01）再进一宫。

    注意 2026-01-29 之后「一个月」的界是 2026-03-01（2 月没有 29 日），所以 02-28 仍属第 1 个月。
    """
    year_house = timing.profection(ben.subject, "2026-06-01")["house"]
    first = timing.month_lord(ben.subject, "2026-01-29")
    feb = timing.month_lord(ben.subject, "2026-02-28")
    mar = timing.month_lord(ben.subject, "2026-03-01")
    apr = timing.month_lord(ben.subject, "2026-04-01")
    assert first["house"] == year_house, "生日当天月限必须等于年宫"
    assert feb["house"] == year_house, "未满一个月仍属第一宫"
    assert mar["house"] == year_house % 12 + 1
    assert apr["house"] == (year_house + 1) % 12 + 1
    assert first["month_index"] == 1 and mar["month_index"] == 2


# ── 法达 ─────────────────────────────────────────────────────────
def test_firdaria_matches_classical_day_table(ben):
    """日生盘：太阳10 → 金星8 → 水星13 → 月亮9 → 土星11 → 木星12 → 火星7 → 北交3 → 南交2。"""
    from kerykeion.firdaria import FirdariaFactory

    m = FirdariaFactory.from_subject(ben.subject).model_dump()
    assert m["is_diurnal"] is True
    table = [(p["lord"], p["years"]) for p in m["periods"][:9]]
    assert table == [("Sun", 10), ("Venus", 8), ("Mercury", 13), ("Moon", 9),
                     ("Saturn", 11), ("Jupiter", 12), ("Mars", 7),
                     ("North_Node", 3), ("South_Node", 2)], table
    assert all(len(p["sub_periods"]) == 7 for p in m["periods"][:7])


def test_firdaria_current_period(ben):
    f = timing.firdaria(ben.subject, "2026-06-01")
    assert f["major_lord"] == "Mercury" and f["major_cn"] == "水星"   # 18–31 岁
    assert f["major_start"] <= "2026-06-01" < f["major_end"]
    assert f["sub_lord"] and f["sub_start"] <= "2026-06-01" < f["sub_end"]


# ── 太阳弧 ───────────────────────────────────────────────────────
def test_solar_arc_is_true_solar_arc_not_one_degree(ben):
    """真实太阳弧略大于 1°/年（实测 1.005–1.009），且明显大于 Naibod(0.9856)。"""
    arc_2026 = timing.solar_arc(ben.subject, 2026)["arc"]
    age = 2026 - 1998
    assert 27.5 < arc_2026 < 29.0, arc_2026
    assert 1.0 <= arc_2026 / age <= 1.03, arc_2026 / age
    assert timing.solar_arc(ben.subject, 2026)["method"] == "真实太阳弧"


def test_solar_arc_contacts_within_orb(ben):
    sa = timing.solar_arc(ben.subject, 2026, orb=1.0)
    assert sa["contacts"], "2026 年应有方向接触"
    for c in sa["contacts"]:
        assert 0.0 <= c["orb"] <= 1.0
        assert c["aspect"] in {"conjunction", "opposition", "square", "trine", "sextile"}
        assert c["directed_cn"] and c["natal_cn"]


# ── 黄道释放与主限 ───────────────────────────────────────────────
def test_zodiacal_releasing_passthrough(ben):
    zr = timing.zodiacal_releasing(ben.subject, "2026-06-01", lot="fortune", levels=2)
    assert zr["lot"] == "fortune" and zr["periods"]
    assert zr["lot_sign_cn"] == "双子"        # 本人福点在双子（基线事实）
    assert zr["periods"][0]["start"].startswith("1998")


def test_primary_directions_engine_passthrough(ben):
    pd = timing.primary_directions(ben.subject, max_years=80, start_year=27, end_year=30)
    assert pd, "27–30 岁之间应有主限方向"
    for r in pd:
        assert 27 <= r["years_after_birth"] <= 30
        assert r["rate_key"] == "ptolemy"     # 口径不许隐藏
        assert r["promissor_cn"] and r["significator_cn"]


# ── 汇总 ─────────────────────────────────────────────────────────
def test_timing_nodes_bundle_shape(ben):
    nodes = timing.timing_nodes(ben.subject, 2026, 2028)
    assert len(nodes["profection"]) == 3
    assert set(nodes["solar_arc_by_year"]) == {2026, 2027, 2028}
    assert nodes["firdaria"], "法达段不能为空"
    assert nodes["primary_directions"], "主限段不能为空"
    assert all(p["year_start"][:4] in {"2026", "2027", "2028"} for p in nodes["profection"])
