"""星历层的公共部分：日志静音、日采样分块。

为什么不用 SKILL.md 曾经写的 `2>/dev/null`：
  libephemeris 每算一次缺失天体就打两行警告到 stderr。实测一次
  2026-2028 流年会产出 6,035 行 / 1,056,027 字节，而真正有价值的
  traceback 就淹没在里面（前序就是这样漏看了一次崩溃）。
  正确做法是把「已知的降级噪声」关掉，而不是把整个 stderr 扔掉。
"""
from __future__ import annotations

import hashlib
import logging
import os
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Sequence

from lib import SKILL_ROOT as _SKILL_ROOT

# 单块采样上限。与 EphemerisDataFactory 的默认 730 不同：3 年 = 1096 天，
# 所以要抬到 1200；再往上抬只会让内存峰值变大，年限增长仍会撞墙，
# 所以超过 3 年的区间一律分块（见 sample_daily）。
BLOCK_DAYS = 1200
BLOCK_YEARS = 3

_log_state: dict[str, Any] = {"quiet": False, "verbose": False}
# 星历状态只探测一次（verify_ephemeris 要读文件系统 + 算一次凯龙）
_state: dict[str, Any] = {"ephe_checked": False, "ephe_ok": False,
                          "ephe_msg": ""}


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


# ───────────────────────────  瑞士星历表（se1）  ───────────────────────────
#
# 为什么需要它：kerykeion 6.x 底层是 libephemeris，随包只带 base_core.leb2，
# 里面没有 body 15（凯龙）。于是每次算凯龙都退化成 Keplerian 多历元近似，
# 实测与 se1 星历差 0.56~3.59 角分 —— 是主行星偏差（0.0065 角分）的约 550 倍。
# 主行星和宫位不换引擎（它们本来就一致），只把凯龙补上。

EPHE_BASE = "https://raw.githubusercontent.com/aloistr/swisseph/master/ephe/"
EPHE_FILES = {"seas_18.se1": 223004,      # 小行星（含凯龙）
              "sepl_18.se1": 484061,      # 主行星
              "semo_18.se1": 1304771}     # 月球
CHIRON = 15
FLG_SWIEPH = 2
FLG_SPEED = 256


def pkg_dir() -> Path:
    """当前解释器的 site-packages 目录。"""
    return Path(sys.prefix) / ("Lib/site-packages" if sys.platform == "win32"
                               else "lib/python%d.%d/site-packages"
                               % sys.version_info[:2])


def venv_dir() -> Path:
    return _SKILL_ROOT / "venv"


def venv_python() -> Path:
    """本 skill 的 venv 解释器（不存在也算出来，交给调用方判断）。"""
    return venv_dir() / ("Scripts/python.exe" if sys.platform == "win32"
                         else "bin/python")


def ephe_dir() -> Path:
    """se1 落盘位置：**始终指向本 skill 的 venv**，与当前解释器无关。

    为什么不能直接用 `pkg_dir()`（踩过）：`scripts/setup.py` 是用**系统 Python**
    启动的（它要先建 venv，所以不能依赖 venv 存在），此时 `sys.prefix` 是系统
    Python —— 星历会被下到系统的 site-packages 里，而真正跑排盘的是 venv，
    于是首检报「星历缺失」、`setup.py` 以 exit 1 结束。冷装实测就是这个结果。

    pyswisseph 是单个 .pyd，没有自带 ephe 目录，所以必须显式
    `swe.set_ephe_path()` —— 它不会自己去 site-packages/swisseph/ 找。
    """
    sub = "Lib/site-packages" if sys.platform == "win32" else "lib/site-packages"
    return venv_dir() / sub / "swisseph" / "ephe"


# ── 默认星历后端（v1.9.0）────────────────────────────────────────────
# kerykeion 支持两个后端，它在 **import 时**读 `KERYKEION_BACKEND` 决定用哪个：
#   - `libephemeris`（库自带默认）：纯 Python，慢；凯龙无数据、退化成近似。
#   - `swisseph`：C 库，实测快约 50 倍；凯龙用 se1（真星历）。
# 实测一次 7 年流年：libephemeris ≈88 s、swisseph ≈2–3 s，所以本 skill 默认改走
# swisseph。必须**先于** `import kerykeion` 执行；三入口都在 import kerykeion 之前
# 先 `from lib import ephemeris`，所以在这里设最稳。任何显式设置都优先（setdefault）。
def install_default_backend() -> str:
    """把默认后端设成 swisseph（C 库），并给 KERYKEION_EPHE_PATH 指到有 se1 的目录。

    找不到任何含 `.se1` 的目录时**不设路径**：kerykeion 会退回自带的
    Moshier 解析星历（精度略低但能跑），此时 `selfcheck.check_engines` 会如实报出。
    """
    os.environ.setdefault("KERYKEION_BACKEND", "swisseph")
    if os.environ.get("KERYKEION_BACKEND", "").strip().lower() == "swisseph":
        for cand in (ephe_dir(), pkg_dir() / "swisseph" / "ephe"):
            try:
                if cand.is_dir() and any(cand.glob("*.se1")):
                    os.environ.setdefault("KERYKEION_EPHE_PATH", str(cand))
                    break
            except OSError:
                continue
    return os.environ.get("KERYKEION_BACKEND", "")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def missing_ephemeris() -> dict:
    """返回 {文件名: 实际状况}，只含「缺失或大小异常」的。"""
    d = ephe_dir()
    bad: dict[str, str] = {}
    for name, want in EPHE_FILES.items():
        f = d / name
        if not f.exists():
            bad[name] = "缺失"
        elif want and f.stat().st_size != want:
            bad[name] = f"大小异常 {f.stat().st_size} != {want}"
    return bad


