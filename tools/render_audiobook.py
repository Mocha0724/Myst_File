#!/usr/bin/env python3
"""把站点原文渲染成逐句高亮的「有声视频读物」MP4（离线，只用本机工具）。

依赖：`edge-tts`（默认引擎，联网，多音色分角色；`pip install edge-tts`）或 macOS `say`（回退，--engine say）、
Node + tools/audiobook/node_modules/playwright-core（截屏）、`ffmpeg`（libx264 + aac）。
流程：
  1. 解析原文 md → 行/标题块 → 切句（每条句子是一个高亮单元）
  2. 按 data/audiobook_voices.json 给每句分配角色（旁白 / 括号提示 / 各说话人），
     每句用该角色音色合成 wav（带缓存）→ 修掉首尾静音 → 按 30fps 帧边界拼成整条音轨（文本时间轴精确到帧）
  3. 按句分页，用 tools/audiobook/template.html + shot.js 逐状态截 1920×1080 图
     （背景氛围图按 data/audiobook_bgs.json 选：data/audiobook_bgs/ 下的暗调场景，参数 --bg / --bg-opacity）
  4. ffmpeg concat 图片（每张持续时间=句子帧数）+ 音轨（edge 缺省 +5dB 并限幅）→ H.264/AAC MP4

用法：
  python3 tools/render_audiobook.py --plan --series 永夜诗系列      # 只看角色/句数分配
  python3 tools/render_audiobook.py --series 永夜诗系列               # 整系列（edge 多音色）
  python3 tools/render_audiobook.py 15438677 --engine say --rate 190  # 回退本机 say（单一音色）
  python3 tools/render_audiobook.py --series 永夜诗系列 --size 1080x1920 --out renders_portrait
可选：--voice 覆盖旁白音色；--pitch 全局音高偏移 Hz；--voices 换角色配置；--gain 响度增益 dB；
      --bg none 关背景 / --bg 议会厅.jpg 指定背景；--bg-opacity 背景不透明度；
      --bed 0.012 叠一层低通布朗噪底噪；--force 重渲；--jobs TTS 并发。
"""
import argparse
import array
import asyncio
import glob
import hashlib
import json
import math
import os
import pathlib
import re
import subprocess
import sys
import threading
import time
import wave
from concurrent.futures import ThreadPoolExecutor

try:
    import edge_tts
except Exception:  # 允许只用 say 引擎
    edge_tts = None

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
def is_cue(text):
    t = (text or '').strip()
    return bool(re.fullmatch(r'[（(].+[）)]', t) or re.fullmatch(r'\[.+\]', t) or re.fullmatch(r'【.+】', t))


def load_voices(path):
    if path and os.path.exists(path):
        try:
            return json.load(open(path, encoding='utf-8'))
        except Exception as e:
            print('WARN voices config unreadable: %s' % e)
    return {'roles': {}, 'series': {}, 'speak_map': {}}


def load_bgs(path):
    if path and os.path.exists(path):
        try:
            return json.load(open(path, encoding='utf-8'))
        except Exception as e:
            print('WARN bgs config unreadable: %s' % e)
    return {'series': {}}


def pick_bg(args, meta):
    """选该篇的背景氛围图，返回文件路径（空字符串 = 不用背景）。"""
    mode = (getattr(args, 'bg', '') or '').strip()
    if mode in ('none', 'off', '0', '-'):
        return ''
    if mode and mode != 'auto':
        return mode if os.path.isabs(mode) else os.path.join(args.bg_dir, mode)
    cfg = load_bgs(getattr(args, 'bgs', ''))
    sc = (cfg.get('series') or {}).get(meta.get('series', '')) or {}
    name = (sc.get('ids') or {}).get(str(meta.get('id'))) or sc.get('default') or cfg.get('default') or ''
    return os.path.join(args.bg_dir, name) if name else ''


