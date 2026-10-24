"""分层交付（v1.3.0）：把一次排盘的产物拆成**带编号的分步文件** + 机器可读 JSON + 带目录的 HTML。

## 为什么这么做

用户要求（2026-10-03）：「要有生成的报告啊，输出也要有层次的目录，而不是你现在直接平铺」。
做法是每个分步一个文件、固定模板，块内列明「本步已加载的 references 清单 + 关键句摘录」——
这样读的人能按主题看，也能一眼看出某一步到底加载了什么。

## 硬约束：不重写内容、不动 `完整报告.md` 一个字节

分步 md 的正文**复用调用方传入的同一批小节文本**（chart.py 的 `render_text`、forecast.py 的
`natal_section`/`monthly_section`/`progression_section`、`render_classical` 的 blocks）。
本模块**只做包装与渲染**：不重新计算、不改口径、不复制一份实现（否则就是两处漂移）。

## 确定性

分步 md 与 `chart-data.json` 里**不放时间戳**，这样测试可以对它们做逐字节断言；
`report.html` 页脚可以带生成时间（HTML 不做逐字节断言）。
"""
from __future__ import annotations

import json
from pathlib import Path

SCHEMA = "astro-chart/data/1"
DATA_SCHEMA = SCHEMA

#: 分步编号 → 标题（文件名 = `NN-标题.md`）。**按任务类型分**：合盘的分步与排盘/推运不同。
STEP_TITLES = {
    "01": "本命盘",
    "02": "流年天象",
    "03": "次限",
    "04": "宫主星与接纳互容",
    "05": "应期节点",
    "06": "断语与解读",
    "07": "独立校验",
    "08": "继续深测",
}
STEP_TITLES_SYNASTRY = {
    "01": "跨盘相位",
    "02": "叠宫",
    "03": "合盘报告",
    "04": "断语与解读",
    "05": "独立校验",
    "06": "继续深测",
}
STEP_TITLES_BY_KIND: dict[str, dict[str, str]] = {
    "chart": STEP_TITLES,
    "forecast": STEP_TITLES,
    "synastry": STEP_TITLES_SYNASTRY,
}
STEP_ORDER = tuple(STEP_TITLES)
TOC_FILE = "00-目录.md"
APPENDIX_FILE = "附论-精度与不确定性.md"
DATA_FILE = "chart-data.json"
HTML_FILE = "report.html"

# 交付阻断项说明的唯一源，三个入口共用，避免07再次漂移。
DELIVERY_GATE_NOTE = ("- 判据：文件与目录登记双向齐全 / 结构与分层完整 / 无占位 / 降级三处留痕一致 / "
                      "schema、相位口径与复跑命令一致 / 事件有效 / 合盘范围 / 星盘图 / 报告不陈旧；"
                      "draft只检查草稿结构，delivery另阻断审查空值、未知、未审查、FAIL与未确认修正；"
                      "初审失败后必须同一审查者、合法带时区确认时间、F编号逐项确认闭合。")

GENERATOR_SCRIPT = "脚本"
GENERATOR_AGENT = "agent"
#: v1.6.0：06 的真实形态——**正文由脚本按模板生成、references 关键句摘录由 agent 补齐**。
#: 用一个统一口径说清它，消灭「头部写 agent 生成 / 尾部写脚本生成」的自相矛盾（F-22）。
GENERATOR_MIXED = "脚本+agent"
_GENERATOR_SENTENCE = {
    GENERATOR_SCRIPT: "本节由 `脚本` 生成",
    GENERATOR_AGENT: "本节由 `agent` 生成",
    GENERATOR_MIXED: "本节**正文由 `脚本` 生成**、`references` 关键句摘录由 `agent` 补齐",
}

#: 各步「解读时必须加载」的 references（内容与 `SKILL.md` 第 5 层路由表一致）。
#: 脚本步的事实层**不加载**解读 references，但必须在【本节·输出】里写明解读该段时的加载要求——
#: 这就是防「假读」的第一道门：加载要求是可核对的，而不是「我读了」。
#: **按任务类型分**：合盘的分步与排盘/推运不同，引的 references 也不同。
REF_GUIDE_COMMON: dict[str, list[tuple[str, str]]] = {
    "01": [("references/01-行星星座宫位.md", "第三、四节（最小必读）；第五节（要声明流派分歧）"),
           ("references/06-报告口径与边界.md", "第三、四、七节（任何对外解读无条件）")],
    "02": [("references/03-行运.md", "第三、四节；第七节为字段限制（本产物无本命宫位列）"),
           ("references/10-盘型选择与优先级.md", "第三、四节（日返取法与判读顺序，§3.4）"),
           ("references/06-报告口径与边界.md", "第三、四、七节")],
    "03": [("references/04-次限.md", "第三、四节 + 第七节"),
           ("references/06-报告口径与边界.md", "第三、四、七节")],
    "04": [("references/07-宫主星与接纳互容.md", "第三、四、五节 + 第八节（与引擎对齐）"),
           ("references/11-sect昼夜与得宗派.md", "第二、三节（派系与得宗派判据）"),
           ("references/12-almuten与生命点.md", "第二、三节（五生命点与计分法）"),
           ("references/13-围攻与传光.md", "第一、二节（围攻、传光收光的判据与边界）"),
           ("references/14-气质与体液.md", "第二、三节（取点优先级与禁止事项）"),
           ("references/06-报告口径与边界.md", "第三、四、七节")],
    "05": [("references/08-应期与断事.md", "第三、四节（层级与叠加规则）+ 第八节"),
           ("references/07-宫主星与接纳互容.md", "第三、四节")],
    "06": [("references/09-断语模板与判断流程.md", "第三节（判断流程）+ 第七节（与引擎对齐）；第四节为模板"),
           ("references/06-报告口径与边界.md", "第三、四、七节")],
    "07": [],
    "08": [],
}

REF_GUIDE_SYNASTRY: dict[str, list[tuple[str, str]]] = {
    "01": [("references/05-合盘.md", "第三节（跨盘相位分层）+ 第四节（优先级）+ 第六节（措辞规范）"),
           ("references/06-报告口径与边界.md", "第三、四、七节")],
    "02": [("references/05-合盘.md", "第三节后段（叠宫）+ 第四节（该不该用叠宫）+ 第六节"),
           ("references/06-报告口径与边界.md", "第三、四、七节")],
    "03": [("references/05-合盘.md", "第三节 + 第四节（组合与优先级）")],
    "04": [("references/09-断语模板与判断流程.md", "第三节 + 第七节；合盘措辞见 `references/05` 第六节"),
           ("references/06-报告口径与边界.md", "第三、四、七节")],
    "05": [],
    "06": [],
}
REF_GUIDE_BY_KIND: dict[str, dict[str, list[tuple[str, str]]]] = {
    "chart": REF_GUIDE_COMMON,
    "forecast": REF_GUIDE_COMMON,
    "synastry": REF_GUIDE_SYNASTRY,
}


def ref_guide(kind: str, key: str) -> list[tuple[str, str]]:
    return REF_GUIDE_BY_KIND.get(kind, REF_GUIDE_COMMON).get(key, [])

#: 未验证边界（与 README / SKILL.md 一致；改动要同步）
UNVERIFIED = (
    "南半球与高纬度（>66°，Placidus 在极圈内会退化）未排过盘",
    "Sidereal 黄道与 Placidus 以外的宫位制（W/A）只测了很少",
    "夏令时地区的整套流年实盘只验证了偏移换算",
    "1850 年前 / 2150 年后未测（预期报错而非降级）",
    "**中国时区历史**（1949 年前地方时、1986–1991 夏令时、新疆/西藏作息）未核实",
)

