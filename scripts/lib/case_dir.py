"""任务目录协议（⑦）——每次任务一个桌面文件夹，临时名 → 信息齐后改名。

用户明定的流程（顺序不能变）：

    1. 任务一开始，先在桌面建一个**临时名**文件夹（`YY.MM.DD-未定-临时`）
    2. 本次任务的所有产物一律写进这个文件夹（排盘数据、CSV、SVG、报告…）
    3. 报告文件也写进这个文件夹
    4. **全部信息齐了、报告也生成完了**，最后一步才把文件夹改成终名
       `YY.MM.DD-<名字>-<用途>`

这个顺序有个额外好处：**跑一半失败的任务会自然停在临时名上**——目录名一眼
就能看出「这次没跑完」，不会混进一堆看起来正常的成品目录。

为什么不用工作区里的 `./astro-out/`：产物散落在工作区，换个会话就找不回来，
也没法独立交付；用户要的是「一次任务 = 桌面一个自解释的文件夹」。

桌面路径三平台：Windows `~/Desktop`（含 OneDrive 重定向）→ macOS `~/Desktop`
→ Linux `~/Desktop` / `~/桌面` → 都没有（服务器/容器）回退 `~/.astro-chart/cases/`。
可用环境变量 `ASTRO_CHART_CASES_DIR` 或 `--base` 显式覆盖（测试就用这个，避免
往真实桌面拉屎）。
"""
from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from lib.version import skill_version

__all__ = [
    "TEMP_LABEL", "TEMP_SUFFIX", "MARKER", "CASES_ENV",
    "desktop_dir", "cases_root", "sanitize", "date_prefix",
    "temp_dirname", "final_dirname", "create_temp_case", "finalize_case",
    "is_temp_case", "read_marker", "CaseFolder",
]

TEMP_LABEL = "未定"
TEMP_SUFFIX = "临时"
MARKER = ".case.json"
CASES_ENV = "ASTRO_CHART_CASES_DIR"
FALLBACK_REL = Path(".astro-chart") / "cases"

# Windows 非法文件名字符 + 控制字符
_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def desktop_dir() -> Path | None:
    """找当前平台的桌面目录；找不到返回 None（服务器/容器）。"""
    home = Path.home()
    if sys.platform == "win32":
        cands = [home / "Desktop", home / "OneDrive" / "Desktop"]
    elif sys.platform == "darwin":
        cands = [home / "Desktop"]
    else:
        cands = [home / "Desktop", home / "桌面"]        # 中文 Linux
    for c in cands:
        if c.is_dir():
            return c
    return None


def cases_root(base: str | os.PathLike | None = None) -> Path:
    """任务目录的根：显式 base > 环境变量 > 桌面 > 家目录回退。"""
    if base:
        return Path(base).expanduser()
    env = os.environ.get(CASES_ENV)
    if env:
        return Path(env).expanduser()
    d = desktop_dir()
    return d if d is not None else Path.home() / FALLBACK_REL


def sanitize(text: str) -> str:
    """把一段文字变成能当文件名/目录名的形式。"""
    s = unicodedata.normalize("NFC", str(text))
    s = _BAD.sub("-", s)
    s = re.sub(r"\s+", " ", s).strip(" .-")
    s = re.sub(r"-{2,}", "-", s)
    return s or "未命名"


def date_prefix(when: date | None = None) -> str:
    return f"{(when or date.today()):%y.%m.%d}"


def temp_dirname(when: date | None = None, label: str = TEMP_LABEL) -> str:
    return sanitize(f"{date_prefix(when)}-{label}-{TEMP_SUFFIX}")


def final_dirname(name: str, purpose: str = "", when: date | None = None) -> str:
    parts = [date_prefix(when), sanitize(name)]
    if purpose:
        parts.append(sanitize(purpose))
    return "-".join(parts)


def _unique(root: Path, stem: str) -> Path:
    """同名就加 -2 / -3，避免同一天两个任务互相覆盖。"""
    p, n = root / stem, 2
    while p.exists():
        p = root / f"{stem}-{n}"
        n += 1
    return p


@dataclass(frozen=True)
class CaseFolder:
    """一个任务文件夹。`temp=True` 表示还没拿到全部信息（没改名）。"""
    path: Path
    temp: bool
    label: str = ""

    def __fspath__(self) -> str:                        # 能直接当路径用
        return str(self.path)

    def __str__(self) -> str:
        return str(self.path)


def _write_marker(path: Path, **fields) -> None:
    data = {"skill": "astro-chart", "version": skill_version(),
            "created": datetime.now().isoformat(timespec="seconds")}
    data.update(fields)
    try:
        (path / MARKER).write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass                                            # 标记写不进去不影响出报告


def create_temp_case(base: str | os.PathLike | None = None,
                     label: str = TEMP_LABEL,
                     when: date | None = None) -> Path:
    """第 1 步：建临时名任务文件夹（`YY.MM.DD-<label>-临时`）。"""
    root = cases_root(base)
    root.mkdir(parents=True, exist_ok=True)
    p = _unique(root, temp_dirname(when, label))
    p.mkdir(parents=True)
    _write_marker(p, status="temp", label=sanitize(label))
    return p


def finalize_case(path: str | os.PathLike, name: str, purpose: str = "",
                  base: str | os.PathLike | None = None,
                  when: date | None = None) -> Path:
    """第 4 步：临时名 → 终名 `YY.MM.DD-<名字>-<用途>`；目录内文件不动。

    幂等：已经是终名的目录再调一次，直接返回原路径。
    """
    p = Path(path)
    if not p.is_dir():
        raise FileNotFoundError(f"任务文件夹不存在: {p}")
    root = Path(base) if base else p.parent
    if not is_temp_case(p) and not when:
        return p                                        # 已经不是临时名了
    when = when or _marker_date(p) or date.today()
    target = _unique(root, final_dirname(name, purpose, when))
    if target == p:
        return p
    p.rename(target)
    _write_marker(target, status="done", name=sanitize(name),
                  purpose=sanitize(purpose) if purpose else "")
    return target


def _marker_date(p: Path) -> date | None:
    """从 .case.json 的 created 里取日期；取不到就用目录 mtime。"""
    m = read_marker(p)
    for key in ("created",):
        v = m.get(key)
        if isinstance(v, str):
            try:
                return datetime.fromisoformat(v).date()
            except ValueError:
                pass
    try:
        return datetime.fromtimestamp(p.stat().st_mtime).date()
    except OSError:
        return None


def is_temp_case(path: str | os.PathLike) -> bool:
    return Path(path).name.endswith("-" + TEMP_SUFFIX)


def read_marker(path: str | os.PathLike) -> dict:
    try:
        return json.loads((Path(path) / MARKER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
