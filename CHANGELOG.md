# Changelog

> **版本权威**：`SKILL.md` frontmatter 的 `metadata.version` 是唯一权威。本文件顶部条目
> 必须与它一致，由 `scripts/check_release_consistency.py` 机器校验（漂移即退出码 1），
> 并由 `scripts/release_check.py` 纳入发布闸门。

## v1.1.0 (2026-10-03，开发中)

> 从这一版起**发布治理是强制的**。v1.0.0 是「能跑起来的最小框架」，允许没有版本号、
> CHANGELOG、发布入口；v1.1.0 起不允许。

### ①发布治理（本版立项）
- `SKILL.md` frontmatter 新增 `license` 与 `metadata.version`，并明确它是**唯一权威**。
- 新增 `CHANGELOG.md`（本文件）与 `README.md`（人面向的上手文档）。
- 新增 `scripts/check_release_consistency.py`：把上一版**手写在文档里、无人看守的数字**
  全部变成机器校验——版本、引擎版本、分块参数、容许度、自检阈值、点位/相位集合、
  星历文件字节数、任务目录命名示例、许可证三方一致。只读，漂移即退出码 1。
- 新增 `scripts/lib/version.py`：程序侧读取 `SKILL.md` 版本（不再各处复制版本号）。
- `requirements.txt` 补钉 `libephemeris==3.2.1`、`pyswisseph==2.10.3.2`
  （此前只有 kerykeion 被钉；底层引擎漂移会让行星位置静默变化）。
- 打 tag：`v1.0.0`（事后补标基线）、`v1.1.0`（本版）。

### ②单一发布入口
- 新增 `scripts/release_check.py`：一条命令跑完 首检 → 快测 → 慢测 → 边界断言 →
  一致性检查，并给出统一退出码。
  起因：上一版发布前要分两批手敲（快测约 8.6 分钟 + 慢测约 12.2 分钟），而慢测用
  `-m slow` 标记的 19 条**最容易被跳过**——它们恰恰是输出中立性与分块一致性这两条
  最关键的判据。

### ⑦任务目录协议（用户明定流程）
- 每次任务的流程固定为：**先在桌面建临时名文件夹 → 所有产物写进去 → 生成报告文件
  → 最后一步才把文件夹改成终名**。
- 新增 `scripts/lib/case_dir.py` 与 `scripts/case.py`（`new` / `rename` / `list` /
  `path` / `show`）。
- `chart.py` / `forecast.py` / `synastry.py` 在**不给 `--outdir`** 时自动走这套；
  显式给 `--outdir` 时行为不变（测试与脚本化调用不受影响）。
- 附带好处：跑一半失败的任务会停在临时名上，目录名一眼看出「这次没跑完」。
- 桌面路径三平台回退：Windows `~/Desktop`（含 OneDrive 重定向）→ macOS → Linux
  `~/Desktop` / `~/桌面` → 无桌面环境回退 `~/.astro-chart/cases/`；
  可用 `ASTRO_CHART_CASES_DIR` 覆盖。

### 口径审计：四条口径不一致 + 一个静默全错
- **修复静默全错**：`lib/contexts.py` 的跨盘相位「运动」列写成
  `rate = abs(_orb_rate(...))` 之后又判 `rate < 0`——恒为假，本人×叶 95 条跨盘相位的
  「运动」**全部**是「出相」。改为不取绝对值；**四轴行改标 `—`**（`load_chart` 给
  ASC/MC 塞的 360°/天只是占位速度，算出来的方向是假值）。
  新增回归测试：断言两种方向都出现、四轴必须是 `—`、给方向的必须都是行星行。
- **修正文档错误说法**：README 曾宣称 `流年相位.csv` 含「orb、入相/出相」，
  而真实列只有 `北京时间,年,月,流年星,相位,本命点,残余误差`——**没有本命宫位、没有逆行、
  没有入相/出相**。新增 `forecast.EVENT_COLUMNS` 作为唯一权威，SKILL.md / README 与它
  的一致性由 `check_release_consistency.py` 与测试两边看守。