#: 本版未接入 / 引擎无实现（用词纪律：引擎有而未接线只能写「本版未接入」）
NOT_WIRED = (
    "组合次限（中点盘无独立时刻，不能直接推进）与时空三限（尚未接线）",
)
NOT_IMPLEMENTED_ENGINE = (
    "**马盘（Marks chart）**：引擎无实现；来源薄弱（提出者本人承认非统计样本），文档标 `[无可靠来源]`",
    "组合次限：中点盘没有独立儒略日，**不能直接推进**；正确路子是「双方各自次限 → 再取中点」",
)
#: 引擎没有、但本 skill 已自研接入的技法。**不得**再列入「本版未接入」。
SELF_DEVELOPED_ENGINE = (
    "**三限（tertiary progression）**：星历引擎未直接提供；本 skill 已自研接入"
    "（T I 主盘 + T II 对照列，1.0° 紧容许度／合四轴 0.5°、每年一切片，"
    "见 `03-次限.md`、`08-继续深测.md` 与 `references/10` §6.3.1）",
)

OUTPUT_BLOCK_KEYS = ("本步：", "数据来源：", "已加载 references：", "门禁自检：")

#: 时区来源的人话（写进附论口径表；`lib/cities.py` 的 `Resolution.source` 取值）
TZ_SOURCE_CN = {
    "explicit": "你显式给的 `--lat/--lng/--tz`",
    "city_table": "按城市查表（GeoNames）",
    "mixed": "显式与查表混合",
    "assumed_beijing": "⚠ **假定北京时间（UTC+8）**——不是出生地实际时区",
}

#: 各任务类型实际会写出的分步（**单一权威**：`lib/product_check.py` 从这里导入，
#: 报告渲染与产物闸门都按同一份清单判定，避免两处漂移）
LAYERED_STEPS_FORECAST = STEP_ORDER                       # 01..08 全有
LAYERED_STEPS_CHART = ("01", "04", "06", "07", "08")      # 本命盘无 02/03/05
LAYERED_STEPS_SYNASTRY = ("01", "02", "03", "04", "05", "06")  # 合盘：相位/叠宫/报告/解读/校验/继续深测
LAYERED_STEPS_BY_KIND = {
    "chart": LAYERED_STEPS_CHART,
    "forecast": LAYERED_STEPS_FORECAST,
    "synastry": LAYERED_STEPS_SYNASTRY,
}
LAYERED_COMMON = (TOC_FILE, APPENDIX_FILE, DATA_FILE, HTML_FILE)
LAYERED_BLOCK_KEYS = OUTPUT_BLOCK_KEYS
#: `chart-data.json` 必需键
DATA_REQUIRED = ("schema", "skill_version", "kind", "params", "classical", "validation",
                 "files", "layered")
#: 骨架标记：`06-断语与解读.md` 未由 agent 补齐时会出现它（产物闸门据此**给警告**，
#: 独立审查据此**拒绝交付**——脚本自己不能替 agent 摘 references 关键句）
AGENT_TODO_MARK = "⛔ 待 agent 填写"


def step_filename(key: str, kind: str = "forecast") -> str:
    titles = STEP_TITLES_BY_KIND.get(kind, STEP_TITLES)
    return f"{key}-{titles[key]}.md"


def step_keys(kind: str) -> tuple[str, ...]:
    return LAYERED_STEPS_BY_KIND.get(kind, LAYERED_STEPS_FORECAST)


def _fence(lines: list[str]) -> list[str]:
    return ["```text", *lines, "```"]


def _plain(s: str) -> str:
    """去掉反引号：本模块会把某些字段再包一层反引号，嵌套会破坏 Markdown。"""
    return s.replace("`", "")


def step_md(key: str, *, body: list[str], command: str, data_source: str,
            selfcheck: list[str], generator: str = GENERATOR_SCRIPT,
            title_note: str = "", extra_refs: list[str] | None = None,
            kind: str = "forecast") -> str:
    """渲染一个分步 md：标题 + 【本节·输出】块 + 正文 + 口径与不确定。"""
    title_cn = STEP_TITLES_BY_KIND.get(kind, STEP_TITLES)[key]
    title = f"# {key} · {title_cn}"
    L = [title, ""]
    # v1.8.1：显式 title_note 与通用生成者说明**合并成一行**——以前印两条意思重复的引文，
    # 报告顶上一团（用户截图反馈）
    gen = _GENERATOR_SENTENCE.get(generator, f"本节由 `{generator}` 生成")
    lead = f"{title_note.rstrip('。；; ')}；" if title_note else f"{gen}；"
    L += [f"> {lead}数据来源：`{_plain(data_source)}`；口径见 `SKILL.md` 第 3 层与 `references/`。", ""]

    refs = ref_guide(kind, key)
    if refs:
        # v1.6.0（F-18f）：「已加载」与「必须加载」是两件事，v1.5.0 那句话把**要求**写成了
        # **既成事实**（「已加载 references：解读本段时**必须**按路由表加载」），下一手容易
        # 读成「已经加载完了」。这里把两者分开写，键名保持 `已加载 references：` 不变
        # （产物闸门与一致性检查都在按这四个键核对）。
        ref_lines = ["- 已加载 references：无（脚本不加载解读知识）；本步 references 路由如下："]
        ref_lines += [f"  - `{f}` · {where}" for f, where in refs]
        if key == "06":
            ref_lines.append("  - 本节 references 关键句摘录：逐条摘 1–2 句（只写文件名不算）")
        else:
            ref_lines.append("  - （本步是事实层，脚本不加载解读 references；以上路由供解读步使用）")
    else:
        ref_lines = ["- 已加载 references：无（本步为数据校验，不涉及解读）"]
    # v1.11.0：「继续深测」步不是事实层也不是校验层，别套「数据校验」措辞
    if key in ("08",) or (kind == "synastry" and key == "06"):
        ref_lines = ["- 已加载 references：无（本步是**交付后的引导回路**：列本次覆盖与下一步输入，不引解读知识）"]
    if extra_refs:
        ref_lines += [f"  - {x}" for x in extra_refs]

    out = ["【本节·输出】",
           f"- 本步：{title_cn}",
           f"- 命令：{_plain(command)}",
           f"- 数据来源：{data_source}",
           *ref_lines,
           *(f"- 门禁自检：{s}" for s in selfcheck)]
    L += _fence(out)
    L += ["", "## 正文", ""]
    L += body
    L += ["", "## 口径与不确定", "",
          "本步数据来自脚本产出，可回到 `chart-data.json` 与 `完整报告.md` 逐项复核；"
          "本步用到的口径见 `附论-精度与不确定性.md` 的口径表。"]
    return "\n".join(L) + "\n"


# ── v1.8.4：目录要登记**每一个**产物文件（交付物 / 数据表 / 内部复核）─────────
TOC_OTHER_HEADING = "## 其他产出（交付物 / 数据表 / 内部复核）"

#: 已知文件的一句话说明（没列到的按类型给通用说明，仍然会被登记）
TOC_NOTES: dict[str, str] = {
    "完整报告.md": "全盘单文件全文（与分步 md 同源；要引用行号时用它）",
    "流年相位.csv": "精确成相时刻（人读）",
    "流年相位.json": "精确成相时刻（机读，含前后点与得点）",
    "流年相位_日月水金细相位.csv": "日水金细碎相位子集（历史文件名，内容不含月亮）",
    "报告数据.json": "渲染器输入（只存 `md_digest` 哈希；正文以磁盘 md 为源，`--republish-layers` / `--validate` 读它）",
    "_provenance.json": "参数 / 引擎 / 星历出处（可复现）",
    # v1.20.0：两张盘各一个子目录（不是内部复核件，是**交付物**）
    "现代盘/": "**现代盘**（引擎宫位制 + 引擎 orb 相位）自己的材料：导读（这张盘是什么、哪些段读它、与古典盘的差异）＋ 本命盘图",
    "古典盘/": "**古典盘**（整宫制 + 整宫相位）自己的材料：导读 ＋ 本命盘图 ＋ `整宫相位表.md`（古典七曜的整宫相位全表，并标出引擎 orb 表没有那些条目）",
}


