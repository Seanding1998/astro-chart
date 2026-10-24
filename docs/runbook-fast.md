> v1.27 执行优先规则：本手册的旧盘耗时与手修记录仅为历史。
> 源码缺陷先修源码；初审 FAIL 后不能凭执行者 final_status 交付；同一审查者必须逐项确认。
> `--republish-layers` 是草稿生成，`--validate` / `product_check` 默认正式交付。
> 年度叠加不是精确窗口；不重复固定 15 分钟撤回模板，以敏感性实算为准。

# 快速跑单手册（2026-10-23 实测复盘）

> **这是什么**：一次完整跑单（排盘 → 06 AI解读层 → 独立审查 → 修正 → 闸门）的**固定动作表**，
> 不是解读知识、不是领域规则，**不参与** `SKILL.md` 第 5 层的强制加载门禁。
> 目的只有一个：把「临场判断」换成「照表执行」，压掉子代理数量与 token 消耗。
>
> **适用**：单盘（`chart.py` / `forecast.py`）、合盘（`synastry.py`）的常规交付。
> 遇到本手册没覆盖的盘型（南北半球高纬、非 Placidus、合盘新分支）再回 `SKILL.md` 逐层读。

---

## §0 本次实测复盘（叶盘 2026-10-23，34 分钟、3 个子代理）

| 环节 | 本次实测 | 不满意在哪 | 下版做法 | 预计节省 |
|---|---|---|---|---|
| 起步 | 通读 `SKILL.md` 1.1k 行 + 12 篇 references 的节 | 读了大量「这轮用不上」的规则 | 只读本手册 + 路由表命中的最小节 | 2–3 min |
| 排盘 | `forecast.py` 四年 20 s | 没问题 | 照 §1 一条命令 | — |
| 06 AI解读层 | **2 个写手子代理并行 13 min**，各读 11–15 篇 references、写 6–7 卡 | 子代理太多；prompt 长；两个写手还要 Lead 合并复核；写作风格还要对齐 | **默认 0 个写手**：Lead 按 §2 卡模板直接写；只有主题 >16 个才拆 **最多 2 个** | 8–10 min（含合并） |
| 审查 | **1 个审查子代理 13 min**，自己从头核 100+ 引用 | 慢：没有「缺陷类型清单」，它把时间花在重新发现已知坑上 | 用 §3 固定 prompt + §4 缺陷类型 + §5 预扫描（Lead 先修零成本项） | 5–6 min |
| 修正 | 边修边 republish，6 轮；逐个文件手动改 | 反复渲染；改一处想一处；清单缺项后来才发现 | 按 §4 类型一次性修完，最后只 republish **一次** | 3–4 min |
| 闸门 | validate/product_check 跑了 3 轮 | 可合并到最后 | §6 只在最后跑一轮 | 1 min |
| 子代理数 | 3（2 写手 + 1 审查） | 用户明确要求收掉 | **硬上限 1 个**（仅审查）；写手默认 0 | — |

**结论**：目标 **18–22 分钟 / ≤1 个子代理**；超出时先检查是不是又「边想边生成」了。

---

## §1 标准路径（照抄，只替换 `<盘名>`、`<产物目录>`、出生参数）

### 1.1 默认＝现代盘（本 skill 的默认坐标系）

```bash
# 0) 环境门禁（必须 exit 0；凭证 .preflight.json）
cd ~/.agents/skills/astro-chart && venv/Scripts/python.exe scripts/preflight.py

# 1) 本命 + 流年 + 次限（默认 modern＝只出现代盘：Placidus + 引擎 orb 相位）
venv/Scripts/python.exe scripts/forecast.py \
  --name <盘名> --date <YYYY-MM-DD> --time <HH:MM> \
  --city <城市> --nation CN \
  --start-year <起年> --end-year <止年> \
  --outdir "<产物目录>"

# 2) 只排本命
venv/Scripts/python.exe scripts/chart.py \
  --name <盘名> --date <YYYY-MM-DD> --time <HH:MM> \
  --city <城市> --nation CN --outdir "<产物目录>"
```

- **不要**默认加 `--tradition dual`（会多出整套古典盘材料，时间与 token 都涨）。
- 只跑**一次**排盘脚本；不要为「看看输出」重复跑。
- 排盘不是瓶颈（四年约 20 s），**瓶颈在 06 与审查**——把时间放在 §2/§3。

