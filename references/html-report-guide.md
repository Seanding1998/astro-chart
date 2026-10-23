# html-report-guide · 报告 schema 与渲染契约（v1.7.0）

> **这份文件是给「填字段的人/agent」看的，不是给出 HTML 的人看的。**
> 报告的观感与结构由 `scripts/generate_report.py` 唯一决定；**任何情况下都不要手写 HTML**
> （不手写 `<div>`、不手写 `<table>`、不手写 CSS）。
>
> 渲染器：`scripts/lib/report_render.py`（`scripts/generate_report.py` 是它的 CLI）
> schema 常量：`REPORT_SCHEMA = "astro-chart/report/1"`

---

## 0. 工作方式（三步）

```bash
PY=venv/Scripts/python.exe
# 1) 正常排盘：入口脚本写完分层产物后会自动生成 报告数据.json + report.html
# 2) 你（agent）补齐 06-断语与解读.md 里的 references 关键句摘录
#    落位：在 06 的文末加一节
#      ### agent 补齐：已加载 references 清单与关键句摘录（防假读）
#    9 篇各 1–2 句原文摘录 + 锚点；**不要**写进 01–05 的事实层
# 3) 重渲染（不重算任何数值）+ 交付前校验
$PY scripts/generate_report.py --outdir "<产物目录>" --republish-layers
$PY scripts/generate_report.py --outdir "<产物目录>" --validate     # 不过 = exit 1，不许交付
```

**正文唯一源铁则**：正文只以磁盘上的 `NN-*.md` 为源（**禁止总结、压缩、改写、删节**）；`报告数据.json` 只存 `md_digest`（sha256/字符数/行数），渲染与校验时由 `load_report()` 从磁盘读回全文（v1.8.5；旧产物里可能还带 `md_full`，仍兼容）。
`--validate` 会检查每步长度下限与「`报告数据.json` 与磁盘 md 是否同步」，
低于下限或不同步直接报错阻断。

**渲染器故意做窄**：只支持下面这个 markdown 子集。子集之外的写法一律当段落转义输出
（不报错、不猜测）：标题 `#`–`####`／段落／加粗 `**`／行内码 `` ` ``／有序列表／无序列表／
引用 `>`／管道表格／围栏代码块 ```` ``` ````／分隔线；
外加本项目特有的一条：**定宽对齐块**（缩进两格、或列间两个以上空格、或规则线）
整块进 `<pre class="md-fixed">`——本项目的报告正文大量使用空格对齐表，当段落渲染会丢光对齐。
另外一条**语义类名**（v1.25.0）：以 `**能做的方向**：` 开头的段落渲染为 `<p class="md-p md-advice">`，
CSS 把整段加粗、字号略大——06 的每张卡都靠这个段首标记来突出行动建议，不要改成别的说法。

---

## 1. 顶层域（**固定五个，字段名不得随意增删**）

| 域 | 类型 | 数据来源 | 谁写 |
| --- | --- | --- | --- |
| `meta` | object | 入口参数 + `07-独立校验.md` + 附论口径表 | 脚本 |
| `natal` | object | `chart-data.json#/params`、`#/aspects`、`#/classical` | 脚本 |
| `transit` | object | `chart-data.json#/timing`、`#/range` | 脚本 |
| `steps` | object（键 = 分步号） | `chart-data.json#/files` + 分步 md 首部 | 脚本 |
| `md_digest` | object（键 = 分步号） | 磁盘上 `NN-*.md` 的 sha256 / 字符数 / 行数 | 脚本读文件后算 |

顶层还有三个标量：`schema`（固定字符串）、`skill_version`、`kind`（`chart`/`forecast`/`synastry`）。

> **v1.7.0**：`schema` 仍是 `astro-chart/report/1`——五域结构与必填字段没变，只是 `natal`
> 多了**可选**字段 `chart`（报告首页的星盘图）。「缺 `chart`」= 没有图，不是非法报告；
> 只有**有图却坏了**（不是 `<svg>`、含 `<script>`、HTML 里没渲染出来）才算 error。
> 版本号只在**必填字段或域结构变化**时才升。

---

