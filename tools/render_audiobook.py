#!/usr/bin/env python3
"""把站点原文渲染成逐句高亮的「有声视频读物」MP4（离线，只用本机工具）。

依赖：macOS `say`（中文语音）、Node + tools/audiobook/node_modules/playwright-core（截屏）、`ffmpeg`。
流程：
  1. 解析原文 md → 行/标题块 → 切句（每条句子是一个高亮单元）
  2. 每句 `say` 合成 wav（带缓存）→ 修掉首尾静音 → 按 30fps 帧边界拼成整条音轨（文本时间轴精确到帧）
  3. 按句分页，用 tools/audiobook/template.html + shot.js 逐状态截 1920×1080 图
  4. ffmpeg concat 图片（每张持续时间=句子帧数）+ 音轨 → H.264/AAC MP4

用法：
  python3 tools/render_audiobook.py --series 永夜诗系列
  python3 tools/render_audiobook.py 15438677 15438682 --voice Tingting --rate 190
  python3 tools/render_audiobook.py --series 永夜诗系列 --size 1080x1920 --out renders_portrait
可选：--bed 0.012 叠一层低通布朗噪底噪；--force 重渲；--jobs TTS 并发。
"""
import argparse
import array
import glob
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
import wave
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SR = 22050
SHOT_JS = os.path.join(ROOT, 'tools', 'audiobook', 'shot.js')
CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'


# ---------------- 文本解析 ----------------
def esc(s):
    return (s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))


def parse_article(path):
    text = open(path, encoding='utf-8').read()
    meta, body = {}, text
    if text.startswith('---'):
        m = re.match(r'^---\s*\n(.*?)\n---\s*\n(.*)', text, re.S)
        if m:
            for line in m.group(1).splitlines():
                if ':' in line:
                    k, v = line.split(':', 1)
                    meta[k.strip()] = v.strip().strip('"')
            body = m.group(2)
    return meta, body


def rich_split(s):
    """'a**b**c' -> [(char, bold)]"""
    out, bold, i = [], False, 0
    while i < len(s):
        if s.startswith('**', i):
            bold = not bold
            i += 2
            continue
        out.append((s[i], bold))
        i += 1
    return out


END = set('。！？!?')
CLOSE = set('」』”"’）)】》')


def split_sentences(chars):
    sents, cur, i, n = [], [], 0, len(chars)
    while i < n:
        cur.append(chars[i])
        if chars[i][0] in END:
            j = i + 1
            while j < n and (chars[j][0] in END or chars[j][0] in CLOSE):
                cur.append(chars[j])
                j += 1
            sents.append(cur)
            cur = []
            i = j
            continue
        i += 1
    if cur and ''.join(c for c, _ in cur).strip():
        sents.append(cur)
    return sents


def speech_of(sc):
    s = ''.join(c for c, _ in sc)
    s = re.sub(r'^[-—–]+\s*', '', s)  # 行首的破折号（引文署名）不念
    s = re.sub(r'[~～♪♫♩]', '', s)
    for ch in '【】[]':
        s = s.replace(ch, '')
    return re.sub(r'\s+', ' ', s).strip()


def html_of(sc):
    out, buf, cur = [], '', None
    for c, b in sc:
        if b != cur:
            if buf:
                out.append('<b>%s</b>' % esc(buf) if cur else esc(buf))
            buf, cur = '', b
        buf += c
    if buf:
        out.append('<b>%s</b>' % esc(buf) if cur else esc(buf))
    return ''.join(out)


