#!/usr/bin/env python3
"""② 单一发布入口：一条命令跑完全部发布闸门，统一退出码。

    venv/Scripts/python.exe scripts/release_check.py          # 全量（约 20 分钟）
    venv/Scripts/python.exe scripts/release_check.py --fast   # 跳过慢测（开发时用）
    venv/Scripts/python.exe scripts/release_check.py --json

为什么要这个：上一版发布前要分两批手敲（v1.1.0 实测：快测 112 条约 11.6 分钟 +
慢测 29 条约 20.2 分钟）。慢测那 29 条**最容易被跳过**，而它们恰恰是两条最关键判据
（输出中立性、分块一致性）的唯一载体。手敲的流程一定会被省，机器跑的流程不会。

顺序（前面的失败就不必跑后面的）：

    1/5  一致性检查   文档里的数字 ↔ 代码常量（含路由表文件存在性）
    2/5  环境首检     preflight.py，退出码 2 就停
    3/5  快测         pytest -m "not slow"
    4/5  慢测         pytest -m "slow"（输出中立性 + 分块一致性）
    5/5  边界断言     基线 fixture 齐全、测试收集数不缩水、任务目录协议冒烟

退出码：0 全过；1 有失败（`--json` 会列出每一步的退出码与耗时）。
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPTS.parent
sys.path.insert(0, str(SCRIPTS))

from lib.version import skill_version           # noqa: E402

PY = sys.executable
INFRA_ERROR = 2          # 环境问题（如首检没过），不是「代码坏了」

# 测试收集数的下限：防有人删测试把闸门绕过去。**故意留 3 条余量**，这样正常的
# 测试合并/改写不会误报，而删测试一定红（当前实际 141 条）。
MIN_TESTS = 138


def _py(rel: str) -> list[str]:
    return [PY, str(SCRIPTS / rel)]


def pytest_parallel_args() -> list[str]:
    """尽量并行跑测试（装了 pytest-xdist 时）。

    为什么：用户 2026-10-03 抱怨「这就几个脚本你测这么慢」——原来 200+ 条全串行，
    其中大量用例各自 spawn 一次排盘/流年。`--dist loadfile` 把同一个测试文件放在同一个
    worker 里，避免并发写同一份 fixture；没装 xdist 就退回串行（不引入硬依赖）。
    """
    import os
    try:
        import xdist  # noqa: F401
    except ImportError:
        return []
    n = max(2, min(4, (os.cpu_count() or 2) // 2))
    return ["-n", str(n), "--dist", "loadfile"]

STEPS: list[tuple[str, list[str]]] = [
    ("1/5 一致性检查（文档数字 ↔ 代码常量）", _py("check_release_consistency.py")),
    ("2/5 环境首检（preflight）", _py("preflight.py")),
    ("3/5 快测（pytest -m 'not slow'）",
     [PY, "-m", "pytest", "tests", "-q", "-m", "not slow", *pytest_parallel_args()]),
    ("4/5 慢测（pytest -m slow：输出中立性 + 分块一致性）",
     [PY, "-m", "pytest", "tests", "-q", "-m", "slow", *pytest_parallel_args()]),
]

SLOW_STEP_INDEX = 3


def run_step(name: str, argv: list[str], timeout: int) -> dict:
    print(f"\n{'=' * 72}\n{name}\n{'=' * 72}")
    sys.stdout.flush()
    t0 = time.time()
    try:
        proc = subprocess.run(argv, cwd=SKILL_ROOT, capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
        rc, out, err = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        rc = -1
        out = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        err = f"超时（>{timeout}s）"
    dt = time.time() - t0
    text = (out or "") + (("\n[stderr]\n" + err) if err and err.strip() else "")
    if rc == 0:
        print(text[-2000:] if len(text) > 2000 else text)
    else:
        print(text[-6000:])                     # 失败时把尾部完整打出来
    print(f"→ {'PASS' if rc == 0 else 'FAIL'}  rc={rc}  用时 {dt:.1f}s")
    return {"name": name, "rc": rc, "seconds": round(dt, 1)}


def boundary_checks() -> list[dict]:
    """不依赖 pytest 的边界断言：防「测试被删/基线被洗白/协议坏掉」。"""
    print(f"\n{'=' * 72}\n5/5 边界断言\n{'=' * 72}")
    results: list[dict] = []

    def add(name: str, ok: bool, detail: str) -> None:
        results.append({"name": name, "ok": ok, "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {name}\n       {detail}")

    # (1) 基线 fixture 齐全
    base = SKILL_ROOT / "tests" / "baseline"
    need = [SKILL_ROOT / "tests" / "baseline.json"]
    for who in ("本人", "叶", "张"):
        need += [base / "charts" / who / f"{who}_params.json",
                 base / "charts" / who / f"{who}_report.txt"]
    need += [base / "forecast" / f"{who}_2026_2028" / "流年相位.csv"
             for who in ("本人", "叶", "张")]
    need += [base / "forecast" / f"{who}_2026_2028" / "完整报告.txt"
             for who in ("本人", "叶", "张")]
    missing = [str(p.relative_to(SKILL_ROOT)) for p in need if not p.is_file()]
    add("基线 fixture 齐全（三盘 params/report + 流年 CSV/报告）",
        not missing, "全部存在" if not missing else "缺失: " + ", ".join(missing))

    # (2) 测试收集数不缩水
    #     ⚠ 必须加 `-o addopts=`：pytest.ini 里有 addopts=-q，命令行再来一个 -q 会叠成
    #     `-qq`，汇总行「N tests collected」被抑制 → 正则匹配不到 → n=-1 → 这条断言
    #     恒 FAIL，等于单一发布入口永远 exit 1（终审实测到的阻断项）。
    try:
        p = subprocess.run([PY, "-m", "pytest", "tests", "--collect-only", "-q",
                            "-o", "addopts=", "-p", "no:cacheprovider"],
                           cwd=SKILL_ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=300)
        out = (p.stdout or "") + (p.stderr or "")
        m = re.search(r"(\d+)\s+tests?\s+collected", out)
        if m:
            n = int(m.group(1))
        else:                                    # 兜底：-q 会按文件打成 `tests/x.py: N`
            per = [int(x) for x in
                   re.findall(r"(?m)^tests/\S+:\s*(\d+)\s*$", out)]
            n = sum(per) if per else -1
    except subprocess.TimeoutExpired:
        n = -1
    add(f"测试收集数 ≥ {MIN_TESTS}（防删测试绕过闸门）",
        n >= MIN_TESTS, f"实际收集 {n} 条")

    # (3) 产物目录必填冒烟（脚本绝不自己往桌面建文件夹）
    try:
        with tempfile.TemporaryDirectory() as td:
            r = subprocess.run(
                [sys.executable, "scripts/chart.py", "--name", "冒烟",
                 "--date", "2000-04-22", "--time", "12:00",
                 "--lat", "30", "--lng", "120", "--tz", "Asia/Shanghai"],
                cwd=SKILL_ROOT, capture_output=True, text=True,
                encoding="utf-8", errors="replace")
            ok = r.returncode == 3 and "outdir" in (r.stderr or "")
            add("产物目录必填（不给 --outdir → INPUT 3，不建任何文件夹）", ok,
                f"exit={r.returncode}")
            # 反过来：给了 --outdir，必须在**指定目录**里落产物，别处不落
            out = Path(td) / "ok"
            r2 = subprocess.run(
                [sys.executable, "scripts/chart.py", "--name", "冒烟",
                 "--date", "2000-04-22", "--time", "12:00",
                 "--lat", "30", "--lng", "120", "--tz", "Asia/Shanghai",
                 "--outdir", str(out)],
                cwd=SKILL_ROOT, capture_output=True, text=True,
                encoding="utf-8", errors="replace")
            add("显式 --outdir 产物落进指定目录", r2.returncode == 0 and (out / "冒烟_report.txt").is_file(),
                f"exit={r2.returncode}")
    except Exception as exc:                     # noqa: BLE001
        add("产物目录必填冒烟", False, f"异常: {exc}")

    return results



def main(argv: list[str] | None = None) -> int:
    from lib import console
    console.utf8_console()
    ap = console.parser("发布闸门：一条命令跑完全部检查")
    ap.add_argument("--fast", action="store_true", help="跳过慢测（开发时用）")
    ap.add_argument("--json", action="store_true", help="机读输出")
    ap.add_argument("--timeout", type=int, default=2400, help="单步超时秒数")
    args = console.parse(ap, argv)

    print(f"astro-chart 发布闸门  v{skill_version()}"
          f"{'  [--fast：跳过慢测]' if args.fast else ''}")
    t0 = time.time()
    reports: list[dict] = []
    failed = 0

    for i, (name, argv_step) in enumerate(STEPS):
        if args.fast and i == SLOW_STEP_INDEX:
            print(f"\n{'=' * 72}\n{name}\n{'=' * 72}\n（--fast：跳过）")
            continue
        r = run_step(name, argv_step, args.timeout)
        reports.append(r)
        if r["rc"] != 0:
            failed += 1
            if r["rc"] == INFRA_ERROR and i == 1:
                print("\n环境没过（退出码 2）：这是环境问题，不是代码问题。"
                      "先按上面的提示修（通常跑 scripts/setup.py）。")
                break
            if not args.json:
                break                            # 前一步坏了就别往后跑

    if not failed:
        bs = boundary_checks()
        reports.append({"name": "5/5 边界断言",
                        "rc": 0 if all(b["ok"] for b in bs) else 1,
                        "seconds": 0.0, "items": bs})
        if not all(b["ok"] for b in bs):
            failed += 1

    dt = time.time() - t0
    if args.json:
        print(json.dumps({"version": skill_version(), "fast": args.fast,
                          "seconds": round(dt, 1), "failed": failed,
                          "steps": reports}, ensure_ascii=False, indent=2))
    print(f"\n{'=' * 72}")
    if failed:
        print(f"发布闸门未通过：{failed} 步失败，用时 {dt / 60:.1f} 分钟。")
        return 1
    print(f"发布闸门通过：全部检查通过，用时 {dt / 60:.1f} 分钟。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
