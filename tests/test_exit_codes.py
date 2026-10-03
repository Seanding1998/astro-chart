"""退出码契约（④⑧）：**每个码一个意思，且每条路径都真的给对码**。

终审实测的教训：契约写在 `lib/exitcodes.py` 与 SKILL.md 里，但十条实测路径有八条不符——
`verify.py` 无参数给 2（撞 ENV）、`synastry.py` 缺 `--a` 抛裸 traceback 给 1、
`forecast.py --date abc` 给 1 + ValueError traceback、`product_check.py` 无参数给 2……
根因是多数脚本直接 `ap.parse_args()` 而不是 `console.parse()`，argparse 的用法错误固定
exit 2，正好和「环境没就绪」撞码。

这组测试**逐条跑真实命令行**，把契约钉死：调用方输入错 = 3，环境错 = 2，数据错 = 1。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from conftest import CHART_CMDS, run          # noqa: E402

from lib import exitcodes                      # noqa: E402

INPUT, ENV, FAIL = exitcodes.INPUT, exitcodes.ENV, exitcodes.FAIL


def _bad_args(*args: str):
    return run(list(args))


# ─────────────────────────── 用法/参数错误一律 INPUT(3)

def test_verify_without_args_is_input():
    r = _bad_args("scripts/verify.py")
    assert r.returncode == INPUT, (r.returncode, r.stderr[-300:])


def test_verify_missing_file_is_input():
    r = _bad_args("scripts/verify.py", "nope.json")
    assert r.returncode == INPUT


def test_synastry_missing_required_arg_is_input():
    r = _bad_args("scripts/synastry.py", "--b", "x.json")
    assert r.returncode == INPUT, (r.returncode, r.stderr[-300:])


def test_synastry_missing_file_is_input():
    r = _bad_args("scripts/synastry.py", "--a", "nope.json", "--b", "nope2.json")
    assert r.returncode == INPUT


def test_synastry_unknown_flag_is_input():
    r = _bad_args("scripts/synastry.py", "--a", "a.json", "--b", "b.json",
                  "--nope")
    assert r.returncode == INPUT


def test_product_check_without_args_is_input():
    r = _bad_args("scripts/product_check.py")
    assert r.returncode == INPUT


def test_product_check_missing_dir_is_input():
    r = _bad_args("scripts/product_check.py", "no-such-dir-xyz")
    assert r.returncode == INPUT


def test_case_rename_without_name_is_input(tmp_path):
    r = _bad_args("scripts/case.py", "rename", str(tmp_path), "--base", str(tmp_path))
    assert r.returncode == INPUT


def test_case_show_missing_dir_is_input(tmp_path):
    r = _bad_args("scripts/case.py", "show", str(tmp_path / "nope"))
    assert r.returncode == INPUT


def test_case_bad_date_is_input(tmp_path):
    r = _bad_args("scripts/case.py", "new", "--base", str(tmp_path),
                  "--date", "10/03/2026")
    assert r.returncode == INPUT


def test_forecast_bad_date_is_input_not_traceback():
    """回归：`--date abc` 曾给 rc=1 + ValueError traceback（误导成数据问题）。"""
    r = run(["scripts/forecast.py", "--name", "x", "--date", "abc",
             "--time", "12:07", "--lat", "30", "--lng", "120",
             "--tz", "Asia/Shanghai", "--start-year", "2026",
             "--end-year", "2026", "--outdir", "x"])
    assert r.returncode == INPUT, (r.returncode, (r.stderr or "")[-400:])
    assert "ValueError" not in (r.stderr or "")
    assert "YYYY-MM-DD" in (r.stderr or r.stdout)


def test_forecast_bad_time_is_input():
    r = run(["scripts/forecast.py", "--name", "x", "--date", "2000-04-22",
             "--time", "25:99", "--lat", "30", "--lng", "120",
             "--tz", "Asia/Shanghai", "--start-year", "2026",
             "--end-year", "2026", "--outdir", "x"])
    assert r.returncode == INPUT
    assert "HH:MM" in (r.stderr or r.stdout)


def test_forecast_reversed_years_is_input():
    r = run(["scripts/forecast.py"] + CHART_CMDS["张"]
            + ["--start-year", "2028", "--end-year", "2026", "--outdir", "x"])
    assert r.returncode == INPUT, (r.returncode, r.stderr[-300:])
    assert "--end-year" in (r.stderr or r.stdout)


def test_bad_house_system_is_input(tmp_path):
    """非法宫位制 id → INPUT(3) 且列出可选值（v1.3.0 终审 🟠3：此前抛裸 traceback + exit 1）。"""
    r = run(["scripts/chart.py"] + CHART_CMDS["本人"] +
            ["--house-system", "Q", "--outdir", str(tmp_path / "hs")])
    assert r.returncode == INPUT, (r.returncode, r.stderr[-800:])
    assert "Traceback" not in (r.stderr or "")
    assert "宫位制 id 不认识" in (r.stderr or "") and "P=Placidus" in (r.stderr or "")


def test_house_system_alias_e_maps_to_a(tmp_path):
    """`E` 作为「等分」的旧写法要能跑（映射到引擎的 `A`）并给出提示，而不是报错。"""
    r = run(["scripts/chart.py"] + CHART_CMDS["本人"] +
            ["--house-system", "E", "--outdir", str(tmp_path / "hs")])
    assert r.returncode == 0, r.stderr[-2000:]
    assert "已按 A（equal）处理" in r.stdout
    assert "宫位制: equal" in r.stdout


def test_chart_bad_date_is_input():
    r = run(["scripts/chart.py", "--name", "x", "--date", "1999/02/14",
             "--time", "12:07", "--lat", "30", "--lng", "120",
             "--tz", "Asia/Shanghai", "--outdir", "x"])
    assert r.returncode == INPUT
    assert "YYYY-MM-DD" in (r.stderr or r.stdout)


# ─────────────────────────── help 仍然是 0（别把 --help 也改成 3）

def test_help_still_exits_zero():
    for script in ("scripts/verify.py", "scripts/case.py",
                   "scripts/product_check.py", "scripts/synastry.py"):
        r = run([script, "--help"], timeout=60)
        assert r.returncode == 0, (script, r.returncode)


# ─────────────────────────── 三个码必须互不相同

def test_codes_are_distinct():
    assert len({exitcodes.OK, FAIL, ENV, INPUT}) == 4
    for code in (FAIL, ENV, INPUT):
        assert exitcodes.AGENT_ACTION[code].strip()
