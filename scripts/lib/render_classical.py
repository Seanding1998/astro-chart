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
#: 各段的**库内锚点**（v1.8.0）：库内已无外链与来源出处，「这段的依据在哪」靠锚点回答。
#: ⚠ 锚点印在标题**方括号之外**——`product_check` 与冻结基线都按 `【原标题】` 逐字校验，
#: 把锚点塞进标题里会把那段契约字符串改掉（实测会让 forecast 直接 exit 1）。
ANCHOR_HOUSE = "07-3.1"
ANCHOR_TIMING = "08-3.1"
ANCHOR_TEMPLATE = "09-4.10"

#: 报告里最多印几条主限方向（全量可到 200+ 条，报告只印最近的）
PD_PRINT_LIMIT = 6


def _rule(width: int) -> str:
    return RULE_CHAR * width


def _head(title: str, width: int, bracket: bool, anchor: str | None = None) -> list[str]:
    label = f"  【{title}】" if bracket else f"  {title}"
    if anchor:
        label += f"（锚点 {anchor}）"
    return ["", _rule(width), label, _rule(width)]


def house_rulers_block(subject, *, width: int = 66, bracket: bool = False) -> list[str]:
    """宫主星表：宫头星座 →（古典庙主 / 现代守护星）→ 主星落座落宫与状态。"""
    rows = dignity.house_rulers(subject)
    L = _head(TITLE_HOUSE, width, bracket, ANCHOR_HOUSE)
    L.append("  口径：宫主星取「宫头所在星座」的古典庙主；现代守护星仅作说明（断事以古典为准）")
    body = []
    for r in rows:
        # 尊贵与损害合并一栏（终审 🟠2：原来只印尊贵，土星在白羊的「落」显示成「—」）
        dig = "+".join(r["ruler_dignity_cn"] + r["ruler_harm_cn"]) or "—"
        modern = r["modern_cn"] + ("（同）" if r["same_ruler"] else "")
        state = "、".join(r["ruler_accidental"]) or "—"
        body.append([r["house"], r["sign_cn"], r["classical_cn"], modern,
                     r["ruler_sign_cn"], f"{r['ruler_house']}宫", dig, state])
    # v1.8.3：生成端直接输出 Markdown 表格（HTML 渲染成 <table>；纯文本里按显示宽度对齐）
    L += md_table(["宫", "宫头", "古典主星", "现代守护星", "主星落座", "落宫",
                   "主星尊贵/损害", "主星状态"], body, align=["^"] + ["<"] * 7)
    L.append("  说明：主星尊贵/损害按本质尊贵（庙5/旺4/三分性3/界2/面1，埃及界；"
             "陷/落另计并计入总分）；状态按角/续/果宫、逆行、燃烧、太阳光束内（阈值见 references/07）")
    return L


def receptions_block(subject, *, width: int = 66, bracket: bool = False) -> list[str]:
    """接纳与互容：**存在**与**生效**分两栏（R1 调研：生效要求两星之间有相位）。"""
    rc = dignity.receptions(subject)
    bonus = dignity._mutual_bonus(subject)
    L = [""]
    L.append(f"  接纳与互容（互容 {len(rc['mutual'])} 条／单向接纳 {len(rc['one_way'])} 条）"
             f"（锚点 07-5.4）")
    L.append("  口径：接纳「存在」= 落在对方尊贵里；「生效」= 两星之间还有相位（Bonatti/Schoener）")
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


def full_block(subject, *, start_year: int | None = None, end_year: int | None = None,
               width: int = 66, bracket: bool = False,
               include_timing: bool = True) -> list[str]:
    """组装全部新增段落（追加到报告尾部）。"""
    L: list[str] = []
    L += house_rulers_block(subject, width=width, bracket=bracket)
    L += receptions_block(subject, width=width, bracket=bracket)
    if include_timing and start_year is not None and end_year is not None:
        L += timing_block(subject, start_year, end_year, width=width, bracket=bracket)
    L += template_index_block(subject, start_year if include_timing else None,
                              width=width, bracket=bracket)
    return L