### 1.2 需要古典盘时才显式开启

```bash
# 古占：整宫制 + 整宫相位（04/05 才是真古典坐标；会多写 古典盘/ 子目录）
venv/Scripts/python.exe scripts/forecast.py ... --tradition classical --outdir "<产物目录>"

# 对照学习：两张盘都给（现代段 + 古典段各自用本坐标系）
venv/Scripts/python.exe scripts/forecast.py ... --tradition dual --outdir "<产物目录>"
```

- `classical` 未显式给 `--house-system` 时默认 `W`（整宫）；`dual` 引擎留 `P`（否则「象限制对照」列会与主列逐行相同）。
- **默认 modern 下 04/06 仍会出现，但段头印的是「现代（象限制）」**——它们是古典技法段在
  现代坐标下的**口径对照版**，不能当古典结论引用；要真古典结论就切 `classical`。

---

## §2 06 AI解读层：卡模板（把「写什么、写在哪、必含什么」提前钉死）

### 2.1 槽位与写入方式

- 文件：`<产物目录>/06-断语与解读.md`；每主题一个 `### <主题>`，槽位行是
  `**AI解读**：⛔ 待 LLM 改写（…）`。
- **不要手改槽位**，用工具写（自动备份到 `_scratch/`、自动回显判据）：

```bash
# 一次性写入全部主题（把 <主题> 换成 TOPICS 里的名字）
for t in 自身与性情 求财 事业 感情 健康 学业 家宅与家庭 子女 人际与贵人 搬迁与迁移 出行与远行 词讼与争议 失物与寻回; do
  venv/Scripts/python.exe scripts/fill_plain_layer.py \
    --outdir "<产物目录>" --topic "$t" --from "<产物目录>/_scratch/改写-$t.md" --no-republish
done
# 全部写完再统一重渲染（不要每张卡都 republish）
venv/Scripts/python.exe scripts/generate_report.py --outdir "<产物目录>" --republish-layers
```

- 每张卡正文写到 `_scratch/改写-<主题>.md`（纯段落、无标题、不以 `>`/`|` 开头）。
- 写入后工具会打印 `_validate_plain_layer` 的判据；**必须 0 error**，warning 也要清零（行话解释类）。

### 2.2 先总论、再主题、后年度

从 content_contract 的事实快照归并三条主线；每张卡关联已有主线，补充该领域独有信息。
结论、范围与核验项登记到内容 JSON，正文不强制字数、建议数或加粗次数。
固定盘面条件留在规则分支区，实际经历无输入则尚未核验。
集中说明术语、敏感性及专业边界，不逐卡复制。

### 2.3 统一写入与检查

使用 compose_interpretation.py --outdir <目录> --from <内容JSON> --check 预检；
通过后去掉 --check 一次写入。具体字段见 SKILL 的 v1.28 内容生成契约。
fill_plain_layer.py 仅保留旧报告兼容；v1.28 新生成报告使用统一工具，禁止两套文字权威。
机器验收通过后仍须检查推导跨度、矛盾证据、主次和重复，不能以关键词齐全关闭内容问题。

---

## §3 唯一审查子代理（硬上限 1 个；prompt 固定，不自由探索）

**纪律**：
- 起 **1 个**上下文隔离的审查子代理；**禁止**「写手自查」、**禁止**另起第二位审查者。
- 只给它：产物目录、`SKILL.md` 第 6 层规则、`references/易错点清单.md`、**本手册 §4 缺陷类型**、07 落盘格式。
- **不要**把主流程的推理过程、结论、或大段 md 正文塞给它——它自己按文件核对。
- 它只写 `07-独立校验.md` 的「独立审查结论」四字段；**不许改 06 等任何文件**。
- 初审只用一位审查者；Lead 修完回填 `final_status` 与 `remediated`，由同一审查者定向确认修改项。

**prompt 模板（替换 `<产物目录>` 与本盘流派；更完整的协议见 `references/独立审查协议.md`）**：

