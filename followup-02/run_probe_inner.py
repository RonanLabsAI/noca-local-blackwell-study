#!/usr/bin/env python3
"""Run the 12 probe items through the unmodified parent harness (run_study.run_single_task), 4 workers. No power sampling."""
import argparse, concurrent.futures, json, sys, threading
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
STUDY = Path("/home/stephen/projects/RonanLabs/workspace/research/2026-12-18-noca-local-study")
sys.path.insert(0, str(STUDY / "scripts"))
import run_study as RS  # noqa: E402
import pixel_probe_12 as P  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--url", required=True); a = ap.parse_args()
out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
run_dir = STUDY / "runs" / ("noca02-" + out.name)
if run_dir.exists(): sys.exit(f"{run_dir} exists: refusing to append")
run_dir.mkdir(parents=True)
cfg = {"default_model": "leash-router", "default_url": a.url, "default_key": "", "planner_model": "leash-router", "planner_url": a.url, "planner_key": "",
       "schema_compatibility": "tagged_unions", "task_timeout_s": 180, "max_model_requests": 24, "context_window": 32768, "max_output_tokens": 3072, "state_ttl_ms": 30000}
tasks = P.get_probe_tasks(); lock = threading.Lock(); slots = list(range(4)); sem = threading.Semaphore(4); res = []

def go(t):
    sem.acquire()
    with lock: w = slots.pop(0)
    try:
        r = RS.run_single_task(t, "osworld", w, run_dir, cfg, False, 19400)
        with lock:
            res.append(r); open(out / "results.jsonl", "a").write(json.dumps(r) + "\n")
            print(t.id, "PASS" if r["passed"] else "FAIL", r["grade"].get("detail", "")[:60], flush=True)
    finally:
        with lock: slots.append(w)
        sem.release()

with concurrent.futures.ThreadPoolExecutor(4) as ex: list(ex.map(go, tasks))
print("passed", sum(1 for r in res if r["passed"]), "of", len(res))
