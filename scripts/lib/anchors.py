"""锚点（v1.8.0）：知识库与产物之间的**库内指针**。

形如：
  - `NN-x.y`  第 NN 篇的第 x.y 小节（例 `09-3.3`、`02-5.6`、`07-7.6`、`04-6-6`）
  - `NN-x`    第 NN 篇的第 x 节（例 `00-3` 指总则第三节；总则按 `## 1. …` 编号）
  - `GK-nn`   格局编号（`references/格局速查.md` ↔ `lib/patterns.py`）

**为什么要有它**：知识库已经去掉了外链与来源出处（v1.8.0 口径），于是「这条结论凭什么」
只能靠库内指针回答——产物里每条结论后面写 `（锚点 09-3.3）`，读者顺着锚点就能查到判据。
所以锚点必须**指得准**：写错的锚点等于指路指到空房子，比不写更坏。本模块由
`check_release_consistency.py`（判据）与 `tests/test_anchors.py`（边界）共用，
**只有这一处实现**。

允许的写法（都指同一处）：
  `### 5.6 逐条说明` → `02-5.6`；`### 6-6 逐条说明` → `04-6-6`（两套小节编号风格都认）
"""
from __future__ import annotations

import re
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[2]
REFS_DIR = SKILL_ROOT / "references"

#: 锚点字面量：**只认点号形式** `09-3.3` / `04-6-6`（段级引用走 `resolve_section`）。
#: 为什么不要 `NN-x` 裸形式：库里到处是「`contexts.py:35-36`」「03-08 21:40」「I.17-18」这类
#: 行号区间与月-日，裸形式会把它们全判成锚点——判据宁窄勿滥，段级引用改由 `§ n` 显式表达。
ANCHOR_RE = re.compile(r"(?<![\w\-])(?:(\d{2})-(\d+)[.\-](\d+)|(GK-\d{2}))(?![0-9])")
#: 格局编号全集（与 `lib/patterns.py` 的 `_IDS` 一致，判据会互查）
GK_IDS = tuple(f"GK-{i:02d}" for i in range(1, 9))


def parse(anchor: str) -> tuple | None:
    """`"09-3.3"` → `("09", 3, 3)`；`"GK-01"` → `("GK", 1, None)`；不合法 → None。"""
    m = ANCHOR_RE.fullmatch(anchor.strip())
    if not m:
        return None
    if m.group(4):
        return ("GK", int(m.group(4)[3:]), None)
    return (m.group(1), int(m.group(2)), int(m.group(3)))


_CN_NUM = ("零", "一", "二", "三", "四", "五", "六", "七", "八", "九", "十",
           "十一", "十二")


def _ref_file(num: str) -> Path | None:
    hits = sorted(p for p in REFS_DIR.glob(f"{num}-*.md"))
    return hits[0] if hits else None


def resolve_section(num: str, sec: int, sub: int | None = None) -> bool:
    """段级解析：第 `num` 篇的 `sec` 节（`sub` 为 None 时指整节，认 `## 第X节` 与 `## x.`）。

    用于**不带点号**的引用（如规则注册表里的 `references/00-知识库总则.md § 5`）——
    它不进 `ANCHOR_RE`（那会误伤库里的行号区间与日期），只在明确写「§ n」的地方用。
    """
    f = _ref_file(f"{int(num):02d}")
    if f is None:
        return False
    if sub is not None:
        want = [f"{sec}.{sub}", f"{sec}-{sub}"]
    else:
        cn = _CN_NUM[sec] if 0 < sec < len(_CN_NUM) else ""
        want = ([f"{sec}.", f"{sec}、", f"{sec} ", f"第{cn}节"] if cn
                else [f"{sec}.", f"{sec}、", f"{sec} "])
    for ln in f.read_text(encoding="utf-8").splitlines():
        if not re.match(r"^#{2,4}\s", ln):
            continue
        title = ln.lstrip("#").strip()
        for w in want:
            if title.startswith(w) and (len(title) == len(w) or not title[len(w)].isdigit()):
                return True
    return False


def resolve(anchor: str) -> bool:
    """锚点在库里真实存在吗（判据与测试共用）。"""
    parsed = parse(anchor)
    if parsed is None:
        return False
    kind, a, b = parsed
    if kind == "GK":
        quick = REFS_DIR / "格局速查.md"
        return quick.is_file() and f"GK-{a:02d}" in quick.read_text(encoding="utf-8")
    return resolve_section(str(kind), a, b)


def problems(text: str) -> list[str]:
    """扫一段文本里的所有锚点，返回**无法解析**的那些（去重、保持出现顺序）。"""
    bad: list[str] = []
    for m in ANCHOR_RE.finditer(text):
        tok = m.group(0)
        if tok not in bad and not resolve(tok):
            bad.append(tok)
    return bad


def found(text: str) -> list[str]:
    """文本里出现的全部锚点（去重、保持顺序）。"""
    out: list[str] = []
    for m in ANCHOR_RE.finditer(text):
        if m.group(0) not in out:
            out.append(m.group(0))
    return out
