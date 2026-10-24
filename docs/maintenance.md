# 维护者手册

> 这份文件是给**改这个 skill 的人**看的。使用者请读 `README.md`；给 AI 助手看的规程与门控在
> `SKILL.md`；用来解读的领域知识在 `references/`。
>
> **用词说明**（本文件与 `SKILL.md` 里反复出现的几个内部叫法）：
> 「**门控 / 闸门**」＝交付前必须跑过的一组自动检查，任一项不过就不许交付；
> 「**判据**」＝判断某个条件成立与否的明确规则；
> 「**基线 / 参照输出**」＝把程序历史输出录下来、以后拿它比对的那一份（「重录」＝重录一遍）；
> 「**产物**」＝程序跑完写在输出目录里的文件；
> 「**退出码**」＝程序结束时返回的数字，0 表示正常完成，非 0 表示出错。

## 1. 先读哪三行

v1.28.2 增加读者注释连接：同步 `content_contract.py`、`references/15` 第六节、P11 和跑单手册。检查正文引用与通用/卡末注释一一对应，保持旧报告兼容；不得用固定注释数量或编号齐全替代解释质量验收。

v1.28.1 的内容机制修复须同时核对 `content_contract.py` 的结构取舍/年度角色证据、
`reading_sources.py` 的真实规则摘录与目录登记，以及 `references/15-全盘综合与年度取舍.md`。
确定性校验与独立解释质量审查分别记录；已生成卡片数量不作为解释充分性的判据。
标题/规则留痕的有意输出差异先记CHANGELOG再更新当前基线；数值与历史frozen不重录。

| 你想做的事 | 读这个 |
|---|---|
| 用一次（排盘、看报告） | `README.md` |
| 改行为、改门控、改解读规则 | `SKILL.md`（唯一权威） |
| 改完要同步什么、怎么验证、怎么发布 | 本文件 |

## 2. 仓库结构（每个文件一句话）

```
astro-chart/
  SKILL.md            AI 助手的入口规程：8 道门的链路、12 条硬规则、交互协议、加载路由表
  README.md           使用者文档：装、用、输出在哪、看不懂怎么办
  CHANGELOG.md        变更记录（顶部条目 = 当前版本，机器校验）
  LICENSE             AGPL-3.0 全文
  requirements.txt    依赖与版本钉（数值可复现的前提）
  pytest.ini          测试配置（addopts=-q 会影响别的脚本解析，见 §5 的坑）
  .preflight.json     首检凭证（gitignore；随环境变化，不是配置）
  scripts/
    setup.py          首次安装：建 venv → 装依赖 → 下星历 → 首检
    preflight.py      环境门禁（退出码 2 = 环境没就绪）
    chart.py          单张本命盘
    forecast.py       本命 + 流年 + 次限（主力脚本）
    synastry.py       合盘（跨盘相位 + 叠宫）
    verify.py         五项数据自检（宫位/四柱/时区/两引擎偏差/降级）
    product_check.py  产物完整性闸门（交付前跑；不通过 exit 1）
    release_check.py  发布闸门：一致性 → 首检 → 快测 → 慢测 → 边界断言
    check_release_consistency.py   文档数字 ↔ 代码常量（项数见该脚本自己的运行输出，不写死）
    lib/              库层（不放 CLI 参数解析）
      product_cache.py 产物缓存：同一输入+同一份代码只算一次（键含源码指纹）（v1.5.0）
      layers.py       分层交付：分步 md 模板 + 00-目录 + chart-data.json + report.html（v1.3.0）
      dignity.py      古典技法：宫主星/尊贵/偶然状态/五档接纳与互容（v1.2.0）
      classical.py    古典判定：得宗派/hayz、Almuten 与生命主、围攻、传光收光、东西方与速度、月亮空亡、气质（v1.12.0）
      returns.py      返照盘：日返（逐年，v1.12.0）＋月返（逐月，v1.13.0）＋本命行星落返照宫＋主星交叉
      timing.py       应期技法：主星限（含月限）/法达/太阳弧/ZR/主限（v1.2.0）
      verdicts.py     断语层：按 references/09 五段式生成断语（v1.5.0）
      cities.py       城市 → 经纬度/时区 查表 + 反问文案 + 时差提示（v1.4.0）
      city_data.tsv   城市表数据（**生成物，别手改**；来源 GeoNames，CC BY 4.0）
      render_classical.py  古典技法段的报告渲染（v1.2.0）
  references/         解读用领域知识（第 5 层路由表按节加载；篇数以实际文件数为准）
  docs/               本文件 + api-notes.md（引擎 API 的坑）+ troubleshooting.md（安装/运行报错）
  tests/              条数以 `pytest --collect-only` 为准（不写死）；baseline/ 是逐字节基线，frozen/ 是旧版快照
```

## 3. 改了 X 必须同步 Y（矩阵）

> 这是**唯一权威**的同步表。`SKILL.md` 的「改这个 skill 时」只留两条判据与测试命令，矩阵在
> 这里，避免两处漂移。

