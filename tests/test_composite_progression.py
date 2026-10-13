"""时空次限的起点、筛选和按输入产出契约。"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from lib import composite_progression
from lib.engine import NatalChart

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "tests" / "baseline" / "charts"
PA = BASE / "本人" / "本人_params.json"
PB = BASE / "叶" / "叶_params.json"


@pytest.fixture(scope="module")
def result():
    a = NatalChart.from_params(PA).subject
    b = NatalChart.from_params(PB).subject
    return composite_progression.series(a, b, 2027, 2028, name="本人×叶")


def test_davison_is_the_only_progression_basis(result):
    assert result["basis"] == "Davison 真实盘本身"
    assert result["comparison"] == "时空次限 ↔ 时空盘本命"
    assert [x["year"] for x in result["years"]] == [2027, 2028]
    assert result["fact_orb"] == 3.0 and result["tight_orb"] == 1.0
    for item in result["years"]:
        assert item["progressed_datetime"]
        assert item["sun"]["name"] == "Sun"
        assert item["moon"]["name"] == "Moon"
        assert item["fact_aspects"]
        assert all(abs(x["orb"]) <= 1.0 for x in item["tight_aspects"])
        assert len(item["tight_aspects"]) <= len(item["fact_aspects"])


def test_report_prints_comparison_and_orb_policy(result):
    report = "\n".join(composite_progression.render_block(result))
    for mark in ("【时空次限（Davison 的次限）】", "时空次限 ↔ 时空盘本命",
                 "3.0°", "1.0° 紧容许度", "每年一个切片", "2027", "2028"):
        assert mark in report


@pytest.mark.parametrize("years,expected", [([], False), (["--start-year", "2027", "--end-year", "2027"], True)])
def test_cli_optional_section_and_machine_field(tmp_path, years, expected):
    out = tmp_path / ("有年份" if expected else "无年份")
    argv = [sys.executable, "scripts/synastry.py", "--a", str(PA), "--b", str(PB),
            "--outdir", str(out), *years]
    run = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert run.returncode == 0, run.stderr[-2000:]
    data = json.loads((out / "chart-data.json").read_text(encoding="utf-8"))
    report = (out / "合盘_报告.md").read_text(encoding="utf-8")
    assert ("composite_progression" in data) is expected
    assert ("【时空次限（Davison 的次限）】" in report) is expected
    assert "--start-year <起年> --end-year <止年>" in (out / "06-继续深测.md").read_text(encoding="utf-8")
    if expected:
        from lib import product_check

        # 同时删字段与报告段也不能绕过闸门：生成命令仍记录了年份请求。
        data.pop("composite_progression")
        (out / "chart-data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        checked = product_check.check_products(out)
        assert not checked.ok
        assert any("命令给了年份" in p for p in checked.problems)


def test_cli_rejects_incomplete_year_window(tmp_path):
    run = subprocess.run([sys.executable, "scripts/synastry.py", "--a", str(PA),
                          "--b", str(PB), "--outdir", str(tmp_path / "坏窗口"),
                          "--start-year", "2027"], cwd=ROOT, capture_output=True,
                         text=True, encoding="utf-8")
    assert run.returncode == 3