def plan_roles(blocks, vcfg, series):
    """给每个 block 打上 role。

    - 括号提示行（（…）/ […] / 【…】）默认用 stage 声读；匹配到规则且规则带
      cue_self 时改用该角色的音色读（如（听众的笑声）、【灰光】）。
    - 说话人标签命中规则后，后续台词沿用该角色，直到下一条规则或新的 【…】 小节。
    - transient 角色（如 crowd）只作用于紧随其后的那一句；若紧跟的是诗句（含 ~♪）
      或公告句式，则回到旁白。
    - 标题（# …）一律回到旁白。
    """
    scfg = (vcfg.get('series') or {}).get(series) or {}
    rules = scfg.get('speaker_rules') or []
    narrator = scfg.get('narrator') or 'narrator'
    roles = vcfg.get('roles') or {}
    cur = narrator
    pending = None
    for i, b in enumerate(blocks):
        if b['kind'] == 'heading':
            b['role'] = narrator
            cur, pending = narrator, None
            continue
        t = b['text']
        if is_cue(t):
            rule = None
            for r in rules:
                if re.search(r['match'], t):
                    rule = r
                    break
            if rule:
                role = rule['role']
                b['role'] = role if rule.get('cue_self') else 'stage'
                if (roles.get(role) or {}).get('transient'):
                    pending = role
                    cur = narrator
                else:
                    cur, pending = role, None
            else:
                b['role'] = 'stage'
                if t.startswith('【'):
                    cur, pending = narrator, None
            continue
        if pending:
            role = pending
            pending = None
            nxt = ''
            for nb in blocks[i + 1:]:
                if nb['kind'] != 'heading' and not is_cue(nb['text']):
                    nxt = nb['text']
                    break
            song = re.search(r'[~～♪♫]', t) or re.search(r'[~～♪♫]', nxt)
            if song or re.match(r'(警报|请各位|赞美)', t):
                role = narrator
            b['role'] = role
        else:
            b['role'] = cur
    return blocks


def role_spec(vcfg, role, args):
    """把 roles 配置 + CLI 覆盖 解析成合成参数 (voice, rate, pitch, fx)。"""
    roles = vcfg.get('roles') or {}
    r = roles.get(role) or roles.get('narrator') or {}
    voice = r.get('voice') or args.voice
    if role == (vcfg.get('series', {}).get(getattr(args, '_series', ''), {}) or {}).get('narrator') and args.voice:
        voice = args.voice  # --voice 只覆盖旁白音色
    rate = int(r.get('rate', 0) or 0)
    pitch = int(r.get('pitch', 0) or 0) + int(getattr(args, 'pitch', 0) or 0)
    fx = r.get('fx') or ''
    if args.engine == 'say':
        return (args.voice or 'Tingting', args.rate, 0, '')
    cli_pct = 0
    if getattr(args, 'rate', 190) and args.rate != 190:
        cli_pct = int(round((args.rate / 190.0 - 1) * 100))
    return (voice, rate + cli_pct, pitch, fx)


def _edge_rate(pct):
    return ('+%d%%' % pct) if pct >= 0 else ('%d%%' % pct)


def _edge_pitch(hz):
    return ('+%dHz' % hz) if hz >= 0 else ('%dHz' % hz)


