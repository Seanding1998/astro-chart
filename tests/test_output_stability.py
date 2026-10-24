"""D8 输出中立性：除凯龙外，产物必须与「凯龙换源之前」的基线逐字节一致。

基线（tests/baseline/）固定的是 B3 之前的状态，而当前代码把凯龙换成了
se1 星历。所以正确的判据不是「产物不变」，而是：

  - 报告里的**非凯龙行**逐字节不变
  - `_params.json` 里除 `planets.chiron` 外逐字段不变
  - 流年事件的**非凯龙条目**逐条不变（条数与误差都要一样）

这样既守住了中立性，又允许凯龙差异存在且必须只用「换源」解释。
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from conftest import (CHART_CMDS, SKILL_ROOT, count_chiron_lines, diff_lines,
                      run, strip_chiron_lines)

BASE = SKILL_ROOT / "tests" / "baseline"

# 基线与当前代码下「含凯龙的行」数量（实测）。容差 ±5：凯龙事件时刻挪动可能让某个月
# 多一条/少一条，但不该出现数量级变化。
# v1.15.0：流年产物新增【留与逆行段（行运）】，每张盘多 1 行含凯龙（凯龙的留）。
# v1.18.0：流年产物新增【三限（tertiary progression）】，张那张盘再多 1 行含凯龙
#（三限→本命相位里命中了本命凯龙），本命盘产物不受影响。
# v1.28：取消第二份主题叙事，张盘少了五行重复的太阳弧凯龙引用；事件数据不变。
CHIRON_LINES = {"本人": 77, "叶": 77, "张": 77}
CHART_CHIRON_LINES = {"本人": 8, "叶": 5, "张": 8}
FROZEN = SKILL_ROOT / "tests" / "frozen"


def _cached(kind: str, name: str, outdir: Path, extra: dict, argv: list[str]):
    """排盘/流年只算一次：走 conftest 的产物缓存（命中时连 stdout/rc 一起重放）。"""
    from conftest import cached_run

    return cached_run(kind, argv, outdir, {"name": name, **extra})


def _chart(name: str, outdir: Path):
    return _cached("chart", name, outdir, {"cmds": CHART_CMDS[name]},
                   ["scripts/chart.py"] + CHART_CMDS[name] +
                   ["--outdir", str(outdir)])


def _forecast(name: str, y0: int, y1: int, outdir: Path):
    return _cached("forecast", name, outdir, {"y0": y0, "y1": y1},
                   ["scripts/forecast.py"] + CHART_CMDS[name] +
                   ["--start-year", str(y0), "--end-year", str(y1),
                    "--outdir", str(outdir)])


@pytest.mark.slow
@pytest.mark.parametrize("name", ["本人", "叶", "张"])
def test_chart_report_unchanged_outside_chiron(name, tmp_path):
    out = tmp_path / name
    r = _chart(name, out)
    assert r.returncode == 0, r.stderr[-2000:]

    got = (out / f"{name}_report.md").read_text(encoding="utf-8")
    want = (BASE / "charts" / name / f"{name}_report.md").read_text(
        encoding="utf-8")
    d = diff_lines(strip_chiron_lines(want), strip_chiron_lines(got))
    assert not d, "非凯龙行发生了变化：\n" + "\n".join(d[:30])


@pytest.mark.slow
@pytest.mark.parametrize("name", ["本人", "叶", "张"])
def test_chart_params_unchanged_outside_chiron(name, tmp_path):
    out = tmp_path / name
    assert _chart(name, out).returncode == 0

    got = json.loads((out / f"{name}_params.json").read_text(encoding="utf-8"))
    want = json.loads((BASE / "charts" / name / f"{name}_params.json")
                      .read_text(encoding="utf-8"))

    # 顶层键一致（降级时才多 degraded，这里不应有）
    assert set(got) == set(want), (set(got), set(want))
    assert "degraded" not in got

    for pf in ("birth", "config", "angles", "diurnal"):
        assert got["params"][pf] == want["params"][pf], pf

    assert set(got["params"]["houses"]) == set(want["params"]["houses"])
    for h in got["params"]["houses"]:
        assert got["params"]["houses"][h] == want["params"]["houses"][h], h

    # 行星：只有凯龙允许不同
    gp, wp = got["params"]["planets"], want["params"]["planets"]
    assert set(gp) == set(wp)
    for k in wp:
        if k == "chiron":
            continue
        assert gp[k] == wp[k], f"planets.{k} 变了"


@pytest.mark.slow
def test_chiron_moved_to_ephemeris_grade(tmp_path):
    """凯龙确实换了源：与 se1 实测值一致，且落宫未变。

    ⚠ v1.2.0 起基准是 `tests/frozen/v1.1.0_*_params.keplerian.json`（se1 **之前**的产物），
    不再用 `tests/baseline/`——基线已随 v1.2.0 重录为 se1 产物，拿它比会得到 0 漂移。
    """
    import sys
    sys.path.insert(0, str(SKILL_ROOT / "scripts"))
    from lib import ephemeris as em

    ok, msg = em.verify_ephemeris()
    assert ok, msg

    deltas = {"本人": -0.81, "叶": 3.59, "张": -0.56}   # 角分（实测）
    for name in ("本人", "叶", "张"):
        out = tmp_path / name
        assert _chart(name, out).returncode == 0
        got = json.loads((out / f"{name}_params.json")
                         .read_text(encoding="utf-8"))["params"]["planets"]
        legacy = json.loads((FROZEN / f"v1.1.0_{name}_params.keplerian.json")
                            .read_text(encoding="utf-8"))["params"]["planets"]
        delta_arcmin = (got["chiron"]["absolute_degree"]
                        - legacy["chiron"]["absolute_degree"]) * 60
        assert abs(delta_arcmin - deltas[name]) < 0.05, (name, delta_arcmin)
        assert got["chiron"]["house"] == legacy["chiron"]["house"], name


@pytest.mark.slow
@pytest.mark.parametrize("name", ["本人", "叶", "张"])
def test_forecast_non_chiron_events_unchanged(name, tmp_path):
    out = tmp_path / name
    r = _forecast(name, 2026, 2028, out)
    assert r.returncode == 0, r.stderr[-2000:]

    def rows(p):
        return [(x["北京时间"], x["流年星"], x["相位"], x["本命点"],
                 x["残余误差"])
                for x in csv.DictReader(p.open(encoding="utf-8-sig"))]

    got = [r for r in rows(out / "流年相位.csv") if "凯龙星" not in (r[1], r[3])]
    want = [r for r in rows(BASE / "forecast" / f"{name}_2026_2028"
                            / "流年相位.csv") if "凯龙星" not in (r[1], r[3])]
    assert len(got) == len(want)
    assert sorted(got) == sorted(want)


@pytest.mark.slow
@pytest.mark.parametrize("name", ["本人", "叶", "张"])
def test_forecast_report_unchanged_outside_chiron(name, tmp_path):
    out = tmp_path / name
    assert _forecast(name, 2026, 2028, out).returncode == 0
    got = (out / "完整报告.md").read_text(encoding="utf-8")
    want = (BASE / "forecast" / f"{name}_2026_2028" / "完整报告.md").read_text(
        encoding="utf-8")
    d = diff_lines(strip_chiron_lines(want), strip_chiron_lines(got))
    assert not d, "非凯龙行发生了变化：\n" + "\n".join(d[:30])


# ─────────────────── 豁免清单本身要有界（不许靠整行剔除藏回归） ───────────────────

def test_count_lines_are_not_exempt():
    """「本月另有 N 条日月水金细碎相位」与凯龙无关，不许被顺手剔除。

    实测：那 108 行在三盘上逐字一致，却因为一个想当然的理由被排除在中立性保护之外。
    """
    text = "（本月另有 29 条日月水金细碎相位，见 CSV）\n  凯龙 合 太阳 误差 0.10°\n"
    kept = strip_chiron_lines(text)
    assert any("本月另有" in line for line in kept), "计数行又被顺手豁免了"
    assert all("凯龙" not in line for line in kept)


@pytest.mark.slow
@pytest.mark.parametrize("name", ["本人", "叶", "张"])
def test_chiron_exemption_is_bounded(name, tmp_path):
    """凯龙行是豁免项，但豁免必须**有界**：行数不许自由漂移。

    以前所有含凯龙的行被无条件剔除，于是「凯龙事件暴增/时间错乱/重复输出」这类回归
    在那两条中立性用例里完全看不见。这里给出上界。
    """
    out = tmp_path / name
    assert _forecast(name, 2026, 2028, out).returncode == 0
    got = (out / "完整报告.md").read_text(encoding="utf-8")
    want = (BASE / "forecast" / f"{name}_2026_2028" / "完整报告.md").read_text(
        encoding="utf-8")

    wc = count_chiron_lines(want)
    assert wc == CHIRON_LINES[name], f"基线里的凯龙行数变了：{wc} != {CHIRON_LINES[name]}"
    gc = count_chiron_lines(got)
    assert abs(gc - wc) <= 5, f"{name}: 凯龙行数 {gc} 与基线 {wc} 差得太远（>5）"


@pytest.mark.slow
@pytest.mark.parametrize("name", ["本人", "叶", "张"])
def test_chart_chiron_exemption_is_bounded(name, tmp_path):
    out = tmp_path / name
    assert _chart(name, out).returncode == 0
    got = (out / f"{name}_report.md").read_text(encoding="utf-8")
    want = (BASE / "charts" / name / f"{name}_report.md").read_text(encoding="utf-8")
    wc = count_chiron_lines(want)
    assert wc == CHART_CHIRON_LINES[name], f"基线凯龙行数变了：{wc}"
    assert abs(count_chiron_lines(got) - wc) <= 2
