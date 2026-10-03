"""出生时间敏感性扫描（B8）。

前序最贵的一次教训：叶的出生时间从 19:47 更正为 20:15（差 28 分钟），结果

  - 上升 天秤 08.88° → 14.99°（移动 6.11°）
  - 12 个宫头全部移动 6.1–6.6°
  - **三颗星换宫**（火星 11→10、太阳 6→5、土星 6→5）
  - 一份报告的核心结论（「叶有事业心」，依据火星 10 宫）作废

而 SKILL.md 自己写着「出生时间尤其关键——差 4 分钟上升就移动约 1°」。
既然知道这最要紧，就该有工具。这个模块把结论**二分**：

  时间相关（不可信）：上升/天顶度数、宫头位移、换宫的星体
  时间无关（可信）  ：行星之间的相位及其误差

实现上只做一件事：以基点为中心、按步长重算若干张盘，逐个比较。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date as _date, timedelta

from lib.engine import NatalChart, house_of
from lib.contexts import ORB_LUM, ORB_OTHER   # 容许度唯一权威在这里（别在别处再抄一份）

SIGN_CN_LIST = ["白羊", "金牛", "双子", "巨蟹", "狮子", "处女",
                "天秤", "天蝎", "射手", "摩羯", "水瓶", "双鱼"]
HOUSE_CN_LIST = ["一", "二", "三", "四", "五", "六",
                 "七", "八", "九", "十", "十一", "十二"]

# 时间相关的点（随出生时间剧烈移动）与时间无关的点（行星之间）
STAR_KEYS = ["sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn",
             "uranus", "neptune", "pluto", "chiron", "true_north_lunar_node"]
KEY_CN = {"sun": "太阳", "moon": "月亮", "mercury": "水星", "venus": "金星",
          "mars": "火星", "jupiter": "木星", "saturn": "土星",
          "uranus": "天王星", "neptune": "海王星", "pluto": "冥王星",
          "chiron": "凯龙星", "true_north_lunar_node": "北交点"}

MAJOR_ASPECTS = [("conjunction", 0), ("sextile", 60), ("square", 90),
                 ("trine", 120), ("opposition", 180)]


def dms(deg: float) -> str:
    deg %= 360
    return f"{SIGN_CN_LIST[int(deg // 30)]}{deg % 30:05.2f}°"


@dataclass
class Moment:
    time: str
    asc: float
    mc: float
    cusps: list[float]
    houses: dict[str, int] = field(default_factory=dict)


@dataclass
class ScanResult:
    name: str
    base_time: str
    step: int
    offsets: list[int]
    moments: list[Moment]
    base_index: int
    positions: dict[str, float]
    asc_span: float
    mc_span: float
    cusp_max_shift: float
    changed: dict[str, list[tuple[str, int]]]
    aspects: list[tuple[float, str, str, float]]   # (orb, a, aspect, b)


def _chart(name, d, t, lat, lng, tz, city, nation, house_system) -> NatalChart:
    return NatalChart.from_birth(name=name, date=d, time=t, lat=lat, lng=lng,
                                 tz=tz, city=city, nation=nation,
                                 house_system=house_system)


def scan(name: str, date: str, time: str, lat: float, lng: float, tz: str,
         minutes: int = 30, step: int = 10, city: str | None = None,
         nation: str | None = None, house_system: str = "P") -> ScanResult:
    """以 time 为基点扫 ±minutes 分钟（步长 step）。"""
    if step <= 0:
        raise ValueError("步长必须为正")
    from lib import ephemeris as em
    em.quiet()          # 一次扫描要建十几张盘，凯龙的降级噪声会刷屏
    base_total = int(time[:2]) * 60 + int(time[3:5])
    offsets = list(range(-minutes, minutes + 1, step))
    if 0 not in offsets:
        offsets.append(0)
        offsets.sort()

    yy, mo, dd = (int(x) for x in date.split("-"))
    moments: list[Moment] = []
    positions: dict[str, float] = {}
    for off in offsets:
        tot = base_total + off
        day_shift, mins = divmod(tot, 24 * 60)
        d = (_date(yy, mo, dd) + timedelta(days=day_shift)).isoformat()
        t = f"{mins // 60:02d}:{mins % 60:02d}"
        chart = _chart(name, d, t, lat, lng, tz, city, nation, house_system)
        dump = chart.subject.model_dump()
        if off == 0:
            positions = {k: float(dump[k]["abs_pos"]) for k in STAR_KEYS
                         if k in dump}
        moments.append(Moment(
            time=t, asc=chart.cusps[0], mc=chart.cusps[9],
            cusps=list(chart.cusps),
            houses={k: house_of(dump[k]["abs_pos"], chart.cusps)
                    for k in STAR_KEYS if k in dump},
        ))

    base_i = offsets.index(0)
    base = moments[base_i]

    asc_span = max(m.asc for m in moments) - min(m.asc for m in moments)
    mc_span = max(m.mc for m in moments) - min(m.mc for m in moments)
    cusp_max_shift = max(
        max(abs((m.cusps[i] - base.cusps[i] + 180) % 360 - 180)
            for i in range(12))
        for m in moments)

    changed: dict[str, list[tuple[str, int]]] = {}
    for m in moments:
        for k, h in m.houses.items():
            if h != base.houses.get(k):
                changed.setdefault(KEY_CN.get(k, k), []).append((m.time, h))

    return ScanResult(
        name=name, base_time=time, step=step, offsets=offsets,
        moments=moments, base_index=base_i, positions=positions,
        asc_span=asc_span, mc_span=mc_span, cusp_max_shift=cusp_max_shift,
        changed=changed, aspects=_planet_aspects(positions))


def _planet_aspects(positions: dict[str, float]) -> list[tuple]:
    """行星之间的相位（与出生时间无关，用来证明「哪些结论站得住」）。"""
    out = []
    keys = [k for k in STAR_KEYS if k in positions]
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            sep = abs(positions[a] - positions[b]) % 360
            sep = min(sep, 360 - sep)
            orb_allowed = (ORB_LUM if ("sun" in (a, b) or "moon" in (a, b))
                           else ORB_OTHER)
            for name, angle in MAJOR_ASPECTS:
                orb = abs(sep - angle)
                if orb <= orb_allowed:
                    out.append((round(orb, 2), KEY_CN[a], name, KEY_CN[b]))
    return sorted(out)


def render(res: ScanResult, aspects_limit: int = 10) -> str:
    span = max(abs(res.offsets[0]), abs(res.offsets[-1]))
    L = [f"时间敏感性扫描（基点 {res.base_time}，步长 {res.step} 分，"
         f"范围 ±{span} 分）",
         f"  {'时刻':<8}{'上升':<13}{'天顶':<13}变化",
         "  " + "-" * 60]
    base = res.moments[res.base_index]
    for m in res.moments:
        mark = "  ← 基点" if m is base else ""
        delta = ""
        if m is not base:
            moved = [k for k in m.houses if m.houses[k] != base.houses.get(k)]
            if moved:
                delta = "  ★ " + "、".join(
                    f"{KEY_CN.get(k, k)} {HOUSE_CN_LIST[base.houses[k] - 1]}宫"
                    f"→{HOUSE_CN_LIST[m.houses[k] - 1]}宫" for k in moved)
        L.append(f"  {m.time:<8}{dms(m.asc):<13}{dms(m.mc):<13}{delta}{mark}")

    L += ["", "  结论"]
    L.append("    时间相关（不可信）：")
    L.append(f"      上升在扫描范围内移动 {res.asc_span:.2f}°、"
             f"天顶 {res.mc_span:.2f}°、宫头最大位移 "
             f"{res.cusp_max_shift:.2f}°")
    if res.changed:
        for pt, changes in res.changed.items():
            base_k = next((k for k, cn in KEY_CN.items() if cn == pt), None)
            start = base.houses.get(base_k)
            seq = [start] if start else []
            for _, h in changes:
                if not seq or seq[-1] != h:
                    seq.append(h)
            path = "→".join(f"{HOUSE_CN_LIST[h - 1]}宫" for h in seq if h)
            L.append(f"      受影响星体＝{pt}（{path}）")
    else:
        L.append("      扫描范围内没有星体换宫（上升/宫位仍然不可靠，"
                 "但落宫结论在这一范围内稳定）")

    L.append("    时间无关（可信）：行星之间的相位不随出生时间改变")
    L.append("      （严格说一天内月亮走约 13°，所以相差 30 分钟的两次排盘"
             "之间，月参与的 orb 会漂移约 0.25°；关系成不成立不变）——")
    for orb, a, name, b in res.aspects[:aspects_limit]:
        from lib.report import ASPECT_CN
        L.append(f"      {a} {ASPECT_CN.get(name, name)} {b}  {orb:.2f}°")
    if len(res.aspects) > aspects_limit:
        L.append(f"      …（共 {len(res.aspects)} 条）")
    return "\n".join(L)
