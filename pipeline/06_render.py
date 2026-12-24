import json
import subprocess
import sys
import time

from common import WORK, OUT, FFMPEG, FFPROBE, safe_name, ffprobe_duration, ZH_FONT, EN_FONT, VIDEO_ARGS

ASS_HEAD_T = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ZH,{zhfont},60,&H00FFFFFF,&H000000FF,&H00000000,&H99000000,-1,0,0,0,100,100,0,0,1,3.6,1.2,2,80,80,104,1
Style: EN,{enfont},38,&H00F2F2F2,&H000000FF,&H00000000,&H99000000,0,0,0,0,100,100,0,0,1,2.6,1.0,2,80,80,52,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


ASS_HEAD = ASS_HEAD_T.replace("{zhfont}", ZH_FONT).replace("{enfont}", EN_FONT)


def probe_wh(path):
    r = subprocess.run(
        [FFPROBE, "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True,
    )
    try:
        w, h = r.stdout.strip().splitlines()[0].split(",")[:2]
        return int(w), int(h)
    except Exception:
        return 1920, 1080


def ass_head(portrait):
    """竖屏源(480x854 等)单独一套字号/边距，避免字幕被横向裁掉。"""
    if not portrait:
        return ASS_HEAD, ""
    head = (ASS_HEAD_T.replace("PlayResX: 1920", "PlayResX: 1080").replace("PlayResY: 1080", "PlayResY: 1920")
            .replace("Style: ZH,{zhfont},60,", "Style: ZH,{zhfont},72,")
            .replace("Style: EN,{enfont},38,", "Style: EN,{enfont},46,")
            .replace(",2,80,80,104,1", ",2,60,60,620,1")
            .replace(",2,80,80,52,1", ",2,60,60,556,1"))
    return head.replace("{zhfont}", ZH_FONT).replace("{enfont}", EN_FONT), "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920"


def ass_time(t):
    cs = int(round(max(0.0, t) * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def srt_time(t):
    ms = int(round(max(0.0, t) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def esc(s):
    return s.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ").strip()


def main(job):
    d = WORK / job["id"]
    zh = json.loads((d / "zh.json").read_text(encoding="utf-8"))
    segs = zh["segments"]
    timing = {}
    tp = d / "timing.json"
    if tp.exists():
        timing = {t["i"]: t for t in json.loads(tp.read_text(encoding="utf-8"))}

    ass_lines = []
    srt_bi, srt_zh, srt_en = [], [], []
    for n, s in enumerate(segs, 1):
        t = timing.get(s["i"])
        a = t["t0"] if t else s["start"]
        b = max((t["t1"] if t else s["end"]), a + 0.25)
        z, e = esc(s["zh"]), esc(s["en"])
        ass_lines.append(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},ZH,,0,0,0,,{z}")
        ass_lines.append(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},EN,,0,0,0,,{e}")
        srt_bi.append(f"{n}\n{srt_time(a)} --> {srt_time(b)}\n{z}\n{e}\n")
        srt_zh.append(f"{n}\n{srt_time(a)} --> {srt_time(b)}\n{z}\n")
        srt_en.append(f"{n}\n{srt_time(a)} --> {srt_time(b)}\n{e}\n")
    w, h = probe_wh(d / "source.mp4")
    head, vprep = ass_head(h > w)
    (d / "subs.ass").write_text(head + "\n".join(ass_lines) + "\n", encoding="utf-8")
    (d / "subs_zh_en.srt").write_text("\n".join(srt_bi), encoding="utf-8")
    (d / "subs_zh.srt").write_text("\n".join(srt_zh), encoding="utf-8")
    (d / "subs_en.srt").write_text("\n".join(srt_en), encoding="utf-8")

    OUT.mkdir(exist_ok=True)
    final = OUT / f"{job['idx']:02d}_{safe_name(job['title'])}.mp4"
    t0 = time.time()
    vf = (vprep + "," if vprep else "") + "ass=subs.ass"
    if zh["language"] == "zh":
        cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-i", "source.mp4",
               "-vf", vf, *VIDEO_ARGS,
               "-c:a", "copy", "-movflags", "+faststart", str(final)]
    else:
        cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-i", "source.mp4", "-i", "dub.wav",
               "-filter_complex", f"[0:v]{vf}[v]", "-map", "[v]", "-map", "1:a:0",
               *VIDEO_ARGS,
               "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2", "-shortest", "-movflags", "+faststart", str(final)]
    r = subprocess.run(cmd, cwd=str(d))
    if r.returncode != 0:
        raise SystemExit(f"ffmpeg render failed rc={r.returncode}")
    print(f"[ok] rendered {final.name}  {final.stat().st_size/1e6:.1f}MB  dur={ffprobe_duration(final):.1f}s  in {time.time()-t0:.0f}s")


if __name__ == "__main__":
    from common import load_jobs

    idx = int(sys.argv[1])
    job = next(j for j in load_jobs() if j["idx"] == idx)
    main(job)
