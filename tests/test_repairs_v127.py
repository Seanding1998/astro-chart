"""v1.27 修复的行为回归：只验证可观察结果，不镜像实现。"""
from types import SimpleNamespace
import pytest
from lib.frames import Frame
from lib import report_render as rr


@pytest.fixture(scope='module')
def ben():
    # 复用仓库合成资料，不将真实出生数据写入测试。
    from pathlib import Path
    from lib.engine import NatalChart
    return NatalChart.from_params(Path(__file__).parent/'baseline/charts/本人/本人_params.json')


@pytest.mark.parametrize('a,sa,b,sb,angle,expected', [
    (43.8136,11.9823,304.22,1.1776,90,'Separating'),
    (43.8136,11.9823,345.07,.12,60,'Applying'),
    (359,1,1,0,0,'Applying'), (1,-1,359,0,0,'Applying'),
    (0,1,180,0,180,'Critical'), (0,1,60,1,60,'Critical'),
    (0,12,90.00001,0,90,'Applying'),
    (0,0,179.9,10,0,'Separating'),
    (0,0,359.9,10,90,'Separating'),
    (0,0,180.1,-10,0,'Separating'),
])
def test_movement_symmetric(a,sa,b,sb,angle,expected):
    assert Frame._movement(a,sa,b,sb,angle) == expected
    assert Frame._movement(b,sb,a,sa,angle) == expected


def test_identical_point_has_no_aspect():
    fr = object.__new__(Frame)
    p = SimpleNamespace(name='Venus', sign='Aqu',abs_pos=304.22,speed=1.17)
    assert fr.sign_aspect_between(p,p) is None


@pytest.mark.parametrize('review', [None, {'verdict':'未审查'}, {'verdict':'FAIL'},
    {'verdict':'FAIL','final_status':'FAIL'}, {'verdict':'unknown'},
    {'verdict':'FAIL','final_status':'PASS','remediated':['已修正']}])
def test_delivery_blocks_unconfirmed_review(review):
    errors,_ = rr._validate_review({'meta':{'review':review}}, stage='delivery')
    assert errors


def test_draft_is_distinct_from_delivery():
    errors,warnings = rr._validate_review({'meta':{}},stage='draft')
    assert not errors and warnings


def test_pass_review_accepted():
    errors,_ = rr._validate_review({'meta':{'review':{'verdict':'PASS','reviewer':'独立审查者','reviewed_at':'2026-10-23T12:00:00+08:00'}}},stage='delivery')
    assert not errors


def test_failed_review_requires_independent_confirmation():
    rv={'verdict':'FAIL','final_status':'PASS','reviewer':'独立审查者','reviewed_at':'2026-10-23T11:00:00+08:00','findings':['F1 S1 方向错误'],
        'remediated':['F1 已修正'],
        'confirmation':{'status':'PASS','reviewer':'独立审查者','confirmed_at':'2026-10-23T12:00:00+08:00',
                        'items':[{'id':'F1','status':'PASS','evidence':'回归测试通过'}]}}
    assert not rr._validate_review({'meta':{'review':rv}},stage='delivery')[0]
    rv['confirmation']['items']=[]
    assert rr._validate_review({'meta':{'review':rv}},stage='delivery')[0]


def test_named_aspects_and_shared_role(ben):
    from lib import verdicts, frames
    fr=frames.resolve(ben.subject,'dual')
    assert verdicts._aspect_between(ben.subject,'Venus','Venus',frame=fr) is None
    hit=verdicts._aspect_between(ben.subject,'Sun','Mercury',frame=fr)
    if hit:
        assert {'figure','separation','deviation','direction_cn','coordinate'} <= hit.keys()
        assert '实际相距' in verdicts._aspect_label(hit)
    for mode in ('modern','classical','dual'):
        vs=verdicts.build(ben.subject,frame=frames.resolve(ben.subject,mode))
        assert all(not v.p3.startswith(('成','不成','无成事机制')) for v in vs)
        assert all('比同龄人慢' not in v.reading for v in vs)


