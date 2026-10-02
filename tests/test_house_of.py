"""环形宫位判定（B6 的 lib.engine.house_of 契约）。

前序在这里返工过一次：本人第 12 宫跨 白羊 8.49° → 金牛 19.47°（即跨 0°），
裸比较会判错，必须取模。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from lib.engine import house_of

TESTS_DIR = Path(__file__).resolve().parent

HOUSE_NAME_TO_NUM = {
    "First_House": 1, "Second_House": 2, "Third_House": 3,
    "Fourth_House": 4, "Fifth_House": 5, "Sixth_House": 6,
    "Seventh_House": 7, "Eighth_House": 8, "Ninth_House": 9,
    "Tenth_House": 10, "Eleventh_House": 11, "Twelfth_House": 12,
}


def cusps_12() -> list[float]:
    """本人盘的 12 个宫头（实测值）。"""
    return [49.466, 76.96, 100.32, 124.18, 152.48, 188.49,
            229.466, 256.96, 280.32, 304.1823, 332.48, 8.49]


def test_normal_interval():
    c = cusps_12()
    # 冥王星 247.582° 落在 7 宫（229.466 ~ 256.96）
    assert house_of(247.582, c) == 7


def test_crossing_zero():
    """跨 0° 的那一宫是第 11 宫（332.48° → 8.49°，跨度 36.01°）。

    第 12 宫是直线的 8.49° → 49.466°。所以 359°/5°/1° 属 11 宫，不是 12 宫 ——
    这正是「裸比较会判错」的场景：cusps[11]=8.49 < cusps[0]=49.466，但第 12 宫
    并不跨 0°。
    """
    c = cusps_12()
    assert house_of(359.0, c) == 11
    assert house_of(5.0, c) == 11
    assert house_of(1.0, c) == 11
    assert house_of(340.0, c) == 11
    assert house_of(8.5, c) == 12
    assert house_of(20.0, c) == 12
    assert house_of(49.465, c) == 12
    # 边界外应落到 1 宫
    assert house_of(49.466, c) == 1


def test_exact_on_cusp():
    """正好落在宫头上：归该宫（左闭右开语义）。"""
    c = cusps_12()
    assert house_of(49.466, c) == 1
    assert house_of(229.466, c) == 7
    assert house_of(8.49, c) == 12
    assert house_of(332.48, c) == 11


def test_spans_cover_360():
    """本人盘/叶盘/张盘的宫头必须构成完整的 360° 划分（否则判定不可信）。"""
    base = Path(__file__).resolve().parent / "baseline" / "charts"
    for name in ("本人", "叶", "张"):
        p = json.loads((base / name / f"{name}_params.json")
                       .read_text(encoding="utf-8"))
        c = [p["params"]["houses"][f"{i}宫"]["cusp_absolute_degree"]
             for i in range(1, 13)]
        total = sum((c[(i + 1) % 12] - c[i]) % 360 for i in range(12))
        assert abs(total - 360.0) < 1e-6, f"{name}: 跨度和 {total}"


def test_cusp_span_over_180():
    """有一宫的跨度大于 180° 时也要对（环形判定不依赖 180° 假设）。

    这组宫头：1 宫 0°→200°（跨 200°），…，12 宫 300°→0°（跨 60°，跨 0°）。
    350° 落在 12 宫（300°→360°），310° 也在 12 宫。
    """
    c = [0.0, 200.0, 210.0, 220.0, 230.0, 240.0,
         250.0, 260.0, 270.0, 280.0, 290.0, 300.0]
    assert house_of(100.0, c) == 1
    assert house_of(199.9, c) == 1
    assert house_of(200.0, c) == 2
    assert house_of(350.0, c) == 12
    assert house_of(310.0, c) == 12
    assert house_of(0.0, c) == 1
    assert house_of(359.9, c) == 12


def test_impossible_cusps_raise():
    """宫头全同时无法判定 —— 必须抛错，不能静默返回某个宫。"""
    with pytest.raises(ValueError):
        house_of(123.0, [10.0] * 12)


def test_all_planets_match_reported_houses(baseline):
    """用三盘基线交叉验证：环形反推的落宫 == 报告里的 house 字段。"""
    for name in baseline["charts"]:
        p = json.loads((TESTS_DIR / "baseline" / "charts" / name
                        / f"{name}_params.json").read_text(encoding="utf-8"))
        cusps = [p["params"]["houses"][f"{i}宫"]["cusp_absolute_degree"]
                 for i in range(1, 13)]
        for pt in p["params"]["planets"].values():
            got = house_of(pt["absolute_degree"], cusps)
            want = HOUSE_NAME_TO_NUM[pt["house"]]
            assert got == want, f"{name}/{pt['name']}: 反推 {got} != 报告 {want}"
