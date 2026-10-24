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
    return {'version': '1.28', 'chains': chains, 'synthesis': [], 'years': [],
            # 新生成稿要求年化宫主按“该宫行+该星”留证；旧契约缺此标记时仍可读取。
            'profection_evidence_version': 1,
            # 这是写作规划槽位，不含评分；逐条人工填写理由后才进入验收。
            'synthesis_plan': {'version': '1', 'candidates': [], 'synthesis': [],
                               'cards': [], 'year_techniques': []}}


def preface(contract):
    """旧版可读取，新生成报告留出统一总论及术语说明位置。"""
    return ['### 全盘总论', '', '⛔ 待填写三条有依据的全盘主线', '',
            '### 阅读口径', '',
            '本报告将本命结构与年度背景分开。盘内强度描述象征星资源，不是人生评分。'
            '现代段用引擎宫制及容许度相位；古典段用整宫及星座关系，各自口径见证据区。'
            '出生时间的分析场景与实际结果集中见本命盘敏感性分析。现实经历尚未核验。', '',
            '主星限的年层与月限属同一技法；接纳表示传统上的支持关系，相位表示联系。'
            '入相、出相说明几何误差的变化；太阳弧年度切片只作背景。'
            '健康、财务、法律专题的现实决定分别依据医生、财务专业人士及律师意见。'
            '全局术语注释集中列于文末，卡片注释仅在正文引用时出现在对应卡片末尾。', '']


def norm(text):
    return re.sub(r'[\s*`]', '', text)


def _reader_note_refs(text):
    """提取正文中的全局术语和卡片局部编号。"""
    return re.findall(r'(?<!\\)\[(G\d+|\d+)\]', text or '')


