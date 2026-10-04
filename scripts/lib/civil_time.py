#!/usr/bin/env python3
"""民用时口径（v1.7.0）：历史 LMT 以 tzdata 记录为准。

**问题（审计 P1-5，已实测量化）**

kerykeion 的 `utilities/core.localize_naive_with_longitude_lmt()`：当 IANA 解析结果
落在该时区的**第一条合成记录**（`tzname() == "LMT"`）时，用 `round(lng/15*3600)`
覆盖 tzdata 的历史偏移。1900-01-01 00:30 @ 121.47°E / Asia/Shanghai 实测：

| 口径 | 偏移 | UTC | 上升 | 天顶 | 月亮 |
|---|---|---|---|---|---|
| tzdata 记录 | +08:05:43 | 1899-12-31T16:24:17 | 基准 | 基准 | 基准 |
| 经度/15 | +08:05:53 | 1899-12-31T16:24:07 | +2.1527′ | +2.3328′ | +0.0987′ |

（两种口径差 10 秒；表右侧是**换口径后的差**，由 `tests/test_civil_time.py` 钉住。）

坏处有二：① 历史盘的四轴带 2′ 量级系统偏差；② 本工具 `verify.py` 第 3 项是拿
`zoneinfo` 对表的，于是同一份产物「用经度口径算、用 tzdata 口径验」——**必然判 FAIL**，
自检信息自相矛盾。

**本模块的做法**：把「墙钟 → UTC」这一步的 LMT 取值统一到 **tzdata 历史记录**，即取消
kerykeion 的经度/15 覆盖。**只动那一个分支**——夏令时、歧义/不存在时刻的报错、以及
RMT/BMT/KMT 这类有名字的历史记录，全部沿用 kerykeion 原语义（我们调用的就是它自己的
`localize_naive()`）。

**为什么打补丁，而不给 `from_birth_data` 传 `_lmt_offset_seconds`**：① 那个参数是**私有**
的，且只覆盖出生时刻；② 流年采样走 `EphemerisDataFactory`，它内部同样调用这两个函数
（`ephemeris_data/factory.py:273/288/349`）——传参管不到那里，就会出现「出生按 tzdata、
流年按经度」的**新**矛盾。统一在调用点模块打补丁：一处政策、覆盖面最全。

**为什么打在「接受方」模块上**：kerykeion 全用 `from ... import`，改 `utilities.core`
里的名字**不影响**已经绑定到 `astrological_subject.factory` / `ephemeris_data.factory`
的引用。

**不静默降级**：`install()` 逐项核对目标模块/属性/签名，任一项不满足就返回
`installed=False` 并给出原因；入口脚本据此**吼出来**，且 `verify.py` 的「时区」项会照旧
FAIL（它拿 zoneinfo 对表）。
"""
from __future__ import annotations

import importlib
import inspect
from datetime import datetime
from typing import Any, Callable

#: 政策标识（写进自检/附论；改口径必须改这里）
POLICY = "tzdata"
POLICY_CN = ("历史地方时（LMT）：采用 tzdata 的历史记录；**不**采用 kerykeion 默认的"
             "「经度/15 的地方平时」覆盖")
#: 附论口径表用的一行人话（与 POLICY 同源）。**注意表格是两列**：这里只含**一个** `|`
#: （分隔「项」与「值」），别再塞第二个——那会把两列表撑成三列。
POLICY_ROW = ("历史地方时（LMT） | 时区第一条记录段（约 1900 年前后）采用 **tzdata 历史记录**"
              "（kerykeion 默认改用「经度/15 的地方平时」，本工具在 `scripts/lib/civil_time.py` 统一取消该覆盖）；"
              "若出生地远离该时区参考城市，两种口径可差 <1 分钟（1900 上海实测 10 秒 → 四轴约 2′）；"
              "**落在该段时**，自检「时区」项会把两个值并列印出")

#: 需要替换的 (模块, 属性) —— 必须是**调用点所在模块**
TARGETS: tuple[tuple[str, str], ...] = (
    ("kerykeion.astrological_subject.factory", "localize_naive_with_longitude_lmt"),
    ("kerykeion.astrological_subject.factory", "utc_to_local_with_longitude_lmt"),
    ("kerykeion.ephemeris_data.factory", "localize_naive_with_longitude_lmt"),
    ("kerykeion.ephemeris_data.factory", "utc_to_local_with_longitude_lmt"),
)

_STATUS: dict[str, Any] | None = None
_ORIGINALS: dict[str, Callable[..., Any]] = {}
_ORIG_LOCALIZE_NAIVE: Callable[..., Any] | None = None


# ── 口径计算 ────────────────────────────────────────────────────────
def longitude_lmt_seconds(lng: float) -> int:
    """按经度算的地方平时偏移（秒）——**只用于并列显示**，不再用于计算。"""
    return round(lng / 15.0 * 3600)


def civil_offset_seconds(tz: str, naive: datetime) -> int | None:
    """该时区在该墙钟时刻的 tzdata 偏移（秒）；tzname 为 LMT 时即历史记录本身。"""
    from zoneinfo import ZoneInfo

    off = naive.replace(tzinfo=ZoneInfo(tz)).utcoffset()
    return None if off is None else int(off.total_seconds())


def is_synthetic_lmt(tz: str, naive: datetime) -> bool:
    """该时刻是否落在时区**第一条合成记录**（tzname == "LMT"）——kerykeion 换口径的唯一条件。"""
    from zoneinfo import ZoneInfo

    return naive.replace(tzinfo=ZoneInfo(tz)).tzname() == "LMT"


def _fmt_offset(secs: int) -> str:
    sign = "-" if secs < 0 else "+"
    secs = abs(secs)
    return f"UTC{sign}{secs // 3600:02d}:{(secs % 3600) // 60:02d}:{secs % 60:02d}"


