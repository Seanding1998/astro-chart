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

# ── 由 R1 调研（Lilly 1647 全文 + Bonatti/Dykes）确定的判定口径常量 ──────
#: 接纳的「**存在**」与「**生效**」必须分开输出：
#: 存在 = 落在对方尊贵里；生效 = **两星之间还要有相位**（Bonatti/Schoener 严格要求入相位）。
#: 这是全篇最大分歧（中世纪 / 17C 英国 / Houlding / Brennan 四级立场），本 skill 分两栏。
RECEPTION_OPERATIONAL_REQUIRES_ASPECT = True
#: Lilly 把**互容**写进本质尊贵计分：按庙互容 +5、按旺互容 +4（*Christian Astrology* p.115）。
#: 注意：其表**只给庙/旺级互容**加分，界/面级不加分。
LILLY_MR_BONUS = {"domicile": 5, "exaltation": 4}
#: 损害的扣分：陷 −5、落 −4（Lilly 同一张表）。**必须计入总分**，否则「陷/落」在分数上
#: 体现不出来（终审 🟡：「score 未扣陷/落」）。
LILLY_HARM_PENALTY = {"陷": -5, "落": -4}
#: 三分性主星体系：本 skill 采用引擎的 **Dorothean**（日/夜/参与）。
#: [分歧] 托勒密体系的水象不同（Houlding 述为「日夜皆火星」），不采用，但要在文档里注明。
TRIPLICITY_SYSTEM = "dorothean"
#: 界的体系：引擎只有**埃及界**；托勒密界不同（属流派差异，必须声明）。
TERMS_SYSTEM = "egyptian"
#: 截夺宫「削弱说」：R1 调研指出传统文献并不支持，本 skill **不采用**。
INTERCEPTION_WEAKENS = False
#: Bonatti 成事阶梯：有**强接纳**时成事可能性**上浮一档**（六合有接纳 ≈ 三合无接纳，依此类推）。
#: ⚠ 档位必须分得够细：六合与三合不能同级、刑与冲不能同级，否则「上浮一档」就落不到
#: Bonatti 说的等价位（终审 🟠1 指出过初版把六合与三合同级，导致该规则名不副实）。
OUTCOME_TIERS = {"弱相": 1, "冲相": 2, "刑相": 3, "六合": 4, "三合": 5, "合相": 6}
ASPECT_TIER = {"opposition": "冲相", "square": "刑相", "semi-square": "刑相",
               "sesquiquadrate": "刑相", "semi-sextile": "弱相", "quincunx": "弱相",
               "sextile": "六合", "trine": "三合", "conjunction": "合相"}


def _sign_of(point) -> str:
    return str(getattr(point, "sign", ""))


def _pos_in_sign(point) -> float:
    """**宫内度数**（0–30）——界/面/十度区判定必须用它（埃及界表就是按宫内度数写的）。"""
    return float(getattr(point, "position", 0.0))


def _abs_lon(point) -> float:
    """**绝对黄经**（0–360）——跨点几何（与太阳的角距、两星相位）必须用它。

    ⚠ 历史 bug（2026-10-03 由 references/09 的编写者发现）：本模块初版把 `position`
    （宫内度数）当成黄经用于「与太阳距离」与「两星相位」，于是本人盘把火星（绝对 332.98°，
    距日 23.94°）误判成「燃烧」，还把水星—土星（绝对相距 82.1°）误判成「合」。
    凡跨点几何一律走本函数。
    """
    return float(getattr(point, "abs_pos", 0.0))


def _deg_of(point) -> float:
    """向后兼容别名：宫内度数（界/面/显示用）。"""
    return _pos_in_sign(point)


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


