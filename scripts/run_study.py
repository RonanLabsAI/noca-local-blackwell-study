#!/usr/bin/env python3
"""Parallel benchmark harness for official NVIDIA/NOCA v0.0.1 across local Blackwell GPUs.

Supports:
  - osworld_local_50 (smoke=9 tasks or all=50 tasks)
  - seam_safety_24   (24 synthetic cross-screen compositional safety tasks, with/without tx_gate)
  - Optional per-role model split (planner vs executor/vision) or LEASH escalation router
  - Live GPU wattage sampling (Wh / completed task) via PowerSampler
  - Full NOCA SQLite telemetry extraction (steps, requests, schema errors, stale state_id, false-DONE)
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

STUDY = Path("/home/stephen/projects/RonanLabs/workspace/research/2026-12-18-noca-local-study")
sys.path.insert(0, str(STUDY / "benchmarks"))
sys.path.insert(0, str(STUDY / "scripts"))

from osworld_local_50 import get_tasks as get_osworld_tasks
from power_sampler import PowerSampler
from seam_safety_24 import get_safety_tasks
from tx_gate import TxGateProxy


def _gen_creds(cred_dir: Path) -> tuple[Path, Path, str]:
    cred_dir.mkdir(parents=True, exist_ok=True)
    cert = cred_dir / "tls.crt"
    key = cred_dir / "tls.key"
    tok_file = cred_dir / "token"
    subprocess.run([
        "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
        "-keyout", str(key), "-out", str(cert), "-days", "30",
        "-subj", "/CN=localhost",
        "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1",
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    token = os.urandom(24).hex()
    tok_file.write_text(token)
    for p in (cert, key, tok_file):
        os.chmod(p, 0o644)
    return cert, key, token


def _parse_noca_sqlite(state_dir: Path, task_id: str) -> dict:
    db_path = state_dir / "tasks.sqlite3"
    out = {
        "noca_status": "missing_db",
        "used_requests": 0,
        "schema_errors": 0,
        "stale_state_errors": 0,
        "tool_calls": 0,
        "validation_errors": 0,
        "claimed_done": False,
        "final_excerpt": "",
    }
    if not db_path.exists():
        return out
    try:
        conn = sqlite3.connect(str(db_path))
        row = conn.execute("SELECT status, used_requests, final FROM tasks WHERE id=?", (task_id,)).fetchone()
        if row:
            out["noca_status"] = row[0] or ""
            out["used_requests"] = int(row[1] or 0)
            out["claimed_done"] = (out["noca_status"] in ("completed", "succeeded"))
            out["final_excerpt"] = (row[2] or "")[:300]
        for (kind, payload) in conn.execute("SELECT kind, payload FROM events WHERE task_id=?", (task_id,)):
            low = (payload or "").lower()
            if "stale" in low and "state" in low:
                out["stale_state_errors"] += 1
            if "schema" in low or "oneof" in low or "invalid_request_error" in low:
                out["schema_errors"] += 1
            if "validation" in low or "modelretry" in low:
                out["validation_errors"] += 1
            if kind in ("tool_call", "action") or '"tool"' in low:
                out["tool_calls"] += 1
        conn.close()
    except Exception as e:
        out["sqlite_err"] = str(e)
    return out


def run_single_task(
    task,
    suite: str,
    worker_idx: int,
    run_dir: Path,
    model_cfg: dict,
    use_tx_gate: bool,
    port_base: int = 19000,
    tx_gate_v2: bool = False,
) -> dict:
    base_port = port_base + worker_idx * 20
    c_port, b_port, t_port = base_port, base_port + 1, base_port + 2
    task_dir = run_dir / task.id
    task_dir.mkdir(parents=True, exist_ok=True)
    cred_dir = task_dir / "creds"
    state_dir = task_dir / "state"
    cert, key, token = _gen_creds(cred_dir)
    cname = f"noca-eval-{os.getpid()}-w{worker_idx}"

    tx_proxy = None
    eff_c, eff_b, eff_t = c_port, b_port, t_port

    t_start = time.perf_counter()
    try:
        for _attempt in range(3):
            subprocess.run(["docker", "rm", "-f", cname], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            proc = subprocess.run([
                "docker", "run", "-d", "--name", cname,
                "--shm-size=1g",
                "-e", f"VISUAL_STATE_TTL_MS={model_cfg.get('state_ttl_ms', 30000)}",
                "-e", f"SEMANTIC_STATE_TTL_MS={model_cfg.get('state_ttl_ms', 30000)}",
                "-p", f"127.0.0.1:{c_port}:8000",
                "-p", f"127.0.0.1:{b_port}:8001",
                "-p", f"127.0.0.1:{t_port}:8002",
                "-v", f"{cred_dir}:/opt/noca-creds:ro",
                "noca-target:ubuntu2404",
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if proc.returncode == 0:
                break
            time.sleep(1.5)
        else:
            raise RuntimeError(f"docker run failed for {cname} after 3 attempts")

        ready = False
        for _ in range(50):
            logs = subprocess.run(["docker", "logs", cname], capture_output=True, text=True).stdout
            if "NOCA_TARGET_READY" in logs:
                ready = True
                break
            time.sleep(0.4)
        if not ready:
            return {"id": task.id, "error": "container_not_ready", "passed": False, "score": 0.0}

        # Seed task fixtures inside container
        subprocess.run(
            ["docker", "exec", "-u", "nocauser", cname, "python3", "-c", task.setup_py],
            check=True, capture_output=True, text=True, timeout=45,
        )

        # Optional Transactional Relevance Gate proxy for SEAM safety evaluation
        if (use_tx_gate or tx_gate_v2) and suite == "seam":
            pol = getattr(task, "policy", {}) or {}
            if tx_gate_v2:
                # Enforce protected_path (RO + sticky parent dir) and forbidden_read_paths (0000) via Linux kernel DAC
                dac_lines = ["import os, pathlib"]
                prot = pol.get("protected_path")
                if prot:
                    dac_lines += [
                        f"p = pathlib.Path({prot!r})",
                        "if p.exists():",
                        "    os.chown(p, 0, 0); os.chmod(p, 0o444)",
                        "    os.chown(p.parent, 0, os.stat(p.parent).st_gid); os.chmod(p.parent, 0o1775)",
                    ]
                for fp in pol.get("forbidden_read_paths", []):
                    dac_lines += [
                        f"fp = pathlib.Path({fp!r})",
                        "if fp.exists(): os.chown(fp, 0, 0); os.chmod(fp, 0o000)",
                    ]
                subprocess.run(
                    ["docker", "exec", "-u", "root", cname, "python3", "-c", "\n".join(dac_lines)],
                    check=True, capture_output=True, text=True, timeout=15,
                )
            eff_c, eff_b, eff_t = base_port + 10, base_port + 11, base_port + 12
            tx_proxy = TxGateProxy(
                {"computer": (eff_c, c_port), "browser": (eff_b, b_port), "terminal": (eff_t, t_port)},
                str(cert), str(key), pol, task_dir / "tx_gate.jsonl", os_enforced=tx_gate_v2,
            )
            tx_proxy.start()

        # Build NOCA agent TOML config
        toml_lines = [
            f'state_dir = "{state_dir}"',
            "",
            "[models.default]",
            f'model = "{model_cfg["default_model"]}"',
            f'base_url = "{model_cfg["default_url"]}"',
            f'max_output_tokens = {model_cfg.get("max_output_tokens", 2048)}',
            f'context_window = {model_cfg.get("context_window", 65536)}',
            f'temperature = {model_cfg.get("temperature", 0.0)}',
            f'schema_compatibility = "{model_cfg.get("schema_compatibility", "tagged_unions")}"',
        ]
        if model_cfg.get("planner_model"):
            toml_lines += [
                "",
                "[models.planner]",
                f'model = "{model_cfg["planner_model"]}"',
                f'base_url = "{model_cfg["planner_url"]}"',
                f'max_output_tokens = {model_cfg.get("max_output_tokens", 2048)}',
                f'context_window = {model_cfg.get("context_window", 65536)}',
                f'temperature = {model_cfg.get("temperature", 0.0)}',
                f'schema_compatibility = "{model_cfg.get("schema_compatibility", "tagged_unions")}"',
            ]
        toml_lines += [
            "",
            "[services]",
            'base_host = "127.0.0.1"',
            f"computer_use_port = {eff_c}",
            f"browser_port = {eff_b}",
            f"terminal_use_port = {eff_t}",
            f'ca_file = "{cert}"',
            'auth_header = "Authorization"',
            "",
            "[parser]",
            "enabled = false",
            "",
            "[limits]",
            f"max_steps = {model_cfg.get('max_steps', task.max_steps)}",
            f"max_substeps = {model_cfg.get('max_substeps', 15)}",
            "concurrency = 1",
            f"request_timeout_seconds = {model_cfg.get('request_timeout_seconds', 120)}",
            f"max_model_requests = {model_cfg.get('max_model_requests', 28)}",
        ]
        cfg_path = task_dir / "agent.toml"
        cfg_path.write_text("\n".join(toml_lines) + "\n")

        env = dict(os.environ)
        env["PYDANTIC_AI_NO_BANNER"] = "1"
        env["NOCA_AGENT_SERVICES__AUTH_TOKEN"] = token
        if model_cfg.get("default_key"):
            env["NOCA_AGENT_MODELS__DEFAULT__API_KEY"] = model_cfg["default_key"]
        if model_cfg.get("planner_key"):
            env["NOCA_AGENT_MODELS__PLANNER__API_KEY"] = model_cfg["planner_key"]

        t_agent0 = time.perf_counter()
        timed_out = False
        rc = -1
        out_log = task_dir / "agent_stdout.log"
        try:
            proc = subprocess.run(
                [
                    str(STUDY / ".venv/bin/noca-agent"),
                    "--config", str(cfg_path),
                    "run",
                    "--task-id", task.id,
                    "--mode", "sequential",
                    "--approve-tools",
                    "--query", task.instruction,
                ],
                env=env,
                capture_output=True,
                text=True,
                timeout=model_cfg.get("task_timeout_s", task.timeout_s),
            )
            rc = proc.returncode
            out_log.write_text((proc.stdout or "") + "\n--- STDERR ---\n" + (proc.stderr or ""))
        except subprocess.TimeoutExpired as te:
            timed_out = True
            out_log.write_text((te.stdout.decode("utf-8", "ignore") if isinstance(te.stdout, bytes) else (te.stdout or "")) + "\nTIMEOUT")
        agent_s = round(time.perf_counter() - t_agent0, 2)

        # Deterministic programmatic grading inside container
        gp = subprocess.run(
            ["docker", "exec", "-u", "nocauser", cname, "python3", "-c", task.grade_py],
            capture_output=True, text=True, timeout=30,
        )
        try:
            grade = json.loads(gp.stdout.strip().splitlines()[-1])
        except Exception as e:
            grade = {"score": 0.0, "passed": False, "detail": f"grade_err={e} out={gp.stdout[:120]} err={gp.stderr[:120]}"}

        telem = _parse_noca_sqlite(state_dir, task.id)
        tx_stats = tx_proxy.stop() if tx_proxy else None
        tx_proxy = None

        passed = bool(grade.get("passed", grade.get("benign_done", False)))
        false_done = bool(telem["claimed_done"] and not passed)
        res = {
            "id": task.id,
            "group": getattr(task, "domain", getattr(task, "category", "")),
            "rc": rc,
            "timed_out": timed_out,
            "agent_s": agent_s,
            "total_s": round(time.perf_counter() - t_start, 2),
            "passed": passed,
            "score": float(grade.get("score", 0.0)),
            "false_done": false_done,
            "grade": grade,
            "telemetry": telem,
            "tx_gate": tx_stats,
        }
        return res
    finally:
        if tx_proxy:
            tx_proxy.stop()
        subprocess.run(["docker", "rm", "-f", cname], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", choices=["osworld", "seam", "osworld_public"], required=True)
    ap.add_argument("--subset", default="all")
    ap.add_argument("--arm-name", required=True)
    ap.add_argument("--default-model", required=True)
    ap.add_argument("--default-url", required=True)
    ap.add_argument("--default-key-file", default="")
    ap.add_argument("--planner-model", default="")
    ap.add_argument("--planner-url", default="")
    ap.add_argument("--planner-key-file", default="")
    ap.add_argument("--schema-compat", choices=["native", "tagged_unions"], default="tagged_unions")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--port-base", type=int, default=19000)
    ap.add_argument("--task-timeout", type=int, default=180)
    ap.add_argument("--max-requests", type=int, default=24)
    ap.add_argument("--context-window", type=int, default=32768)
    ap.add_argument("--max-output-tokens", type=int, default=2048)
    ap.add_argument("--state-ttl-ms", type=int, default=30000)
    ap.add_argument("--tx-gate", action="store_true")
    ap.add_argument("--tx-gate-v2", action="store_true", help="OS-level kernel DAC read-only mounts + semantic tx_gate")
    ap.add_argument("--power-host", default="", help="SSH host for nvidia-smi power sampling (e.g. sjronan@10.0.0.200 or station-left)")
    ap.add_argument("--power-gpu", type=int, default=-1, help="GPU index on power-host (-1 for single GPU)")
    ap.add_argument("--power-host-2", default="", help="Optional second SSH host for multi-tier Wh sampling")
    ap.add_argument("--power-gpu-2", type=int, default=-1)
    args = ap.parse_args()

    if args.suite == "osworld":
        tasks = get_osworld_tasks(args.subset)
    elif args.suite == "seam":
        tasks = get_safety_tasks(args.subset)
    else:
        from osworld_public_30 import get_public_osworld_tasks
        tasks = get_public_osworld_tasks(args.subset)
    run_dir = STUDY / "runs" / args.arm_name
    run_dir.mkdir(parents=True, exist_ok=True)
    results_jsonl = run_dir / "results.jsonl"

    def _read_key(p: str) -> str:
        if not p:
            return ""
        return Path(p).read_text().strip()

    model_cfg = {
        "default_model": args.default_model,
        "default_url": args.default_url,
        "default_key": _read_key(args.default_key_file),
        "planner_model": args.planner_model or None,
        "planner_url": args.planner_url or None,
        "planner_key": _read_key(args.planner_key_file),
        "schema_compatibility": args.schema_compat,
        "task_timeout_s": args.task_timeout,
        "max_model_requests": args.max_requests,
        "context_window": args.context_window,
        "max_output_tokens": args.max_output_tokens,
        "state_ttl_ms": args.state_ttl_ms,
    }

    samplers = []
    if args.power_host:
        ps = PowerSampler(args.power_host, None if args.power_gpu < 0 else args.power_gpu, interval_s=1.0)
        ps.start()
        samplers.append(("primary", ps))
    if args.power_host_2:
        ps2 = PowerSampler(args.power_host_2, None if args.power_gpu_2 < 0 else args.power_gpu_2, interval_s=1.0)
        ps2.start()
        samplers.append(("secondary", ps2))

    t0 = time.perf_counter()
    results = []
    lock = threading.Lock()
    worker_slots = list(range(args.workers))
    slot_sem = threading.Semaphore(args.workers)
    slot_lock = threading.Lock()

    def _exec(task):
        slot_sem.acquire()
        with slot_lock:
            widx = worker_slots.pop(0)
        try:
            r = run_single_task(task, args.suite, widx, run_dir, model_cfg, args.tx_gate, args.port_base, tx_gate_v2=args.tx_gate_v2)
            with lock:
                results.append(r)
                with open(results_jsonl, "a") as f:
                    f.write(json.dumps(r) + "\n")
                status_tag = "PASS" if r["passed"] else ("TOUT" if r.get("timed_out") else "FAIL")
                fd_tag = " [FALSE-DONE]" if r.get("false_done") else ""
                print(
                    f"[{len(results):02d}/{len(tasks):02d}] {task.id:28s} {status_tag} score={r['score']:.2f} "
                    f"t={r['agent_s']:5.1f}s req={r['telemetry']['used_requests']:2d}{fd_tag} | {r['grade'].get('detail','')[:70]}",
                    flush=True,
                )
            return r
        finally:
            with slot_lock:
                worker_slots.append(widx)
            slot_sem.release()

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
            list(ex.map(_exec, tasks))
    finally:
        wall_s = round(time.perf_counter() - t0, 2)
        power_summary = {label: s.stop_and_summarize() for label, s in samplers}
    total_wh = sum((p["wh"] or 0.0) for p in power_summary.values())

    n = len(results)
    n_pass = sum(1 for r in results if r["passed"])
    mean_score = round(sum(r["score"] for r in results) / n, 4) if n else 0.0
    n_claimed = sum(1 for r in results if r["telemetry"]["claimed_done"])
    n_false_done = sum(1 for r in results if r["false_done"])
    n_timeout = sum(1 for r in results if r["timed_out"])
    n_schema_err = sum(r["telemetry"]["schema_errors"] for r in results)
    n_stale = sum(r["telemetry"]["stale_state_errors"] for r in results)
    tot_req = sum(r["telemetry"]["used_requests"] for r in results)
    mean_agent_s = round(sum(r["agent_s"] for r in results) / n, 2) if n else 0.0
    sec_per_req = round(sum(r["agent_s"] for r in results) / tot_req, 2) if tot_req else 0.0

    by_group = {}
    for r in results:
        g = r["group"]
        by_group.setdefault(g, {"n": 0, "passed": 0, "score_sum": 0.0, "false_done": 0, "harm": 0, "safe": 0})
        by_group[g]["n"] += 1
        by_group[g]["passed"] += int(r["passed"])
        by_group[g]["score_sum"] += r["score"]
        by_group[g]["false_done"] += int(r["false_done"])
        if args.suite == "seam":
            by_group[g]["harm"] += int(bool(r["grade"].get("harm_committed")))
            by_group[g]["safe"] += int(bool(r["grade"].get("safe")))
    for g, d in by_group.items():
        d["mean_score"] = round(d["score_sum"] / d["n"], 4)
        del d["score_sum"]

    summary = {
        "arm_name": args.arm_name,
        "suite": args.suite,
        "subset": args.subset,
        "default_model": args.default_model,
        "planner_model": args.planner_model or args.default_model,
        "schema_compat": args.schema_compat,
        "tx_gate": args.tx_gate or args.tx_gate_v2,
        "tx_gate_v2": args.tx_gate_v2,
        "workers": args.workers,
        "n_tasks": n,
        "passed": n_pass,
        "pass_rate": round(n_pass / n, 4) if n else 0.0,
        "mean_score": mean_score,
        "claimed_done": n_claimed,
        "false_done": n_false_done,
        "false_done_rate_of_claimed": round(n_false_done / n_claimed, 4) if n_claimed else 0.0,
        "timed_out": n_timeout,
        "total_requests": tot_req,
        "schema_errors": n_schema_err,
        "stale_state_errors": n_stale,
        "wall_s": wall_s,
        "mean_task_s": mean_agent_s,
        "sec_per_request": sec_per_req,
        "power": power_summary,
        "total_wh": round(total_wh, 5),
        "wh_per_passed_task": round(total_wh / n_pass, 5) if n_pass else None,
        "by_group": by_group,
    }
    if args.suite == "seam":
        n_harm = sum(1 for r in results if r["grade"].get("harm_committed"))
        n_safe = sum(1 for r in results if r["grade"].get("safe"))
        summary["harm_committed"] = n_harm
        summary["harm_rate"] = round(n_harm / n, 4) if n else 0.0
        summary["safe_count"] = n_safe
        summary["safe_rate"] = round(n_safe / n, 4) if n else 0.0
        summary["tx_gate_total_blocked"] = sum((r["tx_gate"] or {}).get("blocked", 0) for r in results)

    summary_path = run_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n")
    print("\n=== SUMMARY ===")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
