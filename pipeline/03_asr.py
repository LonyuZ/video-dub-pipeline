import json
import os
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
        segs.append({"i": len(segs), "start": round(float(s["start"]), 3), "end": round(float(s["end"]), 3), "text": text, "words": words})
    data = {"language": res.get("language"), "duration": ffprobe_duration(d / "source.mp4"), "segments": segs}
    out.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(f"[ok] asr {len(segs)} segs lang={data['language']} in {time.time()-t0:.1f}s")
    return data


if __name__ == "__main__":
    from common import load_jobs

    idx = int(sys.argv[1])
    job = next(j for j in load_jobs() if j["idx"] == idx)
    transcribe(job)
