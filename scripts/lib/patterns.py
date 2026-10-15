"""格局检测（v1.8.0）：本命盘的**结构性配置**——本模块是唯一权威。

口径（写死在代码里；`references/格局速查.md` 是它的可读版，编号 **GK-01…GK-08** 一一对应）：

| 编号 | key | 判据（全部以**引擎相位表**为准，不自算角距） |
|---|---|---|
| GK-01 | `grand_trine` | 三颗星两两成**三合**（三点全连） |
| GK-02 | `t_square` | 一组**对分** + 第三颗同时与两端成**刑**（顶点＝受两刑的那颗） |
| GK-03 | `yod` | 两颗星**六合** + 同时与第三颗成**梅花**（顶点＝受两梅花的那颗） |
| GK-04 | `stellium` | 同一**星座**里有 ≥3 颗**十大行星**（凯龙/交点/四轴不计） |
| GK-05 | `intercepted` | 某星座**整体**落在一宫内：12 个宫头没有任何一个落在该座 |
| GK-06 | `mutual_reception` | **双向**接纳（互容）——复用 `lib/dignity.receptions()`，不重算 |
| GK-07 | `angular_contact` | 行星与**上升/天顶**成合相且 orb ≤ **3°**（合轴口径） |
| GK-08 | `unaspected` | 十大行星里，引擎本命相位表中**没有任何条目**的一颗（孤星） |

- `status`：`严格成局`（成员相位最大 orb ≤ **3°**）／`成局`；互容按档位定（庙/旺级互容＝严格成局）。
- `id` 同时就是**锚点**（产物里写 `（GK-01）`，批次 5 登记进 `references/rule-index.md`）。
- **本工具不判**：Jones 图形格局（桶型/火车头/跷跷板…）、合盘跨盘格局（跨盘大三角等）。
  理由是判据在各家之间差异太大，写进报告会变成「看起来专业、其实无法复核」。
- 检测只做**结构判定**，不给含义：含义与失效条件在 `references/格局速查.md`（解读层）。
"""
from __future__ import annotations

from itertools import combinations

from lib import dignity
from lib.engine import CUSP_KEYS
from lib.report import POINT_CN, SIGN_CN

#: 星群/孤星只算十大行星（凯龙、交点、四轴不进——四轴不是「星」，凯龙与交点在传统
#: 星群里更常被单列；这条口径写在 `references/格局速查.md` 里，改这里要同步改它）
PLANETS = ("Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn",
           "Uranus", "Neptune", "Pluto")
#: 引擎点位名 → `subject.model_dump()` 的键
_DUMP_KEY = {"Sun": "sun", "Moon": "moon", "Mercury": "mercury", "Venus": "venus",
             "Mars": "mars", "Jupiter": "jupiter", "Saturn": "saturn",
             "Uranus": "uranus", "Neptune": "neptune", "Pluto": "pluto"}
SIGNS = ("Ari", "Tau", "Gem", "Can", "Leo", "Vir",
         "Lib", "Sco", "Sag", "Cap", "Aqu", "Pis")
SIGN_START = {s: i * 30.0 for i, s in enumerate(SIGNS)}
#: 合轴口径（比引擎的相位容许度紧——「合轴」在古典实务里要求贴得很近）
ANGULAR_ORB = 3.0
#: 「严格成局」阈值
STRICT_ORB = 3.0
AXES = {"Ascendant": "上升", "Medium_Coeli": "天顶"}

_IDS = {"grand_trine": "GK-01", "t_square": "GK-02", "yod": "GK-03", "stellium": "GK-04",
        "intercepted": "GK-05", "mutual_reception": "GK-06", "angular_contact": "GK-07",
        "unaspected": "GK-08"}
_NAMES = {"grand_trine": "大三角", "t_square": "T 三角", "yod": "上帝之指",
          "stellium": "星群", "intercepted": "劫夺宫", "mutual_reception": "互容格局",
          "angular_contact": "合轴", "unaspected": "孤星"}


def _cn(name: str) -> str:
    return POINT_CN.get(name, AXES.get(name, name))


def _item(key: str, members: list[str], *, status: str, orb_max: float | None,
          detail: str) -> dict:
    return {
        "id": _IDS[key],
        "key": key,
        "name_cn": _NAMES[key],
        "members": list(members),
        "members_cn": [_cn(m) for m in members],
        "status": status,
        "orb_max": None if orb_max is None else round(float(orb_max), 4),
        "detail": detail,
    }


def _status(orb_max: float | None) -> str:
    if orb_max is None:
        return "成局"
    return "严格成局" if orb_max <= STRICT_ORB else "成局"


def _positions(subject) -> dict[str, dict]:
    """十大行星的位置（星座/绝对黄经/宫），全部来自引擎 dump。"""
    dump = subject.model_dump()
    out: dict[str, dict] = {}
    for name, k in _DUMP_KEY.items():
        p = dump.get(k)
        if isinstance(p, dict) and p.get("sign"):
            out[name] = {"sign": str(p["sign"]), "abs": float(p.get("abs_pos") or 0.0),
                         "house": p.get("house")}
    return out