| 改了 | 必须同步 | 怎么验证 |
|---|---|---|
| 正文与读者注释契约 | `content_contract.py`、`references/15` 第六节、`references/06` 与 `09`、P11、跑单手册 | 注释结构/渲染/旧报告回归，实际阅读正文与注释，再跑发布闸门 |
| `SKILL.md` frontmatter `metadata.version` | `CHANGELOG.md` 顶部条目、`README.md`「当前版本」、`git tag` | `check_release_consistency.py` |
| 任何**文档里写死的数字**（阈值/分块/容许度/引擎版本/星历字节数/orb 实测值/一致性项数） | 对应代码常量（`selfcheck` / `ephemeris` / `contexts` / `requirements.txt` / 基线 fixture） | `check_release_consistency.py` |
| `references/` 领域知识文件的增删改名 | `SKILL.md` 第 5 层的加载路由表 | `check_release_consistency.py` |
| **古典判定判据**（`references/11`–`14`、`08` §9.3、`10` §3.4） | 对应实现 `lib/classical.py`／`lib/returns.py`（口径常量、段落标题、锚点）↔ 报告口径行与机读字段 `chart-data.json#/classical/judgement`、`#/solar_returns`、`#/lunar_returns` ↔ 断语侧加减项 `lib/verdicts.py::_strength` | `check_release_consistency.py`（判据 token + 口径常量）＋ `tests/test_classical.py`（桩盘锁方向 + 与引擎交叉核对） |
| `scripts/` 的 CLI 参数或产出文件名 | `SKILL.md` 第 3 层命令段、`README.md` 产出表、`tests/_capture_baseline.py` | `release_check.py` |
| 首检步骤 / 依赖清单 | `scripts/setup.py`、`requirements.txt`、`docs/troubleshooting.md`、`README.md` 第 1–2 节 | 冷装重跑一遍（§6） |
| 产物目录约定（`--outdir` 可选，不给则默认落桌面 `<今天>_<盘名>/`） | 三个入口脚本的参数定义＋`inputs.resolve_outdir()`、`SKILL.md` 第 2 层、`README.md` 用法段 | `check_release_consistency.py` + 单测 |
| 流年 CSV 的列 | `lib/forecast_consts.py`（唯一权威）、`SKILL.md` 口径总表、`README.md` 产出表 | `check_release_consistency.py` + `test_product_check.py` |
| 产物闸门判据（该查什么） | `lib/product_check.py`、`scripts/product_check.py`、`SKILL.md` 第 7 层表格 | `test_product_check.py`（正例必须仍通过） |
| **分层交付的分步清单 / 文件名 / 【本节·输出】四键** | `lib/layers.py`（**单一权威**：`STEP_TITLES` / `LAYERED_STEPS_*` / `LAYERED_BLOCK_KEYS` / `DATA_SCHEMA`）、`lib/product_check.py`（导入上述常量，不另写一份）、`README.md` 产出表、`SKILL.md` 第 7 层 | `tests/test_layers.py` + `release_check.py`（产物闸门） |
| **产物缓存（键的构成 / 命中条件）** | `lib/product_cache.py` 的 `make_key()`（必须含输入＋版本＋源码指纹）、`.complete` 标记、`_run.json` 重放 | `tests/conftest.py::cached_run` + 慢测冷/热各跑一遍 |
| **断语规则（主题/五段式/反证条件）** | `lib/verdicts.py` 的 `TOPICS` / `falsify` ↔ `references/09` 第四节；报告那节标题 `【断语…】` | `tests/test_verdicts.py` + `product_check`（06 必须含五段） |
| **城市表数据（`lib/city_data.tsv`）** | 由 `scripts/build_city_data.py` 重新生成（**唯一合法改法**）；来源 GeoNames（CC BY 4.0），署名同步 `SKILL.md` 第 3 层与本文 | `tests/test_cities.py` |
| `docs/` 里的文件改名 | `SKILL.md` 参考文档段、`scripts/setup.py` 的提示语、`check_release_consistency.py` 的读取路径 | `check_release_consistency.py` |
| **有意的输出变化**（凯龙之外的） | 先在 `CHANGELOG` 写明「为什么可以变」，再重录 `tests/baseline/` | 人工复核 diff 后再提交 |
| **展示文案 / 字段标签**（v1.24.0，L1） | 相关**单测** + `check_release_consistency.py`；若 06 骨架/字段名进产物，重录基线后**只跑** `test_baseline_hashes.py` | **不跑全量**（`release_check.py`/慢测）；分级细则见 `docs/runbook-fast.md` §9 |
| **流派坐标系**（v1.20.0 引入；**v1.22.0 起默认 `modern`＝只出现代盘**，`classical`/`dual` 按需） | `lib/frames.py`（**唯一权威**：整宫宫号／几何地平线／整宫相位）↔ `DEFAULT_TRADITION`/`DEFAULT_HOUSE_SYSTEM` ↔ 古典层所有取数点（`lib/dignity.py::house_rulers/accidental_tags/receptions`、`lib/classical.py::sect_state/temperament/besiegement/light_transfer`、`lib/verdicts.py`、`lib/patterns.py::GK-06`）↔ 报告端的**按流派分支**呈现（`chart.py`/`forecast.py` 抬头：modern 印「流派: modern…04/06 是口径对照版」、dual/classical 才印两盘分工；`01` 行星表**仅整宫模式**加整宫宫位列、`lib/render_classical.py::_coordinate_line` 与「象限制对照」列、`lib/patterns.py::report_block` 的坐标注、`lib/layers.py` 的 00-目录「两张盘」表按流派分支与附论）↔ `references/01` §5.3、`02` §5、`07` §3.1、`08` 声明 6、`09` §4.10、`11` §3.1、`13` §1.1 ↔ `SKILL.md` 开头的「默认现代盘 / 古典按需」块＋第 1 层反问（含「占卜具体事需确认开古典」）＋第 3 层参数表＋文末路由表 | `tests/test_tradition.py`（**默认 modern**、`dual` 显式才两盘、古典段与 `--house-system` 无关、半球与几何一致、非法流派 INPUT(3)）+ `test_baseline_hashes.py`（默认只有 `现代盘/`、显式 `dual` 才两盘）+ `test_classical_report.py::test_appended_sections_do_not_touch_old_lines`（以显式 `dual` 跑）+ `check_release_consistency.py` |
| **时空次限（v1.19.1）** | `references/10` §5.1/§7.1 与 `references/05` §7.2 的比较对象、年度元旦 UTC 切片、容许度 ↔ `lib/composite_progression.py` 的十大行星与紧相位 ↔ `synastry.py` 的可选参数、03 层报告与 `chart-data.json#/composite_progression` ↔ `lib/product_check.py`、`lib/layers.py` 继续深测入口、README/SKILL 与交付说明 | `tests/test_davison_progression.py` + `test_synastry.py` + `test_product_check.py` + `check_release_consistency.py`；给年份/不给年份各实跑一次 |
| **报告 schema / 渲染器**（v1.6.0） | `lib/report_render.py`（`REPORT_SCHEMA` / 五域 / `MIN_*` 判据 / CSS 与 class 体系）↔ `scripts/generate_report.py` ↔ `references/html-report-guide.md` 的逐字段表 ↔ `SKILL.md` 第 7 层表格 ↔ `lib/product_check.py` 的报告判据 | `tests/test_baseline_hashes.py`（schema/观感/内容不变量）+ `generate_report.py --validate` |
| **报告数据产物**（v1.6.0） | `报告数据.json` 必须登记进 `00-目录.md`（`lib/layers.outline_md`）；`LAYERED_COMMON` **保持四件不变**（它是被一致性检查逐字看守的声明），闸门里的必需文件清单另行扩充 | `test_layers.py` + `test_product_check.py` + `check_release_consistency.py` |
| **第 6 层审查制式**（v1.6.0） | `SKILL.md` 第 6 层（单轮 + 六类重点核查项）↔ `references/独立审查协议.md` ↔ `lib/report_render.review_section()`（`## 独立审查结论` 槽位）↔ `references/易错点清单.md`（六类一一对应） | `check_release_consistency.py` + 闸门（小节存在 + verdict 非空） |
| **按改动范围跑测试**（v1.6.0） | `scripts/release_check.py` 的 `SLOW_TRIGGERS` / `FAST_TRIGGERS` / `TARGETED_TRIGGERS` / `DOC_PREFIXES` ↔ 本节矩阵 ↔ `.github/workflows/astro-chart.yml` 的 `on.push.paths` | `tests/test_governance_scripts.py::test_release_check_changed_mapping` |
| **跑盘校准**（v1.6.0） | `scripts/calibrate_sweep.py` 的不变量清单 ↔ 第 6 层六类重点核查项 ↔ `references/易错点清单.md` | 跑 `--n 3 --seed 7`（≤1 分钟）确认它真的抽盘 |
| **references 结构：节级加载入口**（v1.7.0；v1.8.0 搬文末） | `SKILL.md` **文末**「参考资料加载条件表（唯一源点）」（每一节都要有入口；第 5 层只留指针）↔ 各篇 `## 第X节` ↔ `references/08` §1.1（只留触发条件）↔ `lib/layers.py::REF_GUIDE_*`（分步产物里的加载清单） | `check_release_consistency.py::routing_coverage`（未覆盖必须为 0）+ 「源点只在文末」判据 + `tests/test_references_structure.py` |
| **规则编号注册表 + 锚点**（v1.8.0） | `references/rule-index.md`（AR/WF/PR/GK 四族，**每行都要有可解析的定义源**）↔ `scripts/lib/anchors.py`（锚点解析**唯一实现**）↔ 产物里的锚点（`lib/verdicts.py` 逐块、`lib/render_classical.py` 段标题）↔ `references/格局速查.md`（GK-01…GK-08）↔ 第 6 层审查 A 项＝锚点真实性 | `check_release_consistency.py::index_report`（四族齐备 / 定义源指得实 / 脚本与知识库里 0 个坏锚点）+ `tests/test_anchors.py` |
| **验收跑盘修复**（v1.8.8） | 人话卡区间只取正文（`_card_human`）／工具退出码／年龄按真实生日分档（`_age_on`）／行话前后都能解释／骨架扫描跳过引用块／附论补「燃烧 −2」／附论复核入口可执行 | `tests/test_review_protocol.py`（新增 5 条）+ 受影响测试全过 |
| **回归遗留两条**（v1.8.7） | 行业清单按星座去重（`narrative._para_industry(seen=…)`）＋ 行话首次出现须就地解释（`JARGON_NEEDS_GLOSS` + `_validate_plain_layer` 的 warning） | `tests/test_verdicts.py`（新增 2 条） |
| **实跑观察修复轮**（v1.8.6） | 判据（改判关键词组／审查双字段／撤回条件）、门控（verify 指路／目录卫生）、生成端（次限证据／年龄档／行业双输入／落陷口径／年度主线）、文档（节号反查判据等）、工具（`fill_plain_layer.py`） | `tests/test_review_protocol.py` + `tests/test_fill_plain_layer.py` + `test_verdicts.py`（关键词组）+ `test_product_check.py`（卫生）+ `check_release_consistency.py`（217 项） |
| **产物瘦身与命名统一**（v1.8.5） | 星盘图统一 `<盘名>_本命盘.svg`（`chart.py`／`forecast.py`／`synastry.py`）↔ `报告数据.json` 只存 `md_digest`、正文以磁盘 md 为源（`report_render.load_report` 读回补全）↔ `stale_steps` 比哈希 | `references/html-report-guide.md` 契约 + `lib/product_check.py` 域判据 + `tests/test_baseline_hashes.py`（schema 五域） |
| **产物结构与目录登记**（v1.8.4） | `lib/layers.py::refresh_toc`（扫目录生成「其他产出」登记）↔ `lib/product_check.py`（磁盘 → 目录 的反向判据）↔ 三个入口在闸门前调用 ↔ 文本类产出统一 `.md` | `product_check.py` 的登记判据 + `tests/test_product_check.py` + `tests/test_layers.py` |
| **生成端表格化**（v1.8.3） | `lib/mdtable.py`（统一出口，按显示宽度补齐）↔ `lib/render_classical.py`／`forecast.py`／`lib/patterns.py`（各段输出 Markdown 表格）↔ `lib/report_render.py`（md 表格 → `<table>`；定宽块兜底排版） | `tests/test_classical_report.py`（解析表格列）＋ `tests/test_baseline_hashes.py`（逐字节基线）＋ `--validate` 判据 |
| **解读层：脚本给底稿、LLM 写人话**（v1.8.1） | `lib/verdicts.py`（底稿＋改写槽位＋术语对照）↔ `lib/report_render.py`（主题成卡／工程信息与复核底稿折叠／人话层要素与禁语判据）↔ `lib/narrative.py::verdict_body`（解读在前、复核在后）↔ `references/06` §3.6（分工与禁语）↔ `SKILL.md` 步骤清单 | `check_release_consistency.py`（判据 216 项）+ `tests/test_layers.py`／`test_baseline_hashes.py`（06 自述口径不变量）+ `generate_report.py --validate` 的人话层判据 |
| **知识下沉：算法/算例/范例**（v1.8.0） | `references/08` §5（算法 → `lib/timing.py` docstring；三个算例 → `tests/test_timing_knowledge.py`）↔ `references/09` §5（三个范例 → `examples/`）↔ `references/03` §4.1（年龄表 → `lib/timing.py::AGE_BANDS`）↔ `SKILL.md` 加载表「按需」栏 | `check_release_consistency.py` 的 6 条下沉判据 + `tests/test_timing_knowledge.py` + `tests/test_references_structure.py` |
| **references 知识库：自立化**（v1.8.0） | `references/` 里**不含外链与来源出处**（原来源材料移档 `_archive/sources/`，**不参与加载**）↔ 来源可信度标签退役、改为中文措辞 ↔ `references/00-知识库总则.md`（共同前提**唯一权威**，10 篇只留指针）↔ `SKILL.md` 路由表 ↔ `lib/layers.py::REF_GUIDE_*` | `check_release_consistency.py::references_hygiene`（零外链 / 零来源标签 / `references` 下无 `sources/` / 总则被路由引用）+ `tests/test_references_structure.py` |
| **历史地方时（LMT）口径**（v1.7.0） | `lib/civil_time.py`（**唯一政策**：tzdata 历史记录；4 个 kerykeion 调用点补丁）↔ 三入口 `install()` ↔ `lib/selfcheck.check_timezone`（并列打印两个口径）↔ 附论口径表的 `POLICY_ROW` ↔ `CHANGELOG` 的量化表 | `check_release_consistency.py`（政策/入口/自检/附论 + 1900 上海 29143/29153）+ `tests/test_civil_time.py` |
| **报告首页星盘图**（v1.7.0） | `lib/report_render.py`（`CHART_SVG_PRIORITY` / `natal.chart` / 消毒与判据）↔ `references/html-report-guide.md` 字段表与判据 #10 ↔ 三入口的 SVG 落盘顺序（必须在 `write_layered` 之前）↔ `lib/product_check.py` | `tests/test_report_chart.py` + `test_baseline_hashes.py`（自包含 + 位置） |
| **格局能力**（v1.8.0） | `lib/patterns.py`（**唯一实现**，口径写在 docstring）↔ `references/格局速查.md`（GK-01…GK-08 编号一一对应）↔ `chart-data.json#/patterns` ↔ `报告数据.json#/natal/patterns` ↔ `report.html` 的 `pattern-table` ↔ `SKILL.md` 路由表 | `check_release_consistency.py` 的 5 条格局判据 + `tests/test_patterns.py`（边界：0.01°、缺一角、跨座、劫夺盘）+ `--validate` 判据 #11 |
| **tag 纪律**（v1.7.0） | tag 一旦创建**不得移动**；打错就发新版本。`v1.6.0` 冻结在 `d99fef8` | `check_release_consistency.py` 的 `git rev-list -n 1 v1.6.0` 判据 |

