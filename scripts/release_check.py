#!/usr/bin/env python3
"""② 单一发布入口：一条命令跑完全部发布闸门，统一退出码。

    venv/Scripts/python.exe scripts/release_check.py            # 全量（约 20–32 分钟）
    venv/Scripts/python.exe scripts/release_check.py --changed  # 只跑与本次改动相关的（v1.6.0）
    venv/Scripts/python.exe scripts/release_check.py --fast     # 跳过慢测（开发时用）
    venv/Scripts/python.exe scripts/release_check.py --json

为什么要这个：上一版发布前要分两批手敲（v1.1.0 实测：快测 + 慢测两批）。慢测那 29 条
**最容易被跳过**，而它们恰恰是两条最关键判据（输出中立性、分块一致性）的唯一载体。
手敲的流程一定会被省，机器跑的流程不会。

v1.6.0 新增 `--changed`（D1/D2）：按 `git diff` 的改动范围决定跑哪几步——
改文档/`references/` 只跑一致性检查（≈1 s）；改 `lib/verdicts.py`/`narrative.py` 只跑相关用例；
**只有**改 `tests/baseline/**`、`lib/layers.py`、分块参数、缓存键才跑慢测（29 条 ≈1246 s）。
「没改的东西不要重复测」——全量闸门没人跑得动的后果，比少跑更糟。

顺序（前面的失败就不必跑后面的）：

    1/5  一致性检查   文档里的数字 ↔ 代码常量（含路由表文件存在性）  ← 默认最前，几秒就能止损
    2/5  环境首检     preflight.py，退出码 2 就停
    3/5  快测         pytest -m "not slow"
    4/5  慢测         pytest -m "slow"（输出中立性 + 分块一致性）
    5/5  边界断言     基线 fixture 齐全、测试收集数不缩水、产物目录必填冒烟

退出码：0 全过；1 有失败（`--json` 会列出每一步的退出码与耗时）。
"""
from __future__ import annotations

import argparse
import json
import os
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
# 测试合并/改写不会误报，而删测试一定红。
# v1.6.0（D12）：不再在注释里写「当前实际 N 条」——那种数字一定会腐烂。
# 实际条数由下面的边界断言在运行时打印。
MIN_TESTS = 396


def _py(rel: str) -> list[str]:
    return [PY, str(SCRIPTS / rel)]


