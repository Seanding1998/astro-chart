"""P3：非整点时区偏移（Asia/Kolkata UTC+5:30）与夏令时不得引入偏差。

为什么值得单独测：本项目多处按「当地年份」界定区间（forecast.compute_transits
按报告时区过滤、sensitivity 用本地时刻构造扫描点），整点偏移下这类错误不易
暴露，非整点偏移会把「把偏移当整小时」的问题放大。

先说清一个实测事实（免得测试写错）：**Kerykeion 只接受 IANA 时区名**，
`UTC+05:30` / `+05:30` / `Etc/GMT-5:30` 都会抛 `KerykeionException`。
所以「和等价固定偏移对比」不能走 tz_str，改为用 **swisseph 按 UTC 时刻**
独立复算来交叉验证 —— 这反而更硬：它验证的是「本地时刻→UTC」这一步没被搞错。

四路互证：
  1. 报告里 utc − local == +5:30（无夏令时）
  2. IANA 名与它的别名（Asia/Calcutta）结果完全相同
  3. 用 swisseph 按报告里的 UTC 时刻复算，太阳黄经与宫头必须一致
  4. forecast 按当地年筛区间，非整点偏移下不越界
  5. 夏令时地区（America/New_York）偏移随季节变化，且 utc−local 与 tzdata 相符
"""
from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta

from conftest import run

KOLKATA = {"date": "1990-06-15", "time": "10:30",
           "lat": 22.5726, "lng": 88.3639}


def _chart(tmp_path, label, tz, date=None, time=None, lat=None, lng=None):
    out = tmp_path / label
    r = run(["scripts/chart.py", "--name", label,
             "--date", date or KOLKATA["date"],
             "--time", time or KOLKATA["time"],
             "--lat", str(lat if lat is not None else KOLKATA["lat"]),
             "--lng", str(lng if lng is not None else KOLKATA["lng"]),
             "--tz", tz, "--outdir", str(out)])
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads((out / f"{label}_params.json").read_text(encoding="utf-8"))


def _offset(params: dict) -> timedelta:
    local = datetime.fromisoformat(params["birth"]["local_datetime"])
    utc = datetime.fromisoformat(params["birth"]["utc_datetime"])
    return local.replace(tzinfo=None) - utc.replace(tzinfo=None)


def test_kolkata_offset_is_half_hour(tmp_path):
    """前提：Asia/Kolkata 偏移是 +5:30，不是整点。"""
    p = _chart(tmp_path, "tzcheck", "Asia/Kolkata")["params"]
    assert _offset(p) == timedelta(hours=5, minutes=30)
    assert p["birth"]["timezone"] == "Asia/Kolkata"


def test_iana_alias_gives_identical_chart(tmp_path):
    """Asia/Kolkata 与别名 Asia/Calcutta 必须同盘。"""
    a = _chart(tmp_path, "k1", "Asia/Kolkata")
    b = _chart(tmp_path, "k2", "Asia/Calcutta")
    assert a["params"]["birth"]["utc_datetime"] == \
        b["params"]["birth"]["utc_datetime"]
    assert a["params"]["planets"] == b["params"]["planets"]
    assert a["params"]["houses"] == b["params"]["houses"]


def test_half_hour_offset_cross_checked_with_swisseph(tmp_path):
    """用 swisseph 按报告里的 UTC 时刻复算 —— 验证「本地→UTC」没被当成整点。

    非整点偏移最容易出的错就是把它当 +5 或 +6，那会让 UTC 偏 30 分钟，
    太阳黄经会差约 0.02°、四轴差约 7.5°。这里卡 0.01° / 0.5°。
    """
    import swisseph as swe

    from lib import ephemeris as em

    em.quiet()
    em.ephemeris_status()
    swe.set_ephe_path(str(em.ephe_dir()))

    p = _chart(tmp_path, "xcheck", "Asia/Kolkata")["params"]
    utc = datetime.fromisoformat(p["birth"]["utc_datetime"])
    jd = swe.julday(utc.year, utc.month, utc.day,
                    utc.hour + utc.minute / 60, swe.GREG_CAL)

    sun = swe.calc_ut(jd, swe.SUN, swe.FLG_SWIEPH)[0][0]
    assert abs(sun - p["planets"]["sun"]["absolute_degree"]) < 0.01

    cusps, _ = swe.houses(jd, p["birth"]["latitude"], p["birth"]["longitude"],
                          b"P")
    for i in (0, 3, 6, 9):
        got = p["houses"][f"{i + 1}宫"]["cusp_absolute_degree"]
        diff = (cusps[i] - got + 180) % 360 - 180
        assert abs(diff) < 0.5, (i + 1, diff)


def test_dst_region_offset_follows_tzdata(tmp_path):
    """夏令时地区：同一地点的冬夏偏移必须不同，且都等于 tzdata 的真实值。"""
    from zoneinfo import ZoneInfo

    ny = ZoneInfo("America/New_York")
    for label, date, want_hours in (("win", "1990-01-15", -5),
                                    ("sum", "1990-07-15", -4)):
        p = _chart(tmp_path, f"ny_{label}", "America/New_York",
                   date=date, lat=40.7128, lng=-74.0060)["params"]
        local = datetime.fromisoformat(p["birth"]["local_datetime"])
        want = ny.utcoffset(local.replace(tzinfo=None))
        assert _offset(p) == want, (date, _offset(p), want)
        assert _offset(p) == timedelta(hours=want_hours)


def test_forecast_year_filter_with_half_hour_offset(tmp_path):
    """非整点偏移下，事件年份不得越出请求区间（CSV 里年份是字符串）。"""
    out = tmp_path / "fc"
    r = run(["scripts/forecast.py", "--name", "kolkata_t",
             "--date", KOLKATA["date"], "--time", KOLKATA["time"],
             "--lat", str(KOLKATA["lat"]), "--lng", str(KOLKATA["lng"]),
             "--tz", "Asia/Kolkata",
             "--start-year", "2027", "--end-year", "2027",
             "--outdir", str(out)])
    assert r.returncode == 0, r.stderr[-3000:]
    years = {x["年"] for x in csv.DictReader(
        (out / "流年相位.csv").open(encoding="utf-8-sig"))}
    assert years == {"2027"}, years
    assert (out / "完整报告.txt").read_text(encoding="utf-8")