def test_default_sensitivity_compares_real_scenarios(ben):
    from lib import birth_sensitivity
    p=ben.to_params()
    p['config']['house_system_id']='P'
    result=birth_sensitivity.compute(p)
    assert [s['offset_minutes'] for s in result['scenarios']]==[-15,0,15]
    assert result['user_time_uncertainty'] is None
    assert all(len(s['angles'])==4 and len(s['whole_sign_rulers'])==12 for s in result['scenarios'])
    # v1.27-N14：四轴逐轴偏移/跨度必须落盘，且跨 0° 由最短角距处理
    assert set(result['angle_span']) == set(birth_sensitivity.AXES)
    for s in result['scenarios']:
        assert set(s['angle_offset_from_base']) == set(birth_sensitivity.AXES)
    assert all(v == 0 for v in result['scenarios'][1]['angle_offset_from_base'].values())
    md = birth_sensitivity.markdown(result)
    assert 'DSC 下降' in md and 'IC 天底' in md and '四轴偏移' in md
    assert '不是已知出生误差' in md
    assert '未计算' in birth_sensitivity.markdown(None)


def test_sect_membership_matches_planet_definitions():
    from lib import classical as cl
    assert set(cl.SECT_MEMBERSHIP['day']['in'])==set(cl.DIURNAL_PLANETS)
    assert set(cl.SECT_MEMBERSHIP['night']['in'])==set(cl.NOCTURNAL_PLANETS)
    assert cl.SECT_MALEFIC=={'day':'Saturn','night':'Mars'}


def test_range_section_replaces_fixed_withdrawal_template():
    text=('这是有条件的传统倾向，不代表已经发生。'*12
          +'\n\n**能做的方向**：\n- 核对事实\n- 记录变化\n\n**适用范围**：只讨论本命倾向，参照集中敏感性分析。')
    errors,warnings=rr._validate_plain_layer({'md_full':{'06':'### 求财\n\n**AI解读**：'+text}})
    assert not errors
    assert not any('不确定与撤回' in w or '缺单独' in w for w in warnings)


@pytest.mark.parametrize('reviewer,confirmed_at', [('乙','2026-10-23T12:00:00+08:00'),('甲','任意字符串'),
                                                ('甲','2026-10-23T12:00:00'),('甲','2026-10-23T10:00:00+08:00')])
def test_confirmation_identity_and_time_are_checked(reviewer,confirmed_at):
    rv={'verdict':'FAIL','reviewer':'甲','reviewed_at':'2026-10-23T11:00:00+08:00','final_status':'PASS',
        'findings':['F1 S2 方向错误'],'remediated':['F1 修正'],
        'confirmation':{'status':'PASS','reviewer':reviewer,'confirmed_at':confirmed_at,
                        'items':[{'id':'F1','status':'PASS','evidence':'独立重算通过'}]}}
    assert rr._validate_review({'meta':{'review':rv}},stage='delivery')[0]


def test_actual_mode_and_house_system_are_replayable(tmp_path):
    import json
    from conftest import run,CHART_CMDS
    result=run(['scripts/chart.py',*CHART_CMDS['本人'],'--tradition','dual','--house-system','K','--outdir',str(tmp_path)])
    assert result.returncode==0,result.stderr
    data=json.loads((tmp_path/'chart-data.json').read_text(encoding='utf-8'))
    assert '--tradition dual' in data['command'] and '--house-system K' in data['command']
    rd=rr.load_report(tmp_path)
    assert not rr._validate_command(rd)[0]
    rd['meta']['command']=rd['meta']['command'].replace('--tradition dual','')
    assert rr._validate_command(rd)[0]


def test_real_review_payload_keeps_finding_ids():
    review=rr._parse_review('## 独立审查结论\n- verdict: FAIL\n- reviewer: 甲\n'
                           '- reviewed_at: 2026-10-23T11:00:00+08:00\n'
                           '- findings: F1 S2 scripts/lib/frames.py:310：方向错误\n'
                           '- remediated: F1 修复：改用解析方向\n- final_status: PASS\n')
    assert review['findings']==['F1 S2 scripts/lib/frames.py:310：方向错误']
    assert review['remediated']==['F1 修复：改用解析方向']
    review['confirmation']={'status':'PASS','reviewer':'甲','confirmed_at':'2026-10-23T12:00:00+08:00',
                            'items':[{'id':'F1','status':'PASS','evidence':'独立重算通过'}]}
    assert not rr._validate_review({'meta':{'review':review}},stage='delivery')[0]
