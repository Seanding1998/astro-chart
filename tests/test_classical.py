"""v1.12.0 古典判定层的验收测试（`lib/classical.py` + `lib/solar_return.py`）。

两类：
1. **判据层**（用桩盘 + monkeypatch）：sect 的入派/出派与 hayz 三层、围攻的「两颗凶星、分列两侧、
   无吉星救应」、东西方的定义方向、气质取点——这些都要能**逐条对上 references/11–14**，
   而不是「跑一遍不报错」。
2. **引擎接线**（用基线盘）：Almuten 与引擎 `dominants` 同源、月亮空亡与引擎 `void_of_course_moon`
   同源、太阳返照盘确实回到本命太阳黄经——本库是引擎的接线方，不是自算方。
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from lib import classical as cl
from lib import returns as sr_mod
from lib.engine import NatalChart

ROOT = Path(__file__).resolve().parent.parent
CHARTS = {n: ROOT / "tests" / "baseline" / "charts" / n / f"{n}_params.json"
          for n in ("本人", "叶", "张")}
SIGNS = ("Ari", "Tau", "Gem", "Can", "Leo", "Vir", "Lib", "Sco", "Sag", "Cap", "Aqu", "Pis")
HOUSES_EN = ("First", "Second", "Third", "Fourth", "Fifth", "Sixth", "Seventh",
             "Eighth", "Ninth", "Tenth", "Eleventh", "Twelfth")


@pytest.fixture(autouse=True)
def _engine_doctrine():
    """本文件用**桩盘**测判据层，桩盘是按「引擎 orb 相位表 + 7° 在体」那套写的。

    v1.20.0 起默认流派是 `dual`（古典层按整宫相位、在体＝同星座），桩盘的合成角度
    并不满足「同星座」，于是围攻用例会换含义。所以这里把本模块钉在 `modern`
    —— **测的是现代那一套判据**；古典那一套（同座在体、整宫相位）另有
    `tests/test_tradition.py::test_besiegement_classical_doctrine_uses_same_sign`。
    """
    from lib import frames as _fr

    _fr.set_tradition(_fr.TRADITION_MODERN)
    yield
    _fr.set_tradition(_fr.DEFAULT_TRADITION)


@pytest.fixture(scope="module")
def ben() -> NatalChart:
    return NatalChart.from_params(CHARTS["本人"])


# ── 桩盘：判据层要能精确控制角度与宫位 ─────────────────────────────
def _pt(lon: float, house: int | None = None, speed: float = 1.0,
        retro: bool = False) -> SimpleNamespace:
    lon = lon % 360.0
    return SimpleNamespace(abs_pos=lon, position=lon % 30.0,
                           sign=SIGNS[int(lon // 30)],
                           house=(f"{HOUSES_EN[house - 1]}_House" if house else None),
                           speed=speed, retrograde=retro)


def _stub(*, is_day: bool, lons: dict, houses: dict | None = None,
          speeds: dict | None = None) -> SimpleNamespace:
    houses = houses or {}
    speeds = speeds or {}
    fields = {}
    for key, field in (("Sun", "sun"), ("Moon", "moon"), ("Mercury", "mercury"),
                       ("Venus", "venus"), ("Mars", "mars"),
                       ("Jupiter", "jupiter"), ("Saturn", "saturn")):
        fields[field] = _pt(lons.get(key, 0.0), houses.get(key),
                            speeds.get(key, 1.0))
    fields["ascendant"] = _pt(lons.get("Ascendant", 0.0), 1)
    fields["medium_coeli"] = _pt(lons.get("Medium_Coeli", 0.0), 10)
    fields["pars_fortunae"] = _pt(lons.get("Pars_Fortunae", 0.0), 2)
    fields["is_diurnal"] = is_day
    fields["name"] = "桩盘"
    fields["iso_formatted_local_datetime"] = "2000-01-01T00:00:00+08:00"
    return SimpleNamespace(**fields)


# ── ① Sect ───────────────────────────────────────────────────────
def test_sect_membership_matches_references_11():
    """日盘：入派＝太阳/木星/火星；出派＝月亮/金星/土星；水星无固定派系。"""
    day = cl.sect_state(_stub(is_day=True, lons={}))
    rows = {r["planet"]: r for r in day["planets"]}
    assert day["sect"] == "日盘" and day["sect_light"] == "Sun"
    assert [p for p, r in rows.items() if r["in_sect"] is True] == \
        ["Sun", "Mars", "Jupiter"]
    assert [p for p, r in rows.items() if r["in_sect"] is False] == \
        ["Moon", "Venus", "Saturn"]
    assert rows["Mercury"]["in_sect"] is None
    assert day["in_sect_benefic_cn"] == "木星" and day["in_sect_malefic_cn"] == "火星"

    night = cl.sect_state(_stub(is_day=False, lons={}))
    nrows = {r["planet"]: r for r in night["planets"]}
    assert night["sect"] == "夜盘" and night["sect_light"] == "Moon"
    assert [p for p, r in nrows.items() if r["in_sect"] is True] == \
        ["Moon", "Venus", "Saturn"]
    assert night["in_sect_benefic_cn"] == "金星" and night["in_sect_malefic_cn"] == "土星"


def test_hayz_requires_planet_in_its_own_sect_chart():
    """hayz 的第一要件是**行星与盘同派**。

    回归点：初版把「盘级」写成「所有行星都满足」，于是**日盘的上方月亮**也拿到 hayz——
    与古典定义正好相反（夜派行星在日盘本就出派）。这里两向都锁死。

    ⚠ v1.20.0：第③层「半球」改为**几何判**（黄经落在 DSC→ASC 弧内），不再看宫号
    （宫号判只在象限制等价，整宫制下会把 hayz 判反——见 `tests/test_tradition.py`）。
    所以桩盘必须把**上升点度数**摆到与 `houses` 自洽的位置，否则「house=4」与
    「几何上在地平线下」会互相矛盾。这里 ASC 取 180°（天秤 0）：
    地平线上＝黄经 [0°, 180°)，于是 220°（月亮）与 200°（太阳）在下、130°（木星）在上，
    与注释里的 houses 一一对应。
    """
    # 夜盘 + 月亮在天蝎（阴性、下方）+ 太阳也在下方 → 得宗派 hayz
    night = cl.sect_state(_stub(is_day=False, lons={
        "Moon": 220.0, "Sun": 200.0, "Jupiter": 130.0, "Ascendant": 180.0},
        houses={"Moon": 4, "Sun": 3, "Jupiter": 10}))
    moon = {r["planet"]: r for r in night["planets"]}["Moon"]
    assert moon["polarity_ok"] is True and moon["hemisphere_ok"] is True
    assert moon["sect_matches_chart"] is True and moon["hayz"] is True

    # 同一颗月亮放到日盘（上方）：出派 + 不满足① → 不是 hayz
    # ASC 取 0°：地平线上＝黄经 [180°, 360°)，月亮 220° 在上方（与 houses={Moon:8} 自洽）
    day = cl.sect_state(_stub(is_day=True, lons={"Moon": 220.0, "Sun": 200.0,
                                                 "Ascendant": 0.0},
                              houses={"Moon": 8, "Sun": 9}))
    moon_day = {r["planet"]: r for r in day["planets"]}["Moon"]
    assert moon_day["sect_matches_chart"] is False
    assert moon_day["hayz"] is False
    assert "Moon" not in day["hayz"]


def test_mercury_hayz_is_not_applicable():
    """水星无固定派系：hayz 是「不适用」，不能写成 False（那是「不合格」）。"""
    rows = {r["planet"]: r for r in cl.sect_state(_stub(is_day=True, lons={}))["planets"]}
    assert rows["Mercury"]["hayz"] is None
    assert "水星" in rows["Mercury"]["hayz_note"]


# ── ② Almuten / 生命主 ───────────────────────────────────────────
def test_almuten_matches_engine_almuten_figuris(ben):
    from kerykeion.dominants import DominantsFactory

    got = cl.almuten(ben.subject)
    eng = DominantsFactory.from_subject(ben.subject, strategy="almuten_figuris",
                                        include_score_breakdown=True).model_dump()
    assert got["winner"] == eng["dominant_planet"]
    assert {s["planet"]: s["score"] for s in got["scores"]} == \
        {p["name"]: float(p["score"]) for p in eng["planets"]}


def test_almuten_uses_five_hylegiacal_places(ben):
    """五生命点＝太阳/月亮/上升/福点/出生前朔望（references/12 §2）。"""
    got = cl.almuten(ben.subject)
    assert got["places"] == ["Sun", "Moon", "Ascendant", "Pars_Fortunae", "Syzygy"]
    assert "出生前朔望" in got["places_cn"]
    # 每个生命点上的得分合计＝该星的必然尊贵总分（只含 place 类，不含附加项）
    tally: dict[str, float] = {}
    for b in got["breakdown"]:
        if b["category"] == "place":
            tally[b["planet"]] = tally.get(b["planet"], 0.0) + b["points"]
    for s in got["scores"]:
        assert tally.get(s["planet"], 0.0) == pytest.approx(s["score"]), s


def test_lord_of_geniture_tally_is_reviewable(ben):
    got = cl.lord_of_geniture(ben.subject)
    pts = {t["planet"]: t["points"] for t in got["tally"]}
    manual = 0.0
    for place in got["per_point"]:
        for h in place["hits"]:
            manual += h["points"]
    assert sum(pts.values()) == pytest.approx(manual)
    if got["leader"]:
        assert pts[got["leader"]] == max(pts.values())


# ── ③ 围攻 ───────────────────────────────────────────────────────
def test_besiegement_two_malefics_on_both_sides(monkeypatch):
    monkeypatch.setattr(cl, "aspect_map", lambda subject: {})
    s = _stub(is_day=True, lons={"Jupiter": 100.0, "Mars": 95.0, "Saturn": 105.0})
    got = cl.besiegement(s)
    assert [b["planet"] for b in got["besieged"]] == ["Jupiter"]
    sides = {f["planet"]: f["side"] for f in got["besieged"][0]["flankers"]}
    assert sides == {"Mars": "西侧", "Saturn": "东侧"}
    assert got["besieged"][0]["verdict"] == "围攻（无吉星救应）"
    assert got["besieged_planets"] == ["Jupiter"]


def test_besiegement_same_side_is_not_siege(monkeypatch):
    """常见误判：两颗凶星都在同一侧（不是夹持）→ 不算围攻（references/13 §4）。"""
    monkeypatch.setattr(cl, "aspect_map", lambda subject: {})
    s = _stub(is_day=True, lons={"Jupiter": 100.0, "Mars": 95.0, "Saturn": 97.0})
    assert cl.besiegement(s)["besieged"] == []


def test_besiegement_single_malefic_is_not_siege(monkeypatch):
    monkeypatch.setattr(cl, "aspect_map", lambda subject: {})
    s = _stub(is_day=True, lons={"Jupiter": 100.0, "Mars": 95.0, "Saturn": 200.0})
    assert cl.besiegement(s)["besieged"] == []


def test_besiegement_relief_by_benefic_ray(monkeypatch):
    """有吉星射线插入 → 降为「受困但可解」，不再算「无救应的围攻」。"""
    monkeypatch.setattr(cl, "aspect_map", lambda subject: {})
    s = _stub(is_day=True, lons={"Jupiter": 100.0, "Mars": 95.0, "Saturn": 105.0,
                                 "Venus": 98.0})
    got = cl.besiegement(s)
    item = got["besieged"][0]
    assert item["relief"] and item["is_besieged"] is False
    assert item["verdict"] == "受困但可解（有吉星射线）"
    assert got["besieged_planets"] == []


def test_two_benefics_aid(monkeypatch):
    monkeypatch.setattr(cl, "aspect_map", lambda subject: {})
    s = _stub(is_day=True, lons={"Jupiter": 100.0, "Mars": 200.0, "Saturn": 300.0,
                                 "Moon": 100.0, "Venus": 95.0})
    # 月亮被金星（西侧 5°）与木星（东侧 0°）夹住 → 援助
    assert [a["planet"] for a in cl.besiegement(s)["aided"]] == ["Moon"]


def test_besiegement_reports_form_and_sect_escalation(monkeypatch):
    """形态（体围/光围/混合围）与 sect 升级/缓和都要有字段（研查口径见 references/13 §1）。"""
    monkeypatch.setattr(cl, "aspect_map",
                        lambda subject: {frozenset({"Jupiter", "Saturn"}): {
                            "p1": "Jupiter", "p2": "Saturn", "aspect": "trine",
                            "orb": 3.0, "movement": "Applying"}})
    # 木星被火星（在体 5°）与土星（在光线：引擎相位表）夹住 → 混合围
    s = _stub(is_day=False, lons={"Jupiter": 100.0, "Mars": 95.0, "Saturn": 190.0},
              houses={"Jupiter": 9, "Mars": 5, "Saturn": 7})
    item = cl.besiegement(s)["besieged"][0]
    assert item["form"] == "混合围"
    # 夜盘里土星入派、火星出派 → 同时有缓和与升级标记
    assert item["sect_relief"] is True and item["sect_escalation"] is True
    assert "火星" in item["out_of_sect_flankers_cn"]
    assert "各家不一" in cl.besiegement(s)["variants"]


def test_besiegement_light_form(monkeypatch):
    monkeypatch.setattr(cl, "aspect_map", lambda subject: {
        frozenset({"Jupiter", "Mars"}): {"p1": "Jupiter", "p2": "Mars",
                                         "aspect": "square", "orb": 4.0,
                                         "movement": "Separating"},
        frozenset({"Jupiter", "Saturn"}): {"p1": "Jupiter", "p2": "Saturn",
                                           "aspect": "square", "orb": 4.0,
                                           "movement": "Applying"}})
    s = _stub(is_day=True, lons={"Jupiter": 100.0, "Mars": 190.0, "Saturn": 280.0})
    assert cl.besiegement(s)["besieged"][0]["form"] == "光围"


# ── ⑤ 东方/西方与速度 ────────────────────────────────────────────
def test_orientality_direction_follows_sun():
    """东方＝黄经**落后**于太阳（先于太阳东升）；西方＝黄经在太阳之前。"""
    s = _stub(is_day=True, lons={"Sun": 0.0, "Moon": 350.0, "Venus": 10.0,
                                 "Mars": 170.0, "Jupiter": 190.0},
              speeds={"Moon": 13.0, "Venus": 1.2, "Mars": 0.7, "Jupiter": 0.1})
    rows = {r["planet"]: r for r in cl.orientality(s)["rows"]}
    assert rows["Sun"]["oriental"] is None                     # 太阳是基准
    assert rows["Moon"]["oriental"] is True                    # 落后 10°
    assert rows["Venus"]["oriental"] is False                  # 领先 10°
    assert rows["Jupiter"]["oriental"] is True                 # 落后 10°（另一侧）
    assert rows["Mars"]["oriental"] is False


def test_speed_points_follow_lilly_table():
    """Lilly 偶然尊贵表：偏快 +2、偏慢 −2、常速与逆行不加（逆行另计 −2）、留按 −2。"""
    s = _stub(is_day=True, lons={"Mars": 10.0, "Moon": 20.0, "Jupiter": 30.0},
              speeds={"Mars": 0.9, "Moon": 4.0, "Jupiter": 0.1})
    rows = {r["planet"]: r for r in cl.orientality(s)["rows"]}
    assert rows["Mars"]["motion"] == "fast" and rows["Mars"]["lilly_speed_points"] == 2.0
    assert rows["Moon"]["motion"] == "slow" and rows["Moon"]["lilly_speed_points"] == -2.0
    assert rows["Jupiter"]["lilly_speed_points"] in (2.0, -2.0, 0.0)
    # 「留」不单列，本库按 −2；逆行那栏另计，所以逆行时速度计分归 0（不重复扣）
    assert cl.LILLY_STATIONARY_POINTS["stationary"] == -2.0
    assert cl.LILLY_STATIONARY_POINTS["stationary_retrograde"] == 0.0
    # 平均日行表只作核对：与引擎的判定方向一致（月亮 4°/日 < 13.18 → 慢）
    assert cl.MEAN_DAILY_MOTION["Moon"] > cl.MEAN_DAILY_MOTION["Saturn"]


# ── ⑥ 月亮空亡 ───────────────────────────────────────────────────
def test_void_of_course_matches_engine(ben):
    from kerykeion.void_of_course_moon import VoidOfCourseMoonFactory

    got = cl.void_of_course(ben.subject)
    raw = ben.subject.model_dump()["iso_formatted_local_datetime"]
    y, mo, d = (int(x) for x in str(raw)[:10].split("-"))
    h, mi = (int(x) for x in str(raw)[11:16].split(":"))
    eng = VoidOfCourseMoonFactory.from_datetime(y, mo, d, h, mi,
                                                tz_str=ben.subject.tz_str)
    assert got["is_void_of_course"] == eng.is_void_of_course
    assert got["moon_sign_cn"] and got["next_sign_cn"]
    assert got["void_start_local"] and got["void_end_local"]
    if got["last_aspect"]:
        assert got["last_aspect"]["planet"] in ("Sun", "Mercury", "Venus",
                                                "Mars", "Jupiter", "Saturn")


# ── ⑧ 气质 ───────────────────────────────────────────────────────
def test_temperament_is_taken_from_ascendant():
    """主档取上升星座的四质（references/14 §2）；并显式声明不做「加总分」。"""
    s = _stub(is_day=True, lons={"Ascendant": 340.0,        # 双鱼
                                 "Sun": 10.0, "Moon": 100.0})
    got = cl.temperament(s)
    assert got["available"] is True
    assert got["primary_humor"] == "黏液质（phlegmatic）"    # 双鱼=冷+湿
    assert "上升 双鱼" in got["primary_basis"]
    assert got["asc_early"] is True                          # 10° < 15°
    assert "加总分" in got["forbidden"]
    assert got["supporting"] is not None and got["conflicting"] is not None


def test_temperament_unavailable_without_ascendant():
    s = _stub(is_day=True, lons={})
    s.ascendant = None
    got = cl.temperament(s)
    assert got["available"] is False and "撤回" in got["note"]


# ── ⑦ 太阳返照盘 ─────────────────────────────────────────────────
def test_solar_return_sun_returns_to_natal_longitude(ben):
    got = sr_mod.solar_return(ben.subject, 2027)
    sr_sun = next(p for p in got["planets"] if p["planet"] == "Sun")
    natal_sun = float(ben.subject.sun.abs_pos)
    assert abs(sr_sun["abs_pos"] - natal_sun) < 1e-3, (sr_sun["abs_pos"], natal_sun)
    assert got["local_datetime"].startswith("2027")
    assert got["sect"] in ("日盘", "夜盘")
    assert got["location_mode"] == "出生地（不重置）"


def test_solar_return_relocation_is_declared(ben):
    got = sr_mod.solar_return(ben.subject, 2027, relocate=(31.23, 121.47, "Asia/Shanghai"))
    assert got["location_mode"] == "重置到指定地点"
    assert got["location"]["tz"] == "Asia/Shanghai"


def test_solar_return_places_natal_planets_in_return_houses(ben):
    got = sr_mod.solar_return(ben.subject, 2027)
    assert len(got["natal_in_return"]) == 7
    for r in got["natal_in_return"]:
        assert 1 <= r["return_house"] <= 12, r
    for p in got["planets"]:
        assert 1 <= p["house"] <= 12, p
    assert sum(len(v) for v in got["quadrants"].values()) == len(got["planets"])


def test_solar_return_engine_matches_planetary_returns(ben):
    from kerykeion.planetary_returns import PlanetaryReturnFactory

    got = sr_mod.solar_return(ben.subject, 2028)
    f = PlanetaryReturnFactory(ben.subject, lng=float(ben.subject.lng),
                               lat=float(ben.subject.lat),
                               tz_str=str(ben.subject.tz_str), online=False)
    eng = f.next_return_from_date(2028, 1, 1, return_type="Solar")
    assert got["local_datetime"] == str(eng.iso_formatted_local_datetime)


def test_year_lord_crossing_lists_two_definitions(ben):
    """「年主」有两套口径（返照盘上升主星 / 主星限年主星），必须分别命名、不合并。"""
    sr = sr_mod.solar_return(ben.subject, 2027)
    assert sr["asc_ruler"] and sr["asc_ruler_cn"] != "—"
    crossed = sr_mod.year_lord_crossing(ben.subject, sr)
    assert crossed
    assert crossed["profection_lord"] and crossed["profection_lord_cn"]
    assert crossed["return_asc_ruler"] == sr["asc_ruler"]
    assert isinstance(crossed["same"], bool)
    assert "两套" in crossed["note"]
    block = "\n".join(sr_mod.render_block([{**sr, "year_lord": crossed}]))
    assert "返照盘上升主星" in block and "主星限年主星" in block


def test_lunar_return_moon_returns_to_natal_longitude(ben):
    """月返的定义：月亮回到本命月亮黄经的那一刻（与日返同一条判据的月级版本）。"""
    got = sr_mod.lunar_return(ben.subject, 2027, 3)
    assert got["kind"] == "lunar" and got["month"] == 3
    assert got["light"]["name"] == "Moon"
    assert abs(got["light"]["return_abs"] - got["light"]["natal_abs"]) < 1e-3
    assert got["local_datetime"].startswith("2027-03")
    assert got["sect"] in ("日盘", "夜盘")
    assert 1 <= got["natal_in_return"][0]["return_house"] <= 12


def test_lunar_returns_are_monthly_and_ordered(ben):
    a = sr_mod.lunar_return(ben.subject, 2027, 3)
    b = sr_mod.lunar_return(ben.subject, 2027, 4)
    assert a["local_datetime"] < b["local_datetime"]
    assert a["month"] == 3 and b["month"] == 4


def test_lunar_return_render_block_declares_methods(ben):
    rows = []
    for m in (1, 2):
        r = sr_mod.lunar_return(ben.subject, 2027, m)
        cross = sr_mod.month_lord_crossing(ben.subject, r)
        if cross:
            r["month_lord"] = cross
        rows.append(r)
    block = "\n".join(sr_mod.render_lunar_block(rows))
    assert "月亮返照盘（逐月）" in block
    assert "27.3 天" in block and "月限主星" in block
    assert "不下月度结论" in block
    assert "2027-01" in block and "2027-02" in block


def test_lunar_return_rejects_missing_month(ben):
    with pytest.raises(ValueError):
        sr_mod.lunar_return(ben.subject, 2027, None)      # type: ignore[arg-type]


# ── 报告段：口径必须印出来 ────────────────────────────────────────
def test_blocks_print_declared_methods(ben):
    from lib import render_classical

    judge = "\n".join(render_classical.judge_block(ben.subject))
    struct = "\n".join(render_classical.structure_block(ben.subject))
    for mark in ("hayz", "五生命点", "气质", "不做**冷热干湿加总分"):
        assert mark in judge, mark
    for mark in ("围攻", "传光", "月亮空亡", "东方"):
        assert mark in struct, mark
    assert "锚点 11-3.1 / 12-3.1 / 14-2.1" in judge
    assert "锚点 13-1.1 / 13-2.1 / 11-2.1 / 08-9.3" in struct
    # 七个古典行星各一行（表头 + 分隔行之后）
    assert judge.count("| 太阳 ") >= 1 and judge.count("| 土星 ") >= 1


def test_full_block_includes_new_sections(ben):
    from lib import render_classical

    text = "\n".join(render_classical.full_block(ben.subject, width=66,
                                                 bracket=False, include_timing=False))
    for title in (render_classical.TITLE_JUDGE, render_classical.TITLE_STRUCTURE,
                  render_classical.TITLE_HOUSE, render_classical.TITLE_TEMPLATE):
        assert title in text, title


def test_summary_degrades_per_item(monkeypatch, ben):
    """单项判失败只写该项的 error，不许把整盘带崩（硬规则 9：留痕，不静默）。"""
    monkeypatch.setattr(cl, "void_of_course",
                        lambda subject: (_ for _ in ()).throw(RuntimeError("boom")))
    got = cl.summary(ben.subject)
    assert "error" in got["void_of_course"] and "boom" in got["void_of_course"]["error"]
    assert "error" not in got["sect"]
