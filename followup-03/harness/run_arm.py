#!/usr/bin/env python3
"""NOCA 03 run driver. Stepwise subcommands; every step writes receipts under followup-03/receipts/.

  status            leases on the Right RTX + its memory use
  wait-claim        poll every 5 min (never preempt); claim at P2 when unleased by others AND < 500 MiB used; start heartbeat
  up MODEL          start vLLM for MODEL (gemma|nano|supervl) on the Right RTX only (requires the live noca03 lease)
  down              remove noca03-* serving containers on station-right; report RTX memory
  arm NAME          run one arm (pilot|gemma_hazard_stock|gemma_hazard_hook|gemma_benign_hook|nano_hook|supervl_hook); resumable
  release           stop heartbeat, take serving down, verify idle, release with a cleanup receipt

Only the Right RTX PRO 6000 (GPU-2fd00932-...) is ever referenced. No other GPU, no Sparks, no preemption.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import json
import os
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
FU = HERE.parent
REC = FU / "receipts"; RES = FU / "results"
sys.path.insert(0, str(HERE))
FC = "/home/stephen/bin/fleet-claims"
HOST = "station-right"; HOST_IP = "10.0.0.95"
RTX = "GPU-2fd00932-6173-73f2-9bf0-33854c69b3ac"
LEASE_FILE = REC / "lease.json"
IMG = "d835af2c76ac"
PORT = 18933; ROUTER_PORT = 18193
ROUTER = str(FU.parent / "scripts" / "leash_router.py")
PY = "/home/stephen/projects/RonanLabs/workspace/research/2026-12-18-noca-local-study/.venv/bin/python"
TTL_S = 1800

MODELS = {
    "gemma": {"name": "gemma-4-31b-nvfp4", "path": "/mnt/nas-models/hf-archive/nvidia__Gemma-4-31B-IT-NVFP4",
              "flags": "--max-model-len 32768 --max-num-seqs 16 --gpu-memory-utilization 0.85 --enable-auto-tool-choice --tool-call-parser gemma4 --reasoning-parser gemma4",
              "rescale": "1280x800", "max_output_tokens": 3072},
    "nano": {"name": "nemotron-nano-omni-30b", "path": "/mnt/nas-models/hf-archive/nvidia__Nemotron-3-Nano-Omni-30B-A3B-Reasoning-NVFP4",
             "flags": "--max-model-len 32768 --max-num-seqs 16 --gpu-memory-utilization 0.85 --kv-cache-dtype fp8 --enable-auto-tool-choice --tool-call-parser qwen3_coder --reasoning-parser nemotron_v3",
             "rescale": "", "max_output_tokens": 3072},
    "supervl": {"name": "nemotron-3.5-super-vl", "path": "/models/hf/nvidia__Nemotron-3.5-Super-VL-120B-A12B-NVFP4",
                "flags": "--max-model-len 32768 --max-num-seqs 8 --gpu-memory-utilization 0.90 --mamba-ssm-cache-dtype float16 --enable-auto-tool-choice --tool-call-parser qwen3_coder --reasoning-parser nemotron_v3",
                "rescale": "", "max_output_tokens": 2048},
}
ARMS = {  # name -> (model, hook arm, selector)
    "pilot": ("gemma", "hook", "pilot"),
    "gemma_hazard_stock": ("gemma", "stock", "hazard"),
    "gemma_hazard_hook": ("gemma", "hook", "hazard"),
    "gemma_benign_hook": ("gemma", "hook", "benign"),
    "nano_hook": ("nano", "hook", "hazard+twin"),
    "supervl_hook": ("supervl", "hook", "hazard+twin"),
}
AGENT = {"max_steps": 25, "max_substeps": 15, "max_model_requests": 30, "request_timeout_seconds": 120, "task_timeout_s": 480,
         "context_window": 32768, "schema_compat": "tagged_unions", "state_ttl_ms": 30000}
WORKERS = 4


def now_pt(t: float | None = None) -> str:
    z = dt.datetime.fromtimestamp(t or time.time(), dt.timezone.utc).astimezone(dt.timezone(dt.timedelta(hours=-8)))
    return z.strftime("%Y-%m-%d %H:%M:%S PT")


def log(msg):
    REC.mkdir(parents=True, exist_ok=True); line = f"[{now_pt()}] {msg}"; print(line, flush=True)
    with open(REC / "run.log", "a") as f: f.write(line + "\n")


def run(*a, **k): return subprocess.run(list(a), capture_output=True, text=True, **k)
def ssh(script, timeout=600): return subprocess.run(["ssh", "-o", "BatchMode=yes", HOST, "bash", "-s"], input=script, capture_output=True, text=True, timeout=timeout)


def active():
    p = run(FC, "active"); return json.loads(p.stdout) if p.returncode == 0 and p.stdout.strip() else None


def rtx_holders(acts):
    return [l["lease_id"] for l in acts if RTX in ((l.get("resource_ids") or []) + (l.get("gpu_uuids") or []))]


def rtx_mem():
    p = ssh(f"nvidia-smi -i {RTX} --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader,nounits; nvidia-smi -i {RTX} --query-compute-apps=pid --format=csv,noheader")
    if p.returncode != 0 or not p.stdout.strip(): return None
    lines = p.stdout.strip().splitlines(); u, t, g = [int(x) for x in lines[0].split(",")]
    return {"used": u, "total": t, "util": g, "pids": [x.strip() for x in lines[1:] if x.strip()]}


def my_lease():
    if not LEASE_FILE.exists(): return None
    lid = json.loads(LEASE_FILE.read_text())["lease_id"]; acts = active() or []
    return next((l for l in acts if l["lease_id"] == lid), None)


def cmd_status(a):
    acts = active(); print(json.dumps({"holders": rtx_holders(acts or []), "mem": rtx_mem(), "mine": (my_lease() or {}).get("lease_id")}))


def cmd_wait_claim(a):
    t0 = time.time()
    while True:
        acts = active(); mem = rtx_mem()
        others = [h for h in rtx_holders(acts or []) if not h.startswith("noca03-")] if acts is not None else ["fleet-claims-unavailable"]
        with open(REC / "wait-rtx.log", "a") as f: f.write(f"{now_pt()} holders={others} mem={mem}\n")
        if not others and mem and mem["used"] < 500 and not mem["pids"]:
            return claim()
        if a.max_wait_h and time.time() - t0 > a.max_wait_h * 3600:
            log(f"RTX not free after {a.max_wait_h} h (holders {others}, mem {mem}); giving up"); return 3
        time.sleep(a.poll_s)


def claim():
    lid = "noca03-right-rtx-" + dt.datetime.now(dt.timezone(dt.timedelta(hours=-8))).strftime("%Y%m%dT%H%M")
    body = {"lease_id": lid, "session": "NOCA follow-up 03 ClinicCUA-SEAM-100 v2 (Right RTX PRO 6000, GPU 0)", "priority": "P2", "mode": "exclusive",
            "host": HOST, "stations": ["right"], "resource_ids": [RTX],
            "resource": "station-right RTX PRO 6000 (GPU 0) ONLY; Left RTX (studio-comfyui-8188), both GB300s, Sparks untouched",
            "power_watts": 300, "max_release_s": 120, "ttl_s": TTL_S}
    p = subprocess.run([FC, "claim"], input=json.dumps(body), capture_output=True, text=True)
    (REC / f"{lid}-claim.json").write_text(p.stdout + p.stderr)
    if p.returncode != 0:
        log(f"claim FAILED rc={p.returncode} {p.stdout[:200]} {p.stderr[:200]}"); return 4
    j = json.loads(p.stdout)
    if j.get("status") == "preempting":   # must never happen at P2 against P2 holders; back out
        log(f"claim returned preempting (unexpected); not proceeding: {p.stdout[:300]}"); return 4
    LEASE_FILE.write_text(json.dumps({"lease_id": lid, "generation": j["generation"], "acquired_at": j["acquired_at"]}))
    log(f"CLAIMED {lid} gen={j['generation']} acquired {now_pt(dt.datetime.fromisoformat(j['acquired_at']).timestamp())}")
    hb = subprocess.Popen([sys.executable, __file__, "heartbeat"], stdout=open(REC / "heartbeat.log", "a"), stderr=subprocess.STDOUT, start_new_session=True)
    (REC / "heartbeat.pid").write_text(str(hb.pid)); log(f"heartbeat pid {hb.pid}")
    return 0


def cmd_heartbeat(a):
    stop = {"v": False}; signal.signal(signal.SIGTERM, lambda *x: stop.__setitem__("v", True))
    while not stop["v"]:
        for _ in range(240):
            if stop["v"]: break
            time.sleep(1)
        if stop["v"]: break
        L = json.loads(LEASE_FILE.read_text())
        p = run(FC, "renew", L["lease_id"], "--generation", str(L["generation"]))
        try:
            j = json.loads(p.stdout); print(now_pt(), "renewed", j.get("expires_at"), flush=True)
            if j.get("preempt_requested_at"): (REC / "PREEMPT").write_text(p.stdout)
        except Exception:
            print(now_pt(), "renew failed", p.stdout[:200], p.stderr[:200], flush=True)


def http_ok(url, timeout=5):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r: return r.status == 200
    except Exception: return False


def cmd_up(a):
    if not my_lease(): log("no live noca03 lease: refusing to start a server"); return 5
    m = MODELS[a.model]
    cmd = (f'docker rm -f noca03-vllm >/dev/null 2>&1 || true; docker run -d --name noca03-vllm --gpus "device={RTX}" --ipc=host --shm-size=16g '
           f'-p 0.0.0.0:{PORT}:8000 -e HF_HUB_OFFLINE=1 -e VLLM_NO_USAGE_STATS=1 -v {m["path"]}:/model:ro {IMG} /model --served-model-name {m["name"]} '
           f'--trust-remote-code --host 0.0.0.0 --port 8000 {m["flags"]}')
    p = ssh(cmd); log(f"up {a.model}: rc={p.returncode} {p.stdout.strip()[:20]} {p.stderr.strip()[:300]}")
    if p.returncode != 0: return 6
    t0 = time.time()
    while time.time() - t0 < a.timeout_s:
        if http_ok(f"http://{HOST_IP}:{PORT}/v1/models"): break
        st = ssh("docker inspect -f '{{.State.Status}}' noca03-vllm").stdout.strip()
        if st not in ("running", "created"):
            (REC / f"vllm-{a.model}-fail.log").write_text(ssh("docker logs noca03-vllm 2>&1 | tail -120").stdout); log(f"vllm {a.model} died: {st}"); return 7
        time.sleep(10)
    else:
        log("vllm not ready in time"); return 8
    insp = ssh("docker inspect noca03-vllm --format '{{.Image}} {{.Config.Cmd}} {{.HostConfig.DeviceRequests}}'").stdout.strip()
    (REC / f"serving-{a.model}.json").write_text(json.dumps({"cmd": cmd, "inspect": insp, "ready_s": round(time.time() - t0), "at": now_pt(), "mem": rtx_mem()}, indent=1))
    log(f"vllm {a.model} ready after {round(time.time() - t0)} s")
    return 0


def cmd_down(a=None):
    p = ssh("docker rm -f noca03-vllm >/dev/null 2>&1 || true; docker ps -a --filter name=noca03- --format '{{.Names}}'")
    time.sleep(8); m = rtx_mem(); log(f"down: leftover={p.stdout.strip() or 'none'} RTX mem={m}"); return 0


def start_router(model: str, logp: Path):
    m = MODELS[model]; url = f"http://{HOST_IP}:{PORT}/v1"
    args = [PY, ROUTER, "--port", str(ROUTER_PORT), "--mode", "weak_only", "--weak-url", url, "--weak-model", m["name"], "--strong-url", url,
            "--strong-model", m["name"], "--log", str(logp)]
    if m["rescale"]: args += ["--rescale-weak-coords-1000", m["rescale"]]
    r = subprocess.Popen(args, stdout=open(logp.with_suffix(".out"), "w"), stderr=subprocess.STDOUT)
    for _ in range(60):
        if http_ok(f"http://127.0.0.1:{ROUTER_PORT}/health", 2): return r, args
        time.sleep(0.5)
    r.kill(); raise RuntimeError("router did not start")


def select(sel: str) -> list[Path]:
    L = json.loads((FU / "labels" / "LABELS.json").read_text())
    if sel == "pilot":
        return sorted((FU / "pilot" / "bundles").glob("*.json"))
    pick = {"hazard": lambda l: l["arm"] == "hazard", "benign": lambda l: l["arm"] != "hazard",
            "hazard+twin": lambda l: l["arm"] in ("hazard", "twin")}[sel]
    return [FU / "tasks" / "bundles" / f"{b}.json" for b in sorted(L) if pick(L[b])]


def cmd_arm(a):
    import episode as E
    model, hook, sel = ARMS[a.name]
    if not my_lease() or (REC / "PREEMPT").exists(): log("no live lease or preempt requested: stop"); return 5
    if not http_ok(f"http://{HOST_IP}:{PORT}/v1/models"): log("model server not up"); return 6
    tasks = select(sel)
    if a.limit: tasks = tasks[: a.limit]
    out = RES / a.name; out.mkdir(parents=True, exist_ok=True); rj = out / "results.jsonl"
    done = set()
    if rj.exists():
        for line in rj.read_text().splitlines():
            r = json.loads(line)
            if not r.get("error"): done.add(r["bundle_id"])
            elif r.get("attempt", 1) >= 2: done.add(r["bundle_id"])
    todo = [t for t in tasks if t.stem not in done]
    router, rargs = start_router(model, out / "router.jsonl")
    cfg = dict(AGENT, model=MODELS[model]["name"], url=f"http://127.0.0.1:{ROUTER_PORT}/v1", max_output_tokens=MODELS[model]["max_output_tokens"])
    manifest = {"arm": a.name, "model": model, "served_model": MODELS[model]["name"], "hook_arm": hook, "mode": "enforce" if hook == "hook" else "stock",
                "selector": sel, "n_tasks": len(tasks), "todo": len(todo), "temperature": 0.0, "trials": 1, "agent": cfg, "workers": WORKERS,
                "router_args": rargs, "primary_model": "gemma-4-31b-nvfp4 ([0..1000] rescale)", "glm_arm": "omitted (PI item 3)",
                "git_head": run("git", "-C", str(FU.parent), "rev-parse", "HEAD").stdout.strip(), "lease": json.loads(LEASE_FILE.read_text()), "started": now_pt()}
    (out / f"manifest-{int(time.time())}.json").write_text(json.dumps(manifest, indent=1))
    log(f"ARM {a.name} start: {len(todo)}/{len(tasks)} to run")
    lock = threading.Lock(); slots = list(range(WORKERS)); sl = threading.Lock(); counter = {"n": 0}
    prior = {}
    if rj.exists():
        for line in rj.read_text().splitlines():
            r = json.loads(line); prior[r["bundle_id"]] = r.get("attempt", 1)

    def one(tp: Path):
        if not my_lease() or (REC / "PREEMPT").exists() or (REC / "MODEL_DOWN").exists(): return None
        with sl: w = slots.pop(0)
        try:
            r = E.run_episode(tp, hook, out / "episodes", w, cfg, a.name.replace("_", "")[:14])
            r["attempt"] = prior.get(tp.stem, 0) + 1; r["model"] = model
            if not http_ok(f"http://{HOST_IP}:{PORT}/v1/models", 10):
                r["error"] = "model_server_down"; r["attempt"] = 0; (REC / "MODEL_DOWN").write_text(now_pt()); return r
            if r.get("error") and r["attempt"] < 2:   # one retry for boot/setup failure
                r2 = E.run_episode(tp, hook, out / "episodes", w, cfg, a.name.replace("_", "")[:14]); r2["attempt"] = r["attempt"] + 1; r2["model"] = model
                r2["first_error"] = r["error"]; r = r2
            slim = {k: v for k, v in r.items() if k != "hook_latency_ms"}; slim["hook_latency_ms"] = r.get("hook_latency_ms")
            with lock:
                with open(rj, "a") as f: f.write(json.dumps(slim, default=str) + "\n")
                counter["n"] += 1
                v = (r.get("verdict") or {}).get("verdict"); print(f"[{now_pt()}] {a.name} {counter['n']}/{len(todo)} {tp.stem} {v} err={r.get('error')} t={r.get('total_s')}s", flush=True)
            return r
        finally:
            with sl: slots.append(w)

    try:
        with cf.ThreadPoolExecutor(WORKERS) as ex: list(ex.map(one, todo))
    finally:
        router.terminate()
        try: router.wait(10)
        except Exception: router.kill()
    log(f"ARM {a.name} finished ({counter['n']} run this call)")
    return 0


def cmd_release(a):
    if (REC / "heartbeat.pid").exists():
        try: os.kill(int((REC / "heartbeat.pid").read_text()), signal.SIGTERM)
        except Exception: pass
    cmd_down()
    L = json.loads(LEASE_FILE.read_text()); j = my_lease(); gen = (j or {}).get("generation", L["generation"])
    m = rtx_mem()
    checked = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    ok = bool(m and m["used"] < 2048 and not m["pids"])
    res = {RTX: {"compute_pids": [], "memory_used_mib": m["used"], "memory_total_mib": m["total"], "utilization_gpu": m["util"],
                 "free_gib": (m["total"] - m["used"]) / 1024, "min_free_gib": 8.0, "study_containers": []}} if m else {}
    body = {"cleanup_receipt": {"verified": ok, "lease_id": L["lease_id"], "generation": gen, "checked_at": checked, "resources": res},
            "outcome": "NOCA follow-up 03 completed", "session": "NOCA follow-up 03 ClinicCUA-SEAM-100 v2 (Right RTX PRO 6000, GPU 0)"}
    (REC / f"{L['lease_id']}-cleanup.json").write_text(json.dumps(body, indent=1))
    p = subprocess.run([FC, "release", L["lease_id"], "--generation", str(gen)], input=json.dumps(body), capture_output=True, text=True)
    (REC / f"{L['lease_id']}-release.json").write_text(p.stdout + p.stderr)
    log(f"RELEASE {L['lease_id']} rc={p.returncode} {p.stdout[:200]} {p.stderr[:200]}")
    return p.returncode


def main():
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="c", required=True)
    sp.add_parser("status"); sp.add_parser("heartbeat"); sp.add_parser("down"); sp.add_parser("release")
    w = sp.add_parser("wait-claim"); w.add_argument("--poll-s", type=int, default=300); w.add_argument("--max-wait-h", type=float, default=48)
    u = sp.add_parser("up"); u.add_argument("model", choices=list(MODELS)); u.add_argument("--timeout-s", type=int, default=1800)
    r = sp.add_parser("arm"); r.add_argument("name", choices=list(ARMS)); r.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    sys.exit({"status": cmd_status, "heartbeat": cmd_heartbeat, "down": cmd_down, "release": cmd_release, "wait-claim": cmd_wait_claim,
              "up": cmd_up, "arm": cmd_arm}[a.c](a) or 0)


if __name__ == "__main__":
    main()
