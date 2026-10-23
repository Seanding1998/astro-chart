"""断语层：把盘面事实按 `references/09` 的**五段式**落成具体断语。

## 为什么要有这一层

用户 2026-10-03 的批评：「我之前看了你生成的报告，根本不配叫报告，里面只有星盘信息，
没有任何断语。」——事实层（星体/宫位/相位/宫主星）不是报告，**断语**才是。

本模块照 `references/09` 第四节的三条硬规矩办：

1. **五段式**（§4.0）：P1 取用神 → P2 盘面事实 → P3 判断（含强度）→ P4 应期（给区间）→
   P5 依据与反证。「缺任何一段即为失败模式」。
2. **只引引擎真有的字段**（§4.1⑦ 的「引擎现实」等警示）：每条 P2 都必须能在报告 /
   `_params.json` 里逐字找到；不引没印出来的东西。
3. **可证伪**：P5 必须写「若出现…则本条改为…」——反证条件来自 §4.1–4.8 各模板第 ⑦ 行。

## 口径

- 「有力/无力」用**可核对的加法**：本质尊贵分（庙 5/旺 4/三分 3/界 2/面 1，陷 −5/落 −4）
  ＋ 角宫 +2 / 续宫 +1 ＋ 逆行 −2 ＋ 燃烧 −2 ＋ 光束内 −1。给出分项，读者可自己复核。
- 「成 / 不成 / 成而有损 / 需条件」照 §3.4 的四条路径（合相、三合六合、刑冲、光之传递），
  并按「凶相＋接纳＝成而有损」改写。
- 应期**必须给区间**（§4.0 P4），且尽量两套技法叠加（主星限/月限、法达、太阳弧、ZR）——
  单技法只作「参考信号」，不单独下结论。
"""
from __future__ import annotations

import re

from dataclasses import dataclass, field

from lib import dignity as dg
from lib import timing as tg
from lib.report import ASPECT_CN, POINT_CN, SIGN_CN

#: 本质尊贵的分（与 `dignity.LEVEL_WEIGHT` 同源；写在这里只为出「分项」说明）
_LEVEL_SCORE = {"domicile": 5, "exaltation": 4, "triplicity": 3, "term": 2, "face": 1}
_HARM_SCORE = {"陷": -5, "落": -4}
_ANGULAR_BONUS = {"角宫": 2, "续宫": 1, "果宫": 0}
#: 有力/无力的门槛（分项可复核，不是黑箱）
STRONG_AT, WEAK_BELOW = 5, 2

#: v1.12.0：本盘的宗派 / 围攻 / 快慢（`lib/classical.py`），按盘缓存一次。
#: 断语侧只把它当**加减项与说明**用——宗派与围攻是权重调整，不单独成结论（Rule of 3）。
#: ⚠ 缓存键必须含**流派**：同一张盘在 classical 与 modern 下判出的围攻/气质不同，
#: 只用盘名+时刻做键会让第二种流派拿到第一种的结论（本库硬规则 4 的反面教材）。
_CLASSICAL_FACTS_CACHE: dict[tuple, dict] = {}


def _classical_facts(subject, frame=None) -> dict:
    from lib import classical as cl
    from lib import frames as _fr

    fr = frame or _fr.resolve(subject)
    key = (str(getattr(subject, "name", "")),
           str(getattr(subject, "iso_formatted_local_datetime", "")),
           fr.tradition)
    if key not in _CLASSICAL_FACTS_CACHE:
        try:
            _CLASSICAL_FACTS_CACHE[key] = {
                "sect": cl.sect_state(subject, frame=fr),
                "siege": cl.besiegement(subject, frame=fr),
                "ori": cl.orientality(subject),
                "void": cl.void_of_course(subject),
                "temperament": cl.temperament(subject, frame=fr),
            }
        except Exception:                            # noqa: BLE001 —— 判不了就不加项，不留空话
            _CLASSICAL_FACTS_CACHE[key] = {}
    return _CLASSICAL_FACTS_CACHE[key]

HOUSE_TOPIC_CN = {
    1: "自身与身体", 2: "自有财", 3: "兄弟邻里与短途", 4: "家宅与不动产", 5: "子女与恋爱",
    6: "疾病与受雇", 7: "婚姻与对方", 8: "他人之财与危重", 9: "远行与学问",
    10: "事业与上级", 11: "朋友贵人与所得", 12: "隐忧与暗损",
}

#: 宫主星**落到哪一宫** → 该主题「另一条线」在哪（照 references/01 的宫位领域表）
RULER_IN_HOUSE = {
    1: "与自身、亲自出马直接相关", 2: "与自有财、收入绑在一起",
    3: "与消息、短途、同辈往来绑在一起", 4: "与家宅、根基、不动产绑在一起",
    5: "与子女、恋爱、创作绑在一起", 6: "与劳作、受雇、健康绑在一起（也主被琐事牵住）",
    7: "与伴侣、合作、对手绑在一起", 8: "与他人的钱、风险、危机绑在一起",
    9: "与远行、高等学问、外邦、信念绑在一起", 10: "与事业、名声、上级绑在一起",
    11: "与朋友、贵人、所得的渠道绑在一起",
    12: "与隐退、隐忧、暗损、机构/精神层面绑在一起（多在幕后）",
}
#: 状态 → 修饰语（每一句都能在 P2 的事实里找到对应）
MODIFIER_RETRO = "推进上反复、常回头重来"
MODIFIER_COMBUST = "被更强势的力量盖住，不容易独立表达"
MODIFIER_HARM = "底色吃力，早年尤其明显"
MODIFIER_WEAK = "自身力量不足，要靠他人或制度才能落地"
MODIFIER_STRONG = "本身有力，能主动推动"
MODIFIER_ANGULAR = "落在角宫：事情看得见、来得快"
MODIFIER_CADENT = "落在果宫：事情多在边缘与幕后发生"


@dataclass(frozen=True)
class Topic:
    key: str
    name: str
    houses: tuple[int, ...]          # 主看宫
    background: tuple[int, ...]      # 背景宫（只作参照，不单独下结论）
    natural: tuple[str, ...]         # 自然象征
    ask: str                         # 这个主题在问什么（P1 用）
    ref: str                         # references/09 的锚点（人可读写法）
    falsify: tuple[tuple[str, str], ...]   # (条件键, 改写结论)
    #: v1.8.0：五段式各块的**锚点**（P1 取用神／P2 盘面事实／P3 成色／P4 应期／P5 依据与反证）
    #: 去掉来源出处之后，「这条结论凭什么」只能靠库内指针回答——产物里逐块印锚点，
    #: 由 `lib/anchors.py` 的 `resolve()` 与一致性检查保证「写出来的锚点真的存在」。
    anchors: tuple[tuple[str, str], ...] = ()
    #: v1.8.0（首轮独立审查 S2）：高危主题必须给「并行咨询持牌专业人士」提示
    #: （`references/06` §4.1 A1/A4 标的是**必须**；v1.7.0 的产物里 0 命中）。
    referral: str = ""


