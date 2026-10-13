"""时空次限的起点、筛选和按输入产出契约。"""
from __future__ import annotations

import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from lib import anchors, composite_progression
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
        assert item["progressed_utc_datetime"]
        assert item["sun"]["name"] == "Sun"
        assert item["moon"]["name"] == "Moon"
        assert set(item["planets"]) == {"sun", "moon", "mercury", "venus", "mars",
                                         "jupiter", "saturn", "uranus", "neptune", "pluto"}
        for point in item["planets"].values():
            assert 0 <= point["degree_in_sign"] < 30
            assert 0 <= point["abs_pos"] < 360
            assert isinstance(point["retrograde"], bool)
        assert item["fact_aspects"]
        assert all(abs(x["orb"]) <= 1.0 for x in item["tight_aspects"])
        assert [abs(x["orb"]) for x in item["tight_aspects"]] == sorted(
            abs(x["orb"]) for x in item["tight_aspects"])
        assert len(item["tight_aspects"]) <= len(item["fact_aspects"])


def test_progressed_moment_uses_one_day_per_real_year(result):
    """目标年取元旦 UTC；按引擎的回归年比率核对时空盘推进时刻。"""
    from kerykeion.secondary_progressions.factory import DAYS_PER_TROPICAL_YEAR

    natal = datetime.fromisoformat(result["davison_utc_datetime"]).astimezone(timezone.utc)
    for item in result["years"]:
        target = datetime.fromisoformat(item["target_utc_datetime"]).astimezone(timezone.utc)
        progressed = datetime.fromisoformat(item["progressed_utc_datetime"]).astimezone(timezone.utc)
        expected_days = (target - natal).total_seconds() / 86400 / DAYS_PER_TROPICAL_YEAR
        observed_days = (progressed - natal).total_seconds() / 86400
        assert observed_days == pytest.approx(expected_days, abs=1 / 86400)


def test_report_prints_comparison_and_orb_policy(result):
    report = "\n".join(composite_progression.render_block(result))
    for mark in ("【时空次限（Davison 的次限）】", "时空次限 ↔ 时空盘本命",
                 "时空盘是真实盘", "组合次限不做", "3.0°", "1.0° 紧容许度",
                 "每年一个切片", "锚点 05-7.2", "2027", "2028"):
        assert mark in report
    assert anchors.resolve("05-7.2")


def test_cli_rejects_incomplete_year_window(tmp_path):
    run = subprocess.run([sys.executable, "scripts/synastry.py", "--a", str(PA),
                          "--b", str(PB), "--outdir", str(tmp_path / "坏窗口"),
                          "--start-year", "2027"], cwd=ROOT, capture_output=True,
                         text=True, encoding="utf-8")
    assert run.returncode == 3