def make_blocks(body, title):
    blocks = []
    title_key = re.sub(r'\s+', '', title)
    for raw in body.splitlines():
        s = raw.strip()
        if not s or set(s) <= set('-—=_'):
            continue
        s = re.sub(r'\s+', ' ', s.replace('\xa0', ' ').replace('\u3000', ' ')).strip()
        kind = 'line'
        if s.startswith('#'):
            s = re.sub(r'\s+', ' ', s.lstrip('#')).strip()
            kind = 'heading'
        chars = rich_split(s)
        plain = ''.join(c for c, _ in chars)
        key = re.sub(r'\s+', '', plain)
        if not key:
            continue
        if (key.startswith('原作a岛串号') or '转载已获得原作者允许' in key or key.startswith('原文链接')
                or key.startswith('转载或摘编') or key == '八爪小喵' or key == title_key):
            continue
        sents = []
        for sc in split_sentences(chars):
            sp, ht = speech_of(sc), html_of(sc)
            if not sp or not re.sub(r'<[^>]+>', '', ht).strip():
                continue
            sents.append({'speech': sp, 'html': ht})
        if sents:
            blocks.append({'kind': kind, 'text': plain, 'sents': sents})
    return blocks


# ---------------- 分页 ----------------
def block_px(b, chars_per_line=36):
    if b['kind'] == 'heading':
        n = max(1, math.ceil(len(b['text']) / 30))
        return n * 64 + 26
    n = max(1, math.ceil(len(b['text']) / chars_per_line))
    return n * 73 + 4


def paginate(blocks, budget=772, run_px=50):
    pages, cur, cur_h, section = [], [], 0.0, ''

    def flush():
        nonlocal cur, cur_h
        if not cur:
            return
        title = cur[0]['text'] if cur[0]['kind'] == 'heading' else ''
        pages.append({'title': title, 'run': '' if title else section, 'blocks': cur})
        cur, cur_h = [], 0.0

    for b in blocks:
        h = block_px(b)
        if b['kind'] == 'heading':
            flush()
            section = b['text']
            cur, cur_h = [b], h
            continue
        extra = 0.0 if cur else (run_px if section else 0.0)
        if cur and cur_h + h > budget:
            flush()
            extra = run_px if section else 0.0
        cur_h += extra + h
        cur.append(b)
    flush()
    return pages


# ---------------- 语音 ----------------
def tts_cached(text, voice, rate, cache_dir, jobs=1):
    key = hashlib.md5(('%s|%s|%s' % (voice, rate, text)).encode('utf-8')).hexdigest()[:14]
    path = os.path.join(cache_dir, key + '.wav')
    if os.path.exists(path):
        return path
    tmp = '%s.%d.%d.tmp' % (path, os.getpid(), threading.get_ident())
    cmd = ['say', '-v', voice, '-r', str(rate), '--file-format=WAVE',
           '--data-format=LEI16@%d' % SR, '-o', tmp, '--', text if not text.startswith('-') else ' ' + text]
    last = None
    for attempt in range(3):
        r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        if r.returncode == 0 and os.path.exists(tmp) and os.path.getsize(tmp) > 44:
            os.replace(tmp, path)
            return path
        last = r.stderr
        time.sleep(0.6)
    raise RuntimeError('say failed for %r: %s' % (text, (last or '').strip()))


def _frame_loud(chunk, thresh):
    return max(chunk) > thresh or min(chunk) < -thresh