#: 主题表——**逐条对应 `references/09` 第四节**（改这里要同步那份文件）
TOPICS: tuple[Topic, ...] = (
    Topic(key="self", name="自身与性情",
          houses=(1,), background=(),
          natural=("Sun", "Moon"),
          ask="体质与性情、人生基调、以及「我是谁」这条线怎么走",
          ref="references/09 · 第三节 3.3（1 宫：问事人自身）",
          anchors=(("P1", "09-3.3"), ("P2", "09-4.0"), ("P3", "07-4.1"),
                   ("P4", "08-3.1"), ("P5", "06-3.1")),
          falsify=(("asc_ruler_retrograde", "性情与行动上反复、内耗"),
                   ("asc_ruler_harm", "体质偏弱或与环境的摩擦大"),
                   ("asc_ruler_combust", "自我被压制、难以独立表达"))),
    Topic(key="wealth", name="求财",
          houses=(2, 11), background=(8, 6),
          natural=("Jupiter", "Venus", "Saturn", "Moon"),
          ask="钱从哪来、能不能到手、到手后守不守得住",
          ref="references/09 · 第四节 4.1（Lilly CA 2 宫章）",
          anchors=(("P1", "09-3.3"), ("P2", "09-4.1"), ("P3", "07-4.1"),
                   ("P4", "08-3.1"), ("P5", "06-3.1")),
          referral="⚠ **本条涉及财务**：以上只是盘象材料，**不构成投资建议**；请同时咨询持牌财务专业人士。",
          falsify=(("ruler_in_loss_houses", "损耗/债务/被拖累"),
                   ("ruler_retrograde", "反复、先得后失"),
                   ("benefic_unconnected", "不得据吉星位置断发财（把象征当承诺）"),
                   ("other_money_no_reception", "财因他人而耗"),
                   ("square_with_reception", "成事但代价大（打赢官司的钱不够本）"))),
    Topic(key="career", name="事业",
          houses=(10,), background=(6, 2, 11),
          natural=("Mars", "Venus"),
          ask="事业/职业的方向、能否显达、升迁的阻力在哪",
          ref="references/09 · 第四节 4.2（Lilly CA《Of the Profession》）",
          anchors=(("P1", "09-3.3"), ("P2", "09-4.2"), ("P3", "07-4.1"),
                   ("P4", "08-3.1"), ("P5", "06-3.1")),
          falsify=(("ruler_weak_no_dignity", "发展受限、以稳定为主（不得断事业高峰）"),
                   ("ruler_retrograde", "升迁延迟、制度性阻力"),
                   ("pay_mismatch", "职位上升但收入不匹配"),
                   ("natural_unconnected", "不得断具体行业名"))),
    Topic(key="love", name="感情",
          houses=(7, 5), background=(1, 10),
          natural=("Venus", "Moon"),
          ask="关系的实质、能否成、成的代价",
          ref="references/09 · 第四节 4.3（Lilly CA CHAP. XLIX）",
          anchors=(("P1", "09-3.3"), ("P2", "09-4.3"), ("P3", "07-4.1"),
                   ("P4", "08-3.1"), ("P5", "06-3.1")),
          falsify=(("no_contact", "无成事机制（无接触管道），不是「缘分尚可」"),
                   ("ruler_retrograde", "对方状况不明/反复（7 宫主逆行，09 §4.3⑦③）"),
                   ("venus_strong_ruler_weak", "氛围浓但关系无承诺"),
                   ("ruler_combust", "对方状况不明/反复"),
                   ("third_party", "有第三人介入或有其他优先事务"))),
    Topic(key="health", name="健康",
          houses=(1, 6), background=(8, 12),
          natural=("Saturn", "Mars"),
          ask="身体的基本盘、易受影响的部位与性质（**不给病名**）",
          ref="references/09 · 第四节 4.4（Lilly CA CHAP. XLIV）",
          anchors=(("P1", "09-3.3"), ("P2", "09-4.4"), ("P3", "07-4.1"),
                   ("P4", "08-3.1"), ("P5", "06-4.1")),
          referral="⚠ **本条涉及健康**：以上只是盘象材料（宫主星／相位／宫位），**不构成医学判断、不给病名**；请同时咨询持牌医生或专业人士。",
          falsify=(("asc_ruler_harm", "体质偏弱、恢复慢"),
                   ("malefic_hits_asc", "急性发作或外伤的倾向"))),
    Topic(key="study", name="学业",
          houses=(9, 3), background=(1, 10),
          natural=("Mercury", "Jupiter"),
          ask="高等学问/进修/师承这条线顺不顺、什么时候有结果",
          ref="references/09 · 第四节 4.9（学业）",
          anchors=(("P1", "09-3.3"), ("P2", "09-4.9"), ("P3", "07-4.1"),
                   ("P4", "08-3.1"), ("P5", "06-3.1")),
          falsify=(("ruler_in_loss_houses", "因犹豫或外部阻碍而推迟"),
                   ("ruler_retrograde", "反复、走了又回头"))),
    Topic(key="family", name="家宅与家庭",
          houses=(4, 10), background=(1, 7),
          natural=("Moon", "Saturn", "Sun"),
          ask="家宅根基、原生家庭与不动产这条线稳不稳",
          ref="references/09 · 第四节 4.11（家宅与家庭）",
          anchors=(("P1", "09-3.3"), ("P2", "09-4.11"), ("P3", "07-4.1"),
                   ("P4", "08-3.1"), ("P5", "06-3.1")),
          falsify=(("ruler_weak_no_dignity", "根基偏弱、以自立或外出成家为主"),
                   ("ruler_retrograde", "居所与家庭关系反复、搬动多"),
                   ("ruler_in_loss_houses", "家事耗神、根基有暗损"))),
    Topic(key="children", name="子女",
          houses=(5, 11), background=(9,),
          natural=("Jupiter", "Venus"),
          ask="子女这条线：缘分厚薄、与子女的关系与成色",
          ref="references/09 · 第四节 4.11（子女）",
          anchors=(("P1", "09-3.3"), ("P2", "09-4.11"), ("P3", "07-4.1"),
                   ("P4", "08-3.1"), ("P5", "06-3.1")),
          falsify=(("ruler_weak_no_dignity", "子女缘偏迟或少、需借外力"),
                   ("ruler_retrograde", "子女线曲折、过程中有反复"),
                   ("benefic_unconnected", "木星与 5 宫无连接 → 不得据吉星断多子"))),
    Topic(key="friends", name="人际与贵人",
          houses=(11, 3), background=(7,),
          natural=("Jupiter",),
          ask="朋友、贵人、社群与「所得渠道」这条线顺不顺",
          ref="references/09 · 第四节 4.11（人际与贵人）",
          anchors=(("P1", "09-3.3"), ("P2", "09-4.11"), ("P3", "07-4.1"),
                   ("P4", "08-3.1"), ("P5", "06-3.1")),
          falsify=(("ruler_weak_no_dignity", "贵人之助有限、多靠自己"),
                   ("ruler_in_loss_houses", "人际耗神、易被暗损"),
                   ("benefic_unconnected", "木星与 11 宫无连接 → 不得断多得贵人"))),
    Topic(key="relocation", name="搬迁与迁移",
          houses=(4, 7), background=(9, 1),
          natural=("Moon", "Saturn"),
          ask="搬迁／迁移／离乡这条线：稳不稳、什么时候动",
          ref="references/09 · 第四节 4.8（搬迁）",
          anchors=(("P1", "09-3.3"), ("P2", "09-4.8"), ("P3", "07-4.1"),
                   ("P4", "08-3.1"), ("P5", "06-3.1")),
          falsify=(("ruler_in_loss_houses", "搬迁反复、原处牵绊重"),
                   ("ruler_retrograde", "动了又回、来回折腾"),
                   ("ruler_weak_no_dignity", "根基弱、更可能离乡"))),
    Topic(key="journey", name="出行与远行",
          houses=(9, 3), background=(1,),
          natural=("Mercury", "Moon"),
          ask="远行／短途／外派这条线顺不顺、什么时候动身",
          ref="references/09 · 第四节 4.7（出行）",
          anchors=(("P1", "09-3.3"), ("P2", "09-4.7"), ("P3", "07-4.1"),
                   ("P4", "08-3.1"), ("P5", "06-3.1")),
          falsify=(("ruler_in_loss_houses", "行程受阻、因故推迟"),
                   ("ruler_retrograde", "走了又回、行程反复"))),
    Topic(key="litigation", name="词讼与争议",
          houses=(7, 1, 10), background=(3,),
          natural=("Mars", "Mercury", "Jupiter"),
          ask="争议／诉讼中双方的态势、能否和解（**只做本命承诺层**）",
          ref="references/09 · 第四节 4.6（词讼）",
          anchors=(("P1", "09-3.3"), ("P2", "09-4.6"), ("P3", "07-4.1"),
                   ("P4", "08-3.1"), ("P5", "06-3.1")),
          referral="⚠ **本条涉及争议／诉讼**：本引擎没有「提问时刻盘」（horary），"
                   "这里只判**本命承诺层**（盘面显示你在争议中通常的态势），"
                   "**不预测具体一场官司的胜负**；实际请咨询持牌律师。",
          falsify=(("ruler_weak_no_dignity", "在争议中处下风、宜和解"),
                   ("no_contact", "两方无接触管道 → 缺乏沟通、久拖难了"),
                   ("ruler_retrograde", "反复缠诉、久拖"))),
    Topic(key="lost", name="失物与寻回",
          houses=(2, 8), background=(),
          natural=("Moon", "Mercury"),
          ask="失物能否寻回、大致往哪找（**只做本命承诺层**）",
          ref="references/09 · 第四节 4.5（失物）",
          anchors=(("P1", "09-3.3"), ("P2", "09-4.5"), ("P3", "07-4.1"),
                   ("P4", "08-3.1"), ("P5", "06-3.1")),
          referral="⚠ **本条涉及失物**：本引擎没有「提问时刻盘」（horary），"
                   "这里只判**本命承诺层**，不针对某一次具体失落给方位；"
                   "具体某一次失物要用 horary（提问时刻盘）另判。",
          falsify=(("ruler_weak_no_dignity", "得回的机会偏小"),
                   ("no_contact", "无接触管道 → 不易自动寻回"))),
)


@dataclass
class Verdict:
    topic: Topic
    p1: list[str] = field(default_factory=list)
    p2: list[str] = field(default_factory=list)
    p3: str = ""
    reading: str = ""                                    # 人生层面的解读句
    strength: str = ""
    p4: list[str] = field(default_factory=list)
    p5_basis: list[str] = field(default_factory=list)
    p5_falsify: list[str] = field(default_factory=list)
    triggered: list[str] = field(default_factory=list)   # 已经触发的反证条件


# ── 基础事实查询 ────────────────────────────────────────────────

def _rows_by_planet(subject) -> dict[str, dict]:
    return {r["planet"]: r for r in dg.essential_rows(subject)}


def _rulers_by_house(subject, frame=None) -> dict[int, dict]:
    return {r["house"]: r for r in dg.house_rulers(subject, frame=frame)}


