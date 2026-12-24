#!/usr/bin/env bash
# Muse 云电脑初始化：Debian/Ubuntu 系
set -euo pipefail
cd "$(dirname "$0")"

if command -v apt-get >/dev/null 2>&1; then
  sudo apt-get update -qq
  sudo apt-get install -y -qq ffmpeg python3-venv python3-pip fonts-noto-cjk fontconfig curl
  sudo fc-cache -f >/dev/null 2>&1 || true
fi

python3 -m venv .venv
./.venv/bin/pip install -q -U pip
./.venv/bin/pip install -q -U yt-dlp edge-tts faster-whisper numpy

echo "--- ffmpeg"
which ffmpeg && ffmpeg -hide_banner -filters 2>/dev/null | grep -E " ass | subtitles | atempo " | head -5
echo "--- python"
./.venv/bin/python -c "import faster_whisper, edge_tts, numpy; print('deps ok')"
echo "--- fonts"
fc-list :lang=zh | head -3