## 4. 输出中立性：这条底线怎么守

`tests/baseline/` 固定的是**当前代码**的产物（v1.2.0 重录后含 se1 凯龙与新增段落）。
判据是：

1. **报告**：除含「凯龙」的行外逐字节不变；
2. **`_params.json`**：除 `planets.chiron` 外逐字段不变；
3. **流年事件**：非凯龙条目逐条不变（条数与误差都要一样）。

**v1.7.0 重录的实测足迹**（给下一次重录做对照）：33 条哈希变化，全部落在 5 类产物——
`report.html` 与 `报告数据.json`（内嵌星盘图）、`附论-精度与不确定性.md` 与 `00-目录.md`（新增 LMT 口径行、
删 2 条未验证边界）、`chart-data.json` 与 `_provenance.json`（版本串/生成时间，尺寸不变）。
**数值类产物（`*_params.json`、`*_report.md`、`完整报告.md`、`流年相位*`、`*.svg`、分步 md）0 条变化**——
「改渲染/改口径声明」不该动一个数字，这条对照表就是检验方法。

凯龙自身的波动由 `test_chiron_exemption_is_bounded` **有界**看守（凯龙行数 vs 基线差 ≤ 5）。
⚠ 以前这里把「本月另有 N 条日月水金细碎相位」这类计数行也一起豁免了，实测三盘 ×36 月共
**108 行逐字一致**——等于白送 108 行不受保护。现在只剔凯龙行。

