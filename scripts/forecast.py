#!/usr/bin/env python3
"""
本命盘 + 逐年逐月流年天象 + 次限推运，一次生成全部。

用法:
  python forecast.py --name 张三 --date 1990-01-20 --time 12:07 \
      --lat 34.7466 --lng 113.6254 --tz Asia/Shanghai \
      --city Pengze --nation CN --start-year 2026 --end-year 2028

产出到 --outdir （不给就在**桌面**建一个任务文件夹，见下）:
  完整报告.txt          本命盘 + 逐月天象 + 次限，直接读这个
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
from lib import report as report_mod  # noqa: E402
from lib.engine import house_of as lib_house_of  # noqa: E402
from lib import exitcodes, product_check  # noqa: E402  —— ⑧ 产物闸门
from lib import inputs  # noqa: E402  —— 参数校验（输入错误一律 INPUT=3）
from lib import render_classical  # noqa: E402  —— v1.2.0 古典技法段（宫主星/接纳互容/应期/模板）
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
    if degraded:
        L.append(f"  ⚠ 数据降级: {', '.join(degraded['affected_points'])}"
                 f"（{degraded['reason']}）")
    L += ["",
          "-" * 72, "  【行星与虚点】", "-" * 72,
          "  " + pad("天体", 10) + pad("星座", 6) + pad("度数", 9, ">")
          + "  " + pad("宫位", 10) + pad("逆行", 6) + pad("速度", 10, ">")]

    for key in NATAL_MAIN:
        p = n[key]
        L.append("  " + pad(cn_point(p["name"]), 10)
                 + pad(SIGN_CN.get(p["sign"], p["sign"]), 6)
                 + pad(f"{p['position']:.2f}", 9, ">") + "  "
                 + pad(f"第{HOUSE_CN[house_of(p['abs_pos'], NATAL_CUSPS) - 1]}宫", 10)
                 + pad("逆" if p["retrograde"] else "", 6)
                 + pad(f"{p['speed']:.4f}", 10, ">"))

    L += ["", "-" * 72, "  【宫位 / 四轴】", "-" * 72]
    for i, key in enumerate(CUSP_KEYS):
        c = n[key]
        axis = {1: " ← 上升 ASC", 4: " ← 天底 IC",
                7: " ← 下降 DSC", 10: " ← 天顶 MC"}.get(i + 1, "")
        L.append("  " + pad(f"第{HOUSE_CN[i]}宫", 10)
                 + pad(SIGN_CN.get(c["sign"], c["sign"]), 6)
                 + pad(f"{c['abs_pos']:.2f}°", 10, ">") + axis)

    L += ["", "-" * 72, "  【本命相位】", "-" * 72]
    data = ChartDataFactory.create_natal_chart_data(NATAL)
    for a in sorted(data.aspects, key=lambda x: x.orbit):
        L.append("  " + pad(cn_point(a.p1_name), 8)
                 + pad(cn_aspect(a.aspect), 6)
                 + pad(cn_point(a.p2_name), 8)
                 + pad(f"误差 {a.orbit:.2f}°", 14, ">"))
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
         "        火星 = 当月触发点；日月水金 = 细碎相位太多，另存 CSV。"]

    for year in range(start_year, end_year + 1):
        L += ["", "", "#" * 72, f"#  {year} 年", "#" * 72]

        year_slow = sorted(
            ((dt, e) for (y, _m), items in buckets.items() if y == year
             for dt, e in items if e.p1_name in SLOW),
            key=lambda t: (t[0], t[1].p1_name, t[1].p2_name, t[1].aspect),
        )
        if year_slow:
            L += ["", f"  ── {year} 年主线（慢行星精准过运，全年就这几条）──"]
            for dt, e in year_slow:
                L.append(f"     {dt.strftime('%m/%d')}  "
                         f"流年{cn_point(e.p1_name)}{cn_aspect(e.aspect)}"
                         f"本命{cn_point(e.p2_name)}")

        if ecl_by_year.get(year):
            L += ["", f"  ── {year} 年日月食 ──"]
            for dt, txt in sorted(ecl_by_year[year]):
                L.append(f"     {dt.strftime('%m/%d %H:%M')}  {txt}")

        for month in range(1, 13):
            items = sorted(buckets.get((year, month), []), key=_row_key)
            luns = sorted(lun_by_month.get((year, month), []), key=_row_key)
            ings = sorted(ing_by_month.get((year, month), []), key=_row_key)
            if not (items or luns or ings):
                continue

            L += ["", "-" * 72, f"  【{year} 年 {month} 月】", "-" * 72]

            if luns:
                L.append("    ◆ 月相（看该月主题落在哪个生活领域）:")
                for dt, l in luns:
                    h = house_of(l.moon.abs_pos, NATAL_CUSPS)
                    L.append(f"       {dt.strftime('%m/%d %H:%M')}  "
                             f"{pad(PHASE_CN.get(l.phase, l.phase), 6)}"
                             f"{pad(SIGN_CN.get(l.moon.sign, l.moon.sign), 6)}"
                             f"{pad(f'{l.moon.position:.1f}°', 8, '>')}"
                             f"  落本命第{HOUSE_CN[h - 1]}宫")

            if ings:
                L.append("    ◆ 换座:")
                for dt, i in ings:
                    L.append(f"       {dt.strftime('%m/%d %H:%M')}  "
                             f"{pad(cn_point(i.planet), 8)}"
                             f"{SIGN_CN.get(i.from_sign, i.from_sign)} → "
                             f"{SIGN_CN.get(i.sign, i.sign)}"
                             f"{'（逆行退回）' if i.retrograde else ''}")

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
                for dt, e in group:
                    L.append(f"       {dt.strftime('%m/%d %H:%M')}  "
                             f"流年{cn_point(e.p1_name)}{cn_aspect(e.aspect)}"
                             f"本命{cn_point(e.p2_name)}")

            fast = [e for _, e in items if e.p1_name in FAST]
            if fast:
                L.append(f"    （本月另有 {len(fast)} 条日月水金细碎相位，见 CSV）")

    return "\n".join(L)


# ────────────────────────────  次限推运  ────────────────────────────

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
              "-" * 72,
              "  " + pad("天体", 10) + pad("星座", 6) + pad("度数", 9, ">")
              + "  " + pad("落本命宫位", 12)]

        for key in ("sun", "moon", "mercury", "venus", "mars",
                    "ascendant", "medium_coeli"):
            p = getattr(ps, key)
            name = {"ascendant": "上升", "medium_coeli": "天顶"}.get(key, "")
            if not name:
                name = cn_point(getattr(p, "name", None) or key.capitalize())
            L.append("  " + pad(name, 10)
                     + pad(SIGN_CN.get(p.sign, p.sign), 6)
                     + pad(f"{p.position:.2f}", 9, ">") + "  "
                     + pad(f"第{HOUSE_CN[house_of(p.abs_pos, NATAL_CUSPS) - 1]}宫", 12))

        L += ["", "  ◆ 次限与本命的关键相位（误差 3° 内，按紧密程度排序）:"]
        asp = res.progressed_to_natal_aspects
        if asp:
            for a in sorted(asp, key=lambda x: x.orb):
                L.append("     次限" + pad(cn_point(a.progressed_point), 8)
                         + pad(cn_aspect(a.aspect), 6)
                         + "本命" + pad(cn_point(a.natal_point), 8)
                         + pad(f"误差 {a.orb:.2f}°", 13, ">"))
        else:
            L.append("     （无）")
        L.append("")
    return "\n".join(L)


# ────────────────────────────  导出 CSV  ────────────────────────────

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
        with open(outdir / fname, "w", encoding="utf-8-sig", newline="") as fh:
            wr = csv.DictWriter(fh, fieldnames=EVENT_COLUMNS)
            wr.writeheader()
            wr.writerows(subset)


# ────────────────────────────────  main  ────────────────────────────────

def main() -> None:
    global NATAL, NATAL_CUSPS

    from lib import console
    console.utf8_console()
    ap = console.parser(
        description="本命盘 + 逐月流年天象 + 次限推运")
    ap.add_argument("--name", default="命盘")
    ap.add_argument("--date", required=True, help="出生日期 YYYY-MM-DD")
    ap.add_argument("--time", required=True, help="出地当地钟表时间 HH:MM")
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
    ap.add_argument("--house-system", default="P", help="P=Placidus（默认）")
    ap.add_argument("--start-year", type=int, required=True, help="流年起始年")
    ap.add_argument("--end-year", type=int, required=True, help="流年结束年")
    ap.add_argument("--outdir", required=True,
                    help="产物目录（必填；脚本不自己建桌面文件夹）")
    ap.add_argument("--verbose", action="store_true",
                    help="恢复星历库的降级警告（排查凯龙数据源时用）")
    ap.add_argument("--allow-degraded", action="store_true",
                    help="首检未过时继续（报告会显式标注降级）")
    args = console.parse(ap)
    # 输入校验放在最前：调用方写错参数是 INPUT(3)，与环境(2)/数据(1)分清
    inputs.year_range(args.start_year, args.end_year)
    y, mo, d = inputs.date_tuple(args.date)
    h, mi = inputs.time_tuple(args.time)
    hs = inputs.house_system(args.house_system)   # 非法 id → INPUT(3)，不抛裸 traceback

    # 出生地：显式经纬度优先；否则查城市表；查不到就把「该反问用户什么」原样交出去
    from lib import cities
    try:
        loc = cities.resolve(city=args.city, lat=args.lat, lng=args.lng, tz=args.tz,
                             assume_beijing=args.assume_beijing_time)
    except cities.NeedInput as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(exitcodes.INPUT)
    for note in loc.notes:
        print(f"地点：{note}")

    eph_mod.quiet(args.verbose)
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

    # 产物目录**必须显式给**：脚本自己不往桌面写任何东西（桌面只放用户要的新盘产物）。
    outdir = Path(args.outdir)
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
    monthly_text = monthly_section(events, args.start_year, args.end_year, ecl)
    prog_text = progression_section(args.start_year, args.end_year, y)
    # v1.2.0 新增段落（追加在尾部；以上三段一个字节未动）：
    #  宫主星与接纳互容 + 应期节点（主星限含月限 / 法达 / 太阳弧 / ZR / 主限）+ 断语模板索引
    rulers_lines = render_classical.house_rulers_block(NATAL, width=72, bracket=True)
    recept_lines = render_classical.receptions_block(NATAL, width=72, bracket=True)
    timing_lines = render_classical.timing_block(
        NATAL, args.start_year, args.end_year, width=72, bracket=True)
    tpl_lines = render_classical.template_index_block(
        NATAL, args.start_year, width=72, bracket=True)
    from lib import narrative as narrative_mod
    from lib import verdicts as verdicts_mod
    vlist = verdicts_mod.build(NATAL, start_year=args.start_year, end_year=args.end_year)
    verdict_lines = narrative_mod.report_section(NATAL, start_year=args.start_year,
                                                 end_year=args.end_year)
    report = "\n".join([
        natal_text, monthly_text, prog_text,
        "\n".join(rulers_lines + recept_lines + timing_lines + tpl_lines + verdict_lines),
    ])
    (outdir / "完整报告.txt").write_text(report, encoding="utf-8")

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
    from lib import selfcheck as selfcheck_mod
    from lib import timing as timing_mod
    from lib.engine import load_params_from_subject
    from lib.version import skill_version

    fc_params = load_params_from_subject(NATAL)
    # forecast 不产出完整 _params.json（只在降级时写占位），所以自检在**临时文件**上做，
    # 不往产物目录里塞额外文件。
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        tmp_params = Path(td) / f"{args.name}_params.json"
        tmp_params.write_text(json.dumps({"params": fc_params}, ensure_ascii=False),
                              encoding="utf-8")
        ver_res = selfcheck_mod.verify_one(tmp_params)

    cmd = (f'venv/Scripts/python.exe scripts/forecast.py --name {args.name} '
           f'--date {args.date} --time {args.time} --lat {loc.lat} --lng {loc.lng} '
           f'--tz {loc.tz} --start-year {args.start_year} --end-year {args.end_year}'
           + (' --assume-beijing-time' if args.assume_beijing_time else ''))
    layers_mod.write_layered(
        outdir, kind="forecast", version=skill_version(), command=cmd,
        steps={
            "01": {"body": natal_text.splitlines(),
                   "summary": "本命盘：星体/虚点、宫位与四轴、本命相位（事实层）",
                   "data_source": f"{args.name}_params.json（若降级则见完整报告抬头）",
                   "command": cmd,
                   "selfcheck": ["数据已过 `verify.py` 五项自检"
                                 if ver_res["ok"] else
                                 "⚠ verify.py 未通过：" + str(ver_res.get("failed"))]},
            "02": {"body": monthly_text.splitlines(),
                   "summary": f"流年天象 {args.start_year}–{args.end_year}：逐月月相/换座/"
                              f"慢行星过运/火星触发 + 日月食",
                   "data_source": "流年相位.csv / .json + 完整报告.txt",
                   "command": cmd,
                   "selfcheck": ["精确成相均已过滤到残余误差 < 0.05°（见产物闸门）",
                                 "字段限制：本产物**无本命宫位列/逆行/入相出相**——"
                                 "解读时按 `references/03` 第七节降级"]},
            "03": {"body": prog_text.splitlines(),
                   "summary": "次限推运：每年 1 月 1 日切片 + 次限→本命相位（3° 内）",
                   "data_source": "完整报告.txt（次限段）",
                   "command": cmd,
                   "selfcheck": ["口径：引擎默认 `aspect_orb=3.0`、每年一切片、单向"]},
            "04": {"body": rulers_lines + recept_lines,
                   "summary": "宫主星（古典庙主 + 现代守护星）与状态；接纳/互容（存在与生效分栏）",
                   "data_source": "chart-data.json#/classical（`lib/dignity.py`）",
                   "command": "无（由前序数据推导）",
                   "selfcheck": ["口径已印在正文（古典庙主 / 埃及界 / Lilly 计分）"]},
            "05": {"body": timing_lines,
                   "summary": "应期节点：主星限（含月限）/法达/太阳弧/ZR/主限，附层级与叠加规则指引",
                   "data_source": "chart-data.json#/timing（`lib/timing.py`）",
                   "command": "无（由前序数据推导）",
                   "selfcheck": ["口径已印在正文（整宫主星限 / 月限年÷12 等分 / 真实太阳弧）",
                                 "劫夺盘会逐行披露「整宫 vs 引擎宫头」的差异"]},
            "06": {"body": tpl_lines + narrative_mod.narrative(
                    NATAL, start_year=args.start_year, end_year=args.end_year) + narrative_mod.evidence_appendix(
                    NATAL, start_year=args.start_year, end_year=args.end_year) + [
                "## agent 复核项（不影响脚本交付）", "",
                "- 上面断语由脚本按 `references/09` 五段式生成；应期已按 `references/08` 的层级"
                "（主限 ＞ 主星限 ＞ 返照盘 ＞ 行运）**只认两套技法同指的年份**",
                "- 请按上方「已加载 references」清单**逐条摘 1–2 句关键句**（防假读门禁）",
                "- 复核：强度分项、已触发的反证条件、以及应期窗口是否成立",
                "- 未接入/引擎无实现的字段不得编造"],
                "summary": "断语：按 references/09 五段式生成（含成色/强度/应期区间/反证）；agent 补 references 摘录",
                "data_source": "chart-data.json#/timing + references/08、09",
                "command": "无（解读层由 agent 生成）",
                "generator": layers_mod.GENERATOR_AGENT,
                "title_note": "本节是**解读层**：脚本只落骨架与「本盘适用模板索引」，内容由 agent 补齐。",
                "selfcheck": ["⛔ 待 agent 完成：断语依据 / 成立条件 / 反证条件 / references 关键句摘录"]},
            "07": {"body": selfcheck_mod.render(ver_res).splitlines() + [
                "", "## 产物闸门（运行时）", "",
                "- 判据：文件齐全 / 结构完整 / 无占位文本 / 降级三处留痕自洽 / **分层产物齐全**",
                "- 结论：见命令输出；未通过则任务**停在临时名**上（不会拿到终名）", "",
                "> 独立审查（审查不可代）：对外交付前，终审必须由**独立子代理**执行，"
                "结论追加到本节。"],
                "summary": "独立校验：`verify.py` 五项自检 + 产物闸门判据",
                "data_source": "自检结果（`lib/selfcheck.py`）",
                "command": cmd,
                "selfcheck": ["自检项与阈值见 `docs/maintenance.md` 与 `references/04`"]},
        },
        data={"birth": birth_info, "config": fc_params.get("config"),
              "location": {"source": loc.source, "lat": loc.lat, "lng": loc.lng,
                           "tz": loc.tz, "notes": loc.notes},
              "params": fc_params,
              "range": {"start_year": args.start_year, "end_year": args.end_year,
                        "events": len(events)},
              "classical": dignity_mod.summary(NATAL),
              "timing": timing_mod.timing_nodes(NATAL, args.start_year, args.end_year),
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
        paths=(tmp_params.name,))

    try:
        chart = ChartDataFactory.create_natal_chart_data(NATAL)
        ChartDrawer(chart, chart_language="CN").save_svg(
            output_path=str(outdir), filename=f"{args.name}_本命盘")
    except Exception as exc:                      # 画图失败不影响文字报告
        print(f"  星盘图生成失败（不影响报告）: {exc}")

    # ⑧ 产物完整性闸门（对应 liuyao 的 --validate）：报告与产物都写完了才查。
    #    不通过就以退出码 1 结束（不交付）。
    chk = product_check.check_products(outdir)
    if not chk.ok:
        print("\n" + product_check.render(chk))
        print("\n产物检查未通过：**不交付**（修完再重跑）。")
        sys.exit(exitcodes.FAIL)
    print(f"产物完整性检查: 通过（{chk.kind}，{len(chk.warnings)} 项警告）")

    print(f"\n产出 → {outdir.resolve()}")
    print("  完整报告.txt / 流年相位.csv / 流年相位.json / "
          "流年相位_日月水金细相位.csv / 本命盘.svg / _provenance.json")


if __name__ == "__main__":
    main()
