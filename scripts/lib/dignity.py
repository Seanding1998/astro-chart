"""宫主星 / 本质尊贵 / 偶然状态 / 接纳与互容（古典技法层，v1.2.0 新增）。

这一层只做**判定与中文标注**——行星位置、宫头、尊贵表全部来自引擎（`kerykeion`），
不重算任何天体位置。命理上它回答的是「这颗星在这个盘里有多大话语权、谁接待谁」。

口径（写死；改动必须同步 `docs/maintenance.md` 的同步矩阵）：

- **本质尊贵 / 三分性 / 埃及界 / 迦勒底十度区**：取自 `kerykeion.dignities` 的参考表。
  引擎**只对古典七曜**给分；天王 / 海王 / 冥王 / 凯龙一律「不判尊贵」（古典范围如此）。
- **宫主星给两套**：`classical`（古典庙主）与 `modern`（现代守护星）。
  **断事、主星限、接纳一律以古典庙主为准**；现代守护星只作说明，天海冥不参与接纳。
  两套不同的三个星座只有：天蝎（火/冥）、水瓶（土/天）、双鱼（木/海）。
- **偶然状态**只算引擎拿得到的项：落宫（角/续/果）、逆行、与太阳的距离
  （日心 ≤0.2833° / 燃烧 ≤8.5° / 光束内 ≤15°）、速度相对同一天体的快慢。
  古典里还要看「是否被凶星刑冲、是否被围攻」，那需要相位数据，见 `siege_by_malefics`。
- **接纳**：引擎只判「庙 / 旺 · 双向互容」，本模块扩到**五档（庙/旺/三分/界/面）+ 单向**。
  「接纳是否生效」还要求两颗星之间有相位或光的传递，那属于 operation 条件，与
  「是否构成接纳」分开记（`aspect_between` 字段）。

术语与来龙去脉（谁定的、古典出处、现代整理）见 `references/07-宫主星与接纳互容.md`。
"""
from __future__ import annotations

from kerykeion.dignities.data import (
    CHALDEAN_DECANS,
    DOMICILE_RULERS,
    EGYPTIAN_TERMS,
    EXALTATION_TABLE,
    TRIPLICITY_RULERS,
)
from kerykeion.dignities.rulers import get_domicile_ruler, get_exaltation_ruler
from lib.report import POINT_CN, SIGN_CN

# ── 常量：口径的一部分，改这里要同步文档 ──────────────────────────────
CLASSICAL_PLANETS = ("Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn")
FIELD_OF = {
    "Sun": "sun", "Moon": "moon", "Mercury": "mercury", "Venus": "venus",
    "Mars": "mars", "Jupiter": "jupiter", "Saturn": "saturn",
}
# 现代守护星（只作说明；断事不用）。与古典不同的只有三个星座。
MODERN_RULERS = {
    "Ari": "Mars", "Tau": "Venus", "Gem": "Mercury", "Can": "Moon",
    "Leo": "Sun", "Vir": "Mercury", "Lib": "Venus", "Sco": "Pluto",
    "Sag": "Jupiter", "Cap": "Saturn", "Aqu": "Uranus", "Pis": "Neptune",
}
SIGN_ELEMENT = {
    "Ari": "Fire", "Leo": "Fire", "Sag": "Fire",
    "Tau": "Earth", "Vir": "Earth", "Cap": "Earth",
    "Gem": "Air", "Lib": "Air", "Aqu": "Air",
    "Can": "Water", "Sco": "Water", "Pis": "Water",
}
_OPPOSITE = {
    "Ari": "Lib", "Tau": "Sco", "Gem": "Sag", "Can": "Cap",
    "Leo": "Aqu", "Vir": "Pis", "Lib": "Ari", "Sco": "Tau",
    "Sag": "Gem", "Cap": "Can", "Aqu": "Leo", "Pis": "Vir",
}
# Lilly 的尊贵计分（庙 5 / 旺 4 / 三分 3 / 界 2 / 面 1）；引擎给的 dignity_score 同为准。
LEVEL_WEIGHT = {"domicile": 5, "exaltation": 4, "triplicity": 3, "term": 2, "face": 1}
LEVEL_CN = {"domicile": "庙", "exaltation": "旺", "triplicity": "三分性",
            "term": "界", "face": "面"}
