#!/usr/bin/env bash
# 用法：DEEPSEEK_API_KEY=sk-xxx bash run_muse.sh --all
#       DEEPSEEK_API_KEY=sk-xxx bash run_muse.sh --idx 1 3 9
set -euo pipefail
cd "$(dirname "$0")"

if [ "$(uname -s)" = "Darwin" ]; then
  export FFMPEG="${FFMPEG:-/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg}"
  export FFPROBE="${FFPROBE:-/opt/homebrew/opt/ffmpeg-full/bin/ffprobe}"
  export ZH_FONT="${ZH_FONT:-PingFang SC}"
  export EN_FONT="${EN_FONT:-Arial}"
  export VIDEO_ENCODER="${VIDEO_ENCODER:-h264_videotoolbox}"
  export ASR_BACKEND="${ASR_BACKEND:-mlx}"
else
  export FFMPEG="${FFMPEG:-$(command -v ffmpeg)}"
  export FFPROBE="${FFPROBE:-$(command -v ffprobe)}"
  export ZH_FONT="${ZH_FONT:-Noto Sans CJK SC}"
  export EN_FONT="${EN_FONT:-DejaVu Sans}"
  export VIDEO_ENCODER="${VIDEO_ENCODER:-libx264}"
  export ASR_BACKEND="${ASR_BACKEND:-faster}"
fi
export ASR_MODEL="${ASR_MODEL:-large-v3-turbo}"
export ASR_DEVICE="${ASR_DEVICE:-auto}"
export ASR_COMPUTE="${ASR_COMPUTE:-int8}"
export ASR_THREADS="${ASR_THREADS:-8}"
export TTS_VOICE="${TTS_VOICE:-zh-CN-YunxiNeural}"
export TRANS_BACKEND="${TRANS_BACKEND:-api}"
export TRANS_API_BASE="${TRANS_API_BASE:-https://api.deepseek.com/v1}"
export TRANS_API_MODEL="${TRANS_API_MODEL:-deepseek-chat}"

if [ "$TRANS_BACKEND" = "api" ] && [ -z "${TRANS_API_KEY:-${DEEPSEEK_API_KEY:-}}" ]; then
  echo "缺少翻译 API key：export DEEPSEEK_API_KEY=sk-xxx 或 TRANS_API_KEY=..." >&2
  exit 2
fi

mkdir -p out work
./.venv/bin/python pipeline/run.py "$@" 2>&1 | tee -a work/run_muse.log