def outcome_ladder(aspect: str, reception_levels: list[str]) -> dict:
    """Bonatti「成事阶梯」：有强接纳时，成事可能性**上浮一档**。

    只做**档位换算**，不下结论——「成不成事」还要看宫主星状态、接纳生效与否、
    以及 08 号文件的叠加规则。庙/旺级接纳算强接纳；三分性/界/面级只作同档内的加分说明。

    返回基础档、调整后档与依据（便于解读层引用，也便于测试断言）。
    """
    base = ASPECT_TIER.get(aspect, "弱相")
    strong = [x for x in reception_levels if x in ("domicile", "exaltation")]
    tiers = list(OUTCOME_TIERS)
    idx = tiers.index(base)
    if strong:
        idx = min(len(tiers) - 1, idx + 1)
    return {
        "aspect": aspect,
        "base_tier": base,
        "adjusted_tier": tiers[idx],
        "strong_reception": bool(strong),
        "reason": ("庙/旺级接纳使成事可能性上浮一档（Bonatti 阶梯："
                   "刑有接纳≈六合无接纳、六合有接纳≈三合无接纳）" if strong
                   else "无庙/旺级接纳，按相位本身定档"),
    }


def _mutual_bonus(subject) -> dict[str, int]:
    """Lilly 的互容加分：庙互容 +5、旺互容 +4（只对庙/旺级）。

    口径：互容是**双向关系**，取两个方向里最强的一档给**双方**（Lilly 的表按互容级别计分，
    不按单方向）。例：土星在白羊被火星以庙接纳、火星在双鱼被土星以面接纳 → 该互容按庙级计，
    双方各 +5。
    """
    bonus: dict[str, int] = {}
    for item in receptions(subject)["mutual"]:
        all_levels = list(item["levels"]) + list(item.get("returned_levels", []))
        strong = [x for x in all_levels if x in LILLY_MR_BONUS]
        if not strong:
            continue
        amount = max(LILLY_MR_BONUS[x] for x in strong)
        for who in (item["located"], item["receiver"]):
            bonus[who] = max(bonus.get(who, 0), amount)
    return bonus


def triplicity_rows(subject) -> list[dict]:
    """每颗古典行星所在星座的**三位三分性主星**，以及它在其中的角色（v1.16.0）。

    口径（`references/07` §8.1；引擎 `kerykeion.dignities.triplicity_lords` 的 Dorothean 表）：

    - 每个星座有**日主 / 夜主 / 参与主**三位；
    - **本盘采用哪一位由昼夜决定**——日盘取日主、夜盘取夜主（`_triplicity_lord_at`）；
    - **参与主只列不计分**：`dignity_of()` 只按日主／夜主给「三分性」档位，
      参与主不进 `score`（references/07 §8.1）。
    """
    is_diurnal = bool(subject.is_diurnal)
    rows = []
    for name in CLASSICAL_PLANETS:
        p = _point(subject, name)
        if p is None:
            continue
        sign, pos = _sign_of(p), _deg_of(p)
        lords = triplicity_lords(sign, is_diurnal)
        active = lords["day"] if is_diurnal else lords["night"]
        role = ("日主" if name == lords["day"] else
                "夜主" if name == lords["night"] else
                "参与主" if name == lords.get("participating") else "—")
        rows.append({
            "planet": name, "planet_cn": POINT_CN.get(name, name),
            "sign_cn": SIGN_CN.get(sign, sign),
            "element": SIGN_ELEMENT.get(sign, ""),
            "day": lords["day"], "day_cn": POINT_CN.get(lords["day"], lords["day"]),
            "night": lords["night"], "night_cn": POINT_CN.get(lords["night"], lords["night"]),
            "participating": lords.get("participating"),
            "participating_cn": POINT_CN.get(lords.get("participating") or "", "—"),
            "active": active, "active_cn": POINT_CN.get(active, active),
            "role": role, "role_cn": role,
            "is_active": name == active,
            "in_domicile_sign": get_domicile_ruler(sign) == name,
        })
    return rows


