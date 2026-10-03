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
    assert venus["score"] == dignity.LEVEL_WEIGHT["triplicity"] + dignity.LEVEL_WEIGHT["term"]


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


# ── 4. 接纳与互容 ────────────────────────────────────────────────
def test_reception_direction_is_located_then_receiver(ben):
    """金星在摩羯（土星的庙、火星的旺）→ 被土星与火星接纳。"""
    assert "domicile" in dignity.reception_levels(ben.subject, located="Venus", receiver="Saturn")
    assert "exaltation" in dignity.reception_levels(ben.subject, located="Venus", receiver="Mars")
    # 反向不成立：火星在双鱼，不是金星在摩羯的对偶
    assert dignity.reception_levels(ben.subject, located="Mars", receiver="Venus") != []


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


def test_summary_runs_on_all_three_charts():
    for name, path in CHARTS.items():
        c = NatalChart.from_params(path)
        s = dignity.summary(c.subject)
        assert len(s["house_rulers"]) == 12, name
        assert len(s["essential"]) == 7, name
        assert set(s["receptions"]) == {"mutual", "one_way"}, name
