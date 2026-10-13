"""重置盘（relocated chart）——v1.14.0 接线。

判据在 `references/10-盘型选择与优先级.md` §3.4（重置盘条目）与 §7.1。

**它回答什么**：「换到新地方之后，我的盘怎么变」。做法是**同一个出生时刻**（同一 UT）
换到新地点重算——数值全部交给引擎 `kerykeion.relocated_chart.RelocatedChartFactory`。

口径（必须随产物印出，改这里要同步 references/10 §3.4）：

- **行星黄经不变**：重算的只有**宫位、四轴**，以及由上升派生的阿拉伯点（福点等）。
  本模块把「不变」做成可机器核对的字段 `max_lon_delta`（各点黄经的最大偏差），
  产物闸门据此断言它趋近 0——**声明过的事要由机器查真**。
- **同一出生时刻**：UT 不变，变的只是它在当地的钟表表示（跨时区时 `local_datetime` 会变）。
- **昼夜不变**：sect 由时刻与地平线决定，重置盘沿用同一时刻，所以昼夜不重判
  （与「返照盘按返照时刻重判」不是一回事）。
- **不是本命盘的升级版**：重置盘不改变本命行星位置，**不得**据此改写本命结论
  （references/10 §3.4 的翻面条件）。
- **流派分歧**：要不要用、什么时候用重置盘有分歧（迁移、择地场景常用）；引用时声明所采口径。
"""
from __future__ import annotations

from lib.engine import CUSP_KEYS, NatalChart, house_of
from lib.report import POINT_CN, SIGN_CN

#: 重置盘要对照的点位（与 `scripts/chart.py` 的 MAIN_POINTS 同源：十大行星＋凯龙＋北交点）
POINTS = ("sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn",
          "uranus", "neptune", "pluto", "chiron", "true_north_lunar_node")

#: 口径声明里必须出现的两条（产物闸门按它们查）
INVARIANT_CN = "行星黄经不变"
SAME_MOMENT_CN = "同一出生时刻"


def _deg_in_sign(lon: float) -> float:
    return round(lon % 30.0, 4)


def relocate(subject, *, lat: float, lng: float, tz: str | None = None,
             city: str | None = None, nation: str | None = None) -> dict:
    """把一张本命盘重置到新地点。

    Args:
        subject: 本命盘（`AstrologicalSubject`）。
        lat / lng: 新地点的纬度 / 经度。
        tz: 新地点的 IANA 时区；不给＝沿用出生地时区（同一 UT 不变，只是钟表表示）。
        city / nation: 只作标注。

    Returns:
        纯数据 dict（供报告段与 `chart-data.json#/relocated` 使用）。
    """
    from kerykeion.relocated_chart import RelocatedChartFactory

    shifted = RelocatedChartFactory.relocate(
        subject, new_lat=float(lat), new_lng=float(lng),
        new_city=city or "重置盘", new_nation=nation or "",
        new_tz_str=tz or str(subject.tz_str))
    natal, rel = NatalChart(subject), NatalChart(shifted)
    natal_raw, rel_raw = subject.model_dump(), shifted.model_dump()

    planets = []
    deltas = []
    changed = []
    for key in POINTS:
        np_, rp_ = natal_raw.get(key), rel_raw.get(key)
        if not np_ or not rp_:
            continue
        n_lon, r_lon = float(np_["abs_pos"]), float(rp_["abs_pos"])
        deltas.append(abs(n_lon - r_lon))
        n_house = house_of(n_lon, natal.cusps)
        r_house = house_of(r_lon, rel.cusps)
        row = {
            "key": key,
            "planet_cn": POINT_CN.get(str(np_["name"]), str(np_["name"])),
            "natal_sign_cn": SIGN_CN.get(str(np_["sign"]), str(np_["sign"])),
            "natal_house": n_house,
            "relocated_sign_cn": SIGN_CN.get(str(rp_["sign"]), str(rp_["sign"])),
            "relocated_house": r_house,
            "house_changed": n_house != r_house,
        }
        if row["house_changed"]:
            changed.append(row)
        planets.append(row)

    def _axis(natal_point, rel_point) -> dict:
        """四轴对照。⚠ 点位可能不存在（引擎按 `active_points` 决定算不算），
        缺了就给 `available=False` —— 不许拿 None 去取 `.sign`。"""
        if natal_point is None or rel_point is None:
            return {"available": False, "natal_sign_cn": "—", "natal_degree": None,
                    "relocated_sign_cn": "—", "relocated_degree": None, "changed": None}
        return {
            "available": True,
            "natal_sign_cn": SIGN_CN.get(str(getattr(natal_point, "sign", "")), ""),
            "natal_degree": _deg_in_sign(float(getattr(natal_point, "abs_pos", 0.0))),
            "relocated_sign_cn": SIGN_CN.get(str(getattr(rel_point, "sign", "")), ""),
            "relocated_degree": _deg_in_sign(float(getattr(rel_point, "abs_pos", 0.0))),
            "changed": (str(getattr(natal_point, "sign", ""))
                        != str(getattr(rel_point, "sign", ""))),
        }

    nf, rf = getattr(subject, "pars_fortunae", None), getattr(shifted, "pars_fortunae", None)
    fortune = None
    if nf is not None and rf is not None:
        fortune = {
            "natal_sign_cn": SIGN_CN.get(str(nf.sign), ""),
            "relocated_sign_cn": SIGN_CN.get(str(rf.sign), ""),
            "natal_house": house_of(float(nf.abs_pos), natal.cusps),
            "relocated_house": house_of(float(rf.abs_pos), rel.cusps),
        }
    return {
        "city": city, "nation": nation,
        "lat": float(lat), "lng": float(lng), "tz": tz or str(subject.tz_str),
        "local_datetime": str(rel_raw.get("iso_formatted_local_datetime") or ""),
        "utc_datetime": str(rel_raw.get("iso_formatted_utc_datetime") or ""),
        "sect": "日盘" if rel_raw.get("is_diurnal") else "夜盘",
        "sect_unchanged": bool(rel_raw.get("is_diurnal")) == bool(subject.is_diurnal),
        "asc": _axis(getattr(subject, "ascendant", None), getattr(shifted, "ascendant", None)),
        "mc": _axis(getattr(subject, "medium_coeli", None),
                    getattr(shifted, "medium_coeli", None)),
        "fortune": fortune,
        "planets": planets,
        "house_changed": changed,
        "house_changed_cn": [r["planet_cn"] for r in changed],
        "max_lon_delta": round(max(deltas) if deltas else 0.0, 9),
        "invariant_note": (f"{INVARIANT_CN}（各点黄经最大偏差 {max(deltas) if deltas else 0.0:.2e}°）；"
                           f"{SAME_MOMENT_CN}，只换观察地点"),
        "note": "重算的是宫位、四轴与由上升派生的阿拉伯点；**不得**当成本命盘的升级版，"
                "也不得据此改写本命结论（references/10 §3.4 重置盘条）",
        "engine": "kerykeion.relocated_chart.RelocatedChartFactory",
    }


