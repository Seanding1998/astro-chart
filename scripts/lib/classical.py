"""古典技法判据层（v1.12.0）：Sect / 生命主 / 围攻 / 传光收光 / 东西方与速度 / 月亮空亡 / 气质。

与 `lib/dignity.py` 的分工：

- `lib/dignity.py` 负责**宫主星、本质尊贵、偶然状态、接纳互容**（v1.2.0 起就在）；
- 本模块负责 `references/11`–`14` 判据文档里此前**只有判据、没有字段**的那几项：
  得宗派/失宗派、Almuten Figuris 与生命主、围攻、光的传递与收集、
  东方/西方与速度快慢、月亮空亡、气质与体液。

口径（写死；改动必须同步 `docs/maintenance.md` 的同步矩阵与对应 references 篇）：

- **数值一律取自引擎**：行星位置/速度/相位/昼夜来自 `AstrologicalSubject`，
  出生前朔望与五生命点计分来自 `kerykeion.dominants`，
  月亮空亡来自 `kerykeion.void_of_course_moon`。本模块**只做判定与中文标注**，
  不重算任何天体位置（与本库「不碰数值算法」的约定一致）。
- **判定表全部来自 references/11–14**，不另立门户；各家不一的项在字段里带 `variant` 说明，
  报告里必须把所采口径印出来。
- **古典七曜之外不判**：天海冥与凯龙不参与 sect、围攻、传光、生命主、气质取点。
- 三条纪律（`references/00` §7）：**戒「12 字母表」**（本模块不把宫位当星座用）、
  **condition beats contact**（行星自身状态先于与谁成相）、
  **Rule of 3**（本模块只出证据，不下单条结论）。
"""
from __future__ import annotations

from datetime import timezone

from lib import dignity
from lib.report import ASPECT_CN, POINT_CN, SIGN_CN

CLASSICAL_PLANETS = dignity.CLASSICAL_PLANETS
MALEFICS = dignity.MALEFICS
BENEFICS = dignity.BENEFICS

# ── 口径常量（改这里要同步 references 与 docs/maintenance.md）──────────────

#: 黄道十二星座的**极性**：阳性星座＝白羊起的奇数位（火/风），阴性＝偶数位（土/水）。
POSITIVE_SIGNS = frozenset(("Ari", "Gem", "Leo", "Lib", "Sag", "Aqu"))

#: 行星的**派系归属**（§ references/11 §2）：日派行星、夜派行星、水星无固定派系。
DIURNAL_PLANETS = ("Sun", "Jupiter", "Saturn")
NOCTURNAL_PLANETS = ("Moon", "Venus", "Mars")
NEUTRAL_PLANETS = ("Mercury",)

#: 入派/出派（references/11 §1–2）：入派的吉星「更吉」，入派的凶星「不那么凶」。
SECT_MEMBERSHIP = {
    "day": {"in": ("Sun", "Jupiter", "Mars"), "out": ("Moon", "Venus", "Saturn")},
    "night": {"in": ("Moon", "Venus", "Saturn"), "out": ("Sun", "Jupiter", "Mars")},
}
SECT_BENEFIC = {"day": "Jupiter", "night": "Venus"}
SECT_MALEFIC = {"day": "Mars", "night": "Saturn"}
SECT_LIGHT = {"day": "Sun", "night": "Moon"}

#: 地平线上/下：7–12 宫在地平线上（自下降点经天顶到上升点），1–6 宫在下。
ABOVE_HORIZON_HOUSES = (7, 8, 9, 10, 11, 12)

#: 围攻判据（references/13 §1）：夹持夹角约 7° 以内为强判；吉星救应同样按 7° 射线计。
BESIEGE_ORB_DEG = 7.0

#: 速度快慢（references/07 §偶然尊贵 / Lilly 表）：Lilly 的偶然尊贵里「快 +2 / 慢 −2」。
LILLY_SPEED_POINTS = {"fast": 2.0, "slow": -2.0, "average": 0.0}
#: 「留」（stationary）在 Lilly 原表里**不单列**；「几乎不动」的净效果约等于「慢」，本库按 −2 计。
#: 留转逆时逆行那一栏会另计 −2（见 `lib/verdicts.py::_strength`），所以这里给 0，避免重复扣分。
LILLY_STATIONARY_POINTS = {"stationary": -2.0, "stationary_direct": -2.0,
                           "stationary_retrograde": 0.0}
#: 各天体**平均日行**（度/日）——只作说明与核对：本库的「快/慢」仍由引擎
#: `kerykeion.motion.classify_motion_state(天体名, 速度)` 按**该天体自身**的平均速度判，
#: 不用这张表去判定（两者口径一致，这张表让人能复核引擎的结论）。
MEAN_DAILY_MOTION = {"Sun": 0.9856, "Moon": 13.1767, "Mercury": 0.9856,
                     "Venus": 0.9856, "Mars": 0.5242, "Jupiter": 0.0831,
                     "Saturn": 0.0336}

#: 四质 → 四体液（references/14 §1）。
SIGN_QUALITIES = {
    "Ari": ("热", "干"), "Leo": ("热", "干"), "Sag": ("热", "干"),
    "Gem": ("热", "湿"), "Lib": ("热", "湿"), "Aqu": ("热", "湿"),
    "Tau": ("冷", "干"), "Vir": ("冷", "干"), "Cap": ("冷", "干"),
    "Can": ("冷", "湿"), "Sco": ("冷", "湿"), "Pis": ("冷", "湿"),
}
HUMOR_BY_QUALITY = {
    ("热", "湿"): "血液质（sanguine）",
    ("热", "干"): "胆汁质（choleric）",
    ("冷", "湿"): "黏液质（phlegmatic）",
    ("冷", "干"): "黑胆汁质（melancholic）",
}
#: 上升前 15°：古典口径下「按上升星座定气质」最明确的一段（references/14 §2）。
ASC_EARLY_DEG = 15.0

