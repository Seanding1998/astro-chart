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

from conftest import CHART_CMDS, SKILL_ROOT, diff_lines, run, strip_chiron_lines

BASE = SKILL_ROOT / "tests" / "baseline"


def _chart(name: str, outdir: Path) -> dict:
    return run(["scripts/chart.py"] + CHART_CMDS[name] +
               ["--outdir", str(outdir)])


def _forecast(name: str, y0: int, y1: int, outdir: Path) -> dict:
    return run(["scripts/forecast.py"] + CHART_CMDS[name] +
               ["--start-year", str(y0), "--end-year", str(y1),
                "--outdir", str(outdir)])


@pytest.mark.slow
@pytest.mark.parametrize("name", ["本人", "叶", "张"])
def test_chart_report_unchanged_outside_chiron(name, tmp_path):
    out = tmp_path / name
    r = _chart(name, out)
    assert r.returncode == 0, r.stderr[-2000:]

    got = (out / f"{name}_report.txt").read_text(encoding="utf-8")
    want = (BASE / "charts" / name / f"{name}_report.txt").read_text(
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
    """凯龙确实换了源：与 se1 实测值一致，且落宫未变。"""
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
        want = json.loads((BASE / "charts" / name / f"{name}_params.json")
                          .read_text(encoding="utf-8"))["params"]["planets"]
        delta_arcmin = (got["chiron"]["absolute_degree"]
                        - want["chiron"]["absolute_degree"]) * 60
        assert abs(delta_arcmin - deltas[name]) < 0.05, (name, delta_arcmin)
        assert got["chiron"]["house"] == want["chiron"]["house"], name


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
    got = (out / "完整报告.txt").read_text(encoding="utf-8")
    want = (BASE / "forecast" / f"{name}_2026_2028" / "完整报告.txt").read_text(
        encoding="utf-8")
    d = diff_lines(strip_chiron_lines(want), strip_chiron_lines(got))
    assert not d, "非凯龙行发生了变化：\n" + "\n".join(d[:30])