MALEFICS = ("Mars", "Saturn")
BENEFICS = ("Jupiter", "Venus")
ANGULAR_HOUSES = (1, 4, 7, 10)
SUCCEDENT_HOUSES = (2, 5, 8, 11)
# 与太阳的距离（度）：日心 / 燃烧 / 光束内。Lilly 体系常用值。
CAZIMI_DEG = 0.2833      # 17′
COMBUST_DEG = 8.5
UNDER_BEAMS_DEG = 15.0


def _sign_of(point) -> str:
    return str(getattr(point, "sign", ""))


def _deg_of(point) -> float:
    return float(getattr(point, "position", 0.0))


def _sep(a: float, b: float) -> float:
    """两黄经的角距（0–180）。"""
    d = abs((a - b) % 360.0)
    return min(d, 360.0 - d)


def _point(subject, name: str):
    return getattr(subject, FIELD_OF[name], None)


def _house_number(point) -> int | None:
    """点位所在宫：引擎字段形如 'Fifth_House'。"""
    raw = getattr(point, "house", None)
    if not raw:
        return None
    for i, en in enumerate(("First", "Second", "Third", "Fourth", "Fifth", "Sixth",
                            "Seventh", "Eighth", "Ninth", "Tenth", "Eleventh",
                            "Twelfth"), 1):
        if str(raw).startswith(en):
            return i
    return None


def angularity(house: int | None) -> str:
    """角宫 / 续宫 / 果宫——古典里决定这颗星「说不说得上话」。"""
    if house in ANGULAR_HOUSES:
        return "角宫"
    if house in SUCCEDENT_HOUSES:
        return "续宫"
    if house:
        return "果宫"
    return "未知"


def triplicity_lords(sign: str, is_diurnal: bool) -> dict:
    """该星座的三位三分性主星（日/夜/参与）。"""
    return dict(TRIPLICITY_RULERS[SIGN_ELEMENT[sign]])


def _triplicity_lord_at(sign: str, is_diurnal: bool) -> str:
    lords = triplicity_lords(sign, is_diurnal)
    return lords["day"] if is_diurnal else lords["night"]


