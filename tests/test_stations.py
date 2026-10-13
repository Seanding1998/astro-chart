"""留与逆行段（`lib/timing.py::stations` + `render_classical.station_block`）的验收测试——v1.15.0。

要锁死三件事：
1. **留的类型与度数**：SR＝由顺转逆、SD＝由逆转顺，日期按 UTC 排序、度数落在 0–30°。
2. **逆行区间能回答「那次是不是逆行过运」**：`in_retrograde()` 对区间内/外给出相反答案。
3. **口径必须印出来**：转逆/转顺、盘主时区、以及「被区间截断的端点不算留」。
"""
from __future__ import annotations

from pathlib import Path

import pytest

from lib import render_classical, timing
from lib.engine import NatalChart

ROOT = Path(__file__).resolve().parent.parent
CHARTS = {n: ROOT / "tests" / "baseline" / "charts" / n / f"{n}_params.json"
          for n in ("本人", "叶", "张")}


@pytest.fixture(scope="module")
def ben() -> NatalChart:
    return NatalChart.from_params(CHARTS["本人"])


@pytest.fixture(scope="module")
def st() -> dict:
    return timing.stations(2027, 2027)


def test_stations_are_sorted_and_labelled(st):
    assert st["stations"], st
    assert [s["iso_utc"] for s in st["stations"]] == \
        sorted(s["iso_utc"] for s in st["stations"])
    for s in st["stations"]:
        assert s["type"] in ("SR", "SD")
        assert s["type_cn"] in ("转逆", "转顺")
        assert s["planet_cn"] and s["sign_cn"]
        assert 0.0 <= s["degree"] < 30.0


def test_retrograde_periods_pair_stations(st):
    """每段逆行区间都以一次 SR 开始、以一次 SD 结束（被截断的端点除外）。"""
    assert st["periods"], st
    sr = {(s["planet"], s["iso_utc"]) for s in st["stations"] if s["type"] == "SR"}
    sd = {(s["planet"], s["iso_utc"]) for s in st["stations"] if s["type"] == "SD"}
    for p in st["periods"]:
        assert p["days"] > 0
        if not p["start_clipped"]:
            assert (p["planet"], p["start_utc"]) in sr, p
        if not p["end_clipped"]:
            assert (p["planet"], p["end_utc"]) in sd, p


def test_in_retrograde_answers_whether_a_pass_is_retrograde(st):
    """把成相时刻对到逆行区间——这正是 references/03 §4.3 原先缺的那块信息。"""
    assert timing.in_retrograde("水星", "2027-02-20T00:00:00Z", st["periods"]) is True
    assert timing.in_retrograde("水星", "2027-04-20T00:00:00Z", st["periods"]) is False
    assert timing.in_retrograde("不存在的星", "2027-02-20T00:00:00Z", st["periods"]) is False


def test_station_block_declares_methods(ben, st):
    block = "\n".join(render_classical.station_block(ben.subject, 2027, 2027))
    assert render_classical.TITLE_STATION in block
    assert "锚点 03-4.3" in block
    for mark in ("转逆", "转顺", "逆行区间", "截断"):
        assert mark in block, mark


def test_station_block_marks_events_inside_retrograde(ben):
    """区间内的成相若落在逆行期，要被标出来（用桩事件，避免依赖某年的实际天象）。"""
    from types import SimpleNamespace

    inside = SimpleNamespace(p1_name="Mercury", p2_name="Sun", aspect="conjunction",
                             exact_moment="2027-02-20T00:00:00Z")
    outside = SimpleNamespace(p1_name="Mercury", p2_name="Sun", aspect="square",
                              exact_moment="2027-04-20T00:00:00Z")
    block = "\n".join(render_classical.station_block(ben.subject, 2027, 2027,
                                                     events=[inside, outside]))
    assert "落在逆行期内的成相：**1** 条" in block
    assert "2027-02-20" in block


def test_station_block_handles_empty_range(ben):
    """没有留的窗口也不许崩（给出「区间内没有留」并保留口径行）。"""
    block = "\n".join(render_classical.station_block(ben.subject, 1900, 1901))
    assert render_classical.TITLE_STATION in block
    assert "留" in block
