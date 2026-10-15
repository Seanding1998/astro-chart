"""古典技法段的渲染（v1.2.0 报告新增段落）。

设计原则（与项目既有约定一致）：

1. **报告只印事实层**：宫主星/状态/接纳互容/应期节点都是可核对的数据；**解读规则不放报告**——
   断语模板全文在 `references/09-断语模板与判断流程.md`（单一权威），报告只印「本盘适用的
   模板索引 + 每个模板的关键点」，避免把通用样板印进个人报告。
2. **段落格式稳定**，便于 `lib/product_check.py` 与测试断言（新增段落必须可机器校验）。
3. **口径必须印出来**，不许藏在代码里：太阳弧用哪种算法与度量空间、法达用哪个版本、
   月限的起算口径、界的体系——这些都在段头写明。
4. **不动旧行**：本模块只产出**追加**的段落，已有段落一个字不改。
"""
from __future__ import annotations

from lib import dignity, timing
from lib.mdtable import table as md_table
from lib.report import pad

RULE_CHAR = "-"
TITLE_HOUSE = "宫主星与接纳互容（古典技法）"
TITLE_TIMING = "应期节点（主星限·月限·法达·太阳弧·ZR·主限）"
TITLE_TEMPLATE = "断语模板索引（模板全文见 references/09）"
#: v1.12.0：把 references/11–14 里「只有判据、没有字段」的几项接上引擎后新增的两段
TITLE_JUDGE = "古典判定（得宗派·生命主·气质）"
TITLE_STRUCTURE = "古典判定（围攻·传光·东西方与速度·月亮空亡）"
#: v1.15.0：行运的留与逆行段（references/03 §4.3）
TITLE_STATION = "留与逆行段（行运）"
#: 各段的**库内锚点**（v1.8.0）：库内已无外链与来源出处，「这段的依据在哪」靠锚点回答。
#: ⚠ 锚点印在标题**方括号之外**——`product_check` 与冻结基线都按 `【原标题】` 逐字校验，
#: 把锚点塞进标题里会把那段契约字符串改掉（实测会让 forecast 直接 exit 1）。
ANCHOR_HOUSE = "07-3.1"
ANCHOR_TIMING = "08-3.1"
ANCHOR_TEMPLATE = "09-4.10"
ANCHOR_JUDGE = "11-3.1 / 12-3.1 / 14-2.1"
ANCHOR_STRUCTURE = "13-1.1 / 13-2.1 / 11-2.1 / 08-9.3"
ANCHOR_STATION = "03-4.3"

#: 报告里最多印几条主限方向（全量可到 200+ 条，报告只印最近的）
PD_PRINT_LIMIT = 6

#: 元素的中文（三分性表的「元素」一栏）
_ELEMENT_CN = {"Fire": "火", "Earth": "土", "Air": "风", "Water": "水"}


def _rule(width: int) -> str:
    return RULE_CHAR * width


# ── v1.20.0：口径声明（坐标系）─────────────────────────────────────

def _coordinate_cn(frame) -> str:
    """本次古典层用的是哪套**宫位**坐标。"""
    if frame.primary_is_whole_sign():
        return "整宫制（上升星座起算，自算；与引擎宫位制无关）"
    return f"引擎宫位制（{getattr(frame.subject, 'houses_system_name', '—')}）"


def _aspect_coordinate_cn(frame) -> str:
    """本次古典层用的是哪套**相位**坐标。"""
    if frame.primary_is_whole_sign():
        return "整宫相位（只按星座关系，不看度数）"
    return "引擎 orb 相位表"


def _coordinate_line(frame) -> str:
    from lib import frames as _fr

    return (f"  坐标：{_fr.tradition_cn(frame.tradition)}；"
            f"宫位＝{_coordinate_cn(frame)}；相位＝{_aspect_coordinate_cn(frame)}")


def _head(title: str, width: int, bracket: bool, anchor: str | None = None) -> list[str]:
    label = f"  【{title}】" if bracket else f"  {title}"
    if anchor:
        label += f"（锚点 {anchor}）"
    return ["", _rule(width), label, _rule(width)]


