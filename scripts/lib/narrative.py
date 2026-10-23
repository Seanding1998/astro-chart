"""剖析报告层：把 `lib/verdicts.py` 算出的盘面事实**写成一份读得下去的报告**。

## 为什么要单独一层（用户 2026-10-03 的批评）

> 「我要的断语比你刚刚给我的这个更狠，比如直接点事件、点行业、给吉凶等级，而且断语一定要写得
> 像一份剖析报告，要有报告的感觉，而不是列举一堆类似『依据：金星摩羯 19.69°，9 宫，逆行；
> 必然尊贵 三分性＋界／损害 无〔强度 +3 = 三分性+3 界+2 逆行−2 → 中等〕』这种证据，
> 不是说你不该写证据，是你写的不像人说的话。」

所以：**盘面事实层（`verdicts.py`）负责算，本层负责说**。
- 每个主题写成 4–5 段散文：格局 → 行业点名 → 时间线 → 事件候选 → 吉凶等级＋限度；
- 证据不再铺成条目，而是**融进叙述**，末尾留一行「证据」供核对（保留可证伪性）；
- **吉凶等级**（上／中上／中／中下／下）由可复核的规则算出来，并写出理由。

## 不许编的部分

行业表取自 `references/09` §4.2 的 Lilly 原始清单（11 个星座；**双鱼那格该文件没有**，
所以用座主域并标【推算】）。事件候选由「宫主落宫＋状态＋限族」推出，措辞保留条件，
不写成「必定发生」。健康不点病名（§4.4 禁令）。
"""
from __future__ import annotations

from lib import verdicts as vd

# ── 行业表（`references/09` §4.2 ③ Lilly 原始清单，逐字对应）────────────
INDUSTRY_LILLY = {
    "Ari": "铁匠、制车、牧畜（以及一切要力气与争先的行当）",
    "Tau": "农艺、园艺、谷物（以及土地与实物资产相关）",
    "Gem": "书记、算数、测量、占星、绘画（信息与手艺）",
    "Can": "仆役、用火之业、铁匠、钟表（照护与日用制造）",
    "Leo": "秘书、教师、会计、印刷、政治家（台面上的职位）",
    "Vir": "诗人、演说、乐师、丝绸麻布（精细与表达）",
    "Lib": "外科、药剂、医师、酿酒（与人打交道的专业）",
    "Sco": "牲畜买卖、化学、教士、厨烘（处理「物质转化」的行当）",
    "Sag": "蜡烛、客栈、马医、珠宝、羊毛（远行与异域货）",
    "Cap": "造船、航海、商人（长线经营与重资产）",
    "Aqu": "伶人、歌者、酿酒、鱼商（Lilly 评此宫「多半天资迟钝」）",
    "Pis": "（`references/09` 的 Lilly 表未列此座）按其座主域【推算】：木星——司法、教育、"
           "宗教、外事；海王星——医药、艺术、流体、疗愈",
}

# ── 宫主落宫 → 场域（哪一类「环境」里发生）────────────────────────
FIELD_BY_HOUSE = {
    1: "要亲自出面的一线（个人品牌、独立作业）",
    2: "与钱直接打交道（经营、销售、财务）",
    3: "信息与短途（媒体、教育、同城往来、文书）",
    4: "家宅与不动产（房产、家族事业、居家办公）",
    5: "创作与孩子（内容、教学、娱乐、亲子）",
    6: "劳作与受雇（服务、医护、执行岗、日常运维）",
    7: "与他人配对（合伙、客户、谈判、代理）",
    8: "别人的钱与风险（金融、保险、审计、危机处置）",
    9: "远方与学问（外贸、外派、学术、宗教、跨界）",
    10: "台面与体制（政务、管理、大机构、名声）",
    11: "圈子与贵人（社群、平台、协会、资源中介）",
    12: "幕后与体系（研究、后台、安防、医疗/心理、玄学、公益）",
}

# ── 吉凶等级：可复核的规则 ────────────────────────────────────────
GRADES = ("下", "中下", "中", "中上", "上")