- **新增「各产物的相位口径」总表**（SKILL.md 第 3 层）。此前文档只写了合盘那一套
  （8°/6°），容易被误当成全局口径。真实情况是五个产物三套口径：

  | 产物 | 相位集合 | 容许度 |
  |---|---|---|
  | 本命 `_report.txt` / `_params.json` | 五种主相位（无半六合/梅花） | 引擎默认，实测最大 orb 7.06–7.09° |
  | 流年 CSV/JSON | 引擎默认系 | 只输出残余误差 < 0.05° 的精准成相（无「在运区间」） |
  | 次限段 | 报告写明「3° 内」 | 引擎决定 |
  | 合盘 CSV | 主相位 + 半六合 + 梅花 | 日月 8°、其余 6° |
  | 敏感性扫描 | 主相位 | 日月 8°、其余 6° |

- **容许度单一权威**：`lib/sensitivity.py` 原先内联 `8.0 / 6.0` 字面量，改为引用
  `lib.contexts.ORB_LUM / ORB_OTHER`。
- **命名统一**：`ASPECT_CN["semi-sextile"]` 由「半合」改为「半六合」（合盘报告正文本来
  就用「半六合」）。基线产物不含任何次相位，此改动不触碰任何冻结字节。
- **防线不再用 `assert`**：`house_overlay` 的叠宫自洽检查改为 `raise RuntimeError`
  （`python -O` 会剥掉 assert，等于防线消失）。
- 新增 `tests/test_aspect_regimes.py`（18 条）：把上述口径钉死——代码常量、真实产物、
  文档三边不一致就红。这类问题慢测发现不了：慢测只验「输出没变」，不验「输出对不对」。

### ③领域知识层
- 已落地 6 个领域知识文件（合计约 430 KB，即 SKILL.md 第 5 层路由表指向的 01–06）：
  基础解释层、相位与容许度、行运、次限、合盘、报告口径与边界。
- 来历：用 `agent-reach`（Exa 搜索 + Jina Reader）派 7 个子代理联网调研，走本机 7897
  代理；产出 7 份摘要（约 3,900 行、270+ 条来源），再由子代理整理成 references。
  **每个文件都保留来源列表与可信度分级**（`[共识]/[主流]/[分歧]/[单一来源]`）、
  流派分歧、措辞规范、以及「与引擎对齐」一节（明确哪些知识在本 skill 上**落不了地**）。
- SKILL.md 第 5 层新增**强制加载路由表** + 防假读要求（必须写出「已加载清单 + 关键句
  摘录」，摘不出 = 视为没读）。
- 如实记录的调研缺口：部分最权威来源（astro.com / Astrodienst Astrowiki）被 Cloudflare
  拦截，仅取得摘要；若干数字只有单一来源；**中国时区史（1949 前地方时、1986–1991 夏令时、
  新疆/西藏作息）未核实**，会动摇精度类结论。
- 引擎能力边界已在解读层写死：只有 14 点（**无 DSC/IC**，需由 ASC+180/MC+180 读出）、
  7 种相位（**无 45°/135°**）、四轴「运动」列不可用、行运 CSV 无本命宫位/逆行列。

### ④门控与层级
- （已完成部分）SKILL.md 新增 10 条编号硬规则，每条带**防错目的**与历史血案出处。
- （已完成部分）全链路 7 层 ASCII 图 + 非 0 退出码统一处置表。
- （开发中）终审必须由**独立子代理**执行，禁止执行者自查（审查不可代）。

### ⑤交互协议
- （开发中）何时必须反问、何时绝不打断、缺参与不精确输入的降级路径。

### ⑥文档层次
- （开发中）SKILL.md 内 ASCII 结构层次图 + 维护者「改 X 必须同步 Y」矩阵。

### ⑧移植既有脚本工程模式（liuyao）
- 新增 `scripts/lib/exitcodes.py`：**一个码一个意思**并配 agent 动作。
  修掉上一版的语义撞码——`preflight.py` 用 2 表示「环境没就绪」，`verify.py` 用 2 表示
  「参数/文件有问题」，agent 见到 2 不知道该修环境还是改参数。现在
  `0 OK / 1 FAIL / 2 ENV / 3 INPUT`，且 `SKILL.md` 的处置表由该模块的 `AGENT_ACTION`
  校验（单一来源，不允许表与代码各说各话）。
- 新增 `scripts/lib/console.py`：`utf8_console()` 统一 Windows 控制台出口。
  上一版实测 `reconfigure` / `chcp` / `PYTHONIOENCODING` 命中数为 **0**，而脚本会打印
  中文步骤名——GBK 控制台上会把正常输出误判成异常。另提供 `parser()`，把 argparse 的
  用法错误收敛到 `INPUT`（3），不与 `ENV`（2）撞码。
