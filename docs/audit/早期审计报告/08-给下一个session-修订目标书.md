# 08 · 修订目标书：astro-chart v1.6.0（handoff 给下一个 session）

> **本文件是任务书，不是报告。** 拿到它的 session 直接从「§2 开工前检查」开始执行，不要重新调研背景——背景与关键数字都在 §1、§4 里，已核过。
> 上位文档：`07-方法论复盘-六爻吠陀对照与改造方案.md`（方法论）+ `06-修改计划-基于随机盘实测.md`（缺陷清单）。**本文件只负责把它们编成可执行的层级目标。**

---

## §0 阅读顺序（先读这一节）

| 序 | 文件（绝对路径） | 用途 | 读法 |
|---|---|---|---|
| 1 | `C:\Users\Cyrux\Desktop\26.10.04-astro-chart审计报告\08-给下一个session-修订目标书.md` | **本文件**：目标层级、验收判据、红线 | 全文 |
| 2 | `C:\Users\Cyrux\Desktop\26.10.04-astro-chart审计报告\07-方法论复盘-六爻吠陀对照与改造方案.md` | **M-1～M-4 的原文证据与改造方案**（为什么这么做） | §1、§2 全文；§5 保留意见必读 |
| 3 | `C:\Users\Cyrux\Desktop\26.10.04-astro-chart审计报告\06-修改计划-基于随机盘实测.md` | **F-01～F-26 缺陷清单**（改什么、证据 file:line、验收判据） | §2（问题清单）、§4（修改计划三批次） |
| 4 | `C:\Users\Cyrux\Desktop\26.10.04-astro-chart审计报告\00-总报告.md` ～ `05-…审计报告.md` | 审计原始结论（P0/P1、13 组注入实验、151 项覆盖面） | **只作查找，不要逐篇通读**；实测数字直接采信 |
| 5 | `C:\Users\Cyrux\Desktop\26.10.04-astro-chart审计报告\随机盘-甲-流年2026-2028\` | **评审样本**：本次实跑的完整产物（30 个文件） | 改完后用它做 A/B 对比；`本命盘\随机盘甲_params.json` 可喂 `verify.py` |
| 6 | `C:\Users\Cyrux\.agents\skills\astro-chart\SKILL.md` | 硬规则 1–12、第 0–7 层门禁、维护原则「门禁只加不减」 | 全文（782 行） |
| 7 | `C:\Users\Cyrux\.agents\skills\astro-chart\docs\maintenance.md` | **「改 X 必须同步 Y」矩阵的唯一权威** + 发布流程 + 基线回录规则 | §3、§7（发布）、§（基线） |
| 8 | `C:\Users\Cyrux\.agents\skills\astro-chart\CHANGELOG.md` | 顶部条目 = 当前版本；输出变化必须先写原因 | 顶部 1–2 条 |
| 9 | 对照 skill（**可读、可学、⛔不可引用**） | 见 §6 | 按需 |

---

## §1 关键事实包（**已核实，不要重新复现**）

### 1.1 代码与环境基线

| 项 | 实测值 |
|---|---|
| skill 根 | `C:\Users\Cyrux\.agents\skills\astro-chart` |
| 版本 / 提交 | `SKILL.md` frontmatter `metadata.version: "1.5.0"`；HEAD `02c25a0b40508a360e14f93701402fe7858f03e4`；tag 最新到 `v1.4.0`（1.5.0 标「待发布」） |
| 解释器 | `C:\Users\Cyrux\.agents\skills\astro-chart\venv\Scripts\python.exe`（Python 3.14.4） |
| 依赖 | kerykeion 6.0.2 / pyswisseph 2.10.3.2 / sxtwl 2.0.7 / tzdata 2026.4 |
| 环境门禁 | **已就绪**：`preflight.py` exit 0，凭证 `.preflight.json`，`ts = 2026-10-04T04:25:32+00:00` |
| 目标版本 | 本次升 **v1.6.0**（破坏性方法论改造 + 用户可见输出变化） |

### 1.2 规模基线（用于判断「有没有改轻门禁」）

| 项 | 实测 |
|---|---|
| SKILL.md | 782 行 / 52 KB |
| references/ | 10 篇 / 751 KB / 377,068 字符 |
| scripts/ | 10 入口 + `lib/` 21 模块；`lib/city_data.tsv` 4,016 行 |
| tests/ | 18 个 `test_*.py` / **223 条**（194 快 / 29 慢） |
| `check_release_consistency.py` | **151 项** / 32.8 KB / 约 0.9 s |
| `release_check.py` | 端到端 **23–32 分钟**（**本次从未端到端跑过，必须补**） |
| CI | **无**（`.github/` 不存在） |

### 1.3 数值可信度（**不要动这层**）

`verify.py` 对本次随机盘全 PASS：宫位一致性 12/12；四柱 丙申年丁酉月辛丑日戊戌时；时区 UTC+8.0；**两引擎偏差 主行星 max 0.003′、宫头 max 0.003′、凯龙 0.001′**。审计侧外部真值（JPL Horizons DE441，55 组合）最大偏差 0.004′。
→ **结论：星历/四轴/宫位算法不改，只改参数化与兜底。**

### 1.4 观感与流程的三组对照数字（本次实测）

| 指标 | astro-chart | 六爻 liuyao | 吠陀 vedic |
|---|---|---|---|
| `report.html` class/id 选择器 | **0** | **65** | — |
| 内嵌 CSS | 1,367 B / 18 规则 | 9,188–9,508 B / 110–115 规则 | — |
| 报告生成脚本 | **无** | `generate_report.py` 74.7 KB + `html-report-guide.md` 23.8 KB | `build_report_html.py` 26.2 KB |
| 一致性检查 | 151 项 / 32.8 KB | 5 项 / 3.8 KB | — |
| CI | 无 | 无 | **有**，`on.push.paths` 只列 5 个文件 |
| 审查轮次 | 本次做了 2 轮 | **单轮制**（`SKILL.md:83`：「实测：多轮复审边际收益低、消耗大」） | 两阶段 + 修订须换新代理复审 |

（八字 `bazi/scripts/generate_report.py` 21.0 KB + 7.2 KB 指南；阳宅 `yangzhai-fengshui/scripts/generate_report.py` 17.5 KB —— **schema→脚本渲染是四家共性，astro-chart 是唯一例外**。）

### 1.5 astro-chart 自身的历史先例（说明「跑盘校准」不是新花样）

`lib/timing.py:75` 留着：**「（终审实测：10 张随机盘 4 张不一致，且年主星跟着错）」**。同类扫描已在主星限做过一次，**宫位标签 / 高纬 / 星历边界 / 破格输入上还没做**。

---

## §2 开工前检查（5 分钟，硬规则 12）

```powershell
$S='C:\Users\Cyrux\.agents\skills\astro-chart'; $PY="$S\venv\Scripts\python.exe"
& $PY "$S\scripts\preflight.py"; "PREFLIGHT_EXIT=$LASTEXITCODE"      # 必须 0
git -C $S status --porcelain                                          # 必须空
git -C $S log --oneline -1                                            # 记录 HEAD
& $PY "$S\scripts\check_release_consistency.py"; "CONSISTENCY_EXIT=$LASTEXITCODE"  # 改前基线 151/151
```

要求：**贴命令 + 退出码 + 关键 stdout**。没有回执 = 视为没做。
工作纪律：测试一律写 `%TEMP%`；只有用户要的产物才写桌面；桌面产物目录用
`C:\Users\Cyrux\Desktop\26.10.04-astro-chart审计报告\` 下的新子目录（本次评审样本就在那里）。

---

## §3 目标层级（L0 → L5）

### L0 · 总目标

> **把 astro-chart 从「靠 agent 自觉 + 每次全量跑闸门」改成「schema 驱动报告 + 单轮审查 + 按改动范围测」，并在此过程中消掉 F-01～F-26 的实质缺陷，发布 v1.6.0。**

**成功的定义（三条同时成立）**
1. agent **不再手写任何 HTML**；`report.html` 由脚本从固定 schema 渲染，观感判据达标（§5 G5）。
2. 第 6 层是**单轮**审查：委派一次 → 落盘修正 → 交付；`07-独立校验.md` 有机器可读的审查结论。
3. 测试按改动范围触发：改文档/`references/` 不得触发慢测；`release_check.py` 端到端 exit 0（**首次真实跑通并记录耗时**）。

---

### L1-A · 报告生成脚本化（对应 07 的 M-1）

| ID | 任务 | 落点 | 验收判据 |
|---|---|---|---|
| **A1** | 新增 `scripts/generate_report.py`：读 `{产物目录}/报告数据.json` → 渲染 `report.html`；**内嵌模板 + CSS**；agent 不再拼 HTML | 新文件 | 脚本 `--help` exit 0；对本次评审样本能生成 HTML |
| **A2** | 定义固定 JSON schema：顶层域 `meta` / `natal` / `transit` / `steps(01–07)` / `md_full(01–07 逐字)`；**字段名固定，不得随意增删**；数据源 = `chart-data.json`（机器权威）+ 各步骤 md 全文（**禁止凭记忆重写**） | 新文件 + `references/html-report-guide.md` | `references/html-report-guide.md` 存在，含 3 个顶层域的逐字段表 |
| **A3** | `md_full` 长度下限校验（防压缩）+ 占位文本拦截（`待补充`/`TODO`/`未做分析`/`仅含排盘信息`） | A1 的 `--validate` | 人为把 `md_full.step7` 截短 → `--validate` **exit 1 并阻断** |
| **A4** | 数值范围校验：`0 ≤ 度 < 360`、`1 ≤ 宫 ≤ 12`、orb 非负；**口径串与实际相位种类一致性**（附论写「7 种」而正文只有 5 种 → 报错） | A1 的 `--validate` | 注入 F-05 式矛盾 → 报错（当前 `product_check` 放行） |
| **A5** | 报告器 **故意做窄**：只支持标题/段落/加粗/行内码/有序无序列表/引用/表格/代码块/分隔线（照吠陀 `build_report_html.py` docstring 的 input contract 写法） | A1 docstring | docstring 里写明支持的 markdown 子集 |
| **A6** | 自建 class 体系（**≥ 40 个 class/id**）：`.chart-panel`（本命盘三栏）、`.aspect-grid`、`.verdict-box`、`.window-card`（应期窗口）、`.tag-retro`/`.tag-combust`/`.tag-dignity`、`.appendix-md`、`.badge-degraded`（降级徽章）、`.badge-review`（终审状态徽章） | A1 的 CSS | **class/id ≥ 40**（当前 0）；**CSS ≥ 6 KB**（当前 1.4 KB） |
| **A7** | 三个入口（`chart.py`/`forecast.py`/`synastry.py`）在写盘后调用报告器；`--republish-layers`：只重渲染、不重算 | 三个入口 | agent 补齐 `06` 后**一条命令**让 `report.html` 与 md 一致（消灭 F-20） |
| **A8** | `00-目录.md` 的行数/生成者由脚本从 JSON 回写，不再手写 | `lib/layers.py` | 手工改分步 md 后 `--republish-layers` 让登记与实际一致（消灭 F-24） |

**A 线直接消灭**：F-20（HTML 陈旧）、F-24（行数登记过期）、F-05 的一半（口径表由脚本生成，agent 改不动）。

---

### L1-B · 审查改单轮制（对应 07 的 M-2）

| ID | 任务 | 落点 | 验收判据 |
|---|---|---|---|
| **B1** | 第 6 层改为**单轮**：委派一次 → 按报告落盘修正 → **直接交付**；删除任何「复审/重新委派」语义 | `SKILL.md` 第 6 层；`chart.py:341`、`forecast.py:637`、`synastry.py:161` 的 `07` 文案 | 全库 grep「复审」语义 = 0 |
| **B2** | `07-独立校验.md` 增加固定小节 `## 独立审查结论`，含 `verdict` / `findings[].severity(S0–S4)` / `remediated[]` / `reviewed_at` | `lib/layers.py` + 三入口 | 该小节存在且 `verdict` 非空（消灭 F-25） |
| **B3** | 审查判据写成 **「重点核查项」**（六类高频错误，逐项独立重算、不从报告结论反推）：<br>① 口径串与产物实际不符；② 同一量在不同文件不同值；③ 引用星对/字段写错；④ 声称可机器核对但文件里没有；⑤ 宽 orb 未重筛（次限 3°）；⑥ 模板与年龄/场景不符 | `SKILL.md` 第 6 层 | 六类在 SKILL.md 里逐条列出，且与 §7 的易错点清单**一一对应**（机器校验） |
| **B4** | 把吠陀的 **fail-closed** 并进来：修正若改动了断语，必须在 `07` 里列出「改了哪一条 + 依据哪条修改项」；做不到不得交付 | 同上 | 反例注入：改了断语但不填 `remediated[]` → 闸门 FAIL |
| **B5** | 审查子代理 prompt 模板化（照六爻 `SKILL.md:818-854` 的写法：输入文件清单 + 审查项 A–D + 重点核查项 + 逆向思维要求 + 判据铁律 + 输出格式） | 新增 `references/独立审查协议.md` | 模板可直接复制使用；含「输入文件（缺文件直接判缺失，不臆测）」段 |