def _grade(subject, topic, states, path, has_rec, triggered) -> tuple[str, list[str]]:
    """吉凶等级 = 主题各主星里**最强的一颗** + 第二颗的加成 + 成事路径 + 反证扣分。

    为什么用「最强的一颗」而不是第一颗：多宫主题（财=2 宫主＋11 宫主、感情=7 宫主＋5 宫主）
    只按第一颗算会低估——Lilly 也是「谁的证据更强以谁为主」。
    """
    totals = [vd._strength(s[1])[0] for s in states] or [0]                     # noqa: SLF001
    best = max(totals)
    why: list[str] = [f"主象征星强度 {totals}（取最强 {best:+d}）"]
    if best >= 8:
        idx = 4
    elif best >= 6:
        idx = 3
    elif best >= 4:
        idx = 2
    elif best >= 2:
        idx = 1
    else:
        idx = 0
    why.append(f"按最强一颗定在「{GRADES[idx]}」")
    if len(totals) > 1 and sorted(totals)[-2] >= 4:
        idx = min(4, idx + 1)
        why.append(f"第二条线也有力（{sorted(totals)[-2]:+d}）→ 上调到「{GRADES[idx]}」")
    shared = _shared_ruler(subject, states)
    if path in ("三合", "六合", "合", "合相"):
        if has_rec:
            idx = min(4, idx + 1)
            why.append(f"两象征星成{path}且有接纳 → 上调到「{GRADES[idx]}」")
    elif path in ("刑", "冲"):
        if has_rec:
            why.append("刑冲但有接纳：成事带代价，等级不变")
        else:
            idx = max(0, idx - 1)
            why.append(f"刑冲且无接纳 → 下调到「{GRADES[idx]}」")
    elif path is None and len(states) > 1 and shared:
        why.append("本题主象征星即上升宫主（两宫共主）→「无接触机制」判据**不适用**，"
                   "本项不下调（`references/09`）")
    elif path is None and len(states) > 1:
        idx = max(0, idx - 1)
        why.append(f"无接触机制 → 下调到「{GRADES[idx]}」")
    for cond in triggered:
        if cond in ("ruler_retrograde", "ruler_combust", "ruler_harm", "ruler_in_loss_houses"):
            idx = max(0, idx - 1)
            why.append(f"反证「{vd._COND_CN.get(cond, cond)}」已触发 → 下调到「{GRADES[idx]}」")
    return GRADES[idx], why


