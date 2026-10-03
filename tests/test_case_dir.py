"""⑦ 任务目录协议：桌面临时文件夹 → 产物 → 报告 → 改名。

用户明定的流程（顺序不能变）：
1. 任务一开始先在桌面建**临时名**文件夹；
2. 所有产物写进这个文件夹；
3. 报告也写进这个文件夹；
4. 全部信息齐了、报告生成完了，**最后一步**才改成终名。

这里测三件事：
- 协议本身（命名格式、标记文件、改名、重名不覆盖、临时名可识别）；
- 排盘脚本真的走了这套（不给 --outdir 时不往工作区写，最后目录已改名）；
- agent 手工流程可用（case.py new → 干活 → case.py rename）。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from conftest import CHART_CMDS, run          # noqa: E402

from lib import case_dir                       # noqa: E402  —— conftest 已把 scripts 塞进 sys.path

TEMP_RE = re.compile(r"^\d{2}\.\d{2}\.\d{2}-未定-临时$")


# ---------------------------------------------------------------- 协议本身

def test_temp_name_format():
    assert TEMP_RE.match(case_dir.temp_dirname()), case_dir.temp_dirname()


def test_final_name_format():
    assert case_dir.final_dirname("张三", "流年2026-2028") == \
        f"{case_dir.date_prefix()}-张三-流年2026-2028"
    # 没有用途时不留下多余连字符
    assert case_dir.final_dirname("张三") == f"{case_dir.date_prefix()}-张三"


def test_temp_then_rename(tmp_path):
    p = case_dir.create_temp_case(base=tmp_path, label="张三")
    assert case_dir.is_temp_case(p), p.name
    assert (p / case_dir.MARKER).is_file()
    assert case_dir.read_marker(p)["status"] == "temp"

    fin = case_dir.finalize_case(p, "张三", "流年2026-2028", base=tmp_path)
    assert not case_dir.is_temp_case(fin), fin.name
    assert fin.name.endswith("-张三-流年2026-2028")
    assert not p.exists(), "临时目录应该已经不在了（是改名不是复制）"
    assert case_dir.read_marker(fin)["status"] == "done"


def test_rename_keeps_files(tmp_path):
    p = case_dir.create_temp_case(base=tmp_path)
    (p / "完整报告.txt").write_text("x", encoding="utf-8")
    fin = case_dir.finalize_case(p, "叶", "合盘", base=tmp_path)
    assert (fin / "完整报告.txt").read_text(encoding="utf-8") == "x"


def test_second_task_same_day_does_not_collide(tmp_path):
    a = case_dir.create_temp_case(base=tmp_path)
    b = case_dir.create_temp_case(base=tmp_path)
    assert a != b
    fa = case_dir.finalize_case(a, "张三", "本命盘", base=tmp_path)
    fb = case_dir.finalize_case(b, "张三", "本命盘", base=tmp_path)
    assert fa != fb and fa.is_dir() and fb.is_dir()


def test_finalize_is_idempotent(tmp_path):
    p = case_dir.create_temp_case(base=tmp_path)
    fin = case_dir.finalize_case(p, "张三", "本命盘", base=tmp_path)
    again = case_dir.finalize_case(fin, "张三", "本命盘", base=tmp_path)
    assert again == fin, "已经是终名就不该再改名"


def test_sanitize_strips_windows_illegal_chars():
    assert case_dir.sanitize('张三/李四:流年*2026?') == "张三-李四-流年-2026"
    assert case_dir.sanitize("   ") == "未命名"
    assert case_dir.sanitize("a\\b|c") == "a-b-c"


def test_cases_root_prefers_explicit_base(tmp_path):
    assert case_dir.cases_root(tmp_path) == tmp_path


def test_cases_root_env_override(tmp_path, monkeypatch):
    monkeypatch.setenv(case_dir.CASES_ENV, str(tmp_path / "from-env"))
    assert case_dir.cases_root() == tmp_path / "from-env"


def test_cases_root_falls_back_without_desktop(monkeypatch, tmp_path):
    """没有桌面（服务器/容器）时回退到 ~/.astro-chart/cases，不污染工作区。"""
    monkeypatch.delenv(case_dir.CASES_ENV, raising=False)
    monkeypatch.setattr(case_dir, "desktop_dir", lambda: None)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    root = case_dir.cases_root()
    assert root == tmp_path / ".astro-chart" / "cases"


# ------------------------------------------------- 脚本真的走了这套（集成）

@pytest.mark.slow
def test_chart_without_outdir_creates_and_renames_case(tmp_path):
    cases = tmp_path / "case root"
    r = run(["scripts/chart.py"] + CHART_CMDS["张"], env={case_dir.CASES_ENV: str(cases)})
    assert r.returncode == 0, r.stderr[-2000:]

    dirs = [d for d in cases.iterdir() if d.is_dir()]
    assert len(dirs) == 1, [d.name for d in dirs]
    fin = dirs[0]
    assert not case_dir.is_temp_case(fin), f"跑完了还叫临时名: {fin.name}"
    assert fin.name.endswith("-张-本命盘"), fin.name
    assert (fin / "张_params.json").is_file()
    assert (fin / "张_report.txt").is_file()
    assert "已改名" in r.stdout


@pytest.mark.slow
def test_chart_with_outdir_does_not_touch_cases_root(tmp_path):
    cases = tmp_path / "case root"
    out = tmp_path / "explicit"
    r = run(["scripts/chart.py"] + CHART_CMDS["张"] + ["--outdir", str(out)],
            env={case_dir.CASES_ENV: str(cases)})
    assert r.returncode == 0, r.stderr[-2000:]
    assert (out / "张_params.json").is_file()
    assert not cases.exists(), "显式给了 --outdir 就不该再建任务文件夹"


# ------------------------------------------- agent 手工流程（case.py CLI）

def test_case_cli_new_and_rename(tmp_path):
    r = run(["scripts/case.py", "new", "--base", str(tmp_path),
             "--date", "2026-10-03"])
    assert r.returncode == 0, r.stderr
    temp = Path(r.stdout.strip().splitlines()[-1])
    assert temp.name == "26.10.03-未定-临时" and temp.is_dir()

    (temp / "分析.md").write_text("笔记", encoding="utf-8")
    r2 = run(["scripts/case.py", "rename", str(temp), "--name", "张三",
              "--purpose", "流年2026-2028", "--base", str(tmp_path)])
    assert r2.returncode == 0, r2.stderr
    fin = Path(r2.stdout.strip().splitlines()[-1])
    assert fin.name == "26.10.03-张三-流年2026-2028"
    assert (fin / "分析.md").is_file()
    assert not temp.exists()


def test_case_cli_rename_rejects_missing_dir(tmp_path):
    from lib import exitcodes
    r = run(["scripts/case.py", "rename", str(tmp_path / "nope"), "--name", "张三",
             "--base", str(tmp_path)])
    assert r.returncode == exitcodes.INPUT == 3


def test_case_cli_list_marks_unfinished(tmp_path):
    case_dir.create_temp_case(base=tmp_path)
    r = run(["scripts/case.py", "list", "--base", str(tmp_path)])
    assert r.returncode == 0, r.stderr
    assert "未完成" in r.stdout


def test_case_cli_path_is_cases_root(tmp_path):
    r = run(["scripts/case.py", "path", "--base", str(tmp_path)])
    assert r.returncode == 0 and Path(r.stdout.strip()) == tmp_path