def _toc_type(name: str) -> str:
    """产物文件归类（判定写成规则，不靠人工维护清单）。"""
    if name.endswith("_本命盘.svg") or name.endswith(".svg"):
        return "交付物"
    if (name in ("报告数据.json", "_provenance.json") or name.startswith("_")
            or "_params.json" in name or "_context.xml" in name or "_llm_report" in name):
        return "内部复核"
    if name.endswith((".csv", ".json")):
        return "数据表"
    return "交付物"


def _toc_note(name: str) -> str:
    if name in TOC_NOTES:
        return TOC_NOTES[name]
    if "_params.json" in name:
        return "输入参数回放（换目录也能复跑同一张盘）"
    if "_context.xml" in name:
        return "kerykeion 的 context XML（工程中间产物，未用于交付）"
    if "_llm_report" in name:
        return "kerykeion 自带的英文模板报告（工程中间产物，未用于交付）"
    if name.endswith(".svg"):
        return "星盘图（与 `report.html` 内嵌的那张同源）"
    if name.endswith(".csv"):
        return "数据表（精确数值，逐行可查）"
    if name.endswith(".json"):
        return "数据（机读）"
    return "—"


def _registered(text: str) -> set[str]:
    """目录里已登记的文件名（表格首列的反引号名）。"""
    out: set[str] = set()
    for ln in text.splitlines():
        s = ln.strip()
        if not s.startswith("|"):
            continue
        first = s.strip("|").split("|")[0].strip()
        if first.startswith("`") and first.endswith("`") and "." in first:
            out.add(first.strip("`"))
    return out


def refresh_toc(outdir: str | Path, *, kind: str = "forecast") -> str:
    """把产物目录里**还没登记**的文件补进 `00-目录.md`（v1.8.4）。

    为什么用扫描而不是人工清单：漏登记是结构问题里最容易发生的一种，扫描后**不可能漂移**；
    `product_check` 再从反方向查一遍（磁盘上每个文件都必须被登记）。
    """
    outdir = Path(outdir)
    toc_path = outdir / TOC_FILE
    if not toc_path.is_file():
        return TOC_FILE
    text = toc_path.read_text(encoding="utf-8")
    cut = text.find(TOC_OTHER_HEADING)
    if cut >= 0:
        text = text[:cut].rstrip() + "\n"
    known = _registered(text)
    rows: list[tuple[str, str, str]] = []
    for p in sorted(outdir.iterdir()):
        if p.is_file():
            # v1.8.6（子代理实跑）：`*.bak`/`*.tmp`/`~$*` 是**交付目录不该出现的东西**——
            # 这里**故意不登记**，让 `product_check` 的反向判据把它拦下来（并提示移入 `_scratch\`）。
            if _is_scratch_name(p.name):
                continue
            rows.append((p.name, _toc_type(p.name), _toc_note(p.name)))
        elif p.is_dir():
            # 子目录也要登记（`_scratch\` 例外：它是本地产物区，不参与交付）
            if p.name.startswith("_"):
                continue
            key = f"{p.name}/"
            rows.append((key, "子目录",
                         TOC_NOTES.get(key, "该子目录内的文件属于内部复核件（不参与交付清单）")))
    missing = [r for r in rows if r[0] not in known and r[0] != TOC_FILE]
    if not missing:
        toc_path.write_text(text, encoding="utf-8")
        return TOC_FILE
    L = [text.rstrip(), "", TOC_OTHER_HEADING, "",
         "> 上面「文件清单」是**分步交付物**；下面是同一目录里其余产物——交付物、数据表与内部复核件，",
         "> 都在这里登记，避免「目录里看不出还有哪些文件」。",
         "> 规则：**交付目录只放交付物**；agent 的临时脚本与备份放 `_scratch/`（不参与交付）。",
         "> `_` 前缀的子目录（`_scratch/`）**不登记、不参与交付**；其他子目录必须在上表里声明。", "",
         "| 文件 | 类型 | 说明 |", "|---|---|---|"]
    L += [f"| `{n}` | {t} | {d} |" for n, t, d in missing]
    L += [""]
    toc_path.write_text("\n".join(L), encoding="utf-8")
    return TOC_FILE


#: 交付目录里**不该出现**的文件名（备份/临时）——发现即拦，提示移入 `_scratch\`
_SCRATCH_SUFFIXES = (".bak", ".tmp", ".orig", ".rej", ".swp")


def _is_scratch_name(name: str) -> bool:
    return name.endswith(_SCRATCH_SUFFIXES) or name.startswith("~$")