def _planet_state(subject, name: str, frame=None) -> dict:
    from lib import frames as _fr

    fr = frame or _fr.resolve(subject)
    p = dg._point(subject, name)                       # noqa: SLF001 — 同包内取的原始点位
    row = _rows_by_planet(subject).get(name, {})
    facts = _classical_facts(subject, frame=fr)
    sect_rows = {r["planet"]: r for r in (facts.get("sect") or {}).get("planets", [])}
    ori_rows = {r["planet"]: r for r in (facts.get("ori") or {}).get("rows", [])}
    besieged = set((facts.get("siege") or {}).get("besieged_planets", []))
    sr, orow = sect_rows.get(name, {}), ori_rows.get(name, {})
    h = fr.house_of_point(p)
    return {
        "name": name, "cn": POINT_CN.get(name, name),
        "sign": str(getattr(p, "sign", "")),
        "sign_cn": SIGN_CN.get(str(getattr(p, "sign", "")), str(getattr(p, "sign", ""))),
        "deg": round(dg._pos_in_sign(p), 2),           # noqa: SLF001
        "house": h,
        "angular": dg.angularity(h),
        "retro": bool(getattr(p, "retrograde", False)),
        "levels": row.get("levels", []), "levels_cn": row.get("levels_cn", []),
        "harm": row.get("harm", []),
        "score": row.get("score", 0),
        "tags": dg.accidental_tags(subject, name, frame=fr),
        # v1.12.0：宗派（入派/出派/hayz）、围攻、快慢（Lilly +2/−2）
        "in_sect": sr.get("in_sect"),
        "in_sect_cn": sr.get("in_sect_cn", "—"),
        "hayz": sr.get("hayz"),
        "besieged": name in besieged,
        "motion_cn": orow.get("motion_cn", "—"),
        "orientality_cn": orow.get("orientality_cn", "—"),
        "lilly_speed_points": orow.get("lilly_speed_points", 0.0),
    }


def _strength(state: dict) -> tuple[int, list[str]]:
    """可复核的加减法 → (总分, 分项说明)。"""
    parts, total = [], 0
    for lv in state["levels"]:
        s = _LEVEL_SCORE.get(lv, 0)
        total += s
        parts.append(f"{dg.LEVEL_CN.get(lv, lv)}+{s}")
    for h in state["harm"]:
        s = _HARM_SCORE.get(h, 0)
        total += s
        parts.append(f"{h}{s}")
    ang = _ANGULAR_BONUS.get(state["angular"], 0)
    if ang:
        total += ang
        parts.append(f"{state['angular']}+{ang}")
    if state["retro"]:
        total -= 2
        parts.append("逆行−2")
    tags = "、".join(state["tags"])
    if "燃烧" in tags:
        total -= 2
        parts.append("燃烧−2")
    elif "光束内" in tags:
        total -= 1
        parts.append("光束内−1")
    # v1.12.0（references/11 §3–4、13 §1、07 偶然尊贵表）：宗派、围攻、快慢
    if state.get("hayz") is True:
        total += 1
        parts.append("得宗派hayz+1")
    elif state.get("in_sect") is True:
        total += 1
        parts.append("入派+1")
    elif state.get("in_sect") is False:
        total -= 1
        parts.append("出派−1")
    if state.get("besieged"):
        total -= 2
        parts.append("被两凶夹击−2")
    _sp = float(state.get("lilly_speed_points") or 0)
    if _sp:
        total += int(_sp)
        parts.append(f"{state.get('motion_cn', '')}{_sp:+.0f}")
    return total, parts


def _grade(total: int) -> str:
    if total >= STRONG_AT:
        return "有力"
    if total < WEAK_BELOW:
        return "无力"
    return "中等"


def _aspect_between(subject, a: str, b: str, frame=None) -> dict | None:
    """具名相位事实：实际角距、目标角、偏差和方向分别保存。"""
    if a == b:
        return None
    from lib import frames as _fr
    fr = frame or _fr.resolve(subject)
    if fr.primary_is_whole_sign():
        hit = fr.sign_aspect_between(dg._point(subject, a), dg._point(subject, b))
        if not hit:
            return None
        return {**hit, "aspect_cn": ASPECT_CN.get(hit["aspect"], hit["aspect"]),
                "direction_cn": {"Applying":"入相", "Separating":"出相", "Critical":"临界"}.get(hit["movement"], "临界"),
                "coordinate": "whole_sign"}
    from kerykeion import ChartDataFactory
    for asp in ChartDataFactory.create_natal_chart_data(subject).aspects:
        if {str(asp.p1_name), str(asp.p2_name)} == {a,b}:
            pa,pb=dg._point(subject,a),dg._point(subject,b)
            sep=abs((pa.abs_pos-pb.abs_pos)%360.0)
            sep=min(sep,360-sep)
            figure=float(asp.aspect_degrees)
            mv=fr._movement(pa.abs_pos, pa.speed or 0, pb.abs_pos, pb.speed or 0, figure)
            return {"aspect":str(asp.aspect), "aspect_cn":ASPECT_CN.get(str(asp.aspect),str(asp.aspect)),
                    "figure":figure,"separation":sep,"deviation":float(asp.orbit),
                    "movement":mv,"direction_cn":{"Applying":"入相","Separating":"出相","Critical":"临界"}[mv],
                    "coordinate":"engine_orb"}
    return None


def _aspect_label(hit: dict) -> str:
    """报告展示时不再将角距冒充容许度。"""
    return (f"{hit['aspect_cn']}，实际相距 {hit['separation']:.2f}°，"
            f"偏差 {hit['deviation']:.2f}°，{hit['direction_cn']}；"
            + ("整宫关系，偏差不作为现代容许度门槛" if hit['coordinate']=='whole_sign' else "引擎 orb 口径"))


def _receptions_for(subject, a: str, b: str, frame=None) -> list[str]:
    """a 与 b 之间的接纳：谁接纳谁、哪一档、是否生效（同一颗星不比）。"""
    from lib import frames as _fr

    fr = frame or _fr.resolve(subject)
    if a == b:
        return []
    rc = dg.receptions(subject, frame=fr)
    out = []
    for who, whom in ((a, b), (b, a)):
        lv = dg.reception_levels(subject, located=who, receiver=whom)
        if lv:
            names = "、".join(dg.LEVEL_CN.get(x, x) for x in lv)
            eff = "生效" if any(
                (r["located"], r["receiver"]) == (who, whom) and r.get("operational")
                for group in rc.values() for r in group) else "存在但未生效"
            out.append(f"{POINT_CN.get(who, who)}被{POINT_CN.get(whom, whom)}以{names}接纳（{eff}）")
    return out


# ── 五段式构建 ──────────────────────────────────────────────────

#: 星座基调（照 `references/01` 的核心含义表压成一句话；写断语时要一并带上，
#: 否则「金星在摩羯」只说了位置、没说出质地）
SIGN_TONE = {
    "Ari": "直接、争先、耐不住慢", "Tau": "稳、慢热、重实利",
    "Gem": "灵活、多线并行、重信息", "Can": "护家、情绪先行、重安全感",
    "Leo": "要面子、要主导、重自我表达", "Vir": "讲方法、抠细节、重实用",
    "Lib": "重关系与公平、怕失衡", "Sco": "深沉、要掌控、重底线",
    "Sag": "向外、重信念、要空间", "Cap": "务虚名之外的长线、克制、重制度与资历",
    "Aqu": "抽离、重理与群体、反个人权威", "Pis": "模糊、共情、边界弱",
}


def _sign_tone(sign: str) -> str:
    return SIGN_TONE.get(sign, "")