#: 生命主的第二个口径（references/12 §4 Renaissance 行：Lilly 的替代算法）——
#: 在上升 / 天顶 / 太阳 / 月亮 / 福点五点上**本质尊贵最多**的行星。
LILLY_LORD_POINTS = ("Ascendant", "Medium_Coeli", "Sun", "Moon", "Pars_Fortunae")


# ── 取值助手（一律走绝对黄经）─────────────────────────────────────────

def _point(subject, name: str):
    if name == "Ascendant":
        return getattr(subject, "ascendant", None)
    if name == "Medium_Coeli":
        return getattr(subject, "medium_coeli", None)
    if name == "Pars_Fortunae":
        return getattr(subject, "pars_fortunae", None)
    field = dignity.FIELD_OF.get(name)
    return getattr(subject, field, None) if field else None


def _lon(point) -> float:
    """绝对黄经（0–360）——跨点几何一律用它（见 `dignity._abs_lon` 的历史 bug 说明）。"""
    return float(getattr(point, "abs_pos", 0.0))


def _sign(point) -> str:
    return str(getattr(point, "sign", ""))


def _pos(point) -> float:
    return float(getattr(point, "position", 0.0))


def _house(point) -> int | None:
    return dignity._house_number(point)


def _sep(a: float, b: float) -> float:
    d = abs((a - b) % 360.0)
    return min(d, 360.0 - d)


#: 本命相位表缓存（含入相/出相方向）：`(盘名, 本地时间) -> [行]`。
_ASPECT_ROWS_CACHE: dict[tuple, list[dict]] = {}


def aspect_rows(subject) -> list[dict]:
    """引擎的本命相位表，**带 `movement`（入相/出相）**。

    `dignity.natal_aspects()` 只给 `(相位, 误差)`，做传光/收光判定不够——那两个技法
    以**入相位**为前提（references/13 §2），所以这里单独取一份带方向的表，
    仍以引擎为准（与报告印的那张表同源）。
    """
    key = (str(getattr(subject, "name", "")),
           str(getattr(subject, "iso_formatted_local_datetime", "")))
    cached = _ASPECT_ROWS_CACHE.get(key)
    if cached is None:
        from kerykeion import ChartDataFactory

        data = ChartDataFactory.create_natal_chart_data(subject)
        cached = [{
            "p1": str(a.p1_name), "p2": str(a.p2_name),
            "aspect": str(a.aspect), "orb": round(float(a.orbit), 4),
            "movement": str(getattr(a, "aspect_movement", "") or ""),
        } for a in data.aspects]
        _ASPECT_ROWS_CACHE[key] = cached
    return cached


def aspect_map(subject) -> dict[frozenset, dict]:
    out: dict[frozenset, dict] = {}
    for r in aspect_rows(subject):
        out.setdefault(frozenset({r["p1"], r["p2"]}), r)
    return out


#: 整宫相位表的缓存：`(盘名, 本地时间) -> {frozenset({p1, p2}) -> 行}`。
_SIGN_ASPECT_MAP_CACHE: dict[tuple, dict] = {}


def sign_aspect_map(subject, frame) -> dict[frozenset, dict]:
    """**整宫相位表**：只覆盖古典七曜，只按星座关系判（`lib/frames.py`）。

    为什么单独一张表而不是复用引擎那张：希腊化的相位定义**不看度数**——
    同落一座即「合」、星座相隔 3/9 即「刑」，哪怕实际相距 82° 也算。
    实测三张盘：古典七曜两两之间，整宫有成相而引擎报「无相位」的分别有
    **9 / 12 / 8** 条（如郑州太阳×土星同落摩羯、相距 11.9°，引擎因超 orb 判无相位）。

    入相/出相由两天体的黄经速度差自算（引擎的方向字段只覆盖它认得出来的 orb 相位）。
    """
    key = (str(getattr(subject, "name", "")),
           str(getattr(subject, "iso_formatted_local_datetime", "")),
           str(getattr(frame, "tradition", "")))
    cached = _SIGN_ASPECT_MAP_CACHE.get(key)
    if cached is not None:
        return cached
    out: dict[frozenset, dict] = {}
    for i, a in enumerate(CLASSICAL_PLANETS):
        pa = _point(subject, a)
        if pa is None:
            continue
        for b in CLASSICAL_PLANETS[i + 1:]:
            pb = _point(subject, b)
            if pb is None:
                continue
            hit = frame.sign_aspect_between(pa, pb)
            if not hit:
                continue
            out[frozenset({a, b})] = {
                "p1": a, "p2": b,
                "aspect": hit["aspect"], "orb": hit["deviation"],
                "movement": hit["movement"],
                "separation": hit["separation"],
                "figure": hit["figure"],
                "system": "sign",
            }
    _SIGN_ASPECT_MAP_CACHE[key] = out
    return out


def aspect_source(subject, frame) -> tuple[dict[frozenset, dict], bool]:
    """取「本次该用哪张相位表」：返回 (相位表, 是否整宫口径)。

    - modern（只出现代盘时）→ 引擎本命相位表（带 `movement`）；
    - classical / dual（dual 是**默认**）→ **整宫相位表**（只按星座关系，只算七曜）。
    """
    if frame.primary_is_whole_sign():
        return sign_aspect_map(subject, frame), True
    return aspect_map(subject), False


def _aspect_cn(aspect: str) -> str:
    return ASPECT_CN.get(aspect, aspect)


# ── ① Sect：昼夜与得宗派 ────────────────────────────────────────────

def sign_polarity(sign: str) -> str:
    """星座极性：阳性（火/风，白羊起的奇数位）/ 阴性（土/水）。"""
    if not sign:
        return "未知"
    return "阳性" if sign in POSITIVE_SIGNS else "阴性"