def outline_md(entries: list[dict], *, kind: str, version: str, absent: dict[str, str],
               command: str, appendix_lines: int = 0, degraded: dict | None = None) -> str:
    """`00-目录.md`：层次目录 + 阅读顺序 + 口径与未接入清单。"""
    present = {e["key"] for e in entries}
    L = ["# 00 · 目录（分层交付）", "",
         f"> 本任务类型：**{kind}**；skill 版本 `{version}`；数据汇总见 `{DATA_FILE}`；"
         f"可交付 HTML 见 `{HTML_FILE}`。", ""]
    if degraded:
        L += ["", "> ⚠ **本次为降级运行**（未过环境首检，使用了 `--allow-degraded`）："
                  f"受影响点位 `{degraded.get('affected_points') or degraded.get('chiron') or '见报告抬头'}`；"
                  "凯龙走的是 Keplerian 近似而非 se1 星历，精度类结论请按降级处理。", ""]
    L += ["## 文件清单", "",
          "| 文件 | 内容（一句话） | 行数 | 生成者 | 解读时加载的 references |",
          "|---|---|---|---|---|"]
    for e in entries:
        refs = "、".join(f"`{f}`" for f, _ in ref_guide(kind, e["key"])) or "—"
        L.append(f"| `{e['file']}` | {e['summary']} | {e['lines']} | {e['generator']} | {refs} |")
    has_timing = "05" in present
    data_desc = ("机器可读汇总（params/aspects/古典技法"
                 + ("/应期" if has_timing else "") + "/校验/文件清单）")
    L += [f"| `{APPENDIX_FILE}` | 口径表、未验证边界、本版未接入清单 | "
          f"{appendix_lines} | {GENERATOR_SCRIPT} | — |",
          f"| `{DATA_FILE}` | {data_desc} | — | {GENERATOR_SCRIPT} | — |",
          f"| `{REPORT_FILE}` | 报告 schema 数据（`meta`/`natal`/`transit`/`steps`/`md_digest`）——"
          f"`report.html` 的唯一输入 | — | {GENERATOR_SCRIPT} | — |",
          f"| `{HTML_FILE}` | 自包含 HTML：**由 `scripts/generate_report.py` 从 `{REPORT_FILE}` "
          f"渲染**（schema 驱动，非手工拼装） | — | {GENERATOR_SCRIPT} | — |", ""]

    from lib import frames as _fr  # v1.22.0：默认 modern，按流派给不同的「读数分工」说明
    _trad = _fr.get_tradition()
    if _trad == _fr.TRADITION_DUAL:
        L += ["## 这正是**两张盘**：哪一段读哪一张", "",
              "本次按 `--tradition dual` 排：同时给**现代盘**与**古典盘**。两盘的**行星位置完全相同**"
              "（同一批星历数值），差别只在**落宫用的宫位制**与**相位口径**。"
              "**读的时候按题目选盘，不要混着引**：", "",
              "| 你要读的 | 用哪张盘 | 在哪一份 |",
              "| --- | --- | --- |",
              "| 古典技法：宫主星、接纳互容、偶然尊贵、宗派（sect/hayz）、围攻、传光收光、"
              "取用神、主星限/法达/太阳弧/ZR/主限、太阳返照 | **古典盘**：整宫制宫位"
              "（第 1 宫＝上升所落整个星座，自算）＋ 整宫相位（只按星座关系） | "
              "`04-宫主星与接纳互容.md`、`05-应期节点.md`、报告「古典判定」两段、"
              "`06-断语与解读.md` 的取用神 |",
              "| 现代技法：本命盘落宫、行运、次限、三限、日返/月返、合盘、"
              "心理/关系层面的读法 | **现代盘**：引擎宫位制（默认 Placidus）＋ 引擎 orb 相位 | "
              "`01-本命盘.md`、`02-流年天象.md`、`03-次限.md`、`完整报告.md` 的流年/次限段 |",
              "| 行星本身的黄经、星座、逆行、速度 | 两张盘**一样** | 任何一份的行星表 |",
              "",
              "> 默认是 `modern`（只出现代盘）；要古典盘加 `--tradition classical`。",
              "> 各古典技法段段头都印了本次用的是哪一套坐标；`dual` 时 `04` 段还并排印「象限制对照」列。", ""]
    elif _trad == _fr.TRADITION_CLASSICAL:
        L += ["## 本次是**古典盘**（整宫制 + 整宫相位）", "",
              "本次按 `--tradition classical` 排：宫位＝整宫制（第 1 宫＝上升所落整个星座，自算）；"
              "相位＝整宫相位（只按星座关系，不看度数）。`04/05/06` 的古典技法段就按这套坐标读。", "",
              "> `01/02/03` 的现代段仍用引擎宫位制与引擎 orb 相位。想要现代盘：`--tradition modern`；"
              "想要两盘对照：`--tradition dual`。", ""]
    else:
        L += ["## 本次是**现代盘**（Placidus + 引擎 orb 相位）", "",
              "默认给现代盘：`01/02/03/流年/次限` 按引擎宫位制与引擎 orb 相位。", "",
              "`04/05/06`（古典技法段）本次也按**现代坐标**印，段头会写「现代（象限制）」——"
              "它们是**口径对照版**，不能当古典结论引用。要真古典结论（整宫制 + 整宫相位）"
              "请加 `--tradition classical`；要两盘对照加 `--tradition dual`。", ""]

    L += ["## 建议阅读顺序", "",
          f"1. 本文件（`{TOC_FILE}`）——先看有哪些节、口径是什么、本版没接入什么"]
    order = [k for k in ("01", "02", "03", "04", "05") if k in present]
    if order:
        names = " → ".join(STEP_TITLES_BY_KIND.get(kind, STEP_TITLES)[k] for k in order)
        L.append(f"2. 事实层与技法层：{names}")
    if "06" in present:
        L.append("3. 解读层：`" + step_filename("06", kind) + "`（依据 / 成立条件 / 反证条件）")
    if "07" in present:
        L.append("4. 复核：`" + step_filename("07", kind) + "` → `" + APPENDIX_FILE
                 + "` → 原始产物（`完整报告.md` / CSV 逐行可查）")
    _guide_key = "08" if kind in ("chart", "forecast") else "06"
    if _guide_key in present:
        L.append(f"5. 继续深测：`{step_filename(_guide_key, kind)}`"
                 "（本次覆盖了什么、再补哪些输入能解锁什么、下一条命令）")
    L.append("")

    if absent:
        titles = STEP_TITLES_BY_KIND.get(kind, STEP_TITLES)
        L += ["## 本任务未包含的节", ""]
        L += [f"- `{k}` {titles.get(k, '')}：{v}" for k, v in sorted(absent.items())]
        L += [""]

    L += ["## 口径声明（本产物实际使用）", "",
          f"- 生成命令（**照抄可复跑**，只需把 `<产物目录>` 换成你的目录）：`{command}`",
          f"- 宫位制 / 黄道 / 容许度 / 参与点：见 `附论-精度与不确定性.md` 口径表"
          f"（与 `chart-data.json#/params` 同源）",
          "- 古典技法口径：宫主星取**宫头星座的古典庙主**（现代守护星仅说明）；三分性 Dorothean；"
          "界为**埃及界**；主星限/月限为**整宫推进**；法达为**阿布·马谢尔版**；"
          "太阳弧为**真实太阳弧（黄经度量）**",
          "- **坐标分工**（v1.22.0 起**默认 modern** = 只出现代盘）：`modern`＝现代段与古典技法段"
          "都按引擎宫位制 + 引擎 orb 相位——`04/06` 段头会写「现代（象限制）」，那是**口径对照版**，"
          "**不能当古典结论引用**；`classical`＝古典技法段按**整宫制 + 整宫相位**；"
          "`dual`＝两套坐标同时在场（现代段引擎、古典段整宫）。`01/02/03/流年/次限` 永远按引擎口径。", ""]

    L += ["## 本版未接入（引擎有实现，只是没接线）", ""]
    L += [f"- {x}" for x in NOT_WIRED]
    L += ["", "## 引擎无实现（需自研）", ""]
    L += [f"- {x}" for x in NOT_IMPLEMENTED_ENGINE]
    L += ["", "## 引擎未直接提供、已由本 skill 自研接入", ""]
    L += [f"- {x}" for x in SELF_DEVELOPED_ENGINE]
    L += ["", "> 用词纪律：以上一律写「本版未接入」/「引擎无实现，需自研」或"
              "「已自研接入」，**不写「不支持」**。", ""]

    L += ["## 未验证边界（别当已知可靠）", ""]
    L += [f"- {x}" for x in UNVERIFIED]
    return "\n".join(L) + "\n"


#: v1.8.6（回归实测）：forecast / 合盘产物**没有** `*_params.json`，印 `verify.py --all <本目录>`
#: 只会让读者撞 exit 3。这里给两条**真能跑通**的路线。
_VERIFY_ROUTE_NO_PARAMS = (
    "- 数据自检：本产物**没有** `*_params.json`，所以 `scripts/verify.py --all <本目录>` 会 exit 3。"
    "两条可行路线：① 直接看 `chart-data.json#/validation`（脚本已把自检结论写进去）；"
    "② 另跑 `scripts/chart.py … --verify --outdir <本目录>/_scratch/chart_verify` "
    "取得 `<盘名>_params.json`，再 `scripts/verify.py "
    "<本目录>/_scratch/chart_verify/<盘名>_params.json`——**路径要带子目录**"
    "（v1.8.8：验收跑盘照裸文件名跑过，exit 3）")


# ── v1.11.0：报告后「继续深测指南」────────────────────────────────────────
#: 三步走：本次覆盖了什么 → 再补什么输入能解锁什么 → 下一条命令（照抄可复跑）。
#: 这是**跑完交付之后**的引导回路（此前所有输入都在跑盘前一次问清，跑完只打印文件路径）。
def _guide_cmd_context(ctx: dict | None) -> str:
    """把本次实际出生参数/流派/宫制拼成“下一条命令”的公共后缀。

    v1.27-N12：命令必须保留本次实际 `--tradition/--house-system` 与显式经纬度/时区；
    **不能用 `--city` 代替或覆盖**本次显式坐标，否则照抄会静默回到默认 modern/P。
    """
    if not ctx:
        return ""
    parts: list[str] = []
    for flag, key in (("--name", "name"), ("--date", "date"), ("--time", "time")):
        val = ctx.get(key)
        if val not in (None, ""):
            parts += [flag, str(val)]
    for flag, key in (("--lat", "lat"), ("--lng", "lng"), ("--tz", "tz")):
        val = ctx.get(key)
        if val not in (None, ""):
            parts += [flag, str(val)]
    if ctx.get("tradition"):
        parts += ["--tradition", str(ctx["tradition"])]
    if ctx.get("house_system"):
        parts += ["--house-system", str(ctx["house_system"])]
    return (" " + " ".join(parts)) if parts else ""