def tts_cached(text, spec, cache_dir, engine='edge', mp3_dir=None):
    """返回该句的 22050Hz 单声道 WAV 路径（按 语音/语速/音高/音效/文本 缓存）。"""
    voice, rate, pitch, fx = spec
    if not re.search(r'[\u4e00-\u9fffA-Za-z0-9]', text):
        # 纯标点/省略号：任何 TTS 都读不出音，直接给一段静音（后续统一按 0.8s 停顿处理）
        silent = os.path.join(cache_dir, 'silent.wav')
        if not (os.path.exists(silent) and os.path.getsize(silent) > 44):
            tmp = '%s.%d.%d.tmp' % (silent, os.getpid(), threading.get_ident())
            with wave.open(tmp, 'wb') as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(SR)
                w.writeframes(zeros(int(SR * 0.1)).tobytes())
            try:
                os.replace(tmp, silent)
            except OSError:
                pass  # 其它线程已写入
        return silent
    if engine == 'say':
        key = hashlib.md5(('%s|%s|%s' % (voice, rate, text)).encode('utf-8')).hexdigest()[:14]
    else:
        key = hashlib.md5(('edge|%s|%s|%s|%s|%s' % (voice, rate, pitch, fx, text)).encode('utf-8')).hexdigest()[:14]
    path = os.path.join(cache_dir, key + '.wav')
    if os.path.exists(path) and os.path.getsize(path) > 44:
        return path
    if engine == 'say':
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

    # edge-tts
    if edge_tts is None:
        raise RuntimeError('edge-tts 未安装：pip install edge-tts（或改用 --engine say）')
    os.makedirs(mp3_dir, exist_ok=True)
    mp3 = os.path.join(mp3_dir, key + '.mp3')
    last = None
    if not (os.path.exists(mp3) and os.path.getsize(mp3) > 200):
        for attempt in range(4):
            try:
                async def _do(p=mp3):
                    c = edge_tts.Communicate(text, voice, rate=_edge_rate(rate), pitch=_edge_pitch(pitch))
                    await c.save(p + '.part')
                asyncio.run(_do())
                if os.path.exists(mp3 + '.part') and os.path.getsize(mp3 + '.part') > 200:
                    os.replace(mp3 + '.part', mp3)
                    break
                last = 'empty mp3'
            except Exception as e:  # 网络抖动重试
                last = repr(e)
            time.sleep(1.2 + attempt * 0.8)
        else:
            raise RuntimeError('edge-tts failed for %r (%s %s): %s' % (text, voice, _edge_rate(rate), last))
    tmp = '%s.%d.%d.tmp.wav' % (path, os.getpid(), threading.get_ident())
    cmd = ['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error', '-i', mp3]
    if fx:
        cmd += ['-af', fx]
    cmd += ['-ac', '1', '-ar', str(SR), '-sample_fmt', 's16', tmp]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(tmp):
        raise RuntimeError('ffmpeg decode failed for %s: %s' % (mp3, (r.stderr or '')[-300:]))
    os.replace(tmp, path)
    return path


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

    args._series = meta.get('series', '')
    body = parse_article(path)[1]
    blocks = make_blocks(body, title)
    vcfg = load_voices(args.voices)
    plan_roles(blocks, vcfg, meta.get('series', ''))
    smap = vcfg.get('speak_map') or {}
    for b in blocks:
        for sn in b['sents']:
            sp = sn['speech']
            for k, v in smap.items():
                if k in sp:
                    sp = sp.replace(k, v)
            sn['speech'] = re.sub(r'\s+', ' ', sp).strip()
    pages = paginate(blocks, budget=args.budget)
    order = build_states(pages, meta)
    M = make_meta(meta, title, short, no, (int(no) if no.isdigit() else idx), total, credit)

    tts_dir = os.path.join(work_dir, 'tts')
    os.makedirs(tts_dir, exist_ok=True)
    mp3_dir = os.path.join(work_dir, 'tts_edge_src')
    tasks = []
    for pi, bi, si in order:
        blk = pages[pi]['blocks'][bi]
        tasks.append((blk['sents'][si]['speech'], role_spec(vcfg, blk.get('role', 'narrator'), args)))
    with ThreadPoolExecutor(max_workers=args.jobs) as ex:
        wavs = list(ex.map(lambda t: tts_cached(t[0], t[1], tts_dir, args.engine, mp3_dir), tasks))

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
    bg_rel = ''
    bg_path = pick_bg(args, meta)
    if bg_path:
        if os.path.exists(bg_path):
            bg_abs = os.path.abspath(bg_path)
            env['AB_BG'] = pathlib.Path(bg_abs).as_uri()
            bg_rel = os.path.relpath(bg_abs, ROOT)
            if getattr(args, 'bg_opacity', 0):
                env['AB_BGOP'] = ('%g' % args.bg_opacity)
        else:
            print('  WARN bg not found: %s' % bg_path)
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
    gain = args.gain if args.gain is not None else (5.0 if args.engine == 'edge' else 0.0)
    again = ('volume=%.2fdB,alimiter=limit=0.95:level=disabled' % gain) if gain else ''
    if args.bed > 0:
        cmd += ['-i', audio_path, '-f', 'lavfi', '-t', '%.3f' % dur,
                '-i', 'anoisesrc=color=brown:sample_rate=%d:amplitude=0.35' % SR]
        fc = ('[2:a]lowpass=f=170,volume=%.4f,afade=t=in:st=0:d=1.2[a2];'
              '[1:a][a2]amix=inputs=2:duration=first:normalize=0%s[aout]' %
              (args.bed, (',' + again) if again else ''))
        cmd += ['-filter_complex', fc, '-map', '0:v', '-map', '[aout]']
    else:
        cmd += ['-i', audio_path, '-map', '0:v', '-map', '1:a']
        if again:
            cmd += ['-af', again]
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
    print('[%d/%d] %s  %s  %.1fMB  pages=%d sents=%d frames=%d %.1fs  bg=%s' % (
        idx, total, at_id, mmss(dur), size / 1048576, len(pages), len(order), total_frames, dur,
        os.path.basename(bg_rel) if bg_rel else '-'), flush=True)
    return {'id': at_id, 'title': title, 'file': out_name, 'duration': round(dur, 2),
            'frames': total_frames, 'pages': len(pages), 'sentences': len(order),
            'bytes': size, 'engine': args.engine, 'fps': fps, 'size': args.size,
            'bg': os.path.basename(bg_rel) if bg_rel else '',
            'roles': sorted(set(pages[pi]['blocks'][bi].get('role', 'narrator') for pi, bi, _ in order))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ids', nargs='*')
    ap.add_argument('--series', default='')
    ap.add_argument('--engine', default='edge', choices=['edge', 'say'], help='edge=edge-tts 多音色（默认）；say=macOS 本机语音')
    ap.add_argument('--voice', default='', help='覆盖旁白音色（edge: zh-CN-YunyangNeural 等；say: Tingting）')
    ap.add_argument('--pitch', type=int, default=0, help='全局音高偏移 Hz（edge，叠加在各角色之上）')
    ap.add_argument('--voices', default=os.path.join(ROOT, 'data', 'audiobook_voices.json'), help='多音色角色配置')
    ap.add_argument('--plan', action='store_true', help='只打印每篇的角色/句数分配，不渲染')
    ap.add_argument('--rate', type=int, default=190, help='语速：say=每分钟词数；edge=按 190 为基准换算成百分比偏移')
    ap.add_argument('--fps', type=int, default=30)
    ap.add_argument('--size', default='1920x1080')
    ap.add_argument('--crf', type=int, default=23)
    ap.add_argument('--preset', default='medium')
    ap.add_argument('--out', default='renders')
    ap.add_argument('--work', default='/tmp/audiobook_work')
    ap.add_argument('--gain', type=float, default=None, help='响度增益 dB（缺省：edge 引擎 +5.0，say 引擎 0；带 alimiter 防削波）')
    ap.add_argument('--bed', type=float, default=0.0)
    ap.add_argument('--jobs', type=int, default=4)
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--max', type=int, default=0)
    ap.add_argument('--grain', type=float, default=0.015, help='背景颗粒强度，0 关闭')
    ap.add_argument('--bg', default='', help='背景氛围图：缺省/auto=按 data/audiobook_bgs.json 分配；none 关闭；也可给文件名或绝对路径')
    ap.add_argument('--bgs', default=os.path.join(ROOT, 'data', 'audiobook_bgs.json'), help='背景图分配配置')
    ap.add_argument('--bg-dir', default=os.path.join(ROOT, 'data', 'audiobook_bgs'), help='背景图目录')
    ap.add_argument('--bg-opacity', type=float, default=0.0, help='背景图不透明度 0~1（0=模板默认 0.5）')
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

    if args.plan:
        vcfg = load_voices(args.voices)
        from collections import Counter
        for p, meta in picked:
            args._series = meta.get('series', '')
            body = parse_article(p)[1]
            blocks = make_blocks(body, meta['title'])
            plan_roles(blocks, vcfg, meta.get('series', ''))
            cnt = Counter()
            for b in blocks:
                cnt[b.get('role', 'narrator')] += len(b['sents'])
            cues = [(b['text'][:18], b.get('role')) for b in blocks if is_cue(b['text']) and b.get('role') == 'stage']
            voices = {}
            for r in cnt:
                voices[r] = role_spec(vcfg, r, args)[0].replace('zh-CN-', '').replace('Neural', '')
            bgp = pick_bg(args, meta)
            print(meta.get('id'), meta.get('title'), dict(cnt), 'bg=%s' % (os.path.basename(bgp) if bgp else '-'))
            print('   voices:', voices)
            print('   cues:', ' | '.join('%s->%s' % (c, r) for c, r in cues[:14]))
        sys.exit(0)

    series_name = picked[0][1].get('series', '未分类')
    # 篇数基准取该系列在目录里的总篇数（优先 data/catalog.json），这样分批 / 按 id 补渲时
    # 画面上的「第 N 篇 / 共 M 篇」仍然正确
    series_total = 0
    try:
        _cat = json.load(open(os.path.join(ROOT, 'data', 'catalog.json'), encoding='utf-8'))
        series_total = len((_cat.get(series_name) or [])) if isinstance(_cat, dict) else 0
    except Exception:
        series_total = 0
    if not series_total:
        series_total = sum(1 for _p, _m in metas if _m.get('series', '') == series_name)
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
        e = render_one(p, meta, args, out_dir, args.work, i, series_total, credit)
        entries.append(e)
        if not e.get('skipped'):
            manifest = [x for x in manifest if x.get('id') != e['id']] + [e]
            json.dump(manifest, open(manifest_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    tot = sum(e.get('duration', 0) for e in entries)
    print('DONE %d files, total %s' % (len(entries), mmss(tot) if tot < 3600 else '%d:%02d:%02d' % (int(tot) // 3600, int(tot) % 3600 // 60, int(tot) % 60)))


if __name__ == '__main__':
    main()