def _planet_sect(name: str) -> str:
    if name in DIURNAL_PLANETS:
        return "日派"
    if name in NOCTURNAL_PLANETS:
        return "夜派"
    return "无固定派系"


def sect_state(subject, frame=None) -> dict:
    """得宗派 / 失宗派（references/11 §3 的三层判据）。

    - 第①层是**盘级**：太阳在地平线上＝日盘，之下＝夜盘（`is_diurnal`）。
    - 第②层是**星座极性**：日派行星落阳性星座、夜派行星落阴性星座。
    - 第③层是**半球**：行星与太阳同在地平线上或之下。
    - 三层全中＝**hayz**（最强入派状态）。

    **第③层按几何判**（`frames.Frame.above_horizon`：黄经落在 DSC→ASC 弧内），
    **不按宫号判**。原先的实现写成「宫号 ∈ 7–12」，那只在**象限制**成立：
    实测 240 张盘（5 地 × 48 个时刻），Placidus 下与几何事实矛盾 0 处，
    整宫制下矛盾 **140** 处——hayz 会被错误授予/剥夺，且不留痕。

    另外按 §1–2 给出「入派/出派」（吉星与凶星的权能调整）：
    日盘木星入派、火星入派；夜盘金星入派、土星入派；水星无固定派系（随东西方）。
    """
    from lib import frames as _fr

    fr = frame or _fr.resolve(subject)
    is_day = bool(getattr(subject, "is_diurnal", False))
    sect_key = "day" if is_day else "night"
    members = SECT_MEMBERSHIP[sect_key]
    rows = []
    for name in CLASSICAL_PLANETS:
        p = _point(subject, name)
        if p is None:
            continue
        sign = _sign(p)
        polarity = sign_polarity(sign)
        if name in DIURNAL_PLANETS:
            planet_diurnal: bool | None = True
        elif name in NOCTURNAL_PLANETS:
            planet_diurnal = False
        else:
            planet_diurnal = None                     # 水星：无固定派系
        want = None if planet_diurnal is None else ("阳性" if planet_diurnal else "阴性")
        polarity_ok = None if want is None else (polarity == want)
        h = fr.house_of_point(p)
        above = fr.above_horizon(_lon(p))
        if above is None:
            # 没有上升点（出生时间不可用）→ 退回宫号口径，并如实标未知
            above = None if h is None else (h in ABOVE_HORIZON_HOUSES)
        # ① 盘级落到行星上：行星自身的派系要与盘同派（日派行星在日盘）。
        #    ⚠ 不能写成「所有行星都满足①」——那会让**夜盘的月亮在日盘拿 hayz**，
        #    与古典定义正好相反（hayz 的要件之一就是行星与盘同派）。
        sect_matches = None if planet_diurnal is None else (planet_diurnal == is_day)
        # ③ 半球：日派行星宜在地平线上、夜派行星宜在地平线下（＝各自派系的半球）。
        hemisphere_ok = (None if (planet_diurnal is None or above is None)
                         else (above == planet_diurnal))
        # 水星无固定派系：极性一层对它不适用，hayz 按东出/西入另判，
        # 所以这里给 None 而不是 False —— 写成 False 会把「不适用」说成「不合格」。
        hayz = None if planet_diurnal is None else bool(
            sect_matches and polarity_ok and hemisphere_ok)
        if name in members["in"]:
            in_sect = True
        elif name in members["out"]:
            in_sect = False
        else:
            in_sect = None
        rows.append({
            "planet": name,
            "planet_cn": POINT_CN.get(name, name),
            "sign_cn": SIGN_CN.get(sign, sign),
            "house": h,
            "planet_sect": _planet_sect(name),
            "sign_polarity": polarity,
            "polarity_ok": polarity_ok,
            "sect_matches_chart": sect_matches,
            "hemisphere": ("地平线上" if above else "地平线下") if above is not None else "未知",
            "hemisphere_ok": hemisphere_ok,
            "hayz": hayz,
            "hayz_note": ("水星无固定派系，hayz 按东出/西入另判（references/11 §2）"
                          if hayz is None else ""),
            "in_sect": in_sect,
            "in_sect_cn": ("入派" if in_sect else "出派") if in_sect is not None else "无固定派系",
        })
    out_of_sect = [r for r in rows if r["in_sect"] is False]
    out = {
        "sect": "日盘" if is_day else "夜盘",
        "sect_en": sect_key,
        "sect_light": SECT_LIGHT[sect_key],
        "sect_light_cn": POINT_CN.get(SECT_LIGHT[sect_key], ""),
        "in_sect_benefic_cn": POINT_CN.get(SECT_BENEFIC[sect_key], ""),
        "in_sect_malefic_cn": POINT_CN.get(SECT_MALEFIC[sect_key], ""),
        "planets": rows,
        "hayz": [r["planet"] for r in rows if r["hayz"] is True],
        "hayz_cn": [r["planet_cn"] for r in rows if r["hayz"] is True],
        "out_of_sect": [r["planet"] for r in out_of_sect],
        "out_of_sect_cn": [r["planet_cn"] for r in out_of_sect],
    }
    if fr.primary_is_whole_sign():
        # 只在古典坐标系下加字段：**默认（modern）路径的 chart-data.json 必须逐字节不变**
        # ——它被 `tests/baseline.json` 的 sha256 钉死（输出中立性）。
        out["hemisphere_method"] = "geometry_dsc_to_asc_arc"
        out["hemisphere_method_cn"] = (
            "按几何判：黄经落在「下降点→沿黄道顺行→上升点」弧上＝地平线上"
            "（不按宫号；宫号判只在象限制等价）")
        out["house_coordinate_cn"] = house_coordinate_cn(fr, subject)
    return out


def house_coordinate_cn(frame, subject) -> str:
    """本次古典层用的是哪套宫位坐标（写进机读字段与报告声明）。"""
    if frame.primary_is_whole_sign():
        return "整宫制（上升星座起算，与引擎宫位制无关）"
    return f"引擎宫位制（{getattr(subject, 'houses_system_name', '—')}）"


