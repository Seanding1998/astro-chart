"""关系合成盘（`lib/composite.py`：组合盘／中点盘 + 时空盘 Davison）的验收测试——v1.17.0。

要锁死四件事：
1. **中点盘的长经确实是两盘的中点**：对父母盘等距；且它**没有自己的时刻与纬度**（如实给 None）。
2. **时空盘是真实盘**：时刻非空、经纬度＝两边地理中点、可推演（`progressable`）。
3. **抽象盘的不可能位置当场核出来**：内行星与太阳的距角越界要进 `abstract_warnings`。
4. **口径必须印出来**：中点盘「没有独立的儒略日、不能直接推运」，时空盘「地理中点可能无意义」。
"""
from __future__ import annotations

from pathlib import Path

import pytest

from lib import composite
from lib.engine import NatalChart

ROOT = Path(__file__).resolve().parent.parent
CHARTS = {n: ROOT / "tests" / "baseline" / "charts" / n / f"{n}_params.json"
          for n in ("本人", "叶", "张")}


@pytest.fixture(scope="module")
def ben() -> NatalChart:
    return NatalChart.from_params(CHARTS["本人"])


@pytest.fixture(scope="module")
def ye() -> NatalChart:
    return NatalChart.from_params(CHARTS["叶"])


@pytest.fixture(scope="module")
def pair(ben, ye) -> dict:
    return composite.pair(ben.subject, ye.subject, name="本人×叶")


def _sep(a: float, b: float) -> float:
    d = abs((a - b) % 360.0)
    return min(d, 360.0 - d)


def test_midpoint_lies_between_both_parents(pair, ben, ye):
    """中点盘每颗星对自己两张母盘**等距**（这就是「中点」的定义）。"""
    mid = pair["midpoint"]
    a_raw, b_raw = ben.subject.model_dump(), ye.subject.model_dump()
    for row in mid["planets"]:
        key = row["key"]
        assert _sep(row["abs_pos"], float(a_raw[key]["abs_pos"])) == pytest.approx(
            _sep(row["abs_pos"], float(b_raw[key]["abs_pos"])), abs=1e-6), key


def test_midpoint_has_no_own_moment(pair):
    """中点盘没有自己的时刻与纬度——如实给 None，不编一个出来。"""
    mid = pair["midpoint"]
    assert mid["local_datetime"] is None
    assert mid["utc_datetime"] is None
    assert mid["lat"] is None and mid["lng"] is None
    assert mid["sect"] is None
    assert mid["progressable"] is False
    assert "没有自己的时刻与纬度" in mid["caveat"]


def test_davison_is_a_real_chart(pair, ben, ye):
    dav = pair["davison"]
    assert dav["local_datetime"] and dav["utc_datetime"]
    assert dav["sect"] in ("日盘", "夜盘")
    assert dav["progressable"] is True
    # 地理中点＝两边纬度/经度的算术平均（引擎口径，实测一致）
    assert float(dav["lat"]) == pytest.approx(
        (float(ben.subject.lat) + float(ye.subject.lat)) / 2.0, abs=1e-3)
    assert float(dav["lng"]) == pytest.approx(
        (float(ben.subject.lng) + float(ye.subject.lng)) / 2.0, abs=1e-3)
    assert dav["geo_midpoint"]["lat"] == pytest.approx(float(dav["lat"]), abs=1e-3)
    assert "地理中点" in dav["caveat"]


def test_davison_planets_differ_from_midpoint(pair):
    """时空盘取的是真实天象位置，不与中点盘重合（重合说明取错了）。"""
    mid = {r["key"]: r["abs_pos"] for r in pair["midpoint"]["planets"]}
    dav = {r["key"]: r["abs_pos"] for r in pair["davison"]["planets"]}
    assert set(mid) == set(dav)
    assert any(_sep(mid[k], dav[k]) > 0.01 for k in mid), "两张合成盘位置完全相同，可疑"


def test_abstract_warnings_flag_impossible_positions():
    """抽象盘可能给出不可能的位置：水星与太阳相距 170° 必须被标出来。"""
    planets = [
        {"planet": "Sun", "planet_cn": "太阳", "abs_pos": 10.0},
        {"planet": "Mercury", "planet_cn": "水星", "abs_pos": 180.0},
    ]
    got = composite.abstract_warnings(planets)
    assert len(got) == 1 and got[0]["pair"] == "水星—太阳"
    assert got[0]["limit"] == 28.0 and got[0]["sep"] == pytest.approx(170.0)
    assert "不可能的位置" in got[0]["text"]

    # 真实范围内的距角不报
    ok = [{"planet": "Sun", "planet_cn": "太阳", "abs_pos": 10.0},
          {"planet": "Mercury", "planet_cn": "水星", "abs_pos": 30.0},
          {"planet": "Venus", "planet_cn": "金星", "abs_pos": 340.0}]
    assert composite.abstract_warnings(ok) == []


def test_blocks_declare_their_boundaries(pair):
    mid_text = "\n".join(composite.render_midpoint_block(pair["midpoint"]))
    dav_text = "\n".join(composite.render_davison_block(pair["davison"]))
    assert composite.TITLE_MIDPOINT in mid_text and "锚点 05-7.1" in mid_text
    assert "不能直接拿它做推运" in mid_text
    assert "抽象盘" in mid_text
    assert composite.TITLE_DAVISON in dav_text
    assert "地理中点" in dav_text and "可以做推演" in dav_text


def test_render_block_includes_both(pair):
    text = "\n".join(composite.render_block(pair))
    assert composite.TITLE_MIDPOINT in text and composite.TITLE_DAVISON in text
