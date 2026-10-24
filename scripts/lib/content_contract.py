"""v1.28 内容契约：只自动核查事实及连接，不冒充语义审查。"""
from __future__ import annotations

import copy
import re
from lib import anchors
from lib.verdicts import TOPICS

DIMENSIONS = {
    'self': '表达方式与行动条件', 'wealth': '收入渠道与积累', 'career': '发展动力与代价',
    'love': '吸引、相处与承诺', 'health': '体质与消耗', 'study': '学习资源与投入',
    'family': '家庭支持与责任', 'children': '养育投入与支持', 'friends': '人际支持与合作',
    'relocation': '迁移条件与牵连', 'journey': '出行目的与准备条件',
    'litigation': '争议处理与利益协调', 'lost': '财物管理与核对习惯',
}
CHECKS = {
    'self': '核对实际投入最多的领域，以及表达、作品与组织职责各占多少。',
    'wealth': '分别核对收入连续性、固定支出责任及持续结余；长期稳定结余削弱积累承压的解释。',
    'career': '核对实际职责、可支配资源与协调成本；职权与回报不能互相替代。',
    'love': '核对承诺是否清楚及分歧是否得到解决；长期稳定关系削弱反复磨合的解释。',
    'health': '实际体检、症状与作息由现实资料核对；盘内状态不代表恢复力或诊断。',
    'study': '核对训练投入、课程资源与完成情况；资源条件不能直接代表成绩。',
    'family': '核对住房、家务照护与经济分担；稳定支持削弱家庭责任偏重的解释。',
    'children': '核对本人养育意愿、照护分工与支持资源；不由评分推定生育能力、数量或时间。',
    'friends': '核对实际合作的兑现与责任分配；持续可靠支持削弱助力不足的解释。',
    'relocation': '核对工作、住房与照护牵连；实际准备完备削弱迁移受限的解释。',
    'journey': '核对出行目的、手续与资源准备；行程结果须按具体事件另核。',
    'litigation': '核对争议事实与证据；具体案件由适用法律和程序判断。',
    'lost': '缺少具体失物事件资料，仅整理保管、交接与凭据核对，不判断寻回概率或方位。',
}


def pointer(data, ref):
    """严格解析本地 JSON Pointer；缺失与空值不同。"""
    if not isinstance(ref, str) or not ref.startswith('#/'):
        raise ValueError('事实引用须为本地 JSON Pointer')
    value = data
    for token in ref[2:].split('/'):
        key = token.replace('~1', '/').replace('~0', '~')
        value = value[int(key)] if isinstance(value, list) else value[key]
    return value


def build(data):
    """从已有计算结果建立待填写判断链；不生成命主经历或人生结果。"""
    params = data.get('params') or {}
    coordinate = ((params.get('config') or {}).get('tradition') or 'modern')
    coordinate = 'whole_sign+sign_aspect' if coordinate in ('classical', 'dual') else 'engine_house+orb'
    rulers = (data.get('classical') or {}).get('house_rulers') or []
    planets = params.get('planets') or {}
    chains = []
    for topic in TOPICS:
        evidence = []
        for i, row in enumerate(rulers):
            if row.get('house') not in topic.houses:
                continue
            evidence.append({'ref': f'#/classical/house_rulers/{i}', 'value': copy.deepcopy(row)})
            for key, planet in planets.items():
                if planet.get('name') == row.get('classical'):
                    evidence.append({'ref': f'#/params/planets/{key}', 'value': copy.deepcopy(planet)})
        evidence = list({item['ref']: item for item in evidence}.values())
        chains.append({'id': topic.key, 'topic': topic.name, 'kind': 'natal_theme',
                       'object': DIMENSIONS[topic.key], 'coordinate': coordinate,
                       'evidence': evidence, 'rules': [dict(topic.anchors)['P2']],
                       'conclusion': '', 'scope': '', 'counter_condition': CHECKS[topic.key],
                       'reality_status': 'not_checked', 'user_evidence': [],
                       'time_precision': 'annual_background', 'status': 'draft'})
    # 审查状态仅取真实 07 记录，不另设会与审查面板漂移的第二状态。
    return {'version': '1.28', 'chains': chains, 'synthesis': [], 'years': []}


def preface(contract):
    """旧版可读取，新生成报告留出统一总论及术语说明位置。"""
    return ['### 全盘总论', '', '⛔ 待填写三条有依据的全盘主线', '',
            '### 阅读口径', '',
            '本报告将本命结构与年度背景分开。盘内强度描述象征星资源，不是人生评分。'
            '现代段用引擎宫制及容许度相位；古典段用整宫及星座关系，各自口径见证据区。'
            '出生时间的分析场景与实际结果集中见本命盘敏感性分析。现实经历尚未核验。', '',
            '主星限的年层与月限属同一技法；接纳表示传统上的支持关系，相位表示联系。'
            '入相、出相说明几何误差的变化；太阳弧年度切片只作背景。'
            '健康、财务、法律专题的现实决定分别依据医生、财务专业人士及律师意见。', '']


