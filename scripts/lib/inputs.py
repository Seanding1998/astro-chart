"""输入校验（⑧）：把「参数写错」统一收敛成 `exitcodes.INPUT`（3）。

背景（终审实测的教训）：`forecast.py --date abc` 原本直接抛 `ValueError`，进程以退出码 1
＋一大堆 traceback 结束。对 agent 来说这是**误导**——1 的含义是「算出来了但数据/自检没过」，
它会让 agent 去查数据，而真正的问题是自己参数写错了。

所以：凡是**调用方输入**的问题，一律给一句人话 + INPUT；凡是**算出来的东西**有问题，
才用 FAIL。这条边界不清，退出码契约就是废的。
"""
from __future__ import annotations

import sys
from datetime import date, datetime

from lib import exitcodes

__all__ = ["date_tuple", "time_tuple", "year_range"]


def _bad(message: str) -> None:
    print(message, file=sys.stderr)
    print(f"[{exitcodes.describe(exitcodes.INPUT)}] "
          f"agent 动作：{exitcodes.AGENT_ACTION[exitcodes.INPUT]}", file=sys.stderr)
    raise SystemExit(exitcodes.INPUT)


def date_tuple(text: str) -> tuple[int, int, int]:
    """`YYYY-MM-DD` → (年, 月, 日)。格式不对或日期不存在 → INPUT。"""
    try:
        d = datetime.strptime(str(text), "%Y-%m-%d").date()
    except (ValueError, TypeError):
        _bad(f"出生日期格式不对：{text!r}（要 YYYY-MM-DD，例如 1990-01-20）")
    return d.year, d.month, d.day


def time_tuple(text: str) -> tuple[int, int]:
    """`HH:MM` → (时, 分)。格式不对或越界 → INPUT。"""
    parts = str(text).split(":")
    try:
        if len(parts) != 2:
            raise ValueError
        h, mi = int(parts[0]), int(parts[1])
        if not (0 <= h <= 23 and 0 <= mi <= 59):
            raise ValueError
    except (ValueError, TypeError):
        _bad(f"出生时间格式不对：{text!r}（要 HH:MM 24 小时制，例如 12:07）")
    return h, mi


def year_range(start: int, end: int) -> tuple[int, int]:
    """起止年校验：反了就 INPUT；星历覆盖范围另有 gate（那是 ENV/FAIL 的事）。"""
    if end < start:
        _bad(f"--end-year（{end}）不能早于 --start-year（{start}）")
    if today_year_sanity(start) is False:
        _bad(f"--start-year（{start}）看起来不是年份")
    return start, end


def today_year_sanity(year: int) -> bool:
    return date.min.year < year < 3000
