"""三限（`lib/tertiary.py`，自研）的验收测试——v1.18.0。

口径方案先写定再实现（`references/10` §6.3.1），所以测试直接盯方案里的每一条：
1. **换算式**：T I＝岁×回归年÷朔望月（≈12.368 天/岁）；T II＝岁×朔望月（≈29.531 天/岁），两者差约 2.39 倍。
2. **起盘**：按换算时刻、**出生地**、真实星历；T I 与 T II 的时刻都要能给（后者作对照）。
3. **容许度**：三限→本命的相位一律 ≤1.0°，不许混进本命的 6°/8° 全集。
4. **切片**：每年一个切片；报告里必须印出换算、常量、offset、容许度与切片粒度。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from lib import tertiary
from lib.engine import NatalChart

ROOT = Path(__file__).resolve().parent.parent
CHARTS = {n: ROOT / "tests" / "baseline" / "charts" / n / f"{n}_params.json"
          for n in ("本人", "叶", "张")}


@pytest.fixture(scope="module")
def ben() -> NatalChart:
    return NatalChart.from_params(CHARTS["本人"])


def test_offset_days_follow_the_two_systems():
    """两套换算的定量口径（方案 §6.3.1 第 3 条）。"""
    assert tertiary.offset_days(1, system="T1") == pytest.approx(
        tertiary.TROPICAL_YEAR / tertiary.SYNODIC_MONTH, rel=1e-9)
    assert tertiary.offset_days(1, system="T1") == pytest.approx(12.368, abs=0.01)
    assert tertiary.offset_days(1, system="T2") == pytest.approx(29.5306, abs=0.001)
    # 两套相差约 2.39 倍——所以「先声明用哪一套」不是客套
    ratio = tertiary.offset_days(30, system="T2") / tertiary.offset_days(30, system="T1")
    assert ratio == pytest.approx(2.387, abs=0.01)
    with pytest.raises(ValueError):
        tertiary.offset_days(1, system="T9")


def test_chart_is_cast_at_the_converted_moment_on_the_birth_place(ben):
    t = tertiary.chart(ben.subject, 36)
    natal_utc = datetime.fromisoformat(
        str(ben.subject.iso_formatted_utc_datetime).replace("Z", "+00:00"))
    want = natal_utc + timedelta(days=tertiary.offset_days(36))
    assert t["utc_datetime"] == want.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert t["offset_days"] == pytest.approx(tertiary.offset_days(36), abs=1e-4)
    # T II 只作对照，且一定比 T I 晚（换算率更大）
    assert t["alternative"]["offset_days"] > t["offset_days"]
    assert t["alternative"]["local_datetime"] > t["local_datetime"]


def test_chart_has_planets_and_moon_house(ben):
    t = tertiary.chart(ben.subject, 36)
    names = {r["planet"] for r in t["planets"]}
    assert {"Sun", "Moon", "Mercury", "Jupiter", "Saturn"} <= names
    assert 1 <= t["moon_natal_house"] <= 12
    for r in t["planets"]:
        assert 0.0 <= r["degree_in_sign"] < 30.0


def test_aspects_respect_the_tight_orb(ben):
    t = tertiary.chart(ben.subject, 36)
    assert t["to_natal"], "三限→本命应当有紧容许度内的相位（否则容许度可能取错了）"
    for r in t["to_natal"]:
        limit = tertiary.TERTIARY_AXIS_ORB if r["is_axis"] else tertiary.TERTIARY_ASPECT_ORB
        assert r["orb"] <= limit, r
        assert r["planet_cn"] and r["natal_cn"] and r["aspect_cn"]
    # 合四轴的容许度比行星-行星更紧（各家给 30′–1°，本库取 0.5°）
    assert tertiary.TERTIARY_AXIS_ORB < tertiary.TERTIARY_ASPECT_ORB


def test_month_length_variant_is_declared(ben):
    """月长分歧是本技法最大的口径问题：回归月版年率快约 8.09%，必须印出来。"""
    text = "\n".join(tertiary.block(ben.subject, 2027, 2027))
    assert str(tertiary.TROPICAL_MONTH) in text
    assert "回归月" in text and "8.0" in text
    assert "阶梯式" in text and "T III" in text


def test_series_is_one_slice_per_year(ben):
    rows = tertiary.series(ben.subject, 2026, 2028)
    assert [r["year"] for r in rows] == [2026, 2027, 2028]
    ages = [r["age"] for r in rows]
    assert ages == [a + 1 for a in ages[:1]] + ages[1:] or ages[1] - ages[0] == 1
    assert all(r["system"] == "T1" for r in rows)


def test_block_prints_the_declared_method(ben):
    text = "\n".join(tertiary.block(ben.subject, 2026, 2028))
    assert "【三限（tertiary progression）】" in text
    assert "锚点 10-6.3" in text
    for mark in ("T I", "朔望月", "紧容许度", "一年一个切片", "T II", "回归月"):
        assert mark in text, mark
    # 三年三行
    for year in ("2026", "2027", "2028"):
        assert f"| {year} " in text


def test_block_accepts_precomputed_series(ben):
    rows = tertiary.series(ben.subject, 2027, 2027)
    text = "\n".join(tertiary.block(ben.subject, 2027, 2027, charts=rows))
    assert "| 2027 " in text and "T II 时刻（对照）" in text


def test_plan_section_exists_in_knowledge_base():
    """方案必须留在知识库里（「先方案后动手」的落地凭证）。"""
    ref = (ROOT / "references" / "10-盘型选择与优先级.md").read_text(encoding="utf-8")
    assert "6.3.1 三限的实现口径方案" in ref
    for token in ("SYNODIC_MONTH", "TROPICAL_YEAR", "每年一个切片", "不做三限**四轴**"):
        assert token in ref, token
