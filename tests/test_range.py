"""B2 验收：区间分块不改变结果，且年限不再受限。

关键判据（计划原文）：4 年区间跑出的 2026-2028 段，必须与单独跑 2026-2028
逐条一致。这里对「本人」盘做完整比对（另一条路径由 test_output_stability
对基线做逐字节比对）。
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from conftest import CHART_CMDS, run

S3 = (2026, 2028)
S4 = (2026, 2029)
GREY = "陈"  # 不存在的名字，仅用于占位避免误用


def _rows(path: Path) -> list[tuple]:
    out = []
    for r in csv.DictReader(path.open(encoding="utf-8-sig")):
        out.append((r["北京时间"], r["年"], r["流年星"], r["相位"],
                    r["本命点"], r["残余误差"]))
    return out


def _forecast(name: str, y0: int, y1: int, outdir: Path) -> dict:
    """跑一份流年产物——走**产物缓存**（同一输入 + 同一份代码只算一次）。"""
    from conftest import cached_run

    r = cached_run("forecast", ["scripts/forecast.py"] + CHART_CMDS[name] +
                   ["--start-year", str(y0), "--end-year", str(y1),
                    "--outdir", str(outdir)],
                   outdir, {"name": name, "y0": y0, "y1": y1,
                            "cmds": CHART_CMDS[name]})
    return {"rc": r.returncode, "stdout": r.stdout, "stderr": r.stderr,
            "dir": outdir}


def test_four_year_exits_zero(tmp_path):
    """原先直接 ValueError: Too many days: 1461 > 1200。"""
    res = _forecast("张", *S4, tmp_path / "张_4y")
    assert res["rc"] == 0, res["stderr"][-2000:]
    assert (res["dir"] / "完整报告.txt").exists()
    assert (res["dir"] / "流年相位.csv").exists()


def test_chunking_does_not_change_results(tmp_path):
    """4 年区间内的 2026-2028 段 == 单独跑 2026-2028（逐条）。"""
    a = _forecast("叶", *S3, tmp_path / "ye_3y")
    b = _forecast("叶", *S4, tmp_path / "ye_4y")
    assert a["rc"] == 0 and b["rc"] == 0, (a["stderr"][-800:],
                                           b["stderr"][-800:])

    three = _rows(a["dir"] / "流年相位.csv")
    four = [r for r in _rows(b["dir"] / "流年相位.csv")
            if r[1] in ("2026", "2027", "2028")]
    assert len(three) == len(four) > 900
    assert sorted(three) == sorted(four)


def test_event_count_grows_with_range(tmp_path):
    """4 年事件数应明显多于 3 年（约 4/3），确认分块真的覆盖到第 4 年。"""
    a = _forecast("张", *S3, tmp_path / "z3")
    b = _forecast("张", *S4, tmp_path / "z4")
    n3 = len(_rows(a["dir"] / "流年相位.csv"))
    n4 = len(_rows(b["dir"] / "流年相位.csv"))
    assert n4 > n3 * 1.2, (n3, n4)
    years = {r[1] for r in _rows(b["dir"] / "流年相位.csv")}
    assert "2029" in years


@pytest.mark.slow
def test_long_range_supported(tmp_path):
    """8 年（跨 3 个块）也要 exit 0。"""
    res = _forecast("张", 2026, 2033, tmp_path / "z8")
    assert res["rc"] == 0, res["stderr"][-2000:]
    years = {r[1] for r in _rows(res["dir"] / "流年相位.csv")}
    assert years == {str(y) for y in range(2026, 2034)}


@pytest.mark.slow
@pytest.mark.parametrize("y0,y1", [
    (2024, 2024),      # 单年、过去年份（天象已发生，最容易暴露区间边界问题）
    (2026, 2028),      # 三年（skill 文档里最常用的区间）
    (2029, 2030),      # 与上一段不连续
    (2026, 2029),      # 四年（原先直接 ValueError）
    (2040, 2041),      # 远期，确认星历范围仍覆盖
])
def test_six_intervals_all_exit_zero(y0, y1, tmp_path):
    """计划验收清单：多组区间全部 exit 0 且 5 个产物齐全。"""
    res = _forecast("本人", y0, y1, tmp_path / f"i{y0}_{y1}")
    assert res["rc"] == 0, res["stderr"][-2000:]
    for f in ("完整报告.txt", "流年相位.csv", "流年相位.json",
              "流年相位_日月水金细相位.csv", "本人_本命盘.svg",
              "_provenance.json"):
        assert (res["dir"] / f).exists(), f
    assert f"流年范围 {y0}-{y1}" in res["stdout"]

    # 生成参数块（计划 §7.2）必须自带可信度信息，且不改报告字节
    prov = json.loads((res["dir"] / "_provenance.json").read_text(encoding="utf-8"))
    assert prov["birth"]["date"] == "1990-01-20"
    assert prov["config"]["start_year"] == y0
    assert prov["config"]["end_year"] == y1
    assert prov["engines"]["kerykeion"]
    assert prov["chiron_source"] == "se1 (seas_18.se1)"
    assert prov["degraded"] is None


def test_stderr_is_quiet(tmp_path):
    """B4：正常运行的 stderr 应该几乎为空（原先 1 MB）。"""
    res = _forecast("张", 2027, 2027, tmp_path / "quiet")
    assert res["rc"] == 0
    assert len(res["stderr"].encode("utf-8")) < 2048, res["stderr"][:500]


def test_bad_date_is_input_with_human_message(tmp_path):
    """B4 的反面：把 stderr 压掉不等于把错误也压掉。

    ⚠ 行为在 v1.1.0 变过：以前坏日期直接甩 `ValueError` traceback、退出码 1——那是**错的**，
    1 的含义是「算出来了但数据/自检没过」，会让 agent 去查数据。现在调用方输入错误一律
    `INPUT(3)` 并且只给人话（见 lib/inputs.py 与 tests/test_exit_codes.py）。
    """
    from lib import exitcodes
    r = run(["scripts/forecast.py", "--name", "X", "--date", "abc",
             "--time", "12:07", "--lat", "29.9", "--lng", "116.5",
             "--tz", "Asia/Shanghai", "--start-year", "2026",
             "--end-year", "2026", "--outdir", str(tmp_path / "bad")])
    assert r.returncode == exitcodes.INPUT
    assert "Traceback" not in r.stderr
    assert "YYYY-MM-DD" in r.stderr
