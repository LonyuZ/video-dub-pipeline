import json
import os
import re
import sys
import time

from common import WORK, WHISPER_REPO, ffprobe_duration



def decode_16k(path):
    """ffmpeg 解码为 16k 单声道 float32，绕开 faster-whisper 自带 PyAV 解码在新版 av 上的兼容问题。"""
    import subprocess

    import numpy as np

    from common import FFMPEG

    r = subprocess.run(
        [FFMPEG, "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
        capture_output=True,
        check=True,
    )
    return np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def _loop_start(ws):
    """返回首个连续重复 n-gram（重复>=3次）的起点下标；无重复返回 -1。"""
    toks = [w.lower().strip(".,!?;:") for w in ws]
    n_all = len(toks)
    for n in range(1, 6):
        i = 0
        while i + 3 * n <= n_all:
            g = toks[i:i + n]
            if g and all(g):
                c = 1
                while toks[i + c * n:i + (c + 1) * n] == g:
                    c += 1
                if c >= 3:
                    return i, c, n, n_all
            i += 1
    return -1, 0, 0, n_all


def _junk(ws):
    for w in ws:
        t = w["w"].strip()
        if len(t) >= 12 and len(set(t.lower())) <= 3:
            return True
    return False


def clean_words(words):
    """去掉 Whisper 静音段幻觉：单字符刷屏、连续重复 n-gram 循环。返回 (保留的词, 是否整段丢弃)。"""
    if not words:
        return words, False
    if _junk(words):
        return [], True
    ws = [w["w"] for w in words]
    i, c, n, total = _loop_start(ws)
    if i < 0:
        return words, False
    # 真人口语也会连说两三次(many, many, many / up, up, up)，只有长循环或占比过半才算幻觉
    if c < 4 and (c * n) / max(total, 1) < 0.5:
        return words, False
    if i <= total * 0.4:
        return [], True
    return words[:i], False


def dedupe_segments(segs):
    """跨段幻觉：连续>=3段内容相同/近似（Whisper 在静音或音乐段循环同一句）整串删掉。"""
    def norm(t):
        return " ".join(re.sub(r"[^a-z0-9 ]", " ", t.lower()).split())

    out, i, dropped = [], 0, 0
    while i < len(segs):
        base = norm(segs[i]["text"])
        j = i + 1
        if len(base) >= 12:
            while j < len(segs) and norm(segs[j]["text"]) == base:
                j += 1
        run = j - i
        if run >= 3:
            dropped += run
            print(f"[drop-repeat-run] {segs[i]['start']:.1f}-{segs[j-1]['end']:.1f}s x{run}: {segs[i]['text'][:60]}", flush=True)
            i = j
            continue
        out.append(segs[i])
        i += 1
    for k, sg in enumerate(out):
        sg["i"] = k
    return out, dropped


def transcribe(job):
    d = WORK / job["id"]
    out = d / "asr.json"
    if out.exists():
        data = json.loads(out.read_text(encoding="utf-8"))
        if data["segments"] and "words" in data["segments"][0]:
            print(f"[skip] asr.json exists ({len(data['segments'])} segs, lang={data['language']})")
            return data
    backend = os.environ.get("ASR_BACKEND") or ("mlx" if sys.platform == "darwin" else "faster")
    lang = job.get("lang") or None
    prompt = "以下是普通话的句子，请用简体中文转写。" if lang == "zh" else None
    t0 = time.time()
    if backend == "mlx":
        import mlx_whisper

        kwargs = dict(path_or_hf_repo=WHISPER_REPO, word_timestamps=True, language=lang, verbose=False)
        if prompt:
            kwargs["initial_prompt"] = prompt
        res = mlx_whisper.transcribe(str(d / "source.mp4"), **kwargs)
    else:
        from faster_whisper import WhisperModel

        size = os.environ.get("ASR_MODEL", "large-v3-turbo")
        fm = WhisperModel(size, device=os.environ.get("ASR_DEVICE", "auto"), compute_type=os.environ.get("ASR_COMPUTE", "int8"), cpu_threads=int(os.environ.get("ASR_THREADS", "8")))
        audio = decode_16k(d / "source.mp4")
        seg_iter, info = fm.transcribe(audio, language=lang, word_timestamps=True, initial_prompt=prompt, vad_filter=True, beam_size=5)
        res = {"language": info.language, "segments": []}
        for sg in seg_iter:
            res["segments"].append({"start": sg.start, "end": sg.end, "text": sg.text,
                                    "words": [{"word": w.word, "start": w.start, "end": w.end} for w in (sg.words or [])]})
    segs = []
    for s in res["segments"]:
        text = (s.get("text") or "").strip()
        if not text:
            continue
        words = [
            {"w": w["word"], "s": round(float(w["start"]), 3), "e": round(float(w["end"]), 3)}
            for w in (s.get("words") or [])
        ]
        kept, drop = clean_words(words)
        if drop:
            print(f"[drop-hallucination] {float(s['start']):.1f}s: {text[:70]}", flush=True)
            continue
        if len(kept) < len(words):
            words = kept
            text = "".join(w["w"] for w in words).strip()
            print(f"[trim-hallucination] {float(s['start']):.1f}s -> {text[:70]}", flush=True)
        if not text:
            continue
        end = words[-1]["e"] if words else round(float(s["end"]), 3)
        segs.append({"i": len(segs), "start": round(float(s["start"]), 3), "end": round(end, 3), "text": text, "words": words})
    segs, n_drop = dedupe_segments(segs)
    if n_drop:
        print(f"[ok] dropped {n_drop} repeated segs", flush=True)
    data = {"language": res.get("language"), "duration": ffprobe_duration(d / "source.mp4"), "segments": segs}
    out.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(f"[ok] asr {len(segs)} segs lang={data['language']} in {time.time()-t0:.1f}s")
    return data


if __name__ == "__main__":
    from common import load_jobs

    idx = int(sys.argv[1])
    job = next(j for j in load_jobs() if j["idx"] == idx)
    transcribe(job)