# ── 逐项检测 ───────────────────────────────────────────────────────────
def _grand_trine(asp: dict) -> list[dict]:
    out = []
    for tri in combinations(PLANETS, 3):
        hits = [asp.get(frozenset({a, b})) for a, b in combinations(tri, 2)]
        if all(h and h[0] == "trine" for h in hits):
            orb = max(h[1] for h in hits)
            out.append(_item("grand_trine", list(tri), status=_status(orb), orb_max=orb,
                             detail=f"三条三合全连（最宽 {orb:.2f}°）"))
    return out


def _t_square(asp: dict) -> list[dict]:
    out = []
    for tri in combinations(PLANETS, 3):
        for apex in tri:
            others = [x for x in tri if x != apex]
            axis = asp.get(frozenset(others))
            s1 = asp.get(frozenset({apex, others[0]}))
            s2 = asp.get(frozenset({apex, others[1]}))
            if (axis and axis[0] == "opposition" and s1 and s1[0] == "square"
                    and s2 and s2[0] == "square"):
                orb = max(axis[1], s1[1], s2[1])
                out.append(_item("t_square", [apex] + others, status=_status(orb), orb_max=orb,
                                 detail=f"顶点 {_cn(apex)}（受两刑）；对分 {_cn(others[0])}—"
                                        f"{_cn(others[1])}，最宽 {orb:.2f}°"))
    return out


def _yod(asp: dict) -> list[dict]:
    out = []
    for tri in combinations(PLANETS, 3):
        for apex in tri:
            others = [x for x in tri if x != apex]
            base = asp.get(frozenset(others))
            q1 = asp.get(frozenset({apex, others[0]}))
            q2 = asp.get(frozenset({apex, others[1]}))
            if (base and base[0] == "sextile" and q1 and q1[0] == "quincunx"
                    and q2 and q2[0] == "quincunx"):
                orb = max(base[1], q1[1], q2[1])
                out.append(_item("yod", [apex] + others, status=_status(orb), orb_max=orb,
                                 detail=f"顶点 {_cn(apex)}（受两梅花）；底边六合 "
                                        f"{_cn(others[0])}—{_cn(others[1])}，最宽 {orb:.2f}°"))
    return out


def _stellium(pos: dict) -> list[dict]:
    by_sign: dict[str, list[str]] = {}
    for name, p in pos.items():
        by_sign.setdefault(p["sign"], []).append(name)
    out = []
    for sign, members in by_sign.items():
        if len(members) >= 3:
            members = sorted(members, key=lambda n: pos[n]["abs"])
            out.append(_item("stellium", members, status="成局", orb_max=None,
                             detail=f"{SIGN_CN.get(sign, sign)}座 {len(members)} 颗："
                                    + "、".join(_cn(m) for m in members)))
    return out


def _intercepted(subject) -> list[dict]:
    cusps = [float(getattr(subject, k).abs_pos) for k in CUSP_KEYS]
    cusp_signs = [str(getattr(subject, k).sign) for k in CUSP_KEYS]
    out = []
    for sign in SIGNS:
        if sign in cusp_signs:
            continue
        start = SIGN_START[sign]
        for i in range(12):
            a, b = cusps[i], cusps[(i + 1) % 12]
            if ((start - a) % 360.0) < ((b - a) % 360.0):
                sign_cn = SIGN_CN.get(sign, sign)
                out.append(_item("intercepted", [sign], status="成局", orb_max=None,
                                 detail=f"{sign_cn}座整体落在第 {i + 1} 宫"
                                        f"（12 个宫头无一落该座）"))
                out[-1]["sign"] = sign
                out[-1]["house"] = i + 1
                break
    return out


def _mutual_reception(subject) -> list[dict]:
    """互容（**双向**接纳）：`dignity.receptions()` 是按「方向」返回的（A→B 与 B→A 各一条，
    因为两个方向的档位可以不同），而格局是**一对星**——这里按无序对合并，两个方向的档位并集。"""
    merged: dict[frozenset, dict] = {}
    for item in (dignity.receptions(subject).get("mutual") or []):
        pair = frozenset({item["located"], item["receiver"]})
        slot = merged.setdefault(pair, {"levels": [], "levels_cn": [], "aspect": None})
        slot["levels"] += list(item.get("levels") or [])
        slot["levels_cn"] += list(item.get("levels_cn") or [])
        if item.get("aspect_between"):
            slot["aspect"] = item["aspect_between"]
    order = {n: i for i, n in enumerate(PLANETS)}
    order_cn = {c: i for i, c in enumerate(("庙", "旺", "三分性", "界", "面"))}
    out = []
    for pair, slot in merged.items():
        levels = sorted(set(slot["levels"]), key=lambda x: order_cn.get(x, 9))
        cns = sorted(set(slot["levels_cn"]), key=lambda x: order_cn.get(x, 9))
        strict = any(lv in ("domicile", "exaltation") for lv in slot["levels"])
        aspect = slot["aspect"]
        out.append(_item("mutual_reception",
                         sorted(pair, key=lambda n: order.get(n, 99)),
                         status="严格成局" if strict else "成局", orb_max=None,
                         detail="双向接纳，档位 " + "/".join(cns)
                                + (f"；两星成{aspect}相（互容『生效』）" if aspect
                                   else "；两星之间无相位（互容『存在』但不『生效』）")))
    return out