def house_rulers_block(subject, *, width: int = 66, bracket: bool = False) -> list[str]:
    """宫主星表：宫头星座 →（古典庙主 / 现代守护星）→ 主星落座落宫与状态。"""
    from lib import frames as _fr

    fr = _fr.resolve(subject)
    rows = dignity.house_rulers(subject, frame=fr)
    L = _head(TITLE_HOUSE, width, bracket, ANCHOR_HOUSE)
    L.append("  口径：宫主星取「宫头所在星座」的古典庙主；现代守护星仅作说明（断事以古典为准）")
    # v1.20.0：**宫头取哪套坐标**必须印出来——这正是「拿现代盘套古典」的病灶所在。
    L.append(_coordinate_line(fr))
    body = []
    for r in rows:
        # 尊贵与损害合并一栏（终审 🟠2：原来只印尊贵，土星在白羊的「落」显示成「—」）
        dig = "+".join(r["ruler_dignity_cn"] + r["ruler_harm_cn"]) or "—"
        modern = r["modern_cn"] + ("（同）" if r["same_ruler"] else "")
        state = "、".join(r["ruler_accidental"]) or "—"
        row = [r["house"], r["sign_cn"], r["classical_cn"], modern,
               r["ruler_sign_cn"], f"{r['ruler_house']}宫", dig, state]
        if fr.shows_quadrant_comparison():
            # 双轨对照列：同一颗主星在**象限制**下的落宫（换制会换宫，读者需要能自己核对）
            same = r.get("engine_same_as_primary")
            row.append(f"{r.get('engine_sign_cn', '')}→{r.get('engine_classical_cn', '')}"
                       f"@{r.get('engine_ruler_house')}宫" + ("（同位）" if same else "（换宫）"))
        body.append(row)
    # v1.8.3：生成端直接输出 Markdown 表格（HTML 渲染成 <table>；纯文本里按显示宽度对齐）
    cols = ["宫", "宫头", "古典主星", "现代守护星", "主星落座", "落宫",
            "主星尊贵/损害", "主星状态"]
    if fr.shows_quadrant_comparison():
        cols.append("象限制对照")
    L += md_table(cols, body, align=["^"] + ["<"] * (len(cols) - 1))
    L.append("  说明：主星尊贵/损害按本质尊贵（庙5/旺4/三分性3/界2/面1，埃及界；"
             "陷/落另计并计入总分）；状态按角/续/果宫、逆行、燃烧、太阳光束内（阈值见 references/07）")
    if fr.primary_is_whole_sign():
        L.append("        整宫制下宫头＝该宫所辖星座本身（不是上升度数）；"
                 + ("「象限制对照」列给出引擎宫位制下的宫头星座与主星落宫——"
                    "两套制在**劫夺盘**上会不同，主列一律以整宫为准（references/01 §5.3）"
                    if fr.shows_quadrant_comparison()
                    else "本产物现代段（01-本命盘等）同样按整宫制输出，故不另印象限制对照列"))
    # v1.16.0：三分性主星**落盘到每颗星**（日主/夜主/参与主 + 本盘采用哪一位）
    L.append("  ── 三分性主星（Dorothean；**日盘取日主、夜盘取夜主**，参与主只列不计分）──")
    body = [[r["planet_cn"], r["sign_cn"], _ELEMENT_CN.get(r["element"], r["element"]),
             r["day_cn"], r["night_cn"], r["participating_cn"],
             r["active_cn"], r["role_cn"]] for r in dignity.triplicity_rows(subject)]
    L += md_table(["行星", "星座", "元素", "日主", "夜主", "参与主", "本盘采用", "该星角色"],
                  body, align=["<", "<", "^", "<", "<", "<", "<", "^"])
    L.append(f"    本盘为{'日盘（取日主）' if subject.is_diurnal else '夜盘（取夜主）'}；"
             "「该星角色」＝这颗星在**它所在星座**的三分性表里是日主／夜主／参与主"
             "（与它自己的尊贵档位是两件事）；参与主不进 `score`（references/07 §8.1）")
    return L


