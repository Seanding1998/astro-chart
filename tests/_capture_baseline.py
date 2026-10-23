#!/usr/bin/env python3
"""B10 工具：跑一遍当前代码，把产物 sha256 与关键文本样本写进 tests/。

产出：
  tests/baseline.json                 —— 所有产物的 size + sha256（回归断言用）
  tests/baseline/charts/<名字>/        —— 只留 _params.json 与 _report.md（便于 diff）
  tests/baseline/forecast/<名>_<起>_<止>/ —— 只留 完整报告.md 与 流年相位.csv

为什么不留 SVG / XML：它们每个 160 KB 上下，只作为「是否变了」的证据用，
sha256 已经足够；需要内容对比时重跑即可。这样 fixture 能小一个数量级。

用法（skill venv，在 skill 根目录跑）:
  python tests/_capture_baseline.py [--start-year 2026] [--end-year 2028]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SKILL_ROOT = TESTS_DIR.parent
SCRIPTS = SKILL_ROOT / "scripts"
PY = sys.executable

CHARTS = {
    # v1.9.0：与 conftest.CHART_CMDS 同源；合成出生资料（真实资料已清除）。
    "本人": ["--name", "本人", "--date", "1990-01-20", "--time", "09:20",
             "--lat", "34.7466", "--lng", "113.6254",
             "--tz", "Asia/Shanghai", "--city", "郑州", "--nation", "CN"],
    "叶": ["--name", "叶", "--date", "1985-11-03", "--time", "22:45",
           "--lat", "30.6598", "--lng", "104.0633",
           "--tz", "Asia/Shanghai", "--city", "成都", "--nation", "CN"],
    "张": ["--name", "张", "--date", "2000-04-22", "--time", "21:30",
           "--lat", "23.1291", "--lng", "113.2644",
           "--tz", "Asia/Shanghai", "--city", "广州", "--nation", "CN"],
}

# 这些文件只记录 sha256，不留在 fixture 里
HASH_ONLY_SUFFIX = (".svg", ".xml")

#: v1.20.0：两张盘的分目录**不进 fixture**（它们各带一张 SVG，会把 fixture 撑大一个量级）。
#: 它们不是无人看守——`test_baseline_hashes.py::test_two_chart_folders_exist_and_are_registered`
#: 用结构判据看着（存在 + 非空 + 已登记进 `00-目录.md`）。
CHART_SUBDIRS = ("现代盘", "古典盘")

# 这些文件留在 fixture 里，方便回归失败时直接 diff
KEEP_CHART = ("{n}_params.json", "{n}_report.md")
KEEP_FORECAST = ("完整报告.md", "流年相位.csv")


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(args: list[str]) -> int:
    return subprocess.run([PY] + args, cwd=SKILL_ROOT,
                          stdout=subprocess.DEVNULL).returncode


def pkg_version(dist: str) -> str | None:
    """包版本用 importlib.metadata 取——模块属性不可靠：
    swisseph.__version__ 是编译日期（20230604），sxtwl 根本没有该属性。"""
    from importlib.metadata import PackageNotFoundError, version
    try:
        return version(dist)
    except PackageNotFoundError:
        return None


def record(dir_: Path, entry: dict, keeps: tuple[str, ...]) -> None:
    for f in sorted(dir_.glob("*")):
        if not f.is_file() or f.name == "_provenance.json":
            continue
        entry["files"][f.name] = {"size": f.stat().st_size,
                                  "sha256": sha256(f)}
    for f in sorted(dir_.glob("*")):
        if f.is_file() and f.suffix in HASH_ONLY_SUFFIX:
            f.unlink()


def prune_twin_dirs(dir_: Path) -> None:
    """v1.20.0：把「两张盘」子目录从 fixture 里清掉（顶层文件的哈希不受影响）。"""
    import shutil

    for name in CHART_SUBDIRS:
        p = dir_ / name
        if p.is_dir():
            shutil.rmtree(p)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start-year", type=int, default=2026)
    ap.add_argument("--end-year", type=int, default=2028)
    args = ap.parse_args()

    out = TESTS_DIR / "baseline.json"
    bdir = TESTS_DIR / "baseline"
    bdir.mkdir(parents=True, exist_ok=True)

    doc: dict = {
        "captured_with": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "kerykeion": pkg_version("kerykeion"),
            "libephemeris": pkg_version("libephemeris"),
            "pyswisseph": pkg_version("pyswisseph"),
            "sxtwl": pkg_version("sxtwl"),
        },
        # ⚠ v1.2.0 起基线由**当前代码**重录，凯龙走 se1 —— 这里必须写实际来源，
        #    否则标签会撒谎（重录前写的是 keplerian-fallback，那是 v1.0.0 时代的事实）。
        #    se1 之前的旧产物冻结在 tests/frozen/v1.1.0_*，供阈值鉴别力测试使用。
        "chiron_source": "se1 (seas_18.se1)",
        "forecast_range": [args.start_year, args.end_year],
        "charts": {},
        "forecast": {},
    }

    for name, extra in CHARTS.items():
        cdir = bdir / "charts" / name
        cdir.mkdir(parents=True, exist_ok=True)
        rc = run([str(SCRIPTS / "chart.py")] + extra + ["--outdir", str(cdir)])
        entry: dict = {"exit": rc, "cmd": extra, "files": {}}
        record(cdir, entry, KEEP_CHART)
        # 只留关键文本
        for f in sorted(cdir.glob("*")):
            if f.is_file() and not any(f.name == p.format(n=name)
                                       for p in KEEP_CHART):
                f.unlink()
        doc["charts"][name] = entry
        print(f"chart {name}: exit={rc} files={len(entry['files'])}")
        prune_twin_dirs(cdir)

    for name, extra in CHARTS.items():
        fdir = bdir / "forecast" / f"{name}_{args.start_year}_{args.end_year}"
        fdir.mkdir(parents=True, exist_ok=True)
        rc = run([str(SCRIPTS / "forecast.py")] + extra +
                 ["--start-year", str(args.start_year),
                  "--end-year", str(args.end_year),
                  "--outdir", str(fdir)])
        entry = {"exit": rc, "cmd": extra, "files": {}}
        record(fdir, entry, KEEP_FORECAST)
        jf = fdir / "流年相位.json"
        if jf.exists():
            rows = json.loads(jf.read_text(encoding="utf-8"))
            entry["events"] = len(rows)
            entry["chiron_events"] = sum(
                1 for r in rows if r["流年星"] == "凯龙星" or r["本命点"] == "凯龙星")
            (fdir / "流年相位.json").unlink()
        for f in sorted(fdir.glob("*")):
            if f.is_file() and f.name not in KEEP_FORECAST:
                f.unlink()
        doc["forecast"][name] = entry
        print(f"forecast {name}: exit={rc} events={entry.get('events')} "
              f"chiron={entry.get('chiron_events')}")
        prune_twin_dirs(fdir)

    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"\nwritten -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