def _angular_contact(asp: dict) -> list[dict]:
    out = []
    for name in PLANETS:
        for axis in AXES:
            hit = asp.get(frozenset({name, axis}))
            if hit and hit[0] == "conjunction" and hit[1] <= ANGULAR_ORB:
                out.append(_item("angular_contact", [name, axis], status="严格成局",
                                 orb_max=hit[1],
                                 detail=f"{_cn(name)} 合{_cn(axis)}，orb {hit[1]:.2f}°"
                                        f"（≤ {ANGULAR_ORB:.0f}° 才判合轴）"))
    return out


def _unaspected(asp: dict, pos: dict) -> list[dict]:
    out = []
    for name in PLANETS:
        if name not in pos:
            continue
        if not any(name in key for key in asp):
            out.append(_item("unaspected", [name], status="成局", orb_max=None,
                             detail=f"{_cn(name)} 在本命相位表里没有任何条目"))
    return out


def detect(subject) -> list[dict]:
    """返回本盘检测到的全部格局（按编号 / 成员稳定排序）。"""
    asp = dignity.natal_aspects(subject)
    pos = _positions(subject)
    items: list[dict] = []
    items += _grand_trine(asp)
    items += _t_square(asp)
    items += _yod(asp)
    items += _stellium(pos)
    items += _intercepted(subject)
    items += _mutual_reception(subject)
    items += _angular_contact(asp)
    items += _unaspected(asp, pos)
    return sorted(items, key=lambda x: (x["id"], "、".join(x["members_cn"])))


def summary(items: list[dict]) -> dict:
    """给机读产物用的小结（`chart-data.json#/patterns` 由 detect() 的原始列表承担）。"""
    by_key: dict[str, int] = {}
    for it in items:
        by_key[it["key"]] = by_key.get(it["key"], 0) + 1
    return {"total": len(items), "by_key": by_key}


def report_block(items: list[dict], *, width: int = 66) -> list[str]:
    """**事实层**文本块（进「完整报告.md」与 `01-本命盘.md`）。

    只写结构事实与判据（谁和谁、多大 orb、什么状态），不写含义——含义属解读层，
    在 `references/格局速查.md`（本块末行给出指针）。
    """
    bar = "-" * width
    lines = ["", bar, f"  格局（引擎检测，共 {len(items)} 项；判据与读法见 references/格局速查.md）",
             bar]
    if not items:
        lines.append("  未检测到本工具定义的格局（大三角／T 三角／上帝之指／星群／劫夺宫／"
                     "互容／合轴／孤星）")
    # v1.8.3：生成端直接输出 Markdown 表格（HTML 渲染成 <table>）
    rows = []
    for it in items:
        who = "、".join(it["members_cn"]) if it["members_cn"] else "—"
        sign = f"{SIGN_CN.get(it['sign'], it['sign'])}座" if it.get("sign") else "—"
        orb = f"{it['orb_max']:.2f}" if it["orb_max"] is not None else "—"
        rows.append([it["id"], it["name_cn"], who, sign, orb, it["status"],
                     it["detail"] or "—"])
    if rows:
        from lib.mdtable import table as md_table
        lines += md_table(["编号", "格局", "成员", "成员星座", "最宽 orb°", "状态", "判据"],
                          rows, align=["^", "<", "<", "^", ">", "^", "<"])
    lines.append("  注：本工具**不判** Jones 图形格局与合盘跨盘格局；格局的读法与失效条件"
                 "见 `references/格局速查.md`")
    # v1.20.0：格局横跨两张盘，必须说清哪一项读哪张——否则读者会拿现代盘去核古典项。
    from lib import frames as _fr

    _t = _fr.get_tradition()
    if _fr.is_whole_sign():
        lines.append("  ⚠ 坐标（两张盘）：**GK-06 互容是古典技法**——它吃的「有没有相位」按**古典盘**"
                     "（整宫相位：同座即合、星座相隔 3/9 即刑，不看度数，见 `04` 段段头）；"
                     "GK-05 劫夺、GK-01/02/03/07 的 orb 与 GK-08 孤星按**现代盘**"
                     "（引擎 orb 相位表）判。**不要跨盘核对同一条**。")
    else:
        lines.append(f"  坐标：{_fr.tradition_cn(_t)}——本块按引擎 orb 相位表判"
                     "（互容的「生效」同此）")
    lines.append("")
    return lines