def _reader_note_contract_errors(reader_notes, md, chains, required=False):
    """检查注释契约与 06 渲染是否一致，不评估注释语义。"""
    if reader_notes is None:
        return ['v1.28.2 完整正文必须显式登记 reader_notes'] if required else []
    if not isinstance(reader_notes, dict) or set(reader_notes) != {'glossary', 'cards'}:
        return ['reader_notes 必须包含 glossary 列表与 cards 映射']
    glossary, cards = reader_notes.get('glossary'), reader_notes.get('cards')
    if not isinstance(glossary, list) or not isinstance(cards, dict):
        return ['reader_notes 的 glossary/cards 类型错误']
    errors, glossary_rows, card_rows = [], {}, {}
    topics = {c.get('topic') for c in chains if isinstance(c, dict)}
    if any(not isinstance(key, str) or key not in topics for key in cards):
        errors.append('reader_notes.cards 含未知中文主题名')

    def rows(values, pattern, label):
        result = {}
        if not isinstance(values, list):
            errors.append(f'{label} 必须是列表')
            return result
        for item in values:
            if not isinstance(item, dict) or set(item) != {'id', 'text'}:
                errors.append(f'{label} 含畸形注释记录')
                continue
            note_id, text = item.get('id'), item.get('text')
            if not isinstance(note_id, str) or not re.fullmatch(pattern, note_id):
                errors.append(f'{label} 注释编号格式错误')
            elif not isinstance(text, str) or not text.strip():
                errors.append(f'{label} 注释内容不能为空')
            elif note_id in result:
                errors.append(f'{label} 注释编号重复：{note_id}')
            else:
                result[note_id] = text.strip()
        return result

    glossary_rows = rows(glossary, r'G[1-9]\d*', 'reader_notes.glossary')
    for topic, values in cards.items():
        card_rows[topic] = rows(values, r'[1-9]\d*', f'reader_notes.cards.{topic}')

    # 去掉已渲染的全局注释区，防止注释自身形成虚假的正文引用。
    clean_md = re.sub(r'^### 全局术语注释\n.*\Z', '', md or '', flags=re.M | re.S)
    card_bodies, outside = {}, clean_md
    for chain in chains:
        topic = chain.get('topic') if isinstance(chain, dict) else None
        if not topic:
            continue
        match = re.search(r'^### ' + re.escape(topic) + r'\n(.*?)(?=^### |\Z)', clean_md, re.M | re.S)
        section = match.group(1) if match else ''
        body = section.split('#### 底稿', 1)[0]
        body = re.split(r'^\*\*注释\*\*\s*$', body, maxsplit=1, flags=re.M)[0]
        card_bodies[topic] = body
        outside = re.sub(r'^### ' + re.escape(topic) + r'\n.*?(?=^### |\Z)', '', outside, flags=re.M | re.S)
    # 全局术语引用只认阅读正文，不让底稿或注释内容自引通过。
    outside_body = re.sub(r'^#### 底稿\n.*?(?=^### |\Z)', '', outside, flags=re.M | re.S)
    glossary_refs = set(re.findall(r'(?<!\\)\[(G\d+)\]', outside_body))
    for body in card_bodies.values():
        glossary_refs.update(ref for ref in _reader_note_refs(body) if ref.startswith('G'))
    for ref in glossary_refs - set(glossary_rows):
        errors.append(f'正文引用未登记的全局术语注释：[{ref}]')
    for ref in set(glossary_rows) - glossary_refs:
        errors.append(f'全局术语注释未被正文引用：{ref}')
    if any(not ref.startswith('G') for ref in _reader_note_refs(outside)):
        errors.append('卡片局部注释编号出现在卡片正文以外')
    for topic, body in card_bodies.items():
        refs = {ref for ref in _reader_note_refs(body) if not ref.startswith('G')}
        registered = card_rows.get(topic, {})
        for ref in refs - set(registered):
            errors.append(f'{topic} 卡引用未登记的局部注释：[{ref}]')
        for ref in set(registered) - refs:
            errors.append(f'{topic} 卡局部注释未被正文引用：{ref}')

    # 对比实际 06 的注释区，防止只修改正文文件或只改结构化 JSON。
    for topic, body in card_bodies.items():
        refs = set(_reader_note_refs(body))
        used = [f'[{n}] {text}' for n, text in card_rows.get(topic, {}).items()
                if n in refs]
        match = re.search(r'^### ' + re.escape(topic) + r'\n(.*?)(?=^### |\Z)', md or '', re.M | re.S)
        section = match.group(1).split('#### 底稿', 1)[0] if match else ''
        note = re.search(r'^\*\*注释\*\*\s*\n(.*)\Z', section, re.M | re.S)
        actual = [line.strip() for line in note.group(1).splitlines() if line.strip()] if note else []
        if actual != used:
            errors.append(f'{topic} 卡注释渲染与结构化记录不一致')
    expected_glossary = [f'[{n}] {text}' for n, text in glossary_rows.items() if n in glossary_refs]
    note = re.search(r'^### 全局术语注释\n(.*)\Z', md or '', re.M | re.S)
    actual_glossary = [line.strip() for line in note.group(1).splitlines() if line.strip()] if note else []
    if actual_glossary != expected_glossary:
        errors.append('全局术语注释渲染与结构化记录不一致')
    return errors


