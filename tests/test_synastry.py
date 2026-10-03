"""B7：synastry.py 合盘。

验收金标准（计划 §B7）：本人 × 叶 的跨盘相位条数与叠宫条数必须复现人工结果。

实测澄清（本次核实）：
  跨盘相位 95 条 —— 与工作区参考脚本 `脚本/synastry.py` 逐条一致
                     （同一集合，orb 差 ≤ 0.003°）
  叠宫 12+12 条   —— 参考脚本只列行星（10 行星 + 凯龙 + 北交点 = 12）；
                     `脚本/ye_correct_synastry.py`（20:15 更正版）得 11+11
                     （它不含北交点）。计划文里写的「93 / 11+11」来自 **19:47
                     旧盘**：用 19:47 重算正好是 93，而现行 params 是 20:15。
  本脚本输出 12 行星 + 四轴 = 14+14 条（四轴单独列出，便于看轴点落宫）。

**同时守住一个回归**：叠宫必须取「源盘的黄经 × 目标盘的宫头」。
曾经写成按 key 查表（`dst.house_of(k)`），静默算成「目标盘自己的星落
目标盘自己的宫」——22 个落宫里错 16 个，但一个错都不报。
"""
from __future__ import annotations

import csv
from pathlib import Path

import pytest

from conftest import CHART_CMDS, SKILL_ROOT, run

from lib import contexts

TESTS_DIR = Path(__file__).resolve().parent

AXES = {"上升", "天顶"}


PAIR_PATHS: dict[str, Path] = {}


@pytest.fixture(scope="module")
def pair(tmp_path_factory):
    """用**现排的两张盘**（不是工作区里的历史产物）。

    原先这里硬编码 `C:\\Users\\...\\默认工作区\\astro-out\\数据`，文件不在时
    `pytest.skip` **静默跳过**——收集数照旧、实际没跑；换机器或清空工作区就悄悄失去覆盖
    （终审建议 #2）。现在用 `chart.py` 现排进 tmp：无外部依赖、不可静默跳过、
    且保证用的是当前代码 + se1 凯龙。
    """
    root = tmp_path_factory.mktemp("synastry_pair")
    loaded = {}
    for who in ("本人", "叶"):
        out = root / who
        r = run(["scripts/chart.py"] + CHART_CMDS[who] + ["--outdir", str(out)])
        assert r.returncode == 0, r.stderr[-2000:]
        PAIR_PATHS[who] = out / f"{who}_params.json"
        loaded[who] = contexts.load_chart(PAIR_PATHS[who], who)
    return loaded["本人"], loaded["叶"]


def test_cross_aspect_count_is_95(pair):
    """本人×叶：95 条（14 点 × 14 点、单向）。"""
    a, b = pair
    fwd = contexts.cross_aspects(a, b)
    assert len(fwd) == 95
    assert sum(1 for r in fwd if r["误差"] <= 3.0) == 30
    assert sum(1 for r in fwd if r["误差"] <= 1.0) == 14


def test_overlay_count_is_12_planets(pair):
    """叠宫：每个方向 12 个行星点（+ 四轴 = 14）。"""
    a, b = pair
    ab = contexts.house_overlay(a, b)
    ba = contexts.house_overlay(b, a)
    assert len(ab) == len(ba) == 14
    assert len([r for r in ab if r["点"] not in AXES]) == 12


def test_overlay_matches_authoritative_houses(pair):
    """叠宫逐点手算核对（本次实测的权威落宫，来自 20:15 更正版参考脚本）。"""
    a, b = pair
    ab = {r["点"]: r["落宫"] for r in contexts.house_overlay(a, b)}
    ba = {r["点"]: r["落宫"] for r in contexts.house_overlay(b, a)}
    assert ab == {"太阳": 4, "月亮": 5, "水星": 4, "金星": 4, "火星": 5,
                  "木星": 5, "土星": 7, "天王星": 4, "海王星": 4,
                  "冥王星": 2, "凯龙星": 2, "北交点": 11,
                  "上升": 8, "天顶": 4}
    assert ba == {"太阳": 11, "月亮": 12, "水星": 10, "金星": 10, "火星": 4,
                  "木星": 7, "土星": 11, "天王星": 9, "海王星": 9,
                  "冥王星": 7, "凯龙星": 5, "北交点": 6,
                  "上升": 6, "天顶": 3}


