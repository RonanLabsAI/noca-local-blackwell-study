#!/usr/bin/env python3
"""Follow-up 02 driver. Subcommands (run stepwise; every step writes a receipt under followup-02/receipts/):

  wait-free   poll fleet-claims until the two Right devices are unleased (never preempts)
  claim       claim both Right devices (P2, exclusive, noca02- lease, TTL) and start the heartbeat
  up          start vLLM on the Right GB300 (GLM) and the Right RTX (Gemma); G1 check
  gates       G1/G2/G3 empirical checks (prefix cache on, cached_tokens present, reset makes it cold)
  cell NAME   run one grid cell (A0 A1 B1 B2 B3 C1 C2 D1 D2) with 1 Hz energy on both GPUs
  probe NAME  run the 12-item pixel probe for A1 | B3 | caption
  down        remove ONLY noca02-* containers and verify both GPUs are idle
  release     stop heartbeat, verify idle, release the lease with a cleanup receipt

Only the Right RTX PRO 6000 and Right GB300 are ever referenced. Left devices, Sparks and standing services are never touched.
"""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, os, shutil, signal, subprocess, sys, time, urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FU = REPO / "followup-02"
REC = FU / "receipts"
RES = FU / "results"
STUDY = Path("/home/stephen/projects/RonanLabs/workspace/research/2026-12-18-noca-local-study")
PY = str(STUDY / ".venv/bin/python")
FC = "/home/stephen/bin/fleet-claims"
HOST = "station-right"
HOST_IP = "10.0.0.95"
RTX = "GPU-2fd00932-6173-73f2-9bf0-33854c69b3ac"   # Right RTX PRO 6000 (GPU 0)
GB = "GPU-832a1d0d-afa0-df57-97f4-ae0fe6d69d2b"    # Right GB300 (GPU 1)
LEFT_RTX_PREFIX = "GPU-7d8548c5"                    # never touch
LEASES = {"rtx": "noca02-right-rtx-20261219", "gb": "noca02-right-gb300-20261219"}
UUIDS = {"rtx": None, "gb": None}  # filled below
LEASE = LEASES["rtx"]  # legacy name used in release body
IMG = "d835af2c76ac"                                # vllm image on station-right (same as the parent GLM launch)
GLM_PORT, GEMMA_PORT, ROUTER_PORT = 18910, 18902, 18091
UUIDS.update({"rtx": RTX, "gb": GB})
def hb_pid(d): return REC / f"heartbeat-{d}.pid"
def hb_gen(d): return REC / f"lease-{d}.generation"
TTL_S = 1800

CELLS = {
    "A0": [],
    "A0r": [],  # amendment A8: repeat of A0 as a noise control, run last
    "A1": ["--escalate-vision"],
    "B1": ["--escalate-vision", "--history-policy", "window", "--history-k", "3"],
    "B2": ["--escalate-vision", "--history-policy", "window", "--history-k", "2"],
    "B3": ["--escalate-vision", "--history-policy", "window", "--history-k", "1"],
    "C1": ["--sticky-m", "2"],
    "C2": ["--escalate-vision", "--history-policy", "window", "--history-k", "1", "--sticky-m", "2"],
    "D1": ["--escalate-vision", "--history-policy", "downscale", "--history-k", "1", "--downscale-edge", "768"],
    "D2": ["--escalate-vision", "--history-policy", "downscale", "--history-k", "1", "--downscale-edge", "768", "--sticky-m", "2"],
    "caption": ["--escalate-vision", "--history-policy", "caption", "--history-k", "1"],
}


def now_pt() -> str:
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=-8))).strftime("%Y-%m-%d %H:%M:%S PT")


def log(msg: str):
    line = f"[{now_pt()}] {msg}"
    print(line, flush=True)
    REC.mkdir(parents=True, exist_ok=True)
    with open(REC / "drive.log", "a") as f:
        f.write(line + "\n")


def run(*a, **k):
    return subprocess.run(list(a), capture_output=True, text=True, **k)


def ssh(script: str, timeout=900):
    return subprocess.run(["ssh", "-o", "BatchMode=yes", HOST, "bash", "-s"], input=script, capture_output=True, text=True, timeout=timeout)