---

### L1-C · 缺陷修补（06 号文件「批次 1」，13 项）

| ID | 任务 | 落点（`06` 的编号） | 验收判据（可一行跑完） |
|---|---|---|---|
| **C1** | 自检宫位制参数化：从 `params` 取宫位制 → 映射 `swe.houses` 的 hsys 字节；整宫/等分自算比对 | `lib/selfcheck.py:181`（F-01） | 13 个 `--house-system` id 循环跑 `chart.py --verify`，**全部 exit 0**（当前 W → 宫头 761.245′ → exit 1） |
| **C2** | `swe.houses` 异常兜底 + 极区显式回退并**标注**；`check_engines`/`patch_chiron` 对 None/异常判 FAIL 而非崩溃 | `lib/selfcheck.py:157-181`、`lib/ephemeris.py:256-269`（F-02） | lat 66.6 / 80 / −89：**禁止 5 文件半成品**，要么完整产物要么问题清单 |
| **C3** | 行星取值为 None → 记 `degraded` 三处留痕，或直接 INPUT(3) 报「超出星历覆盖 1850-01-02…2149-12-31」 | `chart.py:54-56`（F-03） | 1850-01-01 不再缺 neptune/pluto 且 `degraded` 不为 None |
| **C4** | `paths=(tmp_params.name,)` → `paths=(tmp_params,)`（一字符） | `forecast.py:664`（F-04） | 同参数跑两次 forecast：17 个文件里**只有 `_provenance.json` 不同** |
| **C5** | 输入校验：`--tz` 必须能被 `zoneinfo` 解析、`--step > 0`、`--name` 净化（禁 `/ \ ..` 与控制字符）；`synastry` 路径检查提到环境门禁**之前** | `lib/inputs.py`、`lib/console.py`、三入口（F-07、F-08） | 8 条坏输入 **全部 exit 3 且无 traceback**；`--name "../escaped"` 不再写出 outdir |
| **C6** | 占位串黑名单改正则（`\bnan\b|NaN|None|待补充|TODO`）或只扫结构化字段 | `lib/product_check.py:33` | `--name tainan` / `Anand` / `Fernando` 三例 exit 0；注入 `None` 仍 FAIL |
| **C7** | `appendix_md` 按 `kind` 分支出表；容许度取 `contexts.ORB_*`；**删除「本命用 8°/6°」** | `lib/layers.py:278,302-304`（F-05） | 本命/forecast 附论里 `grep '日月 8°'` == 0；相位种类与 `01-本命盘.md` 实际一致 |
| **C8** | `references/06:347/348/377/29` 改为「本命容许度由引擎默认决定（主相位 6°、六合 5°、日月 +1.5°）；合盘/敏感度 8°/6°；**以报告实际打印为准**」 | `references/06` | 与 `references/02:466`、`01:520` 不再对撞；三个数字进一致性看守 |
| **C9** | 删掉 `07` 里的「未通过则任务**停在临时名**上」 | `chart.py:341`、`forecast.py:637`、`synastry.py:161`（F-13） | `grep -rn '临时名' scripts/` == 0；并把**用户可见文本**纳入一致性检查扫描面 |
| **C10** | 删掉重复的「agent 复核项」小节 | `lib/layers.py` / `lib/verdicts.py`（F-12） | `grep -c '^## agent 复核项' 06-断语与解读.md` == 1 |
| **C11** | **让自检结果影响退出码**：三入口默认跑 `verify_one`，`ok=False` → exit 1 | `chart.py:283-292,302`、`forecast.py:579,679`（F-19 / 审计 R11） | 降级环境下产物写 FAIL 时**进程必须 exit 1**（当前可 exit 0 交付带 FAIL 页的产物） |
| **C12** | 断语正文把「无成事机制」的**星对**写准（当前写「两象征星之间」实为「问事人象征星 vs 主象征星」） | `lib/verdicts.py`（F-21） | 正文出现「问事人象征星与主象征星之间无相位」，不再出现可被读成「两个事项主星之间」的句子 |
| **C13** | 统一 `06` 自述（头部「agent 生成」vs 尾部「脚本生成」） | `lib/layers.py` 第 06 步的 `generator` 字段（F-22） | 全文件只有一种口径 |

