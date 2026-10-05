"""v1.8.6：把「文档里的产物名」锁成测试判据（回归子代理实测的 exit 3 就是这类漂移）。

实际写盘名带盘名前缀：`<盘名>_params.json` / `<盘名>_report.md` / `<盘名>_llm_report.md` /
`<盘名>_本命盘.svg`。文档里**当文件名用**的地方必须带前缀，否则读者照字面拼路径就会撞 exit 3。
"""
from __future__ import annotations

from pathlib import Path

SK = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (SK / rel).read_text(encoding="utf-8")


def test_skill_artifact_list_uses_stem_prefix():
    skill = _read("SKILL.md")
    # 第 3 层的「产出五个文件」清单
    assert "产出**五个**文件：`<盘名>_params.json`" in skill
    assert "`<盘名>_report.md`（中文报告）" in skill
    # 第 4 层用法与「降级占位 vs 完整参数」的区分
    assert "verify.py <盘名>_params.json" in skill
    assert "chart.py` 产出的 `<盘名>_params.json`" in skill
    # 顶部产出框图
    assert "产出 <盘名>_params.json" in skill


def test_readme_artifact_table_uses_stem_prefix():
    readme = _read("README.md")
    assert "| `<盘名>_params.json` |" in readme
    assert "产出 `<盘名>_report.md`" in readme


def test_verify_points_out_the_stem_prefix_when_given_bare_name():
    """拿到裸 `_params.json` 时必须提示真实文件名——这就是子代理撞的那次。"""
    src = _read("scripts/verify.py")
    assert "<盘名>_params.json" in src
    assert "Path(m).name == \"_params.json\"" in src