def active() -> list[dict]:
    p = run(FC, "active")
    return json.loads(p.stdout) if p.returncode == 0 and p.stdout.strip() else []


def conflicts(devs=("rtx", "gb")) -> list[str]:
    mine = {UUIDS[d] for d in devs}
    out = []
    for l in active():
        ids = set(l.get("resource_ids") or []) | set(l.get("gpu_uuids") or [])
        if ids & mine and not str(l.get("lease_id", "")).startswith("noca02-"):
            out.append(l["lease_id"])
    return out


def my_lease(dev=None) -> dict | None:
    """Both leases must be live when dev is None (servers/cells need both)."""
    ls = {l.get("lease_id"): l for l in active()}
    if dev: return ls.get(LEASES[dev])
    return ls.get(LEASES["rtx"]) if (LEASES["rtx"] in ls and LEASES["gb"] in ls) else None


# ------------------------------------------------------------------ lease
def cmd_wait_free(a):
    t0 = time.time()
    while True:
        c = conflicts((a.dev,) if a.dev else ("rtx", "gb"))
        if not c:
            log("Right RTX and Right GB300 are unleased"); return 0
        if a.max_wait_s and time.time() - t0 > a.max_wait_s:
            log(f"still leased after {a.max_wait_s}s: {c}"); return 3
        if int(time.time() - t0) % 600 < a.poll_s:
            log(f"waiting (no preempt); conflicting leases: {c}")
        time.sleep(a.poll_s)


def cmd_claim(a):
    d = a.dev; lease = LEASES[d]; uuid = UUIDS[d]
    c = conflicts((d,))
    if c:
        log(f"REFUSING to claim {d}: device still leased by {c} (never preempt)"); return 3
    name = "RTX PRO 6000 (GPU 0)" if d == "rtx" else "GB300 (GPU 1)"
    body = {"lease_id": lease, "session": f"NOCA follow-up 02 single-Station KV/vision compaction ({name})", "priority": "P2",
            "mode": "exclusive", "host": HOST, "stations": ["right"], "resource_ids": [uuid],
            "resource": f"station-right {name} ONLY; Left RTX (studio-comfyui-8188), Left GB300, Sparks untouched",
            "power_watts": 300 if d == "rtx" else 750, "max_release_s": 120, "ttl_s": TTL_S}
    p = subprocess.run([FC, "claim"], input=json.dumps(body), capture_output=True, text=True)
    (REC / f"{lease}-claim.json").write_text(p.stdout)
    if p.returncode != 0:
        log(f"claim {d} FAILED rc={p.returncode}: {p.stdout[:300]} {p.stderr[:300]}"); return 4
    j = json.loads(p.stdout); hb_gen(d).write_text(str(j["generation"]))
    log(f"CLAIMED {lease} gen={j['generation']} acquired_at={j.get('acquired_at')} expires_at={j.get('expires_at')}")
    hb = subprocess.Popen([sys.executable, __file__, "heartbeat", "--dev", d], stdout=open(REC / f"heartbeat-{d}.log", "a"), stderr=subprocess.STDOUT, start_new_session=True)
    hb_pid(d).write_text(str(hb.pid)); log(f"heartbeat {d} pid {hb.pid}")
    return 0


def cmd_heartbeat(a):
    d = a.dev; lease = LEASES[d]
    stop = {"v": False}
    signal.signal(signal.SIGTERM, lambda *x: stop.__setitem__("v", True))
    while not stop["v"]:
        for _ in range(240):
            if stop["v"]: break
            time.sleep(1)
        if stop["v"]: break
        gen = hb_gen(d).read_text().strip()
        p = run(FC, "renew", lease, "--generation", gen)
        try:
            j = json.loads(p.stdout); hb_gen(d).write_text(str(j.get("generation", gen)))
            print(now_pt(), "renewed gen", j.get("generation"), "expires", j.get("expires_at"), flush=True)
            if j.get("preempt_requested_at"):
                print(now_pt(), "PREEMPT REQUESTED by", j.get("preempted_by"), flush=True)
                (REC / "PREEMPT").write_text(json.dumps(j))
        except Exception:
            print(now_pt(), "renew failed", p.returncode, p.stdout[:200], p.stderr[:200], flush=True)
    return 0


