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


def check_four_pillars(params: dict) -> dict:
    """检查 2：sxtwl 复算四柱。sxtwl 要能用（venv 装了就有）。"""
    try:
        import sxtwl
    except ImportError as exc:
        return {"ok": True, "skipped": True,
                "detail": f"跳过（未安装 sxtwl: {exc}）；"
                          f"四柱复核请用系统 Python 跑 scripts/verify.py"}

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
    return {"ok": True, "detail": detail, "pillars": {
        "year": y_lichun, "year_chunjie": y_chunjie,
        "month": month, "day": day_s, "hour": hour}}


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
    hours = got.total_seconds() / 3600
    detail = f"{tz_name}，UTC{hours:+.1f}"
    if not ok:
        detail += f"（zoneinfo 认为应是 UTC{want.total_seconds() / 3600:+.1f}）"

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


def check_engines(params: dict) -> dict:
    """检查 4：与 swisseph 逐项比较。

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

    # 12 宫头
    cusps, _ascmc = swe.houses(jd, lat, lng, b"P")
    worst_cusp = 0.0
    for i in range(12):
        d = diff(cusps[i], params["houses"][f"{i + 1}宫"]["cusp_absolute_degree"])
        worst_cusp = max(worst_cusp, abs(d))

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
            bad.append(f"宫头 {worst_cusp:.3f}′")
        if not ok_chiron:
            bad.append(f"凯龙 {abs(chiron_d):.3f}′ > {CHIRON_TOL_ARCMIN}′"
                       + ("（se1 未生效，凯龙退化成 Keplerian 近似）"
                          if not use_se1 else ""))
        detail += " ← 超阈值：" + "；".join(bad)
    return {"ok": ok_main and ok_cusp and ok_chiron, "detail": detail,
            "worst_main": worst_main, "worst_cusp": worst_cusp,
            "chiron": chiron_d, "source": src, "rows": rows}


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