def norm(text):
    return re.sub(r'[\s*`]', '', text)


def validate_report_content(rd):
    """畸形外部 JSON 必须可读阻断，不因类型错误崩溃或降级。"""
    try:
        return _validate_report_content(rd)
    except (KeyError, IndexError, TypeError, AttributeError, ValueError) as exc:
        return [f'判断链结构不合法：{type(exc).__name__}，请重建或修正输入'], []


def _validate_report_content(rd):
    """结构和事实校验不能代替对解释跨度、主次及文风的人工验收。"""
    errors, warnings = [], []
    meta = rd.get('meta') or {}
    contract = meta.get('content_contract')
    if contract is None:
        return [], ['判断链未记录（旧报告兼容；不表示内容已通过）']
    if not isinstance(contract, dict) or contract.get('version') != '1.28':
        return ['判断链契约类型或版本错误'], []
    source = meta.get('content_source') or {}
    expected = build(source)
    chains = contract.get('chains')
    if not isinstance(chains, list) or len(chains) != len(TOPICS):
        return ['判断链必须逐项覆盖十三主题'], []
    indexed = {c.get('id'): c for c in chains if isinstance(c, dict)}
    if len(indexed) != len(TOPICS) or set(indexed) != {t.key for t in TOPICS}:
        return ['判断链编号缺失、重复或未知'], []
    md = (rd.get('md_full') or {}).get('06', '')
    blocks = {m[1].strip(): m[2] for m in re.finditer(r'^### ([^\n]+)\n(.*?)(?=^### |\Z)', md, re.M | re.S)}
    for exp in expected['chains']:
        c = indexed[exp['id']]
        label = exp['topic']
        for key in ('kind', 'object', 'coordinate', 'evidence', 'rules'):
            if c.get(key) != exp[key]:
                errors.append(f'{label} 判断链 {key} 与本次计算/主题规则不一致')
        if not exp['evidence']:
            errors.append(f'{label} 缺少本次计算的事实依据')
        for fact in c.get('evidence', []):
            try:
                if pointer(source, fact['ref']) != fact['value']:
                    errors.append(f'{label} 事实快照不一致')
            except (KeyError, IndexError, ValueError, TypeError):
                errors.append(f'{label} 引用了不存在的事实字段')
        if any(not anchors.resolve(r) for r in c.get('rules', [])):
            errors.append(f'{label} 引用了不存在的解释规则')
        if c.get('status') == 'draft':
            warnings.append(f'⛔ {label} 判断链待填写及内容验收')
            continue
        if c.get('status') != 'written':
            errors.append(f'{label} 判断链状态未知')
        human = blocks.get(label, '').split('#### 底稿', 1)[0]
        if not human or '⛔' in human:
            errors.append(f'{label} 缺主题正文')
        for key in ('conclusion', 'scope', 'counter_condition'):
            if not isinstance(c.get(key), str) or not c[key].strip():
                errors.append(f'{label} 缺 {key}')
            elif norm(c[key]) not in norm(human):
                errors.append(f'{label} {key} 未在对应正文中呈现')
        if c.get('reality_status') != 'not_checked' or c.get('user_evidence'):
            errors.append(f'{label} 尚未提供可信用户经历输入接口，不得登记为已核验')
        if c.get('time_precision') != 'annual_background':
            errors.append(f'{label} 没有精确重叠计算，不得提升时间精度')
        # 这些是已知确定性越界形式；其他语义问题由内容验收发现。
        for pattern in (r'(?:健康|求财|感情|家宅|子女).{0,8}(?:断[「“]?成|断[「“]?不成|没有成事机制)',
                        r'比同龄人.{0,4}(?:慢|落后)', r'(?:必然|注定|一定).{0,5}(?:发财|离婚|无子|找回)',
                        r'你(?:已经|一直|从小).{0,25}', r'可以动手的窗口', r'缺第三套'):
            if re.search(pattern, norm(human)):
                errors.append(f'{label} 含无依据的经历、结果或时间升级')
        if any(word in human for word in ('防假读', '供人话层', 'agent复核', '本库', '判据')):
            errors.append(f'{label} 正文含内部执行措辞')
    syn = contract.get('synthesis')
    if not isinstance(syn, list) or len(syn) != 3:
        warnings.append('⛔ 全盘总论须有三条核心主线')
    else:
        for line in syn:
            if (not isinstance(line, dict) or not line.get('claims')
                    or not set(line['claims']) <= set(indexed)
                    or not line.get('text') or norm(line['text']) not in norm(blocks.get('全盘总论', ''))):
                errors.append('全盘主线的主题引用或正文不一致')
    rng = source.get('range') or {}
    wanted = list(range(rng['start_year'], rng['end_year'] + 1)) if rng.get('start_year') and rng.get('end_year') else []
    years = contract.get('years')
    if not isinstance(years, list) or [y.get('year') for y in years if isinstance(y, dict)] != wanted:
        warnings.append('⛔ 年度主线未逐年覆盖计算范围')
    else:
        for y in years:
            if not y.get('text') or norm(y['text']) not in norm(blocks.get('年度主线', '')):
                errors.append('年度主线登记与正文不一致')
            if y.get('precision') != 'annual_background':
                errors.append('年度主线时间精度越界')
            for ref in y.get('evidence', []):
                try:
                    item = pointer(source, ref)
                    if not ref.startswith('#/timing/'):
                        errors.append('年度主线须引用实际时间计算字段')
                    if isinstance(item, dict):
                        sample_year = item.get('year') or str(item.get('year_start') or '')[:4]
                        if sample_year and str(sample_year) != str(y['year']):
                            errors.append('年度主线引用了其他年份的证据')
                except (ValueError, KeyError, IndexError, TypeError):
                    errors.append('年度主线引用不存在的计算结果')
            if not y.get('evidence'):
                errors.append('年度主线缺计算依据')
            # 年度文字通常同时解释年主星的本命状态；时间证据与本命证据不能互相替代。
            claims = y.get('claims')
            if not isinstance(claims, list) or not claims or not set(claims) <= set(indexed):
                errors.append('年度主线缺少有效的本命判断链关联')
            else:
                required = {fact['ref'] for key in claims for fact in indexed[key]['evidence']}
                natal_refs = y.get('natal_evidence')
                if not isinstance(natal_refs, list) or set(natal_refs) != required:
                    errors.append('年度主线的本命事实引用未完整登记')
                else:
                    for ref in natal_refs:
                        try:
                            pointer(source, ref)
                        except (KeyError, IndexError, TypeError, ValueError):
                            errors.append('年度主线引用不存在的本命事实')
                for ref in y.get('evidence', []):
                    item = pointer(source, ref)
                    lord = item.get('lord_cn') if isinstance(item, dict) else None
                    linked_lords = {fact['value'].get('name_cn')
                                    for key in claims for fact in indexed[key]['evidence']
                                    if isinstance(fact.get('value'), dict)}
                    if lord and lord not in linked_lords:
                        errors.append('年度主线未关联年主星的本命事实')
            if any(token in y.get('text', '') for token in ('可以动手的窗口', '全年最佳', '缺第三套')):
                errors.append('年度主线将背景升级为行动窗口或重复计数')
    return errors, warnings


