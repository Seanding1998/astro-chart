"""古典技法层（lib/dignity.py）的验收测试。

覆盖两类：
1. **与古典事实对照**：宫主星取法、本质尊贵/损害、埃及界、三分性主星 —— 用已知的
   星座事实断言，而不是「跑一遍不报错」。
2. **与引擎交叉核对**：引擎 `MutualReceptionsFactory` 判出的庙/旺双向互容，本模块必须
   全部包含（本模块是它的超集：多出三分性/界/面三档与单向接纳）。
"""
from pathlib import Path

import pytest

from lib import dignity
from lib.engine import NatalChart

ROOT = Path(__file__).resolve().parent.parent
CHARTS = {n: ROOT / "tests" / "baseline" / "charts" / n / f"{n}_params.json"
          for n in ("本人", "叶", "张")}


@pytest.fixture(scope="module")
def ben() -> NatalChart:
    return NatalChart.from_params(CHARTS["本人"])


# ── 1. 宫主星取法 ────────────────────────────────────────────────
def test_house_rulers_have_twelve_rows(ben):
    rows = dignity.house_rulers(ben.subject)
    assert [r["house"] for r in rows] == list(range(1, 13))
    for r in rows:
        assert r["ruler_house"] in range(1, 13), r
        assert r["classical_cn"] and r["classical_cn"] != "—"


def test_classical_vs_modern_rulers(ben):
    """只有天蝎/水瓶/双鱼两套不同（火↔冥、土↔天、木↔海）。"""
    rows = {r["house"]: r for r in dignity.house_rulers(ben.subject)}
    assert rows[1]["classical"] == "Venus" and rows[1]["same_ruler"] is True   # 1宫头金牛
    assert rows[7]["classical"] == "Mars" and rows[7]["modern"] == "Pluto"     # 7宫头天蝎
    assert rows[10]["classical"] == "Saturn" and rows[10]["modern"] == "Uranus"  # 10宫头水瓶
    assert rows[11]["classical"] == "Jupiter" and rows[11]["modern"] == "Neptune"  # 11宫头双鱼
    diff = [h for h, r in rows.items() if not r["same_ruler"]]
    assert sorted(diff) == [7, 10, 11]


def test_house_ruler_is_whole_sign_cusp_ruler(ben):
    """宫主星必须取「宫头所在星座」的古典庙主（主星限也用这条）。"""
    from kerykeion.dignities.rulers import get_domicile_ruler

    for r in dignity.house_rulers(ben.subject):
        sign = {"金牛": "Tau", "双子": "Gem", "巨蟹": "Can", "狮子": "Leo",
                "处女": "Vir", "天秤": "Lib", "天蝎": "Sco", "射手": "Sag",
                "摩羯": "Cap", "水瓶": "Aqu", "双鱼": "Pis", "白羊": "Ari"}[r["sign_cn"]]
        assert r["classical"] == get_domicile_ruler(sign)


# ── 2. 本质尊贵与损害 ─────────────────────────────────────────────
def test_essential_dignity_and_harm(ben):
    rows = {e["planet"]: e for e in dignity.essential_rows(ben.subject)}
    assert rows["Sun"]["sign_cn"] == "水瓶" and rows["Sun"]["harm"] == ["陷"]
    assert rows["Saturn"]["sign_cn"] == "白羊" and rows["Saturn"]["harm"] == ["落"]
    venus = rows["Venus"]
    assert venus["sign_cn"] == "摩羯"
    assert "triplicity" in venus["levels"] and "term" in venus["levels"]
    # 本质分只算尊贵档位；总分 = 本质分 + Lilly 的互容加分（金星是旺级互容 → +4）
    assert venus["score_essential_only"] == (
        dignity.LEVEL_WEIGHT["triplicity"] + dignity.LEVEL_WEIGHT["term"])
    assert venus["score"] == venus["score_essential_only"] + venus["mutual_reception_bonus"]