# ── 事件候选（按主题；**按年龄段分层**；带条件，不写成「必定」）──────────
# v1.6.0（D11 / F-16）：v1.5.0 只有一张不分年龄的表，于是 70 岁的客户会读到
# 「开始独立」「跳槽转岗」这类**明显不适用**的候选（审计实测：年龄 70 岁 + 10 宫水瓶·土星
# 主星限，事业/身份类本就不该当主线）。模板不含年龄维度 = 交付可信度直接受损。
# `young`: ≤35 岁；`mid`: 36–59；`senior`: ≥60。缺哪一档就用 `all` 兜底。
EVENTS = {
    "self": {
        "young": ["身份标签变化（换城市/换身份/开始独立）",
                  "精力与体感的起伏（该歇就该歇）"],
        "mid": ["角色重心转移（家庭/事业此消彼长）", "体能与作息的调整期"],
        "senior": ["身份与节奏的再安排（退居二线/换生活方式）",
                   "体能与恢复力的起伏（该歇就歇、别硬扛）"],
    },
    "wealth": {
        "young": ["进项增加（新合约、副业、第一份稳定收入）",
                  "回款与欠款（借出、被拖付）", "大额支出（置产、学费）"],
        "mid": ["进项结构变化（主业外收入、投资回报）",
                "回款与欠款（应收、担保）", "大额支出（置产、子女教育）"],
        "senior": ["退休金/被动收入的调整", "资产处置与传承安排",
                   "医疗与照护类支出", "因他人破财或担保"],
    },
    "career": {
        "young": ["岗位调整（跳槽、转岗、被指派）", "名分落定（入职、转正、签约）",
                  "方向转轨（换行、进修后转岗）"],
        "mid": ["岗位调整（晋升或平调）", "方向转轨（换行、自立门户）",
                "制度性阻力（卡在审批/资历/上头）"],
        "senior": ["角色转换（交棒、顾问化、退居二线）",
                   "制度性阻力（卡在审批/资历/上头）",
                   "以经验变现的安排（讲课、评审、顾问）"],
    },
    "love": {
        "young": ["关系确定（同居、订婚、领证）", "分手或长期冷战", "聚少离多、异地"],
        "mid": ["关系再定位（分工、共同目标、家庭与事业平衡）",
                "聚少离多、异地", "第三方或家里意见介入"],
        "senior": ["陪伴与照护的分工", "家庭内部意见介入",
                   "关系节奏变化（同住/分住、异地探亲）"],
    },
    "health": {
        "young": ["旧疾反复（按星座/星性定部位）", "需要休整（过劳、睡眠、情绪）",
                  "体检类安排"],
        "mid": ["旧疾反复（按星座/星性定部位）", "需要休整（过劳、睡眠、情绪）",
                "体检类安排"],
        "senior": ["旧疾反复（按星座/星性定部位）", "需要休整（睡眠、情绪、体力）",
                   "常规复查与随访安排"],
    },
    "study": {
        "young": ["进修、考证、录取", "搬迁、远行、外派", "申请与手续的反复"],
        "mid": ["进修、考证（职业相关）", "外派、驻场", "申请与手续的反复"],
        "senior": ["系统学习/兴趣进修", "远行、探亲、旅居", "手续与证件类事务"],
    },
    # v1.11.0：新增主题（家宅/子女/人际/搬迁/出行/词讼/失物）——照同一「按年龄段、带条件」的写法
    "family": {
        "young": ["居所变动（搬出、合租、置业起步）", "与原生家庭的关系再定位",
                  "家庭分工与照护安排"],
        "mid": ["置产或换屋", "与父母/手足的责任分担", "家中重大事务（婚育、养老）落地"],
        "senior": ["居所与养老安排", "家产处置与传承", "与子女/亲属的照护分工"],
    },
    "children": {
        "young": ["子女缘分启动（备孕、领养、把心思放到下一代）",
                  "与子女/晚辈的关系定位", "为子女的付出与安排"],
        "mid": ["子女教育与发展安排", "与子女的关系调整（放手或更紧密）",
                "为子女的资源投入"],
        "senior": ["孙辈与大家庭事务", "与子女的相处模式再定", "为后代做的安排"],
    },
    "friends": {
        "young": ["进入新的圈子/社群", "结识关键贵人", "朋友圈的洗牌"],
        "mid": ["人脉带来的机会（合作、引荐）", "团体/平台角色变化", "旧友关系的取舍"],
        "senior": ["社群与同业圈的角色", "互助与照护网络", "老友的离合"],
    },
    "relocation": {
        "young": ["离乡/换城（求学、就业、随迁）", "住所变动", "异地生活适应期"],
        "mid": ["因事业/家庭迁移", "两地生活、置业换址", "回乡或再出发的取舍"],
        "senior": ["迁居养老/随子女", "两地往返", "居所与生活半径的收缩"],
    },
    "journey": {
        "young": ["远行/游学/外派", "频繁出差与短途往返", "证件与行程的手续"],
        "mid": ["工作相关的长途差旅", "探亲与异地往返", "行程的反复与改期"],
        "senior": ["旅居、探亲、远游", "长途出行的安排", "行程受阻与调整"],
    },
    "litigation": {
        "young": ["合同/纠纷类争议", "与人的权利义务摩擦", "和解或走程序"],
        "mid": ["商业/劳务争议", "与机构或强势方的交涉", "久拖后的了结"],
        "senior": ["财产与继承类争议", "与亲属的权利边界", "调解与收尾"],
    },
    "lost": {
        "young": ["失物寻回（多在原处附近/熟人之手）", "财物的小额损失", "账目与凭据的核对"],
        "mid": ["遗失物品的追回", "被拖欠/误置的财物", "单据与合同类失而复得"],
        "senior": ["重要物件/证件的寻回", "财物交接的差错", "物品的清点与归档"],
    },
}


def _age_band(age: int | None) -> str:
    if age is None:
        return "mid"
    return "young" if age <= 35 else ("mid" if age <= 59 else "senior")


def _events_for(topic_key: str, age: int | None) -> list[str]:
    """取事件候选：按年龄段分层（v1.6.0 / F-16）。"""
    table = EVENTS.get(topic_key, [])
    if isinstance(table, dict):
        return list(table.get(_age_band(age), table.get("mid", [])))
    return list(table)                     # 兼容旧结构


