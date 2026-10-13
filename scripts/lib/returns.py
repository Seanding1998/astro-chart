"""返照盘：太阳返照（solar return，日返）与月亮返照（lunar return，月返）——v1.13.0。

判据在 `references/10-盘型选择与优先级.md` §3.4（逐条说明·日返／月返两条）与 §7.1。
本模块只做三件事：**取返照时刻起盘**、**把本命行星放进返照盘看落宫**、**印口径**。
数值全部来自引擎 `kerykeion.planetary_returns.PlanetaryReturnFactory`，不重算任何位置。

口径（必须随产物印出，改这里要同步 references/10 §3.4）：

- **返照时刻**：光体回到本命光体黄经度的时刻，由引擎求出（日返实测与本命太阳黄经一致到 1e-7 度，
  月返同理回到本命月亮黄经）。日返按**年**取（该公历年第一次），月返按**月**取（该月第一次）。
- **sect 重判**：返照盘的昼夜**按返照时刻**判，不沿用出生盘的 sect（references/10 §3.4）。
- **是否重置（relocate）**：长期分歧点——按**出生地**起还是按**当下居住地**起，两派宫位不同。
  本工具默认按**出生地**并把口径写进报告；要按当下居住地起，用 `relocate=(lat, lng, tz)` 显式给。
- **有效期**：日返「返照到返照」（约 365 天）；月返到下一次月返（约 27.3 天）。
- **判读顺序**：先看返照盘整体（行星在地平线上/下、哪个象限最拥挤），再行星集中的宫位
  （角宫=行动、续宫=巩固、果宫=收尾），再**把本命行星放进返照盘**看落宫，最后看四轴。
- **翻面条件**：日返与年主星（主星限）**同指**才算强信号；月返粒度细，**只看月返不下月度结论**，
  必须与月限/行运/本命叠加（references/10 §3.4「月返」条的翻面条件）。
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

#: 两种返照盘：`light`＝回到本命哪个光体的黄经；`span_cn`＝有效期的一句话
RETURN_KINDS = {
    "solar": {"light": "Sun", "title": "太阳返照盘（逐年）", "span_cn": "返照到返照（约 365 天）"},
    "lunar": {"light": "Moon", "title": "月亮返照盘（逐月）", "span_cn": "到下一次月返（约 27.3 天）"},
}


def _deg_in_sign(lon: float) -> float:
    return round(lon % 30.0, 4)


def _return_chart(subject, *, kind: str, year: int, month: int | None = None,
                  relocate: tuple | None = None) -> dict:
    """日返/月返的公共实现：取返照时刻起盘并整理成纯数据。

    Args:
        kind: `"solar"`（按年）或 `"lunar"`（按月）。
        year: 公历年。
        month: 公历月（`kind="lunar"` 时必填）。
        relocate: `(lat, lng, tz_str)`；不给＝按**出生地**起盘（本库默认口径）。
    """
    from kerykeion.planetary_returns import PlanetaryReturnFactory

    if kind not in RETURN_KINDS:
        raise ValueError(f"未知的返照盘类型：{kind!r}（只能是 solar/lunar）")
    if kind == "lunar" and month is None:
        raise ValueError("月返必须给 month")
    if relocate:
        lat, lng, tz_str = relocate
        mode = "重置到指定地点"
    else:
        lat, lng, tz_str = float(subject.lat), float(subject.lng), str(subject.tz_str)
        mode = "出生地（不重置）"
    from lib import dignity

    factory = PlanetaryReturnFactory(subject, lng=lng, lat=lat, tz_str=tz_str,
                                     online=False)
    # `next_return_from_date(year, 1, 1)` ＝ 该公历年里的第一次日返（＝本年度的返照盘）；
    # 月返同理取「该月 1 日之后的第一次」（＝该月第一张月返）。
    # ⚠ 不要用 `next_return_from_year` / `next_return_from_month_and_year`：引擎 7.0 起废弃它们
    #（实测会往输出打 DeprecationWarning，混进产物），这里直接用新入口。
    if kind == "solar":
        model = factory.next_return_from_date(year, 1, 1, return_type="Solar")
    else:
        model = factory.next_return_from_date(year, int(month), 1, return_type="Lunar")
    raw = model.model_dump()
    cusps = [float(getattr(model, k).abs_pos) for k in CUSP_KEYS]
    asc, mc = getattr(model, "first_house", None), getattr(model, "tenth_house", None)
    asc_ruler = dignity.get_domicile_ruler(str(asc.sign)) if asc is not None else None
    light = RETURN_KINDS[kind]["light"]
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
    # 关键一步：把**本命**行星放进返照盘看它落在哪（references/10 §3.4 顺序第 3 步）
    natal_in_return = []
    for name in CLASSICAL_PLANETS:
        np_ = getattr(subject, name.lower(), None)
        if np_ is None:
            continue
        natal_in_return.append({
            "planet": name, "planet_cn": POINT_CN.get(name, name),
            "natal_sign_cn": SIGN_CN.get(str(np_.sign), str(np_.sign)),
            "return_house": house_of(float(np_.abs_pos), cusps),
        })
    return_light = next((r for r in planets if r["planet"] == light), None)
    natal_light = getattr(subject, light.lower(), None)
    return {
        "kind": kind,
        "year": year,
        "month": int(month) if kind == "lunar" else None,
        "local_datetime": str(raw.get("iso_formatted_local_datetime") or ""),
        "utc_datetime": str(raw.get("iso_formatted_utc_datetime") or ""),
        "sect": "日盘" if raw.get("is_diurnal") else "夜盘",
        "location_mode": mode,
        "location": {"lat": lat, "lng": lng, "tz": tz_str},
        "asc": {"sign_cn": SIGN_CN.get(str(asc.sign), str(asc.sign)),
                "degree_in_sign": _deg_in_sign(float(asc.abs_pos))} if asc else None,
        "mc": {"sign_cn": SIGN_CN.get(str(mc.sign), str(mc.sign)),
               "degree_in_sign": _deg_in_sign(float(mc.abs_pos))} if mc else None,
        # 口径①「年主」：返照盘**上升主星**（返照盘自己的命主）
        "asc_ruler": asc_ruler,
        "asc_ruler_cn": POINT_CN.get(str(asc_ruler), str(asc_ruler)) if asc_ruler else "—",
        "planets": planets,
        "quadrants": clusters,
        "angular_cn": [r["planet_cn"] for r in planets if r["house"] in ANGULAR],
        "succedent_cn": [r["planet_cn"] for r in planets if r["house"] in SUCCEDENT],
        "cadent_cn": [r["planet_cn"] for r in planets if r["house"] in CADENT],
        "natal_in_return": natal_in_return,
        # 起盘的正确性凭据：返照时刻的光体黄经必须回到本命值（测试据此断言）
        "light": {
            "name": light, "name_cn": POINT_CN.get(light, light),
            "natal_abs": round(float(natal_light.abs_pos), 6) if natal_light else None,
            "return_abs": return_light["abs_pos"] if return_light else None,
        },
        "span_cn": RETURN_KINDS[kind]["span_cn"],
        "engine": "kerykeion.planetary_returns.PlanetaryReturnFactory",
        "note": "sect 按返照时刻重判；是否重置到当下居住地是长期分歧点，本库默认按出生地；"
                f"有效期＝{RETURN_KINDS[kind]['span_cn']}",
    }


def solar_return(subject, year: int, *, relocate: tuple | None = None) -> dict:
    """该年度的太阳返照盘（一年一张，取该公历年第一次）。"""
    return _return_chart(subject, kind="solar", year=year, relocate=relocate)


def lunar_return(subject, year: int, month: int, *,
                 relocate: tuple | None = None) -> dict:
    """该月的月亮返照盘（一月一张，取该公历月第一次）。"""
    return _return_chart(subject, kind="lunar", year=year, month=month,
                         relocate=relocate)


def year_lord_crossing(subject, sr: dict) -> dict | None:
    """日返的两套「年主」定义 + 交叉核对（references/10 §3.4）。

    「年主」在实务里有两套定义，二者**不等同**，所以本函数**分别命名、不合并**：

    - 口径① **返照盘上升主星**（返照盘自己的命主，`sr['asc_ruler']`）；
    - 口径② **主星限（小限）当年的年主星**（`timing.profection()`，整宫口径）。

    两套**同指**（同一颗星）才算强信号；不同指只作参考。取不到主星限时返回 None（不编造）。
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


