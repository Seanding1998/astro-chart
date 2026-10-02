"""星历层的公共部分：日志静音、日采样分块。

为什么不用 SKILL.md 曾经写的 `2>/dev/null`：
  libephemeris 每算一次缺失天体就打两行警告到 stderr。实测一次
  2026-2028 流年会产出 6,035 行 / 1,056,027 字节，而真正有价值的
  traceback 就淹没在里面（前序就是这样漏看了一次崩溃）。
  正确做法是把「已知的降级噪声」关掉，而不是把整个 stderr 扔掉。
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Iterable, Sequence

# 单块采样上限。与 EphemerisDataFactory 的默认 730 不同：3 年 = 1096 天，
# 所以要抬到 1200；再往上抬只会让内存峰值变大，年限增长仍会撞墙，
# 所以超过 3 年的区间一律分块（见 sample_daily）。
BLOCK_DAYS = 1200
BLOCK_YEARS = 3

_log_state: dict[str, Any] = {"quiet": False, "verbose": False}


def quiet(verbose: bool = False) -> None:
    """压低 libephemeris 的日志噪声。

    必须用 libephemeris 自己的 API：它在首次 `get_logger()` 时自建
    logger + stderr handler，并设 `propagate = False`
    （libephemeris/logging_config.py:123-158），所以
    `logging.getLogger("libephemeris").setLevel(...)` 是无效的。

    verbose=True 时恢复 WARNING，便于排查「凯龙到底走了哪条数据源」。
    """
    try:
        import libephemeris
    except ImportError:                      # 理论上不会：kerykeion 依赖它
        return
    level = logging.WARNING if verbose else logging.ERROR
    libephemeris.set_log_level(level)
    # root logger 只有一句「Large number of dates: N」的提示，非 verbose 时也压掉。
    # 注意只动 level，不重定向 stderr —— traceback 必须仍然可见。
    logging.getLogger().setLevel(logging.ERROR if not verbose else logging.WARNING)
    _log_state["quiet"] = not verbose
    _log_state["verbose"] = verbose


def is_quiet() -> bool:
    return bool(_log_state["quiet"])


def sample_daily(
    lat: float,
    lng: float,
    tz_str: str,
    start_year: int,
    end_year: int,
    points: Sequence[str],
    block_years: int = BLOCK_YEARS,
    max_days: int = BLOCK_DAYS,
    pad_days: int = 1,
) -> list:
    """按块做逐日采样并拼接。

    为什么分块而不是把 max_days 调大到 1461+：
      1. 内存峰值随单块天数线性上涨（每个采样点是一整个星盘对象）
      2. 年限再长仍会撞墙 —— 分块才是真正「年限不限」的解法

    网格对齐（重要）：每块的起点固定是块首年的 1 月 1 日、终点是块末年
    的 12 月 31 日，所以任意年份在所有分块方案里落在同一采样网格上。
    这是「4 年区间跑出的 2026-2028 段 == 单独跑 2026-2028」成立的前提。

    为什么要 pad_days：Kerykeion 的 refine_exact_moments 在
    「区间端点的最后一个采样点」上不会做外推细化，成相时刻会停在
    端点当天 00:00（实测：叶 2028-12-31 的两条事件在 3 年区间里停在
    00:00，在 4 年区间里却能被细化）。多采一天就能让端点的成相也走到真实
    时刻。代价是端点日在不同分块方案里会有差异，所以所有年代都统一 pad
    同样的天数，保证行为可预期。
    """
    from datetime import timedelta

    from kerykeion import EphemerisDataFactory

    out: list = []
    y = start_year
    while y <= end_year:
        ye = min(end_year, y + block_years - 1)
        eph = EphemerisDataFactory(
            start_datetime=datetime(y, 1, 1),
            end_datetime=datetime(ye, 12, 31) + timedelta(days=pad_days),
            step_type="days", step=1,
            lat=lat, lng=lng, tz_str=tz_str,
            active_points=list(points),
            max_days=max_days,
        )
        out.extend(eph.get_ephemeris_data_as_astrological_subjects())
        if ye >= end_year:
            break
        y = ye + 1

    # 相邻块之间有一天的重叠，按 UTC 时刻去重（保留先出现的那个）
    seen: set = set()
    uniq: list = []
    for s in out:
        k = s.iso_formatted_utc_datetime
        if k in seen:
            continue
        seen.add(k)
        uniq.append(s)
    return uniq


def dedup_events(events: Iterable) -> list:
    """块边界可能让同一事件出现两次；按「流年星/本命点/相位/时刻」去重。"""
    seen: set = set()
    out: list = []
    for e in events:
        k = (e.p1_name, e.p2_name, e.aspect, str(e.exact_moment))
        if k in seen:
            continue
        seen.add(k)
        out.append(e)
    return out
