"""应期技法层（v1.2.0）：主星限 / 法达 / 太阳弧 / 黄道释放 / 主限。

这一层把「哪一年、哪一月、哪一天该发生什么」的候选时点算出来。它**不解释含义**——
含义按 `references/07–09` 的规则写，时点按这里的口径算。

口径（写死；与引擎实测一致，依据见桌面《引擎能力探查.md》§4.5）：

- **主星限（profection）**：年界 = 生日；从上升所在星座起算整宫；`(age mod 12) + 1` 宫；
  主星取该宫头星座的**古典庙主**。引擎 `ProfectionsFactory` 即此口径（实测 28 岁 →
  第 5 宫处女 → 水星）。
- **月限（月主星）**：引擎只给年级，本层自算。口径（R4 调研定案，双源一致）：
  整宫推进、**生日 = 起点**（第 1 个月与年宫同宫）、每月长 = **年 ÷ 12 等分**（不是太阴月，
  也不是日历月）。起算点「起点派」为现代主流（Augurine 明确 "first month (birthday through
  one month later)"；Moira 源码 `month_index=0` = 年宫）；「中点派」为异说，保留为异说。
  ⚠ 古典一手（Valens「月光距离」法）**未取得原文**，本层不实现。
- **法达（firdaria）**：引擎 `FirdariaFactory`。日生盘顺序 太阳10→金星8→水星13→月亮9→
  土星11→木星12→火星7→北交3→南交2（一轮 75 年）。
  **本 skill 采用阿布·马谢尔版**（交点排在七星之后 = 70–75 岁），与引擎一致；
  Bonatti 变体（夜生盘把交点插在火星之后）**不采用**，只在文档里注明存在这一分歧。
  **交点段不分子周期**（阿布·马谢尔：交点无庙宫，不参与行星轮值）——引擎实测交点段
  `sub_periods` 为空，与本口径一致。
- **太阳弧（solar arc）**：引擎 `SolarArcFactory`。**实测用的是「真实太阳弧」**
  （弧值/年龄 ≈ 1.005–1.009；10 岁 10.0658°、40 岁 40.2646°），**不是** 1°/年、
  **也不是** Naibod（0.98564733°/年）——报告与文档里必须声明用的是哪一套。
  度量空间是**黄经**；传统主限另有**赤经（RA）**度量（Makransky），那是另一套口径。
  引擎已给出 `directed_to_natal_aspects`（方向点 ↔ 本命点，含 orb）。
- **黄道释放（ZR）**：引擎 `ZodiacalReleasingFactory`，默认福点、2 层。
- **主限（primary directions）**：引擎 `PrimaryDirectionsFactory`，`rate_key='ptolemy'`
  （实测 80 年 260 条、<0.1 s）。本版是否进报告见 CHANGELOG；**不许写「本工具不支持」**。
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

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


#: 星座顺序（整宫推进用）
SIGN_ORDER = ("Ari", "Tau", "Gem", "Can", "Leo", "Vir",
              "Lib", "Sco", "Sag", "Cap", "Aqu", "Pis")


def profection(subject, when: str | date | datetime, *, years_before: int = 0,
               years_after: int = 0) -> dict:
    """主星限：**整宫推进**（上升所在星座 + age 星座），返回当期年主星。

    ⚠ 为什么不用引擎 `ProfectionsFactory` 的 `sign`：它取的是**该宫宫头的星座**（Placidus
    宫头）。在**有劫夺的盘**上，宫头星座 ≠ 整宫星座，于是年宫星座与年主星都会偏
    （终审实测：10 张随机盘 4 张不一致，且年主星跟着错）。古典主星限是**整宫**口径：
    年宫 = 上升星座顺推 `age mod 12` 个星座。本函数自己按整宫算，并把引擎的宫头口径
    放进 `engine_cusp_sign` 供对照与披露（不一致时 `cusp_differs=True`）。
    引擎仍用于取 `age` 与年界（生日周年）——那部分与宫位制无关。
    """
    from kerykeion.dignities.rulers import get_domicile_ruler
    from kerykeion.profections import ProfectionsFactory

    m = ProfectionsFactory.from_subject(
        subject, target_date=_iso(when),
        years_before=years_before, years_after=years_after).model_dump()
    cur = m["current"]
    age = int(cur["age"])

    asc_sign = str(getattr(subject, "first_house", None).sign)
    idx = SIGN_ORDER.index(asc_sign) if asc_sign in SIGN_ORDER else 0
    whole_sign = SIGN_ORDER[(idx + age) % 12]
    lord = get_domicile_ruler(whole_sign)

    out = {
        "date": _iso(when),
        "age": age,
        "house": (age % 12) + 1,          # 整宫宫号（年宫）
        "sign_cn": SIGN_CN.get(whole_sign, whole_sign),
        "sign": whole_sign,
        "lord": lord,
        "lord_cn": cn(lord),
        "year_start": cur["year_start"][:10],
        "year_end": cur["year_end"][:10],
        "method": "whole_sign",
        "asc_sign_cn": SIGN_CN.get(asc_sign, asc_sign),
        # 引擎（Placidus 宫头）口径，供披露：两者在劫夺盘上会不同
        "engine_cusp_sign": cur["sign"],
        "engine_cusp_sign_cn": SIGN_CN.get(cur["sign"], cur["sign"]),
        "engine_cusp_lord_cn": cn(cur["lord"]),
        "cusp_differs": cur["sign"] != whole_sign,
    }
    out["month_lord"] = month_lord(subject, when)
    out["years"] = m["years"]
    return out


def month_lord(subject, when: str | date | datetime, *,
               policy: str = "equal_twelfths") -> dict:
    """月限主星（本层自算；引擎只有年级）。

    口径（R4 调研定案）：
    - 整宫推进：从**年宫**起，每月推 1 宫。
    - **生日 = 起点**：生日当天到「一个月后」为第 1 个月，与年宫同宫。
    - 每月长 = **年 ÷ 12 等分**（`policy="equal_twelfths"`，默认，调研双源一致）；
      另留 `policy="calendar_month"` 作为对照（按日历月，规则不同，不推荐）。
    """
    from kerykeion.dignities.rulers import get_domicile_ruler

    birth = date.fromisoformat(str(subject.iso_formatted_local_datetime)[:10])
    w = date.fromisoformat(_iso(when))

    def _anniversary(year: int) -> date:
        try:
            return birth.replace(year=year)
        except ValueError:                      # 2/29 出生者在平年
            return date(year, 3, 1)

    if policy == "calendar_month":
        months = (w.year - birth.year) * 12 + (w.month - birth.month)
        if w.day < birth.day:
            months -= 1
        month_index = max(0, months) % 12
        policy_note = "日历月推进（对照口径，不推荐）"
    else:
        anniv = _anniversary(w.year)
        if w < anniv:
            anniv = _anniversary(w.year - 1)
        year_days = (_anniversary(anniv.year + 1) - anniv).days
        offset = (w - anniv).days
        month_index = min(11, int(offset / (year_days / 12.0)))
        policy_note = "年 ÷ 12 等分，生日为起点（R4 调研定案）"

    age = _age_at(str(subject.iso_formatted_local_datetime), when)
    year_house = (age % 12) + 1
    house = ((year_house - 1) + month_index) % 12 + 1
    # 整宫口径：月宫 = 上升星座顺推 (age + month_index) 个星座（不取 Placidus 宫头星座）
    asc_sign = str(getattr(subject, "first_house", None).sign)
    idx = SIGN_ORDER.index(asc_sign) if asc_sign in SIGN_ORDER else 0
    month_sign = SIGN_ORDER[(idx + age + month_index) % 12]
    lord = get_domicile_ruler(month_sign)
    return {
        "month_index": month_index + 1,          # 对外用 1 起（第 1 个月 = 年宫）
        "month_index0": month_index,             # 与调研/Moira 的 0 起对齐，便于对表
        "house": house,
        "sign": month_sign,
        "sign_cn": SIGN_CN.get(month_sign, month_sign),
        "lord": lord,
        "lord_cn": cn(lord),
        "policy": policy,
        "method": "whole_sign",
        "note": policy_note,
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
            "orb_limit": orb, "contacts": contacts,
            "method": "真实太阳弧", "method_key": SOLAR_ARC_METHOD,
            "measured_space": "黄经"}


def _birth_year(subject) -> int:
    return int(str(subject.iso_formatted_local_datetime)[:4])


def _birth_date(subject) -> date:
    """出生当地日期（主限落日期用）。"""
    return datetime.fromisoformat(str(subject.iso_formatted_local_datetime)).date()


#: Naibod 率：太阳日均运动（360/365.2422）。数值与出处见 R4 调研（Moira 源码 / Makransky）。
#: 本 skill **不用**它算太阳弧，只作对照与校验。
NAIBOD_PER_YEAR = 0.98564733

#: 本 skill 采用的太阳弧口径：真实太阳弧，度量空间 = 黄经。
#: （传统主限另有赤经 RA 度量；1°/年 与 Naibod 是另两种算法，我们不用。）
SOLAR_ARC_METHOD = "true_solar_arc_longitude"

#: 法达交点段版本：本 skill 采用阿布·马谢尔版（交点排在七星之后 = 70–75 岁），与引擎一致。
#: Bonatti 变体（夜生盘交点插在火星后）不采用，只在文档里注明分歧。
FIRDARIA_NODE_POLICY = "abu_mashar"


def solar_arc_variants(subject, year: int) -> dict:
    """三种太阳弧算法并列，用于**校验**引擎并说明口径。

    - `engine`：引擎给的弧值（应为真实太阳弧）
    - `true_from_progressed_sun`：本层独立复算 = 次限太阳黄经 − 本命太阳黄经
      （次限 = 一天折一年；取与引擎相同的目标时刻，两者应一致——一致即证明引擎确实
      用的是真实太阳弧，而不是我们采信它的自述）
    - `one_degree_per_year` / `naibod`：另两种算法，**本 skill 不采用**，仅作对照
    """
    from kerykeion.secondary_progressions import SecondaryProgressionFactory

    target = f"{year}-01-01T00:00:00Z"
    engine_arc = solar_arc(subject, year)["arc"]
    prog = SecondaryProgressionFactory.compute(subject, target_iso_utc_datetime=target)
    true_arc = float(prog.sun.abs_pos) - float(subject.sun.abs_pos)
    age = _age_at(str(subject.iso_formatted_local_datetime), f"{year}-01-01")
    return {
        "year": year,
        "age": age,
        "engine": engine_arc,
        "true_from_progressed_sun": round(true_arc, 4),
        "one_degree_per_year": round(float(age), 4),
        "naibod": round(NAIBOD_PER_YEAR * age, 4),
        "engine_matches_true": abs(engine_arc - true_arc) < 0.01,
        "method": SOLAR_ARC_METHOD,
        "measured_space": "黄经",
    }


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
        # v1.6.0（F-18c）：主限必须给出**日历日期**。v1.5.0 只给「出生后 69.37 年」，
        # 要落到日期得自己加生日——审计实测 05 里主限只列 6/14 条且全无日期。
        _bd = _birth_date(subject)
        _rule = "生日 + N×365.2422 天（主限年＝回归年；N 由引擎 direction_years 给出）"
        rows.append({
            "promissor": x["promissor"], "promissor_cn": cn(x["promissor"]),
            "significator": x["significator"], "significator_cn": cn(x["significator"]),
            "aspect": x["aspect"], "aspect_cn": ASPECT_CN.get(x["aspect"], x["aspect"]),
            "arc": round(float(x["arc"]), 4),
            "years_after_birth": round(yrs, 2),
            "date": (_bd + timedelta(days=yrs * 365.2422)).isoformat(),
            "date_rule": _rule,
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
    # v1.6.0（F-18d）：**区间尾部要覆盖到年底**。v1.5.0 只按 `range(start_year, end_year+1)`
    # 取「该年 6 月所在的主星限」，于是 2028-10-01→2028-12-31 那一段**没有主星限行**
    # （2028 年 10 月起才轮到的那一年被漏掉）。这里多算一年，只留下在区间内开始的。
    for y in range(start_year, end_year + 2):
        p = profection(subject, f"{y}-06-01")
        if int(p["year_start"][:4]) > end_year:
            continue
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