def narrative(subject, *, start_year: int | None = None, end_year: int | None = None,
              topics=None) -> list[str]:
    """产出剖析报告正文（纯文本，段落式）。"""
    out: list[str] = []
    _seen_industry: dict[str, str] = {}
    for topic in (topics or vd.TOPICS):
        v = vd.build_topic(subject, topic, start_year=start_year, end_year=end_year)
        states = _states(subject, topic)
        grade, why = _grade(subject, topic, states, _path(subject, topic, states),
                            bool(_recs(subject, topic, states)), v.triggered)
        out += ["", f"══ {topic.name} · 吉凶：{grade} ══", ""]
        out += _para_layout(subject, topic, states, v, grade)
        out += _para_industry(subject, topic, states, seen=_seen_industry)
        out += _para_timeline(subject, topic, v)
        out += _para_events(subject, topic, v, grade, as_of_year=start_year,
                            end_year=end_year)
        out += [f"吉凶依据：{'；'.join(why)}。"]
        out += [f"限度：{_limits(subject, topic, v)}"]
        out += [f"证据：{'；'.join(v.p2[:2])}"]
    return out


# ── 内部：取事实 ────────────────────────────────────────────────
def _states(subject, topic):
    return [(p, vd._planet_state(subject, p), why)                       # noqa: SLF001
            for p, why in vd._chief(subject, topic)]                     # noqa: SLF001


def _asc(subject):
    return vd._asc_ruler(subject)                                        # noqa: SLF001


def _shared_ruler(subject, states) -> bool:
    """本题主象征星是否**就是上升宫主**（两宫共主）。

    v1.6.0（独立终审 S2）：健康题常见——1 宫头与 6 宫头同由金星主管。此时
    `_path()` 会拿「金星 vs 金星」去比相位，必然得 None，于是被当成「无接触机制」降级。
    独立终审点名这是错判：`references/09` 要求这类盘**显式声明该判据失效**（本题
    主象征星就是问事人象征星，不存在「两者接触」问题），不许拿它降级。
    """
    if not states:
        return False
    asc, _ = _asc(subject)
    return bool(asc) and asc == states[0][0]


def _path(subject, topic, states):
    if not states:
        return None
    asc, _ = _asc(subject)
    if asc == states[0][0]:
        return None
    asp = vd._aspect_between(subject, asc, states[0][0])                 # noqa: SLF001
    return asp[0] if asp else None


def _recs(subject, topic, states):
    if not states:
        return []
    asc, _ = _asc(subject)
    return vd._receptions_for(subject, asc, states[0][0])                # noqa: SLF001


def _para_layout(subject, topic, states, v, grade: str) -> list[str]:
    if not states:
        return ["这条线缺宫主星数据，不下结论。"]
    _p, st, why = states[0]
    total, parts = vd._strength(st)                                      # noqa: SLF001
    head = f"{topic.name}这条线，{why}。"
    ang_txt = {"角宫": "落在角宫——这事摆在明面上、来得也快",
               "续宫": "落在续宫——不快不慢，靠积累",
               "果宫": "落在果宫——多在不显眼处发生（幕后、后台、体系内）"}.get(
                   st["angular"], "宫位性质中性")
    body = (f"{st['cn']}落在{st['sign_cn']}{st['deg']}°、第 {st['house'] or '—'} 宫，"
            f"{'逆行' if st['retro'] else '顺行'}"
            f"{'、且处于' + st['harm'][0] + '位' if st['harm'] else ''}——"
            f"{vd._sign_tone(st['sign'])}的底色，{vd.RULER_IN_HOUSE.get(st['house'] or 0, '')}；"
            f"{ang_txt}。")
    # v1.6.0（独立终审 S3）：这句必须与**本节标题的等级**同源。
    # v1.5.0 只按「主象征星强度」判，于是出现了「标题写中下、正文写综合看中等」的自相矛盾
    # （等级还包含第二颗加成、成事路径、反证扣分）。
    tone = ("撑得住，属于能自己推动的类型" if grade in ("上", "中上") else
            "偏弱，得靠他人、制度或时机" if grade in ("下", "中下") else
            "中等，成不成取决于你肯投入多久以及外部机会")
    tail = f"综合看，这条线{tone}（本节等级：{grade}）"
    if v.reading and "关系上：" in v.reading:
        tail += "；" + v.reading.split("关系上：", 1)[1].rstrip("。")
    if v.p3 not in ("本条按宫主自身状态断",) and "成" in v.p3:
        tail += f"；与问事人的关系判定为「{v.p3}」"
    # v1.8.6（子代理实跑 C6）：陷/落只提示「要靠外部条件与相位补足」，**不是吉凶判决**
    # （`references/01` §3.4 明写；旧输出里多个主题只因主象征星落陷就从「中上」掉到「下」）。
    harm_note = ""
    if any(p.startswith(("陷", "落")) for p in parts):
        harm_note = "；「陷/落」只说明这条线要借外部条件与相位补足，不等于判决，别当结论看"
    return [head + body + tail + "。",
            f"（盘面依据：{' '.join(parts) if parts else '无尊贵/损害加减项'} → {total:+d}{harm_note}）"]



