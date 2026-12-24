import asyncio
import json
import subprocess
import sys
import time
import wave

import numpy as np

from common import WORK, FFMPEG, VOICE, RATE, SR

MAX_TEMPO = 1.38
GAP = 0.04
CONCURRENCY = 5


async def tts_one(text, out_path, sem):
    import edge_tts

    part = out_path.with_suffix(".part")
    async with sem:
        for attempt in range(4):
            try:
                comm = edge_tts.Communicate(text, VOICE, rate=RATE)
                await comm.save(str(part))
                if part.exists() and part.stat().st_size > 800:
                    part.replace(out_path)
                    return True
            except Exception as e:
                print(f"  tts retry {attempt} {out_path.name}: {e!r}", flush=True)
            await asyncio.sleep(1.2 * (attempt + 1))
    return False


def decode(path):
    r = subprocess.run(
        [FFMPEG, "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"],
        capture_output=True,
        check=True,
    )
    return np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def trim(x, thr=0.006, pad=int(0.03 * SR)):
    idx = np.where(np.abs(x) > thr)[0]
    if len(idx) == 0:
        return x
    return x[max(0, idx[0] - pad) : min(len(x), idx[-1] + pad)]


def atempo(x, factor):
    r = subprocess.run(
        [FFMPEG, "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "pipe:0",
         "-filter:a", f"atempo={factor:.4f}", "-f", "f32le", "-ar", str(SR), "-ac", "1", "pipe:1"],
        input=np.ascontiguousarray(x, dtype=np.float32).tobytes(),
        capture_output=True,
        check=True,
    )
    return np.frombuffer(r.stdout, dtype=np.float32).copy()


async def synth_all(segs, tts_dir):
    sem = asyncio.Semaphore(CONCURRENCY)
    todo = []
    for s in segs:
        p = tts_dir / f"seg_{s['i']:03d}.mp3"
        if p.exists() and p.stat().st_size > 800:
            continue
        todo.append((s, p))
    if todo:
        t0 = time.time()
        results = await asyncio.gather(*[tts_one(s["zh"], p, sem) for s, p in todo])
        bad = [p.name for (s, p), ok in zip(todo, results) if not ok]
        print(f"  tts synthesized {len(todo)} clips in {time.time()-t0:.1f}s, failed={bad}", flush=True)
        if bad:
            raise SystemExit(f"tts failed: {bad}")
    else:
        print("  tts all cached", flush=True)


def main(job):
    d = WORK / job["id"]
    zh = json.loads((d / "zh.json").read_text(encoding="utf-8"))
    segs = zh["segments"]
    if zh["language"] == "zh":
        timing = [{"i": s["i"], "t0": s["start"], "t1": s["end"], "tempo": 1.0, "late": 0.0} for s in segs]
        (d / "timing.json").write_text(json.dumps(timing, ensure_ascii=False, indent=1), encoding="utf-8")
        print("[skip] zh source: keep original audio")
        return
    tts_dir = d / "tts"
    tts_dir.mkdir(exist_ok=True)
    asyncio.run(synth_all(segs, tts_dir))

    total = max(s["end"] for s in segs) + 2.0
    buf = np.zeros(int(total * SR) + SR, dtype=np.float32)
    cursor = 0.0
    timing = []
    tempos = []
    late_n = 0
    for n, s in enumerate(segs):
        x = trim(decode(tts_dir / f"seg_{s['i']:03d}.mp3"))
        dur = len(x) / SR
        nxt = segs[n + 1]["start"] if n + 1 < len(segs) else s["end"] + 2.0
        avail = max(min(nxt - 0.06, s["end"] + 1.0) - s["start"], 0.3)
        tempo = 1.0
        if dur > avail:
            tempo = min(dur / avail, MAX_TEMPO)
            x = atempo(x, tempo)
            dur = len(x) / SR
        t0 = max(s["start"], cursor)
        if t0 > s["end"]:
            late_n += 1
        t0 = round(t0, 3)
        t1 = t0 + dur
        # 8ms fades
        f = int(0.008 * SR)
        x[:f] *= np.linspace(0, 1, f, dtype=np.float32)
        x[-f:] *= np.linspace(1, 0, f, dtype=np.float32)
        a = int(t0 * SR)
        buf[a : a + len(x)] += x
        cursor = t1 + GAP
        timing.append({"i": s["i"], "t0": t0, "t1": round(t1, 3), "slot_start": s["start"], "slot_end": s["end"], "tempo": round(tempo, 3), "late": round(max(0.0, t0 - s["start"]), 3)})
        tempos.append(tempo)

    peak = float(np.max(np.abs(buf))) or 1.0
    if peak > 0.97:
        buf *= 0.97 / peak
    pcm = (buf * 32767).astype(np.int16)
    with wave.open(str(d / "dub.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    (d / "timing.json").write_text(json.dumps(timing, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[ok] dub.wav {len(pcm)/SR:.1f}s  clips={len(segs)}  tempo>1: {sum(t>1.001 for t in tempos)}  max_tempo={max(tempos):.2f}  late_segs={late_n}  drift={cursor-max(s['end'] for s in segs):.2f}s")


if __name__ == "__main__":
    from common import load_jobs

    idx = int(sys.argv[1])
    job = next(j for j in load_jobs() if j["idx"] == idx)
    main(job)
