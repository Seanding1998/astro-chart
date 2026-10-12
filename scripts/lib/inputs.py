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

__all__ = ["date_tuple", "time_tuple", "year_range", "timezone_name", "step_minutes",
           "name_token"]

#: 星历可算区间（se1 文件实测覆盖）：超出即 INPUT(3)，与「数据没过自检(FAIL)」分开。
EPHE_MIN_DATE = date(1850, 1, 2)
EPHE_MAX_DATE = date(2149, 12, 31)


def _bad(message: str) -> None:
    print(message, file=sys.stderr)
    print(f"[{exitcodes.describe(exitcodes.INPUT)}] "
          f"agent 动作：{exitcodes.AGENT_ACTION[exitcodes.INPUT]}", file=sys.stderr)
    raise SystemExit(exitcodes.INPUT)


def date_tuple(text: str) -> tuple[int, int, int]:
    """`YYYY-MM-DD` → (年, 月, 日)。格式不对、日期不存在、或**超出星历覆盖区间** → INPUT。"""
    try:
        d = datetime.strptime(str(text), "%Y-%m-%d").date()
    except (ValueError, TypeError):
        _bad(f"出生日期格式不对：{text!r}（要 YYYY-MM-DD，例如 1990-01-20）")
    # v1.9.0：显式做星历覆盖边界检查。旧版靠引擎抛异常来触发 INPUT——但主引擎换成
    # swisseph（C 库）后，1850 这类边界它用 Moshier 也算得出来，旧的兜底不再触发，
    # 一路写到自检才在 libephemeris 里崩成 traceback。边界只能显式判，不能赌引擎。
    if not (EPHE_MIN_DATE <= d <= EPHE_MAX_DATE):
        _bad(f"出生日期 {d} 超出星历覆盖区间（实测可用 {EPHE_MIN_DATE} … {EPHE_MAX_DATE}）。"
             f"区间外无法用星历文件算出行星位置。")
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


#: 引擎（kerykeion 6.0.2）真正接受的宫位制 id（实测逐个试出来的）。
HOUSE_SYSTEMS = {
    "P": "Placidus", "K": "Koch", "W": "equal/whole sign", "R": "Regiomontanus",
    "C": "Campanus", "O": "Porphyry", "B": "Alcabitius", "T": "Polich/Page",
    "X": "axial rotation system/Meridian", "M": "Morinus", "V": "equal/Vehlow",
    "A": "equal", "H": "horizon/azimut",
}
#: 常见别名（用户/旧文档里的写法）→ 引擎 id。`E` 在引擎里**不存在**，但它是很多软件的
#: 「Equal House」惯用写法，所以映射到 `A`（equal）而不是报错——同时打印一行说明。
HOUSE_SYSTEM_ALIAS = {"E": "A"}


def house_system(value: str) -> str:
    """宫位制参数校验 → 引擎 id。非法值 → INPUT(3)，**不抛裸 traceback**。

    为什么要有这个函数（v1.3.0 终审 🟠3）：此前 `--house-system E` 会让引擎抛
    `KerykeionException('E' is not a valid house system)`，脚本以退出码 1 + traceback 结束，
    与「参数错误一律 INPUT(3)」的契约不符，而且文档还写着支持 `E`（等分）。
    """
    from lib.report import SIGN_CN  # noqa: F401  （仅为保持与同目录模块一致的导入习惯）

    raw = str(value or "").strip()
    key = raw.upper()
    if key in HOUSE_SYSTEM_ALIAS:
        mapped = HOUSE_SYSTEM_ALIAS[key]
        print(f"提示：--house-system {raw} 已按 {mapped}（{HOUSE_SYSTEMS[mapped]}）处理"
              f"——引擎（kerykeion 6.0.2）没有 id `{raw}`；等分制请用 A 或 V，整宫用 W。")
        return mapped
    if key not in HOUSE_SYSTEMS:
        listing = "、".join(f"{k}={v}" for k, v in HOUSE_SYSTEMS.items())
        _bad(f"宫位制 id 不认识：{value!r}\n"
             f"  引擎接受的 id：{listing}\n"
             f"  常用：P=Placidus（默认）、W=整宫、A=等分、K=Koch、R=Regiomontanus")
    return key


def year_range(start: int, end: int) -> tuple[int, int]:
    """起止年校验：反了就 INPUT；星历覆盖范围另有 gate（那是 ENV/FAIL 的事）。"""
    if end < start:
        _bad(f"--end-year（{end}）不能早于 --start-year（{start}）")
    if today_year_sanity(start) is False:
        _bad(f"--start-year（{start}）看起来不是年份")
    return start, end


def today_year_sanity(year: int) -> bool:
    return date.min.year < year < 3000


# ── v1.6.0（C5 / 审计 P1-1、P1-7）：三条以前会漏成「1 + traceback」的输入 ──────

def timezone_name(value: str) -> str:
    """IANA 时区名必须能被 `zoneinfo` 解析，否则 INPUT(3)。

    v1.5.0：`--tz Foo/Bar` 直接抛 `KerykeionException: Unknown timezone`，
    进程以 **1 + traceback** 结束——而按 `lib/exitcodes.py` 的契约，这是 INPUT(3)。
    """
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    raw = str(value or "").strip()
    if not raw:
        _bad("时区为空（要给 IANA 名，例如 Asia/Shanghai）")
    try:
        ZoneInfo(raw)
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        _bad(f"时区不是合法的 IANA 名：{value!r}\n"
             f"  例：Asia/Shanghai  America/New_York  Europe/London  UTC")
    return raw


def step_minutes(value: int, *, field: str = "--step") -> int:
    """`--time-sensitive` 的步长必须为正整数，否则 INPUT(3)。"""
    try:
        v = int(value)
    except (TypeError, ValueError):
        _bad(f"{field} 要是整数分钟：{value!r}")
    if v <= 0:
        _bad(f"{field} 必须为正（收到 {v}）；时间敏感性扫描的步长不能是 0 或负数")
    return v


def name_token(value: str, *, field: str = "--name") -> str:
    """名字要能安全地当文件名：禁 `/ \\ ..` 与控制字符（否则产物会写出 `--outdir` 之外）。

    v1.5.0 实测：`--name "../escaped"` 让 4 个产物落到 `--outdir` 的**上级目录**
    （违反硬规则 2「产物只能写进调用者指定的目录」）；`--name "a/b"` 直接
    `FileNotFoundError` + exit 1。
    """
    raw = str(value or "").strip()
    if not raw:
        return "命盘"
    bad = [c for c in raw if c in "/\\" or ord(c) < 32 or c in ':*?"<>|']
    if bad or ".." in raw or raw in (".", ".."):
        _bad(f"{field} 不能含路径分隔符/控制字符或 `..`：{value!r}\n"
             f"  名字只用来拼文件名，请用纯文字（空格会被换成下划线）")
    return raw