def test_harm_of_is_not_domicile_check():
    """「陷」的判据是『与本庙宫相对』，不是『入庙』——写反过一次。"""
    assert dignity.harm_of("Sun", "Aqu") == ["陷"]
    assert dignity.harm_of("Sun", "Leo") == []
    assert dignity.harm_of("Moon", "Cap") == ["陷"]
    assert dignity.harm_of("Mercury", "Vir") == []
    assert dignity.harm_of("Saturn", "Ari") == ["落"]
    assert dignity.harm_of("Venus", "Pis") == []      # 旺宫不是损害
    assert dignity.harm_of("Uranus", "Aqu") == []     # 现代行星不判尊贵


def test_outer_planets_have_no_dignity():
    for name in ("Uranus", "Neptune", "Pluto", "Chiron"):
        assert dignity.dignity_of(name, "Aqu", 10.0, True) == []


def test_egyptian_terms_spot_check():
    """埃及界抽查（与标准 Egyptian bounds 一致）。"""
    assert dignity.term_ruler("Aqu", 5) == "Mercury"
    assert dignity.term_ruler("Aqu", 26) == "Saturn"
    assert dignity.term_ruler("Gem", 20) == "Mars"
    assert dignity.term_ruler("Cap", 25) == "Saturn"
    assert dignity.term_ruler("Leo", 3) == "Jupiter"


def test_dorothean_triplicity_lords():
    assert dignity.triplicity_lords("Ari", True) == {"day": "Sun", "night": "Jupiter",
                                                    "participating": "Saturn"}
    assert dignity.triplicity_lords("Can", True) == {"day": "Venus", "night": "Mars",
                                                     "participating": "Moon"}
    assert dignity._triplicity_lord_at("Ari", True) == "Sun"     # 日生用日主
    assert dignity._triplicity_lord_at("Ari", False) == "Jupiter"  # 夜生用夜主


# ── 3. 偶然状态 ──────────────────────────────────────────────────
def test_accidental_tags(ben):
    tags = dignity.accidental_tags(ben.subject, "Venus")
    assert any("宫" in t for t in tags)          # 角/续/果
    assert "逆行" in tags                        # 本人金星逆行（基线事实）
    sun_tags = dignity.accidental_tags(ben.subject, "Sun")
    assert not any("太阳光束" in t or "燃烧" in t for t in sun_tags)  # 太阳自己不算


def test_angularity_mapping():
    assert dignity.angularity(1) == "角宫" and dignity.angularity(10) == "角宫"
    assert dignity.angularity(5) == "续宫"
    assert dignity.angularity(12) == "果宫"


def test_combust_uses_absolute_longitude_not_degree_in_sign(ben):
    """回归测试（真实 bug）：初版把「宫内度数」当黄经，导致火星/土星被误判为燃烧。

    本人盘：太阳绝对 309.04°；火星绝对 332.98°（相差 23.94°）、土星绝对 15.23°
    （相差 66.19°）——按宫内度数看却是 2.98 与 15.23，于是被误判成「燃烧」。
    """
    assert "燃烧（combust）" not in dignity.accidental_tags(ben.subject, "Mars")
    assert "燃烧（combust）" not in dignity.accidental_tags(ben.subject, "Saturn")
    assert dignity._abs_lon(ben.subject.mars) == pytest.approx(332.98, abs=0.05)
    assert dignity._pos_in_sign(ben.subject.mars) == pytest.approx(2.98, abs=0.05)
    # 月亮绝对 321.46° → 距太阳 12.42°：在光束内（≤15）但不燃烧（>8.5）
    moon_tags = dignity.accidental_tags(ben.subject, "Moon")
    assert "太阳光束内" in moon_tags and "燃烧（combust）" not in moon_tags


