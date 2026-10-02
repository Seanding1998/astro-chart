# 安装与运行问题排查

## 安装

### `python scripts/setup.py` 失败

先看是不是 Python 版本问题。Kerykeion 6.x 要求 **Python 3.12+**：

```bash
python --version
```

低于 3.12 就先装新版本 Python。如果系统上有多个版本，明确指定：

```bash
py -3.12 scripts/setup.py       # Windows
python3.12 scripts/setup.py     # macOS / Linux
```

### pip 装不动 / 卡住 / 连接被重置

国内网络环境下 PyPI 直连经常超时，走镜像：

```bash
cd ~/.agents/skills/astro-chart
python -m venv venv
venv/Scripts/python.exe -m pip install -r requirements.txt \
    -i https://pypi.tuna.tsinghua.edu.cn/simple
```

macOS / Linux 把解释器路径换成 `venv/bin/python`。

其它可用镜像：`https://mirrors.aliyun.com/pypi/simple/`、
`https://pypi.mirrors.ustc.edu.cn/simple/`。

如果机器上有代理（如 Clash 在 7897 端口），代理不稳时反而会拖慢安装，可以先
临时取消环境变量再装：

```bash
unset HTTP_PROXY HTTPS_PROXY http_proxy https_proxy
```

反过来，如果直连完全不通而代理正常，就显式走代理：

```bash
export HTTPS_PROXY=http://127.0.0.1:7897
export HTTP_PROXY=http://127.0.0.1:7897
```

### 装完验证

```bash
venv/Scripts/python.exe -c "
from kerykeion import AstrologicalSubjectFactory
s = AstrologicalSubjectFactory.from_birth_data('T', 1998, 1, 29, 12, 7,
        lng=113.6254, lat=34.7466, tz_str='Asia/Shanghai', online=False)
print(s.sun.sign, round(s.sun.position, 2))
"
```

正常应输出 `Aqu 9.04`。看到别的结果说明装的不是同一套星历。

## 运行时

### `ValueError: Too many days`

`EphemerisDataFactory` 单次最多 1200 天。**现在的 `forecast.py` 会自动按 3 年分块**，
所以正常用法不会看到这个错；`--start-year 2026 --end-year 2040` 也能跑。

如果自己写脚本碰到它，别把 `max_days` 一味调大（内存峰值随单块天数线性上涨，
而且年限再长还会撞墙），照 `lib/ephemeris.py:sample_daily()` 那样分块：

```python
from datetime import datetime, timedelta
# 每块起点固定在块首年 1-1，终点在块末年 12-31 再 +1 天
# （+1 天是必须的：refine_exact_moments 在区间最后一天不外推，
#   成相时刻会僵在 12/31 00:00，比如「木星刑海王星」会停在残余误差 0.0136° 而不是 0）
```

分块后要按 UTC 时刻去重（相邻块重叠一天），并按你报告的时区筛掉探出去的那天。

### `KerykeionException`：日期超出星历范围

默认星历是 JPL DE440s，覆盖 **1850-2150**（上界不含）。超出就报错——这是
有意设计，不会静默换数据源。排历史人物（如古代人物）时才需要装更宽的内核：

```python
import libephemeris
libephemeris.download_leb_for_tier("extended")   # DE441，含公元前
```

### stderr 上的 `libephemeris` WARNING

```
[libephemeris] WARNING: LEB body=15 jd=... unavailable in sealed mode
[libephemeris] WARNING: body=15 jd=... source=Keplerian(...)
```

这是**凯龙**（body 15）没有高精度数据的降级提示。2026-2028 三年一次会打
**6,035 行 / 约 1 MB**，极易把真正的 traceback 淹掉。

脚本默认已经静音了。**要看到它们就加 `--verbose`**，或者自己写脚本时：

```python
import libephemeris, logging
libephemeris.set_log_level(logging.WARNING)   # 或 logging.ERROR / disable_logging()

# 注意：这样写是【无效的】—— libephemeris 自建 logger 并设了 propagate=False
# logging.getLogger("libephemeris").setLevel(logging.CRITICAL)
```

**不要再用 `2>/dev/null`**：它会把脚本自己的崩溃信息一起吞掉（前序会话就是这样
漏看了一次真实崩溃）。只关已知噪声，不要关整个 stderr。

### `TransitsTimeRangeFactory: [...] cannot be detected`

形如：

```
WARNING TransitsTimeRangeFactory: ['Mean_Lilith'] requested in active_points
but absent from the natal chart (it carries 14 points).
```