## 2. `meta` 逐字段

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `title` | string | ✓ | 报告标题（`星盘报告 · <名字>`） |
| `subtitle` | string | ✓ | 副标题：盘型 + 出生参数/区间 + 版本 |
| `command` | string | ✓ | 生成命令（原样可复跑） |
| `generated_from.data` | string | ✓ | 固定 `chart-data.json`（机器权威） |
| `generated_from.steps` | array | ✓ | 每步的 `{key,file,lines,generator,summary,note}` |
| `degraded` | object \| null | ✓ | 与 `_params.json#/degraded` 同源；非空时报告必须出现「数据降级」 |
| `review` | object \| null | ✓ | 从 `07-独立校验.md` 的 `## 独立审查结论` 解析 |
| `review.verdict` | string | — | `PASS` / `FAIL` / `PASS（有保留）`；`未审查` 会给警告 |
| `review.reviewed_at` | string | — | ISO 时间；未审查写 `—` |
| `review.findings` | array | — | 审查发现（带 severity） |
| `review.remediated` | array | — | 「改了哪一条 + 依据哪条修改项」；没改写「无」 |
| `declared` | object | ✓ | **从附论口径表解析出来的口径声明**（用于口径一致性判据） |
| `declared.aspect_kind_count` | int \| null | — | 只有写成 `N 种（…）` 才被当作声明 |
| `declared.aspect_kinds` | array | — | 上面括号里点到的种类 |
| `declared.orb_note` | string | — | 容许度一行原文 |
| `declared.participants` | string | — | 参与点一行原文 |
| `declared.house_system` | string | — | 宫位制一行原文 |
| `validation` | object | 由渲染器写 | `--validate` 的结论（errors/warnings）；**闸门扫描占位串时跳过本字段** |

## 3. `natal` 逐字段

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `birth` | object | `name/city/nation/local_datetime/utc_datetime/julian_day/latitude/longitude/timezone` |
| `config` | object | `zodiac_type/house_system/house_system_id/house_system_actual(可选)/perspective` |
| `angles` | object | `{"ASC 上升": 度, "MC 天顶": 度}` |
| `diurnal` | bool | 日盘/夜盘 |
| `planets` | array | 每项：`key/name/name_cn/sign/sign_cn/degree_in_sign/absolute_degree/house/house_cn/retrograde/precision_class/tags[]` |
| `planets[].tags` | array | `tag-retro`（逆行）/`tag-combust`（燃烧）/`tag-dignity`（尊贵）/`tag-speed`（近似源） |
| `houses` | array | 12 项：`index(1–12)/label(ASC/MC)/sign/sign_cn/cusp_absolute_degree` |
| `aspects` | array | 每项：`p1/p2/aspect/aspect_cn/orb/aspect_degrees/movement` |
| `classical` | object | 宫主星/尊贵/接纳互容（`chart-data.json#/classical` 原样） |
| `chart` | object | **报告首页的星盘图**（v1.7.0）。`{file, bytes, svg, problems[], note}`：`file` = 产物目录里那份 SVG 的文件名（无图 = `null`）；`svg` = **内嵌的 SVG 原文**（读入时已剥掉 XML 声明/HTML 注释、并清掉 `script`/`foreignObject`/`on*` 事件属性）；`problems` 非空即 error；`note` 例如「SVG 文件已不在目录，沿用已内嵌的那份」 |
| `chart.file` | string \| null | 目录里挑中的 SVG 文件名。挑选顺序：`*双轮盘*.svg` → `*本命盘*.svg`（旧产物可能是 `*_natal.svg`） → 任意 `*.svg` |
| `chart.svg` | string | **逐字内嵌**的 SVG（不是路径）。报告要能单文件交付，所以图不进 `<img src>` |
| `patterns` | array | **格局**（v1.8.0）：`chart-data.json#/patterns` 原样。每项 `{id, key, name_cn, members[], members_cn[], status, orb_max, detail}`；`id` = `GK-01`…`GK-08`（同时就是锚点，读法见 `references/格局速查.md`）；`status` ∈ `严格成局`/`成局`；没有格局时是 `[]`（**不是**缺字段） |

## 4. `transit` 逐字段

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `range` | object \| null | `{start_year, end_year}`；本命盘为 `null` |
| `counts.event_count` | int \| null | 流年事件数 |
| `counts.exact_count` | int \| null | 精准成相数 |
| `counts.eclipse_count` | int \| null | 日月食次数 |
| `timing` | object | `chart-data.json#/timing` 原样（`profection`/`firdaria`/`solar_arc`/…） |
| `windows` | array | 应期窗口卡：`{title,start,end,techniques[],theme}` |

## 5. `steps` 与 `md_digest`

`steps[<分步号>]`：`{key, file, lines, generator, summary, note}`；
`md_digest[<分步号>]`：该 `file` 的 sha256 / 字符数 / 行数；**全文在磁盘上**，渲染时读回。

- 键集合必须与 `chart-data.json#/layered.steps` 一致（chart：`01/04/06/07`；forecast：`01`–`07`；
  synastry：`01`–`05`）。
- `generator` 取值：`脚本` / `agent` / `脚本+agent`（06 是第三种：正文脚本生成、references 摘录 agent 补）。
- 每步字符数下限（防压缩）：`01/02 ≥ 600`、`03/04/05 ≥ 300`、`06 ≥ 800`、`07 ≥ 200`，
  合计 ≥ 2500。`06` 仍是未补齐骨架时，长度不足只给**警告**（正常中间态），一旦交付前仍如此则警告必须清零。

---

## 6. `--validate` 的判据（errors 非空即 exit 1，阻断）