> 你是第 6 层独立审查子代理，未参与计算与改写。把 06 的每句话当**待证**；你不负责修改，只负责找错，
> 不必给执行者留面子。
> 产物目录：`<产物目录>`；skill 根：`~/.agents/skills/astro-chart`；本次流派：`<modern/classical/dual>`。
> 先读：`SKILL.md` 第 6 层 + `references/独立审查协议.md`（A/B/C/D 审查项 + 判据纪律）+ `references/易错点清单.md` + 本手册 §4（P1–P10 缺陷类型）。
> ## 审查项目（逐项给通过/未通过）
> A **完整性**：分步产物齐、每份 `【本节·输出】` 四键在、references 摘录是真摘录；
> B **一致性交叉验证**：口径串 ↔ 附论 ↔ 实际相位表；同一量在 `05`/`06`/`chart-data.json` 逐字比；星对/字段是否写错；「可机器核对」的文件是否真的在目录里；
> C **七项审查项**：引用真实性 / 三层分离 / 表达技术 / 流派标注 / 专业边界 / 精度合规 / 加载合规；
> D **缺陷类型 P1–P10**：逐类判「本盘命中/未命中」，不要只挑本盘出现过的值；
> E **逆向思维**：先假设解读是错的，逐条找反证（依据在哪一行？反证条件触发了吗？反过来写盘面支不支持？）。
> 做法：06 每个度数/相位/日期/宫号/误差自己回 `chart-data.json`、`04`/`05`/`02`/`03`、`流年相位.csv` 查；references 摘录逐字 grep；AI解读层用只读 `_validate_plain_layer` 复核；口径串与 `附论` 对照。
> 判据纪律：只认文件里的字，不认印象；每条问题写「哪一行 → 错在哪 → 应改成什么」；严重度 S0–S4。
> 只写 `07-独立校验.md` 的 `## 独立审查结论`（verdict / reviewed_at / findings / remediated），其他文件一律只读。
> **回复只给**：verdict + 未通过项清单（编号 + 问题 + 应修正的落点）+ 逐类缺陷的命中结论；不要写长篇分析。

---

## §4 缺陷类型速查（按**模式**识别，不按具体盘/具体数值）

> 这些是**机制类**问题，换一张盘、换一个主题照样会出现。审查时**逐类**判「本盘命中/未命中」，
> 不要只盯本次实例。处置原则：以事实数据为准修产物，并在 `07-独立校验.md` 留痕；
> 确定性缺陷修源码并加回归测试后重建；基线按 §8 审阅更新。

| 类型 | 可泛化的症状 | 通用识别方法 | 处置（对任何盘都成立） |
|---|---|---|---|
| P1 同星自比 | 主题宫位含 1 宫时，P2 写「主象征星与上升宫主是同一颗星/两宫共主」，成色却按「合相」判 | 该主题 P2 的两行：主象征星 vs 上升宫主是否**同一颗星**；若是，再看成色句的相位名词与「本题内部相位」行是否一致 | 改成色/P5/断语/复核为「同一颗星→判据不适用」，或用真实星对的整宫相位重写；不得沿用「合相」 |
| P2 方向口径分叉 | 整宫相位方向（入相/出相）在 `古典盘/整宫相位表.md` 与 `06` 的 P2 里不一致 | 逐条取表 vs 06 vs 引擎 `movement`；三方不一致即命中 | 以「两星黄经速度差」或引擎 `movement` 为准校正**表**，06 不动；表末加「校订」注 |
| P3 角距冒充容许度 | P2 相位行写「（容许度 N°）」，N 是两星角距 | 机读相位表有 `orb`；对照该行数值是否等于 orb | 批量改「（两星实际相距 N°）」；AI解读层只写「实际相距」，不写 orb |
| P4 写死计数 | 06 头部/正文出现「N 篇」「N/N 命中」「N 条」这类数字 | grep 数字+篇/条/命中；与实际列表长度比 | 改成相对表述；需要数字时由脚本生成，不手写 |
| P5 内部脚手架泄漏 | `report.html` 可见正文出现「改写要求（LLM 必做）」「术语对照」「底稿/判据/成色/本库」 | 对 html grep 这些词；看是否落在 06 模板引用块 | 交付前删 06 里写给改写者的引用块（含术语表行），只留卡片与底稿/复核 |
| P6 目录登记与加载清单不一致 | `00-目录.md` 某步的 references 列 ≠ 该步头部「已加载 references」 | 两处逐项比 | 手改目录列（republish 只回写行数/生成者）；或让两处都以头部为准并注明 |
| P7 脚本口径表漏项 | `附论` 的计分/口径表少于 06 底稿实际使用的项 | 抽 06 底稿的加减式，逐项找附论有无 | 补表并注明「以底稿算式为准」；两边都改不了时在 07 记差异 |
| P8 边界值被当矛盾 | 返照盘年主 vs 主星限年主、次限切片日 vs 流年日界等，在**年界前一天**附近对不上 | 看差异是否只发生在「年界/切片边界」的一天内 | 通常是按返照时刻/切片日取值的**设计**，不是错；07 说明口径，不改数据 |
| P9 标签与数据源不符 | 某段抬头写的 `chart-data.json#/xxx` 字段在产物里不是那个名字/不是那份数据 | 抬头声明 vs 实际 JSON 路径 | 不改数值；07 记「标签笔误」，必要时手改抬头文字 |
| P10 闸门说明未同步 | `07` 的「闸门判据」条数少于 `product_check.py` 实际检查项 | 读 `product_check.py` 的判据清单 | 补全；说明文字必须覆盖所有阻断项 |
| P11 术语括号夹注（v1.24.0） | 卡片正文仍有「（术语＝解释）」式夹注 | 判据 warning「括号夹注」，或 grep `（[^）]{1,24}[＝=]` | 正文改 `[n]`，卡末加 `**注释**` 逐条列 `- [n] 术语：一句白话` |

