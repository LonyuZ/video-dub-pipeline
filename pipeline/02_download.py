import subprocess
import sys
import time

from common import WORK, VENV_BIN, FFMPEG, BROWSER_UA, ffprobe_duration

YT_FMT = "bv*[height<=1080][vcodec^=avc1][ext=mp4]+ba[ext=m4a]/bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080]"
BILI_FMT = "bv*[height<=1080]+ba/b[height<=1080]"


def download(job):
    d = WORK / job["id"]
    d.mkdir(parents=True, exist_ok=True)
    out = d / "source.mp4"
    if out.exists() and ffprobe_duration(out) > 1:
        print(f"[skip] source.mp4 exists ({ffprobe_duration(out):.1f}s)")
        return out
    url = job["url"]
    cmd = [
        str(VENV_BIN / "yt-dlp"),
        "--no-warnings",
        "--no-playlist",
        "--retries", "10",
        "--fragment-retries", "10",
        "--concurrent-fragments", "4",
        "--http-chunk-size", "10485760",
        "--merge-output-format", "mp4",
        "--ffmpeg-location", FFMPEG,
        "--write-info-json",
        "-o", str(d / "source.%(ext)s"),
    ]
    if "bilibili" in url:
        cmd += ["--user-agent", BROWSER_UA, "--referer", "https://www.bilibili.com/", "-f", BILI_FMT]
    else:
        cmd += ["-f", YT_FMT]
    cmd.append(url)
    t0 = time.time()
    r = subprocess.run(cmd)
    if r.returncode != 0:
        raise SystemExit(f"yt-dlp failed rc={r.returncode}")
    for f in d.glob("source.*"):
        if f.suffix == ".mp4":
            f.rename(out)
    print(f"[ok] downloaded {out.name} {out.stat().st_size/1e6:.1f}MB in {time.time()-t0:.0f}s dur={ffprobe_duration(out):.1f}s")
    return out


if __name__ == "__main__":
    from common import load_jobs

    idx = int(sys.argv[1])
    job = next(j for j in load_jobs() if j["idx"] == idx)
    download(job)