def pytest_parallel_args() -> list[str]:
    """尽量并行跑测试（装了 pytest-xdist 时），**上限 2 个 worker**。

    为什么：用户 2026-10-03 抱怨「这就几个脚本你测这么慢」——原来 200+ 条全串行，
    其中大量用例各自 spawn 一次排盘/流年。`--dist loadfile` 把同一个测试文件放在同一个
    worker 里，避免并发写同一份 fixture；没装 xdist 就退回串行（不引入硬依赖）。

    v1.6.0 把上限从 4 收到 2：新增的 G2 行为矩阵会**真的 spawn 几十次 chart/forecast**，
    4 个 worker 并发时实测出现 `OpenBLAS error: Memory allocation still failed after 10
    retries`——那不是测试失败，是内存不够导致的**假红**。假红比慢更糟：它会让人不再相信闸门。
    """
    import os
    try:
        import xdist  # noqa: F401
    except ImportError:
        return []
    n = max(1, min(2, (os.cpu_count() or 2) // 2))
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


# ─────── v1.6.0（D1/D2）：按改动范围触发（「没改的东西不要重复测」）───────────
#
# 为什么：全量闸门是 23–32 分钟，而其中 20 分钟是慢测；改一个 `references/` 里的错别字
# 也要等半小时，结果是**没人跑闸门**——这正是上一版最贵的一次浪费。
# 映射规则（逐条实现，写在 `docs/maintenance.md` 的同步矩阵旁边）：

#: 只有这些路径变化才需要跑慢测（输出中立性 + 分块一致性）
SLOW_TRIGGERS = (
    "tests/baseline/",
    "tests/baseline.json",
    "scripts/lib/layers.py",
    "scripts/lib/forecast_consts.py",     # 分块/列定义
    "scripts/lib/product_cache.py",       # 缓存键构成
)
#: 改这些 → 跑「快测」（涉及数值/输入/引擎路径）
FAST_TRIGGERS = (
    "scripts/lib/ephemeris.py",
    "scripts/lib/engine.py",
    "scripts/lib/inputs.py",
    "scripts/lib/report_render.py",
    "scripts/lib/product_check.py",
    "scripts/lib/selfcheck.py",
    "scripts/lib/timing.py",
    "scripts/lib/dignity.py",
    "scripts/lib/contexts.py",
    "scripts/lib/cities.py",
)
#: 改这些 → 只跑相关用例（< 4 分钟）
TARGETED_TRIGGERS = {
    "scripts/lib/verdicts.py": ["tests/test_verdicts.py", "tests/test_layers.py"],
    "scripts/lib/narrative.py": ["tests/test_verdicts.py", "tests/test_layers.py"],
}
#: 纯文档（只跑一致性检查 ≈1 s）
DOC_PREFIXES = ("references/", "docs/", "SKILL.md", "README.md", "CHANGELOG.md",
                "LICENSE")


def changed_files(base: str = "HEAD") -> list[str] | None:
    """`git` 视角下这次改动涉及的文件（含未跟踪）。**拿不到 git 就返回 None**（退全量）。"""
    cmds = [
        ["git", "diff", "--name-only", base],
        ["git", "diff", "--name-only", "--cached", base],
        ["git", "ls-files", "--others", "--exclude-standard"],
    ]
    out: set[str] = set()
    for c in cmds:
        try:
            p = subprocess.run(c, cwd=SKILL_ROOT, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=60)
        except Exception:                        # noqa: BLE001
            return None
        if p.returncode != 0:
            return None
        out.update(x.strip().replace("\\", "/") for x in (p.stdout or "").splitlines()
                   if x.strip())
    return sorted(out)


def plan_for(changed: list[str]) -> tuple[str, list[tuple[str, list[str]]]]:
    """改动清单 → （模式名, 要跑的步骤）。规则见上面的注释与 `docs/maintenance.md`。"""
    # v1.8.4：`tests/` 下的任何改动都**不算**文档——`tests/baseline/**` 里放的是产物 fixture
    # （`本人_report.md`、`完整报告.md` 等），按 `endswith(".md")` 判会把它们当成文档，
    # 于是「改了基线产物」不会触发慢测。这个漏判由 v1.8.4 的改名暴露出来。
    only_docs = all((p.startswith(DOC_PREFIXES) or p.endswith(".md"))
                    and not p.startswith("tests/") for p in changed)
    if only_docs:
        return "docs-only", [STEPS[0]]
    # v1.10.1：**没动 `scripts/` 源码**时（例如只重录了基线、改了测试或文档），快测里的
    # 逐字节哈希已经把「产物是否与基线一致」钉死；慢测比的是**同一份代码**刚生成的产物与
    # 基线，代码没变就必然一致，跑了也发现不了东西——所以这类改动只跑一致性 + 快测，跳过慢测。
    # 例外：改了依赖/星历（requirements.txt）仍需全量（数值可能整体变），照常升级。
    scripts_changed = any(p.startswith("scripts/") for p in changed)
    if not scripts_changed:
        if any(p == "requirements.txt" for p in changed):
            return "full（含慢测：依赖/星历变了）", list(STEPS)
        return ("docs/tests（无源码改动：跑一致性 + 快测，跳过慢测）",
                list(STEPS[:3]))
    # 注意：`tests/baseline.json` 是个**文件**、`tests/baseline/` 是目录，
    # 所以这里必须「精确相等 or 前缀」两种都判（第一版只判前缀，导致 baseline.json 漏判）。
    def _hit(path: str, triggers: tuple[str, ...]) -> bool:
        return any(path == t or path.startswith(t) for t in triggers)

    if any(_hit(p, SLOW_TRIGGERS) for p in changed):
        return "full（含慢测）", list(STEPS)
    targeted: list[str] = []
    for p in changed:
        targeted += TARGETED_TRIGGERS.get(p, [])
    if targeted and not any(_hit(p, FAST_TRIGGERS) for p in changed):
        uniq = sorted(set(targeted))
        return ("targeted", [STEPS[0],
                             (f"快测（只跑相关用例：{'、'.join(uniq)}）",
                              [PY, "-m", "pytest", *uniq, "-q", "-m", "not slow",
                               *pytest_parallel_args()])])
    if any(_hit(p, FAST_TRIGGERS) for p in changed):
        return "fast", list(STEPS[:3])
    return "fast（默认）", list(STEPS[:3])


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
                 base / "charts" / who / f"{who}_report.md"]
    need += [base / "forecast" / f"{who}_2026_2028" / "流年相位.csv"
             for who in ("本人", "叶", "张")]
    need += [base / "forecast" / f"{who}_2026_2028" / "完整报告.md"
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

    # (3) 产物目录冒烟（v1.10.0）：不给 --outdir → 在桌面默认目录里落产物（exit 0）；
    #     给了 --outdir → 落进指定目录。测试用 ASTRO_CHART_DESKTOP 把「桌面」指到临时目录，
    #     免得真往用户桌面写东西。
    try:
        with tempfile.TemporaryDirectory() as td:
            fake_desktop = Path(td) / "Desktop"
            env = {**os.environ, "ASTRO_CHART_DESKTOP": str(fake_desktop)}
            r = subprocess.run(
                [sys.executable, "scripts/chart.py", "--name", "冒烟",
                 "--date", "1990-01-20", "--time", "12:00",
                 "--lat", "30", "--lng", "120", "--tz", "Asia/Shanghai"],
                cwd=SKILL_ROOT, capture_output=True, text=True,
                encoding="utf-8", errors="replace", env=env)
            made = list(fake_desktop.glob("*/冒烟_report.md")) if fake_desktop.is_dir() else []
            add("不给 --outdir → 在桌面默认目录落产物（exit 0）",
                r.returncode == 0 and len(made) == 1,
                f"exit={r.returncode} 产出={len(made)}")
            # 给了 --outdir，必须在**指定目录**里落产物
            out = Path(td) / "ok"
            r2 = subprocess.run(
                [sys.executable, "scripts/chart.py", "--name", "冒烟",
                 "--date", "1990-01-20", "--time", "12:00",
                 "--lat", "30", "--lng", "120", "--tz", "Asia/Shanghai",
                 "--outdir", str(out)],
                cwd=SKILL_ROOT, capture_output=True, text=True,
                encoding="utf-8", errors="replace", env=env)
            add("显式 --outdir 产物落进指定目录", r2.returncode == 0 and (out / "冒烟_report.md").is_file(),
                f"exit={r2.returncode}")
    except Exception as exc:                     # noqa: BLE001
        add("产物目录冒烟", False, f"异常: {exc}")

    return results



def main(argv: list[str] | None = None) -> int:
    from lib import console
    console.utf8_console()
    ap = console.parser("发布闸门：一条命令跑完全部检查")
    ap.add_argument("--fast", action="store_true", help="跳过慢测（开发时用）")
    ap.add_argument("--changed", action="store_true",
                    help="只跑与本次改动相关的检查（D1/D2 映射规则；拿不到 git 则退全量）")
    ap.add_argument("--changed-base", default="HEAD",
                    help="--changed 的比较基准（默认 HEAD）")
    ap.add_argument("--json", action="store_true", help="机读输出")
    ap.add_argument("--timeout", type=int, default=2400, help="单步超时秒数")
    args = console.parse(ap, argv)

    steps = list(STEPS)
    mode = "full"
    if args.changed:
        ch = changed_files(args.changed_base)
        if ch is None:
            print("⚠ 拿不到 git 改动清单（不是 git 检出？）→ 退回全量。")
        elif not ch:
            print("本次没有任何改动（git 视角）→ 只跑一致性检查。")
            mode, steps = "no-change", [STEPS[0]]
        else:
            mode, steps = plan_for(ch)
            print(f"--changed 模式：{mode}")
            for p in ch:
                print(f"    · {p}")
            print("要跑的步骤：" + " → ".join(n for n, _ in steps))
    if args.fast:
        steps = [s for i, s in enumerate(steps)
                 if not (s[0].startswith("4/5"))]

    print(f"astro-chart 发布闸门  v{skill_version()}"
          f"{'  [--fast：跳过慢测]' if args.fast else ''}"
          f"{'  [--changed：' + mode + ']' if args.changed else ''}")
    t0 = time.time()
    reports: list[dict] = []
    failed = 0

    for i, (name, argv_step) in enumerate(steps):
        r = run_step(name, argv_step, args.timeout)
        reports.append(r)
        if r["rc"] != 0:
            failed += 1
            if r["rc"] == INFRA_ERROR and "首检" in name:
                print("\n环境没过（退出码 2）：这是环境问题，不是代码问题。"
                      "先按上面的提示修（通常跑 scripts/setup.py）。")
                break
            if not args.json:
                break                            # 前一步坏了就别往后跑

    run_boundary = not args.changed or "full" in mode
    if not failed and run_boundary:
        bs = boundary_checks()
        reports.append({"name": "5/5 边界断言",
                        "rc": 0 if all(b["ok"] for b in bs) else 1,
                        "seconds": 0.0, "items": bs})
        if not all(b["ok"] for b in bs):
            failed += 1

    dt = time.time() - t0
    if args.json:
        print(json.dumps({"version": skill_version(), "fast": args.fast,
                          "changed_mode": mode if args.changed else None,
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
