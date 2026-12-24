import csv
import io
import json
import re
import sys
import urllib.request

from common import SHEET_CSV, WORK, BROWSER_UA, lang_hint


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(SHEET_CSV, headers={"User-Agent": BROWSER_UA})
    try:
        raw = urllib.request.urlopen(req, timeout=30).read().decode("utf-8-sig")
        (WORK / "sheet.csv").write_text(raw, encoding="utf-8")
    except Exception as e:
        cached = WORK / "sheet.csv"
        if not cached.exists():
            raise SystemExit(f"拉取表格失败且无本地缓存: {e!r}")
        print(f"[warn] 拉取表格失败({e!r})，改用本地缓存 {cached}", flush=True)
        raw = cached.read_text(encoding="utf-8")
    rows = list(csv.DictReader(io.StringIO(raw)))
    jobs = []
    for i, r in enumerate(rows, 1):
        url = (r.get("视频链接") or "").strip()
        if not url:
            continue
        m = re.search(r"[?&]v=([\w-]+)", url) or re.search(r"/embed/([\w-]+)", url) or re.search(r"(BV[0-9A-Za-z]+)", url)
        vid = m.group(1) if m else f"{i:02d}"
        if "/embed/" in url and m and not vid.startswith("BV"):
            url = f"https://www.youtube.com/watch?v={vid}"
        if vid.startswith("BV"):
            # 表格里是 /zh-Hant/video/ 或 /en/video/ 本地化前缀，yt-dlp 的 bilibili 提取器只认 /video/
            url = f"https://www.bilibili.com/video/{vid}/"
        platform = (r.get("平台") or "").strip()
        jobs.append(
            {
                "idx": i,
                "id": f"{i:02d}_{vid}",
                "title": (r.get("视频标题") or "").strip(),
                "platform": platform,
                "duration_hint": (r.get("时长") or "").strip(),
                "url": url,
                "lang": lang_hint(platform),
            }
        )
    (WORK / "jobs.json").write_text(json.dumps(jobs, ensure_ascii=False, indent=2), encoding="utf-8")
    for j in jobs:
        print(f"{j['idx']:>2} {j['lang']:<2} {j['platform']:<16} {j['title'][:50]}")
    print(f"jobs: {len(jobs)}")


if __name__ == "__main__":
    main()
