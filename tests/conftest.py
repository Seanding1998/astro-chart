"""pytest 公共装置。

跑法（必须用 skill 自己的 venv）：
    cd <skill>
    venv/Scripts/python.exe -m pytest tests -q
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parent
SKILL_ROOT = TESTS_DIR.parent
SCRIPTS = SKILL_ROOT / "scripts"
PY = Path(sys.executable)

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

CHART_CMDS = {
    "本人": ["--name", "本人", "--date", "1990-01-20", "--time", "12:07",
             "--lat", "34.7466", "--lng", "113.6254",
             "--tz", "Asia/Shanghai", "--city", "彭泽", "--nation", "CN"],
    "叶": ["--name", "叶", "--date", "1985-11-03", "--time", "20:15",
           "--lat", "30.6598", "--lng", "104.0633",
           "--tz", "Asia/Shanghai", "--city", "桐庐", "--nation", "CN"],
    "张": ["--name", "张", "--date", "2000-04-22", "--time", "21:18",
           "--lat", "23.1291", "--lng", "113.2644",
           "--tz", "Asia/Shanghai", "--city", "鄱阳", "--nation", "CN"],
}


@pytest.fixture(scope="session")
def baseline() -> dict:
    return json.loads((TESTS_DIR / "baseline.json").read_text(encoding="utf-8"))


def run(args: list[str], timeout: int = 900, env: dict | None = None) -> subprocess.CompletedProcess:
    """跑一个脚本。env 用于给子进程加环境变量（如把任务目录根指到 tmp_path）。"""
    e = {**os.environ, **env} if env else None
    return subprocess.run([str(PY)] + args, cwd=SKILL_ROOT,
                          capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout,
                          env=e)


CHIRON_RE = re.compile(r"凯龙")
# 报告里凡是带凯龙的整行都允许变（凯龙换过数据源）
CHIRON_KEYS = ("凯龙",)


def strip_chiron_lines(text: str) -> list[str]:
    """去掉含「凯龙」的行、以及「本月另有 N 条…」这种计数行。

    计数行会因为凯龙事件时刻挪动而变（同月多一条/少一条），属于已知且
    可解释的变化，不算破坏中立性。
    """
    keep = []
    for line in text.splitlines():
        if CHIRON_RE.search(line):
            continue
        if "本月另有" in line:
            continue
        keep.append(line)
    return keep


def diff_lines(a: list[str], b: list[str]) -> list[str]:
    import difflib
    return [l for l in difflib.unified_diff(a, b, lineterm="", n=0)
            if l[:1] in "+-" and l[:3] not in ("+++", "---")]
