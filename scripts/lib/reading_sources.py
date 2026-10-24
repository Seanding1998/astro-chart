"""真实规则加载清单：逐字核对、同目录留存、目录登记共用一份记录。"""
from __future__ import annotations

import copy
import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FILE = '规则引用.md'


def _section_text(text, section):
    """章节须对应真实标题，摘录必须来自该标题的正文范围。"""
    key = section.strip().lstrip('#').strip()
    headings = list(re.finditer(r'^(#{1,6})\s+([^\n]+)', text, re.M))
    for i, match in enumerate(headings):
        title = match[2].strip()
        if title != key and not any(title.startswith(key + sep) for sep in (' ', '、', '：', ':', '（', '(')):
            continue
        end = next((h.start() for h in headings[i+1:] if len(h[1]) <= len(match[1])), len(text))
        return text[match.start():end]
    raise ValueError(f'规则引用的章节不存在：{section}')


def prepare(data, md, loaded_rules=None):
    """仅构造内存结果，预检不得写文件；旧输入不补造加载事实。"""
    result = copy.deepcopy(data)
    rules = loaded_rules
    if rules is None:
        rules = (result.get('content_contract') or {}).get('loaded_rules')
    if rules is None:
        return result, md, None
    if not isinstance(rules, list) or not rules:
        raise ValueError('真实规则引用清单不能为空')
    clean, lines = [], ['# 本次解读规则引用', '', '以下短摘录与本次使用的源码逐字核对；不是声称规则已获现实验证。', '']
    for row in rules:
        if not isinstance(row, dict):
            raise ValueError('规则引用记录须为对象')
        path, section, quote = row.get('path'), row.get('section'), row.get('quote')
        if not all(isinstance(x, str) and x.strip() for x in (path, section, quote)):
            raise ValueError('规则引用缺路径、章节或逐字摘录')
        target = (ROOT / path).resolve()
        if not target.is_relative_to(ROOT / 'references') or not target.is_file():
            raise ValueError('规则引用必须来自本skill的references文件')
        raw = target.read_bytes()
        text = raw.decode('utf-8-sig').replace('\r\n', '\n')
        if quote.replace('\r\n', '\n') not in _section_text(text, section):
            raise ValueError(f'规则摘录不是所登记章节的逐字原文：{path} · {section}')
        item = {'path': target.relative_to(ROOT).as_posix(), 'section': section,
                'quote': quote, 'sha256': hashlib.sha256(raw).hexdigest()}
        clean.append(item)
        lines += [f'## {item["path"]} · {section}', '', '> ' + quote.replace('\n', '\n> '), '',
                  f'源码 SHA256：`{item["sha256"]}`', '']
    rule_text = '\n'.join(lines).rstrip() + '\n'
    contract = result.setdefault('content_contract', {})
    contract['loaded_rules'] = clean
    contract['rule_excerpt'] = {'file': FILE, 'sha256': hashlib.sha256(rule_text.encode()).hexdigest()}
    files = result.setdefault('files', {})
    files[FILE] = {'lines': len(rule_text.splitlines()), 'generator': '实际解读规则摘录'}
    refs = list(dict.fromkeys(r['path'] for r in clean))
    for filename, info in files.items():
        if filename.startswith('06-'):
            info['references'] = refs
    # 只替换本节输出块，避免在正文或底稿插入第二份互相漂移的清单。
    def rewrite(match):
        block = match.group(0)
        start = block.find('- 已加载 references：')
        end = block.find('- 门禁自检：', start)
        if start < 0 or end < 0:
            raise ValueError('06缺少可同步的规则加载工程字段')
        replacement = '- 已加载 references：' + '、'.join(f'`{p}`' for p in refs)
        replacement += f'；逐字摘录与源码指纹见 [{FILE}]({FILE})。\n'
        return block[:start] + replacement + block[end:]
    md, n = re.subn(r'```text\n【本节·输出】.*?\n```', rewrite, md, count=1, flags=re.S)
    if n != 1:
        raise ValueError('06缺少本节输出块')
    return result, md, rule_text


def persist(outdir, data, rule_text):
    """正式写入阶段才保存随报告携带的摘录。"""
    if rule_text is not None:
        (Path(outdir) / FILE).write_bytes(rule_text.encode('utf-8'))
        from lib.layers import refresh_toc
        refresh_toc(outdir, kind=data.get('kind', 'forecast'))


def validate(data, md, outdir):
    """核对产物快照，不把源码已更新误判为旧报告损坏。"""
    errors = []
    contract = data.get('content_contract') or {}
    rules = contract.get('loaded_rules')
    if rules is None:
        version = tuple(int(x) for x in str(data.get('skill_version', '0')).split('.') if x.isdigit())
        chains = contract.get('chains') or []
        if version >= (1, 28, 1) and chains and all(c.get('status') == 'written' for c in chains):
            return ['新完成稿缺少随报告提供的真实规则摘录记录']
        return errors
    if not isinstance(rules, list) or not rules or any(not isinstance(r, dict) for r in rules):
        return ['规则加载清单结构不合法']
    spec = contract.get('rule_excerpt') or {}
    p = Path(outdir) / FILE
    if spec.get('file') != FILE or not p.is_file():
        return ['随报告的规则摘录缺失']
    if hashlib.sha256(p.read_bytes()).hexdigest() != spec.get('sha256'):
        errors.append('随报告的规则摘录与快照指纹不一致')
    excerpt = p.read_text(encoding='utf-8')
    if any('> ' + str(r.get('quote', '')).replace('\n', '\n> ') not in excerpt for r in rules):
        errors.append('规则引用记录与随附逐字摘录不一致')
    refs = list(dict.fromkeys(r.get('path', '') for r in rules if isinstance(r, dict)))
    header = md.split('## 正文', 1)[0]
    if any(f'`{r}`' not in header for r in refs):
        errors.append('06规则加载清单与机器记录不一致')
    toc = Path(outdir) / '00-目录.md'
    if toc.is_file():
        row = next((ln for ln in toc.read_text(encoding='utf-8').splitlines()
                    if ln.startswith('|') and '`06-' in ln), '')
        if any(r not in row for r in refs):
            errors.append('00目录与06规则加载登记不一致')
    # 新正文的本地文件链接必须随产物可读，不把工作区外文件伪装成附件。
    from urllib.parse import unquote
    directory = Path(outdir).resolve()
    for link in re.findall(r'\]\(([^)\s]+)\)', md):
        if link.startswith(('#', 'https://', 'http://', 'mailto:')):
            continue
        target = (directory / unquote(link.split('#', 1)[0])).resolve()
        if not target.is_relative_to(directory) or not target.is_file():
            errors.append(f'正文包含不随报告提供的本地链接：{link}')
    return errors