def essential_rows(subject) -> list[dict]:
    """古典七曜的本质尊贵明细（供报告「宫主星状态」段使用）。"""
    is_diurnal = bool(subject.is_diurnal)
    bonus = _mutual_bonus(subject)
    rows = []
    for name in CLASSICAL_PLANETS:
        p = _point(subject, name)
        if p is None:
            continue
        sign, pos = _sign_of(p), _deg_of(p)
        levels = dignity_of(name, sign, pos, is_diurnal)
        harm = harm_of(name, sign)
        base = sum(LEVEL_WEIGHT[x] for x in levels) + sum(LILLY_HARM_PENALTY[h] for h in harm)
        _lords = triplicity_lords(sign, is_diurnal)
        _active = _lords["day"] if is_diurnal else _lords["night"]
        _role_cn = ("日主" if name == _lords["day"] else
                    "夜主" if name == _lords["night"] else
                    "参与主" if name == _lords.get("participating") else "—")
        rows.append({
            "planet": name,
            "planet_cn": POINT_CN.get(name, name),
            "sign_cn": SIGN_CN.get(sign, sign),
            "degree_in_sign": round(pos, 4),
            "levels": levels,
            "levels_cn": [LEVEL_CN[x] for x in levels],
            "score_essential_only": base,
            "mutual_reception_bonus": bonus.get(name, 0),
            "score": base + bonus.get(name, 0),
            "term_ruler_cn": POINT_CN.get(term_ruler(sign, pos) or "", "—"),
            "face_ruler_cn": POINT_CN.get(face_ruler(sign, pos) or "", "—"),
            "triplicity": {k: POINT_CN.get(v, v)
                           for k, v in triplicity_lords(sign, is_diurnal).items()},
            # v1.16.0：三分性**落盘到每颗星**——本盘采用哪一位、该星在其中是什么角色
            "triplicity_active_cn": POINT_CN.get(_active, _active),
            "triplicity_role_cn": _role_cn,
            "triplicity_is_active": name == _active,
            "harm": harm,
        })
    return rows


def accidental_tags(subject, name: str, frame=None) -> list[str]:
    """偶然状态（引擎能算的部分）。

    **角/续/果宫按本次任务的坐标系判**（`lib/frames.py`）：偶然尊贵里的宫位那一项
    直接决定「角宫 +2 / 续宫 +1 / 果宫 0」，换宫制就会换分——所以它必须跟流派走，
    不能在古典模式下还读引擎的 Placidus 宫号。
    """
    from lib import frames as _fr

    p = _point(subject, name)
    if p is None:
        return []
    fr = frame or _fr.resolve(subject)
    tags = []
    h = fr.house_of_point(p)
    if h:
        tags.append(f"{angularity(h)}（{h}宫）")
    if getattr(p, "retrograde", False):
        tags.append("逆行")
    if name != "Sun":
        sun = _point(subject, "Sun")
        if sun is not None:
            # ⚠ 必须用绝对黄经（本人盘火星 position=2.98 但绝对 332.98）
            sep = _sep(_abs_lon(p), _abs_lon(sun))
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


