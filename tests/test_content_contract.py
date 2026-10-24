"""内容链与 A1–A3 的行为回归；不把结构通过冒充语义通过。"""
import copy
import json
import re
import pytest
from lib import content_contract as cc, report_render as rr


@pytest.fixture
def source():
    return {'params': {'config': {'tradition': 'dual'}, 'planets': {
        'mars': {'name': 'Mars', 'name_cn': '火星', 'retrograde': True, 'absolute_degree': 135.28}}},
        'aspects': [{'aspect': 'square', 'p1': 'Mars', 'p2': 'Saturn'}],
        'patterns': [], 'classical': {'house_rulers': [{'house': h, 'classical': 'Mars', 'classical_cn': '火星', 'ruler_house': 11}
                                      for h in range(1, 13)], 'receptions': {'mutual': []}},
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
    # 即使顶层版本被删，事实快照的新版本也不能走旧报告兼容路径。
    snapshot_only = {'kind': 'forecast', 'meta': {'content_source': {'skill_version': '1.28.2'}},
                     'md_full': {'06': ''}}
    assert rr._validate_plain_layer(snapshot_only)[0]


def test_v1281_complete_content_requires_plan_and_loaded_rules_but_v1280_stays_readable(source):
    source['skill_version']='1.28.1'
    rd=written(source)
    errors=cc.validate_report_content(rd)[0]
    assert any('综合计划' in e for e in errors)
    assert any('规则引用' in e for e in errors)
    source['skill_version']='1.28.0'
    legacy=written(source)
    assert not any('综合计划' in e or '规则引用' in e for e in cc.validate_report_content(legacy)[0])


def test_reader_notes_optional_for_v1281_and_required_for_v1282_complete_body(source):
    source['skill_version'] = '1.28.1'
    old = written(source)
    old['meta']['content_source']['skill_version'] = '1.28.1'
    assert not any('reader_notes' in e for e in cc.validate_report_content(old)[0])
    # 即使旧产物快照仍写 1.28.1，新源码报告版本也必须触发登记门禁。
    old['skill_version'] = '1.28.2'
    errors = cc.validate_report_content(old)[0]
    assert any('必须显式登记 reader_notes' in e for e in errors)


def test_compose_renders_structured_notes_and_allows_free_wording(source):
    rd = written(source)
    data = copy.deepcopy(source)
    data['skill_version'] = '1.28.0'  # 此用例只隔离注释行为，不重复 1.28.1 写作计划门禁。
    data['content_contract'] = copy.deepcopy(rd['meta']['content_contract'])
    cards = {}
    first_topic = data['content_contract']['chains'][0]['topic']
    second_topic = data['content_contract']['chains'][1]['topic']
    for chain in data['content_contract']['chains']:
        body = '\n\n'.join(chain[k] for k in ('conclusion', 'scope', 'counter_condition'))
        if chain['topic'] == first_topic:
            body += ' [1] [G1]'
        if chain['topic'] == second_topic:
            body += ' [1]'
        cards[chain['id']] = {k: chain[k] for k in ('conclusion', 'scope', 'counter_condition')}
        cards[chain['id']]['body'] = body
    payload = {'cards': cards, 'synthesis': copy.deepcopy(rd['meta']['content_contract']['synthesis']),
               'years': copy.deepcopy(rd['meta']['content_contract']['years']),
               'reader_notes': {
                   'glossary': [{'id': 'G1', 'text': '这里用自己的话解释术语，表达不受固定句式限制。'}],
                   'cards': {first_topic: [{'id': '1', 'text': '此编号只属于本卡。'}],
                             second_topic: [{'id': '1', 'text': '另一张卡可以重复局部编号。'}]}}}
    contract, rendered = cc.compose(data, '## 正文\n\n' + rd['md_full']['06'], payload)
    assert contract['reader_notes'] == payload['reader_notes']
    assert '**注释**\n\n[1] 此编号只属于本卡。' in rendered
    assert '[1] 另一张卡可以重复局部编号。' in rendered
    assert '### 全局术语注释\n\n[G1] 这里用自己的话解释术语，表达不受固定句式限制。' in rendered
    result = {'skill_version': '1.28.0', 'meta': {'content_contract': contract, 'content_source': data},
              'md_full': {'06': rendered}}
    assert cc.validate_report_content(result) == ([], [])
    tampered = copy.deepcopy(result)
    tampered['md_full']['06'] = tampered['md_full']['06'].replace('此编号只属于本卡。', '只改了06，没有同步结构记录。')
    assert any('渲染与结构化记录不一致' in error for error in cc.validate_report_content(tampered)[0])


def test_compose_requires_explicit_new_version_notes_and_rejects_malformed_payload(source):
    rd = written(source)
    data = copy.deepcopy(source)
    data['skill_version'] = '1.28.2'
    data['content_contract'] = copy.deepcopy(rd['meta']['content_contract'])
    payload = {'cards': {}, 'synthesis': [], 'years': []}
    with pytest.raises(ValueError, match='显式提供 payload.reader_notes'):
        cc.compose(data, rd['md_full']['06'], payload)
    payload['reader_notes'] = {'glossary': [{'id': 'G1', 'text': None}], 'cards': {}}
    with pytest.raises(ValueError, match='畸形记录'):
        cc.compose(data, rd['md_full']['06'], payload)


@pytest.mark.parametrize('mutator, message', [
    (lambda notes: notes['glossary'].append({'id': 'G1', 'text': '重复编号'}), '编号重复'),
    (lambda notes: notes['glossary'].append({'id': 'G2', 'text': '未引用'}), '未被正文引用'),
    (lambda notes: notes['glossary'].append({'id': 'G2', 'text': ''}), '不能为空'),
    (lambda notes: notes['cards'].__setitem__('不存在的主题', []), '未知中文主题名'),
])
def test_reader_notes_reject_malformed_or_unused_records(source, mutator, message):
    rd = written(source)
    notes = {'glossary': [{'id': 'G1', 'text': '术语解释'}], 'cards': {}}
    rd['md_full']['06'] += '\n### 全局术语注释\n\n[G1] 术语解释\n'
    mutator(notes)
    errors = cc._reader_note_contract_errors(notes, rd['md_full']['06'], rd['meta']['content_contract']['chains'])
    assert any(message in error for error in errors), errors


def test_reader_notes_reject_dangling_and_wrong_scope_citations(source):
    rd = written(source)
    chains = rd['meta']['content_contract']['chains']
    md = rd['md_full']['06'].replace('#### 底稿', '[G9] [9]\n\n#### 底稿', 1)
    errors = cc._reader_note_contract_errors({'glossary': [], 'cards': {}}, md, chains)
    assert any('未登记的全局术语注释' in error for error in errors), errors
    assert any('未登记的局部注释' in error for error in errors), errors

    # 数字卡内编号跑到总论正文时，不得借 glossary 的全局作用域解释。
    md = md.replace('### 全盘总论\n', '### 全盘总论\n\n[9]\n')
    errors = cc._reader_note_contract_errors({'glossary': [], 'cards': {}}, md, chains)
    assert any('出现在卡片正文以外' in error for error in errors), errors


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


def zhang_annual_source():
    """张盘 H4/H5 同为土星，复现仅凭同名星借用错宫角色的漏洞。"""
    planets = {'saturn': {'name': 'Saturn', 'name_cn': '土星', 'absolute_degree': 20.0}}
    rulers = [
        {'house': h, 'classical': 'Saturn' if h in (4, 5) else 'Mars',
         'classical_cn': '土星' if h in (4, 5) else '火星', 'ruler_house': 7}
        for h in range(1, 13)
    ]
    return {'params': {'config': {'tradition': 'dual'}, 'planets': planets},
            'classical': {'house_rulers': rulers},
            'timing': {'profection': [
                {'year': 2026, 'house': 4, 'lord_cn': '土星', 'year_start': '2026-02-14', 'year_end': '2027-02-14'},
                {'year': 2027, 'house': 5, 'lord_cn': '土星', 'year_start': '2027-02-14', 'year_end': '2028-02-14'},
            ]}, 'range': {'start_year': 2026, 'end_year': 2027}}


def test_profection_role_requires_exact_house_ruler_row_and_planet(source):
    data = zhang_annual_source()
    rd = written(data)
    contract = rd['meta']['content_contract']
    assert contract['profection_evidence_version'] == 1
    # 模拟 H5 只因 H4 的 Saturn 在家宅链中出现而被错误接受。
    contract['years'] = [
        {'year': 2026, 'text': '2026年核对家庭结构。', 'precision': 'annual_background',
         'evidence': ['#/timing/profection/0'], 'claims': ['family'],
         'natal_evidence': [f['ref'] for f in next(x for x in contract['chains'] if x['id']=='family')['evidence']],
         'profection_evidence': ['#/classical/house_rulers/3', '#/params/planets/saturn']},
        {'year': 2027, 'text': '2027年核对子女投入。', 'precision': 'annual_background',
         'evidence': ['#/timing/profection/1'], 'claims': ['family'],
         'natal_evidence': [f['ref'] for f in next(x for x in contract['chains'] if x['id']=='family')['evidence']],
         # 错用 H4 行，尽管 H4/H5 都是土星，也必须阻断。
         'profection_evidence': ['#/classical/house_rulers/3', '#/params/planets/saturn']},
    ]
    rd['md_full']['06'] = rd['md_full']['06'].replace('2026年核对资源分配。', '2026年核对家庭结构。')
    rd['md_full']['06'] += '\n2027年核对子女投入。\n'
    errors, _ = cc.validate_report_content(rd)
    assert any('宫主角色' in e for e in errors)
    rd['meta']['content_source']['skill_version']='1.28.1'
    contract.pop('profection_evidence_version')
    assert any('宫主角色' in e for e in cc.validate_report_content(rd)[0])
    # v1.28 历史报告不含新字段时仍能读取；下一次 compose 会升级到显式角色校验。
    for row in contract['years']:
        row.pop('profection_evidence')
    rd['meta']['content_source']['skill_version']='1.28.0'
    assert not any('宫主角色' in e for e in cc.validate_report_content(rd)[0])


def test_v1281_profection_requires_legal_house_and_lord_even_if_marker_removed(source):
    data=zhang_annual_source()
    data['skill_version']='1.28.1'
    data['range']['end_year']=2026
    rd=written(data)
    rd['meta']['content_contract'].pop('profection_evidence_version')
    rd['meta']['content_contract']['years'][0]['profection_evidence']=['#/classical/house_rulers/3','#/params/planets/saturn']
    data['timing']['profection'][0].pop('house')
    data['timing']['profection'][0].pop('lord_cn')
    errors=cc.validate_report_content(rd)[0]
    assert any('缺合法 house/lord_cn' in e for e in errors),errors


def test_v1281_year_heading_detects_drift_but_allows_later_birthday_year(source):
    source['skill_version']='1.28.1'
    rd=written(source)
    text='2027年按生日切换，之后仍参考2028年起止日。'
    row=rd['meta']['content_contract']['years'][0]
    row['text']=text
    rd['md_full']['06']=rd['md_full']['06'].replace('2026年核对资源分配。',text)
    assert any('开头主年份标签' in e for e in cc.validate_report_content(rd)[0])
    row['text']='2026年按生日切换，之后仍参考2027年起止日。'
    rd['md_full']['06']=rd['md_full']['06'].replace(text,row['text'])
    assert not any('开头主年份标签' in e for e in cc.validate_report_content(rd)[0])


def test_old_compose_payload_is_enriched_with_exact_profection_role(source):
    data = zhang_annual_source()
    rd=written(data)
    contract=rd['meta']['content_contract']
    contract['years'] = [
                   {'year': 2026, 'text': '2026年核对家庭结构。', 'precision': 'annual_background',
                    'evidence': ['#/timing/profection/0'], 'claims': ['family'],
                    'natal_evidence': [f['ref'] for f in next(x for x in contract['chains'] if x['id']=='family')['evidence']]},
                   {'year': 2027, 'text': '2027年核对子女投入。', 'precision': 'annual_background',
                    'evidence': ['#/timing/profection/1'], 'claims': ['family'],
                    'natal_evidence': [f['ref'] for f in next(x for x in contract['chains'] if x['id']=='family')['evidence']]},
               ]
    cards=rd['md_full']['06'].split('### 自身与性情',1)[1].split('### 年度主线',1)[0]
    syn='\n\n'.join(x['text'] for x in contract['synthesis'])
    rd['md_full']['06']='## 正文\n\n### 全盘总论\n\n'+syn+'\n\n### 自身与性情'+cards
    rd['md_full']['06']+='\n\n### 年度主线\n\n2026年核对家庭结构。\n\n2027年核对子女投入。\n'
    data['content_contract']=contract
    payload={'cards':{},'synthesis':contract['synthesis'],'years':contract['years']}
    for ch in contract['chains']:
        payload['cards'][ch['id']]={k:ch[k] for k in ('conclusion','scope','counter_condition')}
        payload['cards'][ch['id']]['body']='\n\n'.join(payload['cards'][ch['id']].values())
    _, _ = cc.compose(data,rd['md_full']['06'],payload)
    enriched = cc.compose(data,rd['md_full']['06'],payload)[0]
    assert enriched['years'][0]['profection_evidence'] == ['#/classical/house_rulers/3','#/params/planets/saturn']
    assert enriched['years'][1]['profection_evidence'] == ['#/classical/house_rulers/4','#/params/planets/saturn']
    # 新规则要求正确证据存在，不要求删去其他有用且可解析的本命证据。
    enriched['years'][1]['profection_evidence'].append('#/classical/house_rulers/0')
    rd['meta']['content_contract'] = enriched
    assert cc.validate_report_content(rd)[0] == []


def test_synthesis_trace_plan_is_pointer_validated_not_keyword_gated(source):
    rd=written(source)
    topics=('self','wealth','career','love','health','study','family','children','friends','relocation','journey','litigation','lost')
    plan={'version':'1','candidates':[{'id':'C1','evidence':[{'ref':'#/aspects/0','value':{'aspect':'square','p1':'Mars','p2':'Saturn'}}],
                                      'decision':'adopted','reason':'该联系直接牵动主题判断。','topics':list(topics)}],
          'synthesis':[{'index':i,'evidence_ids':['C1'],'claims':['career'],'reason':'支持与压力依具体主题解释。'} for i in range(1,4)],
          'cards':[{'topic':k,'supporting':['C1'],'challenging':[],'reason':'结合该结构及其限制解释。'} for k in topics],
          'year_techniques':[{'year':2026,'technique':'solar_arc','decision':'not_adopted','evidence':[],'reason':'本段聚焦年度主限，太阳弧未提供独立主题增量。','precision':'annual_background'}]}
    rd['meta']['content_contract']['synthesis_plan']=plan
    assert cc.validate_report_content(rd)[0] == []
    # 同义改写人工理由不依赖关键词；事实指针快照仍须与原始数据相符。
    rd['meta']['content_contract']['synthesis_plan']['candidates'][0]['reason']='把此联系放入主题脉络一起判断。'
    assert cc.validate_report_content(rd)[0] == []
    rd['meta']['content_contract']['synthesis_plan']['candidates'][0]['evidence'][0]['value']['p2']='Moon'
    assert any('综合计划' in e for e in cc.validate_report_content(rd)[0])


def test_year_technique_pointer_must_match_technique_year_and_precision(source):
    source['timing']['solar_arc']=[{'year':2026,'directed':'Moon','natal':'Venus','aspect':'sextile','orb':0.2},
                                    {'year':2025,'directed':'Moon','natal':'Venus','aspect':'sextile','orb':0.3}]
    source['timing']['solar_arc_by_year']={'2026':28.23}
    source['timing']['not_computed']={'solar_arc':[{'year':2026}]}
    source['skill_version']='1.28.1'
    source['timing']['profection'][0].update({'house':1,'lord_cn':'火星'})
    rd=written(source)
    year_row=rd['meta']['content_contract']['years'][0]
    year_row['claims']=['self']
    year_row['natal_evidence']=[f['ref'] for f in next(
        x for x in rd['meta']['content_contract']['chains'] if x['id']=='self')['evidence']]
    year_row['profection_evidence']=[
        '#/classical/house_rulers/0','#/params/planets/mars']
    topics=('self','wealth','career','love','health','study','family','children','friends','relocation','journey','litigation','lost')
    plan={'version':'1','candidates':[{'id':'P','evidence':[{'ref':'#/aspects/0','value':source['aspects'][0]}],
                                       'decision':'adopted','reason':'该相位进入主题比较。','topics':list(topics)}],
          'synthesis':[{'index':i,'evidence_ids':['P'],'claims':['career'],'reason':'按职业议题组织证据。'} for i in range(1,4)],
              'cards':[{'topic':topic,'supporting':['P'],'challenging':[],'reason':'结合相关联系与主题宫位。'}
                       for topic in topics],
          'year_techniques':[{'year':2026,'technique':'solar_arc','decision':'adopted',
                              'evidence':['#/timing/solar_arc/0'],'reason':'该年资料用于年度背景比较。',
                              'precision':'annual_background'}]}
    rd['meta']['content_contract']['synthesis_plan']=plan
    rd['meta']['content_contract']['loaded_rules']=[{'path':'references/09-断语模板与判断流程.md',
                                                     'section':'第一节','quote':'模板是**检查清单，不是填空作文**。'}]
    assert cc.validate_report_content(rd)[0] == []
    # 真实年度角度可被读取，但没有推进接触时不能冒充主题证据。
    plan['year_techniques'][0]['evidence']=['#/timing/solar_arc_by_year/2026']
    assert any('旋转弧值不构成接触证据' in e for e in cc.validate_report_content(rd)[0])
    # 伪路径中虽然含有 solar_arc 字样，仍不能冒充已计算的太阳弧节点。
    plan['year_techniques'][0]['evidence']=['#/timing/not_computed/solar_arc/0']
    assert any('年度技法指针' in e for e in cc.validate_report_content(rd)[0])
    plan['year_techniques'][0]['evidence']=['#/timing/solar_arc/1']
    assert any('年度技法指针' in e for e in cc.validate_report_content(rd)[0])
    plan['year_techniques'][0]['evidence']=['#/timing/solar_arc/0']
    plan['year_techniques'][0]['precision']='exact_window'
    assert any('不得提升' in e for e in cc.validate_report_content(rd)[0])
    # 其他年度技法同样只接受明确的计算路径前缀。
    source['timing']['not_computed']['firdaria']=[{'year':2026}]
    plan['year_techniques'].append({'year':2026,'technique':'firdaria','decision':'adopted',
                                    'evidence':['#/timing/not_computed/firdaria/0'],
                                    'reason':'此项仅用于检验路径来源。','precision':'annual_background'})
    assert any('年度技法指针' in e for e in cc.validate_report_content(rd)[0])


def test_synthesis_plan_excludes_mechanical_axis_pair(source):
    source['aspects'][0]={'aspect':'square','p1':'Ascendant','p2':'Midheaven'}
    rd=written(source)
    rd['meta']['content_contract']['synthesis_plan']={
        'version':'1','candidates':[{'id':'axis','evidence':[{'ref':'#/aspects/0','value':source['aspects'][0]}],
                                     'decision':'adopted','reason':'手动候选理由。','topics':['career']}],
        'synthesis':[{'index':i,'evidence_ids':['axis'],'claims':['career'],'reason':'职业主题综合理由。'} for i in range(1,4)],
        'cards':[{'topic':t,'supporting':['axis'],'challenging':[],'reason':'主题综合理由。'}
                 for t in ('self','wealth','career','love','health','study','family','children','friends','relocation','journey','litigation','lost')],
        'year_techniques':[{'year':2026,'technique':'solar_arc','decision':'not_adopted','evidence':[],
                            'reason':'此年不引入该技法。','precision':'annual_background'}]}
    assert any('四轴之间机械相位' in e for e in cc.validate_report_content(rd)[0])


def test_firdaria_period_reference_uses_real_interval_not_sample_year(source):
    source['timing']['firdaria']=[{'year':2027,'major_start':'2016-01-30','major_end':'2029-01-29',
                                   'sub_start':'2027-03-22','sub_end':'2029-01-29'}]
    assert cc._valid_year_ref(source,'#/timing/firdaria/0',2028,'firdaria')
    assert not cc._valid_year_ref(source,'#/timing/firdaria/0',2031,'firdaria')


def test_compose_clears_unfinished_engineering_instructions(source):
    rd=written(source)
    c=rd['meta']['content_contract']
    payload={'cards':{},'synthesis':c['synthesis'],'years':copy.deepcopy(c['years'])}
    payload['years'][0]['text']='家宅主题需要结合支持与责任判断。'
    for ch in c['chains']:
        body='\n\n'.join(ch[k] for k in ('conclusion','scope','counter_condition'))
        payload['cards'][ch['id']]={**{k:ch[k] for k in ('conclusion','scope','counter_condition')},'body':body}
    md='门禁自检：底稿已生成；解读与 references 摘录由交付流程补齐\n\n## 正文\n'+rd['md_full']['06']
    source['content_contract']=cc.build(source)
    contract,text=cc.compose(source,md,payload)
    assert contract['years'][0]['text'].startswith('2026年：')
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
    payload={'cards':{},'synthesis':[],'years':[], 'reader_notes': {'glossary': [], 'cards': {}}}
    for ch in data['content_contract']['chains']:
        conclusion=ch['object']+'须结合资源与实际投入判断。'
        scope='本段只描述该主题的本命条件。'
        counter=ch['counter_condition']
        payload['cards'][ch['id']]={'conclusion':conclusion,'scope':scope,'counter_condition':counter,
                                   'body':'\n\n'.join((conclusion,scope,counter))}
    payload['synthesis']=[{'text':f'主线{i}：资源安排与责任条件。','claims':['wealth','career']} for i in range(3)]
    topics=[ch['id'] for ch in data['content_contract']['chains']]
    candidate={'id':'C1','evidence':[{'ref':'#/aspects/0','value':data['aspects'][0]}],
               'decision':'adopted','reason':'把真实相位纳入主题综合，权重由人工判断。','topics':topics}
    payload['loaded_rules']=[{'path':'references/09-断语模板与判断流程.md','section':'第一节',
                              'quote':'模板是**检查清单，不是填空作文**。'}]
    payload['synthesis_plan']={'version':'1','candidates':[candidate],
        'synthesis':[{'index':i,'claims':['career','wealth'],'evidence_ids':['C1'],'reason':'按议题联系整理支持与压力。'} for i in range(1,4)],
        'cards':[{'topic':t,'supporting':['C1'],'challenging':[],'reason':'结合实际依据与适用范围。'} for t in topics],
        'year_techniques':[]}
    p=tmp_path/'解读输入.json';p.write_text(json.dumps(payload,ensure_ascii=False),encoding='utf-8')
    result=run(['scripts/compose_interpretation.py','--outdir',str(d),'--from',str(p)])
    assert result.returncode == 0,result.stdout[-1500:]+result.stderr[-1500:]
    product=product_check.check_products(d,stage='draft')
    assert product.ok,product.problems
    assert '已加载 references：' in (d/'06-断语与解读.md').read_text(encoding='utf-8')
    assert not product_check.check_products(d,stage='delivery').ok  # 未独立审查不得交付。
