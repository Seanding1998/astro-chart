"""应期技法层（v1.2.0）：主星限 / 法达 / 太阳弧 / 黄道释放 / 主限。

这一层把「哪一年、哪一月、哪一天该发生什么」的候选时点算出来。它**不解释含义**——
含义按 `references/07–09` 的规则写，时点按这里的口径算。

口径（写死；与引擎实测一致，依据见桌面《引擎能力探查.md》§4.5）：

- **主星限（profection）**：年界 = 生日；从上升所在星座起算整宫；`(age mod 12) + 1` 宫；
  主星取该宫头星座的**古典庙主**。引擎 `ProfectionsFactory` 即此口径（实测 28 岁 →
  第 5 宫处女 → 水星）。
- **月限（月主星）**：引擎不输出月级，本层自行推算 = 年宫起，每月推进一宫（生日为中点）。
  ⚠ 口径待 R4 调研核对（希腊化与中世纪的起算差一天/一宫之说）；本函数把口径写在上方注释里，
  改口径要同步文档与测试。
- **法达（firdaria）**：引擎 `FirdariaFactory`。日生盘顺序 太阳10→金星8→水星13→月亮9→
  土星11→木星12→火星7→北交3→南交2（一轮 75 年），每段含 7 个子周期；夜生盘顺序不同。
- **太阳弧（solar arc）**：引擎 `SolarArcFactory`。**实测用的是「真实太阳弧」**
  （弧值/年龄 ≈ 1.005–1.009，10 岁 10.0658°、40 岁 40.2646°），**不是** 1°/年、
  **也不是** Naibod 0.9856°/年 —— 报告与文档里必须声明用的是这一套。
  引擎已给出 `directed_to_natal_aspects`（方向点 ↔ 本命点，含 orb）。
- **黄道释放（ZR）**：引擎 `ZodiacalReleasingFactory`，默认福点、2 层。
- **主限（primary directions）**：引擎 `PrimaryDirectionsFactory`，`rate_key='ptolemy'`
  （实测 80 年 260 条、<0.1 s）。本版是否进报告见 CHANGELOG；**不许写「本工具不支持」**。
"""
from __future__ import annotations

from datetime import date, datetime

from lib.report import ASPECT_CN, POINT_CN, SIGN_CN

# 引擎的点名 → 中文（含四轴；POINT_CN 里已有大部分）
_EXTRA_CN = {"Ascendant": "上升", "Medium_Coeli": "天顶", "Descendant": "下降",
             "Imum_Coeli": "天底", "North_Node": "北交点", "South_Node": "南交点",
             "True_North_Lunar_Node": "北交点", "Mean_North_Lunar_Node": "北交点",
             "Pars_Fortunae": "福点", "Pars_Spiritus": "精神点"}


def cn(name: str) -> str:
    """引擎点名 → 中文（找不到就原样返回，绝不猜）。"""
    return POINT_CN.get(name) or _EXTRA_CN.get(name) or name


def _iso(when: str | date | datetime) -> str:
    if isinstance(when, datetime):
        return when.date().isoformat()
    if isinstance(when, date):
        return when.isoformat()
    return str(when)[:10]


def _age_at(birth_iso: str, when: str | date | datetime) -> int:
    """周岁（按生日当天进位，与主星限的年界一致）。"""
    b = date.fromisoformat(birth_iso[:10])
    w = date.fromisoformat(_iso(when))
    return w.year - b.year - ((w.month, w.day) < (b.month, b.day))


def profection(subject, when: str | date | datetime, *, years_before: int = 0,
               years_after: int = 0) -> dict:
    """主星限：返回当期年主星，以及前后若干年（默认只当期）。"""
    from kerykeion.profections import ProfectionsFactory

    m = ProfectionsFactory.from_subject(
        subject, target_date=_iso(when),
        years_before=years_before, years_after=years_after).model_dump()
    cur = m["current"]
    out = {
        "date": _iso(when),
        "age": cur["age"],
        "house": cur["house"],
        "sign_cn": SIGN_CN.get(cur["sign"], cur["sign"]),
        "lord": cur["lord"],
        "lord_cn": cn(cur["lord"]),
        "year_start": cur["year_start"][:10],
        "year_end": cur["year_end"][:10],
    }
    out["month_lord"] = month_lord(subject, when)
    out["years"] = m["years"]
    return out