def ensure_ephemeris(force: bool = False, timeout: int = 30) -> dict:
    """缺失才下载（幂等）。不写死 sha256 —— 官方 se1 会随版本更新，
    写死会让「能用」的安装被判成坏的；改用功能校验（verify_ephemeris）。
    """
    d = ephe_dir()
    d.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {"dir": str(d), "downloaded": [], "errors": []}
    for name, want in EPHE_FILES.items():
        f = d / name
        if f.exists() and not force and (not want or f.stat().st_size == want):
            continue
        url = EPHE_BASE + name
        try:
            with urllib.request.urlopen(url, timeout=timeout) as resp, \
                    open(f, "wb") as out:
                out.write(resp.read())
            size = f.stat().st_size
            if want and size != want:
                result["errors"].append(f"{name}: 大小 {size} != 预期 {want}")
            else:
                result["downloaded"].append(name)
        except Exception as exc:                       # 网络/权限都归到这里
            result["errors"].append(f"{name}: {exc}")
    return result


def verify_ephemeris() -> tuple[bool, str]:
    """功能校验：真的用 se1 算一次凯龙。成功才算星历可用。"""
    bad = missing_ephemeris()
    if bad:
        return False, "星历文件不完整: " + "; ".join(f"{k}({v})"
                                                 for k, v in bad.items())
    try:
        import swisseph as swe
    except ImportError as exc:
        return False, f"pyswisseph 未安装: {exc}"
    swe.set_ephe_path(str(ephe_dir()))
    jd = swe.julday(1998, 1, 29, 4 + 7 / 60.0, swe.GREG_CAL)
    try:
        xx, _ = swe.calc_ut(jd, swe.CHIRON, swe.FLG_SWIEPH | swe.FLG_SPEED)
    except Exception as exc:
        return False, f"swe.calc_ut(CHIRON) 失败: {exc}"
    return True, f"凯龙 {xx[0]:.6f}°（seas_18.se1 生效）"


def chiron_deg(jd: float) -> tuple[float, float]:
    """某儒略日的凯龙黄经/黄纬（se1）。用前必须先 verify_ephemeris()。"""
    import swisseph as swe
    swe.set_ephe_path(str(ephe_dir()))
    xx, _ = swe.calc_ut(jd, swe.CHIRON, swe.FLG_SWIEPH | swe.FLG_SPEED)
    return float(xx[0]), float(xx[1])


def patch_chiron(subject) -> float:
    """把一张星盘的凯龙黄经换成 se1 的值。

    只改黄经/黄纬/星座内度数，**不动 speed**：speed 留着 libephemeris 的值
    （同源、连续），避免自造混合值。
    返回改动量（度），便于调用方记录。
    """
    jd = float(subject.julian_day)
    if getattr(subject, "chiron", None) is None:
        # v1.6.0（P1-3）：设 `KERYKEION_BACKEND=swisseph` 时引擎不返回凯龙，
        # v1.5.0 会在这里抛 `AttributeError: 'NoneType' object has no attribute 'abs_pos'`
        # ——排盘直接崩在半成品上。这里如实返回 0.0（未打补丁），由 `apply_chiron` 记降级。
        return 0.0
    lon, lat = chiron_deg(jd)
    delta = lon - float(subject.chiron.abs_pos)
    subject.chiron.abs_pos = lon
    subject.chiron.position = lon % 30
    subject.chiron.ecliptic_latitude = lat
    # v1.6.0（F-18a）：打上补丁之后，`precision_class` 不能还是 `approximate`。
    # v1.5.0 这里不改该字段，于是同一份产物里一处说「凯龙数据源 se1」、
    # 另一处说「precision_class=approximate 的点: 凯龙星」——自己打自己。
    try:
        subject.chiron.precision_class = "ephemeris"     # se1（Swiss Ephemeris）
    except Exception:                    # noqa: BLE001 — 模型不允许赋值时也不该挡住排盘
        pass
    return delta


def ephemeris_status(use_cache: bool = True) -> tuple[bool, str]:
    """星历可用性（结果缓存一次；force 探测用 use_cache=False）。"""
    if not use_cache or not _state["ephe_checked"]:
        ok, msg = verify_ephemeris()
        _state.update(ephe_checked=True, ephe_ok=ok, ephe_msg=msg)
    return bool(_state["ephe_ok"]), str(_state["ephe_msg"])


def apply_chiron(subject) -> dict | None:
    """给一张星盘的凯龙换成 se1；星历不可用时返回降级标记而不动手。

    降级标记会一路带到 `_params.json` 顶层和报告抬头（D5：不允许静默降级）。
    """
    ok, msg = ephemeris_status()
    if not ok:
        return {"reason": msg, "affected_points": ["Chiron"],
                "source": "libephemeris-keplerian-fallback"}
    if getattr(subject, "chiron", None) is None:
        # 当前后端（如 `KERYKEION_BACKEND=swisseph`）没有返回凯龙 → 不许静默（硬规则 9）
        return {"reason": "当前引擎后端没有返回凯龙（`KERYKEION_BACKEND` 非 libephemeris？）",
                "affected_points": ["Chiron"], "source": "backend-unavailable"}
    patch_chiron(subject)
    return None
