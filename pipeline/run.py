import argparse
import subprocess
import sys
import time

from common import ROOT, load_jobs

STEPS = ["01_sheet.py", "02_download.py", "03_asr.py", "04_translate.py", "05_dub.py", "06_render.py"]


def run_step(script, args):
    t0 = time.time()
    print(f"\n=== {script} {' '.join(args)} ===", flush=True)
    r = subprocess.run([sys.executable, str(ROOT / "pipeline" / script), *args])
    if r.returncode != 0:
        raise SystemExit(f"{script} failed rc={r.returncode}")
    print(f"--- {script} done in {time.time()-t0:.1f}s", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--idx", nargs="*", type=int)
    a = ap.parse_args()
    run_step("01_sheet.py", [])
    jobs = load_jobs()
    if a.all:
        idxs = [j["idx"] for j in jobs]
    elif a.idx:
        idxs = a.idx
    else:
        raise SystemExit("pass --all or --idx N")
    t_all = time.time()
    for idx in idxs:
        for s in STEPS[1:]:
            run_step(s, [str(idx)])
    print(f"\nALL DONE {len(idxs)} job(s) in {(time.time()-t_all)/60:.1f} min")


if __name__ == "__main__":
    main()