def _reading(subject, topic: Topic, states: list[tuple[str, dict, str]],
             recs: list[str], has_contact: bool, cusp_sign_cn: str = "",
             shared_ruler: bool = False) -> str:
    """**人生层面的解读句**：写成命理师会说的话，而不是把字段拼起来。

    句法：<主题>：<宫头星座>命主<星> → 落<宫位>宫（该领域）→ 星座质地 → 状态（顺逆/尊贵/宫位性质）
          → 综合一句（能做什么/卡在哪）。每句都能回到 P2 的事实。
    """
    if not states:
        return f"{topic.houses[0]} 宫这条线没有可用的宫主星数据（数据缺失，不下结论）"
    _name, st, why = states[0]
    house_no = st["house"] or 0
    if topic.key == "self":
        # 「自身」= 上升星座 + 命主（宫头星座是上升星座，别写成宫主所在的星座）
        s1 = f"{topic.name}：上升{cusp_sign_cn or st['sign_cn']}，命主{st['cn']}。"
    else:
        s1 = f"{topic.name}：{why}。"
        if topic.houses and topic.houses[0] == 1:
            s1 = f"{topic.name}：身体这条线看上升{cusp_sign_cn}、命主{st['cn']}；"
    s2 = f"{st['cn']}在{st['sign_cn']}{st['deg']}°（{_sign_tone(st['sign'])}），" \
         f"落{house_no}宫——{RULER_IN_HOUSE.get(house_no, '与其它领域纠缠')}。"
    cond = []
    if st["retro"]:
        cond.append("逆行，传统上提示此领域可能需要**反复调整、回头检视**；不能据此推定实际进度落后")
    if st["harm"]:
        cond.append(f"处于{st['harm'][0]}位，底色吃力（越早独立面对越明显）")
    if any("燃烧" in t for t in st["tags"]):
        cond.append("燃烧，容易被更强势的力量压住")
    if st["levels_cn"]:
        cond.append("有" + "＋".join(st["levels_cn"]) + "，本身站得住")
    total, _ = _strength(st)
    grade = _grade(total)
    if grade == "有力":
        cond.append("综合力量**有力**，能自己推动")
    elif grade == "无力":
        cond.append("综合力量**偏弱**，要靠他人、制度或时机")
    else:
        cond.append("综合力量中等，成效取决于持续投入与外部机会")
    if st["angular"] == "角宫":
        cond.append("落角宫：事情摆到明面上、来得快")
    elif st["angular"] == "果宫":
        cond.append("落果宫：多在不显眼处发生，属于幕后与积累型")
    s3 = "；".join(cond) + "。"
    s4 = ""
    if len(states) > 1:
        # 多宫主题（如 健康=1 宫主＋6 宫主、事业=10 宫主＋6/2/11）要把第二条线说出来，
        # 否则不同主题会读成同一段话。
        sec = []
        for _p, sst, swhy in states[1:]:
            sec.append(f"{swhy}，它落{sst['house'] or '—'}宫（{_grade(_strength(sst)[0])}）")
        s4 = "第二条线：" + "；".join(sec) + "。"
    if recs:
        s4 += "关系上：" + "；".join(recs) + "。"
    elif shared_ruler and len(states) > 1:
        # v1.7.0（首轮独立审查 S1）：两宫共主时 `_aspect_between(同一颗星, 自己)` 必然 None，
        # 于是 has_contact=False 走进下面那条分支，写出「上升宫主与主象征星之间没有相位」——
        # 而它们是**同一颗星**（本盘 1 宫头金牛→金星、6 宫头天秤→金星），属自比，判据不适用。
        # P2（`:374`）与 P3（`:428`）早就排除了这种情形，只有这里漏了。
        s4 += ("问事人象征星（上升宫主）与本题**主象征星是同一颗星**（角色重合）——"
               "「没有接触管道」这条判据**不适用**，本项不据此下调"
               "（本题内部其它主星之间的相位见 P2）。")
    elif len(states) > 1 and not has_contact:
        s4 += ("问事人象征星（上升宫主）与本题**主象征星**之间没有相位——"
               "没有接触管道，两条线各自发展（本题内部其它主星之间的相位见 P2）。")
    return s1 + s2 + s3 + s4


def _chief(subject, topic: Topic, frame=None) -> list[tuple[str, str]]:
    """主象征星：主题各宫的宫主星（附「哪一宫头→哪颗」的来路）。"""
    rulers = _rulers_by_house(subject, frame=frame)
    out = []
    for h in topic.houses:
        r = rulers.get(h)
        if r and r.get("classical"):
            out.append((r["classical"],
                        f"{h} 宫头{r.get('sign_cn', '')}→{r.get('classical_cn', '')}"))
    return out


def _asc_ruler(subject, frame=None) -> tuple[str, str]:
    rulers = _rulers_by_house(subject, frame=frame)
    r1 = rulers.get(1, {})
    return (r1.get("classical") or "Sun",
            f"1 宫头{r1.get('sign_cn', '')}→{r1.get('classical_cn', '')}")


