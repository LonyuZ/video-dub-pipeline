from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "work"
OUT = ROOT / "out"
VENV_BIN = ROOT / ".venv" / "bin"
import os
import shutil
import sys


def _pick_ffmpeg():
    if os.environ.get("FFMPEG"):
        return os.environ["FFMPEG"]
    if sys.platform == "darwin":
        return "/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg"
    return shutil.which("ffmpeg") or "/usr/bin/ffmpeg"


FFMPEG = _pick_ffmpeg()
FFPROBE = os.environ.get("FFPROBE") or (FFMPEG[:-6] + "ffprobe" if FFMPEG.endswith("ffmpeg") else shutil.which("ffprobe") or "/usr/bin/ffprobe")
ARGOS_DIR = Path.home() / ".local/share/argos-translate/packages"
ZH_FONT = os.environ.get("ZH_FONT") or ("PingFang SC" if sys.platform == "darwin" else "Noto Sans CJK SC")
EN_FONT = os.environ.get("EN_FONT", "Arial")
if os.environ.get("VIDEO_ENCODER", "auto") == "auto":
    VIDEO_ENCODER = "h264_videotoolbox" if sys.platform == "darwin" else "libx264"
else:
    VIDEO_ENCODER = os.environ["VIDEO_ENCODER"]
if VIDEO_ENCODER == "h264_videotoolbox":
    VIDEO_ARGS = ["-c:v", "h264_videotoolbox", "-b:v", "2800k", "-maxrate", "5000k", "-bufsize", "10000k"]
else:
    VIDEO_ARGS = ["-c:v", VIDEO_ENCODER, "-preset", "veryfast", "-crf", "20", "-maxrate", "5000k", "-bufsize", "10000k"]

SHEET_ID = "1MwFxmFK7xhuAtkOgCCouNAYZc6nRzLj6GEK72OSbNtw"
SHEET_CSV = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv"

WHISPER_REPO = "mlx-community/whisper-large-v3-turbo"
VOICE = os.environ.get("TTS_VOICE", "zh-CN-YunxiNeural")
RATE = "+34%"
SR = 24000

BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

LANG_BY_PLATFORM = [
    ("西班牙", "es"),
    ("葡萄牙", "pt"),
    ("日本", "ja"),
    ("印度", "hi"),
    ("Bilibili", "zh"),
    ("bilibili", "zh"),
    ("德国", "de"),
]


def lang_hint(platform: str) -> str:
    for key, code in LANG_BY_PLATFORM:
        if key in platform:
            if code == "de" and "英语" in platform:
                return "en"
            return code
    return "en"


def load_jobs():
    import json

    return json.loads((WORK / "jobs.json").read_text(encoding="utf-8"))


def ffprobe_duration(path) -> float:
    import subprocess

    r = subprocess.run(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True,
        text=True,
    )
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def safe_name(s: str) -> str:
    import re

    s = re.sub(r"[^\w\s\u4e00-\u9fff-]", "", s, flags=re.UNICODE)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:80] or "video"