#: v1.8.6（子代理实跑 C2）：Lilly 的行业表是 **1647 年**的行当名，直接甩给现代读者用不上。
#: 这里给一层**折算参考**（只对表里真出现过的词），并在正文里声明「不要逐字对号」。
MODERN_HINT = {
    "蜡烛": "照明/能源/耗材", "客栈": "酒店/餐饮", "马医": "兽医/宠物医疗",
    "珠宝": "珠宝/奢侈品", "羊毛": "纺织/服装", "伶人": "文娱/演出", "歌者": "音乐/内容",
    "酿酒": "食品饮料", "鱼商": "水产/贸易", "药剂": "医药/化工", "铁匠": "金属加工/制造",
    "造船": "船舶/海洋工程", "航海": "航运/物流", "仆人": "家政/服务", "仆役": "家政/服务",
    "会计": "财会/金融", "印刷": "出版/传媒", "绘画": "设计/视觉", "钟表": "精密制造",
    "化学": "化工/材料", "牧畜": "农业/畜牧", "谷物": "农业/食品", "丝绸麻布": "纺织/服装",
    "外科": "医疗/器械", "诗人": "写作/内容", "演说": "传播/公关", "测量": "测绘/工程",
}


def _modern_hint(text: str) -> str:
    """把 Lilly 表里的旧行当折成现代行业（命中才给，不硬凑）。"""
    hits = [f"{k}→{v}" for k, v in MODERN_HINT.items() if k in text]
    return ("；现代折算参考：" + "、".join(hits[:5])) if hits else ""

def _para_industry(subject, topic, states, *, seen: dict[str, str] | None = None) -> list[str]:
    if topic.key not in ("career", "wealth", "study") or not states:
        return []
    _p, st, _why = states[0]
    ind = INDUSTRY_LILLY.get(st["sign"], "（该座无行业清单）")
    field = FIELD_BY_HOUSE.get(st["house"] or 0, "")
    mars = vd._planet_state(subject, "Mars")                             # noqa: SLF001
    venus = vd._planet_state(subject, "Venus")                           # noqa: SLF001
    mt, _ = vd._strength(mars)                                           # noqa: SLF001
    vt, _ = vd._strength(venus)                                          # noqa: SLF001
    # v1.6.0（D11 / F-15）：**火金强度相等时不给行业定性**。
    # v1.5.0 硬造了一个「火金相当所主的行当」并配上三组行业词，在求财/事业/学业三条线里
    # 逐字重复三次；而这正是「不许给无依据断语」的反面——`references/09 §4.2` 的决断条件
    # （取较有力的一颗）在相等时**不成立**，那就该如实说「不成立」，而不是编一个。
    # v1.8.6（子代理实跑 C2）：这里其实是**两条独立输入**，旧文案把它们混成一条，
    # 于是「照 Lilly 表是蜡烛/客栈/马医」被当成「按火金规则定的方向」（方法链断裂）。
    # 现在分开写清：① 星座 → 行业清单（Lilly 1647 表）；② 火/金强度 → 行业**性质**。
    # v1.8.7（回归遗留）：同一星座的清单**只印一次**——求财/事业/学业常同宫主同星座，
    # 旧输出把同一份 1647 行当表逐字印三遍。第二次起改成指路，不再重复。
    owner = (seen or {}).get(st["sign"])
    if owner:
        line_sign = (f"行业清单（**{st['sign_cn']}**）：与「{owner}」一节同一个星座，"
                     "照的是同一份 Lilly 星座表——**不重复印**，去那一节看，"
                     "下面的「性质」与「场域」按本题另算。")
    else:
        line_sign = (f"行业清单（**只看宫主星座**，与火金无关）：{st['sign_cn']} → 照 Lilly 的"
                     f"星座行业表是「{ind}」{_modern_hint(ind)}"
                     "——那是 1647 年的行当名，**不要逐字对号**，跟下面「性质」合起来看。")
        if seen is not None:
            seen[st["sign"]] = topic.name
    if mt == vt:
        return [line_sign,
                f"行业性质：本盘火金相当（火星 {mt:+d}、金星 {vt:+d}）——"
                f"`references/09 §4.2` 的决断条件（取较有力的一颗）**不成立**，"
                "因此**不作行业定性**；宫主落第 "
                f"{st['house'] or '—'} 宫，场域偏「{field}」可作参考，"
                "最终方向请结合现实履历与技能判断。"]
    stronger = "火星" if mt > vt else "金星"
    return [line_sign,
            f"行业性质（按 `references/09 §4.2` 取火/金较有力的一颗）："
            f"火星 {mt:+d}、金星 {vt:+d} → 取**{stronger}**为先，性质偏"
            + ("金融、美学、材料、服务类" if stronger == "金星" else "工程、器械、纪律性、竞争性")
            + "。",
            f"→ 三条合起来看的可点名方向：星座表「{ind.split('（')[0]}」× 场域「"
            f"{field.split('（')[0]}」× 性质「{'金星类' if stronger == '金星' else '火星类'}」。"
            + ("十宫主落十二宫，出头靠外部触发，平时更适合研究与后台。" if st["house"] == 12 else "")]