| # | 判据 | 为什么 |
| --- | --- | --- |
| 1 | 顶层五域齐全、`schema` 正确 | 报告不许只有半张表 |
| 2 | `steps` 与磁盘 md 的键一致、每步过长度下限、合计过下限 | 防「只贴文件名不摘正文」的压缩 |
| 3 | 磁盘 md（读回后）不含占位文本（`待补充`/`TODO`/`未做分析`/`仅含排盘信息`） | 防交半成品 |
| 4 | `0 ≤ 度 < 360`、`1 ≤ 宫 ≤ 12`、`orb ≥ 0`、年份在 1–3000 | 数值越界（v1.5.0 闸门对这类注入零防御） |
| 5 | **口径串与实际相位种类一致** | F-05 的根：附论写「7 种」而正文只有 5 种 |
| 6 | `degraded` 非空时正文必须出现「数据降级」 | 三处留痕自洽 |
| 7 | `07` 的 `## 独立审查结论` 存在且 `verdict` 非空 | 让「到底审了没有」可被机器查 |
| 8 | 观感判据：class/id 选择器 ≥ 40、内嵌 CSS ≥ 6 KB | 报告要能一眼分出盘面/断语/应期/风险/附录 |
| 9 | **`报告数据.json` 与磁盘分步 md 同步** | agent 补齐 06 之后忘了重渲染 = HTML 陈旧副本（F-20） |
| 10 | **星盘图（v1.7.0）**：`natal.chart` 存在且类型正确；有 `svg` 时它必须是 `<svg>`、无危险构造；**`report.html` 里必须有 `<svg`**（JSON 有图而 HTML 没有 = 陈旧副本） | 报告前面部分要有星盘图，且图与其余内容同源；「没图」只给**警告**，「图坏了」才阻断 |
| 11 | **格局（v1.8.0）**：`natal.patterns` 是列表；每项的 `id ∈ GK-01…GK-08`、`status ∈ {严格成局, 成局}`；有格局时 `report.html` 里必须有 `class="pattern-table"` | 格局只有一个权威（`lib/patterns.py` → `#/patterns`）；报告里有几张 `pat-id` 行就有几项 |
| 12 | **锚点（v1.8.0）**：分步 md 与产物里出现的每个锚点（`NN-x.y`、`GK-nn`）都必须能在 `references/` 里解析 | 锚点是产物与知识库之间**

---

## 7. 不要做的事

- ❌ 手写或手改 `report.html`（下次重渲染就没了，而且闸门查的是 `报告数据.json`）。
- ❌ 把星盘图写成外链（`<img src="xxx.svg">`、`<object>`、`<iframe>`、`url(http…)`）——
  `report.html` 必须自包含；图的正文一律进 `natal.chart.svg`。命名空间声明
  （`xmlns='http://www.w3.org/2000/svg'`）不算外链，它不是资源请求。
- ❌ 手改 `报告数据.json` 里的哈希或 `md_digest`（正文请改 md 文件本身，然后 `--republish-layers`）。
- ❌ 改 `report_render.py` 的 CSS/类名来「调一下观感」——观感判据是机器校验的，改之前先看 `--validate`。
- ❌ 在 `06` 里只写文件名不摘关键句（第 5 层的防假读门禁 + 第 6 层审查都会拦）。

## v1.27 兼容补充

既有报告 schema 保持兼容，新增字段均可选：`chart-data.json#/birth_time_sensitivity` 保存三个出生时间场景与变化项
（含 ASC/MC/DSC/IC 四轴相对原时刻偏移与三场景最大跨度，跨 0° 用最短角距）；`#/timing_evidence` 标注年度切片与未计算精确重叠；
`#/generation` 保存版本、源码指纹和输入，墙钟计算时间只写 `_provenance.json`。
`#/revision` 保存人工修订时间、原报告版本及哈希。报告器缺敏感性数据时显示“未计算”，不从缺字段推断稳定。

`generate_report.py --validate` 与 `product_check.py` 默认 `delivery`；生成和重渲染内部使用 `draft`。
草稿检查通过不代表交付通过。审查状态必须为已通过；初审 FAIL 后，执行者 final_status 不能替代独立确认。
`07` 的 `confirmation` 为单行 JSON：status、reviewer、confirmed_at、items；每个 item 含 id、status、evidence，
每个 finding 只能有一个主编号且编号唯一，items 覆盖全部主编号。
delivery 阶段还会交叉核对：`07` 源记录 ↔ `报告数据.json#/meta.review` ↔ `report.html` 审查徽章/确认展示；
任一不同源即阻断。HTML 审查面板显示原始 verdict、reviewer、reviewed_at、有效状态、逐项 findings/remediated 与确认记录。

审查记录须有稳定 `reviewer` 与带时区 `reviewed_at`；confirmation.reviewer 必须与原 reviewer 相同，
confirmed_at 为合法带时区 ISO 时间且不早于初审。文本字段只作过程留痕，不替代真实独立审查授权。
