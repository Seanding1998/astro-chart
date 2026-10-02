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

`EphemerisDataFactory` 的 `max_days` 默认 730，排超过两年会报这个。
`forecast.py` 已设成 1200。要排更长区间就调大它，但内存和时间会明显上涨
（每多一年约多 350 个取样点）。**建议分段跑，而不是一次拉十年。**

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
```

这是正常的降级提示（某些小行星/虚点在该日期没有高精度数据，退回近似模型），
**不影响十大行星和宫位**。要过滤掉：

```bash
python forecast.py ... 2>/dev/null
```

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

`forecast.py` 限制最多 4 年（`--end-year - --start-year > 3` 就报错），
因为一年约 350 个取样点、每个点是一整个星盘对象，再长内存会吃紧。
需要看更远就分几次跑，结果各自独立。