def test_aspect_between_defers_to_engine_aspect_table(ben):
    """回归测试（真实 bug）：相位判定必须与报告印的那张表同源。

    本人盘引擎相位表里有「月亮 合 木星」，没有「水星—土星」；初版自算 8° 口径会把
    水星—土星判成「刑/合」（因用宫内度数），与报告自相矛盾。
    """
    assert dignity._aspect_between(ben.subject, "Moon", "Jupiter") == "合"
    assert dignity._aspect_between(ben.subject, "Mercury", "Saturn") is None
    engine_pairs = dignity._engine_aspects(ben.subject)
    assert frozenset({"Moon", "Jupiter"}) in engine_pairs


def test_reception_operational_matches_engine_aspects(ben):
    """凡判为「生效」的接纳，其相位必须真的在引擎相位表里（不许自说自话）。"""
    engine_pairs = set(dignity._engine_aspects(ben.subject))
    for item in dignity.receptions(ben.subject)["mutual"] + dignity.receptions(ben.subject)["one_way"]:
        pair = frozenset({item["located"], item["receiver"]})
        assert item["operational"] == (pair in engine_pairs), item


# ── 4. 接纳与互容 ────────────────────────────────────────────────
def test_reception_direction_is_located_then_receiver(ben):
    """金星在摩羯（土星的庙、火星的旺）→ 被土星与火星接纳。"""
    assert "domicile" in dignity.reception_levels(ben.subject, located="Venus", receiver="Saturn")
    assert "exaltation" in dignity.reception_levels(ben.subject, located="Venus", receiver="Mars")
    # 反向也成立（火星在双鱼，金星在双鱼是旺）——所以这对是互容，不是单向
    assert dignity.reception_levels(ben.subject, located="Mars", receiver="Venus") != []


def test_harm_penalty_is_included_in_score(ben):
    """陷 −5 / 落 −4 必须计入总分（终审 🟡：原实现只算尊贵、不扣损害）。"""
    rows = {e["planet"]: e for e in dignity.essential_rows(ben.subject)}
    # 本人盘：太阳在水瓶＝陷且无尊贵档位 → 本质分 −5
    assert rows["Sun"]["harm"] == ["陷"]
    assert rows["Sun"]["score_essential_only"] == -5
    # 土星在白羊＝落 → −4（且无档位）
    assert rows["Saturn"]["harm"] == ["落"]
    assert rows["Saturn"]["score_essential_only"] == -4
    assert dignity.LILLY_HARM_PENALTY == {"陷": -5, "落": -4}
    # 总分 = 本质分（含扣分）＋ 互容加分
    for r in rows.values():
        assert r["score"] == r["score_essential_only"] + r["mutual_reception_bonus"], r


def test_mutual_receptions_include_engine_result(ben):
    """与引擎交叉核对：引擎判出的庙/旺互容，本模块必须全覆盖。"""
    from kerykeion.receptions import MutualReceptionsFactory

    ours = {frozenset((r["located"], r["receiver"]))
            for r in dignity.receptions(ben.subject)["mutual"]}
    engine = {frozenset((r.first_planet, r.second_planet))
              for r in MutualReceptionsFactory.from_subject(ben.subject).receptions}
    assert engine <= ours, f"漏掉引擎判出的互容: {engine - ours}"
    assert engine, "引擎应有互容（本人盘金星↔火星）"


def test_receptions_are_five_levels_and_one_way_exists(ben):
    rc = dignity.receptions(ben.subject)
    assert rc["mutual"] and rc["one_way"]
    for item in rc["mutual"] + rc["one_way"]:
        assert item["levels"] and set(item["levels"]) <= set(dignity.LEVEL_WEIGHT)
        assert item["strongest"] in item["levels"]
        assert item["located"] != item["receiver"]


