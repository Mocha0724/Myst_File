#!/usr/bin/env python3
"""扫描 renders/ 下的有声读物成片，生成本地索引页 renders/index.html（不联网、可 file:// 直接打开）。

用法：
  python3 tools/build_audiobook_index.py                 # 扫 renders/ 与 renders_say/
  python3 tools/build_audiobook_index.py --dir renders   # 只扫指定目录
页面特性：点开即播（HTML5 video）、按篇号/标题过滤、显示时长/体积/背景/角色/引擎；
封面图取自正片一帧（renders/posters/，生成一次后复用）。
"""
import argparse
import json
import os
import subprocess
import sys
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ROLE_CN = {
    'narrator': '旁白', 'stage': '提示音', 'young': '青年', 'cold': '阴冷', 'flat': '呆滞',
    'weak': '虚弱', 'robot': '电子音', 'system': '灰光·系统', 'self': '我', 'holy': '安魂者',
    'sen_sigma': '议员Σ', 'sen_phi': '议员Φ', 'sen_omega': '议员Ω', 'sen_alpha': '议员Α',
    'crowd': '人声',
}


def load_voices():
    p = os.path.join(ROOT, 'data', 'audiobook_voices.json')
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return {}


def mmss(sec):
    sec = int(round(sec))
    return '%d:%02d' % (sec // 60, sec % 60)


def fmt_size(n):
    return '%.1f MB' % (n / 1048576.0)


def make_poster(video, poster_dir, dur):
    """取正片一帧做封面；已存在则复用。失败返回空串。"""
    os.makedirs(poster_dir, exist_ok=True)
    name = os.path.splitext(os.path.basename(video))[0] + '.jpg'
    out = os.path.join(poster_dir, name)
    if os.path.exists(out) and os.path.getsize(out) > 1000:
        return name
    t = min(max(6.0, dur * 0.22), 30.0)
    cmd = ['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error', '-ss', '%.2f' % t, '-i', video,
           '-frames:v', '1', '-vf', 'scale=640:-2', '-q:v', '4', out]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0 and os.path.exists(out) and os.path.getsize(out) > 1000:
            return name
    except Exception:
        pass
    return ''


def scan(dir_path, voices):
    """读 <dir>/<系列>/manifest.json + 目录里的 mp4，返回 {series: [item]}。"""
    out = {}
    if not os.path.isdir(dir_path):
        return out
    for series in sorted(os.listdir(dir_path)):
        sdir = os.path.join(dir_path, series)
        if not os.path.isdir(sdir):
            continue
        man = {}
        mp = os.path.join(sdir, 'manifest.json')
        if os.path.exists(mp):
            try:
                for e in json.load(open(mp, encoding='utf-8')):
                    man[e.get('file', '')] = e
            except Exception:
                pass
        items = []
        for fn in sorted(os.listdir(sdir)):
            if not fn.lower().endswith('.mp4'):
                continue
            full = os.path.join(sdir, fn)
            e = man.get(fn, {})
            title = e.get('title', '')
            no = ''
            short = os.path.splitext(fn)[0]
            if '_' in short and short.split('_')[0].isdigit():
                no, short = short.split('_', 1)
            if not title:
                title = short
            dur = e.get('duration')
            size = e.get('bytes') or os.path.getsize(full)
            if not dur:
                pr = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                                     '-of', 'csv=p=0', full], capture_output=True, text=True)
                try:
                    dur = float(pr.stdout.strip())
                except Exception:
                    dur = 0.0
            y = os.path.join(dir_path, 'posters', os.path.splitext(fn)[0] + '.jpg')
            poster = make_poster(full, os.path.join(dir_path, 'posters'), dur)
            roles = e.get('roles') or []
            feats = e.get('features') or {}
            items.append({
                'no': no, 'file': fn, 'rel': quote(series) + '/' + quote(fn),
                'title': title, 'short': short, 'dur': dur, 'durText': mmss(dur),
                'size': size, 'sizeText': fmt_size(size),
                'engine': e.get('engine', ''), 'bg': e.get('bg', ''),
                'roles': roles, 'roleText': [ROLE_CN.get(r, r) for r in roles],
                'poster': ('posters/' + quote(poster)) if poster else '',
                'feats': feats,
            })
        if not items:
            continue
        # 按篇号（取标题里的 (N) 或文件名前缀）排序
        import re

        def key(it):
            m = re.search(r'\((\d+)\)', it['title'])
            return (int(m.group(1)) if m else 0, it['file'])

        items.sort(key=key)
        out[series] = items
    return out


