#!/usr/bin/env python3
"""产物完整性闸门 CLI（⑧ 从 liuyao 的 `--validate` 移植）。

    venv/Scripts/python.exe scripts/product_check.py <任务文件夹>
    venv/Scripts/python.exe scripts/product_check.py --list          # 列出桌面任务文件夹与状态
    venv/Scripts/python.exe scripts/product_check.py <dir> --json

退出码（见 `lib/exitcodes.py`）：
    0 OK     产物完整
    1 FAIL   结构缺东西 / 有占位文本 / 降级留痕不一致 —— **不要交付**
    3 INPUT  路径不存在或不是任务文件夹

为什么放在运行时而不是只放测试里：慢测（逐字节基线）保证「输出没变」，但**不保证输出是
完整的**。空报告、截断报告、占位文本、降级没留痕，都能一路走到用户手里。这个脚本就是
交付前那道闸门；排盘脚本在自动任务目录模式下会自己调它，**不通过就不改名**——任务会
停在临时名上，一眼看出没交付。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

from lib import case_dir, exitcodes, product_check   # noqa: E402


def main(argv: list[str] | None = None) -> int:
    from lib import console
    console.utf8_console()

    ap = console.parser(
        "产物完整性闸门：文件齐全 / 结构完整 / 无占位文本 / 留痕自洽")
    ap.add_argument("dir", nargs="?", help="任务文件夹")
    ap.add_argument("--list", action="store_true", help="列出任务目录根下的文件夹与状态")
    ap.add_argument("--json", action="store_true", help="机读输出")
    ap.add_argument("--base", default=None, help="任务目录根（配合 --list）")
    args = console.parse(ap)

    if args.list:
        root = case_dir.cases_root(args.base)
        print(f"任务目录根: {root}")
        if not root.is_dir():
            print("（还不存在）")
            return exitcodes.OK
        for d in sorted((p for p in root.iterdir() if p.is_dir()), reverse=True):
            rep = product_check.check_case_dir(d)
            temp = "（未完成：临时名）" if case_dir.is_temp_case(d) else ""
            print(f"  [{'OK  ' if rep.ok else 'FAIL'}] {d.name}  {rep.kind}{temp}"
                  + ("" if rep.ok else f"  ← {rep.problems[0]}"))
        return exitcodes.OK

    if not args.dir:
        ap.print_usage(sys.stderr)
        print("给一个任务文件夹，或用 --list", file=sys.stderr)
        return exitcodes.INPUT

    d = Path(args.dir)
    if not d.is_dir():
        print(f"找不到任务文件夹: {d}", file=sys.stderr)
        return exitcodes.INPUT

    rep = product_check.check_case_dir(d)
    if args.json:
        print(json.dumps({"path": rep.path, "kind": rep.kind, "ok": rep.ok,
                          "problems": rep.problems, "warnings": rep.warnings,
                          "facts": rep.facts}, ensure_ascii=False, indent=2))
    else:
        print(product_check.render(rep))
    return exitcodes.OK if rep.ok else exitcodes.FAIL


if __name__ == "__main__":
    raise SystemExit(main())