---

### L1-D · 测试与治理（M-3 + M-4 + 06 的批次 2/3）

| ID | 任务 | 落点 | 验收判据 |
|---|---|---|---|
| **D1** | `release_check.py` 加 `--changed`：用 `git diff --name-only` 映射到检查子集 | `scripts/release_check.py`（M-3） | 见下表映射规则 |
| **D2** | 映射规则（必须逐条实现） | 同上 | ① 只改 `references/`+`docs/`+`*.md` → **只跑一致性**（≈1 s）；② 改 `lib/verdicts.py`/`narrative.py` → 只跑 `verdicts`+`layers` 相关用例（< 4 min）；③ 改 `lib/ephemeris.py`/`engine.py`/`inputs.py` → 跑**快测**；④ **只有**改 `tests/baseline/**`、`lib/layers.py`、分块参数 → 才跑**慢测**（29 条，≈1246 s） |
| **D3** | 新增 CI：`.github/workflows/astro-chart.yml`，`on.push.paths` 只列会影响的文件（照吠陀 `native-calculator.yml` 写法）；job 跑「一致性 + 快测」 | 新文件 | 改一个 `references/` 文件 → CI 结论 **< 5 s**；改 `lib/verdicts.py` 一句 → **< 4 min** |
| **D4** | 新增 `scripts/calibrate_sweep.py`：默认 **10 张随机盘**（随机日期/时刻/城市表命中/宫位制）逐盘跑 `chart`+`forecast`+`verify`+`product_check` | 新文件（M-4） | 扫一遍 **≤ 10 min**；产出 `_calibration/report.json` |
| **D5** | 由 D4 生成 `references/易错点清单.md`（按 S0–S4 分级；每条 = 盘参数 + `文件:行` + 复现命令），并与 B3 的六类**一一对应** | 新文件 | 机器校验：清单条目 ↔ B3 六类无孤项、无缺项 |
| **D6** | `baseline.json` 要么逐文件接线断言、要么删表；把 `06`/`07`/`chart-data.json`/`report.html`/`附论`/`SVG` 纳入内容断言 | `tests/`（06 批次 3.1） | 故意改 `layers.py` 一句 06 文案 → 快测**必须红**（当前全绿） |
| **D7** | `product_check` 增加**语义抽样比对**（报告数值 vs params；`0≤度<360`、`1≤宫≤12`）；`_check_degraded` 通用化接三入口 | `lib/product_check.py`（06 批次 3.2） | 注入「报告太阳 9.04→19.94」「1 宫头改天蝎 229.47」两例**必须 FAIL**（当前 PASS） |
| **D8** | 一致性检查扩到**代码里的用户可见文本**（`chart/forecast/synastry/layers` 的字符串常量） | `check_release_consistency.py:188-194`（06 批次 3.3） | 改回「停在临时名上」→ 一致性检查红 |
| **D9** | 补 `check_release_consistency.py`/`release_check.py`/`setup.py`/`build_city_data.py` 的最小测试 | `tests/`（06 批次 3.4） | 各自 ≥1 条；故意改坏 151 项里的一项 → 有测试红 |
| **D10** | 批次 2 的产物级修正：主星限年份标签统一印 `起→止` 日期（F-09）；ZR 进 `chart-data.json`（F-10）；forecast 补机读 params 或把 `aspects` 加进 `chart-data.json`（F-06/F-11）；技法段截断显式声明（F-18g）；细相位 CSV 改名（F-23）；CSV 去 BOM（F-26） | `lib/render_classical.py:103,187-189`、`lib/verdicts.py:522-527`、`lib/layers.py`、`lib/timing.py`、`lib/report.py` | 同一 profection 在 `05`/`06` 里印出的日期区间逐字相同；`00-目录.md` 对 `chart-data.json` 的字段描述与实际键一致 |
| **D11** | 断语层：火/金强度相等时输出「**不作行业定性**」；事件候选按**年龄段**分层 | `lib/verdicts.py`（F-15、F-16） | age 70 不出现「开始独立/跳槽转岗」；火金相等盘输出含「不作行业定性」 |
| **D12** | 文档治理：§1.2 里所有会腐烂的数字（用例数/项数/耗时）改成运行时注入或不写精确值；`verify.py:9-11` docstring 与 `release_check.py:44` 注释改正 | `README.md`、`docs/maintenance.md`、`SKILL.md` | 这些位置不再出现过期数字 |

