#!/usr/bin/env python3
"""产物完整性闸门 CLI（⑧ 交付前自检）。

    venv/Scripts/python.exe scripts/product_check.py <产物目录>
    venv/Scripts/python.exe scripts/product_check.py <产物目录> --json

退出码（见 `lib/exitcodes.py`）：
    0 OK     产物完整
    1 FAIL   结构缺东西 / 有占位文本 / 降级留痕不一致 —— **不要交付**
    3 INPUT  路径不存在

为什么放在运行时而不是只放测试里：慢测（逐字节基线）保证「输出没变」，但**不保证输出是
完整的**。空报告、截断报告、占位文本、降级没留痕，都能一路走到用户手里。这个脚本就是
交付前那道闸门；排盘脚本在自己写完产物后会调它，**不通过就以退出码 1 结束**。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

from lib import exitcodes, product_check   # noqa: E402


def main(argv: list[str] | None = None) -> int:
    from lib import console
    console.utf8_console()

    ap = console.parser(
        "产物完整性闸门：文件齐全 / 结构完整 / 无占位文本 / 留痕自洽")
    ap.add_argument("dir", nargs="?", help="产物目录")
    ap.add_argument("--json", action="store_true", help="机读输出")
    ap.add_argument("--stage", choices=("draft","delivery"), default="delivery", help="默认执行正式交付检查")
    args = console.parse(ap)

    if not args.dir:
        ap.print_usage(sys.stderr)
        print("给一个产物目录", file=sys.stderr)
        return exitcodes.INPUT

    d = Path(args.dir)
    if not d.is_dir():
        print(f"找不到产物目录: {d}", file=sys.stderr)
        return exitcodes.INPUT

    rep = product_check.check_products(d, stage=args.stage)
    if args.json:
        print(json.dumps({"path": rep.path, "kind": rep.kind, "ok": rep.ok,
                          "problems": rep.problems, "warnings": rep.warnings,
                          "facts": rep.facts}, ensure_ascii=False, indent=2))
    else:
        print(product_check.render(rep))
    return exitcodes.OK if rep.ok else exitcodes.FAIL


if __name__ == "__main__":
    raise SystemExit(main())