意思是请求了本命盘里没有的点，**这些点的相位会被静默跳过**——报告会缺内容
但不报错。解决：要么把点从 `TRANSIT_POINTS` 里删掉，要么在创建本命盘时用
`active_points=` 显式加上。

本命盘默认包含 17 个点：太阳、月亮、水金火木土天海冥、四轴（上升/下降/天顶/
天底）、凯龙星、真北交点、真南交点。**不包含**莉莉丝、谷神星、智神星、
Vertex 等。

### 报告里的成相时刻都卡在整点

`get_transit_events()` 默认不开 `refine_exact_moments`，`exact_moment` 会直接
落在取样网格上（总是 16:00:00 这种）。必须显式开启：

```python
factory.get_transit_events(refine_exact_moments=True)
```

### 中文表格对不齐

别用 f-string 的 `:<8` 之类对齐中文——Python 按字符数算宽度，中文是双宽
字符。用脚本里的 `pad()` 函数，它按显示宽度补空格。

### `--end-year` 跨度限制

**已经没有了。** 现在内部按 3 年分块采样，年限不限（`--start-year 2026
--end-year 2040` 也行）。4 年区间跑出来的 2026-2028 段与单独跑 2026-2028
逐条一致，这点有回归测试守着（`tests/test_range.py`）。

## 首检与星历

### `setup.py` 跑完却报「星历缺失」（已修，记录成因）

冷装时出现过：`setup.py` 打印「已下载 seas_18/sepl_18/semo_18」、但紧接着首检
`[!!] 星历文件 缺失`，`exit 1`。

成因：`scripts/setup.py` 必须用**系统 Python** 启动（它要先建 venv），而当时
`lib/ephemeris.py:ephe_dir()` 是用 `sys.prefix` 推导路径的 —— 于是星历被下到了
**系统 Python 的 site-packages**，而真正跑排盘的是 venv，当然找不到。

两个修法都已落地：`ephe_dir()` 现在**始终指向本 skill 的 venv**（与当前解释器无关），
`setup.py` 还会校验 `requirements.txt` 里钉死的版本是否真的对得上（只查「能否 import」
会漏掉版本漂移：冷装实测装成过 kerykeion 6.0.4）。

如果你在旧版本上遇到这个现象，手工修：

```powershell
# 看星历实际落在哪
Get-ChildItem -Recurse -Filter seas_18.se1 C:\Users\<你>\AppData\Local\Programs\Python
# 该在的位置
<skill>\venv\Lib\site-packages\swisseph\ephe\
```

### `pytest` 装不上 / 跑不了

`pytest` 不在 `requirements.txt` 的核心依赖里就没法跑回归。跑一次
`python scripts/setup.py` 即可（它会把 pytest 一并装进 venv）。

### 排盘直接退出码 2

说明首检没过。先看它打出来的原因，再单独跑一次看细节：

```bash
venv/Scripts/python.exe scripts/preflight.py
```

六步：解释器 → 依赖（kerykeion / pyswisseph / sxtwl）→ 星历文件 → 星历功能
（实算一次凯龙）→ 冒烟（算一个已知盘）→ 落盘 `.preflight.json` 凭证。
凭证在 Python 版本、依赖版本或星历文件变化时自动失效重跑。

### 凯龙精度降级

凯龙由瑞士星历表 `seas_18.se1` 计算，落盘在
`venv/Lib/site-packages/swisseph/ephe/`。缺失时的行为：

| 情形 | 行为 |
|---|---|
| 有网 | 首检自动下载（三个文件约 2 MB，实测 2 秒） |
| 无网 + 没加 `--allow-degraded` | **拒绝运行**，退出码 2 |
| 无网 + 加了 `--allow-degraded` | 继续，但报告抬头与 `_params.json` 都写 `degraded` |

缺文件的报错长得像 `SwissEph file 'seas_18.se1' not found in PATH`——因为
pyswisseph 是单个 `.pyd`，没有自带 `ephe/` 目录，必须显式
`swe.set_ephe_path(...)`，它不会自己去找。手动补文件：

```bash
# 源：https://raw.githubusercontent.com/aloistr/swisseph/master/ephe/
# seas_18.se1 223004 B / sepl_18.se1 484061 B / semo_18.se1 1304771 B
# 别用 www.astro.com/ftp/swisseph/ephe/（已 404）
```

补完跑 `scripts/preflight.py` 复验。**不要**写死 sha256 校验官方 se1——
它会随版本更新，写死会把能用的安装判成坏的；用功能校验（实算一次凯龙）。