def receptions_block(subject, *, width: int = 66, bracket: bool = False) -> list[str]:
    """接纳与互容：**存在**与**生效**分两栏（R1 调研：生效要求两星之间有相位）。"""
    from lib import frames as _fr

    fr = _fr.resolve(subject)
    rc = dignity.receptions(subject, frame=fr)
    bonus = dignity._mutual_bonus(subject)
    L = [""]
    L.append(f"  接纳与互容（互容 {len(rc['mutual'])} 条／单向接纳 {len(rc['one_way'])} 条）"
             f"（锚点 07-5.4）")
    L.append("  口径：接纳「存在」= 落在对方尊贵里；「生效」= 两星之间还有相位（Bonatti/Schoener）"
             "——「生效」按"
             + ("**整宫相位**（同座即合、星座相隔 3/9 即刑，不看度数）判"
                if fr.primary_is_whole_sign() else "**引擎 orb 相位表**判"))
    # v1.8.3：互容/单向接纳改成表格（原先是缩进对齐的定宽行）
    body = []
    for i in rc["mutual"]:
        body.append(["★互容", f"{i['located_cn']}（{i['located_sign_cn']}）", i["receiver_cn"],
                     "+".join(i["levels_cn"]), "+".join(i["returned_levels_cn"]),
                     i["aspect_between"] or "无相位",
                     "生效" if i["operational"] else "只算存在"])
    for i in rc["one_way"]:
        body.append(["单向", f"{i['located_cn']}（{i['located_sign_cn']}）", i["receiver_cn"],
                     "+".join(i["levels_cn"]), "—",
                     i["aspect_between"] or "无相位",
                     "生效" if i["operational"] else "只算存在"])
    if body:
        L += md_table(["类型", "被接纳方", "接纳方", "档位", "回敬", "相位", "是否生效"], body)
    n_op = sum(1 for i in rc["mutual"] + rc["one_way"] if i["operational"])
    n_all = len(rc["mutual"]) + len(rc["one_way"])
    L.append(f"  生效统计：{n_op}/{n_all} 条有相位（生效）；其余只算存在")
    # ⚠ 这一行**必须无条件输出**：product_check 把「Lilly 互容计分」列为必需口径串，
    #   若写成 `if bonus:`，无庙/旺级互容的盘就会缺这行 → 闸门误杀正常产物（终审 🔴1：
    #   实测 1950-11-24 那类盘命中率约 1.7%，chart.py 会自己 exit 1 拒绝交付）。
    if bonus:
        pairs = "、".join(f"{dignity.POINT_CN.get(k, k)}+{v}" for k, v in sorted(bonus.items()))
    else:
        pairs = "本盘无庙/旺级互容（界/面级不计分）"
    L.append(f"  Lilly 互容计分（CA p.115，只庙/旺级）：{pairs}")
    L.append("  提醒：接待会把「客人性质」转移给主人（Bonatti/Dykes）——接纳不止有利，也会污染")
    return L


def timing_block(subject, start_year: int, end_year: int, *,
                 width: int = 72, bracket: bool = True) -> list[str]:
    """应期节点：主星限（含月限）+ 法达 + 太阳弧 + ZR + 主限。"""
    nodes = timing.timing_nodes(subject, start_year, end_year)
    L = _head(TITLE_TIMING, width, bracket, ANCHOR_TIMING)
    L.append("  口径：主星限/月限=**整宫推进**（上升星座顺推，非 Placidus 宫头星座）；"
             "月限生日为起点、年÷12 等分；")
    L.append("        法达=阿布·马谢尔版（交点 70–75，不分子周期）；"
             "太阳弧=真实太阳弧·黄经度量（非 1°/年、非 Naibod）；主限 rate_key=ptolemy")
    L.append(f"  ── 主星限（年界=生日，{start_year}–{end_year}）──")
    pro_rows: list[list[object]] = []
    fd_rows: list[list[object]] = []
    for p in nodes["profection"]:
        m = p["month_lord"]
        # v1.6.0（D10 / F-09）：第一列**直接印起止日期里的起始日**，并且本行已带
        # 「起→止」区间。v1.5.0 这里只印起始**年份**，而 06 用「该年 6 月落在哪个主星限」
        # 给标签，于是同一个主星限在 05 里叫 2025、在 06 里叫 2026 —— 客户照 06 的
        # 「可用应期窗口 2027 年」行动会漏掉窗口前 3 个月（占 25%）。
        note = "—"
        if p.get("cusp_differs"):
            # 劫夺盘：整宫与 Placidus 宫头会给出不同星座 → 必须披露（终审 🔴3）
            note = (f"⚠ 劫夺：Placidus 宫头 {p['engine_cusp_sign_cn']}"
                    f"（主星 {p['engine_cusp_lord_cn']}）与整宫口径不同——本条按**整宫**")
        pro_rows.append([p["year_start"], f"{p['age']} 岁", f"{p['house']} 宫", p["sign_cn"],
                         f"年主星 {p['lord_cn']}", f"{p['year_start']}→{p['year_end']}",
                         f"{m['sign_cn']} {m['lord_cn']}（第 {m['month_index']} 月）", note])
    # v1.8.3：主星限改成表格（列：年界起始/年龄/年宫/星座/年主星/区间/月限/备注）
    L += md_table(["年界起始", "年龄", "年宫", "星座", "年主星", "本年限区间", "月限", "备注"], pro_rows)
    L.append("  ── 法达（主周期 / 子周期）──")
    for f in nodes["firdaria"]:
        fd_note = "—"
        if f.get("major_lord") and "Node" in str(f["major_lord"]):
            fd_note = "⚠ 不分子周期（交点无庙宫）"
        fd_rows.append([f["year"], f.get("major_cn", "—"),
                        f"{f.get('major_start', '')}→{f.get('major_end', '')}",
                        f.get("sub_cn", "—") or "—",
                        f"{f.get('sub_start', '')}→{f.get('sub_end', '')}"
                        if f.get("sub_cn") else "—", fd_note])
    L += md_table(["年", "主周期", "主周期区间", "子周期", "子周期区间", "备注"], fd_rows)
    L.append("  ── 太阳弧（真实太阳弧；orb ≤ 1.0°）──")
    for y, arc in nodes["solar_arc_by_year"].items():
        hits = [c for c in nodes["solar_arc"] if c["year"] == y]
        # v1.6.0（D10 / F-18g）：截断必须**显式声明**。v1.5.0 写「接触 7 条」却只印 6 行，
        # 静默丢了一条（orb 0.8879°），而同一文件的主限段是明写「列最近 6 条」的。
        more = f"（列最近 {min(6, len(hits))} 条，其余见 `chart-data.json#/timing/solar_arc`）" \
            if len(hits) > 6 else ""
        L.append(f"    {y} 年：弧 {arc:.4f}°，接触 {len(hits)} 条{more}")
        if hits[:6]:
            L += ["  " + x for x in md_table(
                ["方向点", "相位", "本命点", "误差°"],
                [[c["directed_cn"], c["aspect_cn"], c["natal_cn"], f"{c['orb']:.4f}"]
                 for c in hits[:6]], align=["<", "<", "<", ">"])]
    zr = timing.zodiacal_releasing(subject, f"{start_year}-06-01")
    L.append(f"  ── 黄道释放 ZR（福点，2 层；本命福点 {zr['lot_sign_cn']}）──")
    L.append(f"    当期一层段落：{_zr_chain(zr['periods'], start_year)}")
    pd = nodes.get("primary_directions") or []
    L.append(f"  ── 主限（rate_key=ptolemy；区间内 {len(pd)} 条，列最近 {min(len(pd), PD_PRINT_LIMIT)} 条，"
             f"其余见 `chart-data.json#/timing/primary_directions`）──")
    # v1.8.3：主限改成表格（日期一律给出，不给「出生后 N 年」让人自己加生日）
    pd_rows = [[r.get("date", "—"), f"{r['years_after_birth']:.2f}",
                r["promissor_cn"], r["significator_cn"], r["aspect_cn"],
                f"{r['arc']:.4f}", "逆向" if r["is_converse"] else "顺向"]
               for r in pd[:PD_PRINT_LIMIT]]
    if pd_rows:
        L += md_table(["日期", "出生后(年)", "推动点", "被推点", "相位", "弧°", "方向"],
                      pd_rows, align=["<", ">", "<", "<", "<", ">", "^"])
    L.append("  说明：以上只给**候选时点**，成事/不成事与怎么取舍按 references/08 的"
             "层级与叠加规则判（主限＞主星限＞返照盘＞行运）")
    return L