def _leading_year(text):
    """只读正文开头的年度标签，不把后文提到的生日/跨年年份混作主年份。"""
    if not isinstance(text, str):
        return None
    head = re.sub(r'^[\s>#\-【\[（(]+', '', text).lstrip('*`')
    match = re.match(r'((?:19|20)\d{2})(?=\s*(?:年|年度|[-/.：:｜|]))', head)
    return int(match.group(1)) if match else None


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
    # 取报告与来源版本中较新者，防止旧快照或旧报告字段隐去新契约门禁。
    version_matches = [match for value in (rd.get('skill_version'), source.get('skill_version'))
                       if (match := re.match(r'^(\d+)\.(\d+)\.(\d+)', str(value or '0')))]
    versions = [tuple(map(int, match.groups())) for match in version_matches]
    version_match = max(version_matches, key=lambda match: tuple(map(int, match.groups()))) if versions else None
    version_text = '.'.join(map(str, max(versions))) if versions else '0'
    new_version = bool(version_match and tuple(map(int, version_match.groups())) >= (1, 28, 1))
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
            if new_version:
                heading_year = _leading_year(y.get('text', ''))
                if heading_year is None:
                    errors.append('年度主线缺结构化开头主年份标签')
                elif heading_year != y.get('year'):
                    errors.append('年度主线开头主年份标签与登记年份不一致')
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
                profection_refs = []
                for ref in y.get('evidence', []):
                    item = pointer(source, ref)
                    lord = item.get('lord_cn') if isinstance(item, dict) else None
                    is_profection = ref.startswith('#/timing/profection/')
                    if is_profection:
                        house_ok = isinstance(item, dict) and isinstance(item.get('house'), int) and 1 <= item['house'] <= 12
                        lord_ok = isinstance(item, dict) and isinstance(item.get('lord_cn'), str) and bool(item['lord_cn'].strip())
                        if new_version and not (house_ok and lord_ok):
                            errors.append('年度主线年化宫主证据缺合法 house/lord_cn')
                        if (house_ok and lord_ok and
                                (contract.get('profection_evidence_version') == 1 or new_version)):
                            profection_refs.append((ref, item))
                    linked_lords = {fact['value'].get('name_cn')
                                    for key in claims for fact in indexed[key]['evidence']
                                    if isinstance(fact.get('value'), dict)}
                    if lord and lord not in linked_lords:
                        errors.append('年度主线未关联年主星的本命事实')
                if profection_refs:
                    expected_proof = []
                    for _, item in profection_refs:
                        expected_proof.extend(_profection_role_refs(source, item))
                    expected_proof = list(dict.fromkeys(expected_proof))
                    supplied = y.get('profection_evidence')
                    if (not expected_proof or not isinstance(supplied, list)
                            or not all(isinstance(ref, str) for ref in supplied)
                            or not set(expected_proof) <= set(supplied)):
                        errors.append('年度主线宫主角色证据未精确对应年化宫行及行星')
                    else:
                        for ref in supplied:
                            try:
                                pointer(source, ref)
                            except (KeyError, IndexError, TypeError, ValueError):
                                errors.append('年度主线宫主角色证据引用不存在')
            if any(token in y.get('text', '') for token in ('可以动手的窗口', '全年最佳', '缺第三套')):
                errors.append('年度主线将背景升级为行动窗口或重复计数')
    plan = contract.get('synthesis_plan')
    if isinstance(plan, dict) and any(plan.get(k) for k in ('candidates', 'synthesis', 'cards', 'year_techniques')):
        errors.extend(_validate_synthesis_plan(plan, source, indexed, wanted))
    new_written = bool(new_version
                       and all(indexed[k].get('status') == 'written' for k in indexed))
    if new_written:
        if not (isinstance(plan, dict) and all(plan.get(k) for k in ('candidates', 'synthesis', 'cards'))
                and isinstance(plan.get('year_techniques'), list)):
            errors.append('v1.28.1 完整正文必须填写可追溯综合计划')
        if not isinstance(contract.get('loaded_rules'), list) or not contract['loaded_rules']:
            errors.append('v1.28.1 完整正文必须登记本次实际加载的规则引用')
    notes_required = bool(new_written and version_match
                          and tuple(map(int, version_match.groups())) >= (1, 28, 2))
    errors.extend(_reader_note_contract_errors(contract.get('reader_notes'), md, chains,
                                                required=notes_required))
    return errors, warnings


def _profection_role_refs(source, item):
    """取年化宫位对应的整行宫主记录及其实际行星事实指针。"""
    house, lord_cn = item.get('house'), item.get('lord_cn')
    rulers = ((source.get('classical') or {}).get('house_rulers') or [])
    planets = ((source.get('params') or {}).get('planets') or {})
    for i, row in enumerate(rulers):
        if row.get('house') != house or row.get('classical_cn') != lord_cn:
            continue
        for key, planet in planets.items():
            if planet.get('name') == row.get('classical') and planet.get('name_cn') == lord_cn:
                return [f'#/classical/house_rulers/{i}', f'#/params/planets/{key}']
    return []


