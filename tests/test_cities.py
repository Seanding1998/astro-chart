"""城市 → 经纬度/时区 的验收测试（v1.4.0）。

用户 2026-10-03 的要求：「应该通过用户输入城市取经纬度拿到时区信息啊，如果没有可以反问用户
是否直接使用北京时间，并提醒时差的影响」。这条链路必须可核对：
查表命中、后缀剥离、别名、查不到时的**反问文案**、北京时间假设的**留痕**、以及地方时差提醒。
"""
import json
from pathlib import Path

import pytest

from conftest import CHART_CMDS, run

from lib import cities

DATA = Path(cities.__file__).with_name("city_data.tsv")


# ── 数据本身 ────────────────────────────────────────────────
def test_data_file_has_provenance_and_volume():
    head = DATA.read_text(encoding="utf-8")[:600]
    assert "GeoNames" in head and "CC BY 4.0" in head
    rows = [l for l in DATA.read_text(encoding="utf-8").splitlines() if l and not l.startswith("#")]
    assert len(rows) >= 3000, len(rows)          # 太小说明生成规则被改坏了
    assert all(len(r.split("\t")) >= 9 for r in rows[:200])


# ── 查表 ────────────────────────────────────────────────────
@pytest.mark.parametrize("name,lat,lng,tz", [
    ("北京", 39.9, 116.4, "Asia/Shanghai"),
    ("上海", 31.2, 121.5, "Asia/Shanghai"),
    ("台北", 25.05, 121.5, "Asia/Taipei"),
    ("香港", 22.28, 114.17, "Asia/Hong_Kong"),
    ("东京", 35.69, 139.69, "Asia/Tokyo"),
    ("乌鲁木齐", 43.8, 87.6, "Asia/Urumqi"),     # 新疆在 IANA 里是独立时区
])
def test_lookup_common_cities(name, lat, lng, tz):
    c = cities.lookup(name)
    assert c is not None, name
    assert abs(c.lat - lat) < 0.3 and abs(c.lng - lng) < 0.3, (name, c)
    assert c.tz == tz


def test_admin_suffix_is_stripped():
    """「彭泽」「彭泽县」「北京市」都要命中同一条（GeoNames 主名可能是别的写法）。"""
    assert cities.lookup("彭泽") is not None
    assert cities.lookup("彭泽县") == cities.lookup("彭泽")
    assert cities.lookup("北京市") == cities.lookup("北京")
    assert cities.lookup("乌鲁木齐市") == cities.lookup("乌鲁木齐")


def test_lookup_is_case_insensitive_and_ascii():
    c = cities.lookup("Beijing")
    assert c is not None and c.tz == "Asia/Shanghai"
    assert cities.lookup("  new york city ") is not None


def test_unknown_city_suggests_something():
    assert cities.lookup("瓦坎达") is None
    assert isinstance(cities.suggest("瓦坎达"), list)


# ── resolve：反问 / 假设 / 覆盖 ──────────────────────────────
def test_unknown_city_raises_needinput_with_question_text():
    """查不到城市时，抛出的文案必须**问到点上**：要经纬度、或问是否用北京时间，并说明影响。"""
    with pytest.raises(cities.NeedInput) as ei:
        cities.resolve(city="瓦坎达")
    msg = str(ei.value)
    assert "经纬度" in msg and "北京时间" in msg and "--assume-beijing-time" in msg
    assert "偏移" in msg or "偏差" in msg


def test_nothing_given_raises_needinput():
    with pytest.raises(cities.NeedInput):
        cities.resolve()


def test_city_only_resolves_lat_lng_tz():
    r = cities.resolve(city="彭泽")
    assert (r.lat, r.lng, r.tz) and r.source == "city_table"
    assert any("城市表" in n for n in r.notes)
    assert any("标准经线" in n for n in r.notes)      # 时差提醒


def test_assume_beijing_sets_tz_and_marks_assumption():
    """用户确认「就用北京时间」时：时区=Asia/Shanghai，且必须留下假设痕迹与经度差。"""
    r = cities.resolve(city="乌鲁木齐", assume_beijing=True)
    assert r.tz == cities.BEIJING_TZ
    assert r.source == "assumed_beijing"
    assert any("假定" in n for n in r.notes)
    # 87.6°E vs 120°E → 慢约 130 分钟
    lmt = [n for n in r.notes if "标准经线" in n][0]
    assert "慢" in lmt and "130" in lmt


def test_explicit_tz_beats_city_table_with_warning():
    r = cities.resolve(city="东京", tz="Asia/Shanghai")
    assert r.tz == "Asia/Shanghai"                    # 显式优先
    assert any("不一致" in n for n in r.notes)         # 但要警告


def test_explicit_latlng_wins_over_city():
    r = cities.resolve(city="北京", lat=10.0, lng=20.0, tz="UTC")
    assert (r.lat, r.lng, r.tz) == (10.0, 20.0, "UTC")
    assert r.source == "city_table"                   # 表把缺的补齐，但值是你给的


def test_out_of_range_latlng_raises():
    with pytest.raises(cities.NeedInput):
        cities.resolve(lat=91.0, lng=0.0, tz="UTC")


# ── CLI 端到端 ──────────────────────────────────────────────
def test_chart_with_city_only(tmp_path):
    """只给 --city：脚本自己查表拿经纬度与时区（这正是用户要的用法）。"""
    out = tmp_path / "c"
    r = run(["scripts/chart.py", "--name", "张三", "--date", "1990-01-20",
             "--time", "12:07", "--city", "彭泽", "--outdir", str(out)])
    assert r.returncode == 0, r.stderr[-2000:]
    assert "定位来自城市表" in r.stdout and "标准经线" in r.stdout
    params = json.loads((out / "张三_params.json").read_text(encoding="utf-8"))
    b = params["params"]["birth"]
    assert abs(b["latitude"] - 29.90) < 0.3 and abs(b["longitude"] - 116.56) < 0.3
    assert b["timezone"] == "Asia/Shanghai"


def test_chart_unknown_city_is_input_not_traceback(tmp_path):
    r = run(["scripts/chart.py", "--name", "t", "--date", "1990-01-20", "--time", "12:07",
             "--city", "瓦坎达", "--outdir", str(tmp_path / "x")])
    assert r.returncode == 3, (r.returncode, r.stderr[-400:])
    assert "Traceback" not in (r.stderr or "")
    assert "北京时间" in (r.stderr or "")
    assert not (tmp_path / "x").exists()


def test_chart_without_any_location_is_input(tmp_path):
    r = run(["scripts/chart.py", "--name", "t", "--date", "1990-01-20", "--time", "12:07",
             "--outdir", str(tmp_path / "y")])
    assert r.returncode == 3, (r.returncode, r.stderr[-400:])


def test_explicit_latlng_still_works(tmp_path):
    """老的显式用法不许坏（既有基线就是这种调用）。"""
    out = tmp_path / "z"
    r = run(["scripts/chart.py"] + CHART_CMDS["本人"] + ["--outdir", str(out)])
    assert r.returncode == 0, r.stderr[-2000:]
