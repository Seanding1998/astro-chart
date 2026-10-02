"""astro-chart 内部库层。

设计约定（B6）：
- `lib/` 只放数值与渲染逻辑，不放 CLI 参数解析。
- `scripts/` 下的入口脚本用 `_bootstrap()` 把 `scripts/` 塞进 sys.path 后
  再 `from lib import ...`，这样脚本既能直接 `python scripts/forecast.py` 跑，
  也能被 pytest 导入。
"""
from __future__ import annotations

import sys
from pathlib import Path

__all__ = ["bootstrap", "SCRIPTS_DIR", "SKILL_ROOT"]

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
SKILL_ROOT = SCRIPTS_DIR.parent


def bootstrap() -> None:
    """把 scripts/ 加入 sys.path，使 `from lib import ...` 在直接运行时也成立。"""
    s = str(SCRIPTS_DIR)
    if s not in sys.path:
        sys.path.insert(0, s)
