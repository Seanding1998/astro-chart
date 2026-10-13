"""应期技法层（v1.2.0）：主星限 / 法达 / 太阳弧 / 黄道释放 / 主限。

这一层把「哪一年、哪一月、哪一天该发生什么」的候选时点算出来。它**不解释含义**——
含义按 `references/07–09` 的规则写，时点按这里的口径算。

口径（写死；与引擎实测一致，依据见桌面《引擎能力探查.md》§4.5）：

- **主星限（profection）**：年界 = 生日；从上升所在星座起算整宫；`(age mod 12) + 1` 宫；
  主星取该宫头星座的**古典庙主**。引擎 `ProfectionsFactory` 即此口径（实测 28 岁 →
  第 5 宫处女 → 水星）。
- **月限（月主星）**：引擎只给年级，本层自算。口径（R4 调研定案，双源一致）：
  整宫推进、**生日 = 起点**（第 1 个月与年宫同宫）、每月长 = **年 ÷ 12 等分**（不是太阴月，
  也不是日历月）。起算点「起点派」为现代主流（Augurine 明确 "first month (birthday through
  one month later)"；Moira 源码 `month_index=0` = 年宫）；「中点派」为异说，保留为异说。
  ⚠ 古典一手（Valens「月光距离」法）**未取得原文**，本层不实现。
- **法达（firdaria）**：引擎 `FirdariaFactory`。日生盘顺序 太阳10→金星8→水星13→月亮9→
  土星11→木星12→火星7→北交3→南交2（一轮 75 年）。
  **本 skill 采用阿布·马谢尔版**（交点排在七星之后 = 70–75 岁），与引擎一致；
  Bonatti 变体（夜生盘把交点插在火星之后）**不采用**，只在文档里注明存在这一分歧。
  **交点段不分子周期**（阿布·马谢尔：交点无庙宫，不参与行星轮值）——引擎实测交点段
  `sub_periods` 为空，与本口径一致。
- **太阳弧（solar arc）**：引擎 `SolarArcFactory`。**实测用的是「真实太阳弧」**
  （弧值/年龄 ≈ 1.005–1.009；10 岁 10.0658°、40 岁 40.2646°），**不是** 1°/年、
  **也不是** Naibod（0.98564733°/年）——报告与文档里必须声明用的是哪一套。
  度量空间是**黄经**；传统主限另有**赤经（RA）**度量（Makransky），那是另一套口径。
  引擎已给出 `directed_to_natal_aspects`（方向点 ↔ 本命点，含 orb）。
- **黄道释放（ZR）**：引擎 `ZodiacalReleasingFactory`，默认福点、2 层。
- **主限（primary directions）**：引擎 `PrimaryDirectionsFactory`，`rate_key='ptolemy'`
  （实测 80 年 260 条、<0.1 s）。本版是否进报告见 CHANGELOG；**不许写「本工具不支持」**。


## 逐技法算法与阈值（v1.8.0 下沉自 `references/08` 第五节）

> 这一节是**确定性换算**的原文：算法、阈值、周期表、副期划分、容许度惯例。
> 放在代码里的原因：它可复算、可被测试看守（见 `tests/test_timing_knowledge.py` 的三个算例）；
> 知识库 `references/08` 第五节只留指针与口径声明。

## 第五节 三套实操细节（可照着算）

### 5.1 主星限（Profection）：定年与定月

#### 5.1.1 年的取法（可直接照算）

`text
输入：上升星座 rising_sign、出生周年日 birthday、目标日期 D
1. age = 实足年龄（按生日周年日进位） # 年界 = 生日，不是 1 月 1 日
2. house_index = (age mod 12) + 1 # 1..12，1 = 上升所在星座
3. profected_sign = 上升星座顺行 (house_index - 1) 个星座 # 整宫制
4. 年主星 LOTY = classical_domicile_ruler(profected_sign) # 古典庙主
`

| 规则点 | 结论 | 依据／为什么 | 标签 |
|---|---|---|---|
| 从哪个星座起算 | **从上升星座本身算第 1 宫**（第 1 年 = 上升星座） | 整宫制下「上升所在星座」即第 1 宫 | — |
| 年界 | **生日周年日**，不是 1 月 1 日，也不是太阳返照日 | 传统以「出生周年」为年界；用 1 月 1 日会让整年错位 | — |
| 宫制 | **整宫制（whole sign）**，不要用 Placidus 宫头 | 主星限是希腊化技法，与象限制不同源 | — |
| 主星用古典还是现代 | **古典七星庙主**（天蝎→火星、水瓶→土星、双鱼→木星） | 传统体系里三王星不在庙主表中 | — |
| 现代守护星的用法 | 部分现代实践者用天王/海王/冥王替水瓶/双鱼/天蝎 | 与古典口径并列时**必须声明** | — |
| 12 岁回归 | 12/24/36/48 岁回到上升宫 | `(age mod 12)+1` 的直接结果 | — |
| 年主星的另一个传统名 | Gansten 用 **divisor of the ascendant**；波斯语 `sālkhudā`；阿拉伯语 `ṣāḥib al-sana` | 名词不同源，指同一颗星 | — |
| 年主星的职能界定 | 年主星是**最低一级**的时间主星，职能是「管理／疏导」更高级 chronocrator 的影响力 | Gansten Ch.8：年主星是 "the ruler of the year managing or channelling the influence of higher-level chronocrators" | — |

**古典庙主表**（可直接抄进任何手算）：

| 星座 | 庙主 | 星座 | 庙主 |
|---|---|---|---|
| 白羊 | 火星 | 天秤 | 金星 |
| 金牛 | 金星 | 天蝎 | **火星** |
| 双子 | 水星 | 射手 | 木星 |
| 巨蟹 | 月亮 | 摩羯 | 土星 |
| 狮子 | 太阳 | 水瓶 | **土星** |
| 处女 | 水星 | 双鱼 | **木星** |

#### 5.1.2 月限（月主星）怎么算——三种口径与定案

| 口径 | 规则 | 生日的角色 | 出处／标签 |
|---|---|---|---|
| **A. 整宫月限（本 skill 采用）** | 从**年宫**起，每月推 1 宫；第 1 个月与年宫同宫 | 生日 = **起点** | Augurine《Monthly Profections》明确 "anchor date = Birthday, not January 1st"、"first month (birthday through one month later)…"；Moira 源码 `month_index=0` = 年宫 |
| B. 连续／度数推进 | 上升点按 30°/年连续推进 → 2°30′/月 ≈ 每 12.175 天 1° | 与年界同步、连续滑动 | al-Tabarī《Persian Nativities II》pp.32–35；Abu Ma'shar 的 `maiora esse`「大状况」从此推进起算，「小状况」从**返照盘上升**起算 360°/年 |
| C. Valens 的「月光距离」法 | 用月亮距上升的距离定位月主星 | 非整宫计数 | Valens《Anthology》Bk IV；Moira 源码**明确声明**未实现、也不声称等价于该方法 |

**本 skill 采 A**，理由有三：与年主星同源（都是整宫庙主）、可复算可解释、且与引擎的年级输出天然衔接。`timing.month_lord(policy="equal_twelfths")` 即此口径（另留 `calendar_month` 仅作对照，不推荐）。

`text
# 月限（口径 A）
1. month_index0 = 0..11 # 0 = 生日当天开始的第 1 个月
2. 被限月星座 = 年宫星座顺行 month_index0 个星座
3. 月主星 = classical_domicile_ruler(被限月星座)
`

| 月限细节 | 结论 | 标签 |
|---|---|---|
| 生日是起点还是中点 | **起点**（生日起第 1 个月与年宫同宫）；「中点派」保留为异说 | — |
| 每月长度 | **年 ÷ 12 等分**（生日→次生日），**不是太阴月、也不是日历月** | — |
| 是否从年宫**起算** | 是：第 1 个月与年宫同宫，第 2 个月 = 年宫 +1 宫 | — |
| 中世纪差异与古典一手 | Abu Ma'shar / Shāhmardān（`intihā-yi shuhūrī`）用不同速率、月/日/时各有独立速率；而 **Valens 的月光距离法未取得原文**，本层不实现 | — |

> **实现注意（可照搬）**：生日落在 2/29 或出生地有夏令时重复时刻时需要显式策略。引擎 `ProfectionsFactory` 取民间惯例——2/29 出生者在平年顺延到 **3/1**（`timing.month_lord` 的 `_anniversary()` 同此）；Moira 的 `profection_chronology` 也为「2/29 与 DST」各设了 policy。

#### 5.1.3 激活规则（怎么从年宫断出具体事件）

| # | 规则 | 内容 | 标签 |
|---|---|---|---|
| A1 | 落宫行星被激活 | 本命落在**被限宫位星座**里的行星全被点亮；吉星加分、凶星加压 | — |
| A2 | 年主星的状态与所主宫位 | 年主星的**本命落宫、星座、必然尊贵/无力**决定事件「怎么发生」，其**在本命盘中所守护的宫位** = 事件的题材范围；与本命年主星紧密合相的行星（约 ≤3°）一并算 | ／（最后一项） |
| A3 | 行运与返照触发 | 行运木／土／火／日与本命年主星合、冲、刑（尤其合相）= 定月份；行运土星／火星刑冲年主星 → 当年压力集中点；年主星在**返照盘**中的位置与配置一并看（波斯/阿拉伯尤其重视） | ／ |
| A4 | 单靠主星限不够 | 传统不把主星限当单独断事依据，须与主限/返照/行运**多层共指** | — |

### 5.2 法达（Firdaria）：定人生章节

#### 5.2.1 完整周期表

七星 7+8+9+10+11+12+13 = **70 年**，加北交 3 + 南交 2 = **一轮 75 年**。
出处：Abu Ma'shar《The Great Introduction to Astrology》Vol.2 pp.800–801；Shāhmardān al-Rāzī《Rawḍat al-munajjimīn》pp.127、483–492；al-Bīrūnī《The Book of Instruction…》p.321；Bonatti（Zoller 译）pp.32–39；Gansten 2019。

| 序 | 日生盘主星（年限） | 日生年龄区间 | 夜生盘主星（年限） | 夜生年龄区间 |
|---|---|---|---|---|
| 1 | 太阳（10） | 0–10 | 月亮（9） | 0–9 |
| 2 | 金星（8） | 10–18 | 土星（11） | 9–20 |
| 3 | 水星（13） | 18–31 | 木星（12） | 20–32 |
| 4 | 月亮（9） | 31–40 | 火星（7） | 32–39 |
| 5 | 土星（11） | 40–51 | 太阳（10） | 39–49 |
| 6 | 木星（12） | 51–63 | 金星（8） | 49–57 |
| 7 | 火星（7） | 63–70 | 水星（13） | 57–70 |
| 8 | 北交点（3） | 70–73 | 北交点（3） | 70–73 |
| 9 | 南交点（2） | 73–75 | 南交点（2） | 73–75 |

| 要点 | 结论 | 标签 |
|---|---|---|
| 75 岁后与年限逻辑 | 走完 75 年后从头循环（日生重回太阳，夜生重回月亮）；日夜盘**只影响起点与顺序，不影响年限**；年限的内在逻辑是以太阳为轴的升序——火星 7、金星 8、月亮 9、太阳 10、土星 11、木星 12、水星 13；三王星不在体系内（传统法达只用七星 + 交点） | ／（Shāhmardān p.127） |
| 起算点与日夜盘判据 | 起算点 = **出生那一刻**（0 岁整），不是生日周年；日夜盘按**太阳在地平线上/下**判定（宫位判定），不是「白天/晚上出生」的粗略说法 | — |
| 与主星限配合 | 法达给「大章节」底色，主星限给「这一年的具体主题」；同一颗星时该星事项显著放大 | — |

> **夜生盘交点位置**：
> - **阿布·马谢尔 / Shāhmardān 版本（本 skill 采用）**：走完七星后才到交点 → 日夜盘的交点都在 **70–75 岁**。
> - **Bonatti 变体**：夜生盘把交点**插在火星之后**（39 岁起）：月亮→土星→木星→火星→**北交→南交**→太阳→金星→水星。依据是 Bonatti 说夜生盘「在所有方面」照日生盘排。
> 两版在 **39 岁之后的夜生盘**给出完全不同的时间主星，且**必须声明跟哪一版**——本 skill 用阿布·马谢尔版（`timing.FIRDARIA_NODE_POLICY = "abu_mashar"`）。

#### 5.2.2 副期（子周期）划分

`text
子段长度 = 大期年限 ÷ 7 # 精确等分，不取整（太阳 10 年 → 每段 10/7 ≈ 1 年 5 个月 13 天）
第 1 个子段 = 大期主星自己
其后按「该盘法达顺序」继续轮转（从大期主星起首，取 7 个）
例：日生盘太阳段 → 太阳→金星→水星→月亮→土星→木星→火星；金星段 → 金星→水星→月亮→土星→木星→火星→太阳
`

| 规则 | 结论 | 标签 |
|---|---|---|
| 子段主星顺序 | = **该盘的法达主星顺序**，从大期主星起首 | — |
| 子段长度 | 必须**精确等于 1/7**，不是近似月数 | — |
| **交点段不分子段** | 北交 3 年、南交 2 年**不再七等分**——Abu Ma'shar：交点无黄道庙宫，不与行星同列参与轮值；部分现代软件仍分七段，属实现差异，引用时必须标注 | ／（后者） |

### 5.3 太阳弧（Solar Arc）：定触发点

#### 5.3.1 四种算法与两层度量空间

| 算法 | 每年推进 | 出处 | 标签 |
|---|---|---|---|
| **1°/年（简化弧）** | 恰好 1°00′00″ | 现代简化做法；Moira 中独立命名为 `one_degree_longitude`/`one_degree_right_ascension`，说明它与真实太阳弧是**两套并列技法** | （简化） |
| **Naibod 率** | **0.98564733°** = 59′08″ | Naibod（Valentin Naboth, 1523–1593）取**太阳日均运动**作时间量度；Moira 源码常量 `0.98564733°/年`（= 360/365.2422；注意 `360/365.25 = 0.9856262` 是另一种写法） | — |
| **真实太阳弧（本 skill 采用）** | 逐年不同，平均 ≈1.0055–1.014°/年 | 目标日太阳黄经 − 出生太阳黄经 | （天文上最一致） |
| **平太阳弧** | 用平太阳 | Moira 单列 `mean_solar_arc_longitude` | — |

| 算法 | 10 岁 | 40 岁 | 与引擎实测比较 |
|---|---|---|---|
| 1°/年 | 10.0000° | 40.0000° | ✗ 偏低 |
| Naibod（0.9856） | 9.8560° | 39.4240° | ✗ 明显偏低 |
| **真实太阳弧** | 引擎 10.0658° | 引擎 40.2646° | ✓（弧/年龄 ≈ 1.0066） |

> 上表两列引擎实测值来自素材二记录的另一张盘（本文件 5.3.4 的算例改用可复算的基线盘）。

| 要点 | 内容 | 标签 |
|---|---|---|
| 同构性、Naibod 偏小与波动 | 四种算法都是「把同一个弧加到全盘所有点」的同构技法，**区别只在弧长怎么定**；Naibod < 1° 是因为太阳日均运动 59′08″ 略小于 1°；真实太阳弧随出生季节波动——北半球夏末（远日点附近）最慢 → 弧率最低，冬季（近日点）→ 弧率最高 | — |
| **两层度量空间** | **黄经（longitude）** 或 **赤经（right ascension, RA）**。传统主限的默认是**赤经**度量（Makransky 记作 "equated to time with the True Solar Arc in Right Ascension measure"）；现代太阳弧的默认是**黄经**。本 skill 用**黄经** | （Makransky） |

#### 5.3.2 容许度惯例与「触点前后」

| 惯例 | 数值 | 说明 | 标签 |
|---|---|---|---|
| 紧密容许度 | **1°** | 本 skill `timing.solar_arc(orb=1.0)` 即此档；引擎 `SolarArcFactory` 默认是 3.0°，**引用前必须收紧** | — |
| 宽松容许度 | 1–2° | 用于「逐步逼近—精确—离开」的三段式判读 | — |
| 时间换算与三段式 | 1° ≈ 1 年 ≈ 12 个月；0.5° ≈ 6 个月；1′ ≈ 约 6 天 | 精确值用该盘该年的 `arc_per_year` 换算（见 5.3.4）；触点前 → 酝酿／铺路，精确成相 → 事件爆发点，已过 → 余波、结果显形 | ／（中段） |
| 是否推进上升 | 引擎口径：**推进**（`_DIRECTABLE_FIELDS` 含 ASC/MC/DSC/IC，方向点集合 14 点含 ASC/MC）；文献上有流派不加，Vertex 一般不加 | 分歧点，引用别家结论前先声明 | — |

#### 5.3.3 怎么用太阳弧定事与定日期

`text
1. arc = 次限太阳黄经(目标时刻) − 本命太阳黄经 # 真实太阳弧
2. 对每个本命点 P：directed_P = P + arc
3. 检查 directed_P 是否与本命点 Q 成相（合/冲/刑/拱/六合），orb ≤ 1°
4. 命中 → 用「orb ÷ 该盘该年的 arc_per_year」换算成距精确点的年数/天数
5. 再看行运是否同时触发同一本命点（双层共指 → 可断具体事件）
6. 反向太阳弧：用同一弧反查「哪个本命点会被推进到关键位置」，用于生时校正（结论标为假设）
`

| 用法要点 | 内容 | 标签 |
|---|---|---|
| 弧→方向点 | 全盘**同加一个弧**，相对关系不变，**只与本命盘比较**，不比较方向点互相；与次限的区别是：太阳弧为「全盘同步平移」，次限为「一日=一年」的**真实行星运动**，同日两者推进量不同 | — |
| 与外行星、反向用法 | 方向点碰到本命外行星（尤其土星/天王/冥王）= 重大转折；反向太阳弧用于验生时，「本命点 + 弧」碰到关键本命点则支持当前生时，命中与否都只能写成**假设** | — |

## 生命阶段性的行运量级（v1.8.0 下沉自 `references/03` §4.1）

> 全部数字为**常见口径**；实算以本命盘为准。「起始时间量级」＝该行运**进入容许度**的年龄，
> 不是精确成相年龄。机器可查的那份是模块常量 `AGE_BANDS`（口径常量必须写在代码里）。

### 4.1 生命阶段性的行运（年龄与起始时间量级）

> 全部数字为**常见口径**；实算以本命盘为准。「起始时间量级」＝该行运**进入容许度**的年龄，不是精确成相年龄。

| 行运 | 周期 | 常见年龄 | 起始时间量级 | 持续窗口 | 可信度 |
|---|---|---|---|---|---|
| 木星回归<br>木星对分 | ~11.86 年<br>~11.86 年 | 12 / 24 / 36 / 48 / 60 / 72 / 84<br>约 6 / 18 / 30 / 42 … | 略早于整数年龄<br>整数年龄 ±1 | 约 1 年（紧窗口约 1 个月）<br>数周–数月 | <br> |
| 土星刑（上弦 / 下弦 / 后续各次） | 29.46 年 | 约 7 / 21–22 / 36–37 / 51–52 / 66–67 / 81 | 6–8 / 20–23 / 35–38 / 50–53 / 65–68 / 80–82 | 数月 | （7、21–22）<br>（其余） |
| 土星对分（第一 / 二 / 三次） | 29.46 年 | 约 14–15 / 43–44 / 73–74 | 13–16 / 42–46 / 72–75 | 数月 | （第一次）<br>（第二、三次） |
| **土星回归**（第一 / 二 / 三次） | 29.46 年 | **约 29.5 / 58–59 / 87–88**（常见 28–30） | 27–32（常称「五年长过程」）/ 57–60 / 86–89 | 8–15 个月（三次成相时） | （第一、二次）<br>（第三次） |
| 天王星刑（上弦）<br>**天王星对分** | ~84 年<br>~84 年 | **约 21**<br>**约 42**（40–43） | 20–22<br>40–44 | 1–2 年<br>1–2 年 | <br> |
| 天王星刑（下弦）<br>天王星回归 | ~84 年<br>~84 年 | 约 63<br>约 84 | 62–64<br>83–85 | 1–2 年<br>1–2 年 | <br> |
| **海王星刑（上弦）**<br>海王星对分<br>海王星回归 | ~165 年<br>~165 年<br>~165 年 | **约 41**（39–43）<br>约 82（80–84）<br>约 165 | 39–44<br>79–84<br>— | 2–3 年<br>2–3 年<br>— | <br><br> |
| **冥王星刑（上弦）**<br>冥王星对分<br>冥王星回归 | ~248 年<br>~248 年<br>~248 年 | **36–52**（因出生年代差异极大）<br>取决于轨道，非固定<br>约 248 | 视轨道位置，±5 年<br>—<br>— | 2–3 年<br>2–3 年<br>— | <br><br> |
| **凯龙回归**<br>凯龙刑（上弦 / 下弦） | ~50.7 年<br>~50.7 年 | **48–52**（常说 ~50）<br>约 20–22 / 约 37–40 | 47–53<br>因轨道极偏心，视本命星座 | 9–12 个月<br>1–2 年 | <br> |
#### 冥王星刑的年龄分歧（务必谨慎）

| 出生年代（本命冥王所在星座） | 常见冥王星上弦刑年龄 | 来源口径 | 出生年代（本命冥王所在星座） | 常见冥王星上弦刑年龄 | 来源口径 |
|---|---|---|---|---|---|
| 约 1939–1957（狮子） | 30 代末–40 代初 | （不同来源差 5–10 年） | 约 1957–1972（处女） | 30 代末 | — |
| 约 1972–1984（天秤） | 30 代末–40 代初 | — | 约 1983–1995（天蝎） | 30 代末–40 代初（冥王近日点附近移动快） | — |
| 约 1995–2008（射手） | 常常推迟到 40 代后段 | — | — | — | — |

> **量级对比**：冥王星在近日点约 2.5°/年，在远日点约 0.5°/年——相差 5 倍，这是「冥王星相位年龄不能取平均」的物理原因。
> **措辞后果**：「冥王星刑发生在 40 岁」是不准确的说法；正确说法是「冥王星刑的年龄随出生年代变化，需要按本命盘实算」。凯龙同理（过 Aries 超 8 年、过 Libra 不到 2 年）。

#### 中年行运簇（midlife transit cluster）

| 行运 | 常见年龄 | 主题问题 | 可信度 | 行运 | 常见年龄 | 主题问题 | 可信度 |
|---|---|---|---|---|---|---|---|
| 凯龙下弦刑 | 37–39 | 旧伤开始发声 | — | 冥王星上弦刑 | 36–50+（视年代） | 权力与真实性的深层重构 | — |
| 海王星上弦刑 | 41–43 | 旧的答案失效、方向模糊 | — | 天王星对分 | 约 42 | 真实性 vs 已建生活 | — |
| 土星对分（第二次） | 约 44 | 我建的东西站得住吗 | — | 木星回归（第四次） | 47–48 | 新的十二年成长周期 | — |
| 凯龙回归 | 48–52 | 旧伤以完整形态复现 | — | — | — | — | — |

> **重要限定**：这些年龄的「聚集」是各自轨道周期的算术结果，**不是设计**。有来源明确反对把「中年危机」当作占星定义：「『中年危机』是 1960 年代流行心理学的文化概念，没有固定的占星定义」。
> **注意**：中年行运簇在**天王星/海王星/冥王星/土星本命位置落四轴或与日月紧相位**的盘中才最显眼；否则应以土星对分与凯龙回归为可讲的主线。
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from lib.report import ASPECT_CN, POINT_CN, SIGN_CN

# 引擎的点名 → 中文（含四轴；POINT_CN 里已有大部分）
_EXTRA_CN = {"Ascendant": "上升", "Medium_Coeli": "天顶", "Descendant": "下降",
             "Imum_Coeli": "天底", "North_Node": "北交点", "South_Node": "南交点",
             "True_North_Lunar_Node": "北交点", "Mean_North_Lunar_Node": "北交点",
             "Pars_Fortunae": "福点", "Pars_Spiritus": "精神点"}


def cn(name: str) -> str:
    """引擎点名 → 中文（找不到就原样返回，绝不猜）。"""
    return POINT_CN.get(name) or _EXTRA_CN.get(name) or name


def _iso(when: str | date | datetime) -> str:
    if isinstance(when, datetime):
        return when.date().isoformat()
    if isinstance(when, date):
        return when.isoformat()
    return str(when)[:10]


def _age_at(birth_iso: str, when: str | date | datetime) -> int:
    """周岁（按生日当天进位，与主星限的年界一致）。"""
    b = date.fromisoformat(birth_iso[:10])
    w = date.fromisoformat(_iso(when))
    return w.year - b.year - ((w.month, w.day) < (b.month, b.day))


#: 星座顺序（整宫推进用）
SIGN_ORDER = ("Ari", "Tau", "Gem", "Can", "Leo", "Vir",
              "Lib", "Sco", "Sag", "Cap", "Aqu", "Pis")


def profection(subject, when: str | date | datetime, *, years_before: int = 0,
               years_after: int = 0) -> dict:
    """主星限：**整宫推进**（上升所在星座 + age 星座），返回当期年主星。

    ⚠ 为什么不用引擎 `ProfectionsFactory` 的 `sign`：它取的是**该宫宫头的星座**（Placidus
    宫头）。在**有劫夺的盘**上，宫头星座 ≠ 整宫星座，于是年宫星座与年主星都会偏
    （终审实测：10 张随机盘 4 张不一致，且年主星跟着错）。古典主星限是**整宫**口径：
    年宫 = 上升星座顺推 `age mod 12` 个星座。本函数自己按整宫算，并把引擎的宫头口径
    放进 `engine_cusp_sign` 供对照与披露（不一致时 `cusp_differs=True`）。
    引擎仍用于取 `age` 与年界（生日周年）——那部分与宫位制无关。
    """
    from kerykeion.dignities.rulers import get_domicile_ruler
    from kerykeion.profections import ProfectionsFactory

    m = ProfectionsFactory.from_subject(
        subject, target_date=_iso(when),
        years_before=years_before, years_after=years_after).model_dump()
    cur = m["current"]
    age = int(cur["age"])

    asc_sign = str(getattr(subject, "first_house", None).sign)
    idx = SIGN_ORDER.index(asc_sign) if asc_sign in SIGN_ORDER else 0
    whole_sign = SIGN_ORDER[(idx + age) % 12]
    lord = get_domicile_ruler(whole_sign)

    out = {
        "date": _iso(when),
        "age": age,
        "house": (age % 12) + 1,          # 整宫宫号（年宫）
        "sign_cn": SIGN_CN.get(whole_sign, whole_sign),
        "sign": whole_sign,
        "lord": lord,
        "lord_cn": cn(lord),
        "year_start": cur["year_start"][:10],
        "year_end": cur["year_end"][:10],
        "method": "whole_sign",
        "asc_sign_cn": SIGN_CN.get(asc_sign, asc_sign),
        # 引擎（Placidus 宫头）口径，供披露：两者在劫夺盘上会不同
        "engine_cusp_sign": cur["sign"],
        "engine_cusp_sign_cn": SIGN_CN.get(cur["sign"], cur["sign"]),
        "engine_cusp_lord_cn": cn(cur["lord"]),
        "cusp_differs": cur["sign"] != whole_sign,
    }
    out["month_lord"] = month_lord(subject, when)
    out["years"] = m["years"]
    return out


def month_lord(subject, when: str | date | datetime, *,
               policy: str = "equal_twelfths") -> dict:
    """月限主星（本层自算；引擎只有年级）。

    口径（R4 调研定案）：
    - 整宫推进：从**年宫**起，每月推 1 宫。
    - **生日 = 起点**：生日当天到「一个月后」为第 1 个月，与年宫同宫。
    - 每月长 = **年 ÷ 12 等分**（`policy="equal_twelfths"`，默认，调研双源一致）；
      另留 `policy="calendar_month"` 作为对照（按日历月，规则不同，不推荐）。
    """
    from kerykeion.dignities.rulers import get_domicile_ruler

    birth = date.fromisoformat(str(subject.iso_formatted_local_datetime)[:10])
    w = date.fromisoformat(_iso(when))

    def _anniversary(year: int) -> date:
        try:
            return birth.replace(year=year)
        except ValueError:                      # 2/29 出生者在平年
            return date(year, 3, 1)

    if policy == "calendar_month":
        months = (w.year - birth.year) * 12 + (w.month - birth.month)
        if w.day < birth.day:
            months -= 1
        month_index = max(0, months) % 12
        policy_note = "日历月推进（对照口径，不推荐）"
    else:
        anniv = _anniversary(w.year)
        if w < anniv:
            anniv = _anniversary(w.year - 1)
        year_days = (_anniversary(anniv.year + 1) - anniv).days
        offset = (w - anniv).days
        month_index = min(11, int(offset / (year_days / 12.0)))
        policy_note = "年 ÷ 12 等分，生日为起点（R4 调研定案）"

    age = _age_at(str(subject.iso_formatted_local_datetime), when)
    year_house = (age % 12) + 1
    house = ((year_house - 1) + month_index) % 12 + 1
    # 整宫口径：月宫 = 上升星座顺推 (age + month_index) 个星座（不取 Placidus 宫头星座）
    asc_sign = str(getattr(subject, "first_house", None).sign)
    idx = SIGN_ORDER.index(asc_sign) if asc_sign in SIGN_ORDER else 0
    month_sign = SIGN_ORDER[(idx + age + month_index) % 12]
    lord = get_domicile_ruler(month_sign)
    return {
        "month_index": month_index + 1,          # 对外用 1 起（第 1 个月 = 年宫）
        "month_index0": month_index,             # 与调研/Moira 的 0 起对齐，便于对表
        "house": house,
        "sign": month_sign,
        "sign_cn": SIGN_CN.get(month_sign, month_sign),
        "lord": lord,
        "lord_cn": cn(lord),
        "policy": policy,
        "method": "whole_sign",
        "note": policy_note,
    }


def firdaria(subject, when: str | date | datetime) -> dict:
    """法达：当期主周期与子周期。"""
    from kerykeion.firdaria import FirdariaFactory

    m = FirdariaFactory.from_subject(subject, target_date=_iso(when)).model_dump()
    target = datetime.fromisoformat(_iso(when))
    major = sub = None
    for p in m["periods"]:
        if p["start"][:10] <= _iso(when) < p["end"][:10]:
            major = p
            for sp in p["sub_periods"]:
                if sp["start"][:10] <= _iso(when) < sp["end"][:10]:
                    sub = sp
                    break
            break
    out = {"is_diurnal": m["is_diurnal"], "date": _iso(when), "target": target.date().isoformat()}
    if major:
        out |= {"major_lord": major["lord"], "major_cn": cn(major["lord"]),
                "major_years": major["years"],
                "major_start": major["start"][:10], "major_end": major["end"][:10]}
    if sub:
        out |= {"sub_lord": sub["lord"], "sub_cn": cn(sub["lord"]),
                "sub_start": sub["start"][:10], "sub_end": sub["end"][:10]}
    return out


def solar_arc(subject, year: int, *, orb: float = 1.0) -> dict:
    """太阳弧：该年 1 月 1 日的弧值与「方向点 → 本命点」接触。

    口径：引擎用**真实太阳弧**；ord 默认 1°（古典常用的紧容许度）。
    """
    from kerykeion.secondary_progressions import SolarArcFactory

    m = SolarArcFactory.compute(subject, target_year=year, aspect_orb=orb)
    d = m.model_dump()
    contacts = []
    for a in d.get("directed_to_natal_aspects", []):
        contacts.append({
            "directed": a["directed_point"], "directed_cn": cn(a["directed_point"]),
            "natal": a["natal_point"], "natal_cn": cn(a["natal_point"]),
            "aspect": a["aspect"], "aspect_cn": ASPECT_CN.get(a["aspect"], a["aspect"]),
            "orb": round(float(a["orb"]), 4),
        })
    contacts.sort(key=lambda x: x["orb"])
    return {"year": year, "arc": round(float(d["solar_arc"]), 4),
            "arc_per_year": round(float(d["solar_arc"]) / max(1, year - _birth_year(subject)), 4),
            "orb_limit": orb, "contacts": contacts,
            "method": "真实太阳弧", "method_key": SOLAR_ARC_METHOD,
            "measured_space": "黄经"}


def _birth_year(subject) -> int:
    return int(str(subject.iso_formatted_local_datetime)[:4])


def _birth_date(subject) -> date:
    """出生当地日期（主限落日期用）。"""
    return datetime.fromisoformat(str(subject.iso_formatted_local_datetime)).date()


#: Naibod 率：太阳日均运动（360/365.2422）。数值与出处见 R4 调研（Moira 源码 / Makransky）。
#: 本 skill **不用**它算太阳弧，只作对照与校验。
#: 生命阶段性行运的**常见年龄量级**（v1.8.0 从 `references/03` §4.1 下沉）。
#: ⚠ 全部为「常见口径」，实算一律以本命盘为准；「进入」＝该行运进入容许度的年龄，不是精确成相年龄。
#: 结构：行运 → (周期, 常见年龄, 起始时间量级, 持续窗口)
AGE_BANDS: dict[str, tuple[str, str, str, str]] = {
    "木星回归": ("~11.86 年", "12 / 24 / 36 / 48 / 60 / 72 / 84", "略早于整数年龄", "约 1 年（紧窗口约 1 个月）"),
    "木星对分": ("~11.86 年", "约 6 / 18 / 30 / 42 …", "整数年龄 ±1", "数周–数月"),
    "土星刑（上弦/下弦/后续）": ("29.46 年", "约 7 / 21–22 / 36–37 / 51–52 / 66–67 / 81",
                          "6–8 / 20–23 / 35–38 / 50–53 / 65–68 / 80–82", "数月"),
    "土星对分（一/二/三次）": ("29.46 年", "约 14–15 / 43–44 / 73–74", "13–16 / 42–46 / 72–75", "数月"),
    "土星回归（一/二/三次）": ("29.46 年", "约 29.5 / 58–59 / 87–88（常见 28–30）",
                        "27–32（常称「五年长过程」）/ 57–60 / 86–89", "8–15 个月（三次成相时）"),
    "天王星刑（上弦）": ("~84 年", "约 21", "20–22", "1–2 年"),
    "天王星对分": ("~84 年", "约 42（40–43）", "40–44", "1–2 年"),
    "天王星刑（下弦）": ("~84 年", "约 63", "62–64", "1–2 年"),
    "天王星回归": ("~84 年", "约 84", "83–85", "1–2 年"),
    "海王星刑（上弦）": ("~165 年", "约 41（39–43）", "39–44", "2–3 年"),
    "海王星对分": ("~165 年", "约 82（80–84）", "79–84", "2–3 年"),
    "冥王星刑（上弦）": ("~248 年", "36–52（因出生年代差异极大）", "视轨道位置，±5 年", "2–3 年"),
    "凯龙回归": ("~50.7 年", "48–52（常说 ~50）", "47–53", "9–12 个月"),
    "凯龙刑（上弦/下弦）": ("~50.7 年", "约 20–22 / 约 37–40", "因轨道极偏心，视本命星座", "1–2 年"),
}

NAIBOD_PER_YEAR = 0.98564733

#: 本 skill 采用的太阳弧口径：真实太阳弧，度量空间 = 黄经。
#: （传统主限另有赤经 RA 度量；1°/年 与 Naibod 是另两种算法，我们不用。）
SOLAR_ARC_METHOD = "true_solar_arc_longitude"

#: 法达交点段版本：本 skill 采用阿布·马谢尔版（交点排在七星之后 = 70–75 岁），与引擎一致。
#: Bonatti 变体（夜生盘交点插在火星后）不采用，只在文档里注明分歧。
FIRDARIA_NODE_POLICY = "abu_mashar"


def solar_arc_variants(subject, year: int) -> dict:
    """三种太阳弧算法并列，用于**校验**引擎并说明口径。

    - `engine`：引擎给的弧值（应为真实太阳弧）
    - `true_from_progressed_sun`：本层独立复算 = 次限太阳黄经 − 本命太阳黄经
      （次限 = 一天折一年；取与引擎相同的目标时刻，两者应一致——一致即证明引擎确实
      用的是真实太阳弧，而不是我们采信它的自述）
    - `one_degree_per_year` / `naibod`：另两种算法，**本 skill 不采用**，仅作对照
    """
    from kerykeion.secondary_progressions import SecondaryProgressionFactory

    target = f"{year}-01-01T00:00:00Z"
    engine_arc = solar_arc(subject, year)["arc"]
    prog = SecondaryProgressionFactory.compute(subject, target_iso_utc_datetime=target)
    true_arc = float(prog.sun.abs_pos) - float(subject.sun.abs_pos)
    age = _age_at(str(subject.iso_formatted_local_datetime), f"{year}-01-01")
    return {
        "year": year,
        "age": age,
        "engine": engine_arc,
        "true_from_progressed_sun": round(true_arc, 4),
        "one_degree_per_year": round(float(age), 4),
        "naibod": round(NAIBOD_PER_YEAR * age, 4),
        "engine_matches_true": abs(engine_arc - true_arc) < 0.01,
        "method": SOLAR_ARC_METHOD,
        "measured_space": "黄经",
    }


def zodiacal_releasing(subject, when: str | date | datetime, *, lot: str = "fortune",
                       levels: int = 2) -> dict:
    """黄道释放（ZR）：当期段落链（引擎实现，含 loosing of the bond 标记）。"""
    from kerykeion.zodiacal_releasing import ZodiacalReleasingFactory

    m = ZodiacalReleasingFactory.from_subject(
        subject, lot=lot, levels=levels, target_date=_iso(when)).model_dump()
    return {"lot": lot, "lot_sign_cn": SIGN_CN.get(m["lot_sign"], m["lot_sign"]),
            "lot_degree": round(float(m["lot_degree"]), 4),
            "periods": m["periods"], "levels": levels}


def primary_directions(subject, *, max_years: int = 80, start_year: int | None = None,
                       end_year: int | None = None) -> list[dict]:
    """主限：按「出生后第几年」筛出区间内的方向（引擎 rate_key='ptolemy'）。"""
    from kerykeion.primary_directions import PrimaryDirectionsFactory

    rows = []
    for d in PrimaryDirectionsFactory.compute(subject, max_years=max_years):
        x = d.model_dump() if hasattr(d, "model_dump") else d
        yrs = float(x["direction_years"])
        if start_year is not None and yrs < start_year:
            continue
        if end_year is not None and yrs > end_year:
            continue
        # v1.6.0（F-18c）：主限必须给出**日历日期**。v1.5.0 只给「出生后 69.37 年」，
        # 要落到日期得自己加生日——审计实测 05 里主限只列 6/14 条且全无日期。
        _bd = _birth_date(subject)
        _rule = "生日 + N×365.2422 天（主限年＝回归年；N 由引擎 direction_years 给出）"
        rows.append({
            "promissor": x["promissor"], "promissor_cn": cn(x["promissor"]),
            "significator": x["significator"], "significator_cn": cn(x["significator"]),
            "aspect": x["aspect"], "aspect_cn": ASPECT_CN.get(x["aspect"], x["aspect"]),
            "arc": round(float(x["arc"]), 4),
            "years_after_birth": round(yrs, 2),
            "date": (_bd + timedelta(days=yrs * 365.2422)).isoformat(),
            "date_rule": _rule,
            "is_converse": bool(x.get("is_converse")),
            "rate_key": x.get("rate_key"),
        })
    rows.sort(key=lambda r: r["years_after_birth"])
    return rows


# ── 留与逆行段（v1.15.0；判据 references/03 §4.3）──────────────────────

#: 引擎的 `station_type` ↔ 中文：SR＝由顺转逆、SD＝由逆转顺
STATION_CN = {"SR": "转逆", "SD": "转顺"}


def stations(start_year: int, end_year: int, *, planets: list[str] | None = None) -> dict:
    """区间内的**留**（顺逆转换点）与**逆行区间**（引擎 `RetrogradeStationFactory`）。

    为什么要有它：`references/03` §4.3 说「本 skill 的流年产物没有顺逆标记，所以『三次成相』
    只能写中性措辞」——这一段就是把顺逆信息补上：**留的日期与度数**＋**每颗星的逆行区间**，
    于是能把流年相位表里的成相时刻对到「是顺行那次还是逆行那次」。

    口径（写死，改这里要同步 references/03 §4.3）：

    - **留**（station）＝视运动几乎静止的那一刻；**SR**＝由顺转逆、**SD**＝由逆转顺。
    - **逆行区间**＝该行星从 SR 到对应 SD 的一段（引擎配对给出）；区间端点可能被查询区间
      **截断**（`start_clipped` / `end_clipped`），截断的端点**不是**真正的留。
    - 时间由引擎按 **UTC** 给出，本函数原样返回 `iso_utc`；**当地时刻由渲染层按盘主的时区转**，
      口径声明里必须写明是哪个时区。
    """
    from kerykeion.retrograde_stations import RetrogradeStationFactory

    name = f"{int(start_year):04d}-01-01"
    end = f"{int(end_year):04d}-12-31"
    st = RetrogradeStationFactory.from_iso_range(name, end, planets=planets)
    pe = RetrogradeStationFactory.retrograde_periods_from_iso_range(name, end, planets=planets)
    rows = []
    for s in st.model_dump()["stations"]:
        rows.append({
            "planet": str(s["planet"]), "planet_cn": cn(str(s["planet"])),
            "type": str(s["station_type"]),
            "type_cn": STATION_CN.get(str(s["station_type"]), str(s["station_type"])),
            "iso_utc": str(s["iso_utc"]),
            "sign_cn": SIGN_CN.get(str(s["sign"]), str(s["sign"])),
            "degree": round(float(s["degree"]), 4),
            "lon": round(float(s["ecliptic_longitude"]), 4),
        })
    rows.sort(key=lambda r: r["iso_utc"])
    periods = []
    for p in pe.model_dump()["periods"]:
        periods.append({
            "planet": str(p["planet"]), "planet_cn": cn(str(p["planet"])),
            "start_utc": str(p["start"]), "end_utc": str(p["end"]),
            "days": round(float(p["end_jd"]) - float(p["start_jd"]), 2),
            "start_clipped": bool(p.get("start_clipped")),
            "end_clipped": bool(p.get("end_clipped")),
        })
    periods.sort(key=lambda r: (r["start_utc"], r["planet"]))
    return {
        "range": {"start_year": int(start_year), "end_year": int(end_year)},
        "stations": rows,
        "periods": periods,
        "engine": "kerykeion.retrograde_stations.RetrogradeStationFactory",
        "note": "SR＝由顺转逆、SD＝由逆转顺；区间端点被截断时那不是真正的留",
    }


def in_retrograde(planet_cn: str, when_utc: str, periods: list[dict]) -> bool:
    """某个时刻某颗星是否在**逆行区间**内（用 `stations()` 的 `periods` 判）。

    用于把流年相位表的成相时刻标成「顺行那次 / 逆行那次」——这正是 `references/03` §4.3
    要求「报告没有顺逆信息时只能写中性措辞」的那块信息。
    """
    for p in periods:
        if p["planet_cn"] == planet_cn and p["start_utc"] <= when_utc <= p["end_utc"]:
            return True
    return False


def timing_nodes(subject, start_year: int, end_year: int, *, sa_orb: float = 1.0,
                 include_primary_directions: bool = True) -> dict:
    """汇总一个年份区间的应期节点（报告与解读都从这里取）。

    - 主星限：每年一行（年主星）
    - 法达：区间内出现的主/子周期切换点
    - 太阳弧：每年 1 月 1 日的方向接触（同一对点只留 orb 最小的一次）
    - 主限：区间内「出生后第 N 年」的方向（rate_key 会一并带出，口径不隐藏）
    """
    birth_year = _birth_year(subject)
    pro = []
    # v1.6.0（F-18d）：**区间尾部要覆盖到年底**。v1.5.0 只按 `range(start_year, end_year+1)`
    # 取「该年 6 月所在的主星限」，于是 2028-10-01→2028-12-31 那一段**没有主星限行**
    # （2028 年 10 月起才轮到的那一年被漏掉）。这里多算一年，只留下在区间内开始的。
    for y in range(start_year, end_year + 2):
        p = profection(subject, f"{y}-06-01")
        if int(p["year_start"][:4]) > end_year:
            continue
        # v1.8.0（首轮独立审查 S2）：**宫头口径差异必须带出来**——v1.7.0 只重建 6 个键，
        # 把 `cusp_differs` / `engine_cusp_sign*` 丢了，于是 `render_classical` 里
        # `if p.get("cusp_differs")` 永不触发，而 05 与附论都承诺「劫夺盘会披露差异」。
        pro.append({k: p[k] for k in ("age", "house", "sign_cn", "lord_cn",
                                      "year_start", "year_end", "month_lord",
                                      "cusp_differs", "engine_cusp_sign",
                                      "engine_cusp_sign_cn", "engine_cusp_lord_cn")
                    if k in p})
    fd = []
    seen_fd = set()
    for y in range(start_year, end_year + 1):
        f = firdaria(subject, f"{y}-06-01")
        key = (f.get("major_lord"), f.get("sub_lord"))
        if key not in seen_fd:
            seen_fd.add(key)
            fd.append({"year": y, **{k: f[k] for k in f if k not in ("target",)}})
    sa = {}
    for y in range(start_year, end_year + 1):
        for c in solar_arc(subject, y, orb=sa_orb)["contacts"]:
            key = (c["directed"], c["natal"], c["aspect"])
            if key not in sa or c["orb"] < sa[key]["orb"]:
                sa[key] = {**c, "year": y}
    arcs = {y: solar_arc(subject, y, orb=sa_orb)["arc"] for y in range(start_year, end_year + 1)}
    out = {
        "start_year": start_year, "end_year": end_year,
        "birth_year": birth_year,
        "profection": pro,
        "firdaria": fd,
        "solar_arc": sorted(sa.values(), key=lambda x: (x["year"], x["orb"])),
        "solar_arc_by_year": arcs,
    }
    if include_primary_directions:
        # 上面按「出生后第 N 年」±1 年放宽，是为了不漏掉**跨年起点**的方向
        # （2028 年 10 月起才轮到的那一年，只按 N 落在 [start-birth, end-birth] 会漏）。
        # v1.8.6（回归子代理实测）：放宽会让个别方向的**日历日期**落到区间外——
        # 实测 2026–2028 的报告里混进一条 2029-01-30，而 05 却写着「区间内 N 条」。
        # 这里落盘前按日历日期收口，保证那句话是真的。
        _lo, _hi = f"{start_year}-01-01", f"{end_year}-12-31"
        out["primary_directions"] = [
            r for r in primary_directions(
                subject,
                start_year=max(0, start_year - birth_year - 1),
                end_year=end_year - birth_year + 1)
            if _lo <= r["date"] <= _hi]
    return out