def _para_timeline(subject, topic, v) -> list[str]:
    if not v.p4:
        return []
    lines = [f"时间线：{v.p4[0]}"]
    lines += [f"　　{x}" for x in v.p4[1:]]
    windows = [x for x in v.p4 if "可用应期窗口" in x]
    if windows:
        lines.append("　　这一段是**可以动手的窗口**（两套技法同指）；其余时间只作观察。")
    else:
        lines.append("　　注意：本区间没有「两套同指」的窗口，只标值得留意的时段。")
    return lines


def _birth_date(subject) -> tuple[int, int, int] | None:
    """出生年月日（取不到返回 None）。v1.8.8：年龄必须按**真实生日**算，不能只减年份。"""
    try:
        s = str(subject.iso_formatted_local_datetime)[:10]
        return int(s[:4]), int(s[5:7]), int(s[8:10])
    except (AttributeError, ValueError, TypeError, IndexError):
        return None


def _age_on(subject, year: int | None, month: int = 1, day: int = 1) -> int | None:
    """主体在 `<year>-<month>-<day>` 当天的**实岁**（没过生日就还没长一岁）。"""
    bd = _birth_date(subject)
    if bd is None or year is None:
        return None
    by, bm, bday = bd
    return year - by - (1 if (month, day) < (bm, bday) else 0)


def _subject_age(subject, as_of_year: int | None = None) -> int | None:
    """主体在某年的年龄（`as_of_year` 为空时按今年）。取不到就返回 None → 用 mid 档兜底。"""
    from datetime import date as _date
    return _age_on(subject, as_of_year or _date.today().year, 7, 1)


#: 年龄档的中文名（给读者看）
_BAND_CN = {"young": "≤35 岁档", "mid": "36–59 岁档", "senior": "≥60 岁档"}


