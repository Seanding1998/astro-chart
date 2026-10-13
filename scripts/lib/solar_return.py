"""太阳返照盘（solar return，日返）——v1.12.0 接线。

判据在 `references/10-盘型选择与优先级.md` §3.4（逐条说明·日返）与 §7.1。
本模块只做三件事：**取返照时刻起盘**、**把本命行星放进返照盘看落宫**、**印口径**。
数值全部来自引擎 `kerykeion.planetary_returns.PlanetaryReturnFactory`，不重算任何位置。

口径（必须随产物印出，改这里要同步 references/10 §3.4）：

- **返照时刻**：太阳回到本命太阳黄经度的时刻，由引擎求出（实测与本命太阳黄经一致到 1e-7 度）。
- **sect 重判**：返照盘的昼夜**按返照时刻**判，不沿用出生盘的 sect（references/10 §3.4）。
- **是否重置（relocate）**：这是长期分歧点——返照盘该按**出生地**起，还是按**当下居住地**起，
  两派宫位不同。本工具默认按**出生地**，并把这个口径写进报告；要按当下居住地起，
  用 `relocate=(lat, lng, tz)` 显式给（按 relocated chart 的口径）。
- **判读顺序**：先看返照盘整体（行星在地平线上/下、哪个象限最拥挤），再行星集中的宫位
  （角宫=行动、续宫=巩固、果宫=收尾），再**把本命行星放进返照盘**看落宫，最后看四轴；
  与年主星（主星限）**同指**才算强信号（Rule of 3）。
"""
from __future__ import annotations

from lib.engine import CUSP_KEYS, house_of
from lib.report import POINT_CN, SIGN_CN

CLASSICAL_PLANETS = ("Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn")

#: 象限分组（references/10 §3.4 判读顺序第 1 步）
QUADRANTS = {"1–4": (1, 2, 3, 4), "5–8": (5, 6, 7, 8), "9–12": (9, 10, 11, 12)}
ANGULAR = (1, 4, 7, 10)
SUCCEDENT = (2, 5, 8, 11)
CADENT = (3, 6, 9, 12)


def _deg_in_sign(lon: float) -> float:
    return round(lon % 30.0, 4)


def solar_return(subject, year: int, *, relocate: tuple | None = None) -> dict:
    """该年度的太阳返照盘。

    Args:
        subject: 本命盘（`AstrologicalSubject`）。
        year: 公历年。
        relocate: `(lat, lng, tz_str)`；不给＝按**出生地**起盘（本库默认口径）。

    Returns:
        一个纯数据 dict（供报告段落与 `chart-data.json` 使用）。
    """
    from kerykeion.planetary_returns import PlanetaryReturnFactory

    if relocate:
        lat, lng, tz_str = relocate
        mode = "重置到指定地点"
    else:
        lat, lng, tz_str = float(subject.lat), float(subject.lng), str(subject.tz_str)
        mode = "出生地（不重置）"
    from lib import dignity

    factory = PlanetaryReturnFactory(subject, lng=lng, lat=lat, tz_str=tz_str,
                                     online=False)
    # `next_return_from_date(year, 1, 1)` ＝ 该公历年里的第一次日返（＝本年度的返照盘）。
    # 旧写法 `next_return_from_year` 在引擎 7.0 起废弃，这里直接用新入口，避免弃用告警混进产物输出。
    model = factory.next_return_from_date(year, 1, 1, return_type="Solar")
    raw = model.model_dump()
    cusps = [float(getattr(model, k).abs_pos) for k in CUSP_KEYS]
    asc, mc = getattr(model, "first_house", None), getattr(model, "tenth_house", None)
    asc_ruler = dignity.get_domicile_ruler(str(asc.sign)) if asc is not None else None
    planets = []
    for name in CLASSICAL_PLANETS:
        p = getattr(model, name.lower(), None)
        if p is None:
            continue
        planets.append({
            "planet": name, "planet_cn": POINT_CN.get(name, name),
            "sign_cn": SIGN_CN.get(str(p.sign), str(p.sign)),
            "degree_in_sign": _deg_in_sign(float(p.abs_pos)),
            "abs_pos": round(float(p.abs_pos), 6),
            "house": house_of(float(p.abs_pos), cusps),
            "retrograde": bool(getattr(p, "retrograde", False)),
        })
    clusters = {q: [] for q in QUADRANTS}
    for r in planets:
        for q, houses in QUADRANTS.items():
            if r["house"] in houses:
                clusters[q].append(r["planet_cn"])
    angular = [r["planet_cn"] for r in planets if r["house"] in ANGULAR]
    succedent = [r["planet_cn"] for r in planets if r["house"] in SUCCEDENT]
    cadent = [r["planet_cn"] for r in planets if r["house"] in CADENT]
    # 关键一步：把**本命**行星放进返照盘看它落在哪（references/10 §3.4 顺序第 3 步）
    natal_in_return = []
    for name in CLASSICAL_PLANETS:
        np_ = getattr(subject, name.lower(), None)
        if np_ is None:
            continue
        lon = float(np_.abs_pos)
        natal_in_return.append({
            "planet": name, "planet_cn": POINT_CN.get(name, name),
            "natal_sign_cn": SIGN_CN.get(str(np_.sign), str(np_.sign)),
            "return_house": house_of(lon, cusps),
        })
    return {
        "year": year,
        "local_datetime": str(raw.get("iso_formatted_local_datetime") or ""),
        "utc_datetime": str(raw.get("iso_formatted_utc_datetime") or ""),
        "sect": "日盘" if raw.get("is_diurnal") else "夜盘",
        "location_mode": mode,
        "location": {"lat": lat, "lng": lng, "tz": tz_str},
        "asc": {"sign_cn": SIGN_CN.get(str(asc.sign), str(asc.sign)),
                "degree_in_sign": _deg_in_sign(float(asc.abs_pos))} if asc else None,
        "mc": {"sign_cn": SIGN_CN.get(str(mc.sign), str(mc.sign)),
               "degree_in_sign": _deg_in_sign(float(mc.abs_pos))} if mc else None,
        # 口径①「年主」：返照盘**上升主星**（返照盘的命主）
        "asc_ruler": asc_ruler,
        "asc_ruler_cn": POINT_CN.get(str(asc_ruler), str(asc_ruler)) if asc_ruler else "—",
        "planets": planets,
        "quadrants": clusters,
        "angular_cn": angular, "succedent_cn": succedent, "cadent_cn": cadent,
        "natal_in_return": natal_in_return,
        "engine": "kerykeion.planetary_returns.PlanetaryReturnFactory",
        "note": "sect 按返照时刻重判；是否重置到当下居住地是长期分歧点，本库默认按出生地；"
                "有效期按「返照到返照」",
    }


