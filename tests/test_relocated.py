"""重置盘（`lib/relocated.py`）的验收测试——v1.14.0。

三条要锁死的事：
1. **行星黄经不变**：重置盘的唯一不变式，本库把它做成了可核对的字段（`max_lon_delta`）。
2. **宫位与四轴会变**：换城市后上升/天顶的度数会动、部分天体改宫——否则说明没真重算。
3. **口径必须印出来**：「同一出生时刻」「行星黄经不变」，以及「不得当成本命盘的升级版」。
"""
from __future__ import annotations

from pathlib import Path

import pytest

from lib import relocated as rl
from lib.engine import NatalChart

ROOT = Path(__file__).resolve().parent.parent
CHARTS = {n: ROOT / "tests" / "baseline" / "charts" / n / f"{n}_params.json"
          for n in ("本人", "叶", "张")}
#: 郑州 → 上海（同一时区，够远；实测会改变宫位归属）
SHANGHAI = {"lat": 31.1667, "lng": 121.4167, "tz": "Asia/Shanghai", "city": "上海"}


@pytest.fixture(scope="module")
def ben() -> NatalChart:
    return NatalChart.from_params(CHARTS["本人"])


@pytest.fixture(scope="module")
def rel(ben) -> dict:
    return rl.relocate(ben.subject, **SHANGHAI)


def test_planetary_longitudes_are_invariant(ben, rel):
    """换地点不改变行星黄经——这是重置盘的唯一不变式（references/10 §3.4）。"""
    assert rel["max_lon_delta"] == pytest.approx(0.0, abs=1e-6)
    assert "行星黄经不变" in rel["invariant_note"]
    for row in rel["planets"]:
        natal = ben.subject.model_dump()[row["key"]]
        assert row["natal_sign_cn"] and row["relocated_sign_cn"]
        assert row["natal_sign_cn"] == row["relocated_sign_cn"]


def test_axes_and_houses_are_recomputed(ben, rel):
    assert rel["asc"]["available"] and rel["mc"]["available"]
    # 上升与天顶的度数会变（同星座也可能度数不同）
    assert rel["asc"]["natal_degree"] != rel["asc"]["relocated_degree"]
    assert rel["mc"]["natal_degree"] != rel["mc"]["relocated_degree"]
    # 至少要有一颗星改宫，否则等于没重算
    assert rel["house_changed_cn"], rel["planets"]
    for row in rel["house_changed"]:
        assert row["natal_house"] != row["relocated_house"]
        assert 1 <= row["relocated_house"] <= 12


def test_same_moment_is_declared(ben, rel):
    """同一出生时刻（UT 不变）：当地时刻与出生地一致（同时区时）。"""
    assert rel["utc_datetime"] == ben.subject.model_dump()["iso_formatted_utc_datetime"]
    assert rel["sect_unchanged"] is True


def test_fortune_is_reported_or_declared_unavailable(ben, rel):
    """福点可能没算（引擎按 active_points 决定）——那时要如实标「不可用」，不许 None 崩。"""
    if rel["fortune"] is None:
        return
    assert 1 <= rel["fortune"]["natal_house"] <= 12
    assert 1 <= rel["fortune"]["relocated_house"] <= 12


def test_render_block_declares_methods(ben, rel):
    block = "\n".join(rl.render_block(rel))
    assert "重置盘（relocated）" in block
    assert "同一出生时刻" in block and "行星黄经不变" in block
    assert "锚点 10-3.4" in block
    assert "上海" in block
    assert "改宫的天体" in block


def test_unknown_city_is_input_error(ben):
    from lib import cities

    with pytest.raises(cities.NeedInput):
        cities.resolve(city="不存在的城市名", lat=None, lng=None, tz=None,
                       assume_beijing=False, when=None)


def test_cli_emits_section_and_passes_gate(tmp_path):
    """端到端：`--relocate-city` 后报告必须有该段，且产物闸门要通过。"""
    from conftest import CHART_CMDS, run

    out = tmp_path / "reloc"
    r = run(["scripts/chart.py"] + CHART_CMDS["本人"]
            + ["--relocate-city", "上海", "--outdir", str(out)])
    assert r.returncode == 0, r.stderr[-2000:]
    text = (out / "本人_report.md").read_text(encoding="utf-8")
    assert "重置盘（relocated）" in text
    assert "行星黄经不变" in text and "同一出生时刻" in text
    # 机读字段也要落盘（闸门据此复核「黄经不变」这句）
    import json

    wrapped = json.loads((out / "本人_params.json").read_text(encoding="utf-8"))
    reloc = wrapped["params"]["relocated"]
    assert reloc["max_lon_delta"] <= 0.01
    assert reloc["city"] == "上海"


def test_cli_without_relocate_has_no_section(tmp_path):
    """没给地点就不许出这一段（否则等于凭空替用户选了现居地）。"""
    from conftest import CHART_CMDS, run

    out = tmp_path / "plain"
    r = run(["scripts/chart.py"] + CHART_CMDS["本人"] + ["--outdir", str(out)])
    assert r.returncode == 0, r.stderr[-2000:]
    assert "重置盘（relocated）" not in (out / "本人_report.md").read_text(encoding="utf-8")