CSS = """
:root{--bg:#0b0d11;--panel:#12151b;--panel2:#171b23;--ink:#f5eedd;--dim:#8b93a0;--mid:#b9bfca;
  --accent:#c8a45c;--accent2:#e0c07a;--line:rgba(200,164,92,.22);
  --serif:"Songti SC","STSong","Noto Serif CJK SC",serif;--sans:"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif}
*{box-sizing:border-box}
body{margin:0;background:radial-gradient(1200px 600px at 50% -10%,#1a1f29 0,#0b0d11 60%);color:var(--ink);
  font-family:var(--sans);-webkit-font-smoothing:antialiased;min-height:100vh}
a{color:var(--accent2)}
.wrap{max-width:1280px;margin:0 auto;padding:34px 28px 80px}
header{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:14px;
  border-bottom:1px solid var(--line);padding-bottom:18px;margin-bottom:22px}
header h1{font-family:var(--serif);font-size:34px;margin:0;letter-spacing:.08em;font-weight:700}
header .sub{color:var(--dim);font-size:14px;letter-spacing:.08em;margin-top:6px}
header .stat{color:var(--mid);font-size:13px;text-align:right;line-height:1.9}
header .stat b{color:var(--accent2);font-weight:600}
.tools{display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin-bottom:18px}
.tools input{flex:1 1 260px;max-width:420px;background:var(--panel);border:1px solid var(--line);color:var(--ink);
  border-radius:8px;padding:10px 14px;font-size:14px;font-family:var(--sans);outline:none}
.tools input:focus{border-color:var(--accent)}
.tools .hint{color:var(--dim);font-size:12.5px}
.tabs{display:flex;gap:8px;flex-wrap:wrap}
.tabs button{background:var(--panel);border:1px solid var(--line);color:var(--mid);border-radius:8px;
  padding:8px 14px;font-size:13.5px;cursor:pointer;font-family:var(--sans)}
.tabs button.on{color:var(--ink);border-color:var(--accent);background:#1b1f29}
.note{color:var(--dim);font-size:12.5px;line-height:1.9;margin:0 0 18px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(360px,1fr));gap:18px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;overflow:hidden;display:flex;flex-direction:column}
.card .vid{position:relative;background:#000;aspect-ratio:16/9}
.card video{width:100%;height:100%;display:block;background:#000;object-fit:contain}
.card .no{position:absolute;left:10px;top:8px;background:rgba(8,10,14,.78);border:1px solid var(--line);
  color:var(--accent2);border-radius:6px;padding:2px 8px;font-size:12.5px;letter-spacing:.08em;pointer-events:none}
.card .body{padding:12px 14px 14px}
.card h2{font-family:var(--serif);font-size:19px;margin:0 0 8px;letter-spacing:.04em;line-height:1.45;font-weight:700}
.card .meta{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px}
.tag{font-size:12px;color:var(--mid);background:var(--panel2);border:1px solid rgba(255,255,255,.06);
  border-radius:999px;padding:2px 9px;letter-spacing:.04em}
.tag.gold{color:var(--accent2);border-color:var(--line)}
.card .foot{display:flex;justify-content:space-between;align-items:center;gap:10px}
.card .foot a{font-size:12.5px;color:var(--dim);text-decoration:none}
.card .foot a:hover{color:var(--accent2)}
.card .path{font-size:11.5px;color:#6d7582;word-break:break-all}
.empty{color:var(--dim);padding:40px 0;text-align:center}
footer{color:#5f6773;font-size:12px;margin-top:36px;line-height:1.9}
@media(max-width:600px){.wrap{padding:22px 14px 60px}.grid{grid-template-columns:1fr}}
"""