---

## §5 预扫描（Lead 在起审查前跑，30 秒；把零成本项先修掉）

```powershell
$p = "<产物目录>\06-断语与解读.md"
# P1/P3/P4/P5/P6 的机器可查症状（有输出就按 §4 对应类型处置）
Select-String -LiteralPath $p -Pattern '两宫共主|同一颗星|（容许度\s*[0-9]|\d+/\d+\s*命中|改写要求|术语对照|LLM 必做'
Select-String -LiteralPath $p -Pattern '已加载 references：'
Select-String -LiteralPath "<产物目录>\00-目录.md" -Pattern '06-断语与解读'

# AI解读层机器判据（0 error 0 warning）
venv/Scripts/python.exe -c "import sys;sys.path.insert(0, r'<skill根>/scripts');from lib import report_render;import pathlib;print(report_render._validate_plain_layer({'md_full':{'06':pathlib.Path(r'<产物目录>\06-断语与解读.md').read_text(encoding='utf-8')}}))"
```

- 期望：第一条**无输出**（若只命中「不是「两宫共主」」这类**校订句**，属正常，人工看一眼）；
- 判据必须 `([], [])`；不为空先按 §4 修，再起审查。
- 预扫描不替代审查：它只清「已知且零判断成本」的项，审查仍按 §3 跑一轮。

---

## §6 交付闸门（草稿重渲染后执行正式交付检查）

```bash
venv/Scripts/python.exe scripts/generate_report.py --outdir "<产物目录>" --republish-layers   # 0
venv/Scripts/python.exe scripts/generate_report.py --outdir "<产物目录>" --validate           # 0
venv/Scripts/python.exe scripts/product_check.py "<产物目录>"                                 # 0
```

常见失败与一行修法：

| 失败 | 修法 |
|---|---|
| `07 … verdict 为空` / `final_status` 警告 | 07 的「独立审查结论」只留**一份**；`verdict` 原判保留，另写 `- final_status:`；若初审是 FAIL，必须再由**同一 reviewer** 写 `- confirmation:` 单行 JSON（覆盖全部 F 编号、每项 PASS+evidence、confirmed_at 带时区且不早于初审） |
| `审查记录与源记录不一致` | 不要手改 `报告数据.json`/HTML；修改 `07` 后跑 `--republish-layers` 重建派生数据 |
| `report.html 审查徽章…不一致` / `失效内部锚点` | HTML 是陈旧/手改副本；重跑 `--republish-layers`，并检查导航/风险区链接目标是否存在 |
| `06 … 缺键: 已加载 references：` | 【本节·输出】里必须逐字出现 `已加载 references：`（带冒号） |
| `报告陈旧` | 改了分步 md 后重跑 `--republish-layers` |
| `report.html 没渲染出 <svg` | 确认产物目录有本命盘 SVG，republish 会自动内嵌 |
| `口径串声明的相位种类…没有` | 附论口径表按实际打印的相位种类写，别把合盘 8°/6° 当本命 |
| `现代盘/古典盘 未登记` | 子目录必须被 `00-目录.md` 登记（`--republish-layers` 会补） |

---

## §7 token / 时间预算（超了先查哪里「边想边生成」）