def build_topic(subject, topic: Topic, *, start_year: int | None = None,
                end_year: int | None = None, frame=None) -> Verdict:
    from lib import frames as _fr

    fr = frame or _fr.resolve(subject)
    v = Verdict(topic=topic)
    asc_ruler, asc_why = _asc_ruler(subject, frame=fr)
    moon = _planet_state(subject, "Moon", frame=fr)

    # ── P1 取用神 ──
    chief = _chief(subject, topic, frame=fr)
    v.p1 = [f"问的是：{topic.ask}",
            "主看宫位：" + "、".join(f"{h} 宫（{HOUSE_TOPIC_CN.get(h, '')}）" for h in topic.houses),
            "主象征星：" + "；".join(f"{POINT_CN.get(p, p)}（{why}）" for p, why in chief),
            f"问事人一方：上升宫主 {POINT_CN.get(asc_ruler, asc_ruler)}（{asc_why}）＋月亮"
            f"（{moon['sign_cn']} {moon['deg']}°，{moon['house'] or '—'} 宫）"]
    if topic.background:
        v.p1.append("背景参照：" + "、".join(f"{h} 宫（{HOUSE_TOPIC_CN.get(h, '')}）"
                                            for h in topic.background))
    if topic.natural:
        v.p1.append("自然象征：" + "、".join(POINT_CN.get(p, p) for p in topic.natural))

    # ── P2 盘面事实（只列引擎真有的字段）──
    self_topic = bool(chief) and chief[0][0] == asc_ruler and len({p for p, _ in chief}) == 1
    states: list[tuple[str, dict, str]] = []
    for p, why in chief:
        st = _planet_state(subject, p, frame=fr)
        states.append((p, st, why))
        total, parts = _strength(st)
        v.p2.append(
            f"{st['cn']}（{why}）：{st['sign_cn']} {st['deg']}°，{st['house'] or '—'} 宫，"
            f"{'逆行' if st['retro'] else '顺行'}；必然尊贵 {'＋'.join(st['levels_cn']) or '无'}"
            f"／损害 {'＋'.join(st['harm']) or '无'}；偶然 {'、'.join(st['tags']) or '无'}"
            f"；宗派 {st['in_sect_cn']}／{st['orientality_cn']}／{st['motion_cn']}"
            + ("／**被两凶夹击**" if st.get("besieged") else "")
            + f"〔强度 {total:+d} = {' '.join(parts) or '0'} → {_grade(total)}〕")
    # v1.12.0：月亮空亡（references/08 §9.3）——只在主象征星含月亮时提，且只作旁证
    _facts = _classical_facts(subject, frame=fr)
    if (_facts.get("void") or {}).get("is_void_of_course") and any(p == "Moon" for p, _ in chief):
        v.p2.append("月亮空亡：出生时月亮在离开当前星座前不再与其他古典行星形成入相主相位 →"
                    "「事情悬而未决、开始的事难有结果」（references/08 §9.3；作旁证，不单独成结论）")
    asp = _aspect_between(subject, asc_ruler, chief[0][0], frame=fr) if chief else None
    _shared_here = bool(chief) and asc_ruler == chief[0][0]
    if asp and not _shared_here:
        v.p2.append(f"上升宫主 {POINT_CN.get(asc_ruler, asc_ruler)} 与主象征星 "
                    f"{POINT_CN.get(chief[0][0], chief[0][0])}：{_aspect_label(asp)}")
    elif self_topic:
        v.p2.append("（「自身」这条线的象征星就是上升宫主，不需要再跟别人比相位——"
                    "按它自己的尊贵、宫位、顺逆与偶然状态断）")
    elif _shared_here:
        # 两宫共主：拿同一颗星自比没有意义，按 references/09 显式声明判据失效
        v.p2.append(f"上升宫主与主象征星**是同一颗星**（{POINT_CN.get(asc_ruler, asc_ruler)}，"
                    "同星担当两个角色）→「无接触管道」这条判据**不适用**，本项不据此下调")
    else:
        v.p2.append(f"上升宫主 {POINT_CN.get(asc_ruler, asc_ruler)} 与主象征星 "
                    f"{POINT_CN.get(chief[0][0], chief[0][0])} 之间**没有任何相位**"
                    "（古典所谓「无接触管道」）")
    # v1.8.6（回归实测 P0-3）：`has_rec` 要用在后面的成事判定里，所以这里**始终**给 recs 赋值；
    # 两宫共主只是「不比这一对」的正文改法，不影响 has_rec 的口径（那一对本就是同一颗星）。
    recs = _receptions_for(subject, asc_ruler, chief[0][0], frame=fr) if chief else []
    if not self_topic and chief:
        if asc_ruler == chief[0][0]:
            # v1.8.6（回归实测 P0-3）：两宫共主时「自比接纳」没有意义，旧代码返回空表 →
            # 正文却写「两者之间没有接纳」，与盘面（该星与别的行星确有互容）矛盾。
            # 改成：声明该判据不适用，并列出**与该星有关**的实际接纳。
            related: list[str] = []
            for group in dg.receptions(subject).values():
                for r in group:
                    if asc_ruler not in (r.get("located"), r.get("receiver")):
                        continue
                    names = "、".join(r.get("levels_cn") or [])
                    eff = "生效" if r.get("operational") else "存在但未生效"
                    related.append(
                        f"{r.get('located_cn') or r.get('located')}被"
                        f"{r.get('receiver_cn') or r.get('receiver')}接纳"
                        + (f"（{names}，{eff}）" if names else f"（{eff}）"))
            v.p2.append("接纳/互容：上升宫主与主象征星**是同一颗星**（角色重合）→"
                        "「两者之间有没有接纳」这条主张**不适用**；与本盘该星有关的接纳："
                        + ("；".join(dict.fromkeys(related)) if related
                           else "本盘没有涉及它的接纳"))
        else:
            v.p2.append("接纳/互容：" + ("；".join(recs) if recs else "两者之间没有接纳"))
    for p, st, _ in states[1:]:
        total, _parts = _strength(st)
        v.p2.append(f"次要象征 {st['cn']}：{st['sign_cn']} {st['deg']}°，{st['house'] or '—'} 宫"
                    f"；尊贵 {'＋'.join(st['levels_cn']) or '无'}／损害 {'＋'.join(st['harm']) or '无'}"
                    f"；强度 {total:+d} → {_grade(total)}")
    # v1.6.0（C12 / F-21）：**把「本题内部各主星之间的相位」显式列出来**。
    # 审计的活例子：脚本正文写「两象征星之间没有相位」，读者会理解成「两个事项主星之间」
    # 无相位，而 P2 实际判的是「上升宫主金星 与 主象征星水星」；同一张盘里
    # 2 宫主水星 与 11 宫主土星 **是有六合 0.42° 的**。主流程照抄这句就写错了事实，
    # 被独立终审判为 FAIL。所以：措辞点名到星，并把内部相位一并给出。
    if len(chief) > 1:
        inner = []
        for i in range(len(chief)):
            for j in range(i + 1, len(chief)):
                hit = _aspect_between(subject, chief[i][0], chief[j][0], frame=fr)
                if hit:
                    inner.append(f"{POINT_CN.get(chief[i][0], chief[i][0])} {hit['aspect_cn']} "
                                 f"{POINT_CN.get(chief[j][0], chief[j][0])}"
                                 f"（{_aspect_label(hit)}）")
        v.p2.append("本题内部各主星之间的相位：" + ("；".join(inner) if inner else "无"))

    # ── P3 判断 ──
    # ① 先给**人生层面的解读句**（这是「报告」该有的东西）；
    # ② 若主题有两个象征星（如财=2 宫主/11 宫主、感情=1 宫主/7 宫主），再照 §3.4 判「成/不成」。
    main_total, _ = _strength(states[0][1]) if states else (0, [])
    path = asp["aspect_cn"] if asp else None
    has_rec = bool(recs)
    # 两宫共主（1 宫头与本题宫头同主）→ 上面的 `asp` 是「同一颗星自比」，必然 None
    shared_ruler = bool(chief) and asc_ruler == chief[0][0]

    if self_topic:
        # 「自身」这条线没有第二个象征星可比，只按宫主星自身状态断（别拿它跟自己比相位）
        pair_verdict, why = "本条按宫主自身状态断", "自身的象征星就是上升宫主，不存在「两者接触」问题"
    elif path in ("合", "合相"):
        pair_verdict, why = "成（合相，按 Lilly 的「合到精准即算」）", "两象征星以合相趋向一体"
    elif path in ("三合", "六合"):
        pair_verdict = "成" if main_total >= STRONG_AT else "成（需要条件）"
        why = f"存在吉相关系（不自动等于入相或将会成事），主象征星强度 {main_total:+d}（{_grade(main_total)}）"
    elif path in ("刑", "冲"):
        if has_rec:
            pair_verdict, why = "成而有损", "刑冲本主不成，但双方有接纳 → 按「凶相＋互容」改写为成事带代价"
        else:
            pair_verdict, why = "不成", "刑冲且无接纳（Lilly：「刑相成事我极少见到」）"
    elif shared_ruler and len(chief) > 1:
        # v1.6.0（独立终审 S2）：两宫共主（如 1 宫头与 6 宫头同由金星主管）时，
        # 「问事人象征星 vs 主象征星」是拿同一颗星自比 → 必然无相位。
        # `references/09` 要求显式声明该判据失效，**不许据此降级**。
        pair_verdict, why = ("判据不适用",
                             "本题主象征星就是上升宫主（角色重合）——按 `references/09` "
                             "须声明「无接触机制」判据失效，本项不下调")
    elif path is None and len(chief) > 1:
        pair_verdict, why = ("无成事机制",
                             "问事人象征星（上升宫主）与本题主象征星之间无相位——"
                             "没有接触管道，接纳也只是「认识但不来往」")
    else:
        pair_verdict, why = "需条件", "盘面未给出明确的合/三合/六合或刑冲路径"
    if states and states[0][1]["retro"] and pair_verdict.startswith("成") and not self_topic:
        pair_verdict, why = "成而迟/反复", why + "；主象征星逆行 → 过程中有反复与延迟"

    if not self_topic:
        dimension = {"wealth":"收入与积累", "career":"发展动力与代价", "love":"关系支持与磨合",
                     "health":"体质与消耗", "study":"学习资源与投入", "family":"家庭支持与责任",
                     "children":"养育投入与支持", "friends":"人际支持", "relocation":"迁移条件",
                     "journey":"出行条件", "litigation":"争议处理倾向", "lost":"财物管理与寻回倾向"}.get(topic.key, topic.name)
        relation = ("角色重合，相位接触判据不适用" if shared_ruler else
                    "关系有摩擦、需协调" if path in ("刑","冲") else
                    "存在支持关系" if path in ("合","合相","三合","六合") else "缺少直接相位支持")
        pair_verdict = f"{dimension}：{_grade(main_total)}；{relation}"
        why = "宽泛主题只描述资源、阻力与关系条件，不由本命相位裁定某次事件成败"
    v.p3 = pair_verdict
    v.strength = _grade(main_total)
    v.reading = _reading(subject, topic, states, recs,
                         path is not None and not shared_ruler,
                         cusp_sign_cn=(_rulers_by_house(subject, frame=fr).get(topic.houses[0], {})
                                       .get("sign_cn", "")),
                         shared_ruler=shared_ruler)
    v.p5_basis = [f"主象征星强度 {main_total:+d}（门槛：≥{STRONG_AT} 有力、<{WEAK_BELOW} 无力；分项见 P2）"]
    if not self_topic:
        v.p5_basis.append(f"「{pair_verdict}」的判据：{why}")

    # ── P4 应期（必须给区间；尽量两套技法叠加）──
    v.p4 = _timing_lines(subject, topic, start_year=start_year, end_year=end_year, frame=fr)

    # ── P5 反证条件（照各模板第 ⑦ 行）──
    trig = _triggered(subject, topic, states, path, has_rec, asc_ruler, chief, frame=fr)
    for cond, _ in trig:
        v.p5_falsify.append(f"⚠ **已触发**：出现「{_COND_CN.get(cond, cond)}」→ 本条要按此改写")
    known = {c for c, _ in trig}
    for cond, rewrite in topic.falsify:
        if cond in known:
            # v1.8.6：带上**条件键**，让「人话层是否体现该改判」的判据能用确定的词表（见 FALSIFY_KEYWORDS）
            v.p5_falsify.append(f"（已触发〔{cond}〕）{rewrite}")
        else:
            v.p5_falsify.append(f"若出现「{_COND_CN.get(cond, cond)}」则改判为「{rewrite}」")
    v.triggered = [c for c, _ in trig]
    return v


_COND_CN = {
    "ruler_retrograde": "主象征星逆行",
    "ruler_harm": "主象征星落陷/落",
    "ruler_combust": "主象征星燃烧",
    "ruler_in_loss_houses": "主象征星落 6/8/12 宫",
    "ruler_weak_no_dignity": "主象征星无尊贵且落果宫",
    "asc_ruler_retrograde": "上升宫主逆行",
    "asc_ruler_harm": "上升宫主落陷/落",
    "asc_ruler_combust": "上升宫主燃烧",
    "no_contact": "问事人象征星（上升宫主）与主象征星无相位",
    "benefic_unconnected": "吉星与本主题宫位/宫主无任何连接",
    "other_money_no_reception": "他财之宫主入我财之宫且无接纳",
    "square_with_reception": "刑冲但存在接纳",
    "pay_mismatch": "10 宫主吉而 6/2 宫同时受克",
    "natural_unconnected": "行业象征星（火/金）均无力量且与 10 宫无关",
    "venus_strong_ruler_weak": "金星强而 7 宫主弱",
    "third_party": "上升宫主还与其他更强的行星成相",
    "malefic_hits_asc": "凶星刑冲上升或上升宫主",
}


