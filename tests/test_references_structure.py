"""v1.7.0 起：references 结构治理的回归测试；v1.8.0 起口径改为「知识库自立」。

不重复实现体检逻辑——直接调 `check_release_consistency` 的体检函数，
但把**数字**钉死（防止「全都过」变成一句空话）：

  1. 73 个编号正文节 + 非编号节，**0 个无加载入口**（v1.6.0 审计实测 38.9% 字符无入口）；
  2. v1.8.0 口径：`references/` 里**零外链、零来源标签、零 `sources/` 指针**；
  3. 来源材料**移档**（不是删）：`_archive/sources/` 10 份 ≥ 85,000 字符、URL ≥ 368 条；
  4. references 下不再有子目录；正文体量在 20 万–33 万字符之间（防压缩、防膨胀）。
"""
from __future__ import annotations

import re

import pytest

import check_release_consistency as crc
from conftest import SKILL_ROOT

ARCHIVE = SKILL_ROOT / "_archive" / "sources"


def test_every_section_has_a_routing_entry():
    cov = crc.routing_coverage(crc._read("SKILL.md"))
    assert cov["uncovered"] == [], cov["uncovered"]
    assert cov["total"] >= 70, cov["total"]
    assert cov["region_chars"] > 500, cov["region_chars"]


def test_knowledge_base_is_self_contained():
    got = crc.references_hygiene()
    assert got["http"] == [], got["http"]
    assert got["grade"] == [], got["grade"]
    assert got["src_in_refs"] is False
    assert got["archive_files"] == 10, got["archive_files"]
    assert got["skill_mentions_sources"] is False, "SKILL.md 不该再指向 references/sources"
    assert got["skill_mentions_archive"] is False, "SKILL.md 不该引用 _archive（不参与加载）"
    assert 200_000 <= got["body_chars"] <= 330_000, got["body_chars"]


def test_nothing_was_lost_when_archiving():
    """移档不能变成丢东西：归档里的字符数与 URL 条数必须还在。"""
    files = sorted(ARCHIVE.glob("*.md"))
    assert len(files) == 10, [p.name for p in files]
    chars = sum(len(p.read_text(encoding="utf-8")) for p in files)
    urls: set[str] = set()
    for p in files:
        urls |= set(re.findall(r"https?://[^\s)｜>」。，、；]+", p.read_text(encoding="utf-8")))
    assert chars >= 85_000, chars
    # 去重口径：**319 条唯一 URL**（v1.7.0 报的 368 是「逐篇唯一数相加」，同一 URL 出现在
    # 两篇里会被算两次；这里按全库去重，数字更小但更诚实）
    assert len(urls) >= 319, len(urls)


def test_no_source_pointers_or_retired_tags_left():
    offenders: list[str] = []
    tags = re.compile(r"\[[^\]\n]*?(?:" + "|".join(crc.RETIRED_GRADES) + r")[^\]\n]*?\]")
    for p in sorted((SKILL_ROOT / "references").rglob("*.md")):
        for i, ln in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            # `_archive/sources` 是允许的（那是归档位置说明）；禁止的是库内 sources 路径
            if re.search(r"(?<!_archive/)sources/", ln):
                offenders.append(f"{p.name}:{i} 来源指针")
            elif "00-标签口径" in ln:
                offenders.append(f"{p.name}:{i} 已退役的标签口径指针")
            elif tags.search(ln):
                offenders.append(f"{p.name}:{i} 退役标签")
    assert offenders == [], offenders


def test_references_has_no_subdirectory():
    subdirs = [p.name for p in (SKILL_ROOT / "references").iterdir() if p.is_dir()]
    assert subdirs == [], subdirs


@pytest.mark.parametrize("n", [1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
def test_each_domain_file_exists_and_stays_substantive(n):
    files = {f.name[:2]: f for f in crc._ref_files()}
    f = files[f"{n:02d}"]
    txt = f.read_text(encoding="utf-8")
    assert "## 第一节" in txt, f.name
    assert len(txt) >= 15_000, (f.name, len(txt))       # 每篇内容下限（防误删整节）
    assert "http://" not in txt.replace("http://www.w3.org/", ""), f.name