# ── ② Almuten Figuris / 生命主 ──────────────────────────────────────

_PLACE_CN = {
    "Sun": "太阳", "Moon": "月亮", "Ascendant": "上升", "Pars_Fortunae": "福点",
    "Syzygy": "出生前朔望",
}
_RULE_CN = {
    "Domicile": "庙", "Exaltation": "旺", "Triplicity": "三分性",
    "Term": "界", "Face": "面", "house placement": "宫位分", "day ruler": "日主",
}


def almuten(subject) -> dict:
    """Almuten Figuris＝五大生命点上**必然尊贵总分最高**的行星（references/12 §2–3）。

    计分与生命点全部由引擎给出（`kerykeion.dominants`，strategy=`almuten_figuris`）：
    庙 5 / 旺 4 / 三分性 3 / 界 2 / 面 1，在**太阳、月亮、上升、福点、出生前朔望**
    五个点上累加；取最高者。**只算必然尊贵**——宫位分与「日主 +7 / 时主 +6」是各家
    附加项，本库不并入总分（references/12 §3 已声明），单独列出供对照。

    并列时引擎按传统次序（土/木/火/日/金/水/月）破平，本函数会**如实标出并列**。
    """
    from kerykeion.dominants import DominantsFactory

    model = DominantsFactory.from_subject(
        subject, strategy="almuten_figuris", include_score_breakdown=True)
    dump = model.model_dump()
    scores = [{
        "planet": p["name"],
        "planet_cn": POINT_CN.get(p["name"], p["name"]),
        "score": float(p["score"]),
        "rank": int(p["rank"]),
        "is_dominant": bool(p.get("is_dominant")),
    } for p in dump["planets"]]
    winner = dump.get("dominant_planet")
    top = [s for s in scores if s["score"] == max(x["score"] for x in scores)]
    breakdown = []
    places = []
    for item in dump.get("score_breakdown") or []:
        detail = str(item.get("detail") or "")
        place = detail.split(" @")[0].strip() if " @" in detail else ""
        if place and place not in places:
            places.append(place)
        breakdown.append({
            "category": item.get("category"),
            "planet": item.get("target"),
            "planet_cn": POINT_CN.get(str(item.get("target")), str(item.get("target"))),
            "rule": item.get("rule"),
            "rule_cn": _RULE_CN.get(str(item.get("rule")), str(item.get("rule"))),
            "points": float(item.get("points") or 0.0),
            "place": place,
            "place_cn": _PLACE_CN.get(place, place),
            "detail": detail,
        })
    # 每个生命点上谁拿了哪些分（供报告列表）
    per_place: dict[str, list[dict]] = {}
    for b in breakdown:
        if b["category"] != "place":
            continue
        per_place.setdefault(b["place"], []).append(b)
    return {
        "winner": winner,
        "winner_cn": POINT_CN.get(str(winner), str(winner)),
        "scores": scores,
        "tie": len(top) > 1,
        "tie_planets_cn": [t["planet_cn"] for t in top] if len(top) > 1 else [],
        "places": places,
        "places_cn": [_PLACE_CN.get(x, x) for x in places],
        "per_place": {k: {"place_cn": _PLACE_CN.get(k, k), "items": v}
                      for k, v in per_place.items()},
        "breakdown": breakdown,
        "method": "五生命点必然尊贵累加（庙5/旺4/三分3/界2/面1）",
        "engine": "kerykeion.dominants（strategy=almuten_figuris）",
    }


def lord_of_geniture(subject) -> dict:
    """生命主的**第二个口径**：Lilly 的替代算法（references/12 §4）。

    在**上升 / 天顶 / 太阳 / 月亮 / 福点**五点上数本质尊贵，得分最多者为生命主；
    并列时按「更有力者」优先（角宫 → 顺行 → 与发光体成相）。
    这是**参考列**，与 Almuten Figuris 不同源，报告里必须分开写、并声明口径。
    """
    is_diurnal = bool(getattr(subject, "is_diurnal", False))
    tally: dict[str, float] = {n: 0.0 for n in CLASSICAL_PLANETS}
    per_point: list[dict] = []
    for place in LILLY_LORD_POINTS:
        p = _point(subject, place)
        if p is None:
            continue
        sign, pos = _sign(p), _pos(p)
        hits = []
        for name in CLASSICAL_PLANETS:
            levels = dignity.dignity_of(name, sign, pos, is_diurnal)
            if not levels:
                continue
            pts = sum(dignity.LEVEL_WEIGHT[x] for x in levels)
            tally[name] += pts
            hits.append({"planet": name, "planet_cn": POINT_CN.get(name, name),
                         "levels_cn": [dignity.LEVEL_CN[x] for x in levels], "points": pts})
        per_point.append({"place": place, "place_cn": _PLACE_CN.get(place, place),
                          "sign_cn": SIGN_CN.get(sign, sign), "hits": hits})
    best = max(tally.values()) if tally else 0.0
    leaders = sorted([n for n, v in tally.items() if v == best and v > 0])
    return {
        "leader": leaders[0] if len(leaders) == 1 else None,
        "leader_cn": POINT_CN.get(leaders[0], leaders[0]) if len(leaders) == 1 else "—",
        "tie": len(leaders) > 1,
        "tie_planets_cn": [POINT_CN.get(x, x) for x in leaders],
        "tally": [{"planet": n, "planet_cn": POINT_CN.get(n, n), "points": tally[n]}
                  for n in sorted(tally, key=lambda x: -tally[x])],
        "per_point": per_point,
        "method": "上升/天顶/太阳/月亮/福点五点必然尊贵最多者（Lilly 替代算法）",
    }


# ── ③ 围攻 besiegement ─────────────────────────────────────────────

