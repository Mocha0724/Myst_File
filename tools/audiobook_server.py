#!/usr/bin/env python3
"""有声读物本地播放服务（纯标准库，支持 HTTP Range / 206）。

为什么需要它：
  file:// 下浏览器播放本地 MP4 时进度条常常无法自由拖动（没有分段请求，seek 会失效或卡住）。
  这个脚本在工作区根目录起一个只监听 127.0.0.1 的小服务，按 HTTP Range 分段返回视频，
  浏览器就能正常拖动进度条、跳转、续播。

用法：
  python3 tools/audiobook_server.py            # 起服务并自动打开 renders/index.html
  python3 tools/audiobook_server.py --port 8790 --no-open
"""
import argparse
import os
import re
import socket
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHUNK = 256 * 1024

MIME = {
    '.html': 'text/html; charset=utf-8',
    '.htm': 'text/html; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.js': 'application/javascript; charset=utf-8',
    '.json': 'application/json; charset=utf-8',
    '.mp4': 'video/mp4',
    '.m4v': 'video/mp4',
    '.webm': 'video/webm',
    '.mp3': 'audio/mpeg',
    '.wav': 'audio/wav',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.png': 'image/png',
    '.webp': 'image/webp',
    '.svg': 'image/svg+xml',
    '.txt': 'text/plain; charset=utf-8',
    '.md': 'text/markdown; charset=utf-8',
}

RANGE_RE = re.compile(r'bytes=(\d*)-(\d*)')


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *args):  # 安静一点，只打印错误
        if args and str(args[0]).startswith(('4', '5')):
            sys.stderr.write('%s %s\n' % (self.address_string(), fmt % args))

    def handle_one_request(self):
        try:
            super().handle_one_request()
        except (ConnectionResetError, BrokenPipeError, TimeoutError):
            self.close_connection = True

    def guess(self, path):
        ext = os.path.splitext(path)[1].lower()
        return MIME.get(ext) or 'application/octet-stream'

    def send_headers_common(self, extra=None):
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Cache-Control', 'no-cache')
        for k, v in (extra or {}).items():
            self.send_header(k, v)

    def do_HEAD(self):
        self.serve(head_only=True)

    def do_GET(self):
        self.serve()

    def serve(self, head_only=False):
        rel = unquote(urlsplit(self.path).path)
        if rel == '/favicon.ico':
            self.send_response(204)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        if rel.endswith('/'):
            rel += 'index.html'
        full = os.path.normpath(os.path.join(ROOT, rel.lstrip('/')))
        if not (full == ROOT or full.startswith(ROOT + os.sep)):
            self.send_error(403)
            return
        if os.path.isdir(full):
            full = os.path.join(full, 'index.html')
        if not os.path.isfile(full):
            self.send_error(404)
            return
        size = os.path.getsize(full)
        ctype = self.guess(full)
        rng = self.headers.get('Range')
        start, end = 0, size - 1
        partial = False
        if rng and size > 0:
            m = RANGE_RE.search(rng)
            if m:
                a, b = m.group(1), m.group(2)
                if a == '' and b == '':
                    pass
                elif a == '':
                    n = int(b)
                    start = max(0, size - n)
                else:
                    start = int(a)
                    if b != '':
                        end = min(int(b), size - 1)
                if start >= size or end < start:
                    self.send_response(416)
                    self.send_header('Content-Range', 'bytes */%d' % size)
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                    return
                partial = True
        length = end - start + 1
        self.send_response(206 if partial else 200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(length))
        if partial:
            self.send_header('Content-Range', 'bytes %d-%d/%d' % (start, end, size))
        self.send_headers_common()
        self.end_headers()
        if head_only:
            return
        try:
            with open(full, 'rb') as f:
                f.seek(start)
                remain = length
                while remain > 0:
                    buf = f.read(min(CHUNK, remain))
                    if not buf:
                        break
                    self.wfile.write(buf)
                    remain -= len(buf)
        except (BrokenPipeError, ConnectionResetError):
            pass


def pick_port(base, tries=30):
    for p in range(base, base + tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(('127.0.0.1', p))
                return p
            except OSError:
                continue
    raise SystemExit('no free port near %d' % base)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8765)
    ap.add_argument('--no-open', action='store_true')
    ap.add_argument('--path', default='renders/index.html')
    args = ap.parse_args()
    port = pick_port(args.port)
    srv = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    srv.daemon_threads = True

    def _quiet(self, request, client_address):  # 浏览器断开连接时不要刷一屏 traceback
        pass
    srv.handle_error = _quiet.__get__(srv, ThreadingHTTPServer)
    url = 'http://127.0.0.1:%d/%s' % (port, args.path.lstrip('/'))
    print('有声读物本地服务已启动：%s' % url)
    print('（支持进度条拖动；按 Ctrl+C 或关闭本终端窗口即可停止）')
    sys.stdout.flush()
    if not args.no_open:
        try:
            subprocess.Popen(['open', url])
        except Exception:
            pass
    try:
        while True:
            srv.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        print('\n已停止')
    finally:
        srv.server_close()


if __name__ == '__main__':
    main()