---

### L1-E · 发布与同步（`docs/maintenance.md` 矩阵是唯一权威）

| ID | 任务 | 验收判据 |
|---|---|---|
| **E1** | 版本升 v1.6.0：frontmatter → CHANGELOG 顶部条目 → README「当前版本」 | `check_release_consistency.py` 全绿 |
| **E2** | CHANGELOG 顶部写明**为什么可以变输出**（本次 A 线会改 `report.html`、C7 会改附论、C12 会改断语 = 用户可见变化） | CHANGELOG 顶部含「输出变化原因」段 |
| **E3** | 按矩阵同步：一致性检查项数、orb 常量、分层交付常量、退出码文本、缓存键构成 | 矩阵逐条核对通过 |
| **E4** | 若输出变化涉及基线覆盖范围 → 重录 `tests/baseline/` 并人工复核 diff，记录在 CHANGELOG | 复核 diff 记录存在 |
| **E5** | `git tag v1.6.0`（发布动作最后一步；**不移动已有 tag**） | tag 存在且 `git status` 干净 |

---

## §4 依赖与并行（建议排期）

```
A1 ──► A2 ──► A3/A4/A5 ──► A6 ──► A7 ──► A8
                                  │
B1/B2/B3/B4/B5  ──────────────────┤（B 与 A 可并行；B2 依赖 A1 的 JSON 出口）
                                  │
C1..C13  ──►（C 与 A/B 可并行，但 C7 必须等 A1 定型，否则附论要改两遍）
                                  │
D1/D2/D3  ──►（D1 依赖 C 全部落地后跑一次全量确认）
D4 ──► D5 ──► D9（D5 是 B3 的权威来源，建议 B3 先出草稿、D5 定稿后回填）
D6/D7/D8  ──►（D6/D7 依赖 A1，因为内容断言要打在报告器上）
                                  │
E1..E5  ◄── 全部完成后
```

