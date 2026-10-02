"""B2 端点采样：`pad_days` 是必需的，不是可选的。

背景（计划没预见、实施中发现）：Kerykeion 的 `refine_exact_moments` 对
**区间最后一个采样点**不做外推（源码注释写明是为了不伪造出区间外的时刻）。
后果是成相恰好落在区间末天时，时刻会僵在那天 00:00、误差不收敛 ——
实测叶 2028-12-31 的「水星合天王星」停在残余误差 0.0133°。

`lib.ephemeris.sample_daily(pad_days=...)` 每块多探一天来解决。
这个测试直接对采样层断言，避免只靠「分块一致性」间接覆盖。

**注意时区口径**：报告按北京时间（CST）界定年份，所以这里也用 CST 判断
「是否属于本区间」。UTC 时间戳 2028-12-31T16:00 其实是 CST 的
2029-01-01 00:00 —— 属于下一年，必须排除，否则会把「区间外的事件」
误判成端点未收敛。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from lib import ephemeris as em

CST = timezone(timedelta(hours=8))

TRANSIT_POINTS = ["Sun", "Mercury", "Venus", "Mars", "Jupiter", "Saturn",
                  "Uranus", "Neptune", "Pluto", "Chiron",
                  "True_North_Lunar_Node"]

YE = dict(lat=30.6598, lng=104.0633, tz_str="Asia/Shanghai")


@pytest.fixture(scope="module")
def ye_natal():
    from kerykeion import AstrologicalSubjectFactory

    em.quiet()
    return AstrologicalSubjectFactory.from_birth_data(
        "叶", 1995, 3, 6, 20, 15, lng=YE["lng"], lat=YE["lat"],
        tz_str=YE["tz_str"], online=False, houses_system_identifier="P")


def _cst(iso: str) -> datetime:
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(CST)


def _end_edge_events(natal, pad: int, year: int = 2028) -> tuple[list[tuple], str]:
    """返回（贴近区间末端的事件, 最后一个采样点时刻）。

    只看**区间内**（CST 年份）的事件，这样 pad 越大探得越远也不会污染比对。
    """
    from kerykeion import TransitsTimeRangeFactory

    pts = em.sample_daily(lat=YE["lat"], lng=YE["lng"], tz_str=YE["tz_str"],
                          start_year=year, end_year=year,
                          points=TRANSIT_POINTS, pad_days=pad)
    last_sample = pts[-1].iso_formatted_utc_datetime
    f = TransitsTimeRangeFactory(natal, pts, active_points=TRANSIT_POINTS)
    ev = f.get_transit_events(refine_exact_moments=True).events
    out = []
    for e in ev:
        if (not e.exact_moment or e.min_orb is None or e.min_orb >= 0.05
                or e.p1_name == e.p2_name):
            continue
        dt = _cst(e.exact_moment)
        if dt.year != year:
            continue
        if dt >= datetime(year, 12, 30, tzinfo=CST):
            out.append((e.exact_moment, round(e.min_orb, 6),
                        e.p1_name, e.aspect, e.p2_name))
    return sorted(out), last_sample


def test_endpoint_events_are_frozen_without_padding(ye_natal):
    """没有 pad 时，末端成相会僵在**最后一个采样点**那天的起始时刻。

    这正是 `pad_days` 要解决的问题：Kerykeion 对区间最后一个采样点不做外推。
    """
    events, last_sample = _end_edge_events(ye_natal, 0)
    assert events, "预期区间末端有成相（否则这个测试失去意义）"

    last_day = last_sample[:10]
    frozen = [e for e in events if e[0][:10] == last_day]
    assert frozen, f"末端事件应落在最后采样点 {last_day}"
    # 僵化特征：时刻是那天的整点起始（16:00Z = 次日 00:00 CST），误差不收敛
    assert any(e[0].endswith("T16:00:00+00:00") for e in frozen), frozen
    assert max(e[1] for e in frozen) > 0.001, "僵化时刻的误差不应收敛到 0"


def test_padding_refines_endpoint_events(ye_natal):
    """有了 pad，末端成相被细化到真实时刻、误差收敛。"""
    events, last_sample = _end_edge_events(ye_natal, 1)
    assert events
    assert min(e[1] for e in events) < 1e-4, events
    last_day = last_sample[:10]
    frozen = [e for e in events if e[0][:10] == last_day]
    assert not any(e[0].endswith("T16:00:00+00:00") for e in frozen), frozen


@pytest.mark.parametrize("pad", [1, 3, 5])
def test_padding_amount_does_not_change_in_range_results(ye_natal, pad):
    """多探几天，「区间内」的事件结果必须一致（说明 pad_days=1 已足够）。"""
    ref, _ = _end_edge_events(ye_natal, 1)
    got, _ = _end_edge_events(ye_natal, pad)
    assert got == ref


def test_padding_beyond_end_does_not_leak_into_range(ye_natal):
    """探出去那天的事件必须被判定为区间外（由调用方按 CST 年份过滤）。"""
    leaked = [e for e in _end_edge_events(ye_natal, 5)[0]
              if _cst(e[0]).year != 2028]
    assert not leaked, leaked