#: v1.8.6（B1 修复）：反证条件键 → **关键词组**。
#: 为什么不用「切汉字串」：改写是人话，天然会换词。原来的 `re.findall(r"[\u4e00-\u9fff]{2,}")`
#: 在原文没有标点时只切出一个整句词元 → 判据退化成「必须逐字抄原句」，
#: 实测把一个**语义正确的改写**判成不合格（子代理实跑报告 B1）。这里改成确定的词表：
#: 「命中任一关键词即算体现」，既确定又不会逼人抄句子。
FALSIFY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "ruler_retrograde": ("逆行", "反复", "回头", "先得后失", "折腾"),
    "ruler_harm": ("落陷", "受损", "偏弱", "吃力", "摩擦"),
    "ruler_combust": ("燃烧", "光束", "盖住", "被压"),
    "ruler_in_loss_houses": ("损耗", "债务", "拖累", "暗损", "第 6", "第 8", "第 12"),
    "ruler_weak_no_dignity": ("无尊贵", "受限", "稳定为主", "不急着", "别断高峰"),
    "square_with_reception": ("代价", "带损", "打得赢", "不够本"),
    "no_contact": ("无接触", "没有接触", "接触管道", "没有相位", "不会自动", "搭桥", "靠自己"),
    "asc_ruler_retrograde": ("逆行", "反复", "内耗", "回头"),
    "asc_ruler_harm": ("偏弱", "摩擦", "体质", "落陷", "受损"),
    "asc_ruler_combust": ("被压制", "燃烧", "压住", "难以独立"),
    "malefic_hits_asc": ("外伤", "急性", "凶星", "冲", "刑"),
    "third_party": ("第三人", "其他优先", "介入", "分心"),
    "venus_strong_ruler_weak": ("氛围", "无承诺", "承诺", "热络"),
    "other_money_no_reception": ("他人的钱", "他财", "无接纳", "耗", "替人"),
    "pay_mismatch": ("不匹配", "受克", "收入", "职位"),
    "benefic_unconnected": ("吉星", "没有连", "不连接", "无关"),
    "natural_unconnected": ("行业", "无力量", "无关", "不得断"),
    "no_dignity_cadent": ("无尊贵", "果宫", "受限"),
}


#: v1.8.6（回归子代理实测 P0-2）：**同一条件在不同主题下改判词不同**。
#: `ruler_in_loss_houses` 在求财模板里是「损耗/债务/被拖累」，在学业模板里是「因犹豫或外部阻碍而推迟」——
#: 只按条件键查词表会把**语义正确**的学业改写判成「没体现」。所以这里按 (主题键, 条件键) 再分一层；
#: 查不到就退回条件级 `FALSIFY_KEYWORDS`（保持兼容）。
FALSIFY_KEYWORDS_BY_TOPIC: dict[tuple[str, str], tuple[str, ...]] = {
    ("wealth", "ruler_in_loss_houses"): ("损耗", "债务", "拖累", "暗损", "替人", "耗", "缩水"),
    ("study", "ruler_in_loss_houses"): ("犹豫", "推迟", "延后", "受阻", "拖", "卡", "反复"),
    ("career", "ruler_in_loss_houses"): ("卡", "审批", "资历", "后台", "幕后", "拖", "推迟"),
    ("love", "ruler_in_loss_houses"): ("拖延", "回避", "推迟", "暗耗", "第三方", "距离"),
    ("self", "ruler_in_loss_houses"): ("损耗", "拖累", "内耗", "消耗", "低潮"),
    ("health", "ruler_in_loss_houses"): ("慢性", "反复", "隐", "拖", "恢复慢", "损耗"),
    ("study", "ruler_retrograde"): ("逆行", "反复", "回头", "延迟", "补考", "重来"),
    ("love", "no_contact"): ("没有管道", "没有连接", "靠主动", "得自己", "不会自动", "无接触"),
    # v1.11.0：新增主题的「已触发改判」词表（各自的改判词与通用词不同）
    ("family", "ruler_in_loss_houses"): ("家事", "耗神", "暗损", "拖累", "牵绊", "根基"),
    ("family", "ruler_retrograde"): ("反复", "搬动", "居所", "回头", "折腾"),
    ("children", "ruler_retrograde"): ("曲折", "反复", "延迟", "绕", "越来"),
    ("friends", "ruler_in_loss_houses"): ("人际", "耗神", "暗损", "拖累", "被暗"),
    ("relocation", "ruler_in_loss_houses"): ("牵绊", "原处", "反复", "拖", "受阻"),
    ("relocation", "ruler_retrograde"): ("来回", "反复", "回头", "折腾", "返"),
    ("journey", "ruler_in_loss_houses"): ("推迟", "受阻", "延后", "卡", "拖"),
    ("journey", "ruler_retrograde"): ("反复", "回头", "来回", "返", "折返"),
    ("litigation", "ruler_retrograde"): ("反复", "久拖", "缠", "延", "拖"),
    ("litigation", "no_contact"): ("无接触", "没有接触", "沟通", "久拖", "管道"),
    ("lost", "no_contact"): ("无接触", "不易", "寻回", "管道", "没有管道"),
}



#: v1.8.7（回归遗留）：**必须首次出现就地解释**的行话。
#: 只收多字技术词——单字的「庙/旺/陷/落」会误伤（「落地」「部落」等），留给术语对照表。
JARGON_NEEDS_GLOSS: tuple[str, ...] = (
    "互容", "接纳", "主星限", "月限", "法达", "太阳弧", "黄道释放", "主限", "次限",
    "容许度", "三分性", "埃及界", "入相", "出相", "劫夺", "精准成相", "共主", "尊贵",
)

def falsify_keywords(topic_key: str, cond: str) -> tuple[str, ...]:
    """取该主题该条件的关键词组（先查二元表，再退回条件级表）。"""
    return FALSIFY_KEYWORDS_BY_TOPIC.get((topic_key, cond)) or FALSIFY_KEYWORDS.get(cond, ())


def _triggered(subject, topic: Topic, states, path, has_rec, asc_ruler, chief,
               frame=None) -> list[tuple[str, str]]:
    """检查哪些反证条件**当前已经成立**（成立的就必须改写，不许装作没看见）。"""
    out: list[tuple[str, str]] = []
    if not states:
        return out
    st = states[0][1]
    if st["retro"]:
        out.append(("ruler_retrograde", ""))
    if st["harm"]:
        out.append(("ruler_harm", ""))
    if any("燃烧" in t for t in st["tags"]):
        out.append(("ruler_combust", ""))
    if st["house"] in (6, 8, 12):
        out.append(("ruler_in_loss_houses", ""))
    if path is None and chief:
        out.append(("no_contact", ""))
    if path in ("刑", "冲") and has_rec:
        out.append(("square_with_reception", ""))
    asc = _planet_state(subject, asc_ruler, frame=frame)
    if asc["retro"]:
        out.append(("asc_ruler_retrograde", ""))
    if asc["harm"]:
        out.append(("asc_ruler_harm", ""))
    if any("燃烧" in t for t in asc["tags"]):
        out.append(("asc_ruler_combust", ""))
    # 只保留该主题模板里列过的条件（别的模板的条件不硬塞）
    allowed = {c for c, _ in topic.falsify}
    return [(c, r) for c, r in out if c in allowed]


def _house_of_sign_wholesign(subject, sign: str, frame=None) -> int:
    """整宫口径：上升星座顺推，sign 是第几宫（与 `timing.profection` 同口径）。

    走 `frames.Frame`（不用 `subject.first_house.sign`）：整宫制下 `first_house`
    就是星座起点、象限制下是上升度数——虽然 `sign` 一样，但**只有一处实现**才不会再分叉
    （本库硬规则 4）。
    """
    from lib import frames as _fr

    fr = frame or _fr.resolve(subject)
    return fr.whole_sign_house_of_sign(sign)


def _cluster_months(months: list[tuple[int, int]]) -> list[str]:
    """把月份列表合并成**连续区间**（不许把 2026-10 与 2028-08 说成一个窗口）。"""
    if not months:
        return []
    ranges, start, prev = [], months[0], months[0]
    for cur in months[1:]:
        if cur[0] * 12 + cur[1] - (prev[0] * 12 + prev[1]) == 1:
            prev = cur
            continue
        ranges.append((start, prev))
        start = prev = cur
    ranges.append((start, prev))
    return [f"{a[0]}-{a[1]:02d}" if a == b else f"{a[0]}-{a[1]:02d} ~ {b[0]}-{b[1]:02d}"
            for a, b in ranges]


