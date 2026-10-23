# 规则编号注册表（维护索引）

> **本文件是维护索引，不替代任何执行规则。** 每条规则的**定义源**在别处（`SKILL.md`／各篇
> 领域知识／代码），本表只负责「编号 → 名称 → 定义源 → 相关文件 → 防错目的」的可查性。
>
> 改规则的正确顺序：**先改定义源**，再同步本索引、`CHANGELOG`、相关脚本与判据
> （`scripts/check_release_consistency.py` 会逐条核对「定义源是否存在、编号是否唯一」）。
>
> 编号段：
> - `AR-*`：全局硬规则（定义源 `SKILL.md`）。**A**stro **R**ules。
> - `WF-*`：工作流与门控（定义源 `SKILL.md` 各层／`scripts/lib/exitcodes.py`／`docs/`）。**W**ork**f**low。
> - `PR-*`：解读原则（定义源在各篇领域知识）。**P**rinciple。
> - `GK-*`：格局（定义源 `references/格局速查.md` ＋ `scripts/lib/patterns.py`）。**G**e**K**u（格局）。
>
> 产物里的引用一律用**锚点**（`NN-x.y` 指篇内小节、`GK-nn` 指格局），形如 `（锚点 09-3.3）`；
> 锚点解析的唯一实现在 `scripts/lib/anchors.py`，写错锚点会被判据拦下。

## 一、`AR-*` 全局硬规则（12 条）

| ID | 名称 | 类型 | 定义源 | 相关文件 | 防错目的 | 维护备注 |
|---|---|---|---|---|---|---|
| AR-01 | 先过环境门禁 | 运行协议 | `SKILL.md § 硬规则（编号，与门禁配套）` | `scripts/preflight.py` | 防止带着缺星历的环境算出「看起来正常」的盘 | 改首检项要同步第 0 层与回执要求 |
| AR-02 | 产物目录显式给 | 运行协议 | `SKILL.md § 硬规则（编号，与门禁配套）` | `scripts/{chart,forecast,synastry}.py` | 防止测试与半成品污染桌面、产物散落找不回 | 新增入口脚本必须同样要求 `--outdir` |
| AR-03 | 经纬度必须来自用户或城市表 | 数据权威 | `SKILL.md § 硬规则（编号，与门禁配套）` | `scripts/lib/cities.py` | 差 1° ≈ 100 公里，宫位错位且看不出来 | 城市表更新要补测试 |
| AR-04 | 上升/宫位读 `_params.json`，禁止反推或重算 | 数据权威 | `SKILL.md § 硬规则（编号，与门禁配套）` | `scripts/lib/engine.py`、`scripts/lib/contexts.py` | 防止同一件事两套实现各自为准（历史上真出过） | 新增宫位口径要走 `engine.py` 单一入口 |
| AR-05 | 数据未过 `verify.py` 不得进入解读 | 数据权威 | `SKILL.md § 硬规则（编号，与门禁配套）` | `scripts/verify.py`、`scripts/lib/selfcheck.py` | 防止把错的盘解释得头头是道 | 阈值变更要同步 `docs/maintenance.md` |
| AR-06 | 解读前必须按加载条件表加载并摘录关键句 | 数据权威 | `SKILL.md § 硬规则（编号，与门禁配套）` | `SKILL.md § 参考资料加载条件表（唯一源点）` | 防止纸面合规、凭记忆即兴 | 只写文件名不算，摘不出关键句＝没读 |
| AR-07 | 终审由独立子代理执行 | 审查协议 | `SKILL.md § 硬规则（编号，与门禁配套）` | `references/独立审查协议.md` | 防止自查把问题包装成「已通过」 | 一次独立审查＋定向确认；FAIL 后同一 reviewer 逐项 confirmation，修正改动结论必须在 `07` 列明 |
| AR-08 | 基线不许随手重录 | 运行协议 | `SKILL.md § 硬规则（编号，与门禁配套）` | `tests/baseline.json`、`tests/_capture_baseline.py` | 防止把回归保护洗白成「反正跑过了」 | 先在 `CHANGELOG` 写「为什么可以变」 |
| AR-09 | 不许静默降级 | 运行协议 | `SKILL.md § 硬规则（编号，与门禁配套）` | `scripts/lib/layers.py`、`scripts/lib/exitcodes.py` | 防止看起来正常但其实不准 | `--allow-degraded` 必须三处留痕 |
| AR-10 | 断语有据、不渲染恐惧、专业领域不越界 | 表达规范 | `SKILL.md § 硬规则（编号，与门禁配套）` | `references/06-报告口径与边界.md § 4.1` | 防止用恐惧留客、越界替人做医疗/法律/财务决定 | 高危话题走 `06-4.1` |
| AR-11 | 产物不完整不得交付 | 运行协议 | `SKILL.md § 硬规则（编号，与门禁配套）` | `scripts/product_check.py` | 防止空报告/截断报告/占位文本被当成品 | 闸门不过就 `exit 1` |
| AR-12 | 每一步要留回执（命令＋退出码＋关键输出） | 运行协议 | `SKILL.md § 硬规则（编号，与门禁配套）` | `SKILL.md § 全链路：层级与门控` | 防止假跑、拿上一轮输出冒充这一轮 | 首检回执还要给 `.preflight.json` 路径与 `ts` |