- 运行时自检不再依赖 `assert`：`lib/contexts.py:house_overlay` 的叠宫自洽防线改成
  显式 `raise`（生产脚本用 `assert` 会被 `python -O` 剥掉，等于防线消失）。
- `SKILL.md` 新增「非 0 退出码处置表」与 10 条编号硬规则（每条带**防错目的**与历史血案
  出处），把此前散落的祈使句升级为可执行门禁。
- 明确借鉴的**反面教材**：liuyao 的 `generate_report.py` 自己又实现了一份
  `detect_patterns()`，`paipan.py` 输出的 JSON `patterns` 根本没被读取——规则写在文档里
  不等于规则在代码里。本项目对应防线：铁律 4（上升/宫位只读 `_params.json`）
  + 一致性检查脚本。

## v1.0.0 (2026-09-30，事后补标)

首次可用版本：把一份「能算出正确星盘」的脚本集合，补成「算得对、可复核、可交付」的
技能框架。此版本无版本号/CHANGELOG/发布入口——按用户口径，作为基础框架允许如此。

### 缺陷修复（B1–B10）
- **B1** 事件排序键缺失 + `_row_key` 在异常对象上崩：补排序键、`repr(obj)[:200]` 兜底。
- **B2** 区间末端的成相被冻结：`refine_exact_moments` 在最后一个采样点后不外推，导致
  端点相位停在 `12/31 00:00` 且 orb 不收敛。改为按 3 年分块采样、每块多探一天
  （`pad_days=1`），探出来的那天按**北京时间**年份筛掉。年限不再受限。
- **B3** 凯龙此前走 libephemeris 的 Keplerian 近似（随包 `base_core.leb2` 里没有
  凯龙），实测与瑞士星历差 **0.56–3.59 角分**（主行星偏差的约 550 倍）。改为下载
  `seas_18.se1` 并直接调 pyswisseph 算凯龙；下载带大小校验，缺星历时默认拒绝运行。
- **B4** 三年流年会往 stderr 打 1 MB 警告：`logging.getLogger("libephemeris")` 是
  no-op（该库自建 logger 且 `propagate=False`），改用 `libephemeris.set_log_level`。
  stderr 1,056,027 B → 0 B；脚本自身的报错与 traceback 一律保留。
- **B6** CLI 与库逻辑混在一起：抽出 `scripts/lib/`（engine / report / ephemeris /
  contexts / selfcheck / sensitivity），CLI 只做参数解析。
- **B7** 没有合盘：新增 `scripts/synastry.py`；同时修掉 `house_overlay` 用「键」而非
  「源盘黄经」判宫的静默错误（22 条里错 16 条），并加运行时自洽断言 + 回归测试。
- **B9** 文档四处口径不一致（年限 / 星历 / 凯龙 / 首检）：统一到代码为准。
- **B10** 没有回归基线：新增逐字节基线 fixture（三盘 params/report + 2026–2028
  报告与 CSV + sha256），锁定「除凯龙行外输出必须逐字节不变」。

### 新增能力
- `scripts/preflight.py`：六步强制首检（解释器 / 依赖 / 星历 / 实算凯龙 …）+ 退出码 2
  闸门；`--allow-degraded` 才允许降级，且降级**一定留痕**（报告抬头 + `_params.json`）。
- `scripts/verify.py`：五项自检（宫位一致性 / 四柱立春日界 / 时区夏令时 / 两引擎偏差 /
  降级标记），偏差判据：主行星与宫头 ≤ 0.05 角分，凯龙 ≤ 0.5 角分。
- `scripts/chart.py --time-sensitive`：±分钟敏感性扫描，把结论分成「时间相关/时间无关」。
- `_provenance.json` 生成参数块（旁挂，不动报告字节）：出生数据、宫位制、引擎版本、
  凯龙数据源、分块参数、是否降级、许可证。
- 测试从 0 到 69 条（pytest，含逐字节中立性、分块一致性、时区/夏令时、合盘、首检闸门）。
- 冷装验证：删掉 venv 从零 `setup.py` 全链路通过；期间抓出「星历被下到系统 Python」
  的发布级缺陷（`ephe_dir()` 用 `sys.prefix` 推导），已修并改为始终落 skill venv。