| 环节 | 目标 |
|---|---|
| 首检 + 排盘（modern） | ≤1 min |
| 06 写作（Lead 直接写，0 写手） | 6–8 min |
| 预扫描 | ≤1 min |
| 审查（1 个子代理，按 §4 类型） | 8–10 min |
| 修正（按 §4 一次改完） | 3–5 min |
| 闸门（一轮） | ≤1 min |
| **合计** | **18–22 min**（开 `classical`/`dual` 另 +2–3 min） |

省 token 纪律（按收益排序）：

1. **子代理 ≤1 个**；写手默认 0 个。每个子代理的 prompt 都是一次完整上传，别用它传大段正文。
2. 不整读 `06`/`完整报告.md`/`02`；先用 `grep -n '^###|^## '` 定位再 `read` 取段。
3. references 按 `SKILL.md` 路由表取**最小节**；同一条规则不要在两篇里重复读。
4. 审查 prompt 只给**路径 + 清单**，不给结论、不给全文。
5. 修正阶段先列清单，**全部改完再 republish 一次**；不要每改一处就渲染。
6. 校验 `report.html` 用 `grep`（svg 数量、内部词），不要读整份 HTML。
7. 不在本轮生成「第二份交付说明」；`00-目录.md` 已承担导览。
8. 旧产物目录不删、不改名；新盘用 `<今天>_<盘名>_<类型>`。

---

## §8 给维护者：本次发现的两个脚本 bug（修法，本轮未改源码）

按「一轮审查后只修产物、不改 skill 源码」的纪律，本手册只记录修法；改源码要走基线重录（硬规则 8）。

1. `scripts/lib/verdicts.py`：主题宫位含 1 宫时，`_aspect_between(asc_ruler, chief[0])` 可能是**同一颗星自比**。
   修法：先判 `asc_ruler == chief[0]` → 走 `shared_ruler`（判据不适用），再走相位分支；或给 `_aspect_between` 加自比守卫。
2. `scripts/lib/frames.py::_movement`：只按 `+figure` 取偏差，`360−figure` 情形方向取反。
   修法：按两天体黄经差归一化到最短弧，再比较速度差符号。

两处修复都会**有意图地改变输出**：先在 `CHANGELOG` 写明原因，再按 `docs/maintenance.md` 重录 `tests/baseline/`，
最后跑全量 `scripts/release_check.py`（不要只跑 `--changed`）。

---

## §9 改动分级：改什么、跑什么（用户 2026-10-23 口径）

不要一律跑全量回归。先分级，再决定验证范围：

| 级别 | 典型改动 | 必跑 | 不跑 |
|---|---|---|---|
| **L1 展示串/文案** | 「人话解读→AI解读」、措辞、加粗/注释规则、手册文字 | 相关**单测**（如 `test_fill_plain_layer` / `test_review_protocol` / `test_verdicts` / `test_product_check`）+ `check_release_consistency.py`；若产物字节变化，跑一次 `tests/_capture_baseline.py` 后只跑 `test_baseline_hashes.py` | 全量 `release_check.py`、慢测、`--changed` |
| **L2 输出结构/模板段** | 06 骨架段、报告分段、字段名 | 一致性 + `release_check.py --changed`（含快测）+ 基线重录 | 慢测（除非碰分块/输出中立性） |
| **L3 算法/默认值/坐标** | 默认流派、宫位制、相位口径、计时法 | `release_check.py --changed` 全量（含慢测）+ 基线重录 + 人工复核 diff | — |
| **L0 纯文档** | 只改 `docs/`、注释 | `check_release_consistency.py` | 所有测试 |

纪律：
1. **标 L1 就别跑 L3**——标签/文案类改动跑全量回归是浪费（2026-10-23 实测：为「人话解读→AI解读」跑了一次 ~3 分钟的闸门，属过度验证）。
2. 但**产物字节会变的 L1**（06 骨架/字段名进产物）仍要**重录基线**；只跑 `test_baseline_hashes.py` 这个单点，不跑全量。
3. 判定不了级别 → 按高一级处理；宁可多跑一层，也不要带着未知改动交付。
4. 每条改动在提交信息/CHANGELOG 里写清级别与跑过什么，供下一次复用。



审查记录须有稳定 `reviewer` 与带时区 `reviewed_at`；confirmation.reviewer 必须与原reviewer相同，confirmed_at为合法带时区ISO时间且不早于初审。文本字段只作过程留痕，不替代真实独立审查授权。