def read_trim(path, head_pad=260, tail_pad=800, thresh=170):
    w = wave.open(path, 'rb')
    try:
        assert w.getframerate() == SR and w.getnchannels() == 1 and w.getsampwidth() == 2, \
            'unexpected wav format %s: %s/%s/%s' % (path, w.getframerate(), w.getnchannels(), w.getsampwidth())
        n = w.getnframes()
        data = array.array('h')
        data.frombytes(w.readframes(n))
    finally:
        w.close()
    fsz = 735
    first = None
    for i in range(0, n, fsz):
        if _frame_loud(data[i:i + fsz], thresh):
            for k in range(i, min(n, i + fsz)):
                if abs(data[k]) > thresh:
                    first = k
                    break
            break
    if first is None:
        return array.array('h')
    last = None
    start = ((n - 1) // fsz) * fsz
    i = start
    while i >= 0:
        if _frame_loud(data[i:i + fsz], thresh):
            for k in range(min(n, i + fsz) - 1, i - 1, -1):
                if abs(data[k]) > thresh:
                    last = k
                    break
            break
        i -= fsz
    if last is None:
        last = n - 1
    a = max(0, first - head_pad)
    b = min(n, last + tail_pad)
    return data[a:b]


def zeros(n):
    return array.array('h', [0]) * n


def mmss(sec):
    sec = int(sec)
    return '%02d:%02d' % (sec // 60, sec % 60)


# ---------------- 组装 ----------------
def build_states(pages, meta):
    order = []
    for pi, pg in enumerate(pages):
        for bi, b in enumerate(pg['blocks']):
            for si in range(len(b['sents'])):
                order.append((pi, bi, si))
    return order


def make_meta(at_meta, full_title, short, no, index, total, credit):
    return {'series': at_meta.get('series', ''), 'id': at_meta.get('id', ''), 'full': full_title,
            'short': short, 'no': no, 'index': index, 'total': total, 'credit': credit}


def render_one(path, meta, args, out_dir, work_dir, idx, total, credit):
    fps = args.fps
    spf = SR // fps
    W, H = [int(x) for x in args.size.lower().split('x')]
    at_id = meta.get('id', os.path.basename(path)[:-3])
    title = meta.get('title', '')
    m = re.match(r'^.*?\((\d+)\)\s*(.*)$', title)
    no, short = (m.group(1), m.group(2)) if m else ('', title)
    safe = re.sub(r'[\\/:*?"<>|\s]+', '_', short).strip('_') or at_id
    out_name = '%s_%s.mp4' % (('%02d' % int(no)) if no.isdigit() else at_id, safe)
    out_path = os.path.join(out_dir, out_name)
    if os.path.exists(out_path) and not args.force:
        print('SKIP %s (%s)' % (out_name, os.path.basename(out_path)))
        return {'id': at_id, 'title': title, 'file': out_name, 'skipped': True}

    body = parse_article(path)[1]
    blocks = make_blocks(body, title)
    pages = paginate(blocks, budget=args.budget)
    order = build_states(pages, meta)
    M = make_meta(meta, title, short, no, idx, total, credit)

    tts_dir = os.path.join(work_dir, 'tts')
    os.makedirs(tts_dir, exist_ok=True)
    texts = [pages[pi]['blocks'][bi]['sents'][si]['speech'] for pi, bi, si in order]
    with ThreadPoolExecutor(max_workers=args.jobs) as ex:
        wavs = list(ex.map(lambda t: tts_cached(t, args.voice, args.rate, tts_dir), texts))

    intro_frames = int(round(args.intro * fps))
    outro_frames = int(round(args.outro * fps))
    parts, cursor = [], intro_frames
    for (pi, bi, si), wav in zip(order, wavs):
        samples = read_trim(wav)
        b = pages[pi]['blocks'][bi]
        if len(samples) == 0:
            frames = max(1, int(round(0.8 * fps)))
            pad = frames * spf
        else:
            is_end = si == len(b['sents']) - 1
            gap = (args.gap_head if b['kind'] == 'heading' else args.gap_block) if is_end else args.gap_mid
            frames = int(math.ceil((len(samples) + int(gap * SR)) / spf))
            pad = frames * spf - len(samples)
        parts.append((samples, pad, frames, cursor))
        cursor += frames
    total_frames = cursor + outro_frames
    dur = total_frames / fps

    # 时间轴
    states = [{'mode': 'intro', 'meta': M}]
    durations = [intro_frames]
    for (pi, bi, si), (samples, pad, fr, start_frame) in zip(order, parts):
        pg = pages[pi]
        states.append({
            'mode': 'page', 'meta': M, 'b': bi, 's': 0 if pg['blocks'][bi]['kind'] == 'heading' else si,
            'page': {'title': pg['title'], 'run': pg['run'],
                     'blocks': [{'kind': x['kind'], 'spans': [y['html'] for y in x['sents']]} for x in pg['blocks']]},
            'time': mmss(start_frame / fps), 'totalTime': mmss(dur), 'progress': start_frame / total_frames,
        })
        durations.append(fr)
    states.append({'mode': 'outro', 'meta': M})
    durations.append(outro_frames)

    # 音轨
    article_work = os.path.join(work_dir, at_id)
    img_dir = os.path.join(article_work, 'img')
    os.makedirs(img_dir, exist_ok=True)
    for f in glob.glob(os.path.join(img_dir, '*.png')):
        os.remove(f)
    audio_path = os.path.join(article_work, 'audio.wav')
    with wave.open(audio_path, 'wb') as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(SR)
        out.writeframes(zeros(intro_frames * spf).tobytes())
        for samples, pad, fr, _ in parts:
            if len(samples):
                out.writeframes(samples.tobytes())
            if pad > 0:
                out.writeframes(zeros(pad).tobytes())
        out.writeframes(zeros(outro_frames * spf).tobytes())

    # 截屏
    states_path = os.path.join(article_work, 'states.json')
    json.dump(states, open(states_path, 'w', encoding='utf-8'), ensure_ascii=False)
    env = dict(os.environ, CHROME_PATH=os.environ.get('CHROME_PATH', CHROME), AB_GRAIN=str(args.grain))
    r = subprocess.run(['node', SHOT_JS, states_path, img_dir, str(W), str(H)], capture_output=True, text=True, env=env)
    out_txt = (r.stdout or '') + (r.stderr or '')
    if r.returncode != 0 or 'OVERFLOW' in out_txt:
        raise RuntimeError('shot failed for %s: %s' % (at_id, out_txt.strip()[:1200]))

    # concat 列表
    list_path = os.path.join(article_work, 'concat.txt')
    with open(list_path, 'w', encoding='utf-8') as f:
        f.write('ffconcat version 1.0\n')
        for i, fr in enumerate(durations):
            f.write("file '%s'\n" % os.path.join(img_dir, '%04d.png' % i))
            f.write('duration %.6f\n' % (fr / fps))
        f.write("file '%s'\n" % os.path.join(img_dir, '%04d.png' % (len(durations) - 1)))

    fade_out = max(0.0, dur - 0.75)
    cmd = ['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
           '-f', 'concat', '-safe', '0', '-i', list_path]
    if args.bed > 0:
        cmd += ['-i', audio_path, '-f', 'lavfi', '-t', '%.3f' % dur,
                '-i', 'anoisesrc=color=brown:sample_rate=%d:amplitude=0.35' % SR]
        fc = ('[2:a]lowpass=f=170,volume=%.4f,afade=t=in:st=0:d=1.2[a2];'
              '[1:a][a2]amix=inputs=2:duration=first:normalize=0[aout]' % args.bed)
        cmd += ['-filter_complex', fc, '-map', '0:v', '-map', '[aout]']
    else:
        cmd += ['-i', audio_path, '-map', '0:v', '-map', '1:a']
    cmd += ['-vf', 'fps=%d,format=yuv420p,fade=t=in:st=0:d=0.45,fade=t=out:st=%.3f:d=0.7' % (fps, fade_out),
            '-c:v', 'libx264', '-preset', args.preset, '-crf', str(args.crf), '-r', str(fps), '-g', str(fps * 2),
            '-c:a', 'aac', '-b:a', '128k', '-ar', str(SR), '-ac', '1',
            '-shortest', '-movflags', '+faststart', out_path]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError('ffmpeg failed for %s: %s' % (at_id, (r.stderr or '')[-1200:]))

    # 校验
    pr = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration,size',
                         '-of', 'json', out_path], capture_output=True, text=True)
    info = json.loads(pr.stdout or '{}').get('format', {})
    got = float(info.get('duration', 0))
    if abs(got - dur) > 0.35:
        print('  WARN duration mismatch %s: got %.2fs want %.2fs' % (at_id, got, dur))
    size = os.path.getsize(out_path)
    print('[%d/%d] %s  %s  %.1fMB  pages=%d sents=%d frames=%d %.1fs' % (
        idx, total, at_id, mmss(dur), size / 1048576, len(pages), len(order), total_frames, dur), flush=True)
    return {'id': at_id, 'title': title, 'file': out_name, 'duration': round(dur, 2),
            'frames': total_frames, 'pages': len(pages), 'sentences': len(order),
            'bytes': size, 'voice': args.voice, 'rate': args.rate, 'fps': fps, 'size': args.size}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ids', nargs='*')
    ap.add_argument('--series', default='')
    ap.add_argument('--voice', default='Tingting')
    ap.add_argument('--rate', type=int, default=190)
    ap.add_argument('--fps', type=int, default=30)
    ap.add_argument('--size', default='1920x1080')
    ap.add_argument('--crf', type=int, default=23)
    ap.add_argument('--preset', default='medium')
    ap.add_argument('--out', default='renders')
    ap.add_argument('--work', default='/tmp/audiobook_work')
    ap.add_argument('--bed', type=float, default=0.0)
    ap.add_argument('--jobs', type=int, default=4)
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--max', type=int, default=0)
    ap.add_argument('--grain', type=float, default=0.015, help='背景颗粒强度，0 关闭')
    ap.add_argument('--budget', type=float, default=772)
    ap.add_argument('--intro', type=float, default=3.4)
    ap.add_argument('--outro', type=float, default=2.8)
    ap.add_argument('--gap-mid', type=float, default=0.15)
    ap.add_argument('--gap-block', type=float, default=0.34)
    ap.add_argument('--gap-head', type=float, default=0.50)
    args = ap.parse_args()

    files = sorted(glob.glob(os.path.join(ROOT, 'data', 'articles', '*', '*.md')))
    metas = []
    for p in files:
        meta, _ = parse_article(p)
        metas.append((p, meta))

    picked = []
    if args.series:
        picked = [(p, m) for p, m in metas if m.get('series', '') == args.series]
        picked.sort(key=lambda pm: int(pm[1].get('publish_time', 0) or 0))
    if args.ids:
        want = [str(x) for x in args.ids]
        byid = {str(m.get('id', os.path.basename(p)[:-3])): (p, m) for p, m in metas}
        picked = [byid[i] for i in want if i in byid]
    if not picked:
        print('no articles selected; use --series <系列名> or ids')
        sys.exit(2)
    if args.max:
        picked = picked[:args.max]

    series_name = picked[0][1].get('series', '未分类')
    out_dir = os.path.join(ROOT, args.out, series_name) if args.out else os.path.join(ROOT, args.out)
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(args.work, exist_ok=True)

    # credit 行（原作 a岛串号）
    first_body = parse_article(picked[0][0])[1]
    mc = re.search(r'原作\s*a岛串号\s*(No\.?\s*\d+)', first_body)
    credit = ('原作 a岛串号 ' + re.sub(r'\s+', '', mc.group(1))) if mc else ''

    manifest_path = os.path.join(out_dir, 'manifest.json')
    manifest = []
    if os.path.exists(manifest_path):
        try:
            manifest = json.load(open(manifest_path, encoding='utf-8'))
        except Exception:
            manifest = []
    entries = []
    for i, (p, meta) in enumerate(picked, 1):
        e = render_one(p, meta, args, out_dir, args.work, i, len(picked), credit)
        entries.append(e)
        if not e.get('skipped'):
            manifest = [x for x in manifest if x.get('id') != e['id']] + [e]
            json.dump(manifest, open(manifest_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    tot = sum(e.get('duration', 0) for e in entries)
    print('DONE %d files, total %s' % (len(entries), mmss(tot) if tot < 3600 else '%d:%02d:%02d' % (int(tot) // 3600, int(tot) % 3600 // 60, int(tot) % 60)))


if __name__ == '__main__':
    main()