def _how_connected(subject, amap, x: str, other: str, *,
                   sign_mode: bool = False) -> tuple[str | None, float]:
    """两颗星「在体或在光线」。

    - **modern（sign_mode=False）**：≤7° 算在体（同宫/合相），否则看引擎相位表有无相位。
    - **classical / dual（sign_mode=True）**：**同星座＝在体**（希腊化的「合」就是同座，
      不看度数），**成整宫相位＝在光线**。

    为什么古典模式不能沿用「≤7° 算在体」：它既不是希腊化的同座口径，也不是中世纪的
    moiety 口径，而是一个混合体。实测哈尔滨那张盘火星×木星同落处女、相距 12.9°：
    古典是「合」，而 ≤7° 判否、引擎相位表也判否 → 这条关系**整个丢失**。
    """
    px, po = _point(subject, x), _point(subject, other)
    if px is None or po is None:
        return None, 0.0
    sep = _sep(_lon(px), _lon(po))
    if sign_mode:
        if _sign(px) and _sign(px) == _sign(po):
            return "在体", sep
        if amap.get(frozenset({x, other})):
            return "在光线", sep
        return None, sep
    if sep <= BESIEGE_ORB_DEG:
        return "在体", sep
    row = amap.get(frozenset({x, other}))
    if row:
        return "在光线", sep
    return None, sep


def _flank_side(subject, x: str, other: str) -> str:
    """夹持者相对被围者的黄经方位：在**东侧**（黄经在前）/ 在**西侧**（黄经在后）。"""
    d = (_lon(_point(subject, other)) - _lon(_point(subject, x))) % 360.0
    return "东侧" if d < 180.0 else "西侧"


def besiegement(subject, frame=None) -> dict:
    """围攻（besiegement）：被**两颗凶星**从两侧夹住、且**没有吉星射线插入**（references/13 §1）。

    判据逐项核：

    1. 夹持者是**火星与土星两颗**（只被一颗凶星夹不算）；
    2. 夹持**在体或光线上**（reference 口径随流派，见 `_how_connected`）；
    3. 两颗凶星分列被围者**两侧**（黄经一前一后）；
    4. **无吉星救应**（木星/金星的射线插入 → 降为「受困但可解」）；
    5. sect 缓和：被围者或夹持凶星之一**入派**时伤害减轻。

    反向：被**两颗吉星**夹住＝**援助**（muawana），单独列出。

    口径（本次任务）：**相位表**与**在体判据**都由 `frame` 决定——
    modern＝引擎 orb 表 + ≤7° 在体；classical/dual＝整宫相位表 + 同座在体。
    """
    from lib import frames as _fr

    fr = frame or _fr.resolve(subject)
    amap, sign_mode = aspect_source(subject, fr)
    besieged, aided = [], []
    for name in CLASSICAL_PLANETS:
        if name in MALEFICS:
            continue
        p = _point(subject, name)
        if p is None:
            continue
        flank = []
        for m in MALEFICS:
            how, sep = _how_connected(subject, amap, name, m, sign_mode=sign_mode)
            if how:
                flank.append({"planet": m, "planet_cn": POINT_CN.get(m, m),
                              "side": _flank_side(subject, name, m), "how": how,
                              "sep": round(sep, 4)})
        benefic_flank = []
        for b in BENEFICS:
            if b == name:                  # 自己不算「吉星救应」（否则木星/金星永不被围攻）
                continue
            how, sep = _how_connected(subject, amap, name, b, sign_mode=sign_mode)
            if how:
                benefic_flank.append({"planet": b, "planet_cn": POINT_CN.get(b, b),
                                      "side": _flank_side(subject, name, b), "how": how,
                                      "sep": round(sep, 4)})
        both_sides = (len(flank) == 2 and {f["side"] for f in flank} == {"东侧", "西侧"})
        if both_sides:
            relief = [f for f in benefic_flank]
            hows = {f["how"] for f in flank}
            # 三形态（研查核出）：两侧都在体＝体围、都在光线＝光围、一在体一在光线＝混合围
            form = ("体围" if hows == {"在体"} else
                    "光围" if hows == {"在光线"} else "混合围")
            besieged.append({
                "planet": name, "planet_cn": POINT_CN.get(name, name),
                "sign_cn": SIGN_CN.get(_sign(p), _sign(p)),
                "flankers": flank,
                "form": form,
                "relief": relief,
                "verdict": "受困但可解（有吉星射线）" if relief else "围攻（无吉星救应）",
                "is_besieged": not relief,
            })
        benefic_sides = (len(benefic_flank) == 2
                         and {f["side"] for f in benefic_flank} == {"东侧", "西侧"})
        if benefic_sides:
            aided.append({"planet": name, "planet_cn": POINT_CN.get(name, name),
                          "flankers": benefic_flank})
    # sect 缓和 / 升级：夹持凶星**入派** → 伤害减轻；**出派** → 严重度升级（研查：不合派者施围更重）
    members = SECT_MEMBERSHIP["day" if bool(getattr(subject, "is_diurnal", False)) else "night"]
    for item in besieged:
        in_sect_flankers = [f["planet_cn"] for f in item["flankers"] if f["planet"] in members["in"]]
        out_sect_flankers = [f["planet_cn"] for f in item["flankers"] if f["planet"] in members["out"]]
        item["in_sect_flankers_cn"] = in_sect_flankers
        item["out_of_sect_flankers_cn"] = out_sect_flankers
        item["sect_relief"] = bool(in_sect_flankers)
        item["sect_escalation"] = bool(out_sect_flankers)
    out = {
        "besieged": besieged,
        "aided": aided,
        "besieged_planets": [b["planet"] for b in besieged if b["is_besieged"]],
        "besieged_planets_cn": [b["planet_cn"] for b in besieged if b["is_besieged"]],
        "orb_deg": BESIEGE_ORB_DEG,
        "note": "只被一颗凶星夹、或两颗凶星在同一侧，都不算围攻",
        "variants": "夹角上限各家不一（3°/6°/7°/10°/12° 乃至无上限）；吉星救应容许度常见 3° 或 7°，"
                    "「吉星的硬相位算不算救应」也有分歧——本库统一按 7° 在体或引擎相位表在光线判",
    }
    if sign_mode:
        # 只在古典坐标系下加/改字段（默认路径的 chart-data.json 必须逐字节不变）
        out["variants"] = ("夹角上限各家不一（3°/6°/7°/10°/12° 乃至无上限）；吉星救应容许度常见 3° 或 7°，"
                           "「吉星的硬相位算不算救应」也有分歧——"
                           "古典模式下统一按「同座在体、成整宫相位在光线」判")
        out["aspect_system"] = "sign(整宫相位)"
        out["how_rule_cn"] = "同星座＝在体、成整宫相位＝在光线（希腊化口径）"
    return out