def _valid_year_ref(source, ref, year, technique):
    """只接受指向所选技法实际计算结果且日期/年份覆盖目标年的引用。"""
    if not isinstance(ref, str) or not ref.startswith('#/'):
        return False
    try:
        item = pointer(source, ref)
    except (KeyError, IndexError, TypeError, ValueError):
        return False
    path = ref.lower()
    categories = {
        'tertiary_progression': ('#/tertiary/',),
        'firdaria': ('#/timing/firdaria/',),
        'solar_arc': ('#/timing/solar_arc/', '#/timing/solar_arc_by_year/'),
        'solar_return': ('#/solar_returns/',),
        'lunar_return': ('#/lunar_returns/',),
        'transit': ('#/transit/', '#/transits/', '#/timing/transit/'),
    }
    # 技法名称必须是根级计算路径前缀，防止伪造字段或深层同名字段被当成证据。
    if not any(path.startswith(prefix) for prefix in categories[technique]):
        return False
    if isinstance(item, dict):
        if technique == 'firdaria':
            # 法达 JSON 行可能按主/次限区间去重；行内 year 只是抽样标识。
            for first_key, last_key in (('major_start', 'major_end'), ('sub_start', 'sub_end')):
                start, end = item.get(first_key), item.get(last_key)
                if (isinstance(start, str) and isinstance(end, str)
                        and start[:4].isdigit() and end[:4].isdigit()
                        and int(start[:4]) <= int(year) <= int(end[:4])):
                    return True
            return False
        for key in ('year', 'target_year', 'calendar_year'):
            if item.get(key) is not None:
                return str(item[key]) == str(year)
        start = next((item.get(key) for key in ('year_start', 'start')
                      if isinstance(item.get(key), str) and item[key][:4].isdigit()), None)
        end = next((item.get(key) for key in ('year_end', 'end')
                    if isinstance(item.get(key), str) and item[key][:4].isdigit()), None)
        if start or end:
            first, last = int((start or end)[:4]), int((end or start)[:4])
            return first <= int(year) <= last
        for key in ('date', 'datetime'):
            value = item.get(key)
            if isinstance(value, str) and len(value) >= 4 and value[:4].isdigit():
                return value[:4] == str(year)
    # 年度映射的值有时本身是数字/表格；年份须由 JSON Pointer 的键显式给出。
    return str(year) in ref.split('/')


