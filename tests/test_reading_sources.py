"""规则摘录必须真实、可随产物核对，预检不得产生副作用。"""
import copy
import hashlib
import pytest
from lib import reading_sources as rs, report_render as rr


@pytest.fixture
def rules(tmp_path, monkeypatch):
    (tmp_path/'references').mkdir()
    (tmp_path/'references/例.md').write_text('# 规则\n\n## 第一节 解释\n\n支持与压力共同解释。\n\n## 第二节 边界\n\n不跨章节借引。\n', encoding='utf-8')
    monkeypatch.setattr(rs, 'ROOT', tmp_path)
    return [{'path':'references/例.md', 'section':'第一节', 'quote':'支持与压力共同解释。'}]


def base():
    return {'kind':'chart','content_contract':{},'files':{'06-断语与解读.md':{'lines':3,'generator':'AI'}}}


MD = '```text\n【本节·输出】\n- 已加载 references：旧清单\n- 门禁自检：已写入\n```\n\n## 正文\n内容。\n'


def test_prepare_is_readonly_and_preserves_original(rules, tmp_path):
    data = base()
    before = copy.deepcopy(data)
    result, md, text = rs.prepare(data, MD, rules)
    assert data == before and not (tmp_path/rs.FILE).exists()
    assert '[规则引用.md](规则引用.md)' in md and 'references/例.md' in md
    assert '> 支持与压力共同解释。' in text
    assert result['files']['06-断语与解读.md']['references'] == ['references/例.md']


@pytest.mark.parametrize('field,value', [('quote','意思接近但不是原文'), ('path','../外部.md'), ('section',''), ('section','不存在的§999'), ('section','第二节')])
def test_fake_quote_and_external_source_rejected(rules, field, value):
    rules[0][field] = value
    with pytest.raises(ValueError):
        rs.prepare(base(), MD, rules)


def test_standalone_rules_and_toc_tamper(rules, tmp_path):
    data, md, text = rs.prepare(base(), MD, rules)
    toc = '| `06-断语与解读.md` | 解读 | 3 | AI | 旧引用 |\n'
    (tmp_path/'00-目录.md').write_text(toc, encoding='utf-8')
    rs.persist(tmp_path, data, text)
    assert any('00目录' in x for x in rs.validate(data,md,tmp_path))
    synced, changes = rr._rewrite_toc_rows(toc, data['files'])
    assert changes and 'references/例.md' in synced
    (tmp_path/'00-目录.md').write_text(synced, encoding='utf-8')
    assert rs.validate(data,md,tmp_path) == []
    (tmp_path/rs.FILE).write_text(text+'篡改', encoding='utf-8')
    assert any('指纹' in x for x in rs.validate(data,md,tmp_path))


def test_missing_excerpt_fails_and_legacy_reads(rules,tmp_path):
    data, md, _ = rs.prepare(base(),MD,rules)
    assert rs.validate(data,md,tmp_path) == ['随报告的规则摘录缺失']
    assert rs.prepare(base(),MD) == (base(),MD,None)
    assert rs.validate(base(),MD,tmp_path) == []


def test_external_work_link_and_changed_quote_are_blocked(rules,tmp_path):
    data, md, text = rs.prepare(base(),MD,rules)
    rs.persist(tmp_path,data,text)
    (tmp_path/'00-目录.md').write_text('| `06-断语与解读.md` | references/例.md |', encoding='utf-8')
    assert any('本地链接' in e for e in rs.validate(data,md+'[摘录](../工作记录/摘录.md)',tmp_path))
    data['content_contract']['loaded_rules'][0]['quote'] = '另一个未登记的解释'
    assert any('随附逐字摘录' in e for e in rs.validate(data,md,tmp_path))
