"""三限（tertiary progression）——v1.18.0 自研（引擎无实现）。

**口径方案先写定，再实现**——见 `references/10-盘型选择与优先级.md` §6.3.1。规则一句话：
**T I（出生后每 1 天 ≙ 1 个朔望月）＋ 出生地真实盘 ＋ 1.0° 紧容许度 ＋ 一年一切片**；
T II（1 朔望月 ≙ 1 年）作为**对照列**印出，不与 T I 混用。

本模块只做三件事：**按换算时刻起真实天象盘**、**筛三限→本命的紧容许度相位**、**把口径印出来**。
数值全部来自引擎（真实星历），本模块不重算任何天体位置。

边界（与方案 §6.3.1 第 7–8 条一致，改动要同步文档）：

- **不做**三限四轴推进（推进方法有多种，未定口径前不给）、**不做**逐月采样（月级触发回落流年）、
  **不做**组合/时空三限（依赖合成盘推进，属未接入项）。
- 报告必须印出：所用换算（T I／T II）、朔望月与回归年常量、offset 天数、容许度、切片粒度。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from lib.engine import NatalChart, house_of
from lib.report import ASPECT_CN, POINT_CN, SIGN_CN

#: 口径常量（写死；改这里要同步 references/10 §6.3.1）
SYNODIC_MONTH = 29.530588853      # 朔望月（1 个农历月）——本库采用（中文圈常用口径）
#: 月长的**另一套通行口径**：回归月／太阴月（英文圈主流）。同一个「1 天 ≙ 1 个月」的规则
#: 换用月长会得到**快约 8.09%** 的推进率（13.368 天/岁 vs 12.368 天/岁）。
#: 引用三限时必须声明所采月长——这是本技法最大的一处口径分歧。
TROPICAL_MONTH = 27.32158218
TROPICAL_YEAR = 365.2422          # 回归年
TERTIARY_SYSTEM = "T1"            # 本库主用 T I
TERTIARY_ASPECT_ORB = 1.0         # 三限（行星）→本命 相位的紧容许度（与次限 1°–1.5° 同档）
#: 三限→**四轴**的容许度更紧（各家给 30′–1°）；本库取 0.5°
TERTIARY_AXIS_ORB = 0.5
AXIS_POINTS = ("Ascendant", "Medium_Coeli", "Descendant", "Imum_Coeli")
SYSTEM_CN = {
    "T1": "T I（出生后每 1 天 ≙ 1 个朔望月）",
    "T2": "T II（出生后每 1 个朔望月 ≙ 1 年；同一比率在别的传承里叫「小限推运 minor progression」）",
}

CLASSICAL_PLANETS = ("Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn")
EXTRA = ("Uranus", "Neptune", "Pluto")
ALL_POINTS = CLASSICAL_PLANETS + EXTRA


def offset_days(age_years: float, *, system: str = TERTIARY_SYSTEM) -> float:
    """某「岁」对应的**出生后天数**。

    - **T I**：`岁 × 回归年 ÷ 朔望月`（≈12.368 天/岁）——出生后 1 天代表 1 个朔望月的人生
    - **T II**：`岁 × 朔望月`（≈29.531 天/岁）——出生后 1 个朔望月代表 1 年的人生
    """
    if system == "T1":
        return float(age_years) * TROPICAL_YEAR / SYNODIC_MONTH
    if system == "T2":
        return float(age_years) * SYNODIC_MONTH
    raise ValueError(f"未知的三限换算：{system!r}（只能是 T1/T2）")


def _parse_utc(subject) -> datetime:
    raw = str(getattr(subject, "iso_formatted_utc_datetime", "") or "")
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _local_of(target_utc: datetime, tz_str: str) -> datetime:
    from zoneinfo import ZoneInfo

    try:
        return target_utc.astimezone(ZoneInfo(tz_str))
    except Exception:                                  # noqa: BLE001 —— 时区坏了退回 UTC 并声明
        return target_utc.astimezone(timezone.utc)


def chart(subject, age_years: float, *, system: str = TERTIARY_SYSTEM) -> dict:
    """起一张三限盘（按换算时刻、**出生地**、真实星历）。"""
    from kerykeion import AstrologicalSubjectFactory, ChartDataFactory

    natal_utc = _parse_utc(subject)
    offset = offset_days(age_years, system=system)
    target_utc = natal_utc + timedelta(days=offset)
    local = _local_of(target_utc, str(subject.tz_str))
    ter = AstrologicalSubjectFactory.from_birth_data(
        name=f"三限{age_years:.2f}", year=local.year, month=local.month, day=local.day,
        hour=local.hour, minute=local.minute, lng=float(subject.lng),
        lat=float(subject.lat), tz_str=str(subject.tz_str), online=False)
    raw = ter.model_dump()
    planets = []
    for name in ALL_POINTS:
        p = raw.get(name.lower())
        if not p:
            continue
        planets.append({
            "planet": name, "planet_cn": POINT_CN.get(name, name),
            "sign_cn": SIGN_CN.get(str(p["sign"]), str(p["sign"])),
            "degree_in_sign": round(float(p["position"]), 4),
            "abs_pos": round(float(p["abs_pos"]), 6),
            "retrograde": bool(p.get("retrograde")),
        })
    # 三限 → 本命 的相位：用引擎的跨盘相位表（与合盘同源），再按**紧容许度**筛
    data = ChartDataFactory.create_synastry_chart_data(ter, subject)
    ter_names = {r["planet"] for r in planets}
    rows = []
    for a in data.aspects:
        if str(a.p1_name) not in ter_names:
            continue
        # 容许度分两档：合**四轴**更紧（各家 30′–1°），行星-行星 1°（见 references/10 §6.3.1）
        limit = (TERTIARY_AXIS_ORB if str(a.p2_name) in AXIS_POINTS
                 else TERTIARY_ASPECT_ORB)
        if float(a.orbit) > limit:
            continue
        rows.append({
            "planet": str(a.p1_name), "planet_cn": POINT_CN.get(str(a.p1_name), str(a.p1_name)),
            "aspect_cn": ASPECT_CN.get(str(a.aspect), str(a.aspect)),
            "natal_cn": POINT_CN.get(str(a.p2_name), str(a.p2_name)),
            "orb": round(float(a.orbit), 4),
            "is_axis": str(a.p2_name) in AXIS_POINTS,
            "limit": limit,
            "movement_cn": {"Applying": "入相", "Separating": "出相"}.get(
                str(getattr(a, "aspect_movement", "") or ""), "—"),
        })
    rows.sort(key=lambda r: r["orb"])
    moon = next((r for r in planets if r["planet"] == "Moon"), None)
    natal_cusps = NatalChart(subject).cusps
    alt = offset_days(age_years, system="T2")
    return {
        "age": round(float(age_years), 2),
        "system": system, "system_cn": SYSTEM_CN[system],
        "offset_days": round(offset, 4),
        "utc_datetime": target_utc.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "local_datetime": local.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "planets": planets,
        "moon_natal_house": (house_of(moon["abs_pos"], natal_cusps) if moon else None),
        "to_natal": rows,
        "alternative": {"system": "T2",
                        "offset_days": round(alt, 4),
                        "local_datetime": _local_of(
                            natal_utc + timedelta(days=alt),
                            str(subject.tz_str)).strftime("%Y-%m-%dT%H:%M:%S%z")},
        "engine": "kerykeion（按换算时刻起真实天象盘）",
        "note": "本库主用 T I；T II 只作对照列，不与 T I 混用；不做三限四轴与逐月采样",
    }


def series(subject, start_year: int, end_year: int, *,
           system: str = TERTIARY_SYSTEM) -> list[dict]:
    """区间内**每年一个切片**的三限盘（机读用；报告段与 `chart-data.json#/tertiary` 同源）。"""
    birth_year = int(str(getattr(subject, "iso_formatted_local_datetime", ""))[:4] or 0)
    out = []
    for year in range(int(start_year), int(end_year) + 1):
        age = year - birth_year
        if age < 0:
            continue
        item = chart(subject, age, system=system)
        item["year"] = year
        out.append(item)
    return out


def block(subject, start_year: int, end_year: int, *,
          system: str = TERTIARY_SYSTEM, orb: float = TERTIARY_ASPECT_ORB,
          width: int = 72, charts: list[dict] | None = None) -> list[str]:
    """报告段落【三限（tertiary progression）】——每年一个切片。"""
    from lib.mdtable import table as md_table
    from lib.render_classical import _head

    L = _head("三限（tertiary progression）", width, True, "10-6.3")
    L.append(f"  口径（v1.18.0 定案，见 references/10 §6.3.1）：本库主用 **{SYSTEM_CN[system]}**；"
             f"朔望月 {SYNODIC_MONTH} 天、回归年 {TROPICAL_YEAR} 天；")
    L.append(f"        换算＝岁 × 回归年 ÷ 朔望月（≈{TROPICAL_YEAR / SYNODIC_MONTH:.3f} 天/岁）；"
             f"三限盘＝按换算时刻在**出生地**起的真实天象盘；")
    L.append(f"        三限→本命相位按 **{orb:.1f}°（合四轴 {TERTIARY_AXIS_ORB:.1f}°）紧容许度**筛"
             f"（不套本命 6°/8°）；**一年一个切片**，月级触发回落流年；T II 只作对照列")
    L.append(f"        月长的另一套通行口径：**回归月 {TROPICAL_MONTH} 天**（英文圈主流）——"
             f"同样规则下年率 {TROPICAL_YEAR / TROPICAL_MONTH:.3f} 天/岁，比本库口径快约 "
             f"{(TROPICAL_YEAR / TROPICAL_MONTH) / (TROPICAL_YEAR / SYNODIC_MONTH) - 1:.2%}；引用时须声明月长")
    L.append("        三限是**阶梯式**的（换月前的盘不变），所以逐月采样只在换月时才有新信息；"
             "本库**不做** T III（未见此档），相邻档是四次限（朔望月口径）")
    data = charts if charts is not None else series(subject, start_year, end_year,
                                                    system=system)
    rows, detail = [], []
    for t in data:
        sun = next((r for r in t["planets"] if r["planet"] == "Sun"), None)
        moon = next((r for r in t["planets"] if r["planet"] == "Moon"), None)
        rows.append([
            t.get("year", "—"), f"{t['age']:.0f} 岁",
            str(t["local_datetime"])[:16].replace("T", " "),
            f"{t['offset_days']:.2f}",
            str(t["alternative"]["local_datetime"])[:16].replace("T", " "),
            f"{sun['sign_cn']} {sun['degree_in_sign']:.2f}°" if sun else "—",
            f"{moon['sign_cn']} {moon['degree_in_sign']:.2f}°" if moon else "—",
            f"{t['moon_natal_house']} 宫" if t["moon_natal_house"] else "—",
        ])
        hits = [r for r in t["to_natal"] if r["planet"] == "Moon"][:3] or t["to_natal"][:3]
        if hits:
            detail.append(
                f"    {t.get('year', '—')}（{t['age']:.0f} 岁）三限→本命"
                f"（行星 ≤{orb:.1f}°／四轴 ≤{TERTIARY_AXIS_ORB:.1f}°）："
                + "；".join(f"三限{r['planet_cn']} {r['aspect_cn']} 本命{r['natal_cn']} "
                            f"{r['orb']:.2f}°" for r in hits))
    if rows:
        L += md_table(["年", "年龄", "三限时刻（当地）", "offset(天)", "T II 时刻（对照）",
                       "三限太阳", "三限月亮", "月亮落本命宫"], rows,
                      align=["^", "^", "<", ">", "<", "<", "<", ">"])
    L += detail
    L.append("    说明：三限＝「一天 ≙ 一个朔望月」的象征换算（`references/04` 术语表同此口径），"
             "填次限与行运之间的中短期空档；**换算式有两套**（T II 那一比率在别的传承里叫"
             "「小限推运」），引用前先看上面用的是哪一套；")
    L.append("          **不做**三限四轴推进与逐月采样（推进方法未定口径；月级触发请用流年）")
    return L
