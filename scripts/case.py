#!/usr/bin/env python3
"""任务目录协议 CLI（⑦）：建临时文件夹 → 干活 → 最后改名。

给 agent 用的手把手流程：

    # 1. 任务开始，先建临时文件夹（把路径记下来，后面的 --outdir 都用它）
    python scripts/case.py new
    → C:\\Users\\<你>\\Desktop\\26.10.03-未定-临时

    # 2. 所有排盘/报告都写进这个文件夹
    python scripts/forecast.py ... --outdir "<上面的路径>"

    # 3. 信息齐了、报告也生成完了，最后一步改名
    python scripts/case.py rename "<上面的路径>" --name 张三 --purpose 流年2026-2028
    → C:\\Users\\<你>\\Desktop\\26.10.03-张三-流年2026-2028

排盘脚本（chart / forecast / synastry）在**不给 --outdir** 时会自动走这套：
自己建临时目录、产物全写进去、报告写完后再自动改名。只有你想接管命名或
复用已有目录时才需要手工调 `case.py`。

子命令:
    new                        建临时任务文件夹，打印路径
    rename <dir> --name ...    改名（终名 = YY.MM.DD-<名字>-<用途>）
    list                       列出任务文件夹（临时名会标出来）
    path                       打印任务目录根（桌面或回退目录）
    show <dir>                 打印该文件夹的 .case.json 与文件清单

退出码: 0 正常 / 3 参数或路径有问题（INPUT，见 lib/exitcodes.py）。
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

from lib import case_dir                                    # noqa: E402
from lib import console, exitcodes                          # noqa: E402


def _parse_date(s: str | None):
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except ValueError:
        print(f"日期要写 YYYY-MM-DD，收到: {s}", file=sys.stderr)
        raise SystemExit(exitcodes.INPUT) from None


def cmd_new(args) -> int:
    p = case_dir.create_temp_case(base=args.base, label=args.label,
                                  when=_parse_date(args.date))
    print(p)
    return 0


def cmd_rename(args) -> int:
    src = Path(args.dir)
    if not src.is_dir():
        print(f"找不到任务文件夹: {src}", file=sys.stderr)
        return exitcodes.INPUT
    if not args.name:
        print("必须给 --name（文件夹终名要用）", file=sys.stderr)
        return exitcodes.INPUT
    p = case_dir.finalize_case(src, args.name, args.purpose or "",
                               base=args.base, when=_parse_date(args.date))
    if p == src:
        print(f"没有改名（已经是终名或目录未变）: {p}", file=sys.stderr)
    print(p)
    return 0


def cmd_path(args) -> int:
    print(case_dir.cases_root(args.base))
    return 0


def cmd_list(args) -> int:
    root = case_dir.cases_root(args.base)
    print(f"任务目录根: {root}")
    if not root.is_dir():
        print("（还不存在）")
        return 0
    dirs = sorted((d for d in root.iterdir() if d.is_dir()), reverse=True)
    if not dirs:
        print("（空）")
        return 0
    for d in dirs:
        mark = "  ← 未完成（临时名）" if case_dir.is_temp_case(d) else ""
        n = sum(1 for _ in d.iterdir())
        print(f"  {d.name}    {n} 个文件{mark}")
    return 0


def cmd_show(args) -> int:
    d = Path(args.dir)
    if not d.is_dir():
        print(f"找不到: {d}", file=sys.stderr)
        return exitcodes.INPUT
    import json
    print(json.dumps(case_dir.read_marker(d), ensure_ascii=False, indent=2))
    for f in sorted(d.iterdir()):
        size = f.stat().st_size if f.is_file() else 0
        print(f"  {size:>9}  {f.name}")
    return 0


def main(argv: list[str] | None = None) -> int:
    from lib import console
    console.utf8_console()
    ap = console.parser(
        "任务目录协议：桌面临时文件夹 → 产物 → 报告 → 改名")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_new = sub.add_parser("new", help="建临时任务文件夹")
    p_new.add_argument("--label", default=case_dir.TEMP_LABEL,
                       help="临时名里的占位标签（默认「未定」）")
    p_new.add_argument("--date", default=None, help="覆盖日期前缀 YYYY-MM-DD")
    p_new.add_argument("--base", default=None, help="任务目录根（默认桌面）")
    p_new.set_defaults(func=cmd_new)

    p_ren = sub.add_parser("rename", help="临时名 → 终名")
    p_ren.add_argument("dir")
    p_ren.add_argument("--name", default=None, help="名字（人的称呼）")
    p_ren.add_argument("--purpose", default="", help="用途，如「流年2026-2028」")
    p_ren.add_argument("--date", default=None, help="覆盖日期前缀 YYYY-MM-DD")
    p_ren.add_argument("--base", default=None)
    p_ren.set_defaults(func=cmd_rename)

    p_path = sub.add_parser("path", help="打印任务目录根")
    p_path.add_argument("--base", default=None)
    p_path.set_defaults(func=cmd_path)

    p_list = sub.add_parser("list", help="列出任务文件夹")
    p_list.add_argument("--base", default=None)
    p_list.set_defaults(func=cmd_list)

    p_show = sub.add_parser("show", help="打印任务文件夹的标记与文件清单")
    p_show.add_argument("dir")
    p_show.set_defaults(func=cmd_show)

    args = console.parse(ap, argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
