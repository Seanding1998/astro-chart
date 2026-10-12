# Kerykeion 6.x API 笔记

改脚本或加功能前读这个。网上大量 Kerykeion 教程是 v4/v5 的，**直接照抄会报错**。

## 最大的变化：v6 换掉了 Swiss Ephemeris

v6 起底层是 **Skyfield + JPL DE440s**（经 libephemeris 封装），不再是 Swiss
Ephemeris。类名也变了：

| v4/v5 老写法 | v6 正确写法 |
|---|---|
| `Kerykeion()` | `AstrologicalSubjectFactory.from_birth_data()` |
| `KerykeionChartSVG()` | `ChartDataFactory.create_natal_chart_data()` + `ChartDrawer()` |
| `subject.planets_list` | 无此字段，点位是顶层 key（见下） |

## 数据结构

`subject.model_dump()` 是**平铺**的，不是数组：

```python
d = subject.model_dump()
d["sun"]           # 太阳（dict）
d["first_house"]   # 第一宫宫头
d["julian_day"]    # 儒略日
```

没有 `planets_list` / `houses_list` / `axes_list` 这些字段。点位 key 名：
`sun moon mercury venus mars jupiter saturn uranus neptune pluto ascendant
descendant medium_coeli imum_coeli chiron true_north_lunar_node` …

每个点位内部字段（`KerykeionPointModel`）：

| 字段 | 含义 |
|---|---|
| `position` | 星座内度数（0-30） |
| `abs_pos` | 黄经绝对度数（0-360），**宫位判断用这个** |
| `sign` / `sign_num` | 星座缩写 / 索引（Ari=0） |
| `house` | 宫位名，如 `Eleventh_House` |
| `retrograde` / `speed` / `motion_state` | 逆行状态 / 速度 / 运动状态 |
| `declination` / `ecliptic_latitude` | 赤纬 / 黄纬 |
| `source` / `precision_class` | 数据来源 / 精度等级 |

`precision_class` 实测取值：`ephemeris`（十大行星）、`approximate`（**凯龙**，
因为它不在随包的 `base_core.leb2` 里）、`analytical`（真交点）。想确认凯龙
到底走了哪条源，看这个字段比看 stderr 靠谱。

字段不适用时是 `None`，不会编造值。

## 创建本命盘

```python
AstrologicalSubjectFactory.from_birth_data(
    name="张三",
    year=1998, month=1, day=29, hour=12, minute=7,   # 当地时间
    lng=113.6254, lat=34.7466,
    tz_str="Asia/Shanghai",
    city="Pengze", nation="CN",      # 仅展示用
    online=False,                    # 必须 False，否则会联网查 GeoNames
    zodiac_type="Tropical",          # Sidereal = 印度占星
    houses_system_identifier="P",    # P=Placidus W=整宫 E=等分 K=Koch
    active_points=[...],             # 可选，扩展参与计算的点位
)
```

**关键**：`online=False` 时必须给 `lng`/`lat`/`tz_str`。只给 `city`/`nation`
会触发联网 GeoNames 查询，需要 API key，会直接失败。

`hour`/`minute` 是**当地钟表时间**，时区交给 `tz_str`，夏令时自动处理。

## 其它图表类型

```python
ChartDataFactory.create_natal_chart_data(s)
ChartDataFactory.create_synastry_chart_data(s1, s2)      # 合盘
ChartDataFactory.create_transit_chart_data(natal, transiting)
ChartDataFactory.create_composite_chart_data(s1, s2)
```

返回对象上有 `aspects`（列表）、`element_distribution`、`quality_distribution`、
`stelliums`、`active_aspects`。

`AspectModel` 字段：`aspect`、`aspect_degrees`、`p1_name`、`p2_name`、`orbit`
（误差）、`aspect_movement`（`Applying`/`Separating`）、`p1_abs_pos`、`p2_abs_pos`。

## 画图

```python
drawer = ChartDrawer(natal_data, chart_language="CN")   # 语言参数在这里
drawer.save_svg(output_path="outdir", filename="名称")
```

语言参数在 `ChartDrawer` 上，**不在** `AstrologicalSubjectFactory` 上。支持
`EN FR PT IT CN ES RU TR DE HI`。另有 `style="modern"|"classic"`、
`theme="classic"|"dark"|"black-and-white"`。

## 流年（transits）

两步走，先造取样点再检测事件：

