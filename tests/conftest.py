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
    # v1.9.0：三张参照盘换成**合成**出生资料（真实资料已从仓库与历史清除）。
    # 保留 本人/叶/张 作为匿名标签（不是真名）；日期/时间/城市/经纬度均为虚构。
    "本人": ["--name", "本人", "--date", "1990-01-20", "--time", "09:20",
             "--lat", "34.7466", "--lng", "113.6254",
             "--tz", "Asia/Shanghai", "--city", "郑州", "--nation", "CN"],
    "叶": ["--name", "叶", "--date", "1985-11-03", "--time", "22:45",
           "--lat", "30.6598", "--lng", "104.0633",
           "--tz", "Asia/Shanghai", "--city", "成都", "--nation", "CN"],
    "张": ["--name", "张", "--date", "2000-04-22", "--time", "21:30",
           "--lat", "23.1291", "--lng", "113.2644",
           "--tz", "Asia/Shanghai", "--city", "广州", "--nation", "CN"],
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


def cached_run(kind: str, argv: list[str], outdir, key_payload: dict,
               timeout: int = 900):
    """跑脚本，但先查**产物缓存**：同一输入 + 同一份代码只算一次（见 `lib/product_cache.py`）。

    为什么需要它：一次流年要跑完整星历计算（20–60 秒），而同一份输入在本套测试里会被反复用到
    （十几条用例各要一份「本人 2026–2028」）。不缓存就是把同一件事算十几遍。

    `key_payload` 必须**完整**描述这份产物的输入（姓名/日期/时间/经纬度/时区/年区间/相关 flag），
    否则不同输入的产物会串味。缓存键里还含源码指纹，所以改了代码一定会重算。
    """
    import sys as _sys

    _sys.path.insert(0, str(SKILL_ROOT / "scripts"))
    from lib import product_cache

    key = product_cache.make_key(kind, key_payload)
    hit = product_cache.materialize(key, outdir)
    if hit is not None:
        # 命中时**连运行输出一起重放**，调用方看到的 rc/stdout/stderr 与真跑一致
        return subprocess.CompletedProcess([str(PY)] + argv, hit.get("rc", 0),
                                           stdout=hit.get("stdout", ""),
                                           stderr=hit.get("stderr", ""))
    r = run(argv, timeout=timeout)
    if r.returncode == 0:
        product_cache.put(key, outdir, run_info={"rc": r.returncode,
                                                 "stdout": r.stdout,
                                                 "stderr": r.stderr})
    return r


CHIRON_RE = re.compile(r"凯龙")
CHIRON_KEYS = ("凯龙",)


def strip_chiron_lines(text: str) -> list[str]:
    """**只**去掉含「凯龙」的行——不要再顺手剔除别的行。

    历史教训（v1.1.0 修）：上一版把「（本月另有 N 条日月水金细碎相位，见 CSV）」这类
    计数行也一并剔除了，理由写成「凯龙事件时刻挪动会让同月多/少一条」。但那一行统计的
    是**日月水金**的细碎相位，与凯龙无关：实测三盘 × 36 个月共 **108 行全部逐字一致**。
    也就是说，这个「顺手豁免」白送了 108 行不受输出中立性保护——正是「整行剔除会把
    回归藏起来」的活标本。

    凯龙本身的波动改由 `test_chiron_exemption_is_bounded` **有界**看守：凯龙行数不许
    自由漂移。
    """
    return [line for line in text.splitlines() if not CHIRON_RE.search(line)]


def count_chiron_lines(text: str) -> int:
    return sum(1 for line in text.splitlines() if CHIRON_RE.search(line))


def diff_lines(a: list[str], b: list[str]) -> list[str]:
    import difflib
    return [l for l in difflib.unified_diff(a, b, lineterm="", n=0)
            if l[:1] in "+-" and l[:3] not in ("+++", "---")]