def _timing_lines(subject, topic: Topic, *, start_year: int | None,
                  end_year: int | None, frame=None) -> list[str]:
    if start_year is None or end_year is None:
        return ["本产物是**本命盘**，没有流年范围 → 应期需用 `scripts/forecast.py` 取年份；"
                "照 §4.0 P4，本条暂不给时间窗（也不给单点日期）"]
    lines: list[str] = []
    hit_years: list[int] = []
    for year in range(start_year, end_year + 1):
        p = tg.profection(subject, f"{year}-06-01")
        if p["house"] in topic.houses:
            hit_years.append(year)
    if hit_years:
        # v1.6.0（独立终审 S2）：这里点名的是**本题的宫位线**，不是「该年的主星限宫位」。
        # v1.5.0 写「走到第 2 宫这一线」，紧挨着「年主星 木星」，读者会读成
        # 「该年主星限走第 2 宫」——而盘面里 2027 年走的是第 11 宫（木星是 11 宫主）。
        # v1.8.0（首轮独立审查 S1）：**点名实际命中的那一条线**。v1.7.0 写死 `topic.houses[0]`，
        # 于是求财（houses=(2,11)）在 2027 年（走第 11 宫）被写成「命中本题第 2 宫这一线」——
        # 括号里的正确事实救不了前半句的错误指认。现在两边都由 `p["house"]` 决定。
        def _one(y: int) -> str:
            p = tg.profection(subject, f"{y}-06-01")
            which = p["house"]
            if which in topic.houses:
                head = f"命中本题第 {which} 宫这一线"
            else:
                head = f"该年主星限走第 {which} 宫（不在本题主看宫之列，仅作背景）"
            return (f"{y} 年（{head}；该年主星限走第 {which} 宫·{p['lord_cn']}，"
                    f"{p['year_start']}→{p['year_end']}）")
        lines.append("主星限命中：" + "；".join(_one(y) for y in hit_years))

    months: list[tuple[int, int]] = []
    for year in range(start_year, end_year + 1):
        for m in range(1, 13):
            try:
                ml = tg.month_lord(subject, f"{year}-{m:02d}-15")
            except Exception:                      # noqa: BLE001 — 月限算不出就不写
                continue
            if _house_of_sign_wholesign(subject, ml["sign"]) in topic.houses:
                months.append((year, m))
    ranges = _cluster_months(months)
    if ranges:
        lines.append("月限落本主题宫位的区间：" + "、".join(ranges))

    nodes = tg.timing_nodes(subject, start_year, end_year)
    # 太阳弧的命中点用 `natal_cn`（实测：行星名 + 「上升」「天顶」，**没有**宫位名）。
    # 与本主题相关 = 本命点是本主题的宫主星 / 自然象征 / 上升（主题含 1 宫）/ 天顶（含 10 宫）。
    relevant = {dg._point(subject, p) and POINT_CN.get(p, p)          # noqa: SLF001
                for p, _ in _chief(subject, topic, frame=frame)}
    relevant |= {POINT_CN.get(p, p) for p in topic.natural}
    if 1 in topic.houses:
        relevant.add("上升")
    if 10 in topic.houses:
        relevant.add("天顶")
    sa_years = sorted({int(x["year"]) for x in nodes.get("solar_arc", [])
                       if x.get("natal_cn") in relevant})
    if sa_years:
        hits = [x for x in nodes.get("solar_arc", [])
                if x.get("natal_cn") in relevant and int(x["year"]) in sa_years]
        shown = hits[:4]
        text = "；".join(
            f"{int(x['year'])} 年 太阳弧{x['directed_cn']}{x['aspect_cn']}本命{x['natal_cn']}"
            f"（{x['orb']:.2f}°）" for x in shown)
        # v1.8.0（首轮独立审查 S3）：截断必须**声明**（与 05 的「列最近 6 条」同款），
        # 否则读者会以为本主题只有这几条太阳弧接触。
        if len(hits) > len(shown):
            text += (f"——共 {len(hits)} 条，此处列最近的 {len(shown)} 条，"
                     "其余见 `chart-data.json#/timing/solar_arc`")
        lines.append("太阳弧触到本主题的象征点：" + text)

    fd = nodes.get("firdaria")
    if isinstance(fd, list) and fd:
        # v1.8.0（首轮独立审查 S3）：`timing_nodes` 一年一条，**不能只取第一条**——
        # 2026 年有两条（水星段止于 2026-10-02；北交点段 2026-10-02→2029-10-02），
        # 只印第一条会把覆盖窗口后半段的那条整段漏掉。这里按「大期/副期 起止」去重后全印。
        parts, seen = [], set()
        for row in fd:
            key = (row.get("major_cn"), row.get("major_start"), row.get("major_end"),
                   row.get("sub_cn"), row.get("sub_start"), row.get("sub_end"))
            if key in seen:
                continue
            seen.add(key)
            if row.get("sub_cn"):
                parts.append(f"大期 {row.get('major_cn', '')}"
                             f"（{row.get('major_start', '')} ~ {row.get('major_end', '')}）"
                             f"，副期 {row.get('sub_cn', '')}"
                             f"（{row.get('sub_start', '')} ~ {row.get('sub_end', '')}）")
            else:
                # 交点段不分子周期（阿布·马谢尔版口径）——如实写出来，不印空括号
                parts.append(f"大期 {row.get('major_cn', '')}"
                             f"（{row.get('major_start', '')} ~ {row.get('major_end', '')}）"
                             "，**该段不分子周期**（交点无庙宫）")
        lines.append("法达：" + "；".join(parts))
    elif isinstance(fd, dict) and fd.get("major_cn"):
        lines.append(f"法达：大期 {fd.get('major_cn')}"
                     f"（{fd.get('major_start', '')} ~ {fd.get('major_end', '')}）")

    # v1.8.0（首轮独立审查 S2）：高危主题必须给「并行咨询持牌专业人士」提示
    # （`references/06` §4.1 A1/A4 标的是**必须**，而 v1.7.0 的产物里 0 命中）。
    if topic.referral:
        lines.append(topic.referral)

    # 照 `references/08` 的层级规则：**两套技法同指**才算可用窗口
    both = sorted(set(hit_years) & set(sa_years))
    if both:
        # v1.6.0（D10 / F-09）：窗口必须印**起止日期**，不许只印一个年份标签。
        # v1.5.0 印「可用应期窗口：2027 年」，而真实主星限区间是 2026-10-01 → 2027-10-01：
        # 客户照「2027 年」行动会漏掉窗口的前 3 个月（占 25%），且交叉读 05 会看到相反的年份。
        spans = []
        for y in both:
            p = tg.profection(subject, f"{y}-06-01")
            spans.append(f"{p['year_start']}→{p['year_end']}")
        lines.append("→ **年度背景叠加**：" + "、".join(spans)
                     + "（主星限年度背景与太阳弧年度切片同年出现；未计算精确重叠起止，不是整年行动窗口）")
    elif hit_years and ranges:
        lines.append(f"→ 主星限年、月两个层级指到这一线（同一技法）（月限区间 {ranges[0]}），"
                     "**可作应期参考**，但缺第二套独立技法印证")
    elif hit_years or sa_years or ranges:
        lines.append("→ 只有**单套技法**命中：照 `references/08`，单技法信号**不单独**作为应期结论，"
                     "只标「这段时间值得留意」")
    else:
        lines.append(f"{start_year}–{end_year} 内主星限/月限/太阳弧都不触本主题宫位 → "
                     "照 `references/08` 的层级规则，这段时期**不宜就该主题下应期结论**")
    return lines


# ── 渲染 ────────────────────────────────────────────────────────

def _plain(s: str) -> str:
    """报告正文用：去掉 markdown 强调标记（报告是定宽纯文本）。"""
    return s.replace("**", "")


# ── v1.8.1：人话层（**由 LLM 改写，脚本只给槽位与底稿**）─────────────────────
#: 需要人话层的主题（v1.11.0：`TOPICS` 全集都开槽位——每张卡两段，人话层 + 底稿）。
PLAIN_TOPICS: frozenset[str] = frozenset(
    {"self", "wealth", "career", "love", "health", "study",
     "family", "children", "friends", "relocation", "journey", "litigation", "lost"})

#: 改写要求（脚本只陈述**必须包含什么**，不提供句子——句子是解读，属 LLM）
PLAIN_REQUIREMENTS: tuple[str, ...] = (
    "按「一句话结论 → 凭什么 → 什么时候 → 怎么做 → 适用范围与相反条件」五件套写，3–5 段，普通人能读懂",
    "**固定行动段**：每卡必须有一段以 `**能做的方向**：` 开头、下面**每行一条**短建议（≥2 条）；"
    "行动段只放做法，**不要混入不确定/撤回**——那些另起 `**适用范围与相反条件**：` 段",
    "**重点加粗**：每张卡至少 3 处 `**…**`，落在①一句话结论、②关键盘面依据（星/宫/相位/尊贵）、"
    "③可用时间窗或撤回条件；只加粗关键词/短句，不要把整段加粗（判据会提醒少于 3 处）",
    "**判断对象明确**：解释本主题的资源、阻力与关系条件；保留强度与反证，不把宽泛领域写成单次事件成败",
    "**时间精度**：年度背景与切片信号分别说明，未算精确重叠起止不得称行动窗口",
    "**不丢已触发的改判**：P5 里凡标「（已触发〔条件键〕）」的改写结论，人话层必须体现（不得写与它相反的话；判据按 `FALSIFY_KEYWORDS` 查关键词，不必照抄原句）",
    "**不丢转介提示**：底稿里有「持牌…专业人士」句时，人话层必须保留同义提醒",
    "术语解释**不写进正文括号**：正文只在术语首次出现处标 `[n]`（如「尊贵[1]」），卡片末尾另起一行 `**注释**`，"
    "下面逐条列 `- [n] 术语：一句白话`（IEEE 式参考文献）；同一术语全卡只标一次；括号只留给非解释性补充（日期/数值/并列项）。"
    "**必须说明的行话**：互容／接纳／主星限／月限／法达／太阳弧／黄道释放／主限／次限／"
    "容许度／三分性／埃及界／入相／出相／劫夺／精准成相／共主／尊贵。判据会报「括号夹注」与「未按注释说明」",
    "不做行为指令（不说「必须/千万别」）、不渲染恐惧、不给具体事件定论",
    "**范围与相反条件**：引用集中敏感性实算，不重复固定十五分钟撤回模板",
    "可复核性：紧随其后的「底稿」就是证据来源；愿意另附一段「证据」更好，但不强制",
    "**风格与禁语（v1.8.1 定稿，照用户认可的样式）**：像跟本人说话，短句、直给、具体——"
    "① 不写元话语：不解释自己在干什么、不写「白话就是」「（是方向，不是命令）」「本文按…规则」；"
    "② 不引用内部流程：不出现「底稿」「判据」「本库的层级规则」「成色」这类词；"
    "③ 不做抽象铺垫（「性质上更像…而不是…」），直接给结论与事实；"
    "④ 能上具体说法就别用抽象名词（「过手财、钱刚捂热又得花出去」优于「先到手又出去的节奏」）；"
    "⑤ 可用日常比喻，但不得改变事实；⑥ 不用「综上所述/值得一提的是/从这个角度看」这类填充",
)

