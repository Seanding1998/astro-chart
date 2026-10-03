"""控制台出口统一（⑧ 从 liuyao 移植）：Windows GBK 控制台会把中文输出变成乱码或
`UnicodeEncodeError`，看起来像「脚本异常」，实际只是编码。

上一版的实测缺口：`scripts/` 与 `scripts/lib/` 里 `reconfigure` / `chcp` /
`PYTHONIOENCODING` 命中数为 **0**，而 `preflight.py` 等会打印中文步骤名——在 GBK
控制台上正是 liuyao 修过的那个坑。

用法（每个入口脚本 `main()` 的第一行）：

    from lib import console
    def main() -> int:
        console.utf8_console()
        ...

另外提供 `parser()`：统一把 argparse 的用法错误收敛到 `exitcodes.INPUT`（3），
避免与 `exitcodes.ENV`（2）撞码。
"""
from __future__ import annotations

import argparse
import sys

from lib import exitcodes

__all__ = ["utf8_console", "parser", "parse", "fail"]


def utf8_console() -> None:
    """Windows 上把 stdout/stderr 切到 UTF-8。其它平台什么都不做。

    注意：只在确实是文本流时才 reconfigure（pytest 捕获、重定向到管道等场景下
    某些对象没有这个方法）。
    """
    if sys.platform != "win32":
        return
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8")
        except (ValueError, OSError):
            pass                    # 已经是 UTF-8 或被外部接管，不致命


def parser(description: str, **kwargs) -> argparse.ArgumentParser:
    """统一风格的参数解析器：用法错误走 exitcodes.INPUT 而不是 argparse 默认的 2。"""
    kwargs.setdefault("formatter_class", argparse.RawDescriptionHelpFormatter)
    kwargs.setdefault("exit_on_error", False)
    return argparse.ArgumentParser(description=description, **kwargs)


def parse(ap: argparse.ArgumentParser, argv: list[str] | None = None):
    """解析参数；**任何用法错误都收敛到 `exitcodes.INPUT`（3）**，返回 Namespace。

    为什么不能直接 `ap.parse_args()`：argparse 的用法错误固定 exit 2，而本项目 2 的语义是
    `ENV`（环境没就绪）。两者撞码时 agent 会把「参数写错」当成「该跑 setup.py」。
    这里把三条路径都收干净（终审实测的教训：原先只处理了 ArgumentError，于是
    「缺必填参数」「ap.error()」两条路径仍然给出 2 或裸 traceback）：

    - `ArgumentError`（`exit_on_error=False` 时抛出）→ INPUT
    - `SystemExit(非 0)`（argparse 的 `error()` / 缺必填参数）→ INPUT
    - `SystemExit(0)`（`--help`）→ 原样放行
    """
    try:
        return ap.parse_args(argv)
    except SystemExit as exc:                    # error() / --help 都走这里
        code = exc.code if isinstance(exc.code, int) else 1
        if code == 0:
            raise                                # --help / --version：正常退出
        ap.print_usage(sys.stderr)
        print(f"{ap.prog}: 参数不对（用法见上）", file=sys.stderr)
        raise SystemExit(exitcodes.INPUT) from None
    except argparse.ArgumentError as exc:
        ap.print_usage(sys.stderr)
        print(f"{ap.prog}: 参数错误：{exc}", file=sys.stderr)
        raise SystemExit(exitcodes.INPUT) from exc


def fail(code: int, message: str) -> int:
    """打印一句人话（附带该码的 agent 动作）并返回退出码。"""
    print(message, file=sys.stderr)
    action = exitcodes.AGENT_ACTION.get(code)
    if action and code != exitcodes.OK:
        print(f"[{exitcodes.describe(code)}] agent 动作：{action}", file=sys.stderr)
    return code