def _zr_chain(periods: list, year: int) -> str:
    """取该年所处的 ZR 一层/二层段落。"""
    for p in periods:
        if str(p.get("start", ""))[:4] <= str(year) < str(p.get("end", ""))[:4]:
            head = f"{p['sign']} {p['start']}→{p['end']}"
            for sp in p.get("subperiods", []):
                if str(sp.get("start", ""))[:4] <= str(year) < str(sp.get("end", ""))[:4]:
                    return f"{head} ／ 二层 {sp['sign']} {sp['start']}→{sp['end']}"
            return head
    return "—"


#: 断语模板索引：模板全文在 references/09，这里只写「本盘该看哪些点」
TEMPLATE_KEYS = (
    ("求财", (2, 8, 11), "财帛、共享资源、人脉"),
    ("事业", (10, 6, 1), "事业、工作日常、本人"),
    ("感情", (7, 5, 4), "伴侣、恋爱、家宅"),
    ("健康", (6, 1, 12), "疾厄、身体、隐忧"),
    ("学业", (9, 3), "高等学问、基础学习"),
    ("出行", (9, 3), "远行、短途"),
    ("搬迁", (4, 7), "居所、搬迁与否（4 宫＋7 宫，见 `references/09` §4.8①）"),
    ("词讼", (7, 1, 10), "对方、自身、裁断"),
    ("失物", (2, 8), "财物、小物；**主象征＝月亮**（`references/09` §4.5①，对手宫 8）"),
)


