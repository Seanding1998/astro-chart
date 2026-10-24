#!/usr/bin/env python3
"""将有依据的总论、主题卡及年度主线一次写入 06；支持只读预检。"""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from lib import content_contract as cc, reading_sources, report_render as rr


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--outdir', required=True)
    ap.add_argument('--from', dest='source', required=True)
    ap.add_argument('--check', action='store_true', help='仅校验，不写文件')
    ap.add_argument('--author', help='登记本次真实执行者；不是独立审查者')
    args = ap.parse_args()
    d = Path(args.outdir)
    dp, mp = d/'chart-data.json', d/'06-断语与解读.md'
    data = json.loads(dp.read_text(encoding='utf-8'))
    payload = json.loads(Path(args.source).read_text(encoding='utf-8'))
    # 规则加载只在内存核验；--check 不留下报告或摘录文件。
    data, original, rule_text = reading_sources.prepare(
        data, mp.read_text(encoding='utf-8'), loaded_rules=payload.get('loaded_rules'))
    contract, md = cc.compose(data, original, payload)
    if args.check:
        print('内容连接检查通过；解释质量仍须实际验收')
        return 0
    # 修改前备份放在交付目录之外，不夹带历史草稿。
    backup = d.parent/(d.name+'-改写前备份')
    backup.mkdir(exist_ok=True)
    for p in (dp, mp):
        dest = backup/p.name
        if dest.exists():
            dest = backup/(hashlib.sha256(p.read_bytes()).hexdigest()[:12]+'-'+p.name)
        dest.write_bytes(p.read_bytes())
    data['content_contract'] = contract
    reading_sources.persist(d, data, rule_text)
    # 单文件报告只消费 06，去掉脚本早先拼出的第二份本命断语。
    name = ((data.get('params') or {}).get('birth') or {}).get('name', '')
    full = d/('完整报告.md' if data.get('kind') == 'forecast' else f'{name}_report.md')
    if full.exists():
        text = full.read_text(encoding='utf-8')
        marker = '【断语 · 剖析】'
        pos = text.find(marker)
        if pos >= 0:
            text = text[:pos]
        text = text.split('\n<!-- v128统一解读 -->', 1)[0]
        full.write_text(text+'\n<!-- v128统一解读 -->\n'+md, encoding='utf-8')
    payload_author = payload.get('content_author')
    author = (payload_author if isinstance(payload_author, str) and payload_author.strip() else None)
    author = author or args.author or '执行者未登记（不是独立审查）'
    data['revision'] = {'source': '原始参数重算；依据链与正文按 v1.28 重新组织',
                        'revised_at': datetime.now(timezone.utc).isoformat(),
                        'content_author': author}
    dp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    mp.write_text(md, encoding='utf-8')
    res = rr.republish(d)
    for err in res['errors']:
        print(err)
    print('内容已写入；草稿检查不代表交付通过')
    return 1 if res['errors'] else 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, TypeError) as exc:
        print('内容输入不合法：'+str(exc))
        raise SystemExit(1)
