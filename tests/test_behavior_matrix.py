"""G2 行为矩阵（v1.6.0 · 目标书 §5 G2：**必须进 tests/**）。

每一格都是「场景 → 期望退出码 + 期望产物」的断言。这张表的价值在于：v1.5.0 那些
「正常用法产出错标或半成品」的缺陷（非 Placidus 假 FAIL、高纬崩在半成品、边界静默丢行星、
坏输入给 1+traceback、`--name` 逃出 outdir、占用串误杀合法名字），全都不是靠读代码发现的，
而是靠把**行为**摊成一张表一格一格跑出来的。
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import SKILL_ROOT

SCRIPTS = SKILL_ROOT / "scripts"
PY = sys.executable
BASE = ["--name", "mx", "--date", "1990-01-20", "--time", "09:20",
        "--lat", "34.7466", "--lng", "113.6254", "--tz", "Asia/Shanghai"]

CHART_LAYERS = ("00-目录.md", "01-本命盘.md", "04-宫主星与接纳互容.md",
                "06-断语与解读.md", "07-独立校验.md", "08-继续深测.md",
                "附论-精度与不确定性.md",
                "chart-data.json", "报告数据.json", "report.html")


def _run(args: list[str], timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run([PY, *args], cwd=SKILL_ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def _files(d: Path) -> list[str]:
    return sorted(p.name for p in d.iterdir() if p.is_file()) if d.is_dir() else []


def _chart(outdir: Path, *extra: str) -> subprocess.CompletedProcess:
    return _run(["scripts/chart.py", *BASE, "--outdir", str(outdir), *extra])


def _assert_full_layers(d: Path) -> None:
    missing = [f for f in CHART_LAYERS if not (d / f).is_file()]
    assert not missing, f"分层产物不齐（这正是 v1.5.0 的「5 文件半成品」问题）: {missing}"
    data = json.loads((d / "chart-data.json").read_text(encoding="utf-8"))
    assert data["layered"]["steps"] == ["01", "04", "06", "07", "08"]


# ── 行 1：默认 Placidus ────────────────────────────────────────────────

def test_row1_default_placidus(tmp_path):
    d = tmp_path / "p"
    r = _chart(d)
    assert r.returncode == 0, r.stderr[-2000:]
    _assert_full_layers(d)


# ── 行 2：13 个宫位制 id 全部 exit 0，且如实记录 ────────────────────────

@pytest.mark.parametrize("hs", ["P", "K", "W", "R", "C", "O", "B", "T", "X", "M", "V", "A", "H"])
def test_row2_all_house_systems_exit_zero(hs, tmp_path):
    d = tmp_path / hs
    r = _chart(d, "--house-system", hs)
    assert r.returncode == 0, f"{hs}: {r.stderr[-1500:]}"
    _assert_full_layers(d)
    p = json.loads((d / "mx_params.json").read_text(encoding="utf-8"))["params"]
    assert p["config"]["house_system_id"] == hs, "params 必须如实记录实际使用的宫位制 id"
    # 07 的自检必须真的按该宫位制复算（否则就是又一次假 FAIL）
    s07 = (d / "07-独立校验.md").read_text(encoding="utf-8")
    assert "两引擎偏差" in s07 and "宫头 max" in s07
    assert "FAIL（未过: 两引擎偏差）" not in s07, f"{hs} 又假 FAIL 了"


# ── 行 3：高纬 —— 禁止半成品 ───────────────────────────────────────────

@pytest.mark.parametrize("lat,lng,tz", [(66.6, -18.0, "Atlantic/Reykjavik"),
                                        (80.0, -18.0, "Atlantic/Reykjavik"),
                                        (-89.0, 0.0, "UTC")])
def test_row3_high_latitude_never_half_product(lat, lng, tz, tmp_path):
    d = tmp_path / f"lat{lat}"
    d.mkdir(parents=True, exist_ok=True)
    r = _run(["scripts/chart.py", "--name", "mx", "--date", "1950-06-21", "--time", "03:00",
              "--lat", str(lat), "--lng", str(lng), "--tz", tz, "--outdir", str(d)])
    assert r.returncode in (0, 1), f"高纬应该是 0 或 1，实际 {r.returncode}"
    if r.returncode == 1:
        # 要么给完整分层产物 + 问题清单，要么给 0 文件；**不许 5 文件半成品**
        n = len(_files(d))
        assert n == 0 or n >= len(CHART_LAYERS), f"半成品目录（{n} 个文件）: {_files(d)}"
        if n:
            _assert_full_layers(d)
            assert "降级" in (d / "07-独立校验.md").read_text(encoding="utf-8")


# ── 行 4：星历边界 → INPUT(3) + 0 文件 ─────────────────────────────────

@pytest.mark.parametrize("date", ["1850-01-01", "1849-12-31", "2150-01-01"])
def test_row4_ephemeris_bounds_are_input_errors(date, tmp_path):
    d = tmp_path / date
    d.mkdir(parents=True, exist_ok=True)
    r = _run(["scripts/chart.py", "--name", "mx", "--date", date, "--time", "12:00",
              "--lat", "30", "--lng", "120", "--tz", "Asia/Shanghai", "--outdir", str(d)])
    assert r.returncode == 3, f"{date} 应为 INPUT(3)，实际 {r.returncode}: {r.stderr[-500:]}"
    assert "Traceback" not in r.stderr, "不许裸 traceback"
    assert _files(d) == [], f"{date} 不该落任何产物: {_files(d)}"


# ── 行 5：坏输入 → INPUT(3) + 无 traceback ─────────────────────────────

def test_row5_bad_inputs_are_input_errors(tmp_path):
    d = tmp_path / "bad"
    d.mkdir(parents=True, exist_ok=True)
    cases = [
        ["--tz", "Foo/Bar"],
        ["--time-sensitive", "30", "--step", "0"],
        ["--name", "a/b"],
    ]
    for extra in cases:
        r = _run(["scripts/chart.py", *BASE, "--outdir", str(d / "sub"), *extra])
        assert r.returncode == 3, f"{extra} 应为 INPUT(3)，实际 {r.returncode}"
        assert "Traceback" not in r.stderr, f"{extra} 冒了 traceback"
    # 坏 JSON 给 synastry
    bad = tmp_path / "bad.json"
    bad.write_text("{ not json", encoding="utf-8")
    r = _run(["scripts/synastry.py", "--a", str(bad), "--b", str(bad),
              "--outdir", str(d / "syn")])
    assert r.returncode == 3, f"坏 JSON 应为 INPUT(3)，实际 {r.returncode}"
    assert "Traceback" not in r.stderr


# ── 行 6：合法名字不许被占位串误杀 ─────────────────────────────────────

@pytest.mark.parametrize("name", ["tainan", "Anand", "Fernando"])
def test_row6_legit_names_are_not_killed_by_placeholder_scan(name, tmp_path):
    d = tmp_path / name
    r = _run(["scripts/chart.py", "--name", name, "--date", "1990-01-20", "--time", "09:20",
              "--lat", "34.7466", "--lng", "113.6254", "--tz", "Asia/Shanghai",
              "--outdir", str(d)])
    assert r.returncode == 0, f"{name} 被占位串黑名单误杀: {r.stderr[-800:]}"
    _assert_full_layers(d)


# ── 行 7：`--name "../escaped"` 不许写出 outdir 之外 ────────────────────

def test_row7_name_cannot_escape_outdir(tmp_path):
    sub = tmp_path / "esc" / "sub"
    sub.mkdir(parents=True, exist_ok=True)
    r = _run(["scripts/chart.py", "--name", "../escaped", "--date", "1990-01-20",
              "--time", "09:20", "--lat", "34.7466", "--lng", "113.6254",
              "--tz", "Asia/Shanghai", "--outdir", str(sub)])
    assert r.returncode == 3, f"应判 INPUT(3)，实际 {r.returncode}"
    outside = list((tmp_path / "esc").glob("escaped*"))
    assert outside == [], f"产物逃出了 --outdir: {outside}"
    assert "Traceback" not in r.stderr


# ── 行 9：降级 + 自检 FAIL → exit 1（产物可落盘但不得交付）─────────────

def test_row9_degraded_with_failed_selfcheck_exits_one(tmp_path):
    """高纬静默换宫位制 = 真实降级路径：产物齐全、`degraded` 三处留痕、进程 exit 1。"""
    d = tmp_path / "degraded"
    r = _run(["scripts/chart.py", "--name", "mx", "--date", "1950-06-21", "--time", "03:00",
              "--lat", "66.6", "--lng", "-18", "--tz", "Atlantic/Reykjavik",
              "--outdir", str(d)])
    assert r.returncode == 1, f"自检 FAIL 必须 exit 1，实际 {r.returncode}"
    _assert_full_layers(d)
    wrapped = json.loads((d / "mx_params.json").read_text(encoding="utf-8"))
    assert wrapped.get("degraded"), "params 必须留痕 degraded"
    assert "数据降级" in (d / "mx_report.md").read_text(encoding="utf-8")
    data = json.loads((d / "chart-data.json").read_text(encoding="utf-8"))
    assert data.get("degraded"), "chart-data.json 也必须留痕（三处同真同假）"


# ── 行 8（慢）：forecast 同参数两次，只有 _provenance.json 不同 ─────────

@pytest.mark.slow
def test_row8_forecast_is_reproducible(tmp_path):
    import hashlib

    def sha(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()

    outs = []
    for i in (1, 2):
        d = tmp_path / f"f{i}"
        r = _run(["scripts/forecast.py", "--name", "mx", "--date", "1956-10-01",
                  "--time", "19:46", "--lat", "24.6573", "--lng", "116.1671",
                  "--tz", "Asia/Shanghai", "--start-year", "2027", "--end-year", "2027",
                  "--outdir", str(d)])
        assert r.returncode == 0, r.stderr[-2000:]
        outs.append(d)
    a, b = outs
    fa, fb = _files(a), _files(b)
    assert fa == fb, "两次运行的产物清单不一致"
    diff = [f for f in fa if sha(a / f) != sha(b / f)]
    assert diff == ["_provenance.json"], (
        f"只有 _provenance.json 可以不同（墙钟），实际不同: {diff}")