def guide_md(*, kind: str = "forecast",
             start_year: int | None = None, end_year: int | None = None,
             cmd_context: dict | None = None) -> str:
    """`08-继续深测.md`（合盘为 `06-继续深测.md`）：本次覆盖 + 下一步能补什么。

    正文**不带标题与引言**——`step_md()` 已经加了 `# NN · 继续深测` 与 `> 本节由…` 行。
    """
    from lib import verdicts as _vd                          # 延迟导入，避免环
    scope = "／".join(t.name for t in _vd.TOPICS)
    _cmd = _guide_cmd_context(cmd_context)
    L: list[str] = []

    L += ["## 本次已经覆盖", ""]
    if kind in ("chart", "forecast"):
        L += ["- **事实层与技法层**：本命盘（星体/宫位/四轴/相位）、宫主星与接纳互容、"
              "古典判定（得宗派/生命主/气质、围攻/传光/东西方与速度/月亮空亡）"
              + ("、流年天象、次限、三限、应期节点、留与逆行段、太阳返照盘（逐年）、"
                 "月亮返照盘（逐月）" if kind == "forecast" else "")
              + "——都是可逐行复核的盘面事实。",
              f"- **断语层（共 {len(_vd.TOPICS)} 个主题，脚本已出底稿）**：{scope}。"
              "其中失物／词讼／出行三条本质是问事（horary），脚本只出**本命承诺层**。",
              "- **校验层**：数据五项自检 + 产物闸门；独立审查（第 6 层）由隔离子代理执行一轮。"]
    else:
        L += ["- **事实层**：跨盘相位、双向叠宫（两张盘各自的本命结论不在本产物里）、"
              "**关系合成盘**（组合盘/中点盘 + 时空盘 Davison，v1.17.0 起）。"
              + ("本次还按年计算时空次限。" if start_year is not None else "本次未给年份，不出时空次限段。"),
              "- **断语层**：合盘的关系互动断语（骨架留待 agent 按 `references/05` 补齐）。",
              "- **校验层**：独立校验（第 6 层）由隔离子代理执行一轮。"]

    _cmd_note = ("（命令已带本次实际出生参数、流派与宫位制；`<>` 只替换产物目录/年份）"
                 if _cmd else "（把 `<>` 换成实际值，在 skill 根目录执行）")
    L += ["", "## 再补什么 → 能解锁什么 → 下一条命令", "",
          "> 下表「想更进一步」是**你还能给的输入/想做的事**；「下一条命令」照抄即可",
          f"> {_cmd_note}。当前脚本**按主题固定**出断语，",
          "> 指定「具体问题」需由 agent 另做定向应期。",
          "", "| 想更进一步（补什么） | 能解锁什么 | 下一条命令 |", "|---|---|---|"]

    if kind in ("chart", "forecast"):
        chart_time_cmd = (f"`venv/Scripts/python.exe scripts/chart.py{_cmd} "
                          "--time-sensitive 15 --outdir \"<产物目录>\"`" if _cmd else
                          "`venv/Scripts/python.exe scripts/chart.py --date <出生日期> "
                          "--time <出生时间> --city <城市> --name <盘名> --time-sensitive 15`")
        forecast_cmd = (f"`venv/Scripts/python.exe scripts/forecast.py{_cmd} "
                        "--start-year <起> --end-year <止> --outdir \"<产物目录>\"`" if _cmd else
                        "`venv/Scripts/python.exe scripts/forecast.py --date <出生日期> "
                        "--time <出生时间> --city <城市> --name <盘名> "
                        "--start-year <起> --end-year <止>`")
        relocate_cmd = (f"`venv/Scripts/python.exe scripts/chart.py{_cmd} "
                        "--relocate-city <现居城市> --outdir \"<产物目录>\"`" if _cmd else
                        "`venv/Scripts/python.exe scripts/chart.py --date <出生日期> "
                        "--time <出生时间> --city <出生城市> --name <盘名> "
                        "--relocate-city <现居城市>`")
        rows = [
            ("把出生时间精确到分钟（拿出生证/问家人）",
             "宫头、四轴、宫位归属与所有时限更稳",
             chart_time_cmd),
            ("给具体问题 + 关心的年份",
             "由 agent 按 `references/09` 做**定向应期**（当前脚本只按主题固定出，不接自由提问）",
             "把问题与年份直接告诉 agent（无需另外的命令）"),
            ("延长流年区间",
             "更远的应期窗口（当前默认 3 年一段）",
             forecast_cmd),
            ("给对方出生数据",
             "合盘（关系互动）：先各自出一张盘，再合盘",
             "先 `scripts/chart.py … --outdir <A目录>`、`scripts/chart.py … --outdir <B目录>`"
             "（沿用本次的 `--tradition/--house-system/--lat/--lng/--tz`），"
             "再 `scripts/synastry.py --a <A目录>/<A>_params.json --b <B目录>/<B>_params.json`"),
            ("太阳返照 / 月返 / 三限",
             "逐年（日返）、每月（月返）的聚焦盘与三限推运（本版都已接入）",
             "日返、月返、三限都已随流年产物印出（本表上方【太阳返照盘（逐年）】"
             "【月亮返照盘（逐月）】【三限（tertiary progression）】）；"
             "三限为自研（T I：1 天 ≙ 1 朔望月、1.0° 紧容许度、每年一切片，见 `references/10` §6.3.1）"),
            ("失物 / 找人 / 词讼等「当下问事」",
             "针对某一次具体事件的判断（horary）",
             "⚠ 需**提问时刻盘**（不是出生盘），本引擎不产 horary；`references/09` §4.5–4.7 只有本命承诺层口径"),
            ("给出**现居城市**",
             "重置盘：同一个出生时刻换到新地点后，宫位与四轴怎么变（行星黄经不变）",
             relocate_cmd),
            ("校正经纬度 / 真太阳时",
             "出生地定位与时区更准（尤其 1949 年前地方时、1986–1991 夏令时）",
             "`--lat <纬> --lng <经> --tz <时区>` 显式给（替代 `--city` 查表；"
             "本次命令已保留显式经纬度，`--city` 不参与覆盖）"),
        ]
    else:
        rows = [
            ("各自单独出一张本命盘",
             "合盘要的两份 `_params.json`（本产物只做互动，不含单盘结论）",
             "`venv/Scripts/python.exe scripts/chart.py --date <出生日期> --time <出生时间> "
             "--city <城市> --name <盘名> --outdir <目录>`"),
            ("调整紧密相位阈值",
             "更松/更紧的跨盘相位集合",
             "`venv/Scripts/python.exe scripts/synastry.py --a <A参数> --b <B参数> --orb-keep 4.0`"),
            ("要双轮盘图",
             "两张盘同框的 SVG（给就必须出，缺了报错）",
             "在上面的 `synastry.py` 命令后加 `--chart`"),
            ("给具体关系问题 + 年份",
             "针对「这段关系什么时候动」的定向判断（由 agent 按 `references/05` 做）",
             "把问题与年份直接告诉 agent"),
            ("要看关系合成盘",
             "组合盘（中点盘）与时空盘（Davison）：本版已随产物一起出（见 03 层两段）",
             "无需额外命令；口径与边界见 `references/05` §7.1（中点盘不能直接推运）"),
            ("要看关系的时空次限",
             "按年列时空次限与时空盘本命的紧相位（1.0°）",
             "在 synastry.py 命令后加 `--start-year <起年> --end-year <止年>`"),
        ]
    L += [f"| {a} | {b} | {c} |" for a, b, c in rows]

    L += ["", "## 口径声明（现代 / 古典分层）", "",
          "- 本产物**断语以古典口径为准**：宫主星取**宫头星座的古典庙主**、判读用必然/偶然尊贵与接纳互容、",
          "  应期用主星限／法达／太阳弧／黄道释放／主限（时限术）。",
          "- **坐标由 `--tradition` 决定，两轴分别声明**（v1.22.0；**默认 `modern`＝只出现代盘**）：",
          "  · **宫位**——`modern`（默认）＝与引擎宫位制同制；`classical`/`dual`＝古典技法段用**整宫制**"
          "（第 1 宫＝上升所落整个星座，自算，与引擎宫位制无关）。"
          "现代段（01／02／03 等）一律用引擎宫位制。",
          "  · **相位**——`modern`（默认）＝引擎 orb 表；`classical`/`dual`＝古典技法段用**整宫相位**"
          "（只按星座关系：同座即合、星座相隔 3/9 即刑，不看度数）。"
          "现代段一律用引擎 orb 表。",
          "  各古典技法段（04／断语／古典判定）的段头都印了本次实际用的那一套；**换流派会换落宫与相位**。",
          "- **现代守护星（天蝎=冥王、水瓶=天王、双鱼=海王）与三王星、凯龙只作说明，不进入古典循环**：",
          "  它们不参与尊贵/接纳/互容，也不能替代庙主断事（与「外行星不守护星座」的古典共识一致）。",
          "- 次限／太阳弧属现代主流技法，本库**分层使用**，不与主星限/法达/主限混为一谈。"]
    return "\n".join(L) + "\n"