def template_index_block(subject, start_year: int | None = None, *,
                         width: int = 72, bracket: bool = True) -> list[str]:
    """本盘适用的断语模板索引：只给「该看哪些点」，规则全文见 references/09。"""
    rulers = {r["house"]: r for r in dignity.house_rulers(subject)}
    L = _head(TITLE_TEMPLATE, width, bracket, ANCHOR_TEMPLATE)
    L.append("  用法：下面是**本盘的关键点**；模板规则、成败判据、反证条件见 references/09")
    ti_rows = []
    for name, houses, why in TEMPLATE_KEYS:
        parts = []
        for h in houses:
            r = rulers.get(h)
            if not r:
                continue
            parts.append(f"{h}宫头{r['sign_cn']}→{r['classical_cn']}"
                         f"（落{r['ruler_sign_cn']}{r['ruler_house']}宫）")
        ti_rows.append([name, "；".join(parts) or "—", why])
    # v1.8.3：模板索引改成表格（主题 / 本盘该看的点 / 说明）
    L += md_table(["主题", "本盘该看的点", "说明"], ti_rows)
    if start_year is not None:
        pro = timing.profection(subject, f"{start_year}-06-01")
        fd = timing.firdaria(subject, f"{start_year}-06-01")
        # v1.6.0（D10 / F-09）：**印起止日期**，不再只印一个光秃秃的年份标签——
        # 否则与 05 的「起始年」口径打架，读者会以为窗口是日历年而不是生日到生日。
        L.append(f"    主星限 {pro['year_start']}→{pro['year_end']}"
                 f"（{pro['age']} 岁）年主星 {pro['lord_cn']}"
                 f"（{pro['house']}宫 {pro['sign_cn']}）"
                 f"／法达主周期 {fd.get('major_cn', '—')}"
                 f"（子周期 {fd.get('sub_cn', '—')}）——应期叠加见 references/08")
    return L


def _join_cn(items) -> str:
    return "、".join(str(x) for x in items) if items else "无"


def judge_block(subject, *, width: int = 66, bracket: bool = False) -> list[str]:
    """得宗派 / 生命主 / 气质（v1.12.0 新增；判据在 references/11、12、14）。"""
    from lib import classical as cl
    from lib import frames as _fr

    fr = _fr.resolve(subject)
    sect = cl.sect_state(subject, frame=fr)
    alm = cl.almuten(subject)
    log = cl.lord_of_geniture(subject)
    temp = cl.temperament(subject, frame=fr)
    L = _head(TITLE_JUDGE, width, bracket, ANCHOR_JUDGE)
    L.append("  口径：sect＝太阳在地平线上/下（日盘/夜盘）；得宗派三层次＝①行星派系与盘同派"
             "②星座极性同派 ③半球（日派宜在地平线上、夜派宜下），全中为 hayz；")
    L.append("        生命主 Almuten Figuris＝五生命点**必然尊贵**累加（庙5/旺4/三分性3/界2/面1），不含偶然尊贵；")
    L.append("        气质以上升星座定主档、上升主星与日月落座作加重项（**不做**冷热干湿加总分）")
    # v1.20.0：第③层「半球」的判法必须写出来——原先按宫号判（宫号 ∈ 7–12），
    # 那只在象限制成立；整宫制下会把 hayz 判反。
    L.append("        半球判法：**按几何判**——黄经落在「下降点→沿黄道顺行→上升点」弧上＝地平线上，"
             "不按宫号；气质「角宫微调」的角宫按本节坐标取")
    L.append(_coordinate_line(fr))
    if "error" in sect:
        L.append(f"  ⚠ 得宗派判定不可用：{sect['error']}")
    else:
        L.append(f"  ── 得宗派 / 失宗派（{sect['sect']}；派系光体 {sect['sect_light_cn']}；"
                 f"入派吉星 {sect['in_sect_benefic_cn']}；入派凶星 {sect['in_sect_malefic_cn']}）──")
        body = []
        for r in sect["planets"]:
            hayz = ("hayz" if r["hayz"] is True
                    else "不适用（水星）" if r["hayz"] is None else "—")
            body.append([r["planet_cn"], r["planet_sect"], r["sign_cn"], r["sign_polarity"],
                         r["hemisphere"], r["in_sect_cn"], hayz])
        L += md_table(["行星", "派系", "星座", "极性", "半球", "入派/出派", "得宗派"], body,
                      align=["^", "^", "<", "^", "<", "^", "^"])
        L.append(f"    三层全中（hayz）：{_join_cn(sect['hayz_cn'])}；"
                 f"出派：{_join_cn(sect['out_of_sect_cn'])}")
        L.append("    说明：水星无固定派系（随东出/西入），「得宗派」栏对它标不适用；"
                 "失宗派的凶星作加凶信号，出派主象征星所在主题的断语下调一档（references/11 §3–4）")
    if "error" in alm:
        L.append(f"  ⚠ 生命主判定不可用：{alm['error']}")
    else:
        L.append(f"  ── 生命主 Almuten Figuris（生命点：{_join_cn(alm['places_cn'])}）──")
        body = [[s["planet_cn"], f"{s['score']:.1f}", s["rank"]] for s in alm["scores"]]
        L += md_table(["行星", "必然尊贵总分", "名次"], body, align=["<", ">", "^"])
        win = next((s for s in alm["scores"] if s["is_dominant"]), None)
        tail = f"（{win['score']:.1f} 分）" if win else ""
        tie = f"；**并列**：{_join_cn(alm['tie_planets_cn'])}" if alm["tie"] else ""
        L.append(f"    生命主＝{alm['winner_cn']}{tail}{tie}")
        for place, info in alm["per_place"].items():
            got = "、".join(f"{x['planet_cn']} {x['rule_cn']}{x['points']:.0f}"
                            for x in info["items"])
            L.append(f"    {info['place_cn']}：{got}")
        L.append(f"    对照（第二口径）：{log['method']} → {log['leader_cn']}"
                 + (f"；并列 {_join_cn(log['tie_planets_cn'])}" if log.get("tie") else ""))
        L.append("    说明：Almuten 只含必然尊贵、不参与接纳循环；凶星做 Almuten 常见，"
                 "「最有力」不等于「最吉」（references/12 §5）")
    if not temp.get("available", True):
        L.append(f"  ⚠ 气质判定撤回：{temp.get('note', '')}")
    else:
        L.append(f"  ── 气质与体液（主档 {temp['primary_humor']}；{temp['primary_basis']}"
                 + ("；上升在前 15° 内" if temp.get("asc_early") else "") + "）──")
        body = [[p["role_cn"], p["sign_cn"], p["quality"], p["humor"], p["weight"]]
                for p in temp["points"]]
        L += md_table(["取点", "星座", "四质", "体液", "权重"], body)
        L.append(f"    加重项一致：{_join_cn(temp['supporting'])}；不一致：{_join_cn(temp['conflicting'])}")
        ang = [f"{a['planet_cn']}（{a['house']}宫）" for a in temp["angular"]]
        L.append(f"    角宫微调：{_join_cn(ang)}")
        L.append("    说明：气质给「底色」（体质倾向、反应速度、抗压方式），不给病名或事件；"
                 "出生时间不准时上升不可靠 → 只保留日月倾向（references/14 §3）")
        if temp.get("variants"):
            L.append(f"    分歧（各家不一）：{temp['variants']}")
    return L