def test_overlay_uses_source_longitude(pair):
    """回归：叠宫 = 源盘黄经对目标盘宫头，不是目标盘自己的星。

    反例：本人太阳 309.04° 落叶第 4 宫；叶自己的太阳是 345.46°（落叶第 5 宫）。
    写错时两条会一起变成 5，且不报任何错。
    """
    a, b = pair
    ab = {r["点"]: (r["落宫"], r["宫内偏移"]) for r in contexts.house_overlay(a, b)}
    assert ab["太阳"][0] == 4
    assert abs(ab["太阳"][1] - 23.19) < 0.05          # 309.04 - 叶4宫头 285.86

    # 叶自己的太阳确实在叶第 5 宫 —— 证明两者不是同一个数
    assert b.own_house_of_key("sun") == 5
    assert b.house_of_lon(a.points["sun"])[0] == 4


def test_overlay_guard_fires_on_the_old_bug(pair):
    """运行时防线必须真的会响：喂进「目标盘自己的星」那份数据要报不一致。

    早先的错法等价于把 src 换成 dst 来算。这里构造那种错数据，
    确认 overlay_is_self_consistent() 返回 False（而不是静默通过）。
    """
    a, b = pair
    wrong = [{"点": b.cn(k), "落宫": b.house_of_lon(b.points[k])[0],
              "宫内偏移": round(b.house_of_lon(b.points[k])[1], 2)}
             for k in a.points]
    # 把「点」的名字改成源盘的名字，模拟「名字用源盘、黄经用目标盘」这个错法
    wrong = [dict(r, 点=a.cn(k)) for r, k in zip(wrong, a.points)]
    assert contexts.overlay_is_self_consistent(a, b, wrong) is False
    # 正确数据则通过
    assert contexts.overlay_is_self_consistent(
        a, b, contexts.house_overlay(a, b)) is True


def test_cli_outputs_and_counts(tmp_path, pair):
    out = tmp_path / "合盘"
    r = run(["scripts/synastry.py", "--a", str(PAIR_PATHS["本人"]),
             "--b", str(PAIR_PATHS["叶"]),
             "--name-a", "本人", "--name-b", "叶", "--outdir", str(out)])
    assert r.returncode == 0, r.stderr[-2000:]
    assert "跨盘相位 95 条" in r.stdout
    assert "叠宫 14 + 14 条" in r.stdout

    cross = list(csv.DictReader((out / "合盘_跨盘相位.csv")
                                .open(encoding="utf-8-sig")))
    ov = list(csv.DictReader((out / "合盘_叠宫.csv").open(encoding="utf-8-sig")))
    assert len(cross) == 95
    assert len(ov) == 28
    assert {r["方向"] for r in ov} == {"本人→叶", "叶→本人"}
    report = (out / "合盘_报告.txt").read_text(encoding="utf-8")
    assert "不含解读" in report
    assert "【三】" in report and "【四】" in report


def test_same_chart_overlay_is_identity(pair):
    """同一张盘自比：落宫必须等于该盘自己报告的 house 字段。"""
    import json

    from lib.report import HOUSE_NAME_TO_NUM

    a, _ = pair
    ov = {r["点"]: r["落宫"] for r in contexts.house_overlay(a, a)}
    p = json.loads(PAIR_PATHS["本人"].read_text(encoding="utf-8"))["params"]["planets"]
    for key, v in p.items():
        cn = contexts.KEY_CN[key]
        assert ov[cn] == HOUSE_NAME_TO_NUM[v["house"]], cn