# ── ④ 光的传递与收集 ───────────────────────────────────────────────

def _speed_of(subject, name: str) -> float:
    p = _point(subject, name)
    s = getattr(p, "speed", None) if p is not None else None
    return abs(float(s)) if s is not None else 0.0


def light_transfer(subject, frame=None) -> dict:
    """光的传递（translation）与收集（collection）（references/13 §2）。

    - **传递**：一颗**较快的轻星**从 A 分离、入相 B，把 A 的光带给 B（象征经中间人促成）。
    - **收集**：A、B 彼此不成相，但都**入相**于第三颗**更重**的星，由它收下并连接双方
      （象征需要一个中间平台或权威）。

    两个技法都以**入相位**为前提；出相不算。**本命盘**的本命相位表带方向
    （`_params.json#/aspects[].movement`），所以本命可判；**流年相位表没有方向列**，
    流年产物不得做此判定（references/13 §4）。

    相位表随流派（`aspect_source`）：classical/dual 用**整宫相位表**（含自算的入相/出相），
    modern 用引擎那张 orb 表——两张表的方向字段同名，下面的判定逻辑共用一份。
    """
    from lib import frames as _fr

    fr = frame or _fr.resolve(subject)
    amap, _sign_mode = aspect_source(subject, fr)
    translations, collections = [], []
    for t in CLASSICAL_PLANETS:
        for a in CLASSICAL_PLANETS:
            if a == t:
                continue
            ra = amap.get(frozenset({t, a}))
            if not ra or ra.get("movement") != "Separating":
                continue
            for b in CLASSICAL_PLANETS:
                if b in (t, a):
                    continue
                rb = amap.get(frozenset({t, b}))
                if not rb or rb.get("movement") != "Applying":
                    continue
                if amap.get(frozenset({a, b})):
                    continue
                if _speed_of(subject, t) <= _speed_of(subject, a):
                    continue
                translations.append({
                    "carrier": t, "carrier_cn": POINT_CN.get(t, t),
                    "from": a, "from_cn": POINT_CN.get(a, a),
                    "to": b, "to_cn": POINT_CN.get(b, b),
                    "from_aspect_cn": _aspect_cn(ra["aspect"]),
                    "to_aspect_cn": _aspect_cn(rb["aspect"]),
                })
    for c in CLASSICAL_PLANETS:
        applying = [x for x in CLASSICAL_PLANETS
                    if x != c
                    and amap.get(frozenset({c, x}))
                    and amap[frozenset({c, x})].get("movement") == "Applying"]
        for i, a in enumerate(applying):
            for b in applying[i + 1:]:
                if amap.get(frozenset({a, b})):
                    continue
                if _speed_of(subject, c) >= _speed_of(subject, a):
                    continue
                if _speed_of(subject, c) >= _speed_of(subject, b):
                    continue
                collections.append({
                    "collector": c, "collector_cn": POINT_CN.get(c, c),
                    "from": a, "from_cn": POINT_CN.get(a, a),
                    "to": b, "to_cn": POINT_CN.get(b, b),
                    "from_aspect_cn": _aspect_cn(amap[frozenset({c, a})]["aspect"]),
                    "to_aspect_cn": _aspect_cn(amap[frozenset({c, b})]["aspect"]),
                })
    return {
        "translations": translations,
        "collections": collections,
        "scope": "本命承诺层（不依赖提问时刻）；按 references/13 §3 只作旁证",
        "note": "以入相位为前提；出相不算。禁止/撤销/割光属问事技法，本库无 horary 模式",
    }


# ── ⑤ 东方/西方与速度快慢 ──────────────────────────────────────────

def _motion_class(name: str, speed: float | None) -> str:
    from kerykeion.motion import classify_motion_state

    try:
        state = classify_motion_state(name, speed)
    except Exception:
        state = None
    return str(state) if state else "unknown"


_MOTION_CN = {
    "fast": "偏快", "slow": "偏慢", "average": "常速",
    "retrograde": "逆行", "stationary": "留",
    "stationary_retrograde": "留转逆", "stationary_direct": "留转顺", "unknown": "未知",
}