def render_block(rel: dict, *, width: int = 66, bracket: bool = False) -> list[str]:
    """报告段落【重置盘（relocated）】——只印事实与口径。"""
    from lib.render_classical import _head
    from lib.mdtable import table as md_table

    where = "／".join(x for x in (rel.get("city"), rel.get("nation")) if x) or "指定地点"
    L = _head("重置盘（relocated）", width, bracket, "10-3.4")
    L.append(f"  地点：{where}（{rel['lat']:.4f}, {rel['lng']:.4f}，{rel['tz']}）；"
             f"当地时刻 {str(rel['local_datetime'])[:16].replace('T', ' ')}"
             f"（UT {str(rel['utc_datetime'])[:16].replace('T', ' ')}）")
    L.append(f"  口径：**{SAME_MOMENT_CN}**（UT 不变）；**{INVARIANT_CN}**"
             f"（实测各点黄经最大偏差 {rel['max_lon_delta']:.2e}°）；重算的是宫位、四轴与"
             f"由上升派生的阿拉伯点；昼夜沿用本命（{rel['sect']}）")
    rows = []
    for label, key in (("上升", "asc"), ("天顶", "mc")):
        a = rel[key]
        if not a.get("available", True):
            rows.append([label, "—", "—", "不可用"])
            continue
        rows.append([label, f"{a['natal_sign_cn']} {a['natal_degree']:.2f}°",
                     f"{a['relocated_sign_cn']} {a['relocated_degree']:.2f}°",
                     "变" if a["changed"] else "同星座"])
    if rel["fortune"]:
        f = rel["fortune"]
        rows.append(["福点（落宫）", f"{f['natal_house']} 宫", f"{f['relocated_house']} 宫",
                     "变" if f['natal_house'] != f['relocated_house'] else "不变"])
    else:
        rows.append(["福点", "本盘未算", "本盘未算", "不可用"])
    L += md_table(["项目", "本命", "重置后", "是否改变"], rows, align=["<", "<", "<", "^"])
    if rel["planets"]:
        body = [[r["planet_cn"], r["natal_sign_cn"], f"{r['natal_house']} 宫",
                 f"{r['relocated_house']} 宫"] for r in rel["planets"]]
        L += md_table(["天体", "星座（黄经不变）", "本命落宫", "重置后落宫"], body,
                      align=["<", "<", ">", ">"])
        if rel["house_changed_cn"]:
            L.append("    改宫的天体：" + "、".join(rel["house_changed_cn"]))
        else:
            L.append("    改宫的天体：无（各天体在本命与重置盘落在同一宫）")
    L.append(f"    说明：{rel['note']}")
    return L