def year_lord_crossing(subject, sr: dict) -> dict | None:
    """返照盘的两套「年主」定义 + 交叉核对（references/10 §3.4）。

    「年主」在实务里有两套定义，二者**不等同**，所以本函数**分别命名、不合并**：

    - 口径① **返照盘上升主星**（返照盘自己的命主，`sr['asc_ruler']`）；
    - 口径② **主星限（小限）当年的年主星**（`timing.profection()`，整宫口径）。

    两套**同指**（同一颗星）才算强信号；不同指只作参考。
    取不到主星限时返回 None（不编造）。
    """
    from lib import dignity, timing

    when = str(sr.get("local_datetime") or "")[:10]
    if not when:
        return None
    try:
        pro = timing.profection(subject, when)
    except Exception:                                  # noqa: BLE001 —— 取不到就不写这一行
        return None
    asc = getattr(subject, "ascendant", None)
    natal_asc_ruler = dignity.get_domicile_ruler(str(asc.sign)) if asc is not None else None
    lord = pro.get("lord")
    return_asc = sr.get("asc_ruler")
    return {
        "return_asc_ruler": return_asc,
        "return_asc_ruler_cn": sr.get("asc_ruler_cn")
        or POINT_CN.get(str(return_asc), str(return_asc)),
        "profection_lord": lord,
        "profection_lord_cn": pro.get("lord_cn") or POINT_CN.get(str(lord), str(lord)),
        "year_house": pro.get("house"),
        "year_sign_cn": pro.get("sign_cn"),
        "year_start": pro.get("year_start"),
        "year_end": pro.get("year_end"),
        "natal_asc_ruler_cn": POINT_CN.get(str(natal_asc_ruler), str(natal_asc_ruler)),
        "same": bool(lord and return_asc and lord == return_asc),
        "note": "两套「年主」：① 返照盘上升主星（返照盘的命主）② 主星限年主星（整宫小限）；"
                "同指才算强信号，不同指只作参考（Rule of 3）",
    }


def render_block(returns: list[dict], *, width: int = 72) -> list[str]:
    """报告段落【太阳返照盘（逐年）】——只印事实与口径，解读规则见 references/10 §3.4。"""
    from lib.render_classical import _head                     # 同一套标题风格
    from lib.mdtable import table as md_table

    L = _head("太阳返照盘（逐年）", width, True, "10-3.4")
    L.append("  口径：返照时刻＝太阳回到本命太阳黄经度的时刻；**sect 按返照时刻重判**；"
             "默认按**出生地**起盘（是否重置到当下居住地是分歧点，见 references/10 §3.4）")
    body = []
    for sr in returns:
        quad = max(sr["quadrants"], key=lambda q: len(sr["quadrants"][q])) if sr["quadrants"] else "—"
        body.append([sr["year"], sr["local_datetime"][:16].replace("T", " "),
                     f"{sr['asc']['sign_cn']} {sr['asc']['degree_in_sign']:.2f}°"
                     if sr.get("asc") else "—",
                     sr["sect"], f"{quad}（{len(sr['quadrants'].get(quad, []))} 颗）",
                     "、".join(sr["angular_cn"]) or "—"])
    if body:
        L += md_table(["年", "返照时刻（当地）", "上升", "昼夜（按返照时刻）",
                       "最拥挤象限", "角宫行星"], body,
                      align=["^", "<", "<", "^", "<", "<"])
    for sr in returns:
        crossed = sr.get("year_lord") or {}
        if crossed:
            same = "**同指**" if crossed.get("same") else "不同指"
            L.append(f"    {sr['year']} 年主（两套口径）：① 返照盘上升主星 "
                     f"{crossed.get('return_asc_ruler_cn', '—')}；② 主星限年主星 "
                     f"{crossed.get('profection_lord_cn', '—')}"
                     f"（{crossed.get('year_house', '—')} 宫 "
                     f"{crossed.get('year_sign_cn', '—')}，"
                     f"{crossed.get('year_start', '—')}→{crossed.get('year_end', '—')}）"
                     f"—— {same}")
        placed = "、".join(f"{r['planet_cn']}→{r['return_house']}宫"
                          for r in sr["natal_in_return"])
        L.append(f"    {sr['year']} 本命行星落返照盘：{placed or '—'}")
    L.append("    说明：判读顺序＝返照盘整体 → 行星集中宫位（角/续/果）→ **本命行星落返照宫**"
             " → 四轴；与年主星同指才算强信号（references/10 §3.4）")
    return L
