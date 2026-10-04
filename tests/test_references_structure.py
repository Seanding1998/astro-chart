"""v1.7.0：references 结构治理（节级入口 / 来源外挂 / 标签单一权威）。

不重复实现体检逻辑——直接调 `check_release_consistency` 里的三个体检函数，
但把**数字**钉死（防止「全都过」变成一句空话）：

  1. 73 个编号正文节 + 非编号节，**0 个无加载入口**（v1.6.0 审计实测 38.9% 字符无入口）；
  2. 10 篇的来源/存疑已外挂、双向可追溯，来源 URL 仍是 368 条；
  3. 正文瘦身：搬出 ≥ 85,000 字符，正文只剩 ~29 万字符；
  4. 标签词表只有 `00-标签口径.md` 一处定义，7 处旧定义已删，无自造中文标签；
  5. 正文里不再有「第X节 来源列表/存疑未决」的裸回指。
"""
from __future__ import annotations

import re

import pytest

import check_release_consistency as crc
from conftest import SKILL_ROOT


def test_every_section_has_a_routing_entry():
    cov = crc.routing_coverage(crc._read("SKILL.md"))
    assert cov["uncovered"] == [], cov["uncovered"]
    assert cov["total"] >= 70, cov["total"]
    assert cov["region_chars"] > 500, cov["region_chars"]


def test_sources_are_externalized_bidirectionally():
    got = crc.sources_split()
    assert got["problems"] == [], got["problems"]
    assert got["files"] == 10
    assert got["url_total"] >= 368, got["url_total"]
    assert got["moved_chars"] >= 85_000, got["moved_chars"]
    assert got["body_chars"] < 300_000, got["body_chars"]


def test_back_references_point_at_the_externalized_files():
    """正文里凡写「第八节 来源列表」这种**裸回指**的，都已经改成 sources/ 路径。"""
    bad = []
    for f in crc._ref_files():
        txt = f.read_text(encoding="utf-8")
        for i, ln in enumerate(txt.splitlines(), 1):
            if not re.search(r"第[一二三四五六七八九十]+节\s*(来源列表|存疑)", ln):
                continue
            if "sources/" in ln or "已外挂" in ln:
                continue
            bad.append(f"{f.name}:{i}")
    assert bad == [], bad


def test_single_tag_authority_and_no_invented_tags():
    got = crc.tag_report()
    assert got["missing_canon"] == [], got["missing_canon"]
    assert got["has_abc"], "00-标签口径.md 必须给出 A/B/C → 标签 的映射"
    assert got["no_ptr"] == [], got["no_ptr"]
    assert got["legacy"] == [], got["legacy"]
    assert got["bad_tokens"] == [], got["bad_tokens"]


def test_no_file_redefines_the_vocabulary_inline():
    """任何一篇（除 00）都不许再用「定义句式」写词表——只许写指针。"""
    offenders = []
    for p in sorted((SKILL_ROOT / "references").rglob("*.md")):
        if p.name == "00-标签口径.md":
            continue
        for i, ln in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if ln.lstrip().startswith(">") and "可信度" in ln and "`[共识]`" in ln:
                offenders.append(f"{p.name}:{i}")
    assert offenders == [], offenders


@pytest.mark.parametrize("n", [1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
def test_each_domain_file_exists_and_has_a_stub(n):
    files = {f.name[:2]: f for f in crc._ref_files()}
    f = files[f"{n:02d}"]
    txt = f.read_text(encoding="utf-8")
    assert f"references/sources/{f.name}" in txt, f.name
    assert "## 来源与存疑（已外挂）" in txt, f.name
