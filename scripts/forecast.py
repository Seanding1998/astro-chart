#!/usr/bin/env python3
"""
本命盘 + 逐年逐月流年天象 + 次限推运，一次生成全部。

用法:
  python forecast.py --name 张三 --date 1990-01-20 --time 09:20 \
      --lat 34.7466 --lng 113.6254 --tz Asia/Shanghai \
      --city Zhengzhou --nation CN --start-year 2026 --end-year 2028

产出到 --outdir （不给就在**桌面**建 <今天>_<盘名>_流年<起>-<止>/，见下）:
  完整报告.md          本命盘 + 逐月天象 + 次限，直接读这个
  流年相位.csv/.json    全部精准相位，机器处理用
  本命盘.svg            星盘图
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import ephemeris as eph_mod  # noqa: E402  (见下方 quiet/分块)
eph_mod.install_default_backend()     # v1.9.0：默认 C 后端（须先于 import kerykeion）
from lib import report as report_mod  # noqa: E402
from lib.engine import house_of as lib_house_of  # noqa: E402
from lib import exitcodes, product_check  # noqa: E402  —— ⑧ 产物闸门
from lib import inputs  # noqa: E402  —— 参数校验（输入错误一律 INPUT=3）
from lib import render_classical  # noqa: E402  —— v1.2.0 古典技法段（宫主星/接纳互容/应期/模板）
from lib.mdtable import table as md_table
from lib.report import ASPECT_CN  # noqa: E402  —— 相位中文名唯一权威在 lib/report.py

from kerykeion import (
    AstrologicalSubjectFactory,
    ChartDataFactory,
    ChartDrawer,
    EclipseFactory,
    LunationFinderFactory,
    SecondaryProgressionFactory,
    SignIngressFactory,
    TransitsTimeRangeFactory,
)

CST = timezone(timedelta(hours=8))

# 流年 CSV/JSON 的列：唯一权威在 lib/forecast_consts.py（产物闸门也要读它）。
from lib.forecast_consts import EVENT_COLUMNS  # noqa: E402

SIGN_CN = {
    "Ari": "白羊", "Tau": "金牛", "Gem": "双子", "Can": "巨蟹",
    "Leo": "狮子", "Vir": "处女", "Lib": "天秤", "Sco": "天蝎",
    "Sag": "射手", "Cap": "摩羯", "Aqu": "水瓶", "Pis": "双鱼",
}

POINT_CN = {
    "Sun": "太阳", "Moon": "月亮", "Mercury": "水星", "Venus": "金星",
    "Mars": "火星", "Jupiter": "木星", "Saturn": "土星", "Uranus": "天王星",
    "Neptune": "海王星", "Pluto": "冥王星", "Chiron": "凯龙星",
    "True_North_Lunar_Node": "北交点", "Mean_North_Lunar_Node": "北交点",
    "True_South_Lunar_Node": "南交点", "Mean_Lilith": "莉莉丝",
    "True_Lilith": "莉莉丝", "Ascendant": "上升", "Medium_Coeli": "天顶",
    "Descendant": "下降", "Imum_Coeli": "天底", "Pars_Fortunae": "福点",
}

PHASE_CN = {"new": "新月", "full": "满月",
            "first_quarter": "上弦", "last_quarter": "下弦"}

HOUSE_CN = ["一", "二", "三", "四", "五", "六",
            "七", "八", "九", "十", "十一", "十二"]

SLOW = ("Jupiter", "Saturn", "Uranus", "Neptune", "Pluto")
FAST = ("Sun", "Venus", "Mercury")

# 流年取样要算的点。两个约束：
#   1. 升/天顶不算流年星 —— 它们一天扫过全盘，会产生海量假信号
#   2. 这里的点必须都在本命盘默认点位里（默认含 17 个：十大行星 + 四轴 +
#      凯龙 + 南北交点）。不在此列的（如 Mean_Lilith）Kerykeion 只会打一行
#      stderr 警告然后静默不检测，报告就会缺内容 —— 宁可不列。
TRANSIT_POINTS = ["Sun", "Mercury", "Venus", "Mars", "Jupiter", "Saturn",
                  "Uranus", "Neptune", "Pluto", "Chiron",
                  "True_North_Lunar_Node"]

NATAL = None
NATAL_CUSPS: list[float] = []


def cn_point(name: str) -> str:
    return POINT_CN.get(name, name)


def cn_aspect(name: str) -> str:
    return ASPECT_CN.get(name, name)


def w(s: str) -> int:
    """显示宽度：中日韩字符占 2 列，否则中文表格对不齐"""
    return sum(2 if ord(c) > 0x2E80 else 1 for c in s)


def pad(s: str, width: int, align: str = "<") -> str:
    gap = max(0, width - w(s))
    if align == ">":
        return " " * gap + s
    if align == "^":
        left = gap // 2
        return " " * left + s + " " * (gap - left)
    return s + " " * gap


def to_cst(iso: str) -> datetime:
    return to_utc(iso).astimezone(CST)


def to_utc(iso: str) -> datetime:
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def house_of(deg: float, cusps: list[float]) -> int:
    """环形落宫判定 —— 实现统一在 lib/engine.py，这里只做转发。

    本地那版（`start <= deg < end` 分支 + 兜底 return 1）与 lib 版在三张盘的
    每一度（0.0~359.9，步长 0.1）上结果完全一致，所以合并是零风险；
    合并的理由是别让两份环形逻辑各自漂移（前序正是一次环形判定写错导致返工）。
    """
    return lib_house_of(deg, cusps)


# ─────────────────────────────  本命盘  ─────────────────────────────

NATAL_MAIN = ["sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn",
              "uranus", "neptune", "pluto", "chiron", "true_north_lunar_node"]

CUSP_KEYS = ["first_house", "second_house", "third_house", "fourth_house",
             "fifth_house", "sixth_house", "seventh_house", "eighth_house",
             "ninth_house", "tenth_house", "eleventh_house", "twelfth_house"]


def natal_section(birth: dict, label: str, degraded: dict | None = None) -> str:
    n = NATAL.model_dump()
    L = ["=" * 72, "                    本 命 盘", "=" * 72,
         f"  出生: {birth['date']} {birth['time']}   {label}",
         f"  地点: {birth['city'] or ''} {birth['lat']}°N, {birth['lng']}°E",
         f"  儒略日: {round(n['julian_day'], 5)}    "
         f"昼夜: {'日盘' if NATAL.is_diurnal else '夜盘'}",
         f"  黄道: {n['zodiac_type']}   宫位制: {n['houses_system_name']}"]
    # v1.22.0：默认 modern＝只出现代盘；dual/classical 才印两张盘的分工。
    from lib import frames as _fr

    _t = _fr.get_tradition()
    if _t == _fr.TRADITION_DUAL:
        L.append(f"  现代盘: {n['houses_system_name']} + 引擎 orb 相位"
                 f"（本命盘表 / 流年天象 / 次限 / 应期 等段）")
        L.append("  古典盘: 整宫制（上升星座起算，自算）+ 整宫相位"
                 "（宫主星与接纳互容 / 古典判定 / 断语取用神 等段）")
        L.append("  ⓘ 两盘**行星位置完全相同**，只有「落宫」与「相位口径」不同；"
                 "古典题读古典盘、现代题读现代盘")
    elif _fr.is_whole_sign():
        L.append("  流派: classical —— 全产物按**整宫制 + 整宫相位**（自算）")
    else:
        L.append(f"  流派: modern —— 现代盘（{n['houses_system_name']} + 引擎 orb 相位）；"
                 "04/05/06 的古典技法段按**现代坐标**印，是口径对照版，不作古典结论")
        L.append("  ⓘ 要古典盘（整宫制 + 整宫相位）加 `--tradition classical`；"
                 "要两盘对照加 `--tradition dual`")
    if degraded:
        L.append(f"  ⚠ 数据降级: {', '.join(degraded['affected_points'])}"
                 f"（{degraded['reason']}）")
    L += ["", "-" * 72, "  【行星与虚点】", "-" * 72]
    # v1.8.3：生成端直接输出 Markdown 表格（HTML 渲染成 <table>，纯文本里按显示宽度对齐）
    planet_rows = []
    for key in NATAL_MAIN:
        p = n[key]
        planet_rows.append([
            cn_point(p["name"]), SIGN_CN.get(p["sign"], p["sign"]), f"{p['position']:.2f}",
            f"第{HOUSE_CN[house_of(p['abs_pos'], NATAL_CUSPS) - 1]}宫",
            "逆" if p["retrograde"] else "—", f"{p['speed']:.4f}"])
    L += md_table(["天体", "星座", "度数", "宫位", "逆行", "速度"], planet_rows,
                  align=["<", "<", ">", "<", "^", ">"])

    L += ["", "-" * 72, "  【宫位 / 四轴】", "-" * 72]
    cusp_rows = []
    for i, key in enumerate(CUSP_KEYS):
        c = n[key]
        axis = {1: "上升 ASC", 4: "天底 IC", 7: "下降 DSC",
                10: "天顶 MC"}.get(i + 1, "—")
        cusp_rows.append([f"第{HOUSE_CN[i]}宫", SIGN_CN.get(c["sign"], c["sign"]),
                          f"{c['abs_pos']:.2f}°", axis])
    L += md_table(["宫", "宫头星座", "宫头黄经", "四轴"], cusp_rows, align=["<", "<", ">", "<"])

    L += ["", "-" * 72, "  【本命相位】", "-" * 72]
    data = ChartDataFactory.create_natal_chart_data(NATAL)
    aspect_rows = [[cn_point(a.p1_name), cn_aspect(a.aspect), cn_point(a.p2_name),
                    f"{a.orbit:.2f}"]
                   for a in sorted(data.aspects, key=lambda x: x.orbit)]
    L += md_table(["天体", "相位", "天体", "误差°"], aspect_rows, align=["<", "<", "<", ">"])
    return "\n".join(L)


# ────────────────────────────  流年天象  ────────────────────────────

def compute_transits(start_year: int, end_year: int) -> list:
    points = eph_mod.sample_daily(
        lat=NATAL.lat, lng=NATAL.lng, tz_str=NATAL.tz_str,
        start_year=start_year, end_year=end_year,
        points=TRANSIT_POINTS,
    )
    factory = TransitsTimeRangeFactory(NATAL, points, active_points=TRANSIT_POINTS)
    events = factory.get_transit_events(refine_exact_moments=True).events
    events = eph_mod.dedup_events(events)

    # 采样会多探一天（pad_days），用来给端点当天的成相做细化；
    # 但报告区间就是 [start_year, end_year]，把探出去的那天筛掉。
    # 用北京时间筛（报告里的时刻也是北京时间），否则跨年那几小时会对不上。
    return [e for e in events
            if e.p1_name != e.p2_name
            and e.p1_name not in ("Ascendant", "Medium_Coeli",
                                  "Descendant", "Imum_Coeli")
            and e.exact_moment
            and start_year <= to_cst(e.exact_moment).year <= end_year
            and e.min_orb is not None and e.min_orb < 0.05]


def compute_eclipses(start_year: int, end_year: int) -> dict:
    out = defaultdict(list)
    res = EclipseFactory.search_global(start_year=start_year, count=40)

    def add(items, kind):
        for ecl in items:
            try:
                dt = to_cst(str(ecl.datestamp))
            except ValueError:
                continue
            if not (start_year <= dt.year <= end_year):
                continue
            deg = ecl.ecliptic_longitude
            h = house_of(deg, NATAL_CUSPS)
            out[dt.year].append((dt, f"{kind} {SIGN_CN.get(ecl.sign, ecl.sign)}"
                                      f"{getattr(ecl, 'degree', deg):.1f}°"
                                      f"  落本命第{HOUSE_CN[h - 1]}宫"))

    add(res.solar_eclipses, "日食")
    add(res.lunar_eclipses, "月食")
    return out


def _row_key(t):
    """排序键：先按时间；时间相同时用对象的内容属性打破平局。
    （原先直接 sorted([(dt, obj)]) 在 dt 相同时会退化为比较 obj，
    而 TransitEventModel 不支持 < ，会抛 TypeError。）

    实测本 skill 的 2026-2028 区间里确有并列时刻（本人盘 2028-07-29 01:32
    同时有「北交点合水星」与「土星三合北交点」），所以必须有第二段键。
    末段 repr(obj) 是兜底：万一某个事件对象的上面六个属性全空，仍能定序。
    """
    dt, obj = t
    extra = tuple(str(getattr(obj, attr, "")) for attr in
                  ("p1_name", "p2_name", "aspect", "planet", "phase", "sign"))
    return (dt, extra, repr(obj)[:200])


def _event_key(e):
    """流年事件的稳定排序键：时刻 + 内容，供按事件排序的地方共用。"""
    return (e.exact_moment, e.p1_name or "", e.p2_name or "", e.aspect or "")


def monthly_section(events: list, start_year: int, end_year: int,
                    ecl_by_year: dict) -> str:
    buckets = defaultdict(list)
    for e in events:
        dt = to_cst(e.exact_moment)
        buckets[(dt.year, dt.month)].append((dt, e))

    lun_by_month = defaultdict(list)
    for l in LunationFinderFactory.from_iso_range(
            f"{start_year}-01-01", f"{end_year}-12-31").lunations:
        dt = to_cst(l.iso_utc)
        lun_by_month[(dt.year, dt.month)].append((dt, l))

    ing_by_month = defaultdict(list)
    for i in SignIngressFactory.from_iso_range(
            f"{start_year}-01-01", f"{end_year}-12-31").ingresses:
        if i.planet not in SLOW + ("Mars", "Chiron"):
            continue
        dt = to_cst(i.iso_utc)
        ing_by_month[(dt.year, dt.month)].append((dt, i))

    L = ["", "", "=" * 72,
         f"          逐 月 天 象  ({start_year} - {end_year})", "=" * 72,
         "  时间均为北京时间。只列『精准成相』的时刻（误差 0°）。", "",
         "  读法: 『流年X 相 本命Y』= 天上的 X 星此刻正与本命盘的 Y 点成该相位。",
         "        例: 『流年木星 刑 本命土星』= 天上的木星走到与本命土星成 90° 处。",
         "",
         "  分层: 慢行星(木土天海冥) = 长期主题，管全年；",
         "        火星 = 当月触发点；日水金 = 细碎相位太多，另存 CSV（行运点集合里没有月亮）。"]

    for year in range(start_year, end_year + 1):
        L += ["", "", "#" * 72, f"#  {year} 年", "#" * 72]

        year_slow = sorted(
            ((dt, e) for (y, _m), items in buckets.items() if y == year
             for dt, e in items if e.p1_name in SLOW),
            key=lambda t: (t[0], t[1].p1_name, t[1].p2_name, t[1].aspect),
        )
        if year_slow:
            L += ["", f"  ── {year} 年主线（慢行星精准过运，全年就这几条）──"]
            # v1.8.3：生成端直接输出 Markdown 表格
            L += ["  " + x for x in md_table(
                ["日期", "流年点", "相位", "本命点"],
                [[dt.strftime("%m/%d"), f"流年{cn_point(e.p1_name)}",
                  cn_aspect(e.aspect), f"本命{cn_point(e.p2_name)}"]
                 for dt, e in year_slow])]

        if ecl_by_year.get(year):
            L += ["", f"  ── {year} 年日月食 ──"]
            L += ["  " + x for x in md_table(
                ["时刻", "说明"],
                [[dt.strftime("%m/%d %H:%M"), txt] for dt, txt in sorted(ecl_by_year[year])])]

        for month in range(1, 13):
            items = sorted(buckets.get((year, month), []), key=_row_key)
            luns = sorted(lun_by_month.get((year, month), []), key=_row_key)
            ings = sorted(ing_by_month.get((year, month), []), key=_row_key)
            if not (items or luns or ings):
                continue

            L += ["", "-" * 72, f"  【{year} 年 {month} 月】", "-" * 72]

            if luns:
                L.append("    ◆ 月相（看该月主题落在哪个生活领域）:")
                L += ["  " + x for x in md_table(
                    ["时刻", "月相", "星座", "度数", "落本命宫"],
                    [[dt.strftime("%m/%d %H:%M"), PHASE_CN.get(l.phase, l.phase),
                      SIGN_CN.get(l.moon.sign, l.moon.sign), f"{l.moon.position:.1f}°",
                      f"第{HOUSE_CN[house_of(l.moon.abs_pos, NATAL_CUSPS) - 1]}宫"]
                     for dt, l in luns], align=["<", "<", "<", ">", "<"])]

            if ings:
                L.append("    ◆ 换座:")
                L += ["  " + x for x in md_table(
                    ["时刻", "天体", "换座", "备注"],
                    [[dt.strftime("%m/%d %H:%M"), cn_point(i.planet),
                      f"{SIGN_CN.get(i.from_sign, i.from_sign)} → {SIGN_CN.get(i.sign, i.sign)}",
                      "逆行退回" if i.retrograde else "—"] for dt, i in ings])]

            slow = [(dt, e) for dt, e in items if e.p1_name in SLOW]
            mars = [(dt, e) for dt, e in items if e.p1_name == "Mars"]
            other = [(dt, e) for dt, e in items
                     if e.p1_name in ("Chiron", "True_North_Lunar_Node")]

            for title, group in (("慢行星过运（长期主题）", slow),
                                 ("火星过运（当月触发）", mars),
                                 ("其他（凯龙/交点）", other)):
                if not group:
                    continue
                L.append(f"    ◆ {title}:")
                L += ["  " + x for x in md_table(
                    ["时刻", "行运", "相位", "本命"],
                    [[dt.strftime("%m/%d %H:%M"), f"流年{cn_point(e.p1_name)}",
                      cn_aspect(e.aspect), f"本命{cn_point(e.p2_name)}"]
                     for dt, e in group])]

            fast = [e for _, e in items if e.p1_name in FAST]
            if fast:
                L.append(f"    （本月另有 {len(fast)} 条日水金细碎相位，见 CSV——"
                 f"行运点集合里没有月亮，所以文件名与提示语都写「日水金」）")

    return "\n".join(L)


# ────────────────────────────  次限推运  ────────────────────────────


def annual_mainline(events: list, start_year: int, end_year: int) -> str:
    """02 顶部的**年度主线**（v1.8.6 / 子代理实跑 B7）。

    子代理实跑：1020 条精准成相平铺在逐月段里，慢行星只占 9%，读者看不出「哪几条是主线」。
    这里把**慢行星（木土天海冥 + 凯龙）的精准过运**与**换座**提到 02 最前面，逐年成表；
    逐月段保持原样（一个字节不改），只是读者不必自己从 1020 条里筛。
    """
    slow_ev: dict[int, list] = defaultdict(list)
    for e in events:
        if e.p1_name not in SLOW:
            continue
        dt = to_cst(e.exact_moment)
        slow_ev[dt.year].append((dt, e))
    ing: dict[int, list] = defaultdict(list)
    for i in SignIngressFactory.from_iso_range(
            f"{start_year}-01-01", f"{end_year}-12-31").ingresses:
        if i.planet not in SLOW:
            continue
        dt = to_cst(i.iso_utc)
        ing[dt.year].append((dt, i))

    L = ["", "", "=" * 72,
         f"          年 度 主 线  (慢行星 · {start_year} - {end_year})", "=" * 72,
         "  先看这一节：慢行星（木/土/天/海/冥）的精准过运与换座 = 全年的长期主题，",
         "  一年通常只有几条；下面的逐月段是同一批数据的展开（含日水金与月亮细节）。", ""]
    for year in range(start_year, end_year + 1):
        evs = sorted(slow_ev.get(year, []), key=lambda t: t[0])
        ings = sorted(ing.get(year, []), key=lambda t: t[0])
        L += [f"  【{year} 年】慢行星精准过运 {len(evs)} 条 / 换座 {len(ings)} 次"]
        if not evs and not ings:
            L += ["    （这一年没有慢行星精准过运或换座）"]
        for dt, e in evs[:12]:
            _min_orb = getattr(e, "min_orb", None)
            _orb = f"（最近误差 {abs(float(_min_orb)):.2f}°）" if _min_orb is not None else ""
            L.append(f"    {dt:%Y-%m-%d}  流年{cn_point(e.p1_name)} {cn_aspect(e.aspect)} "
                     f"本命{cn_point(e.p2_name)}{_orb}")
        if len(evs) > 12:
            L.append(f"    …另有 {len(evs) - 12} 条，见逐月段与 `流年相位.csv`")
        for dt, i in ings[:8]:
            L.append(f"    {dt:%Y-%m-%d}  流年{cn_point(i.planet)} 换座 → "
                     f"{SIGN_CN.get(i.from_sign, i.from_sign)} → {SIGN_CN.get(i.sign, i.sign)}")
    return "\n".join(L)

def progression_section(start_year: int, end_year: int, birth_year: int) -> str:
    L = ["", "", "=" * 72,
         "              次 限 推 运  (Secondary Progressions)", "=" * 72,
         "  原理: 出生后 1 天 = 命主 1 年。把『出生后第 N 天』的星象当第 N 年读。",
         "  次限太阳每年只走约 1°，主看它走到本命哪一宫。", ""]

    for year in range(start_year, end_year + 1):
        res = SecondaryProgressionFactory.compute_full(NATAL, target_year=year)
        ps = res.progressed_subject
        L += ["-" * 72,
              f"  【{year} 年次限盘】 （对应出生后第 {year - birth_year} 天 = "
              f"{ps.iso_formatted_local_datetime[:10]}）",
              "-" * 72]
        prog_rows = []
        for key in ("sun", "moon", "mercury", "venus", "mars",
                    "ascendant", "medium_coeli"):
            p = getattr(ps, key)
            name = {"ascendant": "上升", "medium_coeli": "天顶"}.get(key, "")
            if not name:
                name = cn_point(getattr(p, "name", None) or key.capitalize())
            prog_rows.append([name, SIGN_CN.get(p.sign, p.sign), f"{p.position:.2f}",
                              f"第{HOUSE_CN[house_of(p.abs_pos, NATAL_CUSPS) - 1]}宫"])
        L += md_table(["天体", "星座", "度数", "落本命宫位"], prog_rows,
                      align=["<", "<", ">", "<"])

        L += ["", "  ◆ 次限与本命的关键相位（误差 3° 内，按紧密程度排序）:",
          "      ⚠ 上表 3° 是**事实筛选阈值**，不是解读阈值：照 `references/04` §7.1 的硬规定，",
          "        解读必须按 ≤1°–1.5° 重新筛选，跨年 orb 几乎不变的滞留条目**不解读**。",
          "        （v1.6.0 起本行显式声明；v1.5.0 只说「关键相位」，会诱导直接引用全表。）"]
        asp = res.progressed_to_natal_aspects
        if asp:
            L += ["  " + x for x in md_table(
                ["次限点", "相位", "本命点", "误差°"],
                [[f"次限{cn_point(a.progressed_point)}", cn_aspect(a.aspect),
                  f"本命{cn_point(a.natal_point)}", f"{a.orb:.2f}"]
                 for a in sorted(asp, key=lambda x: x.orb)], align=["<", "<", "<", ">"])]
        else:
            L.append("     （无）")
        L.append("")
    return "\n".join(L)


# ────────────────────────────  导出 CSV  ────────────────────────────

def _natal_aspects(subject) -> list[dict]:
    """本命相位表（D10 / F-11）：forecast 的 `chart-data.json` 从此也带 `aspects`。

    形状与 `chart.py` 的 `_params.json#/aspects` 完全一致——两条交付路径的机读
    schema 必须同形，否则「可在 `_params.json` 里逐字核对」这类承诺只在一半产物里成立。
    """
    from kerykeion import ChartDataFactory

    natal = ChartDataFactory.create_natal_chart_data(subject)
    return sorted(({"aspect": a.aspect, "aspect_degrees": a.aspect_degrees,
                    "p1": a.p1_name, "p2": a.p2_name,
                    "orb": round(a.orbit, 4),
                    "movement": getattr(a, "aspect_movement", None)}
                   for a in natal.aspects), key=lambda x: x["orb"])


def _timing_with_zr(timing_mod, subject, start_year: int, end_year: int) -> dict:
    """应期数据 + 黄道释放（ZR）+ 留与逆行段——`05-应期节点.md` 声明的来源必须真的存在（F-10）。"""
    nodes = timing_mod.timing_nodes(subject, start_year, end_year)
    try:
        nodes = {**nodes, "zodiacal_releasing":
                 timing_mod.zodiacal_releasing(subject, f"{start_year}-06-01")}
    except Exception as exc:                      # noqa: BLE001 —— 引擎没实现时如实留痕
        nodes = {**nodes, "zodiacal_releasing": {"error": f"{type(exc).__name__}: {exc}"}}
    # v1.15.0：留与逆行段（引擎 RetrogradeStationFactory）——顺逆信息进机读产物
    try:
        nodes = {**nodes, "retrograde_stations":
                 timing_mod.stations(start_year, end_year)}
    except Exception as exc:                      # noqa: BLE001
        nodes = {**nodes, "retrograde_stations": {"error": f"{type(exc).__name__}: {exc}"}}
    return nodes


def export_events(events: list, outdir: Path) -> None:
    rows = []
    for e in sorted(events, key=_event_key):
        dt = to_cst(e.exact_moment)
        rows.append({
            "北京时间": dt.strftime("%Y-%m-%d %H:%M"),
            "年": dt.year, "月": dt.month,
            "流年星": cn_point(e.p1_name),
            "相位": cn_aspect(e.aspect),
            "本命点": cn_point(e.p2_name),
            "残余误差": round(e.min_orb, 4),
        })
    if not rows:
        return
    if list(rows[0].keys()) != EVENT_COLUMNS:
        raise RuntimeError(
            "流年 CSV 的列与 EVENT_COLUMNS 不一致——必须同步 SKILL.md/README 的列说明")

    (outdir / "流年相位.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")

    for fname, subset in (("流年相位.csv", rows),
                          ("流年相位_日月水金细相位.csv",
                           [r for r in rows if r["流年星"] in ("太阳", "金星", "水星")])):
        # v1.6.0（D10 / F-26）：**不带 BOM** 写盘。v1.5.0 用 `utf-8-sig`，首列名实际是
        # `\ufeff北京时间`——闸门的表头比对能过，但用户 `df['北京时间']` 直接 KeyError。
        # 闸门读取用 `utf-8-sig`，因此对带/不带 BOM 都能读（兼容旧产物）。
        with open(outdir / fname, "w", encoding="utf-8", newline="") as fh:
            wr = csv.DictWriter(fh, fieldnames=EVENT_COLUMNS)
            wr.writeheader()
            wr.writerows(subset)


# ────────────────────────────────  main  ────────────────────────────────


def progression_verdict_block(start_year: int, end_year: int) -> list[str]:
    """06 用的**次限证据**（≤1.5° 重筛）。

    把 03 的 3° 事实表按 `references/04` 的重筛口径收紧到 **≤1.5°**，作为断语卡附近的
    可核对证据；脚本给证据与口径，不替解读下结论。
    """
    rows: list[tuple[int, str, str, str, float]] = []
    for year in range(start_year, end_year + 1):
        try:
            res = SecondaryProgressionFactory.compute_full(NATAL, target_year=year)
        except Exception:                                    # noqa: BLE001
            continue
        for a in (getattr(res, "progressed_to_natal_aspects", None) or []):
            orb = abs(float(getattr(a, "orb", 99.0)))
            if orb <= 1.5:
                rows.append((year, cn_point(a.progressed_point), cn_aspect(a.aspect),
                             cn_point(a.natal_point), orb))
    L = ["", "## 次限证据（1–1.5° 重筛）", "",
         "> 口径：次限按「出生后 1 天 = 1 年」推进，每年 1 月 1 日切片；本表只留 **≤1.5°** 的",
         "> 次限→本命相位（`references/04` 的重筛口径；03 的 3° 表是事实层全集）。",
         "> 本表只作证据；表里没有的年份不据此推次限结论。", ""]
    if not rows:
        L += ["- 本区间没有 ≤1.5° 的次限→本命相位（次限只作背景，不单独出结论）。"]
        return L
    L += ["| 年 | 次限点 | 相位 | 本命点 | 误差° |", "|---|---|---|---|---|"]
    L += [f"| {y} | 次限{p} | {asp} | 本命{n} | {orb:.2f} |"
          for y, p, asp, n, orb in rows]
    return L

def main() -> None:
    global NATAL, NATAL_CUSPS

    from lib import console, frames
    console.utf8_console()
    ap = console.parser(
        description="本命盘 + 逐月流年天象 + 次限推运")
    ap.add_argument("--name", default="命盘")
    ap.add_argument("--date", default=None, help="出生日期 YYYY-MM-DD（除 --republish-layers 外必填）")
    ap.add_argument("--time", default=None, help="出地当地钟表时间 HH:MM（除 --republish-layers 外必填）")
    ap.add_argument("--lat", type=float, default=None,
                    help="纬度，北纬为正（可与 --city 二选一）")
    ap.add_argument("--lng", type=float, default=None,
                    help="经度，东经为正（可与 --city 二选一）")
    ap.add_argument("--tz", default=None, help="IANA 时区；不给则用 --city 查表")
    ap.add_argument("--city", default=None, help="出生城市（查表拿经纬度与时区）")
    ap.add_argument("--nation", default=None, help="国家代码（仅标注用）")
    ap.add_argument("--assume-beijing-time", action="store_true",
                    help="用户确认按北京时间（UTC+8）处理时用；会在产物里留痕并提示经度差")
    ap.add_argument("--gender", default="", help="男/女，仅写入报告抬头")
    ap.add_argument("--tradition", default=frames.DEFAULT_TRADITION,
                    metavar="modern|classical|dual",
                    help="流派坐标系。**默认 modern＝只出现代盘**（Placidus + 引擎 orb 相位）。"
                         "要古典盘（整宫制 + 整宫相位 + 04/05/06 古典技法段）加 classical；"
                         "要两盘对照加 dual。"
                         "classical 未显式给 --house-system 时默认 W。"
                         "古典技法一律按这里选的坐标系取数；modern 下 04/06 是**现代坐标的对照版**，"
                         "不能当古典结论引用")
    ap.add_argument("--house-system", default=None,
                    help="P=Placidus（现代默认）、W=整宫、A=等分…；"
                         "不给则按 --tradition 取默认（modern→P，classical→W，dual→P）")
    ap.add_argument("--start-year", type=int, default=None, help="流年起始年（除 --republish-layers 外必填）")
    ap.add_argument("--end-year", type=int, default=None, help="流年结束年（除 --republish-layers 外必填）")
    ap.add_argument("--outdir", default=None,
                    help="产物目录；不给则在桌面建 <今天>_<盘名>_流年<起>-<止>/")
    ap.add_argument("--verbose", action="store_true",
                    help="恢复星历库的降级警告（排查凯龙数据源时用）")
    ap.add_argument("--allow-degraded", action="store_true",
                    help="首检未过时继续（报告会显式标注降级）")
    ap.add_argument("--republish-layers", action="store_true",
                    help="只重渲染 report.html 与行数登记（agent 补齐 06 后用），不重算数值")
    # v1.6.0（F-19）：把 chart 侧的能力面补齐——流派选择与「出生时间不确定」这两件事
    # 在流年判断里比在本命里更要紧，而 v1.5.0 的 forecast 一样都没有。
    ap.add_argument("--verify", action="store_true",
                    help="额外把自检明细打到 stdout（自检结果**始终**影响退出码）")
    ap.add_argument("--json", action="store_true", help="与 --verify 同用：自检结果以 JSON 输出")
    ap.add_argument("--time-sensitive", type=int, default=None, metavar="MIN",
                    help="出生时间敏感性扫描：以 --time 为基点扫 ±MIN 分钟")
    ap.add_argument("--step", type=int, default=10, metavar="MIN",
                    help="敏感性扫描步长（默认 10 分钟）")
    args = console.parse(ap)

    # v1.6.0（A7）：只重渲染，不重算——见 chart.py 同名分支。
    if args.republish_layers:
        from lib import report_render
        if not args.outdir:
            print("--republish-layers 必须配 --outdir", file=sys.stderr)
            sys.exit(exitcodes.INPUT)
        res = report_render.republish(Path(args.outdir))
        for c in res.get("republished") or []:
            print(f"↻ 已回写 {c}")
        for w in res.get("warnings") or []:
            print(f"⚠ {w}")
        for e in res.get("errors") or []:
            print(f"❌ {e}")
        if res.get("errors"):
            sys.exit(exitcodes.FAIL)
        print(f"重渲染完成（未重算数值）: {Path(args.outdir) / report_render.HTML_FILE}")
        return

    if not (args.date and args.time and args.start_year and args.end_year):
        ap.print_usage(sys.stderr)
        print("forecast.py: --date/--time/--start-year/--end-year 是必填"
              "（只有 --republish-layers 可以不给）", file=sys.stderr)
        sys.exit(exitcodes.INPUT)

    # v1.6.0（C5）：坏时区/坏名字一律 INPUT(3)，不给 1 + traceback
    args.name = inputs.name_token(args.name)
    if args.tz:
        inputs.timezone_name(args.tz)
    # 输入校验放在最前：调用方写错参数是 INPUT(3)，与环境(2)/数据(1)分清
    inputs.year_range(args.start_year, args.end_year)
    y, mo, d = inputs.date_tuple(args.date)
    h, mi = inputs.time_tuple(args.time)
    # v1.20.0：流派（坐标系）先定，再决定宫位制默认值——显式 --house-system 永远优先。
    try:
        frames.set_tradition(args.tradition)
    except frames.TraditionError as exc:
        print(f"forecast.py: {exc}", file=sys.stderr)
        sys.exit(exitcodes.INPUT)
    args.tradition = frames.get_tradition()
    if args.house_system is None:
        args.house_system = frames.default_house_system()
    hs = inputs.house_system(args.house_system)   # 非法 id → INPUT(3)，不抛裸 traceback
    if args.time_sensitive is not None:
        args.step = inputs.step_minutes(args.step)   # v1.6.0（C5/F-19）

    # 出生地：显式经纬度优先；否则查城市表；查不到就把「该反问用户什么」原样交出去
    from lib import cities
    try:
        loc = cities.resolve(city=args.city, lat=args.lat, lng=args.lng, tz=args.tz,
                             assume_beijing=args.assume_beijing_time,
                             when=f"{y:04d}-{mo:02d}-{d:02d}T{h:02d}:{mi:02d}")
    except cities.NeedInput as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(exitcodes.INPUT)
    for note in loc.notes:
        print(f"地点：{note}")

    eph_mod.quiet(args.verbose)
    # v1.7.0（审计 P1-5 结案）：出生墙钟与流年采样都必须走同一个 LMT 口径
    from lib import civil_time
    _ct = civil_time.install()
    if args.verbose or not _ct["installed"]:
        print(civil_time.render_status())
    # 首检闸门：未过则 exit 2（除非 --allow-degraded）
    import preflight
    gate_degraded = preflight.gate(args.allow_degraded)

    NATAL = AstrologicalSubjectFactory.from_birth_data(
        name=args.name, year=y, month=mo, day=d, hour=h, minute=mi,
        lng=loc.lng, lat=loc.lat, tz_str=loc.tz,
        city=args.city, nation=args.nation,
        online=False,
        houses_system_identifier=hs,
    )
    # 凯龙换 se1（详见 lib/ephemeris.py 顶部说明）；不可用则留降级标记
    degraded = gate_degraded or eph_mod.apply_chiron(NATAL)
    NATAL_CUSPS = [getattr(NATAL, k).abs_pos for k in CUSP_KEYS]

    # 产物目录：给了 --outdir 就用它；没给则在桌面建 <今天>_<盘名>_流年<起>-<止>/（v1.10.0）。
    outdir = inputs.resolve_outdir(args.outdir, kind="forecast", name=args.name,
                                   start_year=args.start_year, end_year=args.end_year)
    outdir.mkdir(parents=True, exist_ok=True)

    print(f"流年范围 {args.start_year}-{args.end_year}（约 20 秒）...")
    events = compute_transits(args.start_year, args.end_year)
    print(f"  精准成相 {len(events)} 条")

    print("日月食...")
    ecl = compute_eclipses(args.start_year, args.end_year)
    print(f"  {sum(len(v) for v in ecl.values())} 次")

    birth_info = {"date": args.date, "time": args.time,
                  "lat": loc.lat, "lng": loc.lng,
                  "city": args.city, "nation": args.nation}
    label = args.gender or ""

    natal_text = natal_section(birth_info, label, degraded)
    # v1.8.0：格局段（事实层）——本命盘面的一部分，chart/forecast 两条路径同源同形
    from lib import patterns as patterns_mod
    patterns = patterns_mod.detect(NATAL)
    natal_text = natal_text.rstrip("\n") + "\n" + "\n".join(
        patterns_mod.report_block(patterns, width=72))
    monthly_text = monthly_section(events, args.start_year, args.end_year, ecl)
    prog_text = progression_section(args.start_year, args.end_year, y)
    # v1.2.0 新增段落（追加在尾部；以上三段一个字节未动）：
    #  宫主星与接纳互容 + 应期节点（主星限含月限 / 法达 / 太阳弧 / ZR / 主限）+ 断语模板索引
    rulers_lines = render_classical.house_rulers_block(NATAL, width=72, bracket=True)
    recept_lines = render_classical.receptions_block(NATAL, width=72, bracket=True)
    # v1.12.0 新增：得宗派/生命主/气质 + 围攻/传光/东西方与速度/月亮空亡
    judge_lines = render_classical.judge_block(NATAL, width=72, bracket=True)
    struct_lines = render_classical.structure_block(NATAL, width=72, bracket=True)
    # v1.12.0 新增：太阳返照盘（逐年）——references/10 §3.4 接线
    # v1.13.0 新增：月亮返照盘（逐月）——同一条判据的月级版本
    from lib import returns as returns_mod
    solar_returns = []
    for _y in range(args.start_year, args.end_year + 1):
        _sr = returns_mod.solar_return(NATAL, _y)
        _cross = returns_mod.year_lord_crossing(NATAL, _sr)
        if _cross:
            _sr["year_lord"] = _cross
        solar_returns.append(_sr)
    sr_lines = returns_mod.render_block(solar_returns, width=72)
    lunar_returns = []
    for _y in range(args.start_year, args.end_year + 1):
        for _m in range(1, 13):
            _lr = returns_mod.lunar_return(NATAL, _y, _m)
            _lcross = returns_mod.month_lord_crossing(NATAL, _lr)
            if _lcross:
                _lr["month_lord"] = _lcross
            lunar_returns.append(_lr)
    lr_lines = returns_mod.render_lunar_block(lunar_returns, width=72)
    timing_lines = render_classical.timing_block(
        NATAL, args.start_year, args.end_year, width=72, bracket=True)
    # v1.15.0：留与逆行段（把顺逆信息补进应期层；references/03 §4.3）
    station_lines = render_classical.station_block(
        NATAL, args.start_year, args.end_year, events=events, width=72, bracket=True)
    # v1.18.0：三限（自研；口径方案见 references/10 §6.3.1）——每年一个切片，随次限层走
    from lib import tertiary as tertiary_mod
    tertiary_charts = tertiary_mod.series(NATAL, args.start_year, args.end_year)
    tertiary_lines = tertiary_mod.block(NATAL, args.start_year, args.end_year,
                                        width=72, charts=tertiary_charts)
    tpl_lines = render_classical.template_index_block(
        NATAL, args.start_year, width=72, bracket=True)
    from lib import classical as classical_mod
    classical_summary = classical_mod.summary(NATAL)
    from lib import narrative as narrative_mod
    from lib import verdicts as verdicts_mod
    vlist = verdicts_mod.build(NATAL, start_year=args.start_year, end_year=args.end_year)
    verdict_lines = narrative_mod.report_section(NATAL, start_year=args.start_year,
                                                 end_year=args.end_year)
    report = "\n".join([
        natal_text, monthly_text, prog_text,
        "\n".join(rulers_lines + recept_lines + judge_lines + struct_lines
                  + timing_lines + station_lines + tertiary_lines + sr_lines + lr_lines
                  + tpl_lines + verdict_lines),
    ])
    # v1.11.0：单文件报告也带「继续深测」这一节（与分层 `08-继续深测.md` 同源）
    from lib import layers as _layers_mod
    # v1.27-N12：继续深测命令保留本次实际出生参数/流派/宫制。
    _cmd_ctx = {"name": args.name, "date": args.date, "time": args.time,
                "lat": loc.lat, "lng": loc.lng, "tz": loc.tz,
                "tradition": args.tradition, "house_system": hs,
                "start_year": args.start_year, "end_year": args.end_year}
    report = report.rstrip("\n") + "\n" + "\n".join(
        _layers_mod.guide_text(kind="forecast", cmd_context=_cmd_ctx)) + "\n"
    (outdir / "完整报告.md").write_text(report, encoding="utf-8")

    if degraded:
        # 与 chart.py 一致：降级标记落在 _params.json 顶层
        (outdir / "_params.json").write_text(
            json.dumps({"degraded": degraded}, ensure_ascii=False, indent=2),
            encoding="utf-8")

    # 生成参数块（计划 §7.2）落成旁挂文件，不动报告一个字节（D8 输出中立性）
    (outdir / "_provenance.json").write_text(
        json.dumps(report_mod.provenance(
            birth_info,
            {"zodiac_type": NATAL.model_dump()["zodiac_type"],
             "house_system": NATAL.model_dump()["houses_system_name"],
             # v1.20.0：流派坐标系（`_provenance.json` 天生不可逐字节复现，故恒写）
             "tradition": args.tradition,
             "classical_coordinate": ("whole_sign+sign_aspect" if frames.is_whole_sign()
                                      else "engine+engine_orb"),
             "start_year": args.start_year, "end_year": args.end_year,
             "transit_points": TRANSIT_POINTS,
             "event_count": len(events),
             "chunking": {"block_years": eph_mod.BLOCK_YEARS,
                          "block_days": eph_mod.BLOCK_DAYS,
                          "pad_days": 1}},
            degraded,
            {"generated_at": datetime.now(timezone.utc).isoformat(
                timespec="seconds")}),
            ensure_ascii=False, indent=2),
        encoding="utf-8")

    export_events(events, outdir)

    # v1.3.0 分层交付（**新增产物**；上面报告与 CSV/SVG 一个字节未动）：
    #   00-目录.md / 01-本命盘.md / 02-流年天象.md / 03-次限.md / 04-宫主星与接纳互容.md /
    #   05-应期节点.md / 06-断语与解读.md / 07-独立校验.md / 附论-精度与不确定性.md /
    #   chart-data.json / report.html
    from lib import dignity as dignity_mod
    from lib import layers as layers_mod
    from lib import report_render as report_render_mod
    from lib import selfcheck as selfcheck_mod
    from lib import timing as timing_mod
    from lib.engine import load_params_from_subject
    from lib.version import skill_version

    fc_params = load_params_from_subject(NATAL)
    # v1.6.0（P1-10）：四柱落盘（自检据此比对，不再恒 True）
    from lib import selfcheck as _selfcheck
    fc_params["sizhu"] = {k: v for k, v in _selfcheck.four_pillars(fc_params).items()
                          if k != "detail"}
    # v1.6.0（C1）：记下实际使用的宫位制 id（自检据此复算，不再写死 Placidus）
    fc_params.setdefault("config", {})["house_system_id"] = hs
    # v1.22.0：流派坐标落盘（默认 modern＝只出现代盘）
    fc_params["config"]["tradition"] = args.tradition
    fc_params["config"]["classical_coordinate"] = (
        "whole_sign+sign_aspect" if frames.is_whole_sign()
        else "engine+engine_orb")
    # forecast 不产出完整 _params.json（只在降级时写占位），所以自检在**临时文件**上做，
    # 不往产物目录里塞额外文件。
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        tmp_params = Path(td) / f"{args.name}_params.json"
        tmp_params.write_text(json.dumps({"params": fc_params}, ensure_ascii=False),
                              encoding="utf-8")
        ver_res = selfcheck_mod.verify_one(tmp_params)

    # v1.7.0（首轮独立审查 S3.1）：照抄可复跑——补 `--outdir`（required）与 `--city`
    cmd = (f'venv/Scripts/python.exe scripts/forecast.py --name {args.name} '
           f'--date {args.date} --time {args.time} --lat {loc.lat} --lng {loc.lng} '
           f'--tz {loc.tz} --start-year {args.start_year} --end-year {args.end_year} --house-system {hs} --tradition {args.tradition}'
           + (f' --city {args.city}' if args.city else '')
           + (f' --nation {args.nation}' if args.nation else '')
           + (' --assume-beijing-time' if args.assume_beijing_time else '')
           + (f' --time-sensitive {args.time_sensitive} --step {args.step}' if args.time_sensitive is not None else '')
           + ' --outdir "<产物目录>"')
    # v1.6.0（F-19）：流年判断里「出生时间不确定」比本命更要紧（整条应期线都会移宫），
    # 所以 forecast 也接上 --time-sensitive；结论落进 02-流年天象.md。
    sens_lines: list[str] = []
    if args.time_sensitive is not None:
        from lib import sensitivity
        res = sensitivity.scan(
            name=args.name, date=args.date, time=args.time,
            lat=loc.lat, lng=loc.lng, tz=loc.tz,
            minutes=args.time_sensitive, step=args.step,
            city=args.city, nation=args.nation, house_system=hs)
        sens_text = sensitivity.render(res)
        print("\n" + sens_text)
        sens_lines = ["", "## 时间敏感扫描（`--time-sensitive`）", "",
                      f"- 扫描范围：±{args.time_sensitive} 分钟，步长 {args.step} 分钟",
                      "- 用途：出生时间不准时，看哪些**应期与落宫**结论会翻面（翻面的一律撤回）",
                      ""] + sens_text.splitlines()
    # v1.7.0（报告首页星盘图）：SVG 必须在 `write_layered` **之前**落盘——分层交付会立刻
    # 渲染 `report.html`（`lib/report_render.publish`），图晚一步写就会漏出报告。
    try:
        chart = ChartDataFactory.create_natal_chart_data(NATAL)
        ChartDrawer(chart, chart_language="CN").save_svg(
            output_path=str(outdir), filename=f"{args.name}_本命盘")
    except Exception as exc:                      # 画图失败不影响文字报告
        print(f"  星盘图生成失败（不影响报告）: {exc}")

    # v1.20.0：两张盘各一个子目录（导读 + 本命盘图 + 整宫相位表）——必须在
    # `layers.refresh_toc` 之前写（目录登记是「目录 = 磁盘」双向判据）。
    from lib import twins as _twins_mod
    _twins_result = _twins_mod.write(
        outdir,
        birth={"name": args.name,
               "local_datetime": f"{args.date}T{args.time}:00",
               "latitude": loc.lat, "longitude": loc.lng,
               "timezone": loc.tz, "city": args.city, "nation": args.nation},
        house_system_id=hs, stem=args.name, kind="forecast")

    layers_mod.write_layered(
        outdir, kind="forecast", version=skill_version(), command=cmd,
        steps={
            "01": {"body": natal_text.splitlines(),
                   "summary": "本命盘：星体/虚点、宫位与四轴、本命相位（事实层）",
                   "data_source": "完整报告.md（本命段）+ chart-data.json#/params"
                                  "（**本产物不单独写 `_params.json`**）",
                   "command": cmd,
                   "selfcheck": ["数据已过 `verify.py` 五项自检"
                                 if ver_res["ok"] else
                                 "⚠ verify.py 未通过：" + str(ver_res.get("failed"))]},
            "02": {"body": annual_mainline(events, args.start_year,
                                    args.end_year).splitlines()
                            + monthly_text.splitlines() + sens_lines + sr_lines + lr_lines,
                   "summary": f"流年天象 {args.start_year}–{args.end_year}：逐月月相/换座/"
                              f"慢行星过运/火星触发 + 日月食；附**太阳返照盘（逐年）**"
                              f"与**月亮返照盘（逐月）**",
                   "data_source": "流年相位.csv / .json + 完整报告.md + "
                                  "chart-data.json#/solar_returns、#/lunar_returns",
                   "command": cmd,
                   "selfcheck": ["精确成相均已过滤到残余误差 < 0.05°（见产物闸门）",
                                 "字段限制：本产物**无本命宫位列/逆行/入相出相**——"
                                 "解读时按 `references/03` 第七节降级",
                                 "日返/月返口径已印（按出生地起盘、sect 按返照时刻重判、"
                                 "月返不下月度结论）"]},
            "03": {"body": prog_text.splitlines() + tertiary_lines,
                   "summary": "次限推运：每年 1 月 1 日切片 + 次限→本命相位（3° 内）；"
                              "另附**三限**（T I：1 天 ≙ 1 朔望月，1.0° 紧容许度，每年一切片）",
                   "data_source": "完整报告.md（次限段）+ chart-data.json#/tertiary",
                   "command": cmd,
                   "selfcheck": ["口径：引擎默认 `aspect_orb=3.0`、每年一切片、单向",
                                 "三限口径已印（换算 T I/T II、常量、offset 天数、容许度、切片粒度）"]},
            "04": {"body": rulers_lines + recept_lines + judge_lines + struct_lines,
                   "summary": "宫主星（古典庙主 + 现代守护星）与状态；接纳/互容（存在与生效分栏）；"
                              "得宗派/生命主/气质；围攻/传光/东西方与速度/月亮空亡",
                   "data_source": "chart-data.json#/classical（`lib/dignity.py`、`lib/classical.py`）",
                   "command": "无（由前序数据推导）",
                   "selfcheck": ["口径已印在正文（古典庙主 / 埃及界 / Lilly 计分 / "
                                 "五生命点计分 / sect 三层次 / 气质取点 / 传光收光口径）"]},
            "05": {"body": timing_lines + station_lines,
                   "summary": "应期节点：主星限（含月限）/法达/太阳弧/ZR/主限，附层级与叠加规则指引；"
                              "另附**留与逆行段**（顺逆转换点 + 逆行区间 + 落在逆行期内的成相）",
                   "data_source": "chart-data.json#/timing（`lib/timing.py`，含 `retrograde_stations`）",
                   "command": "无（由前序数据推导）",
                   "selfcheck": ["口径已印在正文（整宫主星限 / 月限年÷12 等分 / 真实太阳弧）",
                                 "劫夺盘会逐行披露「整宫 vs 引擎宫头」的差异",
                                 "留与逆行段已印（SR=转逆、SD=转顺；被区间截断的端点不算留）"]},
            "06": {"body": tpl_lines + narrative_mod.verdict_body(
                    NATAL, start_year=args.start_year, end_year=args.end_year)
                    + progression_verdict_block(args.start_year, args.end_year),
                "summary": "断语：按 references/09 五段式生成（含维度判断/强度/应期区间/反证）；"
                           "底稿与次限证据供核对",
                "data_source": "chart-data.json#/timing + references/08、09",
                "command": "无（由断语模板与盘面数据推导）",
                "generator": layers_mod.GENERATOR_MIXED,
                "title_note": "本节**底稿由脚本生成**（判据／强度／应期／锚点）；"
                              "解读与 references 摘录按交付流程补齐。",
                "selfcheck": ["底稿已生成；解读与 references 摘录由交付流程补齐"]},
            "07": {"body": selfcheck_mod.render(ver_res).splitlines() + [
                "",
                "> 说明：forecast 产物**不单独落盘 `_params.json`**（自检在一份临时文件上跑，"
                "其路径已相对化为文件名）。要复核机器可读数据请用 `chart-data.json`："
                "`#/params`（参数）、`#/aspects`（相位）、`#/validation`（自检结论）。",
                "", "## 产物闸门（运行时）", "",
                layers_mod.DELIVERY_GATE_NOTE,
                "- 结论：见命令输出；未通过即 `exit 1`，**不交付**（修完再重跑）",
                *report_render_mod.review_section()],
                "summary": "独立校验：`verify.py` 五项自检 + 产物闸门判据",
                "data_source": "自检结果（`lib/selfcheck.py`）",
                "command": cmd,
                "selfcheck": ["自检项与阈值见 `docs/maintenance.md`；五项自检由 `scripts/verify.py` 执行"]},
            "08": {"body": layers_mod.guide_md(kind="forecast",
                                               start_year=args.start_year,
                                               end_year=args.end_year,
                                               cmd_context=_cmd_ctx).splitlines(),
                   "summary": "继续深测：本次覆盖了什么、再补哪些输入能解锁什么、下一条命令",
                   "data_source": "本产物目录（覆盖清单）＋ `SKILL.md` 路由表",
                   "command": "无（引导回路；命令见本节表内）",
                   "selfcheck": ["覆盖清单与本产物实际产出一致（13 主题 + 事实层 + 流年/次限）"]},
        },
        data={"birth": birth_info, "config": fc_params.get("config"),
              "location": {"source": loc.source, "lat": loc.lat, "lng": loc.lng,
                           "tz": loc.tz, "notes": loc.notes},
              "params": fc_params,
              # v1.6.0（D10 / F-06、F-11）：**forecast 的交付里也要有机读相位表**。
              # v1.5.0 这里没有 `aspects`，于是「06 每条断语都能在报告/`_params.json` 里
              # 逐字核对」这句承诺在 forecast 交付里是死路：既没有 `_params.json`，
              # 也没有机读相位表，相位只能肉眼在报告文本里找。
              "aspects": _natal_aspects(NATAL),
              # v1.8.0：格局检测（唯一实现在 lib/patterns.py；报告段与机读段同一次调用）
              "patterns": patterns,
              "range": {"start_year": args.start_year, "end_year": args.end_year,
                        "events": len(events)},
              "classical": {**dignity_mod.summary(NATAL), "judgement": classical_summary},
              "solar_returns": solar_returns,
              "lunar_returns": lunar_returns,
              "tertiary": tertiary_charts,
              # v1.6.0（D10 / F-10）：ZR 段进 `chart-data.json`——`05-应期节点.md` 印了
              # ZR 却声明来源是 `chart-data.json#/timing`，而那份 JSON 里根本没有 ZR，
              # 于是「二层只到 2027-08-02」这条关键限制无法机器复核。
              "timing": _timing_with_zr(timing_mod, NATAL, args.start_year, args.end_year),
              "validation": {"verify": ver_res}},
        title=f"星盘报告 · {args.name}",
        subtitle=f"本命 + 流年 {args.start_year}–{args.end_year} + 次限"
                 f"（{args.date} {args.time}，{loc.tz}）· astro-chart v{skill_version()}",
        appendix=layers_mod.appendix_md(params=fc_params, kind="forecast",
                                        version=skill_version(),
                                        degraded=degraded,
                                        tz_source=loc.source,
                                        loc_notes=[n for n in loc.notes
                                                   if n.startswith("出生地经度")]),
        degraded=degraded,
        # v1.6.0（C4 / F-04）：v1.5.0 这里传的是 `tmp_params.name`（**只有文件名**），
        # 于是 `verify_one` 回传的绝对路径剥不掉目录前缀，随机临时目录名被写进
        # 07-独立校验.md / chart-data.json / report.html 三件产物 ⇒ 天生不可复现，
        # 而且交付物引用了一个**已经被删掉的路径**。chart.py 传的是完整路径，两侧口径不一致。
        paths=(tmp_params,))

    # ⑧ 产物完整性闸门：报告与产物都写完了才查。
    #    不通过就以退出码 1 结束（不交付）。
    # v1.8.4：把目录里**还没登记**的产物补进 00-目录.md（扫描目录，不会漂移）
    layers_mod.refresh_toc(outdir, kind="forecast")
    chk = product_check.check_products(outdir, stage="draft")
    if not chk.ok:
        print("\n" + product_check.render(chk))
        print("\n产物检查未通过：**不交付**（修完再重跑）。")
        sys.exit(exitcodes.FAIL)
    print(f"草稿产物完整性检查: 通过（{chk.kind}，{len(chk.warnings)} 项警告）")
    if _twins_mod.render_status(_twins_result):
        print(_twins_mod.render_status(_twins_result))

    # v1.6.0（F-19）：--verify 只是把明细打出来；**自检结果始终影响退出码**（见下）
    if args.verify:
        print("\n" + selfcheck_mod.render(ver_res))
        if args.json:
            print(json.dumps(ver_res, ensure_ascii=False, indent=2))

    # v1.6.0（C11 / R11）：forecast 过去**没有任何能影响退出码的自检**——它可以带着一页
    # 写着「结论：FAIL」的自检页 exit 0 交付出去（与硬规则 5 冲突）。
    if not ver_res["ok"]:
        print(f"\n数据自检未通过：{ver_res.get('failed')}")
        print("按硬规则 5，数据没过 verify 不得交付——产物已落盘，但本次 **exit 1**。")
        sys.exit(exitcodes.FAIL)

    print(f"\n产出 → {outdir.resolve()}")
    print("  完整报告.md / 流年相位.csv / 流年相位.json / "
          "流年相位_日月水金细相位.csv = 日水金细碎相位（历史文件名，内容不含月亮）/ "
        "本命盘.svg / _provenance.json")


if __name__ == "__main__":
    main()