```python
eph = EphemerisDataFactory(
    start_datetime=datetime(2026, 1, 1),
    end_datetime=datetime(2028, 12, 31),
    step_type="days", step=1,          # 必须 ≤1 天，见下
    lat=..., lng=..., tz_str=...,
    active_points=POINTS,              # 要和下面的 TTRF 一致
    max_days=1200,                     # 默认 730，超过两年必报错
)
points = eph.get_ephemeris_data_as_astrological_subjects()

f = TransitsTimeRangeFactory(natal, points, active_points=POINTS)
events = f.get_transit_events(refine_exact_moments=True).events
```

`TransitEventModel` 字段：`p1_name`（流年星）、`p2_name`（本命点）、`aspect`、
`applying_start`、`exact_moment`、`separating_end`、`min_orb`、`orb_rate`。

### 四个必须注意的点

1. **`step` 必须 ≤1 天**。月亮每天走 13°，步长超过半天它的相位会被整段跳过，
   而且只在 stderr 给个 `WARNING:root` 提示，极易漏看。

2. **`active_points` 两边要一致**。`EphemerisDataFactory` 和
   `TransitsTimeRangeFactory` 传同一份。不一致时只是 stderr 警告，结果是静默
   少一大块。

3. **必须 `refine_exact_moments=True`**。不开的话 `exact_moment` 落在取样网格
   上（总是 16:00:00），不是真实成相时刻。

   **但它有个必须知道的实现细节**：细化不是在你传入的采样序列上做插值，而是
   在探测点**重新调星历另算**（`transits/factory.py:_refine_exact_moment`，
   用 `ephe.calc_ut`）。后果有两个：
   - 你改采样序列里的某个黄经，只能改变「哪一天被选中当候选」，改不了最终
     `min_orb` / `exact_moment`。实测把 2026-2028 整段日采样的凯龙换成 se1 值，
     事件数 1043→1043、凯龙事件 117→117，只有 1 条时刻动了 5 秒。
   - 想让某个天体真的换数据源，必须连 C 库那一侧一起换，或者根本不用它来
     检测该天体的事件。

   还有一处：**区间最后一个采样点不外推**（源码注释写明是为了不伪造出区间外
   的时刻）。所以成相恰好落在区间端点那天时，时刻会僵在那天 00:00、误差不收敛。
   解法是分块时每块多探一天，再按报告时区筛掉探出去的那天（见
   `lib/ephemeris.py:sample_daily`）。

4. **必须过滤掉升/降/天顶/天底作为流年星的事件**。它们一天扫过全盘，对每个
   本命点都成相，全是噪声。同时 `min_orb` 要卡紧（`< 0.05`）才能筛掉
   「在区间边界上擦过但没真正成相」的伪事件。

`get_transit_moments()` 是另一条路——返回每个时刻各流年星落的**本命宫位**，
适合做「木星几月进我第几宫」这类查询。

## 次限推运（secondary progressions）

```python
from kerykeion import SecondaryProgressionFactory
res = SecondaryProgressionFactory.compute_full(natal, target_year=2026)
res.progressed_subject                      # 次限盘（当 AstrologicalSubject 用）
res.progressed_to_natal_aspects             # 次限与原盘的相位
```

**字段名和流年那套不通用**：`ProgressedToNatalAspectModel` 用
`progressed_point` / `natal_point` / `orb`，不是 `p1_name` / `p2_name` / `min_orb`。

`compute()` 只返回次限盘主体（更轻），`compute_full()` 额外给相位列表。

### 次限的四个坑（v1.1.0 实测，别再踩）

1. **次限相位的容许度是引擎默认 `aspect_orb=3.0`**，与 `lib/contexts.py` 那套 8°/6°
   **无关**（那是本命/流年/合盘的口径）。`forecast.py` 调 `compute_full()` 时没传
   `aspect_orb`，所以报告里「误差 3° 内」这句话是引擎给的上限，不是我们设的。
   次限文献主流用 1–1.5° → 解读时必须**重新筛选**，不能把报告里的次限相位全当真。
   旁证：`次限冥王星合本命冥王星` 在 2026/2027/2028 三年里恒为 0.21°（外行星次限几乎不动）。
2. **次限相位白名单是 `PTOLEMAIC_ASPECTS`（0/60/90/120/180 五种）**，不会输出
   半六合 30° / 梅花 150°——那两种是本命与合盘口径（`contexts.MINOR`）。
3. **每年只给一个切片**：`compute_full(natal, target_year=Y)` 是按该年 1 月 1 日 00:00 UTC
   推一个点，一年内没有采样。所以「次限月亮换座」（窗口约 2 个月）这类判读**看不出来**，
   措辞必须声明是年初快照。