## 5. 改完怎么验证（三级）

```powershell
PY=venv\Scripts\python.exe

# 一级：几十秒，改文档/常量后先跑这个
$PY scripts\check_release_consistency.py

# 二级：约 9–12 分钟，改代码后跑
$PY -m pytest tests -q -m "not slow"

# 三级：约 23–32 分钟，发布前跑（含慢测：输出中立性 + 分块一致性）
$PY scripts\release_check.py
```

**两个已知的坑**：

- `pytest.ini` 里有 `addopts=-q`。你自己写脚本调 pytest 时若再加 `-q` 会叠成 `-qq`，
  汇总行「N tests collected」会被抑制——`release_check.py` 曾经因此把收集数读成 `-1`，
  导致**发布闸门永远 exit 1**。解决办法是加 `-o addopts=`（脚本里已经这么做了）。
- `verify.py` **不能**用来验 `tests/frozen/` 里的旧产物：那是「凯龙换 se1 之前」的 fixture，
  会按预期判 FAIL（−0.81′）；现行 `tests/baseline/` 已经是 se1 产物，验它没问题。
  **「新增段落只许追加」的证据在 `tests/frozen/`**：`test_appended_sections_do_not_touch_old_lines`
  用 v1.2.0 之前的快照逐行比对追加点之前的内容——冻结副本**永不重录**，这是它与 `tests/baseline/`
  的分工。