def receptions(subject, frame=None) -> dict:
    """五档接纳：单向（有来无回）与互容（双向）。

    与引擎 `MutualReceptionsFactory` 的关系：引擎只判庙/旺的双向互容；本函数包含它，
    并额外给出三分性/界/面三档与单向接纳，逐项带 `aspect_between`（承接与接纳之间
    有没有相位——古典上「接纳要能生效」通常还要求这一点）。

    `frame` 决定「有没有相位」用哪套口径（整宫相位 / 引擎 orb），见 `_aspect_between`。
    """
    from lib import frames as _fr

    fr = frame or _fr.resolve(subject)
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
            aspect_between = _aspect_between(subject, located, receiver, frame=fr)
            item = {
                "located": located, "receiver": receiver,
                "located_cn": POINT_CN.get(located, located),
                "receiver_cn": POINT_CN.get(receiver, receiver),
                "levels": levels, "levels_cn": [LEVEL_CN[x] for x in levels],
                "strongest": max(levels, key=lambda x: LEVEL_WEIGHT[x]),
                "score": max(LEVEL_WEIGHT[x] for x in levels),
                "located_sign_cn": SIGN_CN.get(_sign_of(_point(subject, located)), ""),
                "aspect_between": aspect_between,
                # 「存在」与「生效」分两栏（R1 调研：最大分歧点）
                "exists": True,
                "operational_requires_aspect": RECEPTION_OPERATIONAL_REQUIRES_ASPECT,
                # 「生效」= 两星之间确有相位（口径随流派；更严格的入相位要求见 07 号文件）
                "operational": aspect_between is not None,
                # Bonatti/Dykes：接待会把「客人性质」转移给主人 —— 接纳不止有利，也会「污染」
                "nature_transfers_to_receiver": True,
            }
            key = tuple(sorted((located, receiver))) + (item["strongest"],)
            if back:
                if key in seen:
                    continue
                seen.add(key)
                item["returned_levels"] = back
                item["returned_levels_cn"] = [LEVEL_CN[x] for x in back]
                item["mutual"] = True
                mutual.append(item)
            else:
                item["mutual"] = False
                one_way.append(item)
    mutual.sort(key=lambda x: -x["score"])
    one_way.sort(key=lambda x: -x["score"])
    return {"mutual": mutual, "one_way": one_way}


#: 引擎本命相位表的缓存：`(名字, 本地时间) -> {frozenset({p1, p2}) -> (aspect, orb)}`
#: ⚠ 键**不能用 `id(subject)`**：对象被回收后 id 会被复用，缓存可能张冠李戴（终审 🟡）。
_ASPECT_CACHE: dict[tuple, dict[frozenset, tuple[str, float]]] = {}


def _cache_key(subject) -> tuple:
    return (str(getattr(subject, "name", "")),
            str(getattr(subject, "iso_formatted_local_datetime", "")))


def _engine_aspects(subject) -> dict[frozenset, tuple[str, float]]:
    """**引擎自己**的本命相位表（与报告印的那张表同源）。

    为什么不用本模块自算的角度：一是报告里印的是引擎口径（含 orb 配置），自算会出现
    「报告没印这条相位，而接纳判定说两者有相位」这种自相矛盾；二是自算容易踩单位坑
    （见 `_abs_lon` 的历史 bug）。
    """
    key = _cache_key(subject)
    cached = _ASPECT_CACHE.get(key)
    if cached is None:
        from kerykeion import ChartDataFactory

        data = ChartDataFactory.create_natal_chart_data(subject)
        cached = {}
        for a in data.aspects:
            cached[frozenset({str(a.p1_name), str(a.p2_name)})] = (
                str(a.aspect), round(float(a.orbit), 4))
        _ASPECT_CACHE[key] = cached
    return cached


def natal_aspects(subject) -> dict[frozenset, tuple[str, float]]:
    """**公开别名**：引擎本命相位表（`frozenset({点名}) -> (aspect_en, orb)`）。

    v1.8.0 起 `lib/patterns.py`（格局检测）与接纳/互容判定共用这一张表——
    同一件事只有一处实现，避免「报告印的相位」与「格局判的相位」两套各自为准。
    """
    return _engine_aspects(subject)