def _para_events(subject, topic, v, grade, as_of_year: int | None = None,
                 end_year: int | None = None) -> list[str]:
    """事件候选：按**各段实际年龄**取档（v1.8.6 / 子代理实跑 C3）。

    旧实现只按 `start_year` 的年龄取一次档：34→37 岁的区间里，2028 年那几段仍在说
    「第一份稳定收入」「入职、转正、签约」——对 36–37 岁不适用。现在跨档时**分段给**。
    """
    # v1.8.8（验收跑盘实测）：区间起点/终点各按真实生日算年龄——「日历年相减」会整体早一岁
    # （1991-11-23 出生的人在 2027 年仍 35 岁，直到 2027-11-23 才满 36）。
    age0 = _age_on(subject, as_of_year, 1, 1)
    age1 = _age_on(subject, end_year, 12, 31) if end_year else _subject_age(subject, as_of_year)
    band0, band1 = _age_band(age0), _age_band(age1)
    tone = ("最可能发生的是" if grade in ("中上", "上", "中") else "更可能先遇到的是")
    if v.p3 in ("不成", "无成事机制"):
        tone = "先别指望成事，这段时间更可能出现"
    cond = "（若主象征星继续逆行/落弱宫，则偏向后一类）" if any(
        "逆行" in x or "落" in x for x in v.p2[:1]) else ""
    early = _events_for(topic.key, age0)
    if not early:
        return []
    if band0 == band1 or age0 is None or age1 is None:
        return [f"事件候选：{tone}——" + "；".join(early[:3]) + f"。{cond}"]
    # 跨档：边界取**生日当天**（满 36 岁那年），两段都给出准确日期
    late = _events_for(topic.key, age1)
    bd = _birth_date(subject)
    if bd is None or not late or as_of_year is None or end_year is None:
        return [f"事件候选：{tone}——" + "；".join(early[:3]) + f"。{cond}"]
    from datetime import date as _date, timedelta as _td
    by, bm, bday = bd
    boundary_year = by + 36 if band0 == "young" else by + 60
    boundary = _date(boundary_year, bm, bday)
    if not (_date(as_of_year, 1, 1) < boundary <= _date(end_year, 12, 31)):
        return [f"事件候选：{tone}——" + "；".join(early[:3]) + f"。{cond}"]
    prev_day = boundary - _td(days=1)
    return [
        f"事件候选（**{as_of_year}-01-01 – {prev_day.isoformat()}**，{_BAND_CN[band0]}）："
        f"{tone}——" + "；".join(early[:3]) + f"。{cond}",
        f"事件候选（**{boundary.isoformat()} – {end_year}-12-31**，{_BAND_CN[band1]}）："
        + "；".join(late[:3]) + f"。{cond}",
    ]


def _limits(subject, topic, v) -> str:
    bits = []
    if topic.key == "health":
        bits.append("只给部位与性质，**不点病名**（`references/09` §4.4 禁令）")
    if topic.key in ("litigation", "lost"):
        # v1.11.0：这两条本质是 horary（需「提问时刻盘」），本引擎没有该模式——
        # 只做本命承诺层，不套用 horary 的成相/应期规则（照 references/09 §1 声明）
        bits.append("本条只判**本命承诺层**（盘面显示你在这类事上的常态），"
                    "不针对某一次具体事件；具体某一场要说「提问时刻盘」（horary），本工具不产")
    if v.p3 in ("不成", "无成事机制"):
        bits.append("盘面缺「接触机制」，所以只写机制判断，不写「缘分尚可」这类安慰话")
    bits.append("出生时间误差 > ±15 分钟时，宫头可能移宫，本条整体撤回"
                "（先按 SKILL 第 1 层降级表处理）")
    bits.append("行业与事件是从宫位/尊贵/限族**推**出来的候选，不是必然发生；"
                "要更细就得给具体问题的年份与背景")
    return "；".join(bits) + "。"


def report_section(subject, *, start_year: int | None = None,
                   end_year: int | None = None, frame=None) -> list[str]:
    """报告正文那一节【断语】：剖析段落（证据收在每节末尾一行）。"""
    from lib import frames as _fr

    fr = frame or _fr.resolve(subject)
    head = ["", "------------------------------------------------------------------------",
            "  【断语 · 剖析】按 references/09 的五段式推出；证据收在每节末尾一行",
            # v1.20.0：断语吃的是哪套坐标必须印出来（宫位取用神与相位口径都随流派）
            f"  坐标：{_fr.tradition_cn(fr.tradition)}；"
            f"宫位＝{'整宫制（上升星座起算，自算；与引擎宫位制无关）' if fr.primary_is_whole_sign() else f'引擎宫位制（{getattr(subject, "houses_system_name", "—")}）'}；"
            f"相位＝{'整宫相位（只按星座关系）' if fr.primary_is_whole_sign() else '引擎 orb 相位'}",
            f"  范围：{start_year}–{end_year}（应期用主星限/月限/太阳弧叠加，两套同指才算窗口）"
            if start_year is not None and end_year is not None
            else "  本命盘（应期见 `forecast.py` 的流年产物）"]
    return head + [x.replace("**", "") for x in
                   narrative(subject, start_year=start_year, end_year=end_year)]