def structure_block(subject, *, width: int = 66, bracket: bool = False) -> list[str]:
    """围攻 / 传光收光 / 东西方与速度 / 月亮空亡（v1.12.0 新增；判据在 references/13、11、08）。"""
    from lib import classical as cl
    from lib import frames as _fr

    fr = _fr.resolve(subject)
    siege = cl.besiegement(subject, frame=fr)
    light = cl.light_transfer(subject, frame=fr)
    ori = cl.orientality(subject)
    voc = cl.void_of_course(subject)
    L = _head(TITLE_STRUCTURE, width, bracket, ANCHOR_STRUCTURE)
    L.append("  口径：围攻＝被**两颗**凶星从两侧夹住且**无吉星射线**（夹角 ≤7° 为强判）；"
             "传光/收光以**入相位**为前提、只作旁证；")
    # v1.20.0：围攻/传光吃的是哪张相位表必须写出来（古典整宫相位 vs 引擎 orb）
    L.append(f"        相位表：{_aspect_coordinate_cn(fr)}"
             + ("——「在体」＝**同星座**（希腊化的合就是同座，不看度数）、"
                "「在光线」＝成整宫相位" if fr.primary_is_whole_sign()
                else "——「在体」＝黄经 ≤7°、or「在光线」＝引擎相位表有成相"))
    L.append("        东方/西方＝行星黄经相对太阳的位置（东出＝先于太阳东升）；"
             "快慢按与该天体**自身**平均速度比较，Lilly 表 +2/−2（「留」按 −2）；")
    L.append("        月亮空亡＝月亮离开当前星座前不再与其他六颗古典行星形成入相主相位（只算七曜、只算五大主相位）")
    if "error" in siege:
        L.append(f"  ⚠ 围攻判定不可用：{siege['error']}")
    else:
        L.append(f"  ── 围攻（两凶星夹持；{siege['orb_deg']:.0f}° 内为强判；"
                 f"无吉星射线才算围攻）──")
        if siege["besieged"]:
            body = []
            for b in siege["besieged"]:
                east = next((f["planet_cn"] for f in b["flankers"] if f["side"] == "东侧"), "—")
                west = next((f["planet_cn"] for f in b["flankers"] if f["side"] == "西侧"), "—")
                body.append([b["planet_cn"], b["sign_cn"], east, west, b.get("form", "—"),
                             _join_cn([f["planet_cn"] for f in b["relief"]]),
                             b["verdict"]])
            L += md_table(["被围者", "星座", "东侧夹持", "西侧夹持", "形态", "吉星救应", "结论"], body)
            for b in siege["besieged"]:
                bits = []
                if b.get("sect_relief"):
                    bits.append("夹持凶星入派 → 伤害减轻")
                if b.get("sect_escalation"):
                    bits.append("夹持凶星出派 → 严重度升级")
                if bits:
                    L.append(f"    {b['planet_cn']}：{'；'.join(bits)}")
        else:
            L.append("    本盘没有被两颗凶星两侧夹住的行星")
        if siege["aided"]:
            L.append("    被两颗吉星夹住（援助 muawana）："
                     + _join_cn([a["planet_cn"] for a in siege["aided"]]))
        L.append(f"    说明：{siege['note']}；形态＝两侧都在体（体围）／都在光线（光围）／"
                 f"一体一光线（混合围）；sect 缓和与「哪个主题」的读法见 references/13 §1")
        if siege.get("variants"):
            L.append(f"    分歧（各家不一）：{siege['variants']}")
    if "error" in light:
        L.append(f"  ⚠ 传光/收光判定不可用：{light['error']}")
    else:
        L.append("  ── 光的传递 / 收集（以入相位为前提；本命承诺层，只作旁证）──")
        rows = []
        for t in light["translations"]:
            rows.append(["传递", t["carrier_cn"], f"{t['from_cn']}（{t['from_aspect_cn']}）",
                         f"{t['to_cn']}（{t['to_aspect_cn']}）"])
        for c in light["collections"]:
            rows.append(["收集", c["collector_cn"],
                         f"{c['from_cn']}（{c['from_aspect_cn']}）",
                         f"{c['to_cn']}（{c['to_aspect_cn']}）"])
        if rows:
            L += md_table(["类型", "中间星", "从", "到"], rows)
        else:
            L.append("    本盘没有可判定的传递或收集")
        L.append(f"    说明：{light['note']}（references/13 §2–4）")
    if "error" in ori:
        L.append(f"  ⚠ 东西方/速度判定不可用：{ori['error']}")
    else:
        L.append("  ── 东方/西方与速度快慢（太阳为基准；Lilly 表：偏快 +2 / 偏慢 −2）──")
        body = [[r["planet_cn"], r["sign_cn"], r["orientality_cn"],
                 r["sun_distance_cn"], f"{r['speed']:.4f}" if r["speed"] is not None else "—",
                 r["motion_cn"], "是" if r["retrograde"] else "",
                 f"{r['lilly_speed_points']:+.0f}"]
                for r in ori["rows"]]
        L += md_table(["行星", "星座", "相对太阳", "与太阳角距", "日速度", "快慢", "逆行", "速度计分"],
                      body, align=["<", "<", "<", ">", ">", "^", "^", ">"])
        L.append(f"    东方：{_join_cn(ori['oriental_cn'])}；西方：{_join_cn(ori['occidental_cn'])}")
        L.append(f"    偏快：{_join_cn(ori['fast_cn'])}；偏慢：{_join_cn(ori['slow_cn'])}；"
                 f"逆行：{_join_cn(ori['retrograde_cn'])}")
        L.append("    说明：东方/西方按黄经相对太阳判（东出＝先于太阳东升）；太阳本身是基准、不判；"
                 "水星的派系随它东西方定（references/11 §2）")
        if ori.get("lilly_note"):
            L.append(f"    分歧（各家不一）：{ori['moon_variant']}；{ori['lilly_note']}")
    if "error" in voc:
        L.append(f"  ⚠ 月亮空亡判定不可用：{voc['error']}")
    else:
        state = "空亡" if voc["is_void_of_course"] else "未空亡"
        L.append(f"  ── 月亮空亡（出生时刻：**{state}**；月亮在 {voc['moon_sign_cn']}，"
                 f"下一次换座到 {voc['next_sign_cn']} {voc['ingress_local']}）──")
        la = voc["last_aspect"]
        if la:
            L.append(f"    该星座内最后一次入相：{la['planet_cn']} {la['aspect_cn']}"
                     f"（精准 {la['exact_local']}）")
        L.append(f"    空亡窗口：{voc['void_start_local']} → {voc['void_end_local']}"
                 f"（{voc['engine']}）")
        L.append("    说明：空亡＝「不宜启动、事情悬而未决、开始的事难有结果」，问事里尤重；"
                 "流年相位表无入相/出相方向列，**流年产物不得据此判定**（references/08 §9.3）")
    return L


