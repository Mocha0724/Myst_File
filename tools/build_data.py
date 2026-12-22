#!/usr/bin/env python3
"""把 data/ 下的原文与知识数据打包成前端可直接引用的 data.js。
纯本地脚本，无第三方依赖。"""
import json, os, re, glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARTICLES_DIR = os.path.join(ROOT, 'data', 'articles')

def parse_frontmatter(path):
    text = open(path, encoding='utf-8').read()
    meta = {}
    body = text
    if text.startswith('---'):
        m = re.match(r'^---\s*\n(.*?)\n---\s*\n(.*)', text, re.S)
        if m:
            for line in m.group(1).splitlines():
                if ':' in line:
                    k, v = line.split(':', 1)
                    meta[k.strip()] = v.strip().strip('"')
            body = m.group(2)
    return meta, body.strip()

def main():
    catalog = json.load(open(os.path.join(ROOT, 'data', 'catalog.json'), encoding='utf-8'))
    knowledge = json.load(open(os.path.join(ROOT, 'data', 'knowledge.json'), encoding='utf-8'))

    articles = []
    for path in sorted(glob.glob(os.path.join(ARTICLES_DIR, '*', '*.md'))):
        meta, body = parse_frontmatter(path)
        articles.append({
            'id': meta.get('id', os.path.basename(path)[:-3]),
            'title': meta.get('title', ''),
            'series': meta.get('series', ''),
            'source': meta.get('source', ''),
            'words': meta.get('words', '0'),
            'publish_time': meta.get('publish_time', '0'),
            'type': meta.get('type', '原文'),
            'body': body,
        })

    # 按目录顺序排序（章节号顺序）
    order = {}
    idx = 0
    for series, arts in catalog.items():
        for a in arts:
            order[str(a['id'])] = idx
            idx += 1
    articles.sort(key=lambda a: order.get(str(a['id']), 99999))

    rule_docs = {'docs': []}
    rd_path = os.path.join(ROOT, 'data', 'rule_docs.json')
    if os.path.exists(rd_path):
        rule_docs = json.load(open(rd_path, encoding='utf-8'))

    analysis = {'items': []}
    an_path = os.path.join(ROOT, 'data', 'analysis.json')
    if os.path.exists(an_path):
        analysis = json.load(open(an_path, encoding='utf-8'))

    payload = {
        'catalog': catalog,
        'articles': articles,
        'knowledge': knowledge,
        'ruleDocs': rule_docs,
        'analysis': analysis,
    }
    out = 'window.GUAI_DATA = ' + json.dumps(payload, ensure_ascii=False, separators=(',', ':')) + ';\n'
    with open(os.path.join(ROOT, 'data.js'), 'w', encoding='utf-8') as f:
        f.write(out)
    print('articles:', len(articles), 'bytes:', len(out.encode('utf-8')))

if __name__ == '__main__':
    main()
