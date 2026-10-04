"""产物缓存：同一份输入（+ 同一份代码）只算一次，之后直接复用产物目录。

## 为什么要有这一层

一次排盘/流年要跑完整星历计算（三张盘 × 三年流年，每份 20–60 秒），而**同一份输入会被反复用到**：
测试里十几条用例各自都要一份「本人 2026–2028」的产物，而逐字节基线比对又必须对着**真实产物**。
不缓存就等于把同一件事算十几遍——这是本 skill 的测试从 6 分钟涨到 24 分钟的唯一原因。

六爻 skill 的做法给了方向：它把排盘产物落成 `paipan_result.json`，下游一律**读已有产物**，
并给了 `paipan.py --from-json`「从已有排盘 JSON 导入（跳过摇卦和定卦，直接标准化输出）」。
本模块把同一思路落到本 skill 的产物形态上。

## 为什么以「产物目录」为单位缓存，而不是缓存某个函数的返回值

本 skill 的产物是**一整个目录**（报告 / CSV / JSON / 分层 md / HTML / SVG），下游的报告渲染、
分层交付、产物闸门、逐字节基线全都按**文件路径**消费它。缓存目录就等于缓存了产物本身，
调用方拿到的是一个可用的目录，下游一行都不用改。

## 为什么键里必须有「源码指纹」（这条最关键）

产物是**逐字节基线**的比对对象。如果键只由输入（出生资料 + 年份）决定，那么改了报告逻辑之后
仍会命中旧产物，「输出中立性」测试就会拿旧文本冒充新结果 → **假通过**，而且是最危险的那种：
测试全绿、产物其实已经变了、用户拿到的是没验过的文本。所以键里必须包含：

- 全部输入参数（姓名/日期/时间/经纬度/时区/宫位制/年份/降级/flag）
- skill 版本（`SKILL.md` frontmatter，唯一权威）
- **参与生成的源码指纹**（`scripts/*.py` + `scripts/lib/*.py` 的 sha256）

代价是「改一行代码就全量重算」，收益是**缓存永远不可能掩盖代码改动**。这个交换是值得的：
宁可多算一次，也不许拿旧产物骗自己。

## 怎么保证不会把半成品当成命中

生成过程可能中断（崩溃、Ctrl-C、被杀）。所以**只有写全并落了 `.complete` 标记的目录才算命中**；
命中时整份复制（`copytree`）导出到调用方指定的目录，缓存本身保持只读，避免调用方把它改坏。

缓存位置：`%TEMP%/astro-chart-cache/<版本>/<键>/`（或环境变量 `$ASTRO_CHART_CACHE_DIR`）。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
SKILL_ROOT = SCRIPTS.parent
MARKER = ".complete"
RUN_FILE = "_run.json"
ENV_DIR = "ASTRO_CHART_CACHE_DIR"
#: 只统计真正影响产物的源码（改这些会让缓存失效）
CODE_GLOBS = ("*.py", "lib/*.py")


def cache_root() -> Path:
    env = os.environ.get(ENV_DIR)
    if env:
        return Path(env)
    return Path(tempfile.gettempdir()) / "astro-chart-cache" / _version()


def _version() -> str:
    try:
        sys.path.insert(0, str(SCRIPTS))
        from lib.version import skill_version
        return skill_version()
    except Exception:                              # noqa: BLE001 — 版本读不到也别挡
        return "unknown"


def code_digest() -> str:
    """参与生成的源码指纹（任何改动都会让缓存失效）。"""
    h = hashlib.sha256()
    files: list[Path] = []
    for pat in CODE_GLOBS:
        files += sorted(SCRIPTS.glob(pat))
    for p in files:
        h.update(p.name.encode("utf-8"))
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def make_key(kind: str, payload: dict) -> str:
    """输入 + 版本 + 代码指纹 → 缓存键（稳定、可复现）。"""
    blob = json.dumps({"kind": kind, "payload": payload, "version": _version(),
                       "code": code_digest()},
                      ensure_ascii=False, sort_keys=True)
    return f"{kind}-{hashlib.sha256(blob.encode('utf-8')).hexdigest()[:24]}"


def get(key: str) -> Path | None:
    """命中则返回产物目录（只读用；调用方自己决定复制还是直接读）。"""
    d = cache_root() / key
    return d if (d / MARKER).is_file() else None


def put(key: str, srcdir: str | Path, *, run_info: dict | None = None) -> Path:
    """把一份**已生成完**的产物目录存进缓存（原子：先写临时目录，再改名）。

    `run_info` 记录这次的**运行输出**（rc/stdout/stderr）——命中时必须原样重放：
    否则调用方看到的 stdout 与真跑不同（我们踩过：测试断言 stdout 里有「流年范围 2024-2024」，
    缓存命中返回「（缓存命中）」→ 冷跑全过、热跑挂 5 条）。
    """
    src = Path(srcdir)
    root = cache_root()
    root.mkdir(parents=True, exist_ok=True)
    tmp = root / f".tmp-{key}-{os.getpid()}"
    if tmp.exists():
        shutil.rmtree(tmp, ignore_errors=True)
    shutil.copytree(src, tmp)
    (tmp / RUN_FILE).write_text(json.dumps(run_info or {}, ensure_ascii=False),
                                encoding="utf-8")
    (tmp / MARKER).write_text(json.dumps(
        {"key": key, "version": _version(), "code": code_digest()},
        ensure_ascii=False), encoding="utf-8")
    final = root / key
    if final.exists():
        shutil.rmtree(final, ignore_errors=True)
    tmp.replace(final)
    return final


def materialize(key: str, dest: str | Path) -> dict | None:
    """把缓存产物复制到 `dest`；命中返回当时记录的运行信息（`{}` 表示没记录），未命中 None。"""
    hit = get(key)
    if hit is None:
        return None
    shutil.copytree(hit, Path(dest), dirs_exist_ok=True)
    run_file = hit / RUN_FILE
    if run_file.is_file():
        try:
            return json.loads(run_file.read_text(encoding="utf-8")) or {}
        except ValueError:
            return {}
    return {}