def station_block(subject, start_year: int, end_year: int, events: list | None = None, *,
                  width: int = 72, bracket: bool = True) -> list[str]:
    """留与逆行段（v1.15.0）：顺逆转换点的日期与度数 + 逆行区间 + 落在逆行期内的成相。

    为什么单独一段：`references/03` §4.3 原先只能写中性措辞，因为流年相位表不带顺逆标记。
    这一段把顺逆信息补上——**成相时刻落在哪段逆行区间里，那一次就是逆行过运**。
    """
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo

    from lib import timing as tg
    from lib.report import ASPECT_CN, POINT_CN

    st = tg.stations(start_year, end_year)
    tz = str(getattr(subject, "tz_str", "UTC"))
    try:
        zone = ZoneInfo(tz)
    except Exception:                                  # noqa: BLE001 —— 时区坏了就退回 UTC 并声明
        zone, tz = timezone.utc, "UTC"

    def _local(iso_utc: str) -> str:
        try:
            dt = datetime.fromisoformat(str(iso_utc).replace("Z", "+00:00"))
        except ValueError:
            return str(iso_utc)
        return dt.astimezone(zone).strftime("%Y-%m-%d %H:%M")

    L = _head(TITLE_STATION, width, bracket, ANCHOR_STATION)
    L.append(f"  口径：留＝视运动几乎静止的那一刻（**SR＝由顺转逆、SD＝由逆转顺**）；"
             f"逆行区间＝该行星的 SR→SD；")
    L.append(f"        时刻按盘主时区 {tz} 印出（引擎按 UTC 计算）；"
             f"区间端点被查询范围截断时**不是**真正的留")
    if st["stations"]:
        body = [[_local(s["iso_utc"]), s["planet_cn"], s["type_cn"],
                 f"{s['sign_cn']} {s['degree']:.2f}°"] for s in st["stations"]]
        L.append(f"  ── 留（{start_year}–{end_year}，共 {len(body)} 次）──")
        L += md_table(["日期（当地）", "行星", "类型", "星座 度数"], body,
                      align=["<", "<", "^", "<"])
    else:
        L.append("    区间内没有留")
    if st["periods"]:
        body = [[p["planet_cn"], f"{_local(p['start_utc'])} → {_local(p['end_utc'])}",
                 f"{p['days']:.1f}",
                 "⚠ 端点被区间截断" if (p["start_clipped"] or p["end_clipped"]) else "—"]
                for p in st["periods"]]
        L.append(f"  ── 逆行区间（共 {len(body)} 段）──")
        L += md_table(["行星", "逆行区间（当地）", "天数", "备注"], body,
                      align=["<", "<", ">", "<"])
    if events:
        hits = []
        for e in events:
            raw = e.exact_moment
            dt = raw if isinstance(raw, datetime) else datetime.fromisoformat(
                str(raw).replace("Z", "+00:00"))
            if dt.tzinfo is None:                      # 引擎给的时间可能是裸 UTC
                dt = dt.replace(tzinfo=timezone.utc)
            when_utc = dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            p1_cn = POINT_CN.get(str(e.p1_name), str(e.p1_name))
            if tg.in_retrograde(p1_cn, when_utc, st["periods"]):
                hits.append((dt, e))
        hits.sort(key=lambda t: t[0])
        L.append(f"  落在逆行期内的成相：**{len(hits)}** 条"
                 + (f"（列最近 {min(8, len(hits))} 条，其余见 `流年相位.json`）"
                    if len(hits) > 8 else ""))
        if hits:
            body = [[dt.astimezone(zone).strftime("%Y-%m-%d %H:%M"),
                     POINT_CN.get(str(e.p1_name), str(e.p1_name)),
                     ASPECT_CN.get(str(e.aspect), str(e.aspect)),
                     POINT_CN.get(str(e.p2_name), str(e.p2_name))]
                    for dt, e in hits[:8]]
            L += md_table(["日期（当地）", "流年星", "相位", "本命点"], body)
    L.append("    说明：流年相位表本身**不带顺逆标记**（references/03 §4.3）——把成相时刻对到上面的"
             "逆行区间，就能说清「这一条是顺行那次还是逆行那次」；")
    L.append("          同一相位在区间内出现多次时，仍按**三阶段**读（引入／深化／收束），"
             "**不排名、不指定哪次最强**")
    return L


def full_block(subject, *, start_year: int | None = None, end_year: int | None = None,
               width: int = 66, bracket: bool = False,
               include_timing: bool = True) -> list[str]:
    """组装全部新增段落（追加到报告尾部）。"""
    L: list[str] = []
    L += house_rulers_block(subject, width=width, bracket=bracket)
    L += receptions_block(subject, width=width, bracket=bracket)
    L += judge_block(subject, width=width, bracket=bracket)
    L += structure_block(subject, width=width, bracket=bracket)
    if include_timing and start_year is not None and end_year is not None:
        L += timing_block(subject, start_year, end_year, width=width, bracket=bracket)
    L += template_index_block(subject, start_year if include_timing else None,
                              width=width, bracket=bracket)
    return L