def test_reception_exists_vs_operational_split(ben):
    """R1 调研：接纳「存在」只看尊贵；「生效」还要两星之间有相位——必须分两栏。"""
    rc = dignity.receptions(ben.subject)
    items = rc["mutual"] + rc["one_way"]
    assert all(i["exists"] is True for i in items)
    assert all(i["operational_requires_aspect"] is True for i in items)
    # 本人盘既有「有相位所以生效」的，也有「无相位所以不生效」的（两者都要出现才算分对了）
    assert any(i["operational"] for i in items), "应存在生效的接纳"
    assert any(not i["operational"] for i in items), "应存在不生效的接纳"
    for i in items:
        assert i["operational"] == (i["aspect_between"] is not None)
        assert i["nature_transfers_to_receiver"] is True


def test_lilly_mutual_reception_bonus(ben):
    """Lilly 的互容计分：庙互容 +5、旺互容 +4（只庙/旺级加），并计入总分。"""
    rows = {e["planet"]: e for e in dignity.essential_rows(ben.subject)}
    # 本人盘 太阳(水瓶)↔土星(白羊) 是庙+三分性互容 → 双方各 +5
    assert rows["Sun"]["mutual_reception_bonus"] == 5
    assert rows["Saturn"]["mutual_reception_bonus"] == 5
    assert rows["Sun"]["score"] == rows["Sun"]["score_essential_only"] + 5
    # 金星是旺+面互容 → 不算庙/旺级？旺级算：+4（金星被火星以旺接纳，火星也被金星以旺接纳）
    assert rows["Venus"]["mutual_reception_bonus"] >= 4
    assert dignity.LILLY_MR_BONUS == {"domicile": 5, "exaltation": 4}


def test_bonatti_outcome_ladder_upgrades_one_step():
    """有强接纳 → 档位上浮一档，且必须落在 Bonatti 给的**等价位**上。

    Bonatti 的原话是「六合有接纳 ≈ 三合无接纳」。所以档位必须把六合与三合分开、
    刑与冲分开——初版把它们同级，这条规则就名不副实（终审 🟠1）。
    """
    # 六合 + 接纳 == 三合 无接纳
    assert (dignity.outcome_ladder("sextile", ["domicile"])["adjusted_tier"]
            == dignity.outcome_ladder("trine", [])["base_tier"])
    # 刑 + 接纳 == 六合 无接纳
    assert (dignity.outcome_ladder("square", ["exaltation"])["adjusted_tier"]
            == dignity.outcome_ladder("sextile", [])["base_tier"])
    # 冲 + 接纳 == 刑 无接纳
    assert (dignity.outcome_ladder("opposition", ["domicile"])["adjusted_tier"]
            == dignity.outcome_ladder("square", [])["base_tier"])
    # 无强接纳时按相位本身定档
    assert dignity.outcome_ladder("square", [])["adjusted_tier"] == "刑相"
    assert dignity.outcome_ladder("trine", [])["adjusted_tier"] == "三合"
    assert dignity.outcome_ladder("square", [])["strong_reception"] is False
    # 只有界/面级 → 不算强接纳，不上浮
    assert dignity.outcome_ladder("square", ["term"])["adjusted_tier"] == "刑相"
    # 三合 + 接纳 → 封顶在合相档（不越界）
    assert dignity.outcome_ladder("trine", ["domicile"])["adjusted_tier"] == "合相"


def test_declared_school_systems_are_explicit():
    """流派口径不许藏在代码里：三分性/界/截夺宫的采用版本都要可断言。"""
    assert dignity.TRIPLICITY_SYSTEM == "dorothean"   # 托勒密水象不同，属分歧
    assert dignity.TERMS_SYSTEM == "egyptian"         # 引擎只有埃及界
    assert dignity.INTERCEPTION_WEAKENS is False      # 传统文献不支持「截夺削弱说」
    assert dignity.RECEPTION_OPERATIONAL_REQUIRES_ASPECT is True


def test_summary_runs_on_all_three_charts():
    for name, path in CHARTS.items():
        c = NatalChart.from_params(path)
        s = dignity.summary(c.subject)
        assert len(s["house_rulers"]) == 12, name
        assert len(s["essential"]) == 7, name
        assert set(s["receptions"]) == {"mutual", "one_way"}, name