## 二、`WF-*` 工作流与门控（12 条）

| ID | 名称 | 类型 | 定义源 | 相关文件 | 防错目的 | 维护备注 |
|---|---|---|---|---|---|---|
| WF-01 | 环境门禁（第 0 层） | 门控 | `SKILL.md § 第 0 层 · 环境门禁` | `scripts/preflight.py` | 星历/时区缺件时不排盘 | 与 `exitcodes` 的 ENV=2 一致 |
| WF-02 | 退出码三段契约（0/1/2/3） | 契约 | `scripts/lib/exitcodes.py` | `SKILL.md § 非 0 退出码处置表（唯一来源：\`scripts/lib/exitcodes.py\`）` | 防止把「输入错」当「数据错」处理 | 新增退出码要先改 `exitcodes.py` |
| WF-03 | 交互协议：必须反问且只问一轮 | 运行协议 | `SKILL.md § 第 1 层 · 交互协议（⑤）` | `scripts/lib/inputs.py` | 防止瞎猜经纬度/时间、或反复追问打断用户 | 降级路径见同层「降级路径」小节 |
| WF-04 | 产物目录与分层交付形态 | 运行协议 | `SKILL.md § 第 2 层 · 产物目录（⑦）` | `scripts/lib/layers.py` | 防止产物散落、命名不统一 | 分层形态见第 7 层 |
| WF-05 | 事实计算与相位口径 | 契约 | `SKILL.md § 第 3 层 · 事实计算` | `scripts/lib/contexts.py` | 防止不同产物用不同 orb | 「各产物的相位口径」表是唯一权威 |
| WF-06 | 数据可信门禁（第 4 层） | 门控 | `SKILL.md § 第 4 层 · 数据可信门禁` | `scripts/verify.py` | 防止两引擎偏差超阈值仍进入解读 | 与 AR-05 配套 |
| WF-07 | 加载条件与关键句摘录 | 门控 | `SKILL.md § 参考资料加载条件表（唯一源点）` | `scripts/lib/layers.py`（`REF_GUIDE_*`） | 防止该读的没读、读了没摘 | 改条件只改源点表 |
| WF-08 | 独立审查（第 6 层，一次独立审查＋定向确认） | 审查协议 | `SKILL.md § 第 6 层 · 独立审查门禁（④ 审查不可代）` | `references/独立审查协议.md` | 防止自查放水 | A 项＝锚点真实性；FAIL 后同一 reviewer 写 confirmation |
| WF-09 | 产物完整性闸门（第 7 层） | 门控 | `SKILL.md § 第 7 层 · 交付（产物完整性闸门）` | `scripts/product_check.py` | 防止半成品交付 | 与 AR-11 配套 |
| WF-10 | 基线重录程序（把历史输出重新录成参照） | 运行协议 | `tests/_capture_baseline.py` | `tests/baseline.json`、`docs/maintenance.md` | 防止基线漂移被忽略 | 重录后必须人工核对差异 |
| WF-11 | tag 纪律（创建后不得移动） | 治理 | `docs/maintenance.md` | `scripts/check_release_consistency.py` | 防止发布标记被悄悄改指 | `v1.6.0` 冻结在 `3db7152` |
| WF-12 | 锚点纪律（产物结论必须带锚点） | 契约 | `references/00-知识库总则.md § 5` | `scripts/lib/anchors.py` | 防止结论无据、指到空房子 | 锚点必须可解析，判据机器校验 |

## 三、`PR-*` 解读原则（15 条）

