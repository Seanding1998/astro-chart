"""版本权威（①）。

**唯一权威是 `SKILL.md` frontmatter 的 `metadata.version`**——脚本、README、
CHANGELOG、`_provenance.json` 里的版本都从这一个地方取，不许各写一份。

为什么要有这个模块：文档里写死的版本号一定会在某次改动后漂移，而漂移是
静默的。`scripts/check_release_consistency.py` 靠这个函数把「权威」读出来，
再去核对其它露出版本号的位置；`scripts/release_check.py` 把它纳入发布闸门。
"""
from __future__ import annotations

import re
from pathlib import Path

from lib import SKILL_ROOT

__all__ = ["skill_version", "skill_license", "frontmatter", "VERSION_RE"]

# frontmatter 里的 version: "1.1.0" / version: 1.1.0 都认
VERSION_RE = re.compile(r'(?m)^[ \t]*version[ \t]*:[ \t]*["\']?([^"\'\s#]+)')
LICENSE_RE = re.compile(r'(?m)^[ \t]*license[ \t]*:[ \t]*["\']?([^"\'\n#]+?)["\']?[ \t]*$')


def _skill_md() -> str:
    return (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")


def frontmatter() -> str:
    """返回 SKILL.md 顶部的 `---` frontmatter 块（不含分隔线）；没有则返回空串。"""
    text = _skill_md()
    if not text.startswith("---"):
        return ""
    end = text.find("\n---", 3)
    return text[3:end] if end != -1 else ""


def skill_version() -> str:
    """SKILL.md metadata.version —— 全项目唯一版本权威。"""
    m = VERSION_RE.search(frontmatter())
    if not m:
        raise RuntimeError("SKILL.md frontmatter 里找不到 metadata.version")
    return m.group(1).strip()


def skill_license() -> str:
    m = LICENSE_RE.search(frontmatter())
    return m.group(1).strip() if m else ""