## 6. 冷装验证（改了依赖或星历时必须做）

```powershell
# 0) 保险：先确认备份 venv 可用（回滚用）
Test-Path "<你的备份 venv>\Scripts\python.exe"   # 先确认备份 venv 可用，别把绝对路径写死进文档

# 1) 删掉现有 venv（可恢复）
Remove-Item "<skill 目录>\venv" -Recurse -Force

# 2) 用**系统 Python** 重建（这一步必须系统 Python，它负责建 venv）
<系统 Python 的安装路径>\python.exe scripts\setup.py

# 3) 首检必须 exit 0，且星历落在 venv 里
venv\Scripts\python.exe scripts\preflight.py
```

两个历史坑（`docs/troubleshooting.md` 有完整成因）：

- `setup.py` 跑在系统 Python 下，早期 `ephe_dir()` 用 `sys.prefix` 推导 → **星历被下到系统
  site-packages，venv 里一个都没有**，冷装必然失败。已改为始终落 skill venv。
- 只检查「能不能 import」会漏掉**版本漂移**（装成 kerykeion 6.0.4 时 import 照样成功，
  但数值结果不再保证与基线一致）。`setup.py` 现在会逐项比对 `requirements.txt` 的钉，
  不符就重装到钉死版本。

## 7. 发布流程

1. 改 `SKILL.md` frontmatter 的 `metadata.version`；
2. 在 `CHANGELOG.md` **顶部**加同名小节，写清「改了什么、为什么」；
3. 改 `README.md` 的「当前版本」；
4. 跑发布闸门：**小改动跑 `scripts\release_check.py --changed`**（按改动范围自动决定几步：
   纯文档只跑一致性检查 ≈1 s，改引擎跑快测，碰 `tests/baseline/**`／`lib/layers.py`／分块／
   缓存键才跑慢测）；**只有大批改动或正式发布**才跑全量（不带 `--changed`）。两者都必须 exit 0。