def month_lord(subject, when: str | date | datetime) -> dict:
    """月限主星（本层自算，见模块 docstring 的口径说明）。

    做法：年界起算，12 个月各占一宫——出生月为第 1 宫（即年宫），此后每月推进一宫。
    返回月序、该月所在宫、星座与古典庙主。
    """
    from kerykeion.dignities.rulers import get_domicile_ruler

    from lib.engine import CUSP_KEYS

    birth = date.fromisoformat(str(subject.iso_formatted_local_datetime)[:10])
    w = date.fromisoformat(_iso(when))
    months = (w.year - birth.year) * 12 + (w.month - birth.month)
    if (w.day, 0) < (birth.day, 0):      # 未过本月生日 → 仍算上一月
        months -= 1
    months = max(0, months)
    year_house = (_age_at(str(subject.iso_formatted_local_datetime), when) % 12) + 1
    house = ((year_house - 1) + months) % 12 + 1
    sign = str(getattr(subject, CUSP_KEYS[house - 1]).sign)
    lord = get_domicile_ruler(sign)
    return {
        "month_index": months % 12 + 1,
        "house": house,
        "sign_cn": SIGN_CN.get(sign, sign),
        "lord": lord,
        "lord_cn": cn(lord),
        "note": "月限起算口径见 lib/timing.py docstring（生日为年界）",
    }


def firdaria(subject, when: str | date | datetime) -> dict:
    """法达：当期主周期与子周期。"""
    from kerykeion.firdaria import FirdariaFactory

    m = FirdariaFactory.from_subject(subject, target_date=_iso(when)).model_dump()
    target = datetime.fromisoformat(_iso(when))
    major = sub = None
    for p in m["periods"]:
        if p["start"][:10] <= _iso(when) < p["end"][:10]:
            major = p
            for sp in p["sub_periods"]:
                if sp["start"][:10] <= _iso(when) < sp["end"][:10]:
                    sub = sp
                    break
            break
    out = {"is_diurnal": m["is_diurnal"], "date": _iso(when), "target": target.date().isoformat()}
    if major:
        out |= {"major_lord": major["lord"], "major_cn": cn(major["lord"]),
                "major_years": major["years"],
                "major_start": major["start"][:10], "major_end": major["end"][:10]}
    if sub:
        out |= {"sub_lord": sub["lord"], "sub_cn": cn(sub["lord"]),
                "sub_start": sub["start"][:10], "sub_end": sub["end"][:10]}
    return out


def solar_arc(subject, year: int, *, orb: float = 1.0) -> dict:
    """太阳弧：该年 1 月 1 日的弧值与「方向点 → 本命点」接触。

    口径：引擎用**真实太阳弧**；ord 默认 1°（古典常用的紧容许度）。
    """
    from kerykeion.secondary_progressions import SolarArcFactory

    m = SolarArcFactory.compute(subject, target_year=year, aspect_orb=orb)
    d = m.model_dump()
    contacts = []
    for a in d.get("directed_to_natal_aspects", []):
        contacts.append({
            "directed": a["directed_point"], "directed_cn": cn(a["directed_point"]),
            "natal": a["natal_point"], "natal_cn": cn(a["natal_point"]),
            "aspect": a["aspect"], "aspect_cn": ASPECT_CN.get(a["aspect"], a["aspect"]),
            "orb": round(float(a["orb"]), 4),
        })
    contacts.sort(key=lambda x: x["orb"])
    return {"year": year, "arc": round(float(d["solar_arc"]), 4),
            "arc_per_year": round(float(d["solar_arc"]) / max(1, year - _birth_year(subject)), 4),
            "orb_limit": orb, "contacts": contacts, "method": "真实太阳弧"}


def _birth_year(subject) -> int:
    return int(str(subject.iso_formatted_local_datetime)[:4])


