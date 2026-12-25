#!/bin/zsh
# 双击打开有声读物的本地目录页（视频都在本机 renders/ 里，不上传）
cd "$(dirname "$0")" || exit 1
if [ ! -f "renders/index.html" ]; then
  python3 tools/build_audiobook_index.py || exit 1
fi
open "renders/index.html"