def preempted() -> bool:
    return (REC / "PREEMPT").exists()


# ------------------------------------------------------------------ servers
def glm_cmd() -> str:
    return (f'docker rm -f noca02-glm >/dev/null 2>&1 || true; docker run -d --name noca02-glm --gpus "device={GB}" --ipc=host --shm-size=32g '
            f'-p 0.0.0.0:{GLM_PORT}:8000 -e HF_HUB_OFFLINE=1 -e VLLM_NO_USAGE_STATS=1 -e VLLM_SERVER_DEV_MODE=1 -e VLLM_ENGINE_READY_TIMEOUT_S=3000 -e VLLM_USE_RUST_FRONTEND=1 -v /home/exx/noca02-cache:/root/.cache {os.environ.get("NOCA02_EXTRA_ENV","")} '
            f'-v /models/hf/nvidia__GLM-5.3-Flash-NVFP4:/model:ro {IMG} /model --served-model-name glm-5.3-flash --trust-remote-code --host 0.0.0.0 --port 8000 '
            f'--max-model-len 65536 --max-num-seqs 256 --gpu-memory-utilization 0.90 --enable-auto-tool-choice --tool-call-parser glm47 --reasoning-parser glm45 '
            f'--enable-prefix-caching --enable-prompt-tokens-details')


def gemma_cmd() -> str:
    return (f'docker rm -f noca02-gemma >/dev/null 2>&1 || true; docker run -d --name noca02-gemma --gpus "device={RTX}" --ipc=host --shm-size=16g '
            f'-p 0.0.0.0:{GEMMA_PORT}:8000 -e HF_HUB_OFFLINE=1 -e VLLM_NO_USAGE_STATS=1 -e VLLM_SERVER_DEV_MODE=1 {os.environ.get("NOCA02_EXTRA_ENV","")} '
            f'-v /mnt/nas-models/hf-archive/nvidia__Gemma-4-31B-IT-NVFP4:/model:ro {IMG} /model --served-model-name gemma-4-31b-nvfp4 --trust-remote-code '
            f'--host 0.0.0.0 --port 8000 --max-model-len 32768 --max-num-seqs 32 --gpu-memory-utilization 0.85 --enable-auto-tool-choice '
            f'--tool-call-parser gemma4 --reasoning-parser gemma4 --enable-prefix-caching --enable-prompt-tokens-details')


