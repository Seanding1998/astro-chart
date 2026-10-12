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
        p = timing.profection(ben.subject, f"{1990 + age}-06-01")
        assert p["age"] == age
        assert p["house"] == (age % 12) + 1, p
        sign = str(getattr(ben.subject, CUSP_KEYS[p["house"] - 1]).sign)
        assert p["lord"] == get_domicile_ruler(sign), p


def test_profection_year_bounds_are_birthday(ben):
    p = timing.profection(ben.subject, "2026-06-01")
    assert p["age"] == 36 and p["house"] == 1
    assert p["lord"] == "Jupiter" and p["lord_cn"] == "木星"
    assert p["year_start"] == "2026-01-20" and p["year_end"] == "2027-01-20"


def test_month_lord_uses_equal_twelfths_from_birthday(ben):
    """月限口径（R4 调研定案）：生日为起点、整宫推进、**年 ÷ 12 等分**。

    生日 1990-01-20 → 2026 年界 2026-01-20 起：offset 0/30/61/92 天分别落在
    第 1/1/2/3 个月（每月长 ≈ 30.4 天），宫位逐年宫顺推。
    """
    year_house = timing.profection(ben.subject, "2026-06-01")["house"]
    cases = [("2026-01-20", 1, year_house), ("2026-02-19", 1, year_house),
             ("2026-02-20", 2, year_house % 12 + 1),
             ("2026-03-23", 3, (year_house + 1) % 12 + 1)]
    for day, idx, house in cases:
        m = timing.month_lord(ben.subject, day)
        assert m["month_index"] == idx, (day, m)
        assert m["house"] == house, (day, m)
        assert m["policy"] == "equal_twelfths"
    assert timing.month_lord(ben.subject, "2026-01-20")["month_index0"] == 0  # 与 Moira 对表


def test_month_lord_calendar_policy_is_available_as_contrast(ben):
    m = timing.month_lord(ben.subject, "2026-06-01", policy="calendar_month")
    assert m["policy"] == "calendar_month" and m["house"] in range(1, 13)


def test_profection_uses_whole_sign_not_placidus_cusp():
    """整宫口径（终审 🔴3）：年宫 = 上升星座顺推，**不是**该宫 Placidus 宫头的星座。

    用一张**有劫夺**的盘（哈尔滨 1980-06-15 14:30，45.75N/126.65E）：实测 12 年里有 6 年
    「整宫星座 ≠ 宫头星座」——旧实现照抄引擎的宫头口径，那些年份的年主星会直接错。
    """
    from lib.engine import NatalChart

    c = NatalChart.from_birth("劫夺测试", "1980-06-15", "14:30",
                              lat=45.75, lng=126.65, tz="Asia/Shanghai")
    sign_order = timing.SIGN_ORDER
    asc = str(c.subject.first_house.sign)
    differs, lord_differs = [], []
    for age in range(0, 12):
        p = timing.profection(c.subject, f"{1980 + age}-06-16")
        want = sign_order[(sign_order.index(asc) + age) % 12]
        assert p["sign"] == want, (age, p)          # 必须是整宫口径
        assert p["method"] == "whole_sign"
        if p["cusp_differs"]:
            differs.append(age)
            # 披露字段必须自洽：宫头口径给出的是另一个星座（主星可能碰巧相同，如
            # 摩羯/水瓶的庙主都是土星——所以不能断言主星必不同）
            assert p["engine_cusp_sign"] != p["sign"]
            if p["engine_cusp_lord_cn"] != p["lord_cn"]:
                lord_differs.append(age)
    assert len(differs) >= 3, f"这张盘应有多个年份整宫≠宫头，实测 {differs}"
    assert len(lord_differs) >= 3, f"其中应有多个年份年主星也不一致，实测 {lord_differs}"


def test_month_lord_uses_whole_sign_chain(ben):
    """月限同样按整宫链推进（不是宫头星座）。"""
    sign_order = timing.SIGN_ORDER
    asc = str(ben.subject.first_house.sign)
    m = timing.month_lord(ben.subject, "2026-03-01")
    assert m["method"] == "whole_sign"
    # 年宫偏移 = 该年年宫 − 1；2026 年为第 1 宫（36 岁），故偏移 0。写成 36（age）以
    # 与旧写法同构（36 ≡ 0 mod 12），避免硬编码「第几宫」。
    assert m["sign"] == sign_order[(sign_order.index(asc) + 36 + m["month_index0"]) % 12]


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
    assert f["major_lord"] == "Moon" and f["major_cn"] == "月亮"      # 36–45 岁
    assert f["major_start"] <= "2026-06-01" < f["major_end"]
    assert f["sub_lord"] and f["sub_start"] <= "2026-06-01" < f["sub_end"]


def test_solar_arc_engine_is_true_solar_arc(ben):
    """独立复算：真实太阳弧 = 次限太阳黄经 − 本命太阳黄经；必须与引擎弧值吻合。

    这一条是**对引擎口径的证明**，不是采信它的自述：若引擎其实用 1°/年 或 Naibod，
    这里会差 0.2°–0.7°（远超 0.01° 容差）。
    """
    v = timing.solar_arc_variants(ben.subject, 2026)
    assert v["engine_matches_true"] is True, v
    assert abs(v["engine"] - v["true_from_progressed_sun"]) < 0.01, v
    # 另两种算法确实不同（否则这条测试没有鉴别力）
    assert abs(v["engine"] - v["one_degree_per_year"]) > 0.05, v
    assert abs(v["engine"] - v["naibod"]) > 0.2, v
    assert v["method"] == "true_solar_arc_longitude" and v["measured_space"] == "黄经"


def test_declared_policies_are_explicit(ben):
    """口径不许藏在代码里：法达交点版本、太阳弧方法都要有可断言的常量。"""
    assert timing.FIRDARIA_NODE_POLICY == "abu_mashar"
    assert timing.SOLAR_ARC_METHOD == "true_solar_arc_longitude"
    assert abs(timing.NAIBOD_PER_YEAR - 0.98564733) < 1e-8


def test_firdaria_node_periods_have_no_sub_periods(ben):
    """阿布·马谢尔口径：交点段不分子周期（交点无庙宫，不参与行星轮值）。"""
    from kerykeion.firdaria import FirdariaFactory

    m = FirdariaFactory.from_subject(ben.subject).model_dump()
    nodes = [p for p in m["periods"] if "Node" in p["lord"]]
    assert nodes, "应有交点段"
    assert all(p["sub_periods"] == [] for p in nodes)
    assert [(p["lord"], p["years"]) for p in nodes][:2] == [("North_Node", 3), ("South_Node", 2)]


# ── 太阳弧 ───────────────────────────────────────────────────────
def test_solar_arc_is_true_solar_arc_not_one_degree(ben):
    """真实太阳弧略大于 1°/年（实测 1.005–1.012），且明显大于 Naibod(0.9856)。"""
    arc_2026 = timing.solar_arc(ben.subject, 2026)["arc"]
    age = 2026 - 1990
    assert 35.5 < arc_2026 < 37.0, arc_2026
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
    assert zr["lot_sign_cn"] == "射手"        # 本人福点在射手（基线事实）
    assert zr["periods"][0]["start"].startswith("1990")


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
