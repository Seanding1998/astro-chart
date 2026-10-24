"""内容链与 A1–A3 的行为回归；不把结构通过冒充语义通过。"""
import copy
import json
import re
import pytest
from lib import content_contract as cc, report_render as rr


@pytest.fixture
def source():
    return {'params': {'config': {'tradition': 'dual'}, 'planets': {
        'mars': {'name': 'Mars', 'retrograde': True, 'absolute_degree': 135.28}}},
        'classical': {'house_rulers': [{'house': h, 'classical': 'Mars', 'ruler_house': 11}
                                      for h in range(1, 13)]},
        'timing': {'profection': [{'year': 2026}]},
        'range': {'start_year': 2026, 'end_year': 2026}}


def written(source, opening='收入分配需要持续协调。'):
    c = cc.build(source)
    blocks = []
    for ch in c['chains']:
        ch.update(status='written', conclusion=opening, scope='只适用于该主题的资源条件。')
        blocks.append(f"### {ch['topic']}\n\n**AI解读**：{opening}\n\n{ch['scope']}\n\n{ch['counter_condition']}\n\n#### 底稿\n事实与规则分支。\n")
    c['synthesis'] = [{'text': f'主线{i}：资源与责任联系。', 'claims': ['wealth', 'career']} for i in range(3)]
    c['years'] = [{'year': 2026, 'text': '2026年核对资源分配。', 'precision': 'annual_background',
                   'evidence': ['#/timing/profection/0'], 'claims':['wealth'],
                   'natal_evidence':[f['ref'] for f in next(x for x in c['chains'] if x['id']=='wealth')['evidence']]}]
    md = '### 全盘总论\n\n'+'\n\n'.join(x['text'] for x in c['synthesis'])+'\n\n'+''.join(blocks)
    md += '\n### 年度主线\n\n'+c['years'][0]['text']+'\n'
    return {'kind': 'forecast', 'skill_version': '1.28.0',
            'meta': {'content_contract': c, 'content_source': source}, 'md_full': {'06': md}}


@pytest.mark.parametrize('tradition,coordinate', [('modern','engine_house+orb'), ('classical','whole_sign+sign_aspect'), ('dual','whole_sign+sign_aspect')])
def test_coordinate_and_short_valid_prose(source, tradition, coordinate):
    source['params']['config']['tradition'] = tradition
    rd = written(source)
    assert rd['meta']['content_contract']['chains'][0]['coordinate'] == coordinate
    assert cc.validate_report_content(rd) == ([], [])


@pytest.mark.parametrize('text', ['收入配置与责任需要协调。', '积累的关键在于收支安排。'])
def test_paraphrases_without_fixed_headers_or_word_counts(source, text):
    assert cc.validate_report_content(written(source, text)) == ([], [])


@pytest.mark.parametrize('field,value', [('evidence', [{'ref':'#/params/no_such', 'value':1}]),
                                       ('rules',['09-99.99']), ('coordinate','unknown'),
                                       ('reality_status','confirmed'), ('time_precision','exact_window')])
def test_factual_or_precision_tamper_blocks(source, field, value):
    rd=written(source)
    rd['meta']['content_contract']['chains'][0][field]=value
    assert cc.validate_report_content(rd)[0]


@pytest.mark.parametrize('bad', ['你从小就留不住钱。', '比同龄人落后。', '2026全年是可以动手的窗口。', '子女断不成。'])
def test_keyword_complete_but_overstated_prose_fails(source, bad):
    rd=written(source, bad+'范围、条件、依据、反证齐全。')
    assert cc.validate_report_content(rd)[0]


def test_source_snapshot_change_and_conclusion_drift(source):
    rd=written(source)
    source['params']['planets']['mars']['retrograde']=False
    assert cc.validate_report_content(rd)[0]
    rd=written(source)
    rd['md_full']['06']=rd['md_full']['06'].replace('收入分配需要持续协调。','已更改正文。',1)
    assert cc.validate_report_content(rd)[0]


def test_old_missing_vs_new_missing_contract(source):
    old={'md_full': {'06':''}}
    assert cc.validate_report_content(old)[0] == []
    assert '未记录' in cc.validate_report_content(old)[1][0]
    new={'kind':'chart','skill_version':'1.28.0','md_full':{'06':''}}
    assert rr._validate_plain_layer(new)[0]


@pytest.mark.parametrize('field', ['verdict','final_status','reviewer','reviewed_at','confirmation'])
def test_duplicate_review_scalars_fail_closed(field):
    text='## 独立审查结论\n- verdict: PASS\n- reviewer: 甲\n- reviewed_at: 2026-10-23T12:00:00+08:00\n'
    if field not in ('verdict','reviewer','reviewed_at'):
        text+=f'- {field}: PASS\n'
    text+=f'- {field}: FAIL\n'
    review=rr._parse_review(text)
    assert rr._review_record_diagnostics(review)
    assert rr._review_state(review) == '未通过'