**若只有一个串行 worker**：`A1→A2→A3→A4→A6→A7` → `C1..C13` → `B1..B5` → `D1..D3` → `D10/D11` → `D4/D5` → `D6/D7/D8/D9/D12` → `E1..E5`。

**最小可交付集（时间不够时只做这些，其余留到 v1.6.1）**：
`A1/A2/A3/A6`（报告脚本化 + 观感） + `C1/C2/C3/C4/C7/C11`（六条最致命的缺陷） + `B1/B2`（单轮审查 + 落盘结论） + `D1/D3`（按改动范围测 + CI）。
→ 这 14 项做完，L0 的三条成功定义即可成立。

---

## §5 验收门禁（分层，逐层给命令 + 退出码 + 关键 stdout）

### G1 · 单点验收
每个任务的「验收判据」列里的命令逐条跑过。**任一未过即停在那一层修，不许跳步**（SKILL.md 第 0–7 层哲学）。

### G2 · 行为矩阵（**新增回归，必须进 `tests/`**）

| 场景 | 期望退出码 | 期望产物 |
|---|---|---|
| 默认 Placidus | 0 | 全部 |
| `--house-system` 全部 13 个 id | 0 | 全部，且 `house_system` 如实 |
| lat 66.6 / 80 / −89 | 0 或 1（若判不可用） | **必须有完整分层产物或问题清单**，禁止 5 文件半成品 |
| 1850-01-01 / 1849-12-31 / 2150-01-01 | 3 | 0 文件 |
| `--tz Foo/Bar`、`--step 0`、坏 JSON、`--name "a/b"` | 3 | 0 文件、无 traceback |
| `--name tainan` | 0 | 全部 |
| `--name "../escaped"` | 3 | 0 文件，且 outdir 之外无写入 |
| forecast 同参数跑两次 | 0 | 仅 `_provenance.json` 不同 |
| 降级环境 + `--allow-degraded`，自检 FAIL | **1** | 产物可落盘但不得交付（当前 exit 0） |

