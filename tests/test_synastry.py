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
import json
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

    原先这里硬编码了一个开发机上的绝对路径，文件不在时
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


def test_cross_aspect_count_is_94(pair):
    """本人×叶：94 条（14 点 × 14 点、单向）。"""
    a, b = pair
    fwd = contexts.cross_aspects(a, b)
    assert len(fwd) == 94
    assert sum(1 for r in fwd if r["误差"] <= 3.0) == 42
    assert sum(1 for r in fwd if r["误差"] <= 1.0) == 10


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
    assert ab == {"太阳": 7, "月亮": 4, "水星": 6, "金星": 7, "火星": 6,
                  "木星": 12, "土星": 6, "天王星": 6, "海王星": 6,
                  "冥王星": 5, "凯龙星": 12, "北交点": 8,
                  "上升": 8, "天顶": 5}
    assert ba == {"太阳": 8, "月亮": 5, "水星": 9, "金星": 8, "火星": 7,
                  "木星": 12, "土星": 9, "天王星": 10, "海王星": 10,
                  "冥王星": 8, "凯龙星": 3, "北交点": 2,
                  "上升": 5, "天顶": 1}


def test_overlay_uses_source_longitude(pair):
    """回归：叠宫 = 源盘黄经对目标盘宫头，不是目标盘自己的星。

    反例：本人太阳落叶第 7 宫；叶自己的太阳在叶第 4 宫（凯龙星在天蝎末）。
    写错时两条会一起变，且不报任何错。
    """
    a, b = pair
    ab = {r["点"]: (r["落宫"], r["宫内偏移"]) for r in contexts.house_overlay(a, b)}
    assert ab["太阳"][0] == 7
    assert abs(ab["太阳"][1] - 9.46) < 0.05           # 本人太阳 299.72 - 叶7宫头 290.26

    # 叶自己的太阳在叶第 4 宫 —— 证明「源盘黄经 vs 目标盘自己的星」不是同一个数
    assert b.own_house_of_key("sun") == 4
    assert b.house_of_lon(a.points["sun"])[0] == 7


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
    assert "跨盘相位 94 条" in r.stdout
    assert "叠宫 14 + 14 条" in r.stdout

    cross = list(csv.DictReader((out / "合盘_跨盘相位.csv")
                                .open(encoding="utf-8-sig")))
    ov = list(csv.DictReader((out / "合盘_叠宫.csv").open(encoding="utf-8-sig")))
    assert len(cross) == 94
    assert len(ov) == 28
    assert {r["方向"] for r in ov} == {"本人→叶", "叶→本人"}
    report = (out / "合盘_报告.md").read_text(encoding="utf-8")
    assert "不含解读" in report
    assert "【三】" in report and "【四】" in report
    # v1.17.0：关系合成盘两段随产物一起出，且口径必须印在报告里
    assert "【组合盘（中点盘）】" in report
    assert "【时空盘（Davison）】" in report
    for mark in ("抽象盘", "没有自己的时刻与纬度", "不能直接拿它做推运", "地理中点"):
        assert mark in report, mark
    assert "【时空次限（Davison 的次限）】" not in report
    assert "composite_progression" not in json.loads(
        (out / "chart-data.json").read_text(encoding="utf-8"))
    assert "--start-year <起年> --end-year <止年>" in (
        out / "06-继续深测.md").read_text(encoding="utf-8")


def test_cli_with_years_outputs_davison_progression(tmp_path, pair):
    """用现排的双盘实跑一次，核对段落、机读字段和闸门。"""
    from lib import product_check

    out = tmp_path / "合盘次限"
    r = run(["scripts/synastry.py", "--a", str(PAIR_PATHS["本人"]),
             "--b", str(PAIR_PATHS["叶"]), "--start-year", "2027",
             "--end-year", "2028", "--outdir", str(out)])
    assert r.returncode == 0, r.stderr[-2000:]
    report = (out / "合盘_报告.md").read_text(encoding="utf-8")
    data = json.loads((out / "chart-data.json").read_text(encoding="utf-8"))
    assert "【时空次限（Davison 的次限）】" in report
    assert [x["year"] for x in data["composite_progression"]["years"]] == [2027, 2028]
    step = (out / "03-合盘报告.md").read_text(encoding="utf-8")
    assert "时空次限已核：1.0° 紧容许度" in step
    assert "按年附时空次限" in (out / "00-目录.md").read_text(encoding="utf-8")

    # 删除机读字段后，命令中的年份仍应让产物闸门拒绝交付。
    data.pop("composite_progression")
    (out / "chart-data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    checked = product_check.check_products(out)
    assert not checked.ok
    assert any("命令给了年份" in p for p in checked.problems)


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
