---
name: astro-chart
description: 排西方占星盘并生成流年、次限报告。用户提供出生日期、时间、经纬度或城市时使用——包括排本命盘、看流年运势、某年某月的天象、推运、星盘图、行星相位、上升星座、宫位、行运 transit、次限 progression 等。也用于对照星盘做时间规划、复盘过去某段时间、或批量排多个人的盘。凡是涉及占星盘、星盘参数、行星位置计算的请求都该用这个 skill。
---

# 西方占星排盘

排本命盘、逐月流年天象、次限推运，输出中文文本报告 + CSV + SVG 星盘图。
纯本地计算（JPL 星历），不联网、不调 API。

## 环境准备

首次使用要先确认 venv 存在：

```bash
# 检查（注意用 skill 目录下的 venv，不是系统的 python）
ls ~/.agents/skills/astro-chart/venv/Scripts/python.exe   # Windows
ls ~/.agents/skills/astro-chart/venv/bin/python           # macOS / Linux
```

不存在就跑一次安装（约 1 分钟，需要网络）：

```bash
cd ~/.agents/skills/astro-chart && python scripts/setup.py
```

装不上时见 `references/troubleshooting.md`（代理、镜像、Python 版本）。

## 排盘

**必须问清楚的四个输入**：出生日期、出生时间（当地钟表时间）、出生地点、性别（只需知道是男是女，写进报告抬头）。

时间和地点缺一不可。出生时间尤其关键——差 4 分钟上升就移动约 1°，报不准宫位和上升。用户只给到「上午」这种精度时，要说明上升/宫位不可靠，但仍可出行星位置（日月水金火木土天海冥的星座基本不受影响）。

地点要转成经纬度和 IANA 时区。常见城市：

| 城市 | 纬度 | 经度 | 时区 |
|---|---|---|---|
| 北京 | 39.9042 | 116.4074 | Asia/Shanghai |
| 上海 | 31.2304 | 121.4737 | Asia/Shanghai |
| 广州 | 23.1291 | 113.2644 | Asia/Shanghai |
| 深圳 | 22.5431 | 114.0579 | Asia/Shanghai |
| 成都 | 30.5728 | 104.0668 | Asia/Shanghai |
| 杭州 | 30.2741 | 120.1551 | Asia/Shanghai |
| 西安 | 34.3416 | 108.9398 | Asia/Shanghai |
| 武汉 | 30.5928 | 114.3055 | Asia/Shanghai |
| 南京 | 32.0603 | 118.7969 | Asia/Shanghai |
| 重庆 | 29.5630 | 106.5516 | Asia/Shanghai |
| 香港 | 22.3193 | 114.1694 | Asia/Hong_Kong |
| 台北 | 25.0330 | 121.5654 | Asia/Taipei |
| 东京 | 35.6762 | 139.6503 | Asia/Tokyo |
| 纽约 | 40.7128 | -74.0060 | America/New_York |
| 洛杉矶 | 34.0522 | -118.2437 | America/Los_Angeles |
| 伦敦 | 51.5074 | -0.1278 | Europe/London |

不在表里的城市，用已知的同类城市推算，或者问用户要具体经纬度。**不要凭印象猜经纬度**——差 1° 约等于 100 公里，会让宫位错位。

一个县/区的坐标可以从它的地级市近似，误差通常在 0.1° 以内，对宫位影响可忽略。

```bash
cd ~/.agents/skills/astro-chart
PY=venv/Scripts/python.exe          # macOS/Linux 用 venv/bin/python

$PY scripts/forecast.py \
  --name 张三 \
  --date 1990-01-20 --time 12:07 \
  --lat 34.7466 --lng 113.6254 \
  --tz Asia/Shanghai --city 彭泽 --nation CN \
  --gender 男 \
  --start-year 2026 --end-year 2028
```

跑完输出到 `./astro-out/<名字>_<日期>/`：

- `完整报告.txt` — 本命盘 + 逐月天象 + 次限，**先读这个**（约 1000 行）
- `流年相位.csv` / `.json` — 全部精准相位，要精确日期时查这里
- `本命盘.svg` — 星盘图
- `流年相位_日月水金细相位.csv` — 日月水金的短周期相位

耗时约 40 秒（其中三年流年取样约 20 秒）。

### 其它参数

| 参数 | 说明 |
|---|---|
| `--start-year` / `--end-year` | 流年范围，**一次最多 4 年**，再长内存吃不住 |
| `--house-system` | `P`=Placidus（默认，现代主流）。整宫制用 `W`，等分用 `E` |
| `--outdir` | 输出目录，默认 `./astro-out/` |

只看本命盘不要流年时，把 `--start-year` 和 `--end-year` 设成出生年之后的同一年即可（会给出该年天象，本命盘部分照样完整）。

## 只排本命盘

需要单个星盘的结构化数据（JSON/XML）而不是三年报告时，用这个：

```bash
$PY scripts/chart.py --name 张三 --date 1990-01-20 --time 12:07 \
  --lat 34.7466 --lng 113.6254 --tz Asia/Shanghai --city 彭泽 --nation CN
```

产出 `_params.json`（机器可读参数）、`_report.txt`（中文报告）、`_context.xml`（喂 LLM 的事实性 XML，不含解读）、`_natal.svg`。

## 怎么看报告

报告是纯事实数据，不含解读。读的时候注意分层：

- **本命盘**先看四轴（上升 = 外在形象，天顶 = 事业方向）和行星落的宫位。群星聚集的宫位是人生重心。
- **流年主线**是慢行星（木土天海冥）的精准过运，一年只有几条，这些是长期主题。
- **火星过运**是月度触发点，负责把长期主题点着。
- **次限太阳**每年只走约 1°，看它进入本命哪一宫——那是这十几年的大方向。

相位表格里的「误差」是容许度（orb），越小越强。0.0x° 的是极紧密相位，值得重点说。

**逆行会让同一组过运反复成相 2-3 次**（如木星刑土星出现在 3/02 和 3/20），这是正常现象，说明该主题会来回拉扯，不是重复数据。

## 数据可信度

- 引擎 Kerykeion 6.0.2，星历为 JPL DE440s（1850-2150）。
- 已与 Swiss Ephemeris 2.10.03 独立交叉验证：行星最大偏差 0.6 角秒，宫位与四轴完全一致。
- 超出 1850-2150 会直接报错，不会静默降级。

## 报告口径

给用户解读时，把星象和现实分开说：先讲星象事实（「2028 年 4 月冥王星合本命天王星」），再说这在天文上意味着什么，最后如果要给建议，明确标出这是解读而非计算。占星解读没有实证基础，把它当作反思框架而不是预测。用户明确要解读时正常给，但不要说成命定。

## 许可证

Kerykeion 是 AGPL-3.0，本 skill 因此同样以 AGPL-3.0 发布（见 `LICENSE`）。分发给他人时保留 LICENSE 和署名。自己用、开源用都没问题。

## 参考文档

- `references/troubleshooting.md` — 安装报错、代理问题、常见运行时错误
- `references/api-notes.md` — 要改脚本或扩展功能时读，记录 Kerykeion 6.x 的 API 细节和踩过的坑
