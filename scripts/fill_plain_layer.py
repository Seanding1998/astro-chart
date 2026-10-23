"""把 LLM 改写的「AI解读」安全写进 `06-断语与解读.md` 的槽位（v1.8.6 / 子代理实跑 B6·B8 的治本件）。

## 为什么要有它

子代理实跑时为了改 06 自己写了 `_分析/_extract.py`、`_rewrite06.py`，并在交付目录留下
`06-断语与解读.md.bak`——**交付目录卫生没有规则，agent 只能自己造流程**。这个脚本把这件事
变成一条命令：写槽位 → 备份到 `_scratch/` → 立刻回显判据结论 → 自动重渲染。

## 用法

```
venv/Scripts/python.exe scripts/fill_plain_layer.py --outdir <产物目录> --topic 求财 --from 改写.md
venv/Scripts/python.exe scripts/fill_plain_layer.py --outdir <产物目录> --topic 求财 --list
```

- `--from`：改写文本（纯文本或 md 均可；**只取正文**，不写进脚本生成的底稿区）
- `--list`：列出 06 里各主题的槽位状态（已改写 / 仍是槽位），不写盘
- `--force`：该主题已经改写过了，仍要覆盖（默认拒绝）
- `--no-republish`：不自动跑 `--republish-layers`（默认会跑）

退出码：0 成功；3（`exitcodes.INPUT`）用法/前置条件不满足（主题不存在、槽位已填、06 读不到）；
1（`exitcodes.FAIL`）重渲染失败。
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from lib import exitcodes  # noqa: E402

STEP06 = "06-断语与解读.md"
SCRATCH = "_scratch"
SLOT_RE = re.compile(r"^\s*\*\*(?:AI解读|人话解读)\*\*：\s*⛔\s*待\s*(?:agent|LLM)")


def _topics() -> list[str]:
    """可改写的主题名（与 `lib.verdicts.TOPICS` 同源）。"""
    from lib import verdicts
    return [t.name for t in verdicts.TOPICS]


def _section_bounds(text: str, topic: str) -> tuple[int, int] | None:
    """`### <主题>` 小节的 [起, 止) 行区间。"""
    lines = text.splitlines(keepends=True)
    start = None
    for i, ln in enumerate(lines):
        if ln.strip() == f"### {topic}":
            start = i
            break
    if start is None:
        return None
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if lines[j].startswith("### ") or lines[j].startswith("## "):
            end = j
            break
    return start, end


def _slot_line(lines: list[str], start: int, end: int) -> int | None:
    for i in range(start, end):
        if SLOT_RE.match(lines[i]):
            return i
    return None


def cmd_list(outdir: Path) -> int:
    p = outdir / STEP06
    if not p.is_file():
        print(f"✗ 找不到 {p}", file=sys.stderr)
        return exitcodes.INPUT
    text = p.read_text(encoding="utf-8")
    print(f"{STEP06} 槽位状态：")
    for topic in _topics():
        b = _section_bounds(text, topic)
        if not b:
            print(f"  {topic:<12} 没有这一节（本产物可能不出该主题断语）")
            continue
        i = _slot_line(text.splitlines(keepends=True), *b)
        print(f"  {topic:<12} {'仍待改写（槽位）' if i is not None else '已改写'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="把改写文本写进 06 的 AI解读槽位（只改槽位，不碰底稿）")
    ap.add_argument("--outdir", required=True, help="产物目录")
    ap.add_argument("--topic", help="主题名（如 求财、事业、自身与性情）")
    ap.add_argument("--from", dest="src", help="改写文本文件（只有它的正文会被写入）")
    ap.add_argument("--list", action="store_true", help="只列出各主题槽位状态")
    ap.add_argument("--force", action="store_true", help="该主题已改写也覆盖")
    ap.add_argument("--no-republish", action="store_true", help="不自动跑 --republish-layers")
    args = ap.parse_args(argv)

    outdir = Path(args.outdir)
    if args.list:
        return cmd_list(outdir)
    if not args.topic or not args.src:
        print("✗ 需要 --topic 与 --from（或 --list）", file=sys.stderr)
        return exitcodes.INPUT

    p = outdir / STEP06
    if not p.is_file():
        print(f"✗ 找不到 {p}", file=sys.stderr)
        return exitcodes.INPUT
    src = Path(args.src)
    if not src.is_file():
        print(f"✗ 找不到改写文本 {src}", file=sys.stderr)
        return exitcodes.INPUT

    topics = _topics()
    if args.topic not in topics:
        print(f"✗ 主题「{args.topic}」不在可改写清单里：{'、'.join(topics)}", file=sys.stderr)
        return exitcodes.INPUT

    text = p.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    b = _section_bounds(text, args.topic)
    if not b:
        print(f"✗ 06 里没有「### {args.topic}」小节", file=sys.stderr)
        return exitcodes.INPUT
    i = _slot_line(lines, *b)
    if i is None:
        if not args.force:
            print(f"✗ 「{args.topic}」已经改写过了（要覆盖请加 --force）", file=sys.stderr)
            return exitcodes.INPUT
        # `--force`：找到现有的「**AI解读**：」（或旧标签「**人话解读**：」）字段行，把它后面的旧正文删掉再写新的
        # （`_slot_line()` 只认槽位标记，所以这里必须另找字段行——否则 i 会是 None）
        i = next((k for k in range(b[0], b[1])
                  if lines[k].lstrip().startswith(("**AI解读**：", "**人话解读**："))), None)
        if i is None:
            print(f"✗ 「{args.topic}」小节里连「**AI解读**：」字段都没有，请人工检查 06",
                  file=sys.stderr)
            return exitcodes.INPUT
        j = i + 1
        while j < b[1] and not lines[j].lstrip().startswith(("**", "####", ">", "###")):
            j += 1
        del lines[i + 1:j]
    body = src.read_text(encoding="utf-8").strip()
    if not body:
        print("✗ 改写文本是空的", file=sys.stderr)
        return exitcodes.INPUT
    # 写进槽位：**保留「**AI解读**：」字段标记**（回归子代理实测：把标记一起替换掉，
    # 判据就再也认不出这张卡 → 人话层判据短路空跑，`--force` 也找不到字段行）
    lines[i] = "**AI解读**：" + body + "\n"

    # 备份到 `_scratch/`（**不往交付目录留 `.bak`**——闸门会拦）
    scratch = outdir / SCRATCH
    scratch.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = scratch / f"{STEP06}.{stamp}.bak"
    shutil.copy2(p, backup)
    p.write_text("".join(lines), encoding="utf-8")
    print(f"✔ 已写入「{args.topic}」的人话层（备份：{backup.relative_to(outdir)}）")

    # 立刻回显判据结论（写错能马上看见）
    try:
        from lib import report_render
        errs, warns = report_render._validate_plain_layer({"md_full": {"06": p.read_text(encoding="utf-8")}})
        for e in errs:
            print(f"  ❌ {e}")
        for w in warns:
            print(f"  ⚠ {w}")
        if not errs and not warns:
            print("  ✔ 人话层判据：通过")
    except Exception as exc:                                   # noqa: BLE001
        print(f"  （判据没跑起来：{type(exc).__name__}: {exc}）")

    if not args.no_republish:
        r = subprocess.run([sys.executable, str(ROOT / "generate_report.py"),
                            "--outdir", str(outdir), "--republish-layers"],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace")
        tail = [x for x in (r.stdout or "").splitlines() if x.strip()][-1:] or [""]
        print(f"  重渲染 exit={r.returncode}：{tail[0].strip()[:100]}")
        if r.returncode != 0:
            # v1.8.8（验收跑盘实测）：`exitcodes` 只有 OK/FAIL/ENV/INPUT，
            # 原来写 `exitcodes.VERIFY` → AttributeError，工具有时崩在最后一步
            return exitcodes.FAIL
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