def guide_text(*, kind: str = "forecast", cmd_context: dict | None = None) -> list[str]:
    """`guide_md` 的**定宽纯文本版**（给 `完整报告.md` / `<盘名>_report.md` 的单文件报告）。"""
    from lib import verdicts as _vd
    scope = "／".join(t.name for t in _vd.TOPICS)
    _cmd = _guide_cmd_context(cmd_context)
    L = ["", "------------------------------------------------------------------------",
         "  【继续深测】本次覆盖了什么、再补哪些输入能解锁什么",
         "------------------------------------------------------------------------"]
    if kind in ("chart", "forecast"):
        L += [f"  本次已出断语的主题共 {len(_vd.TOPICS)} 个：{scope}",
              "  （失物／词讼／出行三条本质是问事 horary，只出**本命承诺层**）",
              "  再补什么 → 能解锁什么 → 下一条命令（" +
              ("命令已带本次实际出生参数/流派/宫制；<> 只换目录或年份" if _cmd
               else "把 <> 换成实际值") + "）：",
              f"    · 把出生时间精确到分钟 → 宫头/四轴/时限更稳 → "
              f"chart.py{_cmd} --time-sensitive 15 --outdir \"<产物目录>\"",
              "    · 给具体问题 + 年份 → agent 做定向应期（脚本按主题固定出）",
              f"    · 延长流年区间 → 更远应期 → "
              f"forecast.py{_cmd} --start-year <起> --end-year <止> --outdir \"<产物目录>\"",
              "    · 给对方出生数据 → 合盘 → 先各自 chart.py（沿用本次流派/宫制/经纬度时区），"
              "再 synastry.py --a <A>_params.json --b <B>_params.json",
              "    · 太阳返照/月返/三限 → 三者都已接入（日返逐年、月返逐月、三限每年一切片）",
              "    · 失物/找人/词讼等「当下问事」→ ⚠ 需提问时刻盘（horary），本引擎不产",
              "    · 给出现居城市 → 重置盘（宫位与四轴怎么变）→ "
              f"chart.py{_cmd} --relocate-city <城市> --outdir \"<产物目录>\"",
              "    · 校正经纬度/真太阳时 → --lat/--lng/--tz 显式给（替代 --city 查表）"]
    else:
        L += ["  本次已覆盖：跨盘相位 + 双向叠宫 + 关系合成盘（组合盘/中点盘、时空盘 Davison）"
              "（单盘结论不在本产物里）",
              "  再补什么 → 能解锁什么 → 下一条命令：",
              "    · 各自单独出一张本命盘 → 合盘要的 _params.json → chart.py … --outdir <目录>",
              "    · 调整紧密相位阈值 → synastry.py --a <A> --b <B> --orb-keep 4.0",
              "    · 要双轮盘图 → 上面的命令加 --chart",
              "    · 要看关系合成盘 → 已随产物一起出（口径见 references/05 §7.1）",
              "    · 要看时空次限 → synastry.py 加 --start-year <起年> --end-year <止年>（不给就不出段）",
              "    · 给具体关系问题 + 年份 → agent 按 references/05 做定向判断"]
    from lib import frames as _fr

    _t = _fr.get_tradition()
    if _fr.is_whole_sign():
        _house_cn = "整宫制（上升星座起算，自算；与引擎宫位制无关）"
        _aspect_cn = "整宫相位（只按星座关系，不看度数）"
    else:
        _house_cn = "引擎宫位制（默认 Placidus）"
        _aspect_cn = "引擎 orb 相位表"
    L += ["  口径：本产物断语以古典口径为准（庙主/尊贵/接纳/时限术）；",
          f"        坐标：{_fr.tradition_cn(_t)}——宫位＝{_house_cn}；相位＝{_aspect_cn}"
          f"（换 --tradition 会换落宫与相位；各古典段段头逐段声明）；",
          "        现代守护星（冥/天/海）与三王星、凯龙只作说明，不进入古典循环。"]
    return L


