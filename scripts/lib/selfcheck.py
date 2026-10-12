"""自检内核（B5）。CLI 在 scripts/verify.py，这里放可复用的检查函数。

五项：
  1 宫位一致性   环形反推落宫 == 报告里的 house 字段
  2 四柱一致性   sxtwl 复算年月日时柱（**立春日界**，附春节界对照）
  3 时区/夏令时  zoneinfo 复核 utc − local；中国 1986-1991 夏令时给提示
  4 两引擎偏差   十大行星 + 12 宫头 + 凯龙，逐项比 swisseph
  5 降级标记     读 degraded 字段 + precision_class

阈值（D1）：主行星/宫头 ≤ 0.05 角分；凯龙 ≤ 0.5 角分。
为什么凯龙松 10 倍：星历未生效时凯龙会退化成 Keplerian 近似，实测偏差
0.56~3.59 角分；0.5 这个阈值的作用是「抓星历没生效」，不是「抓精度极限」。
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from lib.engine import house_of
from lib.report import HOUSE_NAME_TO_NUM, SIGN_CN

MAIN_TOL_ARCMIN = 0.05
CHIRON_TOL_ARCMIN = 0.5

SWE_BODIES = [
    ("太阳", "Sun", "sun"), ("月亮", "Moon", "moon"),
    ("水星", "Mercury", "mercury"), ("金星", "Venus", "venus"),
    ("火星", "Mars", "mars"), ("木星", "Jupiter", "jupiter"),
    ("土星", "Saturn", "saturn"), ("天王星", "Uranus", "uranus"),
    ("海王星", "Neptune", "neptune"), ("冥王星", "Pluto", "pluto"),
]

GAN = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
ZHI = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]

#: 引擎的宫位制**显示名**（kerykeion `houses_system_name`）→ swisseph `hsys` 字节。
#: 名字取自 kerykeion 6.0.2 实测（13 个 id 逐个跑出来的原文），不是猜的。
HOUSE_SYSTEM_BYTES: dict[str, bytes] = {
    "Placidus": b"P",
    "Koch": b"K",
    "equal/ whole sign": b"W",          # 注意：W 的显示名就长这样（含空格与斜杠）
    "equal": b"A",
    "equal/Vehlow": b"V",
    "Regiomontanus": b"R",
    "Campanus": b"C",
    "Porphyry": b"O",
    "Alcabitius": b"B",
    "Polich/Page": b"T",
    "axial rotation system/Meridian houses": b"X",
    "Morinus": b"M",
    "horizon/azimut": b"H",
}
#: 高纬下 Placidus 退化时，引擎可能**静默换**成哪几种（用于点名，不用于甩锅）
_HIGH_LAT_FALLBACKS = (b"O", b"R", b"C", b"B", b"A", b"W")


def house_system_byte(params: dict) -> bytes:
    """从 `params.config` 取被测盘真实使用的宫位制字节（C1 / F-01）。

    优先用 v1.6.0 起写入的 `house_system_id`（写入时记下，最可靠）；老产物退回按
    显示名映射；再退回 Placidus 并**在 detail 里说明是退回值**（不假装知道）。
    """
    cfg = params.get("config") or {}
    explicit = cfg.get("house_system_id")
    if explicit:
        return str(explicit).encode("ascii", "replace")[:1] or b"P"
    name = str(cfg.get("house_system") or "")
    return HOUSE_SYSTEM_BYTES.get(name, b"P")


def _suspect_silent_switch(params: dict, jd: float, lat: float, lng: float,
                           hs: bytes, diff) -> list[str]:
    """宫头对不上时，看看是不是「引擎换了另一个宫位制」——点名它，别只说超阈值。

    审计 P0-2/P0-3：lat 66.6 时 `params.config.house_system` 仍写 Placidus，
    而宫头与 Porphyry 吻合到 0.0029′ —— 报告在谎报宫位制。
    """
    import swisseph as swe
    hits: list[str] = []
    for cand in _HIGH_LAT_FALLBACKS:
        if cand == hs:
            continue
        try:
            cusps, _ = swe.houses(jd, lat, lng, cand)
        except Exception:
            continue
        worst = max(abs(diff(cusps[i],
                             params["houses"][f"{i + 1}宫"]["cusp_absolute_degree"]))
                    for i in range(12))
        if worst <= 0.5:
            hits.append(f"宫头与 {cand.decode()} 号制吻合到 {worst:.4f}′"
                        f"（请求的是 {hs.decode()}）")
    return hits


def load_params(path: str | Path) -> tuple[dict, dict]:
    """返回 (params 段, 顶层 dict)。"""
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    return d.get("params", d), d


def _dms_signed(deg: float) -> float:
    return deg


def check_houses(params: dict) -> dict:
    """检查 1：环形反推 vs 报告 house 字段。"""
    cusps = [params["houses"][f"{i}宫"]["cusp_absolute_degree"]
             for i in range(1, 13)]
    bad = []
    total = 0
    for key, pt in params["planets"].items():
        total += 1
        got = house_of(pt["absolute_degree"], cusps)
        want = HOUSE_NAME_TO_NUM.get(pt["house"], 0)
        if got != want:
            bad.append(f"{pt.get('name_cn', key)}: 反推第{got}宫 != 报告第{want}宫")
    return {
        "ok": not bad,
        "detail": f"{total - len(bad)}/{total} 一致" if not bad
                  else "；".join(bad),
        "count": total,
        "bad": bad,
    }


def four_pillars(params: dict) -> dict:
    """sxtwl 复算四柱（**只算不比**）——排盘时写进 `params["sizhu"]` 用它。

    返回 `{"year","year_chunjie","month","day","hour","detail"}`；sxtwl 不可用时返回 `{}`。
    """
    try:
        import sxtwl
    except ImportError:
        return {}

    b = params["birth"]
    local = datetime.fromisoformat(b["local_datetime"])
    day = sxtwl.fromSolar(local.year, local.month, local.day)

    def gz(g) -> str:
        return GAN[g.tg] + ZHI[g.dz]

    y_lichun = gz(day.getYearGZ())          # 立春为界（八字标准）
    y_chunjie = gz(day.getYearGZ(True))     # 春节为界（另一口径）
    month = gz(day.getMonthGZ())
    dg = day.getDayGZ()
    day_s = gz(dg)
    hour = gz(sxtwl.getShiGz(dg.tg, local.hour))
    detail = (f"{y_lichun}年 {month}月 {day_s}日 {hour}时（立春日界）"
              + (f"；春节界为 {y_chunjie}年" if y_chunjie != y_lichun else ""))
    return {"year": y_lichun, "year_chunjie": y_chunjie,
            "month": month, "day": day_s, "hour": hour, "detail": detail}


def check_four_pillars(params: dict) -> dict:
    """检查 2：sxtwl 复算四柱，并与落盘的 `params["sizhu"]` 逐项比对。

    v1.6.0（P1-10）：v1.5.0 全路径 `return {"ok": True}`（假通过）。
    现在缺字段即 FAIL、值不符即 FAIL——最脆弱的历法逻辑终于有回归。
    """
    try:
        import sxtwl  # noqa: F401
    except ImportError as exc:
        return {"ok": True, "skipped": True,
                "detail": f"跳过（未安装 sxtwl: {exc}）；"
                          f"四柱复核请用系统 Python 跑 scripts/verify.py"}

    pillars = four_pillars(params)
    detail = pillars.pop("detail", "")
    stored = params.get("sizhu")
    if not isinstance(stored, dict):
        return {"ok": False, "detail":
                "params 里没有 `sizhu` 字段（四柱结果没有落盘，无法核对）——"
                "排盘脚本必须写入该字段", "pillars": pillars}
    diff = [f"{k}: 落盘 {stored.get(k)!r} != sxtwl 复算 {v!r}"
            for k, v in pillars.items() if str(stored.get(k)) != str(v)]
    return {"ok": not diff, "detail": detail + ("；一致" if not diff else "；" + "；".join(diff)),
            "pillars": pillars}


def check_timezone(params: dict) -> dict:
    """检查 3：zoneinfo 复核 utc − local；中国 1986-1991 夏令时给提示。"""
    from zoneinfo import ZoneInfo

    b = params["birth"]
    local_dt = datetime.fromisoformat(b["local_datetime"])
    utc_dt = datetime.fromisoformat(b["utc_datetime"])
    tz_name = b["timezone"]
    try:
        z = ZoneInfo(tz_name)
    except Exception as exc:
        return {"ok": False, "detail": f"时区 {tz_name} 无法解析: {exc}"}

    want = z.utcoffset(local_dt.replace(tzinfo=None))
    # utc_datetime 带 +00:00，local_datetime 带本地偏移 —— 都转成 naive 再减。
    # 偏移 = 本地 - UTC，所以取负号：naive(utc) - naive(local) 是反的。
    got = local_dt.replace(tzinfo=None) - utc_dt.replace(tzinfo=None)
    ok = want is not None and abs((want - got).total_seconds()) < 1

    # v1.6.0（P1-5 前半）：v1.5.0 这里用 `UTC{hours:+.1f}`，于是 1900 年那种**10 秒级**差异被
    # 四舍五入成同一个数字，输出「UTC+8.1（zoneinfo 认为应是 UTC+8.1）」这种**自相矛盾的 FAIL**。
    # 差 < 1 小时时改用 `+H:MM:SS`，两边就再也不会显示成同一个数。
    def _fmt(td) -> str:
        secs = int(round(td.total_seconds()))
        sign = "-" if secs < 0 else "+"
        secs = abs(secs)
        if secs % 3600 == 0:                    # 整小时：保持旧格式（测试与文档都在用它）
            return f"UTC{sign}{secs // 3600}"
        if secs < 3600:
            return f"UTC{sign}00:{secs // 60:02d}:{secs % 60:02d}"
        return f"UTC{sign}{secs // 3600}:{(secs % 3600) // 60:02d}:{secs % 60:02d}"

    detail = f"{tz_name}，{_fmt(got)}"
    if not ok and want is not None:
        detail += f"（zoneinfo 认为应是 {_fmt(want)}）"
    # v1.7.0（P1-5 结案）：历史 LMT 段已统一到 tzdata 口径（`lib/civil_time.py`），正常情况
    # 下 got == want、ok=True。这里把口径**并列印出来**：换了口径这件事必须看得见——藏起来就
    # 成了「同一条自检既不说算的是什么、也不说差在哪」。提示信息本身出问题不许把自检搞崩。
    local_naive = local_dt.replace(tzinfo=None)
    try:
        from lib import civil_time
        if civil_time.is_synthetic_lmt(tz_name, local_naive):
            detail += "；" + civil_time.describe(
                tz_name, local_naive, float(b.get("longitude") or 0.0))
    except (KeyError, TypeError, ValueError, OSError):
        detail += "；历史 LMT 口径提示不可用（`lib/civil_time.py` 未安装或时区不可解析）"

    notes = []
    # 中国 1986-1991 夏令时：出生在 4 月中~9 月中之间时容易出错
    if tz_name == "Asia/Shanghai" and 1986 <= local_dt.year <= 1991:
        dst = z.dst(local_dt.replace(tzinfo=None))
        if dst and dst.total_seconds() > 0:
            notes.append("中国 1986-1991 有夏令时，本次出生时间落在夏令时期内，"
                         "已由 tzdata 自动处理（人工核对时容易搞错 1 小时）")
        else:
            notes.append("中国 1986-1991 有夏令时；本次不在夏令时期内")
    return {"ok": ok, "detail": detail + ("；" + "；".join(notes) if notes else ""),
            "notes": notes}


def _active_backend() -> str | None:
    """本进程的主引擎名（`libephemeris` / `swisseph`）。

    判定顺序：先看环境变量 `KERYKEION_BACKEND`（入口脚本会 `install_default_backend()`
    设成 `swisseph`，这也是本 skill 的默认），再看 kerykeion 已加载的 `BACKEND_NAME`，
    最后默认 `swisseph`。**不能只看 kerykeion**——它反映的是「谁先 import」，
    同一份参数在 chart.py 与 verify.py 两个进程里会得到不同答案。
    """
    env = os.environ.get("KERYKEION_BACKEND", "").strip().lower()
    if env in ("swisseph", "libephemeris"):
        return env
    try:
        import kerykeion
        b = getattr(kerykeion, "BACKEND_NAME", None)
        if b:
            return b
    except Exception:                                # noqa: BLE001
        pass
    return "swisseph"                                # 本 skill 默认后端


def check_engines(params: dict) -> dict:
    """检查 4：两引擎交叉校验——拿**另一个引擎**独立复算，逐项比被测产物。

    v1.9.0：本 skill 默认走 `swisseph`（C 后端，快约 50 倍）。所以参照引擎必须跟着
    换：主引擎是 `swisseph` 时用 `libephemeris`（纯 Python，完全不同的代码与数据源）
    复算；主引擎是 `libephemeris` 时用 `swisseph`（pyswisseph）复算。

    历史教训（v1.6.0）：早期的「两引擎交叉校验」其实是**环境属性**——把主后端设成
    `swisseph` 后，它拿 `swe.calc_ut` 去比 `swe` 算出来的产物，成了自己跟自己比、
    偏差恒为 0，没有鉴别力。所以这里必须**按当前后端挑另一个引擎**，而不是写死一个。

    凯龙的例外：`libephemeris` 没有凯龙数据（联网才会退化下载），所以主引擎为
    `swisseph` 时凯龙**没有独立的第二来源**——它的可用性由首检 `verify_ephemeris()`
    的功能校验看守（真的用 se1 算一次凯龙），不在这里重复自比。
    """
    if _active_backend() == "swisseph":
        return _check_engines_vs_libephemeris(params)
    return _check_engines_vs_swisseph(params)


def _check_engines_vs_libephemeris(params: dict) -> dict:
    """主引擎 = swisseph 时的交叉校验：用 libephemeris 独立复算行星与宫头。

    libephemeris 用自带 LEB（JPL DE440）；实测与 swisseph 的差异：主行星 max ≈0.003′、
    宫头 max ≈0.009′、真交点 ≈0.002′ —— 都远在 0.05′ 阈值内，但确实来自两套独立实现，
    所以这条门禁对「主引擎算错」仍有鉴别力。
    """
    import libephemeris as le
    from lib import ephemeris as em

    b = params["birth"]
    lat, lng = b["latitude"], b["longitude"]
    utc = datetime.fromisoformat(b["utc_datetime"])
    ut = utc.hour + utc.minute / 60 + utc.second / 3600
    jd = le.julday(utc.year, utc.month, utc.day, ut, le.GREG_CAL)

    def diff(a: float, c: float) -> float:
        return ((a - c + 180) % 360 - 180) * 60        # 角分

    worst_main = 0.0
    rows = []
    for cn, swe_name, key in SWE_BODIES:
        pid = getattr(le, swe_name.upper())
        val = le.calc_ut(jd, pid)[0][0]
        d = diff(val, params["planets"][key]["absolute_degree"])
        worst_main = max(worst_main, abs(d))
        rows.append((cn, d))
    # 北交点（真交点）
    try:
        d = diff(le.calc_ut(jd, le.TRUE_NODE)[0][0],
                 params["planets"]["true_north_lunar_node"]["absolute_degree"])
        worst_main = max(worst_main, abs(d))
        rows.append(("北交点", d))
    except Exception:                                # noqa: BLE001
        pass

    hs = house_system_byte(params)
    try:
        cusps = le.houses_ex2(jd, lat, lng, hs[0])[0]
    except Exception as exc:                      # 极区/引擎异常要判 FAIL
        return {"ok": False, "worst_main": worst_main, "worst_cusp": None,
                "chiron": 0.0, "source": "se1（主引擎；无独立对照）",
                "house_system": hs.decode("ascii", "replace"), "rows": rows,
                "detail": f"宫头复算失败（宫位制 {hs.decode('ascii', 'replace')}，"
                          f"lat={lat}）：{exc}——引擎在高纬可能没有良定义宫头系统"}
    worst_cusp = 0.0
    for i in range(12):
        d = diff(cusps[i], params["houses"][f"{i + 1}宫"]["cusp_absolute_degree"])
        worst_cusp = max(worst_cusp, abs(d))

    silent = []
    if worst_cusp > MAIN_TOL_ARCMIN:
        silent = _suspect_silent_switch(params, jd, lat, lng, hs, diff)

    # 凯龙：无独立的第二来源（libephemeris 没有凯龙数据），所以统一拿
    # **swisseph + se1** 比一次——它不是「另一套独立实现」，而是「凯龙数据源是否真
    # 生效」的看守：se1 未加载时凯龙会退化成近似，偏差会明显变大（v1.5.0 实测
    # 0.56~3.59′），正好被 0.5′ 阈值抓住。
    import swisseph as swe
    use_se1 = em.ephemeris_status()[0]
    swe.set_ephe_path(str(em.ephe_dir()) if use_se1 else None)
    chiron_d = None
    try:
        xx, _ = swe.calc_ut(jd, swe.CHIRON, swe.FLG_SWIEPH | swe.FLG_SPEED)
        chiron_d = diff(xx[0], params["planets"]["chiron"]["absolute_degree"])
    except Exception as exc:                         # noqa: BLE001
        return {"ok": False, "detail": f"凯龙计算失败: {exc}"}

    ok_main = worst_main <= MAIN_TOL_ARCMIN
    ok_cusp = worst_cusp <= MAIN_TOL_ARCMIN
    ok_chiron = abs(chiron_d) <= CHIRON_TOL_ARCMIN
    src = "se1" if use_se1 else "Moshier 回退"
    detail = (f"主行星 max {worst_main:.3f}′（≤{MAIN_TOL_ARCMIN}）、"
              f"宫头 max {worst_cusp:.3f}′（≤{MAIN_TOL_ARCMIN}）、"
              f"凯龙 {abs(chiron_d):.3f}′（≤{CHIRON_TOL_ARCMIN}，{src}）；"
              f"参照引擎 libephemeris")
    if not (ok_main and ok_cusp and ok_chiron):
        bad = []
        if not ok_main:
            bad.append("主行星 " + ", ".join(f"{n}={d:+.3f}′"
                                            for n, d in rows
                                            if abs(d) > MAIN_TOL_ARCMIN))
        if not ok_cusp:
            bad.append(f"宫头 {worst_cusp:.3f}′"
                       + (f"（宫位制 {hs.decode('ascii', 'replace')}）"))
        if not ok_chiron:
            bad.append(f"凯龙 {abs(chiron_d):.3f}′ > {CHIRON_TOL_ARCMIN}′"
                       + ("（se1 未生效，凯龙退化成 Keplerian 近似）"
                          if not use_se1 else ""))
        if silent:
            bad.append("**疑似引擎静默换宫位制**：" + "；".join(silent))
        detail += " ← 超阈值：" + "；".join(bad)
    return {"ok": ok_main and ok_cusp and ok_chiron, "detail": detail,
            "worst_main": worst_main, "worst_cusp": worst_cusp,
            "chiron": chiron_d, "source": src, "rows": rows,
            "house_system": hs.decode("ascii", "replace"),
            "silent_switch": silent}


def _check_engines_vs_swisseph(params: dict) -> dict:
    """主引擎 = libephemeris 时的交叉校验：用 swisseph 独立复算（原 v1.5.0 逻辑）。

    凯龙比较时把星历路径指向落盘的 se1，若环境没装 se1 就退回 Moshier，
    此时凯龙偏差会明显变大 —— 这正好是「星历没生效」的信号。
    """
    import swisseph as swe

    from lib import ephemeris as em

    b = params["birth"]
    lat, lng, tz = b["latitude"], b["longitude"], b["timezone"]
    utc = datetime.fromisoformat(b["utc_datetime"])
    ut = utc.hour + utc.minute / 60 + utc.second / 3600
    jd = swe.julday(utc.year, utc.month, utc.day, ut, swe.GREG_CAL)
    use_se1 = em.ephemeris_status()[0]
    swe.set_ephe_path(str(em.ephe_dir()) if use_se1 else None)

    def diff(a: float, c: float) -> float:
        return ((a - c + 180) % 360 - 180) * 60        # 角分

    worst_main = 0.0
    rows = []
    for cn, swe_name, key in SWE_BODIES:
        pid = getattr(swe, swe_name.upper())
        xx, _ = swe.calc_ut(jd, pid, swe.FLG_SWIEPH | swe.FLG_SPEED)
        d = diff(xx[0], params["planets"][key]["absolute_degree"])
        worst_main = max(worst_main, abs(d))
        rows.append((cn, d))
    # 北交点（真交点）
    try:
        xx, _ = swe.calc_ut(jd, swe.TRUE_NODE, swe.FLG_SWIEPH)
        d = diff(xx[0], params["planets"]["true_north_lunar_node"]["absolute_degree"])
        worst_main = max(worst_main, abs(d))
        rows.append(("北交点", d))
    except Exception:
        pass

    # 凯龙
    chiron_d = None
    try:
        xx, _ = swe.calc_ut(jd, swe.CHIRON, swe.FLG_SWIEPH | swe.FLG_SPEED)
        chiron_d = diff(xx[0], params["planets"]["chiron"]["absolute_degree"])
    except Exception as exc:
        return {"ok": False, "detail": f"凯龙计算失败: {exc}"}

    # 12 宫头（v1.6.0 / C1 / P0-2）：**必须用被测盘自己的宫位制**。
    # v1.5.0 这里写死 `b"P"`，于是 `--house-system W/A/E/K` 必然假 FAIL（实测 W 的
    # 宫头 max 1167.958′ → exit 1），并把「结论：FAIL（未过: 两引擎偏差）」写进交付物；
    # 而 SKILL.md 对外宣称支持 13 个 id，inputs.py 也把 13 个都暴露给用户。
    hs = house_system_byte(params)
    try:
        cusps, _ascmc = swe.houses(jd, lat, lng, hs)
    except Exception as exc:                      # C2：极区/引擎异常要判 FAIL，不许崩在半成品上
        return {"ok": False, "worst_main": worst_main, "worst_cusp": None,
                "chiron": chiron_d, "source": "se1" if use_se1 else "Moshier 回退",
                "house_system": hs.decode("ascii", "replace"), "rows": rows,
                "detail": f"宫头复算失败（宫位制 {hs.decode('ascii', 'replace')}，"
                          f"lat={lat}）：{exc}——引擎在高纬可能没有良定义宫头系统"}
    worst_cusp = 0.0
    for i in range(12):
        d = diff(cusps[i], params["houses"][f"{i + 1}宫"]["cusp_absolute_degree"])
        worst_cusp = max(worst_cusp, abs(d))

    # C2 延伸：**引擎静默换宫位制**检测（审计 P0-2/P0-3：lat 66.6 时 params 仍写 Placidus，
    # 宫头却与 Porphyry 吻合到 0.0029′ —— 报告在谎报宫位制）。
    silent = []
    if worst_cusp > MAIN_TOL_ARCMIN:
        silent = _suspect_silent_switch(params, jd, lat, lng, hs, diff)

    ok_main = worst_main <= MAIN_TOL_ARCMIN
    ok_cusp = worst_cusp <= MAIN_TOL_ARCMIN
    ok_chiron = abs(chiron_d) <= CHIRON_TOL_ARCMIN
    src = "se1" if use_se1 else "Moshier 回退"
    detail = (f"主行星 max {worst_main:.3f}′（≤{MAIN_TOL_ARCMIN}）、"
              f"宫头 max {worst_cusp:.3f}′（≤{MAIN_TOL_ARCMIN}）、"
              f"凯龙 {abs(chiron_d):.3f}′（≤{CHIRON_TOL_ARCMIN}，{src}）")
    if not (ok_main and ok_cusp and ok_chiron):
        bad = []
        if not ok_main:
            bad.append("主行星 " + ", ".join(f"{n}={d:+.3f}′"
                                            for n, d in rows
                                            if abs(d) > MAIN_TOL_ARCMIN))
        if not ok_cusp:
            bad.append(f"宫头 {worst_cusp:.3f}′"
                       + (f"（宫位制 {hs.decode('ascii', 'replace')}）"))
        if not ok_chiron:
            bad.append(f"凯龙 {abs(chiron_d):.3f}′ > {CHIRON_TOL_ARCMIN}′"
                       + ("（se1 未生效，凯龙退化成 Keplerian 近似）"
                          if not use_se1 else ""))
        if silent:
            bad.append("**疑似引擎静默换宫位制**：" + "；".join(silent))
        detail += " ← 超阈值：" + "；".join(bad)
    return {"ok": ok_main and ok_cusp and ok_chiron, "detail": detail,
            "worst_main": worst_main, "worst_cusp": worst_cusp,
            "chiron": chiron_d, "source": src, "rows": rows,
            "house_system": hs.decode("ascii", "replace"),
            "silent_switch": silent}


def detect_used_house_system(params: dict) -> dict:
    """**排盘时就查一次**：引擎实际用的宫位制 == 我们请求的宫位制吗？

    审计 P0-3：lat 66.6 时 kerykeion 静默换成 Porphyry，而 `params.config.house_system`
    仍写 "Placidus" —— **报告在谎报宫位制**。这个函数在写盘前把真相取出来，调用方据此
    留痕（`house_system_actual` + 降级三处留痕），而不是等自检去猜。

    返回 `{"requested": "P", "actual": "O"|None, "note": str|None, "ok": bool}`。
    """
    import swisseph as swe
    b = params.get("birth") or {}
    try:
        utc = datetime.fromisoformat(b["utc_datetime"])
    except (KeyError, ValueError):
        return {"requested": "P", "actual": None, "note": "缺少 utc_datetime，跳过宫位制核对",
                "ok": True}
    lat, lng = b.get("latitude"), b.get("longitude")
    ut = utc.hour + utc.minute / 60 + utc.second / 3600
    jd = swe.julday(utc.year, utc.month, utc.day, ut, swe.GREG_CAL)
    hs = house_system_byte(params)
    name_of = {v: k for k, v in HOUSE_SYSTEM_BYTES.items()}

    def worst_for(code: bytes) -> float | None:
        try:
            cusps, _ = swe.houses(jd, lat, lng, code)
        except Exception:
            return None
        try:
            return max(abs(((cusps[i] - params["houses"][f"{i + 1}宫"]["cusp_absolute_degree"]
                             + 180) % 360 - 180) * 60) for i in range(12))
        except KeyError:
            return None

    w = worst_for(hs)
    if w is not None and w <= MAIN_TOL_ARCMIN:
        return {"requested": hs.decode(), "actual": hs.decode(), "note": None, "ok": True}
    # 请求的制算不出/对不上：找实际吻合的那一个
    for code in [*_HIGH_LAT_FALLBACKS, b"P", b"K", b"T", b"X", b"M", b"V", b"H"]:
        if code == hs:
            continue
        w2 = worst_for(code)
        if w2 is not None and w2 <= 0.5:
            return {"requested": hs.decode(), "actual": code.decode(),
                    "note": (f"引擎实际用的是 {name_of.get(code, code.decode())}"
                             f"（请求 {name_of.get(hs, hs.decode())}）"
                             f"——宫头吻合到 {w2:.4f}′"),
                    "ok": False}
    return {"requested": hs.decode(), "actual": None, "note":
            "请求的宫位制算不出宫头，且没有任何已知宫位制与落盘宫头吻合一"
            "（该纬度可能没有良定义宫位制）", "ok": False}


def check_degraded(params: dict, top: dict) -> dict:
    """检查 5：降级标记。"""
    deg = top.get("degraded") or params.get("degraded")
    apx = [pt.get("name_cn", k) for k, pt in params["planets"].items()
           if pt.get("precision_class") == "approximate"]
    if deg:
        return {"ok": False, "detail":
                f"报告声明的降级: {deg.get('affected_points')}"
                f"（{deg.get('reason')}）", "degraded": deg}
    if apx:
        return {"ok": True, "detail":
                f"无 degraded 字段；precision_class=approximate 的点: "
                f"{', '.join(apx)}"}
    return {"ok": True, "detail": "无"}


def verify_one(path: str | Path) -> dict:
    params, top = load_params(path)
    checks = [
        ("宫位一致性", check_houses(params)),
        ("四柱", check_four_pillars(params)),
        ("时区", check_timezone(params)),
        ("两引擎偏差", check_engines(params)),
        ("降级标记", check_degraded(params, top)),
    ]
    failed = [name for name, c in checks if not c["ok"]]
    return {"path": str(path), "name": params["birth"].get("name"),
            "checks": checks, "ok": not failed,
            "failed": failed,
            "skipped": [n for n, c in checks if c.get("skipped")]}


def render(res: dict) -> str:
    L = [f"verify: {res['path']}"]
    for name, c in res["checks"]:
        mark = "SKIP" if c.get("skipped") else ("OK" if c["ok"] else "FAIL")
        L.append(f"  [{mark}] {name:<10} {c['detail']}")
    L.append(f"  结论：{'PASS' if res['ok'] else 'FAIL'}"
             + (f"（未过: {', '.join(res['failed'])}）" if res["failed"] else ""))
    return "\n".join(L)