def confirmed_review():
    return {'verdict':'FAIL','reviewer':'仅测试夹具','reviewed_at':'2026-10-23T12:00:00+08:00',
            'final_status':'PASS','findings':['F1 S2 测试问题'], 'remediated':['F1 已修'],
            'confirmation':{'status':'PASS','reviewer':'仅测试夹具','confirmed_at':'2026-10-23T13:00:00+08:00',
                            'items':[{'id':'F1','status':'PASS','evidence':'测试证据'}]}}


@pytest.mark.parametrize('old,new', [('F1：PASS','F1：FAIL'), ('测试证据','证据已被篡改'), ('有效状态：已通过','有效状态：未通过'), ('F1：PASS','F9：PASS')])
def test_confirmation_html_tamper_blocks(old,new):
    rd={'meta':{'review':confirmed_review()}}
    h='<span class="badge badge-review">终审：已通过</span>'+rr._review_panel(rd)
    assert rr.html_review_errors(rd,h)==[]
    assert rr.html_review_errors(rd,h.replace(old,new))


def test_duplicate_confirmation_panel_blocks():
    rd={'meta':{'review':confirmed_review()}}
    h='<span class="badge badge-review">终审：已通过</span>'+rr._review_panel(rd)*2
    assert rr.html_review_errors(rd,h)


@pytest.mark.parametrize('field,value', [('chains',42), ('synthesis',[None,None,None]), ('years',[{'year':2026,'text':3}])])
def test_malformed_contract_returns_readable_block(source, field, value):
    rd=written(source)
    rd['meta']['content_contract'][field]=value
    errors,warnings=cc.validate_report_content(rd)
    assert errors or any('⛔' in w for w in warnings)


def test_annual_evidence_cannot_borrow_another_year(source):
    rd=written(source)
    source['timing']['profection'][0]['year']=2027
    assert any('其他年份' in e for e in cc.validate_report_content(rd)[0])


@pytest.mark.parametrize('field', ['claims','natal_evidence'])
def test_annual_timing_evidence_cannot_replace_natal_facts(source, field):
    rd=written(source)
    rd['meta']['content_contract']['years'][0].pop(field)
    assert any('年度主线' in e for e in cc.validate_report_content(rd)[0])


def test_compose_clears_unfinished_engineering_instructions(source):
    rd=written(source)
    c=rd['meta']['content_contract']
    payload={'cards':{},'synthesis':c['synthesis'],'years':c['years']}
    for ch in c['chains']:
        body='\n\n'.join(ch[k] for k in ('conclusion','scope','counter_condition'))
        payload['cards'][ch['id']]={**{k:ch[k] for k in ('conclusion','scope','counter_condition')},'body':body}
    md='门禁自检：底稿已生成；解读与 references 摘录由交付流程补齐\n\n## 正文\n'+rd['md_full']['06']
    source['content_contract']=cc.build(source)
    contract,text=cc.compose(source,md,payload)
    assert '按交付流程补齐' not in text and '摘录由交付流程补齐' not in text
    assert '实际内容验收见 07' in text
    source['content_contract']=contract
    again_contract,again_text=cc.compose(source,text,payload)
    assert again_text == text  # 重复写入不能逐次添加空行或改变年度段。
    assert again_contract == contract


@pytest.mark.parametrize('tradition', ['modern','classical','dual'])
def test_completed_chart_cli_preserves_product_contract(tmp_path, tradition):
    """真实排盘→统一写入→草稿产物检查，防止仅测正文而破坏工程字段契约。"""
    from conftest import CHART_CMDS, run
    from lib import product_check
    d=tmp_path/'报告'
    # 完成态产物门禁必须消费真实产物，不能混入缓存装置的.complete/_run.json。
    result=run(['scripts/chart.py']+CHART_CMDS['叶']+
               ['--tradition',tradition,'--outdir',str(d)])
    assert result.returncode == 0,result.stderr[-1500:]
    data=json.loads((d/'chart-data.json').read_text(encoding='utf-8'))
    payload={'cards':{},'synthesis':[],'years':[]}
    for ch in data['content_contract']['chains']:
        conclusion=ch['object']+'须结合资源与实际投入判断。'
        scope='本段只描述该主题的本命条件。'
        counter=ch['counter_condition']
        payload['cards'][ch['id']]={'conclusion':conclusion,'scope':scope,'counter_condition':counter,
                                   'body':'\n\n'.join((conclusion,scope,counter))}
    payload['synthesis']=[{'text':f'主线{i}：资源安排与责任条件。','claims':['wealth','career']} for i in range(3)]
    p=tmp_path/'解读输入.json';p.write_text(json.dumps(payload,ensure_ascii=False),encoding='utf-8')
    result=run(['scripts/compose_interpretation.py','--outdir',str(d),'--from',str(p)])
    assert result.returncode == 0,result.stdout[-1500:]+result.stderr[-1500:]
    product=product_check.check_products(d,stage='draft')
    assert product.ok,product.problems
    assert '已加载 references：' in (d/'06-断语与解读.md').read_text(encoding='utf-8')
    assert not product_check.check_products(d,stage='delivery').ok  # 未独立审查不得交付。
