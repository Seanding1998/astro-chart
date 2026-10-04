"""v1.8.0：格局检测（`lib/patterns.py`）的判据与边界测试。

分两层：
  1. **纯函数层**（`_grand_trine` / `_t_square` / `_yod` / `_stellium` / `_unaspected`）——
     喂合成的「引擎相位表」与位置表，钉死边界（差 0.01°、缺一角、跨座、跨点）；
  2. **引擎层**（`detect(subject)`）——用真盘跑一遍，守住「不崩 + 结构合法 + 稳定排序」，
     并验证劫夺盘（哈尔滨 1980-06-15 14:30）确实判出劫夺宫。
"""
from __future__ import annotations

import pytest

from conftest import SKILL_ROOT
from lib import patterns


def _asp(**pairs):
    """{'Sun|Moon': ('trine', 1.0)} → {frozenset({'Sun','Moon'}): ('trine', 1.0)}"""
    out = {}
    for k, v in pairs.items():
        out[frozenset(k.split("|"))] = v
    return out


# ── 1) 纯函数层 ────────────────────────────────────────────────────────
def test_grand_trine_needs_all_three_edges():
    tri = _asp(**{"Sun|Moon": ("trine", 1.0), "Moon|Saturn": ("trine", 2.0),
                  "Sun|Saturn": ("trine", 2.5)})
    got = patterns._grand_trine(tri)
    assert len(got) == 1
    assert got[0]["id"] == "GK-01" and got[0]["status"] == "严格成局"
    assert got[0]["orb_max"] == 2.5 and set(got[0]["members"]) == {"Sun", "Moon", "Saturn"}
    # 缺一条边（第三边是刑）→ 不成大三角
    broken = dict(tri)
    broken[frozenset({"Sun", "Saturn"})] = ("square", 2.5)
    assert patterns._grand_trine(broken) == []


def test_grand_trine_strict_threshold_is_3_degrees():
    tri = _asp(**{"Sun|Moon": ("trine", 1.0), "Moon|Saturn": ("trine", 2.0),
                  "Sun|Saturn": ("trine", 3.01)})
    assert patterns._grand_trine(tri)[0]["status"] == "成局"
    tri[frozenset({"Sun", "Saturn"})] = ("trine", 3.0)
    assert patterns._grand_trine(tri)[0]["status"] == "严格成局"


def test_t_square_finds_apex():
    asp = _asp(**{"Moon|Mars": ("opposition", 1.2), "Sun|Moon": ("square", 2.0),
                  "Sun|Mars": ("square", 2.2)})
    got = patterns._t_square(asp)
    assert len(got) == 1 and got[0]["id"] == "GK-02"
    assert got[0]["members"][0] == "Sun"            # 顶点排在最前
    assert "顶点 太阳" in got[0]["detail"]
    # 只有两个刑、没有对分 → 不是 T 三角
    assert patterns._t_square({k: v for k, v in asp.items()
                               if v[0] != "opposition"}) == []


def test_yod_needs_sextile_and_two_quincunx():
    asp = _asp(**{"Moon|Saturn": ("sextile", 1.0), "Sun|Moon": ("quincunx", 1.5),
                  "Sun|Saturn": ("quincunx", 1.6)})
    got = patterns._yod(asp)
    assert len(got) == 1 and got[0]["id"] == "GK-03" and got[0]["members"][0] == "Sun"
    # 底边换成三合 → 不成 Yod
    bad = dict(asp)
    bad[frozenset({"Moon", "Saturn"})] = ("trine", 1.0)
    assert patterns._yod(bad) == []


def test_stellium_counts_only_ten_planets_in_one_sign():
    pos = {n: {"sign": "Aqu", "abs": 300.0 + i, "house": "Eleventh_House"}
           for i, n in enumerate(patterns.PLANETS[:3])}
    got = patterns._stellium(pos)
    assert len(got) == 1 and got[0]["id"] == "GK-04" and len(got[0]["members"]) == 3
    # 跨座（两个星座各两颗）→ 不成星群
    pos2 = dict(pos)
    pos2[patterns.PLANETS[2]] = {"sign": "Pis", "abs": 330.0, "house": "Twelfth_House"}
    assert patterns._stellium(pos2) == []


def test_unaspected_detects_isolated_planet():
    pos = {n: {"sign": "Ari", "abs": 0.0, "house": "First_House"}
           for n in ("Sun", "Moon", "Venus")}
    asp = _asp(**{"Sun|Moon": ("trine", 1.0)})
    got = patterns._unaspected(asp, pos)
    assert [x["members"][0] for x in got] == ["Venus"]
    assert got[0]["id"] == "GK-08"


# ── 2) 引擎层（真盘） ─────────────────────────────────────────────────
def _chart(name: str):
    from lib.engine import NatalChart
    p = SKILL_ROOT / "tests" / "baseline" / "charts" / name / f"{name}_params.json"
    return NatalChart.from_params(p)


@pytest.mark.parametrize("name", ["本人", "叶", "张"])
def test_detect_on_baseline_charts_is_stable_and_wellformed(name):
    subject = _chart(name).subject
    items = patterns.detect(subject)
    again = patterns.detect(subject)
    assert items == again, "同一张盘两次检测必须完全一致"
    assert items == sorted(items, key=lambda x: (x["id"], "、".join(x["members_cn"])))
    ids = {i["id"] for i in items}
    assert ids <= {f"GK-{i:02d}" for i in range(1, 9)}
    for it in items:
        assert it["status"] in ("严格成局", "成局")
        assert it["members"] == list(it["members"]) and it["members_cn"]
        assert it["detail"]
    # 三张基线盘都至少各有一条互容（本库实测口径：本人 4／叶 3／张 1）
    assert any(i["id"] == "GK-06" for i in items), [i["id"] for i in items]


def test_intercepted_on_a_known_interception_chart():
    """哈尔滨 1980-06-15 14:30（象限制）是有劫夺的盘：应报出 GK-05 且成对。"""
    from lib.engine import NatalChart
    ch = NatalChart.from_birth("哈", "1980-06-15", "14:30", 45.75, 126.65, "Asia/Shanghai")
    got = [i for i in patterns.detect(ch.subject) if i["id"] == "GK-05"]
    assert got, "这张盘应判出劫夺宫"
    assert sorted(i["house"] for i in got) == [3, 9], [(i["sign"], i["house"]) for i in got]
    assert all("整体落在第" in i["detail"] for i in got)


def test_report_block_lists_ids_and_points_at_the_reference():
    lines = patterns.report_block(patterns.detect(_chart("张").subject))
    text = "\n".join(lines)
    assert "references/格局速查.md" in text and "GK-" in text
    assert "不判" in text