5. `git tag -a vX.Y.Z`；确认 `git status` 干净。

### 发布前检查清单

- [ ] `metadata.version` 已更新，且 `CHANGELOG.md` 顶部条目同名
- [ ] `README.md`「当前版本」已同步
- [ ] `check_release_consistency.py` 通过（项数看它的输出，**只增不减**）
- [ ] `release_check.py --changed` 通过（改动落在基线/引擎等路径时，它自动升级到对应步骤）；
      正式发布再跑一次全量（含慢测）
- [ ] 若有**有意**的输出变化：CHANGELOG 里写了原因，并重录了 `tests/baseline/`
- [ ] 改了依赖/星历：冷装跑过一遍（§6）
- [ ] `git tag vX.Y.Z`，`git status` 无输出

### 城市表怎么更新（v1.4.0）

```powershell
# 1) 取 GeoNames 公开导出（约 34 MB；走本机代理）
curl -x http://127.0.0.1:7897 -O https://download.geonames.org/export/dump/cities15000.zip
curl -x http://127.0.0.1:7897 -O https://download.geonames.org/export/dump/CN.zip
# 2) 解压出 cities15000.txt 与 CN.txt，再重新生成（**确定性**：同输入两次结果逐字节相同）
venv\Scripts\python.exe scripts\build_city_data.py `
  --cities15000 cities15000.txt --cn CN.txt --out scripts/lib/city_data.tsv
