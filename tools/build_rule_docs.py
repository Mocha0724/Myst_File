#!/usr/bin/env python3
"""把「规则文档」的编号条文逐条抽出来，和人工拆解合并成 data/rule_docs.json。

- 条文原文：直接从 data/articles/*.md 解析（逐字），保证不漏条、不改字。
- 拆解（表层 / 隐藏）：人工整理，写在 data/rule_analysis.json，按「文章 id → 条号」索引。
"""
import json, os, re, glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = os.path.join(ROOT, 'data', 'rule_docs_config.json')
ANA = os.path.join(ROOT, 'data', 'rule_analysis.json')
OUT = os.path.join(ROOT, 'data', 'rule_docs.json')

RE_ITEM = re.compile(r'^(\d{1,3})\s*[\.．、](?!\d)\s*(.*)$')


def body_of(path):
    text = open(path, encoding='utf-8').read()
    m = re.match(r'^---\s*\n(.*?)\n---\s*\n(.*)', text, re.S)
    return m.group(2) if m else text


RE_SUB = re.compile(r'^\s*(?:\(\d+\)|（\d+）|\([一二三四五六七八九十]+\)|（[一二三四五六七八九十]+）|\d+\.\d+)\s*')


def extract_items(body):
    """抽编号条文：条号 + 条文全文。
    条文后可跟子项（(1)(2)… / 1.1 …）或紧邻续行，这些都并入同一条；空行后若还是子项则继续，
    遇到下一个编号 / 标题 / 普通正文段落则结束。"""
    items = []
    cur = None
    blank = False
    for raw in body.split('\n'):
        line = raw.rstrip()
        s = line.strip()
        plain = s.strip('*').strip()
        m = RE_ITEM.match(plain)
        if m and not s.startswith(' ') and not re.match(r'^\*\*原文链接', s):
            cur = {'no': int(m.group(1)), 'parts': [m.group(2).strip()]}
            items.append(cur)
            blank = False
            continue
        if s == '':
            blank = True
            continue
        if s.startswith('#'):
            cur = None
            blank = False
            continue
        if cur is not None:
            if blank:
                if RE_SUB.match(s):
                    cur['parts'].append(s); blank = False; continue
                cur = None; blank = False
                continue
            # 紧邻的续行
            cur['parts'].append(s); blank = False
            continue
        blank = False
    out = []
    for it in items:
        txt = ' '.join(p for p in it['parts'] if p).strip()
        txt = re.sub(r'\*\*', '', txt)
        out.append({'no': it['no'], 'text': txt})
    return out


def main():
    cfg = json.load(open(CFG, encoding='utf-8'))
    ana = json.load(open(ANA, encoding='utf-8')) if os.path.exists(ANA) else {}
    docs = []
    for d in cfg['docs']:
        p = os.path.join(ROOT, 'data', 'articles', d['series'], d['srcId'] + '.md')
        if not os.path.exists(p):
            print('MISSING', d['srcId'])
            continue
        body = body_of(p)
        items = extract_items(body)
        a = ana.get(d['srcId'], {})
        ai = a.get('items', {})
        done = 0
        for it in items:
            x = ai.get(str(it['no']))
            if x:
                it['surface'] = x.get('s', '')
                it['hidden'] = x.get('h', '')
                if it['surface'] or it['hidden']:
                    done += 1
        docs.append({
            'id': d['id'], 'series': d['series'], 'srcId': d['srcId'],
            'doc': a.get('doc') or d['doc'], 'cat': a.get('cat') or d.get('cat', ''),
            'role': a.get('role') or d.get('role', ''),
            'gist': a.get('gist', ''),
            'items': items,
            'total': len(items), 'done': done,
        })
        print(f"{d['id']:>10} {len(items):3d} 条 已拆 {done:3d}  {d['doc']}")
    json.dump({'docs': docs}, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('docs:', len(docs), 'items:', sum(d['total'] for d in docs), 'done:', sum(d['done'] for d in docs))


if __name__ == '__main__':
    main()
