"""Markdown 表格（生成端统一出口，v1.8.3）。

**为什么要这个**：事实层的表以前是「空格对齐的定宽文本」（为纯文本报告设计），HTML 里只能整块塞进
`<pre>`，看起来就是没排版。改成 Markdown 竖线表之后，同一份结构化行同时喂给 **md / 纯文本报告 /
HTML** 三处——HTML 渲染器本来就会把 `| … |` 渲染成 `<table>`。

**为什么还要自己补列宽**：`完整报告.txt` 是给人用等宽字体读的，Markdown 表格若不对齐会很难看。
这里按**显示宽度**（CJK/全角算 2）补齐，所以竖线表在等宽字体下也是齐的。

用法：
    from lib.mdtable import table
    L += table(["宫", "宫头", "古典主星"], [[1, "金牛", "金星"], ...])
"""
from __future__ import annotations

import re
import unicodedata


def width(s: str) -> int:
    """显示宽度：CJK/全角算 2，其余算 1（等宽字体下的对齐依据）。"""
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in s)


def _pad(s: str, w: int, align: str = "<") -> str:
    gap = max(0, w - width(s))
    if align == ">":
        return " " * gap + s
    if align == "^":
        left = gap // 2
        return " " * left + s + " " * (gap - left)
    return s + " " * gap


def cell(v: object) -> str:
    """单元格文本：转义竖线（否则表格会被撑破），换行折成空格。"""
    s = str(v).replace("|", "\\|").replace("\n", " ").strip()
    return s


def table(headers: list[object], rows: list[list[object]], *,
          align: list[str] | None = None, indent: str = "") -> list[str]:
    """Markdown 表格（表头 + 分隔行 + 数据行），列宽按显示宽度补齐。

    - `align`：每列对齐（`<`／`>`／`^`），默认左对齐
    - 空行会被规整成 `—`（库里既有约定：空单元格用破折号，`references_hygiene` 会查）
    """
    head = [cell(h) for h in headers]
    body = [[(cell(c) if str(c).strip() else "—") for c in r] for r in rows]
    ncol = len(head)
    for r in body:                                   # 容错：行短了补空，长了截断
        r += ["—"] * (ncol - len(r))
    al = (align or ["<"] * ncol) + ["<"] * ncol
    widths = [max(width(head[i]), *(width(r[i]) for r in body)) if body else width(head[i])
              for i in range(ncol)]
    out = [indent + "| " + " | ".join(_pad(head[i], widths[i], "^") for i in range(ncol)) + " |",
           indent + "|" + "|".join("-" * (widths[i] + 2) for i in range(ncol)) + "|"]
    for r in body:
        out.append(indent + "| " + " | ".join(_pad(r[i], widths[i], al[i]) for i in range(ncol)) + " |")
    return out


def strip_pipes(s: str) -> str:
    """把历史遗留的竖线转义还原（测试/文本核对时用）。"""
    return s.replace("\\|", "|")


__all__ = ["table", "cell", "width", "_pad", "strip_pipes"]