def _validate_synthesis_plan(plan, source, indexed, wanted):
    """综合计划只校验证据可追溯及人工理由完整，不对理由做关键词或分数替代。"""
    errors = []
    if not isinstance(plan, dict) or plan.get('version') != '1':
        return ['综合计划结构或版本错误']
    candidates = plan.get('candidates')
    if not isinstance(candidates, list):
        return ['综合计划候选结构列表无效']
    ids = set()
    candidate_topics = {}
    for candidate in candidates:
        if not isinstance(candidate, dict) or not isinstance(candidate.get('id'), str) or candidate['id'] in ids:
            errors.append('综合计划候选编号缺失或重复')
            continue
        ids.add(candidate['id'])
        if candidate.get('decision') not in ('adopted', 'deweighted') or not candidate.get('reason', '').strip():
            errors.append('综合计划候选须记录采用状态及人工理由')
        topics = candidate.get('topics')
        if not isinstance(topics, list) or not topics or not set(topics) <= set(indexed):
            errors.append('综合计划候选主题关联无效')
        else:
            candidate_topics[candidate['id']] = set(topics)
        evidence = candidate.get('evidence')
        if not isinstance(evidence, list) or not evidence:
            errors.append('综合计划候选缺真实结构指针')
            continue
        for fact in evidence:
            ref = fact.get('ref') if isinstance(fact, dict) else None
            if not isinstance(ref, str) or not ref.startswith(('#/aspects/', '#/patterns/', '#/classical/receptions/', '#/params/planets/', '#/classical/house_rulers/')):
                errors.append('综合计划候选引用范围不是已计算相位、格局、接纳、宫主行或行星事实')
                continue
            try:
                actual = pointer(source, ref)
                if actual != fact.get('value'):
                    errors.append('综合计划候选事实快照与本次计算不一致')
                if isinstance(actual, dict) and {actual.get('p1'), actual.get('p2')} <= {'Ascendant', 'Midheaven', 'Descendant', 'Imum Coeli'}:
                    errors.append('综合计划不得把四轴之间机械相位列为候选结构')
            except (KeyError, IndexError, TypeError, ValueError):
                errors.append('综合计划候选引用不存在')
    for field, expected_count, label in (('synthesis', 3, '三条总论'), ('cards', len(indexed), '十三主题卡')):
        rows = plan.get(field)
        if not isinstance(rows, list) or len(rows) != expected_count:
            errors.append(f'综合计划未覆盖{label}')
            continue
        seen = set()
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get('reason'), str) or not row['reason'].strip():
                errors.append(f'综合计划{label}缺人工综合理由')
                continue
            key = row.get('index') if field == 'synthesis' else row.get('topic')
            if key in seen:
                errors.append(f'综合计划{label}存在重复项')
            seen.add(key)
            row_refs = []
            ref_fields = ('evidence_ids',) if field == 'synthesis' else ('supporting', 'challenging')
            for refs_field in ref_fields:
                vals = row.get(refs_field, [])
                if not isinstance(vals, list) or not set(vals) <= ids:
                    errors.append(f'综合计划{label}引用未知候选')
                elif field == 'cards' and any(key not in candidate_topics.get(cid, set()) for cid in vals):
                    errors.append('综合计划主题卡关联了其他主题的结构证据')
                else:
                    row_refs.extend(vals)
            if not row_refs:
                errors.append(f'综合计划{label}缺少支持判断的结构指针')
            if field == 'synthesis':
                claims = row.get('claims')
                if not isinstance(claims, list) or not claims or not set(claims) <= set(indexed):
                    errors.append('综合计划总论缺少主题关联')
                elif any(not candidate_topics.get(cid, set()).intersection(claims)
                         for cid in row.get('evidence_ids', []) if cid in ids):
                    errors.append('综合计划总论引用的结构未关联所述主题')
        if field == 'synthesis' and seen != {1, 2, 3}:
            errors.append('综合计划三条总论编号必须为 1 至 3')
        if field == 'cards' and seen != set(indexed):
            errors.append('综合计划主题卡须恰好覆盖十三主题')
    techniques = plan.get('year_techniques')
    if not isinstance(techniques, list):
        errors.append('年度技法取舍记录无效')
    else:
        coverage = {y: False for y in wanted}
        for row in techniques:
            if not isinstance(row, dict):
                errors.append('年度技法取舍项结构无效')
                continue
            year, technique = row.get('year'), row.get('technique')
            refs = row.get('evidence', [])
            if year not in coverage or technique not in ('tertiary_progression', 'firdaria', 'solar_arc', 'solar_return', 'lunar_return', 'transit'):
                errors.append('年度技法取舍项年份或技法未知')
                continue
            coverage[year] = True
            if row.get('decision') not in ('adopted', 'not_adopted') or not isinstance(row.get('reason'), str) or not row['reason'].strip():
                errors.append('年度技法取舍须记录采用状态及人工理由')
            if row.get('precision') != 'annual_background':
                errors.append('年度技法取舍不得提升为月/日/事件精度')
            if not isinstance(refs, list) or (row.get('decision') == 'adopted' and not refs):
                errors.append('采用的年度技法必须附计算结果指针')
            elif any(not _valid_year_ref(source, ref, year, technique) for ref in refs):
                errors.append('年度技法指针缺失、技法类别不符或不覆盖所登记年份')
            elif technique == 'solar_arc' and row.get('decision') == 'adopted':
                # 年度旋转弧值只是计算量，不能替代实际推进星与本命点的接触。
                contacts = [pointer(source, ref) for ref in refs]
                if not any(isinstance(item, dict)
                           and all(isinstance(item.get(key), str) and item[key]
                                   for key in ('directed', 'natal', 'aspect'))
                           and isinstance(item.get('orb'), (int, float))
                           for item in contacts):
                    errors.append('采用太阳弧作年度主题依据须引用实际接触，旋转弧值不构成接触证据')
        if not all(coverage.values()):
            errors.append('年度技法取舍记录未逐年覆盖计算范围')
    return errors