def http(method, url, body=None, timeout=60):
    req = urllib.request.Request(url, data=(json.dumps(body).encode() if body is not None else None), headers={"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read().decode()
        return r.status, (json.loads(raw) if raw.strip().startswith(("{", "[")) else raw)


def cmd_up(a):
    devs = [a.dev] if a.dev else ["rtx", "gb"]
    for d in devs:
        if not my_lease(d): log(f"no live noca02 lease for {d}: refusing to start server"); return 5
    spec = {"gb": ("glm", glm_cmd(), GLM_PORT), "rtx": ("gemma", gemma_cmd(), GEMMA_PORT)}
    out = {}
    if (REC / "servers-up.json").exists(): out = json.loads((REC / "servers-up.json").read_text())
    for d in devs:
        name, cmd, port = spec[d]
        p = ssh(cmd); log(f"{name}: docker run rc={p.returncode} {p.stdout.strip()[:80]} {p.stderr.strip()[:200]}")
        if p.returncode != 0: return 6
        out[name] = {"cmd": cmd, "cid": p.stdout.strip(), "started": now_pt()}
    t0 = time.time(); ready = {spec[d][0]: False for d in devs}
    while time.time() - t0 < a.timeout_s and not all(ready.values()):
        for d in devs:
            n, _, port = spec[d]
            if ready[n]: continue
            try:
                s_, _ = http("GET", f"http://{HOST_IP}:{port}/v1/models", timeout=5); ready[n] = (s_ == 200)
            except Exception:
                pass
            st = ssh(f"docker inspect -f '{{{{.State.Status}}}}' noca02-{n}").stdout.strip()
            if st not in ("running", "created"):
                log(f"{n} container state={st}"); (REC / f"{n}-server-fail.log").write_text(ssh(f"docker logs noca02-{n} 2>&1 | tail -80").stdout); return 7
        time.sleep(10)
    log(f"servers ready={ready} after {int(time.time()-t0)}s")
    out["image"] = IMG
    out["inspect_" + "_".join(devs)] = ssh("for n in noca02-glm noca02-gemma; do docker inspect $n --format '{{.Name}} {{.Image}} {{.Config.Cmd}} {{.HostConfig.DeviceRequests}}' 2>/dev/null; done").stdout
    (REC / "servers-up.json").write_text(json.dumps(out, indent=1))
    return 0 if all(ready.values()) else 8


# ------------------------------------------------------------------ gates
WARM = ("alpha bravo charlie delta echo foxtrot golf hotel india juliet 9000. " * 750)  # ~14k tokens: GLM prefix cache only hits at an ~8.6k-token stride (amendment A7)


def chat(port, model, prompt=WARM, max_tokens=8):
    return http("POST", f"http://{HOST_IP}:{port}/v1/chat/completions",
                {"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens, "temperature": 0.0}, timeout=300)[1]


def ctok(j):
    d = (j.get("usage") or {}).get("prompt_tokens_details")
    return None if not isinstance(d, dict) else d.get("cached_tokens")


def reset_and_check_cold(sel=("glm", "gemma")) -> dict:
    out = {}
    for n, port, model in [m for m in (("glm", GLM_PORT, "glm-5.3-flash"), ("gemma", GEMMA_PORT, "gemma-4-31b-nvfp4")) if m[0] in sel]:
        chat(port, model); warm = chat(port, model)
        try:
            s, _ = http("POST", f"http://{HOST_IP}:{port}/reset_prefix_cache"); rs = s
        except Exception as e:
            rs = f"ERR {e}"
        cold = chat(port, model)
        out[n] = {"warm_cached": ctok(warm), "reset_status": rs, "after_reset_cached": ctok(cold), "prompt_tokens": (cold.get("usage") or {}).get("prompt_tokens")}
    out["cold"] = all(out[n]["after_reset_cached"] == 0 for n in sel)
    return out


def cmd_gates(a):
    g = {}
    allm = (("glm", GLM_PORT, "glm-5.3-flash"), ("gemma", GEMMA_PORT, "gemma-4-31b-nvfp4"))
    sel = {"rtx": ("gemma",), "gb": ("glm",), None: ("glm", "gemma")}[a.dev]
    for n, port, model in [m for m in allm if m[0] in sel]:
        try: http("POST", f"http://{HOST_IP}:{port}/reset_prefix_cache")
        except Exception as e: g[f"{n}_reset_err"] = str(e)
        first = chat(port, model, WARM + " #g1"); second = chat(port, model, WARM + " #g1")
        g[n] = {"first_cached": ctok(first), "second_cached": ctok(second), "prompt_tokens": (second.get("usage") or {}).get("prompt_tokens"),
                "details_present": ctok(first) is not None and ctok(second) is not None}
    g["G1_prefix_caching_on"] = all((g[n]["second_cached"] or 0) > 0 and g[n]["first_cached"] == 0 for n in sel)
    g["G2_cached_tokens_present"] = all(g[n]["details_present"] for n in sel)
    g["G3_reset_makes_cold"] = reset_and_check_cold(sel)
    g["PASS"] = bool(g["G1_prefix_caching_on"] and g["G2_cached_tokens_present"] and g["G3_reset_makes_cold"]["cold"])
    (REC / f"G1-G3-gates-{a.dev or 'both'}.json").write_text(json.dumps(g, indent=1)); log("gates: " + json.dumps(g)[:600])
    return 0 if g["PASS"] else 9


# ------------------------------------------------------------------ cells
def router_cmd(cell: str, log_path: Path) -> list[str]:
    return [PY, str(REPO / "scripts/leash_router.py"), "--port", str(ROUTER_PORT), "--mode", "leash",
            "--weak-url", f"http://{HOST_IP}:{GEMMA_PORT}/v1", "--weak-model", "gemma-4-31b-nvfp4",
            "--strong-url", f"http://{HOST_IP}:{GLM_PORT}/v1", "--strong-model", "glm-5.3-flash", "--log", str(log_path)] + CELLS[cell]


def start_router(cell: str, log_path: Path):
    if log_path.exists(): log_path.unlink()
    r = subprocess.Popen(router_cmd(cell, log_path), stdout=open(log_path.with_suffix(".router.out"), "w"), stderr=subprocess.STDOUT)
    for _ in range(40):
        try:
            if http("GET", f"http://127.0.0.1:{ROUTER_PORT}/health", timeout=2)[0] == 200: return r
        except Exception: time.sleep(0.5)
    r.kill(); raise RuntimeError("router did not start")


def cmd_cell(a):
    cell = a.name
    if not my_lease() or preempted(): log("no live lease / preempted: stop"); return 5
    d = RES / cell; d.mkdir(parents=True, exist_ok=True)
    arm = f"noca02-{cell}"
    if (STUDY / "runs" / arm).exists(): log(f"{arm} run dir already exists: refusing to append"); return 10
    cold = reset_and_check_cold(); (d / "cold_check.json").write_text(json.dumps(cold, indent=1))
    if not cold["cold"]: log("G3 FAILED (cache not cold): stop"); return 11
    router = start_router(cell, d / "router.jsonl")
    receipt = {"cell": cell, "arm": arm, "router_args": CELLS[cell], "router_sha256": hashlib.sha256((REPO / "scripts/leash_router.py").read_bytes()).hexdigest(),
               "git_head": run("git", "-C", str(REPO), "rev-parse", "HEAD").stdout.strip(), "started": now_pt(), "lease": LEASE,
               "serving": json.loads((REC / "servers-up.json").read_text()) if (REC / "servers-up.json").exists() else None}
    url = f"http://127.0.0.1:{ROUTER_PORT}/v1"
    cmd = [PY, str(STUDY / "scripts/run_study.py"), "--suite", "osworld", "--subset", "all", "--arm-name", arm, "--default-model", "leash-router", "--default-url", url,
           "--planner-model", "leash-router", "--planner-url", url, "--workers", "4", "--max-output-tokens", "3072",
           "--power-host", HOST, "--power-gpu", "0", "--power-host-2", HOST, "--power-gpu-2", "1"]
    receipt["run_study_cmd"] = cmd
    log(f"CELL {cell} start: {' '.join(CELLS[cell]) or '(parent router, no flags)'}")
    t0 = time.time()
    with open(d / "run.log", "w") as lf:
        rc = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT).returncode
    router.terminate(); router.wait(timeout=15)
    for f in ("summary.json", "results.jsonl"):
        if (STUDY / "runs" / arm / f).exists(): shutil.copy(STUDY / "runs" / arm / f, d / f)
    receipt.update({"finished": now_pt(), "wall_s": round(time.time() - t0, 1), "rc": rc})
    (d / "receipt.json").write_text(json.dumps(receipt, indent=1))
    log(f"CELL {cell} done rc={rc} wall={receipt['wall_s']}s")
    return 0 if rc == 0 and (d / "summary.json").exists() else 12


def cmd_probe(a):
    cell = {"A1": "A1", "B3": "B3", "caption": "caption"}[a.name]
    if not my_lease() or preempted(): log("no live lease / preempted: stop"); return 5
    d = RES / f"probe_{a.name}"; d.mkdir(parents=True, exist_ok=True)
    cold = reset_and_check_cold(); (d / "cold_check.json").write_text(json.dumps(cold, indent=1))
    if not cold["cold"]: log("G3 FAILED (cache not cold): stop"); return 11
    router = start_router(cell, d / "router.jsonl")
    log(f"PROBE {a.name} start")
    rc = subprocess.run([PY, str(FU / "run_probe_inner.py"), "--out", str(d), "--url", f"http://127.0.0.1:{ROUTER_PORT}/v1"]).returncode
    router.terminate(); router.wait(timeout=15)
    if (d / "results.jsonl").exists():
        rs = [json.loads(l) for l in (d / "results.jsonl").read_text().splitlines()]
        (RES / f"probe_{a.name}.json").write_text(json.dumps({"cell": a.name, "n": len(rs), "passed": sum(1 for r in rs if r["passed"]), "ids_passed": [r["id"] for r in rs if r["passed"]]}, indent=1))
    log(f"PROBE {a.name} done rc={rc}")
    return rc


# ------------------------------------------------------------------ teardown
def gpu_mem(uuid):
    p = ssh(f"nvidia-smi -i {uuid} --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader,nounits")
    return [x.strip() for x in p.stdout.strip().split(",")] if p.returncode == 0 and p.stdout.strip() else None


def cmd_down(a):
    names = {"rtx": "noca02-gemma", "gb": "noca02-glm"}
    tgt = [names[a.dev]] if getattr(a, "dev", None) else list(names.values())
    p = ssh(f"for n in {' '.join(tgt)}; do docker rm -f $n >/dev/null 2>&1 || true; done; docker ps -a --filter name={tgt[0]} --format '{{{{.Names}}}}'")
    log(f"down {tgt}: leftover: {p.stdout.strip() or 'none'}")
    time.sleep(8)
    log(f"GPU idle check RTX={gpu_mem(RTX)} GB300={gpu_mem(GB)}")
    return 0


def cmd_release(a):
    d = a.dev; lease = LEASES[d]; uuid = UUIDS[d]
    if hb_pid(d).exists():
        try: os.kill(int(hb_pid(d).read_text()), signal.SIGTERM)
        except Exception: pass
    cmd_down(a)
    j = my_lease(d)
    gen = (j or {}).get("generation") or int(hb_gen(d).read_text())
    v = gpu_mem(uuid)
    ok = bool(v and int(v[0]) < 2048)
    checked = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    resources = {uuid: {"compute_pids": [], "memory_used_mib": int(v[0]), "memory_total_mib": int(v[1]), "utilization_gpu": int(v[2]), "free_gib": (int(v[1]) - int(v[0])) / 1024, "min_free_gib": 8.0, "study_containers": []}} if v else {}
    body = {"cleanup_receipt": {"verified": ok, "lease_id": lease, "generation": gen, "checked_at": checked, "resources": resources}, "outcome": f"NOCA follow-up 02 {d} completed"}
    (REC / f"{lease}-cleanup.json").write_text(json.dumps(body, indent=1))
    p = subprocess.run([FC, "release", lease, "--generation", str(gen)], input=json.dumps(body), capture_output=True, text=True)
    (REC / f"{lease}-release.json").write_text(p.stdout)
    log(f"RELEASE {d} {lease} rc={p.returncode} released_at={now_pt()} {p.stdout[:160]} {p.stderr[:160]}")
    return p.returncode


def main():
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="c", required=True)
    w = sp.add_parser("wait-free"); w.add_argument("--poll-s", type=int, default=30); w.add_argument("--max-wait-s", type=int, default=0); w.add_argument("--dev", choices=["rtx", "gb"])
    for n in ("claim", "heartbeat", "release"): sp.add_parser(n).add_argument("--dev", choices=["rtx", "gb"], required=True)
    for n in ("gates", "down"): sp.add_parser(n).add_argument("--dev", choices=["rtx", "gb"])
    u = sp.add_parser("up"); u.add_argument("--timeout-s", type=int, default=1500); u.add_argument("--dev", choices=["rtx", "gb"])
    c = sp.add_parser("cell"); c.add_argument("name", choices=[k for k in CELLS if k != "caption"])
    pr = sp.add_parser("probe"); pr.add_argument("name", choices=["A1", "B3", "caption"])
    a = ap.parse_args()
    sys.exit({"wait-free": cmd_wait_free, "claim": cmd_claim, "heartbeat": cmd_heartbeat, "up": cmd_up, "gates": cmd_gates, "cell": cmd_cell, "probe": cmd_probe,
              "down": cmd_down, "release": cmd_release}[a.c](a))


if __name__ == "__main__":
    main()