```

- **署名义务**：GeoNames 是 **CC BY 4.0**——再发布或展示本 skill 时必须保留
  `SKILL.md` 第 3 层与本文里的「数据来源 GeoNames」字样（`city_data.tsv` 头部也写着）。
- 筛选规则写在 `build_city_data.py` 顶部（中国取各级行政中心 + 人口阈值，境外取首都/大城市）；
  **改规则要同步 CHANGELOG 并重新生成**。`tests/test_cities.py` 守住「行数 ≥ 3000」与几个
  常见城市的坐标/时区。
- 港澳台在 GeoNames 里是独立 dump（不在 `CN.txt`），脚本从 `cities15000.txt` 取——别删这条分支。

### 基线怎么重录（谨慎）

```powershell
venv\Scripts\python.exe tests\_capture_baseline.py
```

**先决条件**：CHANGELOG 里已经写明「为什么可以变」。否则就是把回归保护洗白成
「反正跑过了」——这条是硬规则，不是建议。

**重录检查清单**（v1.2.0 踩过的坑，逐条照做）：

1. **代码先冻结，再重录**。v1.2.0 第一次重录发生在终审修复之前，结果修完代码后 7 条中立性
   测试立刻全红（现行输出与基线不一致）。规矩：**所有代码/渲染改动完成并提交后再重录**。
2. **更新凯龙相关的常量与对照物**（重录会改变它们）：
   - `tests/test_output_stability.py` 的 `CHIRON_LINES`（各盘报告里的凯龙行数）与
     `CHART_CHIRON_LINES`；
   - `test_chiron_moved_to_ephemeris_grade` 的对照物必须是 **`tests/frozen/`** 的旧产物
     （重新采集之后它自己就是 se1 产物，拿它比会得到「没有差异」）；
   - `verify.py` 对现行基线应当 **PASS**，对 `tests/frozen/` 的旧产物应当 FAIL。
3. **先存冻结快照**：重录前把旧产物复制到 `tests/frozen/`（含报告与 `*_params.keplerian.json`），
   它是「新增段落只许追加」与「凯龙阈值有鉴别力」的唯一证据；`.gitignore` 里靠
   `!tests/frozen/**` 保证入库，并有测试查 git 跟踪状态。
4. **复核 diff 并写回 CHANGELOG**：给出「重录前后行数」与「追加点之前与冻结快照逐行一致」的结论。
5. 重录会同时刷新 `tests/baseline.json` 的 `chiron_source` 等标注——确认它写的是**实际**来源。

## 8. 定位：这份 skill 给谁用（改文档前先读这一节）

面向**命理从业者**（当排盘/推运的助手）与**占星爱好者**（用来学习、对照、验证），
**不面向零基础**。用户的原始要求（2026-10-03）：

> 「这个 skill 就是给命理学的师傅用来辅助，或者爱好者用以学习的，**不会面向小白**。」

这不是喜好问题，它直接决定文档口径。改文档时**不要**把这些写回去：

| 别写 | 为什么 |
|---|---|
| 每篇开头「占星是一套传统解释框架，**没有实证基础**」 | 那是面向消费者的免责话术。现在每篇只留一句「本文件是传统象征框架内的整理」，限制只在 `README.md` / `SKILL.md` 的定位节说一次 |
| 「**不预测具体事件**」 | 命理本职就是断吉凶、断应期。工具不预测，那还要它干什么 |
| 「高危话题（疾病/寿元/孕产/诉讼/投资）**一律不预言**」／「硬撤回」 | 疾病、寿元、孕产、词讼是传统命理的正题（婚姻、健康、财禄、诉讼本来就是要断的）。要做的是**表达技术**，不是回避 |
| 「非命定表述的**硬要求**」 | 保留它里面的**具体例子**（别把象征当施动者、别恐吓），但定性要从「禁令」改成「怎么说更有用」 |

要写的是这些：**断语点明星象依据** / **凶兆不渲染恐惧、给应对方向** / **分流派如实并列并标
可信度** / **专业边界**（医疗、法律、财务同时给盘象与提示并行咨询，不越界代做决定、不判断
第三方）/ **不确定就说不确定**（精度、orb、缺字段、单来源）。

行业伦理材料（ISAR / NCGR / OPA 等条文、38 组措辞对照）留在 `references/06`，定位是
「**对客户交付时**的行业通行做法，按需参照」——不是本工具的硬性禁令；那一节前面有「这些
守则是从哪来的、怎么用」的说明，别删。

### 另一条写作要求：不许只给干条目

用户原话：「**也不要不讲大白话，你要解释来龙去脉，不然就算专业人士看到也会一脸懵的**」。
所以凡是规则、阈值、口径、伦理条款，都要能看出**为什么这么定、从哪来、什么场景适用、
违反会怎样**。解释用平实中文，但**不要**把占星术语解释成外行话（受众懂术语）。

## 9. 出问题怎么回滚

- 只是改了文件：`git checkout -- <file>`，或 `git reset --hard <上一个 tag>`（未推送时）。
- 环境坏了：用备份 venv 顶替，或按 §6 重建。
- 发布后发现不对：打补丁版（vX.Y.Z+1），**不要**移动已有 tag。**v1.7.0 起这是硬规矩**：
  tag 一旦创建就不可移动（哪怕还没对外发布）——v1.6.0 那次在发布流程内重指过一次，虽然它
  「从未发布、未被引用」，那种做法也不再有下次：打错了就发新版本。
  `v1.6.0` 现**冻结**在 `d99fef8`，由 `check_release_consistency.py` 看守。

## 9.1 三件遗留项的处置（v1.9.0 已办，仅 git 历史待清）

> 三件由 v1.8.9 **登记**、v1.9.0 **执行**。之所以先登记再动手：它们都会改动
> `tests/baseline/**`（参照输出），而 §7 规定「重录基线前必须先写清为什么可以变」——
> v1.8.9 的 CHANGELOG 就是那份「为什么」。

| # | 事项 | 状态 | 落地位置 |
|---|---|---|---|
| ① | **案例库换合成数据（隐私）** | ✅ 代码/文档/fixture 已换合成资料，**且 git 历史里的旧资料已清并强推** | 见 §9.4 |
| ② | **默认换星历后端（性能）** | ✅ 已落地（默认 `swisseph`），快约 15 倍 | 见 §9.2 |
| ③ | **Python 版本与 `sxtwl` 安装说明** | ✅ 已写进 README 第 1 节与 troubleshooting | 见 §9.3 |

## 9.2 默认星历后端＝`swisseph`（性能；v1.9.0 已落地）

**当初实测（7 年流年 ≈88 s，24 逻辑核）**：逐日采样 ≈23 s、**成相细化 ≈63 s**、其余 ≈2 s。
**根因**：kerykeion 默认走纯 Python 的 `libephemeris`；且凯龙在该后端无数据、退化成近似
（单次取位置约 3700 µs，是别的行星的约 14 倍）。

**落地做法**：`lib/ephemeris.install_default_backend()` 在 import kerykeion **之前**设
`KERYKEION_BACKEND=swisseph` 与 `KERYKEION_EPHE_PATH`（指向含 `seas_18.se1` 的目录，
找不到就不设、退回 Moshier）。三入口 + `verify.py` 都调用它；`KERYKEION_BACKEND` 已设时
**不覆盖**（尊重显式设置）。结果：**7 年流年 88 s → 约 5 s**。

**交叉校验（关键，别写反）**：`lib/selfcheck.check_engines` 按**当前后端**挑另一个引擎复算——
主引擎是 `swisseph` 就用 `libephemeris`，反之用 `swisseph`。曾经的写法是「检测到 swisseph
就判 FAIL」，理由是那时它拿 `swe.calc_ut` 比 `swe` 算的产物（自己比自己、0 鉴别力）；现在改成
**真换引擎**，鉴别力保住了（实测主行星 max 0.003′、宫头 max 0.008′、真交点 0.002′，均 ≤0.05′）。
凯龙无独立第二来源（libephemeris 没它），统一用 `swisseph+se1` 比，既是「数据源生效」看守、
也保住 `test_legacy_chiron_fails_threshold` 的对照物。

**范围闸门（v1.9.0 新增）**：`lib/inputs.date_tuple` 显式判 `EPHE_MIN/MAX_DATE`。旧版靠引擎抛
异常触发 INPUT——换 C 后端后 1850 边界用 Moshier 也算得出来，兜底不再触发、会一路崩到
`libephemeris` 里变成 traceback。边界必须显式判。

**备选（未采用）**：保留 `libephemeris`、只把细化/采样多核并行——理论 88 s → 6 s，但要重写
kerykeion 的成相循环并逐行验证，风险高于换后端。

## 9.3 Python 版本与两个 C 扩展的安装（v1.9.0 已写进文档）

安装时踩的坑，现已写进 `README.md` 第 1 节与 `docs/troubleshooting.md`：

- 系统 `python` 可能是 **3.11**，而 kerykeion 6.0.2 要求 **≥3.12**（用 `uv python install 3.12`
  或自装 3.12+）。
- `pyswisseph==2.10.3.2` 与 `sxtwl==2.0.7` 在 PyPI 上**没有 Windows 的 cp312+ 预编译包**
  （Windows 轮子只到 cp311）→ 必须源码编译，需要 C++ 构建工具。
- `sxtwl` 的旧式 `setup.py` 编译前要在 venv 里先装 `setuptools`／`wheel`，再在解压目录内
  `uv pip install --no-build-isolation .`。

## 9.4 参照盘换合成资料 + 旧资料从 git 历史清除（v1.9.0 已完成）

**已完成（代码树）**：三个参照盘（本人／叶／张）换成**合成**出生资料——保留匿名标签
`本人/叶/张`（不是真名），日期/时间/城市/经纬度全部虚构（**具体值只写在
`tests/conftest.py::CHART_CMDS` 一处，不在文档里复述**）。同步更新了 `conftest.py::CHART_CMDS`、
`_capture_baseline.py::CHARTS`、`tests/baseline/**`（含 `baseline.json` 哈希）、
`tests/frozen/**`、各测试里的期望值、`SKILL.md`／`README.md`／`docs/`／`examples/` 示例、
CI 冒烟命令与 `setup.py`／`preflight.py` 冒烟盘。

**已完成（git 历史）**：用 `git filter-repo --replace-text` 把旧的真实出生资料（日期串与
坐标）从**全部历史**抹掉，随后强推 `master` 与全部 tag。核实方法：全历史
`git log --all -S"<旧token>"` 与逐提交 `git grep` 旧 token 命中均为 0。

> 替换表本身**不写进仓库**（写进来就等于把旧资料又放回去）——它是一份临时的
> `旧值==>新值` 列表，只存在于执行时的临时文件里；新值以 `conftest.py::CHART_CMDS`
> 的合成为准。命令形如：
> ```bash
> git filter-repo --replace-text /tmp/repl.txt   # repl.txt: 每行「旧日期或坐标==>合成值」
> git push --force --all && git push --force --tags
> ```
> 今后若再发现某条旧资料漏网，同法再跑一遍即可（filter-repo 对全历史做字面替换）。

> ⚠ **后果**：重写历史改掉了所有 commit/tag 的 SHA——`v1.6.0` 从 `3db7152` 变为 `d99fef8`
> （`check_release_consistency.py` 与本文的 tag 纪律判据已同步）。托管端旧对象可能仍短暂
> 可达；若该仓库曾对外公开，随之泄露的任何凭据应立即作废/轮换。

## 10. 这套结构为什么这么排（四条设计原则）

1. **谁看什么**：使用者只看 `README.md`；AI 助手只看 `SKILL.md`；解读知识只在 `references/`；
   维护材料只在 `docs/`。互不混放，改一处不必翻遍全仓。
2. **单一权威**：版本在 `SKILL.md`、流年列在 `lib/forecast_consts.py`、相位中文名在
   `lib/report.py`、容许度在 `lib/contexts.py`、退出码在 `lib/exitcodes.py`。别处只引用，
   不复制。
3. **会腐烂的数字交给机器**：凡是文档里写死的数字，尽量进 `check_release_consistency.py`；
   没进表的（行数、耗时）写之前先想一下——**墙钟耗时就是个例子**：同一台机器两次实测
   694.5/1210.8 s vs 552.5/849.6 s，写死一个精确分钟数必然过期，所以文档里只给区间。
4. **门禁只加不减**：硬规则、退出码语义、产物闸门、独立审查——可以补说明、补索引，不可以
   改轻改少。`SKILL.md` 顶部写了这条，改动前先读。
5. **规则要给来龙去脉**：只写「怎么做」不写「为什么」，专业人士也只能照抄。凡是阈值、口径、
   伦理条款，都要交代来源、适用场景与违反后果（见 §8 末段）。

v1.27 修复契约（本节补充）：宽泛领域按资源、阻力和关系条件描述，不用单次事项成败替代判断对象。
每个判断交代事实、解释规则、范围及相反条件；逆行不证明现实进度落后同龄人。
主星限与月限属于同一技法，太阳弧年度切片仅为年度背景；未算精确重叠起止，不得称整年行动窗口。
出生时间影响以三个场景敏感性结果为准；±15分钟不是用户提供的误差，不要求各卡重复固定撤回词。
交付阶段审查失败关闭；执行者 final_status 只是修正声明，初审 FAIL 后须同一独立审查者逐项确认。


## v1.28 内容契约维护矩阵

content_contract.py ↔ SKILL/06/09/runbook ↔ test_content_contract.py；修改正文规则须同步样例及语义验收。
compose_interpretation.py 统一生成总论/卡片/年度；report_render/product_check 共用确定性校验。
新接口仅给单盘 chart/forecast，合盘沿用原契约。旧报告缺字段只记未记录，不自动声明稳定或通过。
本轮未授权 commit/push：所有改动完成后记录代码指纹冻结，再审阅基线差异；不得修改 tests/frozen。