def compose(data, original, payload):
    """事务前先构造并校验内存结果；生成文字仅以 06 为权威。"""
    contract = copy.deepcopy(data['content_contract'])
    contract.pop('content_review', None)
    cards = payload['cards']
    for chain in contract['chains']:
        card = cards[chain['id']]
        chain.update({key: card[key] for key in ('conclusion', 'scope', 'counter_condition')})
        chain['status'] = 'written'
        pattern = r'(^### ' + re.escape(chain['topic']) + r'\n)(.*?)(?=^### |\Z)'
        def replace(m):
            draft = m[2].split('#### 底稿', 1)
            if len(draft) != 2:
                raise ValueError('缺底稿，禁止覆盖')
            return m[1] + '\n**AI解读**：' + card['body'].strip() + '\n\n#### 底稿' + draft[1]
        original, n = re.subn(pattern, replace, original, count=1, flags=re.M | re.S)
        if n != 1:
            raise ValueError('主题缺失：' + chain['topic'])
    contract['synthesis'] = payload['synthesis']
    contract['years'] = payload['years']
    for heading, body in (
        ('全盘总论', '\n\n'.join(line['text'] for line in payload['synthesis'])),
        ('年度主线', '\n\n'.join(y['text'] for y in payload['years']))):
        original = re.sub(r'^### ' + heading + r'\n.*?(?=^### |\Z)', '', original, flags=re.M | re.S)
        insertion = f'### {heading}\n\n{body}\n\n'
        if heading == '全盘总论':
            original = re.sub(r'(?m)^## 正文\n+', lambda _: '## 正文\n\n'+insertion, original, count=1)
        elif payload['years']:
            original = original.rstrip() + '\n\n' + insertion
    # 完成稿不能在折叠工程信息里仍声称尚未写作或要求继续摘录。
    original = original.replace('解读与 references 摘录按交付流程补齐', '解读已按判断链写入，规则引用已核对')
    original = original.replace('已加载 references：无（脚本不加载解读知识）；本步 references 路由如下：',
                                '已加载 references：依据本次判断链逐项核对；参考条目如下：')
    original = original.replace('本节 references 关键句摘录：逐条摘 1–2 句（只写文件名不算）',
                                '判断链事实与规则引用：见 chart-data.json#/content_contract；独立审查见 07')
    original = original.replace('门禁自检：底稿已生成；解读与 references 摘录由交付流程补齐',
                                '门禁自检：解读已写入；自动检查只核结构和引用，实际内容验收见 07')
    rd = {'meta': {'content_contract': contract, 'content_source': data}, 'md_full': {'06': original}}
    errors, warnings = validate_report_content(rd)
    if errors or any('⛔' in w for w in warnings):
        raise ValueError('\n'.join(errors + warnings))
    return contract, original