def describe(tz: str, naive: datetime, lng: float) -> str:
    """并列打印两种口径，用来自检/附论如实交代（差 <1 秒时不啰嗦）。"""
    want = civil_offset_seconds(tz, naive)
    if want is None:
        return "时区偏移无法确定"
    alt = longitude_lmt_seconds(lng)
    head = f"历史地方时（LMT）采用 tzdata 记录 {_fmt_offset(want)}"
    if abs(alt - want) < 1:
        return f"{head}（按经度 {lng}° 的地方平时同为 {_fmt_offset(alt)}）"
    return (f"{head}；按经度 {lng}° 的地方平时为 {_fmt_offset(alt)}，"
            f"差 {abs(alt - want)} 秒（本工具采用前者）")


# ── 补丁 ────────────────────────────────────────────────────────────
def _localize_policy(naive: datetime, tz, *args, **kwargs) -> datetime:
    """`localize_naive_with_longitude_lmt` 的 tzdata 版：走 kerykeion 自己的 localize_naive。"""
    kwargs.pop("longitude", None)
    if _ORIG_LOCALIZE_NAIVE is None:                        # 理论上 install() 已保证非空
        raise RuntimeError("civil_time.install() 尚未成功安装，拒绝降级换算")
    return _ORIG_LOCALIZE_NAIVE(naive, tz, is_dst=kwargs.pop("is_dst", None))


def _utc_to_local_policy(instant: datetime, tz, *args, **kwargs) -> datetime:
    """`utc_to_local_with_longitude_lmt` 的 tzdata 版：不覆盖，直接用 IANA 时区。"""
    return instant.astimezone(tz)


def _check_target(mod, attr: str) -> str | None:
    """返回 None = 可替换；否则返回拒绝原因（不许猜着打补丁）。"""
    fn = getattr(mod, attr, None)
    if fn is None:
        return "属性不存在"
    if not callable(fn):
        return f"不是可调用对象（{type(fn).__name__}）"
    try:
        names = set(inspect.signature(fn).parameters)
    except (TypeError, ValueError) as exc:                   # pragma: no cover - 极少见
        return f"签名不可读：{exc}"
    missing = {"longitude", "tz"} - names
    if missing:
        return f"签名里没有 {sorted(missing)}（实际 {sorted(names)}）"
    return None


def install(force: bool = False) -> dict[str, Any]:
    """把 LMT 取值统一到 tzdata。幂等；返回状态字典（含 installed/原因/被替换项）。"""
    global _STATUS, _ORIG_LOCALIZE_NAIVE

    if _STATUS is not None and not force:
        return _STATUS

    reasons: list[str] = []
    try:
        from kerykeion.utilities.core import localize_naive
    except Exception as exc:                                  # pragma: no cover
        _STATUS = {"installed": False, "policy": POLICY, "replaced": [],
                   "reason": f"kerykeion.utilities.core.localize_naive 不可用：{exc}"}
        return _STATUS
    _ORIG_LOCALIZE_NAIVE = localize_naive

    replaced: list[str] = []
    for mod_name, attr in TARGETS:
        key = f"{mod_name}.{attr}"
        try:
            mod = importlib.import_module(mod_name)
        except Exception as exc:                              # pragma: no cover
            reasons.append(f"{key}：模块不可导入（{exc}）")
            continue
        want = _localize_policy if attr.startswith("localize_") else _utc_to_local_policy
        current = getattr(mod, attr, None)
        if current is want:
            # 已经是我们的政策（重复 install / 之前装过）——幂等，别再校验签名：
            # 我们自己的包装签名里没有 `longitude`，那会把「重装」误判成「装不上」。
            replaced.append(key)
            continue
        why = _check_target(mod, attr)
        if why:
            reasons.append(f"{key}：{why}")
            continue
        if key not in _ORIGINALS:
            _ORIGINALS[key] = current
        setattr(mod, attr, want)
        replaced.append(key)

    _STATUS = {
        "installed": not reasons and len(replaced) == len(TARGETS),
        "policy": POLICY,
        "policy_cn": POLICY_CN,
        "replaced": replaced,
        "signatures": {k: str(inspect.signature(v)) for k, v in _ORIGINALS.items()},
        "reason": "；".join(reasons) if reasons else "4 个调用点全部替换成功",
    }
    return _STATUS


def status() -> dict[str, Any]:
    """已安装则返回 install() 的结果，否则返回未安装（不偷偷安装）。"""
    if _STATUS is None:
        return {"installed": False, "policy": POLICY, "replaced": [],
                "reason": "尚未调用 install()"}
    return _STATUS


def originals() -> dict[str, Callable[..., Any]]:
    """kerykeion 原函数（测试用：量化「不改会差多少」）。"""
    return dict(_ORIGINALS)


def render_status() -> str:
    """人话状态行（入口脚本打印；不一致时不许静默）。"""
    st = status()
    if st["installed"]:
        return f"民用时口径：{POLICY_CN}（已替换 {len(st['replaced'])} 个调用点）"
    return (f"⚠ 民用时口径**未生效**：{st.get('reason')}\n"
            f"  → 历史盘（1900 年前后）的时区偏移会退回 kerykeion 的「经度/15」口径，"
            f"`verify.py` 的「时区」项会如实判 FAIL——不假装通过。")


def _self_check() -> int:                                     # pragma: no cover - 手工入口
    from datetime import datetime

    print(render_status())
    n = datetime(1900, 1, 1, 0, 30)
    print(f"1900-01-01 00:30 Asia/Shanghai：{describe('Asia/Shanghai', n, 121.47)}")
    return 0


if __name__ == "__main__":                                    # pragma: no cover
    raise SystemExit(_self_check())