JS = r"""
const DATA = __DATA__;
let curSeries = null, kw = '';
const $ = s => document.querySelector(s);
function render() {
  const tabs = $('#tabs'), grid = $('#grid');
  const all = DATA.sections.flatMap(s => s.items.map(it => ({...it, _sec: s})));
  tabs.innerHTML = DATA.sections.map((s, i) =>
    `<button data-sec="${s.key}" class="${(curSeries === null ? i === 0 : curSeries === s.key) ? 'on' : ''}">${s.label} · ${s.items.length}</button>`
  ).join('');
  const active = DATA.sections.find(s => s.key === (curSeries || (DATA.sections[0] && DATA.sections[0].key)));
  let items = active ? active.items : [];
  if (kw) {
    const k = kw.toLowerCase();
    items = items.filter(it => (it.title + ' ' + it.short + ' ' + it.no + ' ' + it.roleText.join(' ')
      + ' ' + it.bg + ' ' + it.engine).toLowerCase().includes(k));
  }
  grid.innerHTML = items.length ? items.map(it => {
    const sec = active;
    const bg = it.bg ? `<span class="tag">背景 ${it.bg.replace(/\.jpg$/i, '')}</span>` : '';
    const eng = it.engine === 'edge' ? '多音色' : (it.engine === 'say' ? '旧版·单音色' : '');
    const roles = it.roleText.length ? `<span class="tag gold" title="本片用到的音色角色">${it.roleText.join(' / ')}</span>` : '';
    const poster = it.poster ? ` poster="${sec.prefix}${it.poster}"` : '';
    return `<article class="card">
      <div class="vid"><video controls preload="metadata" playsinline${poster} src="${sec.prefix}${it.rel}"></video>
        ${it.no ? `<span class="no">第 ${Number(it.no)} 篇</span>` : ''}</div>
      <div class="body">
        <h2>${esc(it.title)}</h2>
        <div class="meta"><span class="tag">${it.durText}</span><span class="tag">${it.sizeText}</span>
          ${eng ? `<span class="tag">${eng}</span>` : ''}${bg}${roles}</div>
        <div class="foot"><span class="path">${esc(sec.dir)}/${esc(it.file)}</span>
          <a href="${sec.prefix}${it.rel}" target="_blank" rel="noopener">单独打开 ↗</a></div>
      </div>
    </article>`;
  }).join('') : '<div class="empty">没有匹配的条目</div>';
  tabs.querySelectorAll('button').forEach(b => b.onclick = () => { curSeries = b.dataset.sec; render(); });
}
function esc(s){return String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));}
$('#q').addEventListener('input', e => { kw = e.target.value.trim(); render(); });
render();
"""


def build_section(dir_rel, base, label, voices, prefix):
    d = os.path.join(ROOT, base)
    data = scan(d, voices)
    secs = []
    for series, items in data.items():
        tot = sum(i['dur'] for i in items)
        secs.append({'label': '%s · %s' % (label, series) if label else series,
                     'key': base + '|' + series, 'dir': base + '/' + series,
                     'prefix': prefix, 'items': items,
                     '_tot': tot, '_bytes': sum(i['size'] for i in items)})
    return secs