def verdict_body(subject, *, start_year: int | None = None,
                 end_year: int | None = None) -> list[str]:
    """06 的正文（v1.8.1 定的顺序）：**先解读、后复核**。

    以前是「评分块（══ 主题·吉凶 ══）→ 证据（五段式）」，读者第一眼看到的是机器的评分算式；
    现在 06 的正文是**给人看的 AI解读**（每主题一张卡，由 LLM 按 `references/` 规则改写），
    脚本写的评分、强度算式与五段式底稿收在后面的「复核」段里，供核对用。
    """
    _scope = "／".join(t.name for t in vd.TOPICS)
    _facts = vd._classical_facts(subject)              # noqa: SLF001 — 同包内取已算好的判据
    _temp = (_facts.get("temperament") or {})
    _void = (_facts.get("void") or {})
    _basics: list[str] = []
    if _temp.get("available"):
        _basics.append(f"底色（气质）：{_temp['primary_humor']}——{_temp['primary_basis']}"
                       f"；加重项 {'、'.join(_temp['supporting']) or '无'}"
                       f"（不一致：{'、'.join(_temp['conflicting']) or '无'}）")
    if _void:
        _basics.append("月亮空亡：出生时"
                       + ("已空亡" if _void.get("is_void_of_course") else "未空亡"))
    return ([f"## 解读（人话层：每题一卡，由 LLM 读底稿后改写）", "",
             # v1.12.0：把「底色」摆在做主题之前——references/14 §1 说气质是金字塔底座
             ("> " + "；".join(_basics) + "。" if _basics else ""),
             # v1.8.6（子代理实跑 C4）：索引列的是模板全集，必须声明本版实际出了哪些主题
             f"> **本版出断语的主题共 {len(vd.TOPICS)} 个**：{_scope}。"
             "`references/09` 的模板全集里其余条目（搬迁/出行/词讼/失物 等）本版**未逐条出断语**。",
             # v1.8.6（子代理实跑 C1）：同一结论在三处出现，得说清读哪份
             "> 同一结论在本产物里出现三次：**本节人话层**（给人读的权威版本）、"
             "下面复核区的五段式底稿（机器可核对）、`完整报告.md` 尾部的【断语】汇总（同源）。"
             "引用以**人话层**为准。", ""]
            + _render_verdicts(subject, start_year=start_year, end_year=end_year)
            + [f"## 复核（评分与依据 · 五段式底稿）", ""]
            + narrative(subject, start_year=start_year, end_year=end_year)
            + ["", "## agent 复核项（不影响脚本交付）", "",
               "- 上面断语由脚本按 `references/09` 五段式生成（底稿）；**解读（人话层）由 LLM 读底稿改写**，"
               "请按「已加载 references」清单**逐条摘 1–2 句关键句**（防假读门禁）",
               "- 复核：吉凶等级的加减是否与盘面一致、已触发的反证条件是否会让结论改口、"
               "应期是否满足「两套技法同指」",
               "- 脚本**不做**的：行业定性的最终取舍、具体事件的真伪、吉凶等级的临场修正"])


def _render_verdicts(subject, *, start_year=None, end_year=None) -> list[str]:
    vs = vd.build(subject, start_year=start_year, end_year=end_year)
    return vd.render(vs)


def evidence_appendix(subject, *, start_year: int | None = None,
                      end_year: int | None = None) -> list[str]:
    """分层交付里 06 的「证据」附录：五段式（P1/P2/P4/P5）——给复核用，不占报告正文。"""
    vs = vd.build(subject, start_year=start_year, end_year=end_year)
    return ["## 证据（五段式，供逐条复核）", ""] + vd.render(vs) + [
        "## agent 复核项（不影响脚本交付）", "",
        "- 上面断语由脚本按 `references/09` 五段式生成；请按「已加载 references」清单"
        "**逐条摘 1–2 句关键句**（防假读门禁）",
        "- 复核：吉凶等级的加减是否与盘面一致、已触发的反证条件是否会让结论改口、"
        "应期是否满足「两套技法同指」",
        "- 脚本**不做**的：行业定性的最终取舍、具体事件的真伪、吉凶等级的临场修正"]