def zodiacal_releasing(subject, when: str | date | datetime, *, lot: str = "fortune",
                       levels: int = 2) -> dict:
    """黄道释放（ZR）：当期段落链（引擎实现，含 loosing of the bond 标记）。"""
    from kerykeion.zodiacal_releasing import ZodiacalReleasingFactory

    m = ZodiacalReleasingFactory.from_subject(
        subject, lot=lot, levels=levels, target_date=_iso(when)).model_dump()
    return {"lot": lot, "lot_sign_cn": SIGN_CN.get(m["lot_sign"], m["lot_sign"]),
            "lot_degree": round(float(m["lot_degree"]), 4),
            "periods": m["periods"], "levels": levels}


def primary_directions(subject, *, max_years: int = 80, start_year: int | None = None,
                       end_year: int | None = None) -> list[dict]:
    """主限：按「出生后第几年」筛出区间内的方向（引擎 rate_key='ptolemy'）。"""
    from kerykeion.primary_directions import PrimaryDirectionsFactory

    rows = []
    for d in PrimaryDirectionsFactory.compute(subject, max_years=max_years):
        x = d.model_dump() if hasattr(d, "model_dump") else d
        yrs = float(x["direction_years"])
        if start_year is not None and yrs < start_year:
            continue
        if end_year is not None and yrs > end_year:
            continue
        rows.append({
            "promissor": x["promissor"], "promissor_cn": cn(x["promissor"]),
            "significator": x["significator"], "significator_cn": cn(x["significator"]),
            "aspect": x["aspect"], "aspect_cn": ASPECT_CN.get(x["aspect"], x["aspect"]),
            "arc": round(float(x["arc"]), 4),
            "years_after_birth": round(yrs, 2),
            "is_converse": bool(x.get("is_converse")),
            "rate_key": x.get("rate_key"),
        })
    rows.sort(key=lambda r: r["years_after_birth"])
    return rows


def timing_nodes(subject, start_year: int, end_year: int, *, sa_orb: float = 1.0,
                 include_primary_directions: bool = True) -> dict:
    """汇总一个年份区间的应期节点（报告与解读都从这里取）。

    - 主星限：每年一行（年主星）
    - 法达：区间内出现的主/子周期切换点
    - 太阳弧：每年 1 月 1 日的方向接触（同一对点只留 orb 最小的一次）
    - 主限：区间内「出生后第 N 年」的方向（rate_key 会一并带出，口径不隐藏）
    """
    birth_year = _birth_year(subject)
    pro = []
    for y in range(start_year, end_year + 1):
        p = profection(subject, f"{y}-06-01")
        pro.append({k: p[k] for k in ("age", "house", "sign_cn", "lord_cn",
                                      "year_start", "year_end", "month_lord")})
    fd = []
    seen_fd = set()
    for y in range(start_year, end_year + 1):
        f = firdaria(subject, f"{y}-06-01")
        key = (f.get("major_lord"), f.get("sub_lord"))
        if key not in seen_fd:
            seen_fd.add(key)
            fd.append({"year": y, **{k: f[k] for k in f if k not in ("target",)}})
    sa = {}
    for y in range(start_year, end_year + 1):
        for c in solar_arc(subject, y, orb=sa_orb)["contacts"]:
            key = (c["directed"], c["natal"], c["aspect"])
            if key not in sa or c["orb"] < sa[key]["orb"]:
                sa[key] = {**c, "year": y}
    arcs = {y: solar_arc(subject, y, orb=sa_orb)["arc"] for y in range(start_year, end_year + 1)}
    out = {
        "start_year": start_year, "end_year": end_year,
        "birth_year": birth_year,
        "profection": pro,
        "firdaria": fd,
        "solar_arc": sorted(sa.values(), key=lambda x: (x["year"], x["orb"])),
        "solar_arc_by_year": arcs,
    }
    if include_primary_directions:
        out["primary_directions"] = primary_directions(
            subject,
            start_year=max(0, start_year - birth_year - 1),
            end_year=end_year - birth_year + 1)
    return out