| ID | 名称 | 类型 | 定义源 | 相关文件 | 防错目的 | 维护备注 |
|---|---|---|---|---|---|---|
| PR-01 | 主相位强度排序（合＞冲＞三合＞刑＞六合） | 判读原则 | `references/02-相位与容许度.md § 3.1` | `references/02-相位与容许度.md § 5.6` | 防止把「排序」当成实测强度 | 属于叙述约定，不是实证结论 |
| PR-02 | 主/次相位边界与降级 | 判读原则 | `references/02-相位与容许度.md § 3.4` | `references/02-相位与容许度.md § 7.2` | 防止用宽容许度把半合/梅花当主相位 | 降级表在 7.2 |
| PR-03 | 本命 orb ＝ 引擎默认（6°/5°＋日月 1.5°） | 契约 | `references/02-相位与容许度.md § 7.3` | `scripts/lib/engine.py` | 防止对外声称本命用 8°/6° | 8°/6° 只属合盘与敏感性扫描 |
| PR-04 | 行运分层模型 | 判读原则 | `references/03-行运.md § 3.1` | `references/03-行运.md § 4.2` | 防止把「落宫」与「成相」混为一谈 | 外行星先降权 |
| PR-05 | 次限只给阶段、不给日期 | 判读原则 | `references/04-次限.md § 6-6` | `references/03-行运.md` | 防止用次限定具体日子 | 要日期走流年 CSV |
| PR-06 | 次限容许度专用（1°–1.5°） | 契约 | `references/04-次限.md § 4-2` | `scripts/lib/timing.py` | 防止用本命 orb 把相位拉长到六到八年 | 引擎默认 3.0° 与解读层收窄要分别声明 |
| PR-07 | 合盘必须双向（叠宫 A→B 与 B→A） | 判读原则 | `references/05-合盘.md § 3.2` | `scripts/synastry.py` | 防止单向叠宫冒充互动机制 | 跨盘相位 CSV 是单向写入 |
| PR-08 | 正向相位 ≠ 和谐，紧张相位 ≠ 坏 | 判读原则 | `references/05-合盘.md § 4.5` | `references/02-相位与容许度.md § 3.1` | 防止吉凶化措辞 | 与 PR-01 配套 |
| PR-09 | 三层分离写法（事实／传统／我们的解读） | 表达规范 | `references/06-报告口径与边界.md § 3.1` | `references/06-报告口径与边界.md § 6.0` | 防止把象征说成实证、把解读说成事实 | 无条件加载 06 |
| PR-10 | 高危话题处置与不做行为指令 | 边界 | `references/06-报告口径与边界.md § 4.1` | `references/06-报告口径与边界.md § 2.2` | 防止医疗/法律/财务越界 | 健康类禁止给西医病名 |
| PR-11 | 宫主星取法 ＋ 主星状态必须连读 | 判读原则 | `references/07-宫主星与接纳互容.md § 3.1` | `references/07-宫主星与接纳互容.md § 4.1` | 防止「取到宫主星就下断语」 | 状态分本质与偶然两轴 |
| PR-12 | 接纳两栏：存在 / 生效 | 判读原则 | `references/07-宫主星与接纳互容.md § 5.4` | `scripts/lib/dignity.py` | 防止把「有接纳」当「必成」 | 生效要求有相位 |
| PR-13 | 应期五层分工与叠加 | 判读原则 | `references/08-应期与断事.md § 3.1` | `references/08-应期与断事.md § 4.4` | 防止多层混读、拿一层当结论 | 叠加规则见 3.4 |
| PR-14 | 断语五段式骨架 | 表达规范 | `references/09-断语模板与判断流程.md § 4.0` | `scripts/lib/verdicts.py` | 防止只有结论没有依据与反证 | 每段都要能回落到锚点 |
| PR-15 | 盘型档位＝实务地位，不是有效性排序 | 判读原则 | `references/10-盘型选择与优先级.md § 3.4` | `references/10-盘型选择与优先级.md § 3.1` | 防止把「必备」读成「更准」 | 带「／」的行不得写成定论 |

## 四、`GK-*` 格局（8 条）

> 判据与读法的**可读版**在 `references/格局速查.md`（§ 一 判据总表、§ 二 逐条读法）；
> 检测实现是唯一权威：`scripts/lib/patterns.py`（`detect()`）。

| ID | 名称 | 类型 | 定义源 | 相关文件 | 防错目的 | 维护备注 |
|---|---|---|---|---|---|---|
| GK-01 | 大三角 | 格局 | `references/格局速查.md` | `scripts/lib/patterns.py` | 防止把「顺」读成「好」、把天赋区读成好事 | 三条三合全连；最大 orb ≤ 3° 为严格 |
| GK-02 | T 三角 | 格局 | `references/格局速查.md` | `scripts/lib/patterns.py` | 防止把顶点读成「最惨的星」 | 顶点是压力出口 |
| GK-03 | 上帝之指（Yod） | 格局 | `references/格局速查.md` | `scripts/lib/patterns.py` | 防止把宽 orb 的两个梅花凑成 Yod 并用来定时 | 梅花效力收紧 |
| GK-04 | 星群（Stellium） | 格局 | `references/格局速查.md` | `scripts/lib/patterns.py` | 防止把星群一律读成「最强」、或算进凯龙/交点 | 只算十大行星、同星座 ≥3 |
| GK-05 | 劫夺宫 | 格局 | `references/格局速查.md` | `scripts/lib/patterns.py` | 防止把「劫夺＝削弱」当定论 | 象限制口径；整宫制无劫夺 |
| GK-06 | 互容格局 | 格局 | `references/格局速查.md` | `scripts/lib/dignity.py` | 防止把单向接纳当互容、或把互容当万能解药 | 按无序对合并双向 |
| GK-07 | 合轴 | 格局 | `references/格局速查.md` | `scripts/lib/patterns.py` | 防止把 4°–8° 的合相也说成合轴 | 口径 ≤ 3° |
| GK-08 | 孤星 | 格局 | `references/格局速查.md` | `scripts/lib/patterns.py` | 防止把孤星读成「这颗星没用」 | 意义几乎全在落宫 |
