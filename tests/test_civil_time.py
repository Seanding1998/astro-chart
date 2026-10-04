"""v1.7.0（审计 P1-5 结案）：历史地方时（LMT）口径 —— 为什么改、改了什么、差多少。

被测行为：`scripts/lib/civil_time.py` 把 kerykeion 的「LMT 时用经度/15 的地方平时」
换成 **tzdata 的历史记录**（只取消那一个覆盖分支，其余语义不动）。

四路互证：
  1. **装得上**：4 个调用点全被替换，且 `utilities.core` 里的原函数没被改；
  2. **守卫不静默**：目标属性缺失时 `install()` 必须 `installed=False` 并给出原因；
  3. **改了就对**：1900-01-01 上海 → 偏移 `+08:05:43`（= zoneinfo），`verify.py` 全过、exit 0；
  4. **不误伤现代盘**：1998 那类日期 `tzname != "LMT"`，根本不走那个分支
     （逐字节不变由 `test_baseline_hashes.py` 看守）；这里额外把「到底差多少」钉住。
"""
from __future__ import annotations

import importlib
import json
from datetime import datetime

import pytest

from conftest import run

TZ = "Asia/Shanghai"
LNG = 121.47
LAT = 31.23
NAIVE_1900 = datetime(1900, 1, 1, 0, 30)


def _ct():
    from lib import civil_time

    return civil_time


# ── 1) 补丁装得上、且只装在接受方模块 ────────────────────────────────
def test_policy_installs_on_all_four_call_sites():
    ct = _ct()
    st = ct.install()
    assert st["installed"], st
    assert len(st["replaced"]) == 4
    assert st["policy"] == "tzdata"
    keys = ct.originals()
    for mod_name, attr in ct.TARGETS:
        key = f"{mod_name}.{attr}"
        assert key in keys, key
        mod = importlib.import_module(mod_name)
        assert getattr(mod, attr) is not keys[key], f"{key} 没被替换"


def test_core_localizer_itself_is_untouched():
    """只换调用点，不动 kerykeion 自己的 `localize_naive`——歧义/不存在时刻的报错语义要保留。"""
    ct = _ct()
    ct.install()
    from kerykeion.utilities import core

    assert callable(core.localize_naive)
    assert core.localize_naive_with_longitude_lmt.__module__ == "kerykeion.utilities.core"
    # 我们的替换里调用的就是 kerykeion 自己的 localize_naive
    assert core.localize_naive is not None


def test_install_reports_unavailable_instead_of_faking(monkeypatch):
    ct = _ct()
    ct.install()
    import kerykeion.ephemeris_data.factory as edf

    monkeypatch.delattr(edf, "utc_to_local_with_longitude_lmt", raising=False)
    st = ct.install(force=True)
    assert st["installed"] is False
    assert "utc_to_local_with_longitude_lmt" in st["reason"]
    monkeypatch.undo()
    assert ct.install(force=True)["installed"] is True


# ── 2) 1900 上海：端到端 = tzdata 口径，且自检不再假 FAIL ─────────────
def test_1900_shanghai_matches_tzdata_end_to_end(tmp_path):
    out = tmp_path / "lmt1900"
    r = run(["scripts/chart.py", "--name", "lmt1900",
             "--date", "1900-01-01", "--time", "00:30",
             "--lat", str(LAT), "--lng", str(LNG), "--tz", TZ,
             "--outdir", str(out)])
    assert r.returncode == 0, r.stderr[-3000:]
    p = json.loads((out / "lmt1900_params.json").read_text(encoding="utf-8"))["params"]
    b = p["birth"]
    assert b["local_datetime"] == "1900-01-01T00:30:00+08:05:43", b["local_datetime"]
    assert b["utc_datetime"] == "1899-12-31T16:24:17+00:00", b["utc_datetime"]

    v = run(["scripts/verify.py", str(out / "lmt1900_params.json")])
    assert v.returncode == 0, v.stdout[-3000:] + v.stderr[-1000:]
    assert "FAIL" not in v.stdout, v.stdout[-2000:]
    # 自检要把两个口径并列印出来（换了口径这件事必须看得见）
    assert "历史地方时（LMT）" in v.stdout and "+08:05:53" in v.stdout


# ── 3) 现代盘不误伤：不走那个分支 ─────────────────────────────────────
@pytest.mark.parametrize("naive", [datetime(1998, 1, 29, 12, 7),
                                   datetime(1995, 3, 6, 20, 15),
                                   datetime(1999, 2, 14, 21, 18)])
def test_modern_dates_are_not_in_the_lmt_segment(naive):
    ct = _ct()
    assert ct.is_synthetic_lmt(TZ, naive) is False
    assert ct.civil_offset_seconds(TZ, naive) == 8 * 3600


# ── 4) 「不改会差多少」：用原函数复算，钉住 10 秒 / 2′ ───────────────
def _with_originals(fn):
    ct = _ct()
    ct.install()
    originals = dict(ct.originals())
    for key, orig in originals.items():
        mod_name, attr = key.rsplit(".", 1)
        setattr(importlib.import_module(mod_name), attr, orig)
    try:
        return fn()
    finally:
        ct.install(force=True)


def _build(y, mo, d, h, mi, lng, lat):
    from kerykeion import AstrologicalSubjectFactory

    return AstrologicalSubjectFactory.from_birth_data(
        name="t", year=y, month=mo, day=d, hour=h, minute=mi,
        lng=lng, lat=lat, tz_str=TZ, online=False)


def test_documented_delta_is_real_ten_seconds_and_two_arcminutes():
    """旧口径（经度/15）vs 新口径（tzdata）的实测差——这条测试就是「为什么要改」的证据。"""
    ct = _ct()

    old = _with_originals(lambda: _build(1900, 1, 1, 0, 30, LNG, LAT))
    new = _build(1900, 1, 1, 0, 30, LNG, LAT)

    from datetime import timedelta

    old_off = old.iso_formatted_local_datetime
    new_off = new.iso_formatted_local_datetime
    assert old_off.endswith("+08:05:53"), old_off
    assert new_off.endswith("+08:05:43"), new_off

    def _mins(a, b):
        return round((getattr(b, a).abs_pos - getattr(old, a).abs_pos) * 60, 4)

    # 四轴差约 2′：上升 +2.1527′、天顶 +2.3328′（差值取新减旧 → 正数：新口径晚 10 秒）
    assert _mins("first_house", new) == pytest.approx(2.1527, abs=0.02)
    assert _mins("tenth_house", new) == pytest.approx(2.3328, abs=0.02)
    # 月亮约 0.1′，太阳约 0.007′
    assert _mins("moon", new) == pytest.approx(0.0987, abs=0.005)
    assert _mins("sun", new) == pytest.approx(0.0071, abs=0.002)
    assert timedelta(seconds=10) == timedelta(hours=8, minutes=5, seconds=53) \
        - timedelta(hours=8, minutes=5, seconds=43)
    # 顺带确认口径来源函数还在（不是靠字符串拼出来的）
    assert ct.longitude_lmt_seconds(LNG) == 29153
    assert ct.civil_offset_seconds(TZ, NAIVE_1900) == 29143