def orientality(subject) -> dict:
    """东方/西方（oriental / occidental）与速度快慢（references/11 §2、references/07）。

    - **东方（oriental）**：行星黄经**落后于太阳**，先于太阳东升——即**晨星**，
      古典上偏日派；**西方（occidental）**：黄经在太阳之前，日落前后可见——偏夜派。
    - **速度快慢**：按引擎的「与本天体平均速度相比」判（`kerykeion.motion`），
      快/慢各对应 Lilly 偶然尊贵表的 **+2 / −2**。
    - 太阳本身不判东方/西方（它是基准）。
    """
    sun = _point(subject, "Sun")
    sun_lon = _lon(sun) if sun is not None else None
    rows = []
    for name in CLASSICAL_PLANETS:
        p = _point(subject, name)
        if p is None:
            continue
        speed = getattr(p, "speed", None)
        motion = _motion_class(name, None if speed is None else float(speed))
        if name == "Sun" or sun_lon is None:
            relation = "基准（太阳）" if name == "Sun" else "未知"
            diff_cn = "—"
            oriental = None
        else:
            diff = (_lon(p) - sun_lon) % 360.0
            oriental = diff > 180.0
            relation = "东方（先于太阳东升）" if oriental else "西方（在太阳之后可见）"
            diff_cn = f"{min(diff, 360.0 - diff):.2f}°"
        retro = bool(getattr(p, "retrograde", False))
        points = 0.0 if retro else LILLY_SPEED_POINTS.get(
            motion, LILLY_STATIONARY_POINTS.get(motion, 0.0))
        rows.append({
            "planet": name, "planet_cn": POINT_CN.get(name, name),
            "sign_cn": SIGN_CN.get(_sign(p), _sign(p)),
            "oriental": oriental,
            "orientality_cn": relation,
            "sun_distance_cn": diff_cn,
            "speed": round(float(speed), 6) if speed is not None else None,
            "motion": motion, "motion_cn": _MOTION_CN.get(motion, motion),
            "retrograde": retro,
            "lilly_speed_points": points,
        })
    return {
        "rows": rows,
        "oriental": [r["planet"] for r in rows if r["oriental"]],
        "oriental_cn": [r["planet_cn"] for r in rows if r["oriental"]],
        "occidental": [r["planet"] for r in rows if r["oriental"] is False],
        "occidental_cn": [r["planet_cn"] for r in rows if r["oriental"] is False],
        "fast_cn": [r["planet_cn"] for r in rows if r["motion"] == "fast"],
        "slow_cn": [r["planet_cn"] for r in rows if r["motion"] == "slow"],
        "retrograde_cn": [r["planet_cn"] for r in rows if r["retrograde"]],
        "mean_daily_motion": MEAN_DAILY_MOTION,
        "note": "东方/西方按黄经与太阳的相对位置判（东出＝先于太阳东升）；快慢按与**该天体自身**"
                "平均速度比较（Lilly 表 +2/−2，留按 −2）",
        "moon_variant": "月亮的东西方各家不一（有按相位段判：合→冲东方、冲→合西方）；"
                        "本库对月亮与其余星同样按黄经差判",
        "lilly_note": "Lilly 原表另给顺行 +4／逆行 −5；本库的断语简表对逆行另计 −2，"
                      "两套分值不混用（见 references/07 §偶然尊贵）",
    }


# ── ⑥ 月亮空亡 ────────────────────────────────────────────────────

def _local_str(dt, tz_str: str) -> str:
    from zoneinfo import ZoneInfo

    if dt is None:
        return "—"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    try:
        local = dt.astimezone(ZoneInfo(tz_str))
    except Exception:
        local = dt.astimezone(timezone.utc)
    return local.strftime("%Y-%m-%d %H:%M")


def void_of_course(subject) -> dict:
    """月亮空亡（Void of Course）——判定交给引擎 `VoidOfCourseMoonFactory`。

    口径（= references/08 §9.3 的严格版）：月亮在**离开当前星座之前**不再与
    **其余六颗古典行星**形成**入相位的**主相位（合/冲/刑/三合/六合），即为空亡。
    引擎的实现与这条一致：不算外行星、不算次要相位；空亡窗口＝「最后一次精准成相」
    到「换座」。

    产物给两层信息：**出生时刻是否已空亡**（本命用途），以及该次空亡窗口的起止
    （问事/择时用途）。流年相位表没有入相/出相方向列，**流年产物不得据此判定**
    （references/03、08 §9.3）。
    """
    from kerykeion.void_of_course_moon import VoidOfCourseMoonFactory

    raw = subject.model_dump()
    loc = str(raw["iso_formatted_local_datetime"])       # 1991-11-23T07:12:00+08:00
    y, mo, d = (int(x) for x in loc[:10].split("-"))
    h, mi = (int(x) for x in loc[11:16].split(":"))
    tz_str = str(getattr(subject, "tz_str", "UTC"))
    model = VoidOfCourseMoonFactory.from_datetime(y, mo, d, h, mi, tz_str=tz_str)
    dump = model.model_dump()

    def _aspect(event) -> dict | None:
        if not event:
            return None
        return {
            "planet": event["planet"],
            "planet_cn": POINT_CN.get(str(event["planet"]), str(event["planet"])),
            "aspect": event["aspect"],
            "aspect_cn": _aspect_cn(str(event["aspect"])),
            "exact_local": _local_str(event["exact_time"], tz_str),
        }

    return {
        "is_void_of_course": bool(dump["is_void_of_course"]),
        "moon_sign_cn": SIGN_CN.get(str(dump["moon_sign"]), str(dump["moon_sign"])),
        "next_sign_cn": SIGN_CN.get(str(dump["next_sign"]), str(dump["next_sign"])),
        "ingress_local": _local_str(dump.get("ingress"), tz_str),
        "void_start_local": _local_str(dump.get("void_start"), tz_str),
        "void_end_local": _local_str(dump.get("void_end"), tz_str),
        "last_aspect": _aspect(dump.get("last_aspect")),
        "next_aspect": _aspect(dump.get("next_aspect")),
        "engine": "kerykeion.void_of_course_moon（只算七曜、只算五大主相位）",
        "note": "按出生时刻判；空亡窗口起止可用于问事/择时",
    }


# ── ⑦ 太阳返照盘（判据部分见 lib/solar_return.py）────────────────────


# ── ⑧ 气质与体液 ─────────────────────────────────────────────────

def _quality_cn(sign: str) -> str:
    q = SIGN_QUALITIES.get(sign)
    if not q:
        return "未知"
    return "+".join(q)


def _humor_of(sign: str) -> str:
    q = SIGN_QUALITIES.get(sign)
    return HUMOR_BY_QUALITY.get(q, "未知") if q else "未知"


