#!/usr/bin/env python3
"""把「规则文档」的编号条文逐条抽出来，和人工拆解合并成 data/rule_docs.json。

- 条文原文：直接从 data/articles/*.md 解析（逐字），保证不漏条、不改字。
- 拆解（表层 / 隐藏）：人工整理，写在 data/rule_analysis.json，按「文章 id → 条号」索引。
- 一篇文章里有几份独立编号的文档时，在 config 里给该篇写 parts（或 repeat），
  拆解键写成「partKey:条号」。输出里保留扁平 items 供现有界面兼容，同时带 parts 供分段渲染。
"""
import json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = os.path.join(ROOT, 'data', 'rule_docs_config.json')
ANA = os.path.join(ROOT, 'data', 'rule_analysis.json')
OUT = os.path.join(ROOT, 'data', 'rule_docs.json')

RE_ITEM = re.compile(r'^(\d{1,3})\s*[\.．、](?!\d)\s*(.*)$')
RE_SUB = re.compile(r'^\s*(?:\(\d+\)|（\d+）|\([一二三四五六七八九十]+\)|（[一二三四五六七八九十]+）|\d+\.\d+)\s*')


def body_of(path):
    text = open(path, encoding='utf-8').read()
    m = re.match(r'^---\s*\n(.*?)\n---\s*\n(.*)', text, re.S)
    return m.group(2) if m else text


def extract_items(lines, mono=False, loose=False):
    """抽编号条文：条号 + 条文全文。
    条文后可跟子项（(1)(2)… / 1.1 …）或紧邻续行，这些都并入同一条；空行后若还是子项则继续，
    遇到下一个编号 / 标题 / 普通正文段落则结束。
    mono=True 时，编号不再递增（例如条文里嵌套的 1. 2. 3. 路线小列表）视为当前条文的续行。
    loose=True 时，空行后的普通文字也并入当前条文（笔记体：编号 + 注释）。"""
    if isinstance(lines, str):
        lines = lines.split('\n')
    items = []
    cur = None
    blank = False
    for raw in lines:
        line = raw.rstrip()
        s = line.strip()
        plain = s.strip('*').strip()
        m = RE_ITEM.match(plain)
        if m and not s.startswith(' ') and not re.match(r'^\*\*原文链接', s):
            no = int(m.group(1))
            if mono and cur is not None and no <= cur['no']:
                cur['parts'].append(plain)
                blank = False
                continue
            cur = {'no': no, 'parts': [m.group(2).strip()]}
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
                if RE_SUB.match(s) or loose:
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


def find_line(lines, marker, start=0):
    for i in range(start, len(lines)):
        if marker in lines[i]:
            return i
    return -1


def slices_for(d, body):
    """按 config 把正文切成若干段 [(key, label, lines), ...]；没有 parts/repeat 就整篇一段。"""
    lines = body.split('\n')
    parts = []
    if d.get('repeat'):
        marker = d['repeat']
        idxs = [i for i, l in enumerate(lines) if marker in l]
        for n, i in enumerate(idxs, 1):
            j = idxs[n] if n < len(idxs) else len(lines)
            parts.append((f'p{n}', f'{marker} · 第 {n} 则', lines[i:j]))
        return parts
    if d.get('parts'):
        prev_end = 0
        cur_start = 0
        for pm in d['parts']:
            bi = find_line(lines, pm['begin'], prev_end)
            if bi < 0:
                print('  [WARN] begin not found:', d['srcId'], pm['key'], pm['begin'])
                continue
            ei = find_line(lines, pm['end'], bi + 1) if pm.get('end') else len(lines)
            if ei < 0:
                ei = len(lines)
            parts.append((pm['key'], pm.get('label', pm['key']), lines[bi:ei]))
            prev_end = ei
        return parts
    return [('', '', lines)]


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
        a = ana.get(d['srcId'], {})
        ai = a.get('items', {})
        mono = bool(d.get('mono'))
        loose = bool(d.get('loose'))
        segs = slices_for(d, body)
        multi = len(segs) > 1
        parts = []
        flat = []
        done = 0
        for key, label, seg_lines in segs:
            items = extract_items(seg_lines, mono=mono, loose=loose)
            p_done = 0
            for it in items:
                x = ai.get(f'{key}:{it["no"]}') if key else None
                if not x:
                    x = ai.get(str(it['no']))
                if x:
                    it['surface'] = x.get('s', '')
                    it['hidden'] = x.get('h', '')
                    if it['surface'] or it['hidden']:
                        p_done += 1
                if key:
                    it['part'] = key
            if items:
                parts.append({'key': key, 'label': label, 'items': items, 'total': len(items), 'done': p_done})
                flat.extend(items)
                done += p_done
        docs.append({
            'id': d['id'], 'series': d['series'], 'srcId': d['srcId'],
            'doc': a.get('doc') or d['doc'], 'cat': a.get('cat') or d.get('cat', ''),
            'role': a.get('role') or d.get('role', ''),
            'gist': a.get('gist', ''),
            'parts': parts,
            'items': flat,
            'total': len(flat), 'done': done,
        })
        tag = f" [{len(parts)} 段]" if multi else ''
        print(f"{d['id']:>18} {len(flat):3d} 条 已拆 {done:3d}  {d['doc']}{tag}")
    json.dump({'docs': docs}, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('docs:', len(docs), 'items:', sum(d['total'] for d in docs), 'done:', sum(d['done'] for d in docs))


if __name__ == '__main__':
    main()
