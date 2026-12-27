#!/bin/zsh
# 双击打开有声读物的本地目录页（视频都在本机 renders/ 里，不上传）
# 通过 tools/audiobook_server.py 起一个只监听 127.0.0.1 的分段（Range）服务再打开页面，
# 这样播放器进度条可以自由拖动；关闭本终端窗口即停止服务。
cd "$(dirname "$0")" || exit 1
if [ ! -f "renders/index.html" ]; then
  python3 tools/build_audiobook_index.py || exit 1
fi
exec python3 tools/audiobook_server.py --port 8765 --path renders/index.html