def _aspect_between(subject, a: str, b: str, frame=None) -> str | None:
    """两颗星是否成相位——**口径随流派**（`lib/frames.py`）。

    - **modern（只出现代盘时）**：以引擎的本命相位表为准（报告印的就是这张表）。
    - **classical / dual（dual 是默认）**：以**整宫相位**（只按星座关系）为准——
      两颗星落进成相位的星座即为相位，不看度数（`references/02` §5.1）。
    """
    from lib import frames as _fr

    fr = frame or _fr.resolve(subject)
    if fr.primary_is_whole_sign():
        hit = fr.sign_aspect_between(_point(subject, a), _point(subject, b))
        if not hit:
            return None
        from lib.report import ASPECT_CN as _CN

        return _CN.get(hit["aspect"], hit["aspect"])
    hit = _engine_aspects(subject).get(frozenset({a, b}))
    if not hit:
        return None
    aspect, _orb = hit
    return {"conjunction": "合", "opposition": "冲", "square": "刑",
            "trine": "三合", "sextile": "六合", "quincunx": "梅花",
            "semi-sextile": "半六合"}.get(aspect, aspect)


def house_rulers(subject, frame=None) -> list[dict]:
    """每宫宫主星（古典 + 现代）及其状态。

    宫主星 = 该宫**宫头所在星座**的庙主。**宫头取哪套坐标由流派决定**
    （`lib/frames.py`）：`modern`＝引擎宫位制的宫头（默认 Placidus）；
    `classical` / `dual`＝**整宫制**宫头（上升星座顺推）。

    整宫与象限制在**劫夺盘**上会给出不同的宫头星座 → 不同的宫主星、不同的落宫
    （实测哈尔滨 1980-06-15 14:30 那张盘 12 宫里 6 个宫头星座不同）。
    所以整宫模式下每行额外带 `engine_*` 字段，供报告并排印出象限制对照。
    """
    from lib import frames as _fr

    fr = frame or _fr.resolve(subject)
    is_diurnal = bool(subject.is_diurnal)
    whole_sign = fr.primary_is_whole_sign()
    rows = []
    for i in range(1, 13):
        sign = fr.cusp_sign(i)
        if not sign:
            continue
        classical = get_domicile_ruler(sign)
        modern = MODERN_RULERS.get(sign)
        rp = getattr(subject, FIELD_OF[classical], None)
        rsign, rpos = _sign_of(rp), _deg_of(rp)
        ruler_house = fr.house_of_point(rp)
        row = {
            "house": i,
            "sign_cn": SIGN_CN.get(sign, sign),
            "classical": classical,
            "classical_cn": POINT_CN.get(classical, classical),
            "modern": modern,
            "modern_cn": POINT_CN.get(modern or "", "—"),
            "same_ruler": modern == classical,
            "ruler_sign_cn": SIGN_CN.get(rsign, rsign),
            "ruler_house": ruler_house,
            "ruler_dignity_cn": [LEVEL_CN[x] for x in dignity_of(classical, rsign, rpos, is_diurnal)],
            "ruler_harm_cn": harm_of(classical, rsign),
            "ruler_accidental": accidental_tags(subject, classical, frame=fr),
            "ruler_in_own_house": ruler_house == i,
        }
        if whole_sign:
            # 双轨：并排给出**象限制（引擎）**坐标，让读者能自己核对两套宫制的差异
            engine_sign = fr.engine_cusp_sign(i)
            engine_lord = get_domicile_ruler(engine_sign) if engine_sign else ""
            row["engine_sign_cn"] = SIGN_CN.get(engine_sign, engine_sign)
            row["engine_classical"] = engine_lord
            row["engine_classical_cn"] = POINT_CN.get(engine_lord, "—")
            row["engine_ruler_house"] = _house_number(rp)
            row["engine_same_as_primary"] = bool(engine_sign) and engine_sign == sign
        rows.append(row)
    return rows


def summary(subject, frame=None) -> dict:
    """一次性给出报告与解读要用的全部古典技法材料。"""
    from lib import frames as _fr

    fr = frame or _fr.resolve(subject)
    return {
        "is_diurnal": bool(subject.is_diurnal),
        "house_rulers": house_rulers(subject, frame=fr),
        "essential": essential_rows(subject),
        "triplicity": triplicity_rows(subject),
        "receptions": receptions(subject, frame=fr),
    }