def page_html(title, sections, extra_note, links):
    data = {'sections': [{k: v for k, v in s.items() if not k.startswith('_')} for s in sections]}
    tot_dur = sum(s['_tot'] for s in sections)
    tot_n = sum(len(s['items']) for s in sections)
    tot_b = sum(s['_bytes'] for s in sections)
    stat = ('共 <b>%d</b> 个视频 · 合计 <b>%s</b> · <b>%s</b>' % (tot_n, mmss(tot_dur), fmt_size(tot_b)))
    if links:
        stat += '<br>' + ' · '.join('<a href="%s">%s</a>' % (h, t) for t, h in links)
    js = JS.replace('__DATA__', json.dumps(data, ensure_ascii=False))
    return """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%s</title>
<style>%s</style></head>
<body><div class="wrap">
<header><div><h1>%s</h1><div class="sub">怪谈档案馆 · 有声读物（本地离线目录，点开即播）</div></div>
<div class="stat">%s</div></header>
<div class="tools"><div class="tabs" id="tabs"></div>
<input id="q" placeholder="过滤：篇名 / 角色 / 背景 / 引擎，如「议会」「电子音」「酒馆」"></div>
<p class="note">%s</p>
<div class="grid" id="grid"></div>
<footer>提示：这里只列出本机 <code>renders/</code> 与 <code>renders_say/</code> 下的成片，未上传到在线站点；视频文件不随仓库发布。<br>
若进度条无法拖动（<code>file://</code> 直开时浏览器常不允许拖动），请双击工作区根目录的 <code>有声读物目录.command</code>：
它会用 <code>tools/audiobook_server.py</code> 起一个只监听本机的分段服务再打开本页，拖动/跳转即恢复正常。</footer>
</div><script>%s</script></body></html>
""" % (title, CSS, title, stat, extra_note, js)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', action='append', default=[], help='只扫这些相对目录（可多次）；缺省 renders 与 renders_say')
    ap.add_argument('--out', default='', help='输出文件名（缺省：各目录下的 index.html + renders/index.html 总览）')
    args = ap.parse_args()
    voices = load_voices()
    dirs = args.dir or ['renders', 'renders_say']
    built = []
    for d in dirs:
        d = d.rstrip('/')
        if not os.path.isdir(os.path.join(ROOT, d)):
            continue
        is_old = 'say' in d
        label = '旧版（say·单音色）' if is_old else ''
        secs = build_section(d, d, label, voices, prefix='')
        if not secs:
            continue
        note = ('这一页是本机 <b>%s/</b> 下的成片。' % d) + (
            '这是最早用 macOS <code>say</code> 生成的一版（只有 Tingting 一个音色），留作对照。'
            if is_old else
            '当前版本：edge-tts 多音色分角色 + 场景氛围背景图（暗调、无人物）。点任意视频即可播放；封面取自正片一帧。')
        html = page_html('有声读物 · ' + ('旧版 ' if is_old else '') + '本地目录', secs, note, [])
        out = os.path.join(ROOT, d, 'index.html')
        open(out, 'w', encoding='utf-8').write(html)
        built.append(out)
        print('WROTE', os.path.relpath(out, ROOT), '|', sum(len(s['items']) for s in secs), 'videos')
    # renders/index.html 作为总入口：并列展示新/旧两份（同一页面 tabs 切换）
    all_secs = []
    links = []
    for d in dirs:
        d = d.rstrip('/')
        if not os.path.isdir(os.path.join(ROOT, d)):
            continue
        is_old = 'say' in d
        label = '旧版 say' if is_old else ''
        rel = os.path.relpath(os.path.join(ROOT, d), os.path.join(ROOT, 'renders'))
        pre = '' if rel == '.' else (rel + '/')
        all_secs += build_section(d, d, label, voices, prefix=pre)
    if all_secs and os.path.isdir(os.path.join(ROOT, 'renders')):
        if os.path.isdir(os.path.join(ROOT, 'renders_say')):
            links.append(('旧版单音色目录', 'renders_say/index.html'))
        html = page_html('有声读物 · 本地目录', all_secs,
                         '当前版本（多音色 + 场景背景图）与最早的单音色版都在这里，用上方标签切换；点任意视频即可播放。', links)
        out = os.path.join(ROOT, 'renders', 'index.html')
        open(out, 'w', encoding='utf-8').write(html)
        built.append(out)
        print('WROTE', os.path.relpath(out, ROOT), '|', len(all_secs), 'sections')
    if not built:
        print('nothing to build (no renders/ found?)')
        sys.exit(1)


if __name__ == '__main__':
    main()