def temperament(subject, frame=None) -> dict:
    """气质与体液（references/14）：**以最有力量的那个点定气质**，不用加总分。

    取点优先级（本库口径，照 references/14 §2）：

    1. **上升星座**的四质（第一优先；上升前 15° 内最明确）；
    2. **上升主星**落座的四质；
    3. **太阳、月亮**落座的四质（发光体加重）；
    4. 恰在**角宫**的行星作微调（角宫按本次任务的坐标系，见 `lib/frames.py`）。

    **明确不做**：把各行星的冷/热/干/湿求和当气质——references/14 §2 点名批评这种做法。
    """
    from lib import frames as _fr

    fr = frame or _fr.resolve(subject)
    asc = getattr(subject, "ascendant", None)
    if asc is None:
        return {"available": False, "note": "无上升点（出生时间不可用）→ 气质判定撤回"}
    asc_sign, asc_pos = _sign(asc), _pos(asc)
    ruler = dignity.get_domicile_ruler(asc_sign)
    rp = _point(subject, ruler)
    rows = []
    rows.append({"role": "上升星座", "role_cn": "上升星座",
                 "point": "Ascendant", "point_cn": "上升",
                 "sign_cn": SIGN_CN.get(asc_sign, asc_sign),
                 "quality": _quality_cn(asc_sign), "humor": _humor_of(asc_sign),
                 "weight": "主档"})
    if rp is not None:
        rows.append({"role": "上升主星", "role_cn": f"上升主星（{POINT_CN.get(ruler, ruler)}）",
                     "point": ruler, "point_cn": POINT_CN.get(ruler, ruler),
                     "sign_cn": SIGN_CN.get(_sign(rp), _sign(rp)),
                     "quality": _quality_cn(_sign(rp)), "humor": _humor_of(_sign(rp)),
                     "weight": "加重项"})
    for light in ("Sun", "Moon"):
        lp = _point(subject, light)
        if lp is None:
            continue
        rows.append({"role": light, "role_cn": f"发光体（{POINT_CN.get(light, light)}）",
                     "point": light, "point_cn": POINT_CN.get(light, light),
                     "sign_cn": SIGN_CN.get(_sign(lp), _sign(lp)),
                     "quality": _quality_cn(_sign(lp)), "humor": _humor_of(_sign(lp)),
                     "weight": "加重项"})
    angular = []
    for name in CLASSICAL_PLANETS:
        p = _point(subject, name)
        if p is None:
            continue
        h = fr.house_of_point(p)
        if h in dignity.ANGULAR_HOUSES:
            angular.append({"planet": name, "planet_cn": POINT_CN.get(name, name),
                            "house": h, "sign_cn": SIGN_CN.get(_sign(p), _sign(p)),
                            "quality": _quality_cn(_sign(p)),
                            "humor": _humor_of(_sign(p))})
    primary = rows[0]
    same = [r for r in rows[1:] if r["humor"] == primary["humor"]]
    return {
        "available": True,
        "primary_humor": primary["humor"],
        "primary_quality": primary["quality"],
        "primary_basis": f"上升 {primary['sign_cn']}（{primary['quality']}）",
        "asc_degree": round(asc_pos, 4),
        "asc_early": asc_pos < ASC_EARLY_DEG,
        "points": rows,
        "supporting": [r["role_cn"] for r in same],
        "conflicting": [r["role_cn"] for r in rows[1:] if r["humor"] != primary["humor"]],
        "angular": angular,
        "method": "以上升星座定主档，上升主星与日月落座作加重项；角宫行星作微调",
        "forbidden": "不把各行星冷热干湿加总分（references/14 §2 明确禁止）",
        "variants": "另有以六类判据（上升及其主星、上升内与相位行星、月亮、月亮相位行星、太阳、命主）"
                    "**等权累计**四质的做法（各家不一）；本库不采用等权累计，理由见 references/14 §2",
    }


# ── 汇总 ──────────────────────────────────────────────────────────

def summary(subject, frame=None) -> dict:
    """一次给出全部古典技法材料（供 `chart-data.json#/classical` 与报告段使用）。

    所有技法都按**本次任务的坐标系**判（`lib/frames.py`）：modern 读引擎宫位制与 orb 表，
    classical/dual 读自算整宫坐标与整宫相位表。

    任何一项失败都不许把整盘带崩：各自 try/except 后留 `error` 字段，
    报告端按「该项不可用」呈现（硬规则 9：不许静默降级）。
    """
    from lib import frames as _fr

    fr = frame or _fr.resolve(subject)
    out: dict = {}
    if fr.primary_is_whole_sign():
        # 只在古典坐标系下写「框架」块：默认（modern）路径的 `chart-data.json`
        # 被 `tests/baseline.json` 的 sha256 钉死，加字段会破坏输出中立性。
        out["framework"] = {
            "tradition": fr.tradition,
            "tradition_cn": _fr.tradition_cn(fr.tradition),
            "house_coordinate": "whole_sign",
            "house_coordinate_cn": house_coordinate_cn(fr, subject),
            "aspect_coordinate": "sign",
            "hemisphere": "geometry_dsc_to_asc_arc",
            "note": "古典层按整宫制（上升星座起算）与整宫相位取数；半球按几何判",
        }
    for key, fn in (("sect", sect_state), ("almuten", almuten),
                    ("lord_of_geniture", lord_of_geniture),
                    ("orientality", orientality), ("besiegement", besiegement),
                    ("light_transfer", light_transfer),
                    ("void_of_course", void_of_course),
                    ("temperament", temperament)):
        try:
            if fn in (sect_state, besiegement, light_transfer, temperament):
                out[key] = fn(subject, frame=fr)
            else:
                out[key] = fn(subject)
        except Exception as exc:                      # noqa: BLE001 —— 留痕，不静默
            out[key] = {"error": f"{type(exc).__name__}: {exc}"}
    return out