def compose(data, original, payload):
    """事务前先构造并校验内存结果；生成文字仅以 06 为权威。"""
    contract = copy.deepcopy(data['content_contract'])
    contract.pop('content_review', None)
    current_version = re.match(r'^(\d+)\.(\d+)\.(\d+)', str(data.get('skill_version') or '0'))
    current_is_new = bool(current_version and tuple(map(int, current_version.groups())) >= (1, 28, 2))
    if current_is_new and 'reader_notes' not in payload:
        raise ValueError('v1.28.2 新生成正文必须显式提供 payload.reader_notes')
    reader_notes = copy.deepcopy(payload.get('reader_notes'))
    if current_is_new and reader_notes is None:
        raise ValueError('v1.28.2 新生成正文的 payload.reader_notes 不能为 null')
    if reader_notes is not None:
        # 在渲染前拦住畸形容器和记录，避免属性错误泄漏成 CLI traceback。
        if (not isinstance(reader_notes, dict) or set(reader_notes) != {'glossary', 'cards'}
                or not isinstance(reader_notes.get('glossary'), list)
                or not isinstance(reader_notes.get('cards'), dict)):
            raise ValueError('reader_notes 必须包含 glossary 列表与 cards 映射')
        rows_to_check = [('reader_notes.glossary', reader_notes['glossary'])]
        rows_to_check.extend((f'reader_notes.cards.{topic}', rows)
                             for topic, rows in reader_notes['cards'].items())
        for label, rows in rows_to_check:
            if not isinstance(rows, list):
                raise ValueError(f'{label} 必须是列表')
            if any(not isinstance(row, dict) or set(row) != {'id', 'text'}
                   or not isinstance(row.get('id'), str)
                   or not isinstance(row.get('text'), str) or not row['text'].strip()
                   for row in rows):
                raise ValueError(f'{label} 含畸形记录或空内容')
    if reader_notes is not None:
        contract['reader_notes'] = reader_notes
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
    contract['years'] = copy.deepcopy(payload['years'])
    # 新写入稿补齐年化宫位的精确角色证据；明确提供的错误指针保留并由校验阻断。
    contract['profection_evidence_version'] = 1
    for year_row in contract['years']:
        # 新写作层补充结构化主年份标签；若已有年份但不符则保留原文交给验收阻断。
        if (year_row.get('year') is not None and isinstance(year_row.get('text'), str)
                and year_row['text'].strip() and _leading_year(year_row['text']) is None):
            year_row['text'] = f"{year_row['year']}年：{year_row['text']}"
        proof = []
        for ref in year_row.get('evidence', []):
            if ref.startswith('#/timing/profection/'):
                try:
                    item = pointer(data, ref)
                    if isinstance(item, dict) and item.get('house') and item.get('lord_cn'):
                        proof.extend(_profection_role_refs(data, item))
                except (KeyError, IndexError, TypeError, ValueError):
                    pass
        proof = list(dict.fromkeys(proof))
        if proof and 'profection_evidence' not in year_row:
            year_row['profection_evidence'] = proof
    if payload.get('synthesis_plan') is not None:
        contract['synthesis_plan'] = copy.deepcopy(payload['synthesis_plan'])
    # 清除上次 compose 自动生成的注释区，保证重复 compose 幂等。
    original = re.sub(r'^### 全局术语注释\n.*\Z', '', original, flags=re.M | re.S).rstrip() + '\n'
    original = re.sub(r'\n\*\*注释\*\*\s*\n.*?(?=\n#### 底稿)', '', original, flags=re.S)
    if reader_notes is not None:
        # 仅对正文实际引用的卡片注释生成展示内容；契约校验会阻断悬空和未使用记录。
        for chain in contract['chains']:
            pattern = r'(^### ' + re.escape(chain['topic']) + r'\n)(.*?)(?=^### |\Z)'
            def add_card_notes(match):
                body = match[2].split('#### 底稿', 1)
                if len(body) != 2:
                    return match[0]
                refs = set(_reader_note_refs(body[0]))
                notes = reader_notes.get('cards', {}).get(chain['topic'], [])
                rendered = [f"[{row['id']}] {row['text'].strip()}" for row in notes
                            if isinstance(row, dict) and row.get('id') in refs]
                marker = '\n\n**注释**\n\n' + '\n\n'.join(rendered) if rendered else ''
                return match[1] + body[0] + marker + '\n\n#### 底稿' + body[1]
            original = re.sub(pattern, add_card_notes, original, count=1, flags=re.M | re.S)
    for heading, body in (
        ('全盘总论', '\n\n'.join(line['text'] for line in payload['synthesis'])),
        ('年度主线', '\n\n'.join(y['text'] for y in contract['years']))):
        original = re.sub(r'^### ' + heading + r'\n.*?(?=^### |\Z)', '', original, flags=re.M | re.S)
        insertion = f'### {heading}\n\n{body}\n\n'
        if heading == '全盘总论':
            original = re.sub(r'(?m)^## 正文\n+', lambda _: '## 正文\n\n'+insertion, original, count=1)
        elif payload['years']:
            original = original.rstrip() + '\n\n' + insertion
    if reader_notes is not None:
        # 全局术语集中放在全文末尾，避免年度段替换时吞掉渲染内容。
        glossary = reader_notes.get('glossary', [])
        refs = set(_reader_note_refs(original))
        rendered = [f"[{row['id']}] {row['text'].strip()}" for row in glossary
                    if isinstance(row, dict) and row.get('id') in refs]
        if rendered:
            original = original.rstrip() + '\n\n### 全局术语注释\n\n' + '\n\n'.join(rendered) + '\n'
        # 首次阅读就交代两类编号的位置；重复写入先移除旧说明，避免叠加。
        note_guide = '文中 [G编号] 对应本节末尾的全局术语注释；[数字] 对应所在主题卡末的注释。'
        original = original.replace(note_guide + '\n\n', '')
        if rendered or any(reader_notes.get('cards', {}).values()):
            original = re.sub(r'(?m)^### 阅读口径\n+',
                              lambda _: '### 阅读口径\n\n' + note_guide + '\n\n', original, count=1)
    # 完成稿不能在折叠工程信息里仍声称尚未写作或要求继续摘录。
    original = original.replace('解读与 references 摘录按交付流程补齐', '解读已按判断链写入，规则引用已核对')
    original = original.replace('已加载 references：无（脚本不加载解读知识）；本步 references 路由如下：',
                                '已加载 references：依据本次判断链逐项核对；参考条目如下：')
    original = original.replace('本节 references 关键句摘录：逐条摘 1–2 句（只写文件名不算）',
                                '判断链事实与规则引用：见 chart-data.json#/content_contract；独立审查见 07')
    original = original.replace('门禁自检：底稿已生成；解读与 references 摘录由交付流程补齐',
                                '门禁自检：解读已写入；自动检查只核结构和引用，实际内容验收见 07')
    rd = {'skill_version': data.get('skill_version', '0'),
          'meta': {'content_contract': contract, 'content_source': data}, 'md_full': {'06': original}}
    errors, warnings = validate_report_content(rd)
    if errors or any('⛔' in w for w in warnings):
        raise ValueError('\n'.join(errors + warnings))
    return contract, original