def appendix_md(*, params: dict, kind: str, version: str,
                degraded: dict | None = None,
                loc_notes: list[str] | None = None,
                tz_source: str | None = None) -> str:
    """`附论-精度与不确定性.md`：口径表 + 未验证边界 + 未接入清单。

    `degraded` 非空时，凯龙数据源一行必须写**实际**来源（Keplerian 近似 + 受影响点位），
    否则就会出现「本次并未用 se1，附论却断言 se1」的自相矛盾（v1.3.0 终审 🟠2）。
    `loc_notes` / `tz_source` 记录**出生地是怎么定的**（显式？查表？假定北京时间？）与
    地方时差提示——这是 v1.4.0 起城市查表带来的可追溯性。
    """
    birth = params.get("birth", {})
    config = params.get("config", {})
    from lib import civil_time                            # v1.7.0：LMT 口径行（单一权威）
    from lib import frames as _fr                          # v1.20.0：流派坐标（附论如实声明）
    if degraded:
        points = degraded.get("affected_points") or degraded.get("chiron") or "见报告抬头"
        chiron_row = (f"| 凯龙数据源 | ⚠ **本次降级**：未过环境首检，凯龙走 Keplerian 近似"
                      f"（非 se1）；受影响点位：{points} |")
    else:
        chiron_row = "| 凯龙数据源 | se1（`seas_18.se1`） |"
    # ── v1.6.0（C7 / F-05）：口径表**按 kind 分支出表** ────────────────────
    # v1.5.0 及以前这里写死「日月 8°、其余 6°（含半六合/梅花）+ 相位 7 种」，
    # 而本命实际是引擎默认（5 种主相位、6°/5°、日月 +1.5°）——**每份本命/流年产物
    # 都自带一张与自身正文矛盾、且违反 references/02 §7.3 硬约束的技术前提表**。
    # 8°/6° 只属于 `lib/contexts.py` 的**合盘/敏感度**路径。
    if kind == "synastry":
        orb_row = "| 容许度 | 日月 8°、其余 6°（含半六合 30°、梅花 150°）——**合盘口径**（`scripts/lib/contexts.py`） |"
        kind_row = ("| 相位种类 | 7 种（合/冲/刑/三合/六合 + 半六合 30° + 梅花 150°；"
                    "**无 45°/135°**）——**合盘口径** |")
        point_row = "| 参与点 | 14 点（十大行星 + 凯龙 + 北交点 + ASC + MC；**无 DSC/IC**）——合盘口径 |"
    else:
        orb_row = ("| 容许度 | **本命**相位由**引擎默认**决定：合/冲/刑/三合 6°、六合 5°，"
                   "日月 +1.5°（→ 日月主相位 7.5°、日月六合 6.5°）。"
                   "**合盘才用 8°/6°**（`scripts/lib/contexts.py`），不适用于本报告；"
                   "当前 `--time-sensitive` 扫描同样走引擎相位表（`lib/sensitivity.py`），"
                   "不套那一套（`references/02` §7.3） |")
        kind_row = ("| 相位种类 | **以本报告实际打印的为准**（引擎默认主相位："
                    "合／冲／刑／三合／六合；本产物**不套用合盘口径**，合盘另见 `references/02`）。"
                    "逐条误差见正文【本命相位】段 |")
        # v1.6.0（独立终审 S3）：本命相位表**含上升/天顶**（实测 28 条里 8 条涉及四轴），
        # 而流年的受相点集合不含四轴（`references/03`）。v1.5.0 那句「四分轴另见流年段」
        # 两边都不对，会被读成「本命也不含四轴」。
        point_row = ("| 参与点 | 本命相位**含上升/天顶**（四轴参与本命相位表）；"
                     + ("流年受相点集合**不含四轴**（见 `references/03`） |"
                        if kind == "forecast"
                        else "十大行星 + 凯龙 + 北交点 + 四轴 |"))
    L = ["# 附论 · 精度与不确定性", "",
         "> 本节由 `脚本` 生成；数据来源：`chart-data.json#/params`。", "", "## 口径表", "",
         "| 项 | 值 |", "|---|---|",
         f"| 流派（坐标） | {_fr.tradition_cn(_fr.get_tradition())}"
         f"（`--tradition`；宫位见下行、相位见「容许度」行） |",
         f"| 宫位制 | {config.get('house_system', '—')}"
         + ("（**现代段**；古典技法段的宫位按**整宫制**自算，见各段段头）"
            if _fr.is_whole_sign() else "（现代段与古典技法段同用此制）") + " |",
         f"| 黄道 | {config.get('zodiac_type', '—')} |",
         orb_row,
         point_row,
         kind_row,
         # v1.8.0（首轮独立审查 S3）：流年行运的容许度必须在口径表里声明（引擎 3°），
         # 否则读者无从判断「为什么这条流年成立、那条不成立」。
         *(("| 流年行运容许度 | 引擎 `PREDICTIVE_ACTIVE_ASPECTS = 3°`；报告只列**精准成相**"
            "（残余误差 < 0.05°），逐条时刻见 `流年相位.csv` |",)
           if kind == "forecast" else ()),
         f"| 出生时间 | {birth.get('local_datetime') or '—'}（{birth.get('timezone') or '—'}） |",
         # v1.8.4：缺值一律印「—」。以前直接用 f-string 插值，缺字段会把 Python 的 `None`
         # 印进交付物（占位串闸门扫到 `.md` 之后实测抓出：「纬 None，经 None」）。
         f"| 出生地 | {birth.get('city') or '—'}"
         f"（纬 {birth.get('latitude') if birth.get('latitude') is not None else '—'}，"
         f"经 {birth.get('longitude') if birth.get('longitude') is not None else '—'}） |",
         chiron_row,
         # v1.8.6（子代理实跑 Q2）：速度字段的来源要说清，否则与裸 swisseph 的末位差会被当成错
         "| 星体速度 | 取自引擎（`libephemeris`／se1 口径），本表**不另算**；"
         "与裸 swisseph 可能有末位差（实测 ~0.0001°/日，不影响相位判定） |",
         f"| 时区 | {birth.get('timezone', '—')}"
         + (f"（来源：{TZ_SOURCE_CN.get(tz_source, tz_source)}）" if tz_source else "")
         + " |",
         # v1.7.0（审计 P1-5 结案）：换成什么口径必须声明——v1.6.0 之前这条是「已知偏差」，
         # 现在算法已改（`lib/civil_time.py`），所以它从「未验证边界」升格为「口径表」一行。
         f"| {civil_time.POLICY_ROW} |",
         *(f"| 地方时差 | {n} |" for n in (loc_notes or [])),
         f"| 主星限 / 月限 | **整宫推进**；月限生日为起点、年 ÷ 12 等分（劫夺盘会披露与引擎宫头口径的差异） |",
         f"| 三分性 / 界 | **Dorothean 三分性**（日/夜/参与）＋**埃及界**（引擎只有这套；托勒密界属流派差异，未采用） |",
         f"| 法达 | **阿布·马谢尔版**（交点排在七星之后 = 70–75 岁，一轮 75 年；交点段不分子周期） |",
         f"| 太阳弧 | **真实太阳弧 · 黄经度量**（非 1°/年、非 Naibod 0.98564733） |",
         f"| 主限 | `rate_key = ptolemy`（引擎实现） |",
         f"| 接纳 | 「存在」= 落在对方尊贵里；「生效」= 两星之间还有相位；五档（庙/旺/三分性/界/面） |",
         f"| 互容计分 | Lilly：庙 +5、旺 +4；陷 −5、落 −4（只对古典七曜判尊贵） |",
         # v1.6.0（独立终审 S3）：分值口径必须声明，否则两套计分混用会翻结论
         f"| 偶然状态计分 | **引擎简化分**：角宫 +2 / 续宫 +1 / 果宫 0；逆行 −2；燃烧 −2 / 太阳光束内 −1"
         f"；hayz +1／否则入派 +1 或出派 −1（不叠加）；被两凶夹击 −2；偏快 +2／偏慢 −2"
         f"（`scripts/lib/verdicts.py`）。⚠ 与 `references/07` 引的 Lilly《CA》p.115（7/4/11 宫 +4、"
         f"2/5 宫 +3、6/8 宫 −2、光束内 −4）**不是同一套**——本报告一律用前者，比较时别混用 |",
         # v1.11.0（D 线）：现代/古典分层口径——断语一律古典，现代守护星/三王星/凯龙只作说明
         f"| 现代 / 古典分层 | 断语**以古典口径为准**（宫头古典庙主、必然/偶然尊贵、接纳互容、时限术）；"
         f"**现代守护星（天蝎=冥王、水瓶=天王、双鱼=海王）与三王星、凯龙只作说明，不进入古典循环**"
         f"——不参与尊贵/接纳/互容，也不能替代庙主断事。"
         f"**坐标**（v1.20.0 起）：宫位与相位由 `--tradition` 决定，"
         f"本次为 {_fr.tradition_cn(_fr.get_tradition())}"
         + ("——古典技法段按**整宫制**宫位与**整宫相位**取数（各段段头已声明）；"
            + ("现代段保留引擎宫位制，双轨时本命表（01）追加整宫宫位列"
               if kind == "chart" else
               "现代段保留引擎宫位制；整宫归属见 `04` 古典段与 `06` 断语/敏感性说明")
            if _fr.is_whole_sign() else "——古典技法段同样读引擎宫位制与引擎 orb 相位表") + " |", ""]

    L += ["## 不确定与撤回规则", "",
          "- 出生时间精度不足时，按 `SKILL.md` 第 1 层的降级表**撤回**上升/天顶/宫头/宫位归属等结论，"
          "只保留行星位置与行星之间的相位",
          f"- 本产物未提供你未给出的事件信息；任何「具体发生了什么」都不在产物里", "",
          "## 未验证边界", ""]
    L += [f"- {x}" for x in UNVERIFIED]
    L += ["", "## 本版未接入 / 引擎无实现", ""]
    L += [f"- {x}" for x in NOT_WIRED]
    L += [f"- {x}" for x in NOT_IMPLEMENTED_ENGINE]
    L += ["", "## 引擎未直接提供、已由本 skill 自研接入", ""]
    L += [f"- {x}" for x in SELF_DEVELOPED_ENGINE]
    # v1.6.0（D10 / F-06、F-11）：复核入口必须**真能跑通**——v1.5.0 给每份产物都印
    # 「`scripts/verify.py <params.json>`」，而 forecast/合盘产物里根本没有 `_params.json`，
    # 用户照这句话去复核只会撞空。
    name = birth.get("name") or "命盘"
    if kind == "chart":
        fact_row = f"- 逐行事实：`{name}_report.md`；机器可读：`chart-data.json`"
        verify_row = f"- 数据自检：`scripts/verify.py {name}_params.json`（本命入口会写这份文件）"
    elif kind == "synastry":
        fact_row = "- 逐行事实：`合盘_报告.md`；机器可读：`chart-data.json`"
        verify_row = _VERIFY_ROUTE_NO_PARAMS
    else:
        fact_row = ("- 逐行事实：`完整报告.md`；精确成相：`流年相位.csv` / `.json`；"
                    "机器可读：`chart-data.json`")
        verify_row = _VERIFY_ROUTE_NO_PARAMS
    L += ["", "## 复核入口", "",
          fact_row,
          verify_row,
          f"- skill 版本与发布状态：`CHANGELOG.md`（当前 `{version}`）"]
    return "\n".join(L) + "\n"


