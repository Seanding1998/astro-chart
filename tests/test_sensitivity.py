"""B8：出生时间敏感性扫描。

验收：对叶用 `--time-sensitive 30` 必须复现「火星换宫」，
并且输出必须二分「时间相关 / 时间无关」两类结论。
"""
from __future__ import annotations

import pytest

from conftest import CHART_CMDS, run

from lib import sensitivity


@pytest.fixture(scope="module")
def ye_scan():
    return sensitivity.scan(
        name="叶", date="1985-11-03", time="20:15", lat=30.6598,
        lng=104.0633, tz="Asia/Shanghai", minutes=30, step=15)


def test_mars_changes_house(ye_scan):
    """叶：±30 分钟内火星在第 10 宫和第 11 宫之间移动（前序更正报告的核心结论）。"""
    assert "火星" in ye_scan.changed, ye_scan.changed.keys()
    houses = {h for _, h in ye_scan.changed["火星"]}
    base = ye_scan.moments[ye_scan.base_index].houses["mars"]
    assert base == 10
    assert 11 in houses
    assert len(houses) >= 1


def test_ascendant_span_matches_known_fact(ye_scan):
    """实测：±30 分内上升移动约 13°（19:45 天秤 08.45° → 20:45 天秤 21.51°）。"""
    assert 12.5 < ye_scan.asc_span < 13.5
    assert ye_scan.mc_span > 13.0
    # 19:45 的上升应≈天秤 08.4°
    first = ye_scan.moments[0]
    assert first.time == "19:45"
    assert abs((first.asc - 188.45 + 180) % 360 - 180) < 0.5


def test_render_splits_time_dependent_and_independent(ye_scan):
    text = sensitivity.render(ye_scan)
    assert "时间相关（不可信）" in text
    assert "时间无关（可信）" in text
    assert "火星" in text
    # 时间无关部分必须给出真实相位（叶：太阳合土星 0.39°）
    assert "太阳 合 土星" in text
    assert "0.39°" in text


def test_aspects_are_effectively_independent_of_birth_time(ye_scan):
    """行星之间的相位结构不随出生时间改变，orb 只按天体日行速度漂移。

    严格说不是「完全不变」：一天内月亮走约 13°（≈0.009°/分钟），
    所以 19:47 与 20:15 相差 28 分钟时，月参与的相位 orb 会漂移约 0.23°。
    （实测最大漂移 0.23°，出现在月亮参与的相位上。）
    对「相位关系成不成立」的结论无影响，但不能谎称是零。
    """
    other = sensitivity.scan(
        name="叶", date="1985-11-03", time="19:47", lat=30.6598,
        lng=104.0633, tz="Asia/Shanghai", minutes=6, step=3)

    key = lambda rows: sorted((a, asp, b) for _, a, asp, b in rows)
    assert key(ye_scan.aspects) == key(other.aspects), "相位结构不应变化"

    orbs_a = {(a, asp, b): orb for orb, a, asp, b in ye_scan.aspects}
    orbs_b = {(a, asp, b): orb for orb, a, asp, b in other.aspects}
    worst = max(abs(orbs_a[k] - orbs_b[k]) for k in orbs_a)
    # 28 分钟 × 月亮 0.009°/分 ≈ 0.25°，留一点余量
    assert worst < 0.35, f"orb 漂移 {worst}° 超出日行速度能解释的范围"


def test_cli_time_sensitive(tmp_path):
    r = run(["scripts/chart.py"] + CHART_CMDS["叶"] +
            ["--outdir", str(tmp_path), "--time-sensitive", "30",
             "--step", "15"])
    assert r.returncode == 0, r.stderr[-2000:]
    assert "时间敏感性扫描" in r.stdout
    assert "火星" in r.stdout and "十一宫" in r.stdout