4. **只输出次限 → 本命单向相位**，没有次限↔次限相位、没有次限月相、没有换座/停滞事件。
   报告里的「◆ 月相」是**流年**逐月月相（`LunationFinderFactory`），不要当次限月相引用。

**P-ASC / P-MC 的算法没能确认**：实测 2026→2028 分别约 0.65°/年 与 0.69°/年
（用本机 swisseph 按 progressed JD + 出生地 Placidus 独立复算，逐条吻合）；
而 kerykeion 自己的类文档称「Q2 / daily houses，MC≈360°/年」，与实测**矛盾**。
所以：只引用星座/宫位/度数**事实**，不要写算法名，也不要据它定时。

## 月相与换座

```python
LunationFinderFactory.from_iso_range("2026-01-01", "2028-12-31").lunations
# 每条: phase (new/full/first_quarter/last_quarter), iso_utc, sun, moon

SignIngressFactory.from_iso_range("2026-01-01", "2028-12-31").ingresses
# 每条: planet, iso_utc, sign, from_sign, retrograde, ecliptic_longitude
```

换座事件在逆行期间会重复出现（同一颗星来回跨同一条边界），这是正常的。

## 日月食

```python
from kerykeion import EclipseFactory
res = EclipseFactory.search_global(start_year=2026, count=40)
res.solar_eclipses    # SolarEclipseModel
res.lunar_eclipses    # LunarEclipseModel
```

字段是 `datestamp`（ISO 字符串）、`ecliptic_longitude`、`sign`、`degree`、
`type`（total/annular/partial/penumbral）。**没有统一的 `.eclipses` 属性**，
要分别取 `solar_eclipses` / `lunar_eclipses`。

## 其它现成能力

v6 里还有一批未用到的工厂，需要时直接用（都在顶层 `kerykeion` 命名空间）：

- `AstroCartographyFactory` — 星图地理（ACG 线）
- `SolarArcFactory` — 太阳弧推运
- `PrimaryDirectionsFactory` — 主限推运
- `Profection 工厂`（`ProfectionsFactory`）— 小限年
- `FirdariaFactory` — 法达运程（中世纪）
- `ZodiacalReleasingFactory` — 黄道释放
- `PlanetaryReturnsFactory` — 行星回归盘（太阳返照/月亮返照）
- `MidpointFactory` / `DominantsFactory` / `RelationshipScoreFactory` — 中点、
  主导行星、合盘评分
- `VoidOfCourseMoonFactory` — 月亮空亡
- `FixedStarDiscoveryFactory` — 恒星合轴

## 校验方法

改动数值相关代码后，用瑞士星历表（pyswisseph）交叉验证：

```python
import swisseph as swe
JD = swe.julday(1998, 1, 29, 4 + 7/60)              # UT
pos = swe.calc_ut(JD, swe.SUN, swe.FLG_SWIEPH)[0][0]
cusps, ascmc = swe.houses(JD, lat, lng, b"P")        # 注意 cusps 从下标 0 开始
```

已实测：一张参照盘（出生资料见 `tests/conftest.py::CHART_CMDS`），两套引擎**主行星与宫头**最大偏差
**0.0065 角分**（宫位与四轴 0 角分）。

**凯龙是例外，必须单独换源**：libephemeris 随包只有 `base_core.leb2`，没有
body 15，凯龙会退化成 Keplerian 多历元近似。实测与 `seas_18.se1` 差
**0.56–3.59 角分**（三盘），是主行星偏差的约 550 倍。所以 `lib/ephemeris.py`
里主行星/宫位仍走 Kerykeion，只有凯龙用 `swe.calc_ut(jd, swe.CHIRON)` 取。

顺带记一条走过弯路的路子：**`libephemeris.set_calc_mode("skyfield")` 解决不了
这个问题**。实测它会触发下载 114 MB 的 `de440.bsp`，下完凯龙才动 2.3e-8°——
因为凯龙本来就不在 JPL DE 里，换 JPL 内核没用。

**一个易错点**：Kerykeion 输出的是**视位置**（apparent，含光行差），Skyfield
里对应 `observe(...).apparent()` 而非 `observe(...)`。不加 `.apparent()` 会有
约 20 角秒的固定偏差，很容易误判成算法问题。黄道转换用
`ecliptic_latlon(epoch=t)` 拿到日期黄道，不加 `epoch` 得到的是 J2000 黄道，
又会差约 20 角秒。