#: 术语对照（脚本给材料，LLM 改写时用；也是「不许直接抛行话」的执行依据）
TERM_GLOSS: tuple[tuple[str, str], ...] = (
    ("取用神", "这条线该看哪颗星"),
    ("主象征星", "代表这件事的那颗星"),
    ("问事人象征星", "代表「你本人」的那颗星（通常是上升宫主）"),
    ("成色", "本主题的资源、阻力和关系条件"),
    ("强度", "条件够不够（有力 / 中等 / 无力）"),
    ("必然尊贵", "这颗星在自己擅长或受尊重的位置上（庙、旺、三分性、界、面）"),
    ("庙 / 旺 / 三分性 / 界 / 面", "五种「位置好」的等级，庙最好"),
    ("陷 / 落", "处在自己最不舒服的位置（对应旺、庙的反面）"),
    ("燃烧 / 光束内 / 在心", "离太阳太近（会被盖住）／比较近／极近"),
    ("偶然状态", "后天条件：落在什么宫、顺行还是逆行、有没有被压住"),
    ("主星限（年/月）", "古典按年推宫的方法，用来定「哪一年」"),
    ("法达", "把一生切成若干行星掌管的年段"),
    ("太阳弧", "每年推进约 1° 的定向法，用来定「更近的时点」"),
    ("逆行", "视运动倒退：节奏上「反复、回头再做」"),
    ("无接触管道", "两条线之间没有任何角度关系——不会自动成"),
)


def _plain_slot(v: Verdict, *, markdown: bool = True, first: bool = True) -> list[str]:
    """输出「待 LLM 改写」的槽位 + 改写要求 + 术语对照。**不生成任何解读句。**

    v1.8.6（子代理实跑 B8）：改写要求（9 条）+ 术语对照（16 行）原来**每个主题都插一份**，
    早期 6 个主题就是 700 余行重复文本。现在只在**第一节**详列，其余主题给一行指针。
    """
    head = (f"**AI解读**：⛔ 待 LLM 改写（脚本只给底稿与要求，见下）" if markdown
            else "AI解读：⛔ 待 LLM 改写（脚本只给底稿与要求，见下）")
    # 写作指令保留在 skill/runbook，不进入报告正文。
    out = [head, "", "#### 底稿（脚本生成：判据、强度算式与锚点，供改写与复核）" if markdown
           else "【底稿（脚本生成：判据、强度算式与锚点，供改写与复核）】", ""]
    return out


def render(verdicts: list[Verdict], *, markdown: bool = True) -> list[str]:
    """把断语渲染成行。`markdown=True` 给分层交付的 md；`False` 给定宽的报告正文。"""
    L: list[str] = []
    for _idx, v in enumerate(verdicts):
        amap = dict(v.topic.anchors)
        a_line = " · ".join(f"{k} {a}" for k, a in v.topic.anchors)
        plain = v.topic.key in PLAIN_TOPICS
        if markdown:
            L += ["", f"### {v.topic.name}", ""]
            if plain:
                # v1.8.1：脚本只给槽位与底稿；人话层由 LLM 读底稿 + references 规则改写
                L += _plain_slot(v, markdown=True, first=(_idx == 0))
            L += [f"**断语**：{v.reading}", ""]
            L += [f"**成色**：{v.p3}（强度：{v.strength}）"
                  + (f"（锚点 {amap['P3']}）" if amap.get("P3") else ""), ""]
            blocks = [("P1 取用神", v.p1), ("P2 盘面事实", v.p2),
                      ("P4 应期（区间）", v.p4), ("P5 依据与反证", v.p5_basis + v.p5_falsify)]
            for title, items in blocks:
                key = title.split(" ")[0]
                anchor = amap.get(key)
                L += [f"**{title}**" + (f"（锚点 {anchor}）" if anchor else "")]
                L += [f"- {x}" for x in items] + [""]
            # v1.6.0（独立终审 S3）：复核入口必须**真的在这个产物目录里**。
            # v1.5.0 一律写「报告/`_params.json`」，而 forecast/合盘产物**不写** `_params.json`，
            # 用户照这句话去核对只会撞空。改成两条都存在的机器可读文件。
            # v1.7.0（首轮独立审查 S3.5）：**P4 应期不在 `#/params` 里**——它来自
            # `chart-data.json#/timing`（可读版是 `05-应期节点.md`）。原句把一整套 P1–P5 都指到
            # `#/params`+01+04，照它去核对应期只会撞空。
            # v1.8.0：来源出处改成**库内锚点**（`references/NN-x.y`）——库内已无外链与来源列表，
            # 「这条结论凭什么」只能靠锚点回答；锚点由 `lib/anchors.py` 统一解析。
            L += [f"> 锚点：{a_line}。复核入口："
                  f"点位与宫位在 `chart-data.json#/params`；"
                  # v1.8.6（回归实测 C 类）：旧句「强度分在 #/classical」不可核——
                  # 本节印的强度＝本质尊贵−损害＋偶然项（角宫/逆行/燃烧），
                  # 而 `essential[].score` 里还含**互容加分**，两边对不上。
                  f"**强度分**就是本节底稿括号里的加减式（尊贵−损害＋偶然项：角宫/逆行/燃烧）；"
                  f"逐项数值见 `chart-data.json#/classical/essential[].levels`／`harm`／"
                  f"`score_essential_only`（**不含**互容加分——互容在 "
                  f"`#/classical/receptions` 与 `04-宫主星与接纳互容.md` 里另算）；"
                  f"**整宫相位与方向**见 `古典盘/整宫相位表.md`（仅古典/dual）；**引擎相位与方向**在 `chart-data.json#/aspects`"
                  f"（`01-本命盘.md` 印相位但**不印方向**）；宫主星与接纳在 `04-宫主星与接纳互容.md`；"
                  f"**P4 应期**来自 `chart-data.json#/timing`（可读版 `05-应期节点.md`）。"]
        else:
            body = _plain(v.reading)
            if body.startswith(v.topic.name + "："):
                body = body[len(v.topic.name) + 1:]          # 标题已写过主题名，别重复
            L += ["", f"【{v.topic.name}】{body}"]
            if v.topic.key in PLAIN_TOPICS:
                L += [""] + _plain_slot(v, markdown=False, first=(_idx == 0))
            L += [f"  成色：{v.p3}（强度 {v.strength}）"]
            L += [f"  · {_plain(x)}" for x in v.p1]
            L += [f"  · 事实：{_plain(x)}" for x in v.p2]
            L += [f"  · 应期：{_plain(x)}" for x in v.p4]
            L += [f"  · 依据：{_plain(x)}" for x in v.p5_basis]
            L += [f"  · 反证：{_plain(x)}" for x in v.p5_falsify]
            L += [f"  （锚点 {a_line}）"]
    return L


def report_section(subject, *, start_year: int | None = None,
                   end_year: int | None = None, frame=None) -> list[str]:
    """报告正文里那一节【断语】（纯文本，与报告其它段同风格）。"""
    from lib import frames as _fr

    fr = frame or _fr.resolve(subject)
    head = ["", "------------------------------------------------------------------------",
            "  【断语（按 references/09 的五段式生成；每条结论都可回到上面的盘面核对）】"]
    head.append(f"  坐标：{_fr.tradition_cn(fr.tradition)}；"
                f"宫位＝{_house_coordinate_label(fr)}；"
                f"相位＝{'整宫相位（只按星座关系）' if fr.primary_is_whole_sign() else '引擎 orb 相位'}")
    if start_year is not None and end_year is not None:
        head.append(f"  范围：{start_year}–{end_year}（应期用主星限/月限/太阳弧叠加，"
                    "独立技法叠加仅列年度背景，精确窗口需另算）")
    else:
        head.append("  本命盘（应期见 `forecast.py` 的流年产物）")
    return head + render(build(subject, start_year=start_year, end_year=end_year, frame=fr),
                         markdown=False)


def _house_coordinate_label(frame) -> str:
    if frame.primary_is_whole_sign():
        return "整宫制（上升星座起算，自算；与引擎宫位制无关）"
    return f"引擎宫位制（{getattr(frame.subject, 'houses_system_name', '—')}）"


def build(subject, *, start_year: int | None = None, end_year: int | None = None,
          topics: tuple[Topic, ...] | None = None, frame=None) -> list[Verdict]:
    from lib import frames as _fr

    fr = frame or _fr.resolve(subject)
    return [build_topic(subject, t, start_year=start_year, end_year=end_year, frame=fr)
            for t in (topics or TOPICS)]