def _decan_index(position: float) -> int:
    return min(2, int(position // 10))


def term_ruler(sign: str, position: float) -> str | None:
    """按**埃及界**取界主星（引擎只有埃及界，托勒密界不同属流派差异）。"""
    for ruler, start, end in EGYPTIAN_TERMS.get(sign, []):
        if start <= position < end:
            return ruler
    return None


def face_ruler(sign: str, position: float) -> str | None:
    """按迦勒底十度区取面主星。"""
    decans = CHALDEAN_DECANS.get(sign) or []
    return decans[_decan_index(position)] if decans else None


def dignity_of(name: str, sign: str, position: float, is_diurnal: bool) -> list[str]:
    """本质尊贵档位（可能有多个，如同时入庙又是三分性主星）。只有古典七曜有。"""
    if name not in CLASSICAL_PLANETS:
        return []
    out = []
    if get_domicile_ruler(sign) == name:
        out.append("domicile")
    if get_exaltation_ruler(sign) == name:
        out.append("exaltation")
    if _triplicity_lord_at(sign, is_diurnal) == name:
        out.append("triplicity")
    if term_ruler(sign, position) == name:
        out.append("term")
    if face_ruler(sign, position) == name:
        out.append("face")
    return out


def harm_of(name: str, sign: str) -> list[str]:
    """损害：陷（与本庙宫相对）/ 落（与本旺宫相对）。只有古典七曜有。

    注意不能写成「`name in DOMICILE_RULERS[sign]`」——那是**入庙**的条件，方向刚好相反。
    """
    if name not in CLASSICAL_PLANETS:
        return []
    out = []
    if sign in {_OPPOSITE[s] for s, rulers in DOMICILE_RULERS.items() if name in rulers}:
        out.append("陷")
    if sign in {_OPPOSITE[s] for s, (p, _d) in EXALTATION_TABLE.items() if p == name}:
        out.append("落")
    return out


def essential_rows(subject) -> list[dict]:
    """古典七曜的本质尊贵明细（供报告「宫主星状态」段使用）。"""
    is_diurnal = bool(subject.is_diurnal)
    rows = []
    for name in CLASSICAL_PLANETS:
        p = _point(subject, name)
        if p is None:
            continue
        sign, pos = _sign_of(p), _deg_of(p)
        levels = dignity_of(name, sign, pos, is_diurnal)
        harm = harm_of(name, sign)
        rows.append({
            "planet": name,
            "planet_cn": POINT_CN.get(name, name),
            "sign_cn": SIGN_CN.get(sign, sign),
            "degree_in_sign": round(pos, 4),
            "levels": levels,
            "levels_cn": [LEVEL_CN[x] for x in levels],
            "score": sum(LEVEL_WEIGHT[x] for x in levels),
            "term_ruler_cn": POINT_CN.get(term_ruler(sign, pos) or "", "—"),
            "face_ruler_cn": POINT_CN.get(face_ruler(sign, pos) or "", "—"),
            "triplicity": {k: POINT_CN.get(v, v)
                           for k, v in triplicity_lords(sign, is_diurnal).items()},
            "harm": harm,
        })
    return rows


def accidental_tags(subject, name: str) -> list[str]:
    """偶然状态（引擎能算的部分）。"""
    p = _point(subject, name)
    if p is None:
        return []
    tags = []
    h = _house_number(p)
    if h:
        tags.append(f"{angularity(h)}（{h}宫）")
    if getattr(p, "retrograde", False):
        tags.append("逆行")
    if name != "Sun":
        sun = _point(subject, "Sun")
        if sun is not None:
            sep = _sep(_deg_of(p), _deg_of(sun))
            if sep <= CAZIMI_DEG:
                tags.append("日在心（cazimi）")
            elif sep <= COMBUST_DEG:
                tags.append("燃烧（combust）")
            elif sep <= UNDER_BEAMS_DEG:
                tags.append("太阳光束内")
    return tags


def reception_levels(subject, located: str, receiver: str) -> list[str]:
    """`located` 落在 `receiver` 掌管的哪些尊贵里（五档）。

    古典定义：**A 被 B 接纳** ⇔ A（located）落在 B（receiver）有尊贵的星座里。
    例：金星在摩羯（土星的庙、**火星的旺**）→ `reception_levels(金星, 火星)` 返回
    `['exaltation']`，即「金星被火星以旺接纳」。
    """
    lp = _point(subject, located)
    if lp is None:
        return []
    sign, pos = _sign_of(lp), _deg_of(lp)
    out = []
    if get_domicile_ruler(sign) == receiver:
        out.append("domicile")
    if get_exaltation_ruler(sign) == receiver:
        out.append("exaltation")
    if _triplicity_lord_at(sign, bool(subject.is_diurnal)) == receiver:
        out.append("triplicity")
    if term_ruler(sign, pos) == receiver:
        out.append("term")
    if face_ruler(sign, pos) == receiver:
        out.append("face")
    return out


def receptions(subject) -> dict:
    """五档接纳：单向（有来无回）与互容（双向）。

    与引擎 `MutualReceptionsFactory` 的关系：引擎只判庙/旺的双向互容；本函数包含它，
    并额外给出三分性/界/面三档与单向接纳，逐项带 `aspect_between`（承接与接纳之间
    有没有相位——古典上「接纳要能生效」通常还要求这一点）。
    """
    present = [n for n in CLASSICAL_PLANETS if _point(subject, n) is not None]
    mutual, one_way = [], []
    seen = set()
    for located in present:
        for receiver in present:
            if located == receiver:
                continue
            levels = reception_levels(subject, located=located, receiver=receiver)
            if not levels:
                continue
            back = reception_levels(subject, located=receiver, receiver=located)
            item = {
                "located": located, "receiver": receiver,
                "located_cn": POINT_CN.get(located, located),
                "receiver_cn": POINT_CN.get(receiver, receiver),
                "levels": levels, "levels_cn": [LEVEL_CN[x] for x in levels],
                "strongest": max(levels, key=lambda x: LEVEL_WEIGHT[x]),
                "score": max(LEVEL_WEIGHT[x] for x in levels),
                "located_sign_cn": SIGN_CN.get(_sign_of(_point(subject, located)), ""),
                "aspect_between": _aspect_between(subject, located, receiver),
            }
            key = tuple(sorted((located, receiver))) + (item["strongest"],)
            if back:
                if key in seen:
                    continue
                seen.add(key)
                item["returned_levels_cn"] = [LEVEL_CN[x] for x in back]
                item["mutual"] = True
                mutual.append(item)
            else:
                item["mutual"] = False
                one_way.append(item)
    mutual.sort(key=lambda x: -x["score"])
    one_way.sort(key=lambda x: -x["score"])
    return {"mutual": mutual, "one_way": one_way}


def _aspect_between(subject, a: str, b: str) -> str | None:
    """两颗星之间是否成主相位（合/冲/刑/三合/六合，8° 通吃口径）。"""
    pa, pb = _point(subject, a), _point(subject, b)
    if pa is None or pb is None:
        return None
    sep = _sep(_deg_of(pa), _deg_of(pb))
    for deg, label in ((0, "合"), (60, "六合"), (90, "刑"), (120, "三合"), (180, "冲")):
        if abs(sep - deg) <= 8.0:
            return label
    return None


def house_rulers(subject) -> list[dict]:
    """每宫宫主星（古典 + 现代）及其状态。

    宫主星 = 该宫**宫头所在星座**的庙主（整宫与象限制都用这一条；截夺宫另有说明）。
    """
    from lib.engine import CUSP_KEYS

    is_diurnal = bool(subject.is_diurnal)
    rows = []
    for i, key in enumerate(CUSP_KEYS, 1):
        cusp = getattr(subject, key, None)
        if cusp is None:
            continue
        sign = _sign_of(cusp)
        classical = get_domicile_ruler(sign)
        modern = MODERN_RULERS.get(sign)
        rp = getattr(subject, FIELD_OF[classical], None)
        rsign, rpos = _sign_of(rp), _deg_of(rp)
        rows.append({
            "house": i,
            "sign_cn": SIGN_CN.get(sign, sign),
            "classical": classical,
            "classical_cn": POINT_CN.get(classical, classical),
            "modern": modern,
            "modern_cn": POINT_CN.get(modern or "", "—"),
            "same_ruler": modern == classical,
            "ruler_sign_cn": SIGN_CN.get(rsign, rsign),
            "ruler_house": _house_number(rp),
            "ruler_dignity_cn": [LEVEL_CN[x] for x in dignity_of(classical, rsign, rpos, is_diurnal)],
            "ruler_accidental": accidental_tags(subject, classical),
            "ruler_in_own_house": _house_number(rp) == i,
        })
    return rows


def summary(subject) -> dict:
    """一次性给出报告与解读要用的全部古典技法材料。"""
    return {
        "is_diurnal": bool(subject.is_diurnal),
        "house_rulers": house_rulers(subject),
        "essential": essential_rows(subject),
        "receptions": receptions(subject),
    }