def month_lord_crossing(subject, lr: dict) -> dict | None:
    """月返与**月限主星**的交叉核对（`references/08` §8.4 第 4 条的月限口径）。

    月返粒度细（约 27 天），判读必须先与月限/行运/本命叠加；取不到月限时返回 None（不编造）。
    """
    from lib import timing

    when = str(lr.get("local_datetime") or "")[:10]
    if not when:
        return None
    try:
        pro = timing.profection(subject, when)
    except Exception:                                  # noqa: BLE001
        return None
    m = pro.get("month_lord") or {}
    return {
        "month_index": m.get("month_index"),
        "month_lord": m.get("lord"),
        "month_lord_cn": m.get("lord_cn") or POINT_CN.get(str(m.get("lord")), str(m.get("lord"))),
        "month_sign_cn": m.get("sign_cn"),
        "same": bool(m.get("lord") and lr.get("asc_ruler") and m["lord"] == lr["asc_ruler"]),
        "note": "月返与月限主星同指才算强信号；只看月返不下月度结论（references/10 §3.4）",
    }


def _summary_rows(returns: list[dict], *, first_col: str) -> list[list[object]]:
    body = []
    for r in returns:
        quad = (max(r["quadrants"], key=lambda q: len(r["quadrants"][q]))
                if r["quadrants"] else "—")
        label = (f"{r['year']}" if r["kind"] == "solar"
                 else f"{r['year']}-{int(r['month']):02d}")
        body.append([label, r["local_datetime"][:16].replace("T", " "),
                     f"{r['asc']['sign_cn']} {r['asc']['degree_in_sign']:.2f}°"
                     if r.get("asc") else "—",
                     r["sect"], f"{quad}（{len(r['quadrants'].get(quad, []))} 颗）",
                     "、".join(r["angular_cn"]) or "—"])
    return body