### G3 · 总闸门
`& $PY "$S\scripts\release_check.py"` → **exit 0**，并**记录端到端耗时**（首次真实跑通；此前只有分解估算 0.9 + ~600 + ~1246 + ~50 ≈ 32 分钟）。

### G4 · 独立终审（**单轮**）
按 B5 的模板委派**一次**给上下文隔离的子代理；按 `07-独立校验.md` 的 `## 独立审查结论` 落盘；**不复审**。修正必须落到产物目录并显式记录「未通过项 + 修正内容」。

### G5 · 报告观感判据（**本次新增，人机各一半**）
- 机器：`report.html` 的 class/id 选择器 **≥ 40**；CSS **≥ 6 KB**；`--validate` 通过。
- 人看：用桌面评审样本 `随机盘-甲-流年2026-2028` 生成新报告，与旧 `report.html` 并排对比，**能一眼分出「盘面 / 断语 / 应期窗口 / 风险 / 附录全文」五层**。

---

## §6 红线（**违反任一条即视为本次失败**）

1. **不改星历/四轴/宫位算法**（§1.3 已过外部真值与实测双关）。
2. **不把 151 项一致性检查砍少**（六爻只有 5 项，那是因为它只查版本串）；只改**触发方式**。
3. **不删慢测**；只限制它的触发条件（D2 ④）。
4. **不在 CHANGELOG 写明原因前重录 `tests/baseline/`**（硬规则 8）。
5. **不许静默降级**：缺星历/缺行星必须三处留痕（报告抬头 / `_params.json` / `chart-data.json`）。
6. **门禁只加不减**（SKILL.md 维护原则）：可以补说明、加判据，不可以改轻、改少、改漏。
7. **⛔ astro-chart 文件内不得出现对别的 skill 的引用**：`check_release_consistency.py:504-531` 的 `banned = ("六爻","liuyao","卦例","摇卦","占卦","问卦","paipan","--from-json","铁律")` 守卫**保留**。
   → 但：**可读、可学、不可引用**。允许读 §0 第 9 项列的对照 skill 并把做法**用 astro-chart 自己的话说出来**。