def _count_lines(entries: list[dict], fname: str) -> int:
    for e in entries:
        if e["file"] == fname:
            return e["lines"]
    return 0


# ─────────────────────────── md → HTML（单一权威：lib/report_render.py）
#
# v1.6.0：渲染器整体搬到 `lib/report_render.py`（与 `scripts/generate_report.py` 共用同一份），
# 本模块只留一个薄别名。**不许在这里再写第二套 md→HTML**——那正是「报告有两套实现」的病。
from lib import report_render as report_render  # noqa: E402

md_to_html = report_render.md_to_html
REPORT_FILE = report_render.REPORT_FILE


def _relativize(data, paths: tuple = ()):
    """把内嵌的**绝对路径**换成文件名，保证分层产物跨目录可复现（v1.3.0 终审 🟡）。

    `selfcheck.verify_one()` 会回传被测文件的绝对路径；直接写进 JSON/正文会让
    `chart-data.json` / `07-独立校验.md` / `report.html` 在不同目录下逐字节不同。
    调用方把「可能会出现在文本里的绝对路径」通过 `paths=` 传进来，这里统一替换
    （递归处理任意层级，包括容器里的字符串）。
    """
    if isinstance(data, dict):
        return {k: _relativize(v, paths) for k, v in data.items()}
    if isinstance(data, list):
        return [_relativize(x, paths) for x in data]
    if isinstance(data, str):
        for p in paths:
            if p and str(p) in data:
                data = data.replace(str(p), Path(str(p)).name)
        return data
    return data


def write_layered(outdir: str | Path, *, kind: str, version: str, command: str,
                  steps: dict[str, dict], data: dict, title: str, subtitle: str,
                  absent: dict[str, str] | None = None,
                  appendix: str | None = None,
                  degraded: dict | None = None,
                  paths: tuple = ()) -> dict:
    """写出全部分层产物，返回清单（写入 `chart-data.json#/files`）。

    `steps[key]` = {"body": list[str], "summary": str, "command": str, "data_source": str,
                    "selfcheck": list[str], "generator": str, "title_note": str}
    `paths` = 可能出现在文本里的绝对路径（会统一替换成文件名，保证跨目录可复现）。
    """
    outdir = Path(outdir)
    absent = dict(absent or {})
    if kind in ("chart", "forecast"):
        from lib import birth_sensitivity as sensitivity, product_cache
        data = dict(data)
        result = (sensitivity.compute(data["params"]) if (data.get("params") or {}).get("birth", {}).get("utc_datetime")
                  else {"status":"not_computed","note":"缺出生参数，未计算"})
        data["birth_time_sensitivity"] = result
        from lib import content_contract
        if tuple(int(x) for x in version.split(".")[:2] if x.isdigit()) >= (1, 28):
            data["content_contract"] = content_contract.build(data)
        data["timing_evidence"] = {"status":"annual_samples_only", "precise_overlap_computed":False,
                                   "note":"主星限与月限属同一技法；太阳弧仅为年度切片，不据此计算整年行动窗口"}
        provenance_path=outdir / "_provenance.json"
        provenance=json.loads(provenance_path.read_text(encoding="utf-8")) if provenance_path.is_file() else {}
        data["generation"]={"skill_version":version,"source_digest":product_cache.code_digest(),
                            "input":(data.get("params") or {}).get("birth",{})}
        from datetime import datetime, timezone
        provenance.setdefault("generated_at", datetime.now(timezone.utc).isoformat())
        provenance["generation"]={**data["generation"],"computed_at":provenance["generated_at"]}
        provenance_path.write_text(json.dumps(provenance,ensure_ascii=False,indent=2),encoding="utf-8")
        if "01" in steps:
            steps={**steps,"01":{**steps["01"],"body":steps["01"]["body"]+["",sensitivity.markdown(result)]}}
    if data.get("content_contract") and "06" in steps:
        from lib import content_contract
        steps = {**steps, "06": {**steps["06"], "body": content_contract.preface(data["content_contract"]) + steps["06"]["body"]}}
    entries: list[dict] = []
    payload: list[tuple[str, str, str]] = []
    titles = STEP_TITLES_BY_KIND.get(kind, STEP_TITLES)

    def _rel(lines):
        return [_relativize(x, paths) for x in lines]

    for key in step_keys(kind):
        if key not in steps:
            absent.setdefault(key, "本任务未包含该节")
            continue
        s = steps[key]
        md = step_md(key, body=_rel(s["body"]), command=_relativize(s.get("command", command), paths),
                     data_source=_relativize(s.get("data_source", DATA_FILE), paths),
                     selfcheck=_rel(s.get("selfcheck", ["数据已过 `scripts/verify.py`"])),
                     generator=s.get("generator", GENERATOR_SCRIPT),
                     title_note=_relativize(s.get("title_note", ""), paths),
                     extra_refs=s.get("extra_refs"), kind=kind)
        path = outdir / step_filename(key, kind)
        path.write_text(md, encoding="utf-8")
        entries.append({"key": key, "file": path.name, "summary": s["summary"],
                        "lines": len(md.splitlines()),
                        "generator": s.get("generator", GENERATOR_SCRIPT)})
        payload.append((key, f"{key} · {titles[key]}", md))

    appendix_lines = 0
    if appendix is not None:
        appendix = _relativize(appendix, paths)
        (outdir / APPENDIX_FILE).write_text(appendix, encoding="utf-8")
        appendix_lines = len(appendix.splitlines())
        payload.append(("appendix", "附论 · 精度与不确定性", appendix))

    toc = outline_md(entries, kind=kind, version=version, absent=absent,
                     command=_relativize(command, paths),
                     appendix_lines=appendix_lines, degraded=degraded)
    (outdir / TOC_FILE).write_text(toc, encoding="utf-8")
    payload.insert(0, ("toc", "00 · 目录（分层交付）", toc))

    data = _relativize({**data, "schema": SCHEMA, "skill_version": version, "kind": kind,
                        "degraded": degraded,
                        # v1.7.0（首轮独立审查 S3.2）：**命令必须进机器可读文件**——
                        # `报告数据.json#/meta.command` 与 `report.html` 的命令位都取这里；
                        # v1.6.0 之前 `chart-data.json` 里根本没有 command 字段，
                        # 于是渲染出来的命令位是空串（而 `html-report-guide` §2 规定它必填）。
                        "command": _relativize(command, paths),
                        "files": {e["file"]: {"lines": e["lines"], "generator": e["generator"]}
                                  for e in entries},
                        "layered": {"steps": [e["key"] for e in entries], "absent": absent}},
                       paths)
    (outdir / DATA_FILE).write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    # v1.6.0（A1/A2/A7）：HTML 不再由本模块拼 —— 交给 schema 驱动报告器。
    # 先把 `报告数据.json` 落盘（只存 md_digest；正文以磁盘 md 为源），再渲染 `report.html`。
    # 校验未过**不在这里阻断**（06 未补齐的骨架是正常中间态），阻断在 `--validate`
    # 与产物闸门；这里只把结论写到 stdout 与 报告数据.json#/meta/validation。
    res = report_render.publish(outdir, title=title, subtitle=subtitle)
    for w in res.get("warnings") or []:
        print(f"⚠ 报告校验警告：{w}")
    if res.get("errors"):
        print(f"⚠ 报告校验未通过（{len(res['errors'])} 项，可交付前必须清零）：")
        for e in res["errors"]:
            print(f"   - {e}")

    status = "草稿检查通过，待独立交付确认" if res.get("errors") == [] else f"未通过（{len(res.get('errors') or [])} 项）"
    print(f"报告渲染: {HTML_FILE} + {REPORT_FILE}（观感判据 "
          f"class/id {((res.get('stats') or {}).get('selectors'))} 个、"
          f"CSS {((res.get('stats') or {}).get('css_bytes'))} 字节；校验 {status}）")
    return {"toc": TOC_FILE, "data": DATA_FILE, "html": HTML_FILE,
            "report": REPORT_FILE,
            "steps": [e["file"] for e in entries], "absent": absent}