def render_block(returns: list[dict], *, width: int = 72) -> list[str]:
    """报告段落【太阳返照盘（逐年）】——只印事实与口径，解读规则见 references/10 §3.4。"""
    from lib.render_classical import _head                     # 同一套标题风格
    from lib.mdtable import table as md_table

    L = _head(RETURN_KINDS["solar"]["title"], width, True, "10-3.4")
    L.append("  口径：返照时刻＝太阳回到本命太阳黄经度的时刻；**sect 按返照时刻重判**；"
             "默认按**出生地**起盘（是否重置到当下居住地是分歧点，见 references/10 §3.4）")
    body = _summary_rows(returns, first_col="年")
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


def render_lunar_block(returns: list[dict], *, width: int = 72) -> list[str]:
    """报告段落【月亮返照盘（逐月）】——一月一行；本命行星落宫见 `chart-data.json#/lunar_returns`。"""
    from lib.render_classical import _head
    from lib.mdtable import table as md_table

    L = _head(RETURN_KINDS["lunar"]["title"], width, True, "10-3.4")
    L.append("  口径：**月返＝月亮回到本命月亮黄经度的时刻起盘**，有效期到下一次月返（约 27.3 天）；"
             "**sect 按返照时刻重判**；默认按**出生地**起盘")
    body = []
    for lr in returns:
        quad = (max(lr["quadrants"], key=lambda q: len(lr["quadrants"][q]))
                if lr["quadrants"] else "—")
        crossed = lr.get("month_lord") or {}
        lord = crossed.get("month_lord_cn") or "—"
        if crossed:
            lord += "（同指）" if crossed.get("same") else ""
        body.append([f"{lr['year']}-{int(lr['month']):02d}",
                     lr["local_datetime"][:16].replace("T", " "),
                     f"{lr['asc']['sign_cn']} {lr['asc']['degree_in_sign']:.2f}°"
                     if lr.get("asc") else "—",
                     lr["sect"], f"{quad}（{len(lr['quadrants'].get(quad, []))} 颗）",
                     "、".join(lr["angular_cn"]) or "—", lord])
    if body:
        L += md_table(["年月", "返照时刻（当地）", "上升", "昼夜（按返照时刻）",
                       "最拥挤象限", "角宫行星", "月限主星"], body,
                      align=["^", "<", "<", "^", "<", "<", "<"])
    L.append("    说明：月返粒度细（约 27 天），**只看月返不下月度结论**——"
             "必须与月限主星、行运与本命叠加（references/10 §3.4「月返」条）；"
             "每月一张的完整盘面（含本命行星落月返宫）见 `chart-data.json#/lunar_returns`")
    return L