8. **产物不完整不得交付**：`product_check` 不过 → exit 1、不交付。

---

## §7 效率约束（**这一节是上次超时的直接教训，必须执行**）

1. **不要重复复现审计已给的结果**。`00`–`05` 里的实测数字（角分数值、13 组注入实验、哈希、耗时）**一律直接采信**，只对**新发现**做最小验证。
2. **审查只委派一轮**（六爻 `SKILL.md:83`：「实测：多轮复审边际收益低、消耗大」）。上一轮我做了 2 轮还废掉一次。
3. **测试只跑与改动相关的子集**（D1/D2）。改文案、改 `references/` **不得**触发慢测。
4. **每步贴回执**：命令 + 退出码 + 关键 stdout；没有回执 = 视为没做（硬规则 12）。
5. **不要为"看起来更稳"而重复跑同一件事**：产物没变的文件不要重跑闸门。
6. **写清楚哪些没做**：交付时列「未做 / 未验证 / 未能复现」清单（上次审计就是这么做的，保持）。

---

## §8 交付物清单（DoD）

- [ ] 改完的 `C:\Users\Cyrux\.agents\skills\astro-chart`（v1.6.0）
- [ ] `scripts/generate_report.py` + `references/html-report-guide.md` + `references/独立审查协议.md`
- [ ] `scripts/calibrate_sweep.py` + `_calibration/report.json` + `references/易错点清单.md`
- [ ] `.github/workflows/astro-chart.yml`
- [ ] `CHANGELOG.md` 顶部 v1.6.0 条目（含**输出变化原因**）
- [ ] 版本三处同步 + `check_release_consistency.py` **全绿**（项数可能增加，**只会更多不会更少**）
- [ ] `release_check.py` 端到端 **exit 0** + 实测耗时记录
- [ ] 新 `tests/` 用例（G2 行为矩阵 + D6/D7/D8/D9）
- [ ] **一份「本次改了哪些验收判据」清单**：新增/改动的机器判据逐条列出，每条带验证命令（这是给下一个 session 的输入）
- [ ] 桌面产物：用评审样本重新生成的 `report.html`，与旧版并排留档
- [ ] 「未做 / 未验证」清单

---

## §9 一页速查（贴到执行时的便签）

- 目标：**schema 报告 + 单轮审查 + 按改动范围测**，出 v1.6.0。
- 先读：`08`（本文件）→ `07` 的 §1/§2/§5 → `06` 的 §2/§4 → `00–05` **只查不读**。
- 先做：`A1/A2/A3/A6`。
- 最致命 6 条缺陷：`C1` 宫位制自检、`C2` 高纬、`C3` 边界丢行星、`C4` 临时路径、`C7` 附论错口径、`C11` verify 不影响退出码。
- 不许：改算法、砍检查项、删慢测、静默降级、引用别的 skill。
- 必须：单轮审查、按范围测、每步留回执、`release_check` 端到端 exit 0。
