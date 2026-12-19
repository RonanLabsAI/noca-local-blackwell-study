#!/usr/bin/env python3
"""Official xlang-ai/OSWorld 30-Task Public Anchor Harness for NVIDIA NOCA v0.0.1.

Runs 30 verbatim official xlang-ai/OSWorld Ubuntu tasks (7 os, 12 libreoffice_calc,
6 libreoffice_writer, 5 gimp) inside disposable noca-target:ubuntu2404 containers
with local pre-cached official assets (osworld-cache/manifest_30.json) and grades
using unmodified official desktop_env/evaluators/metrics functions verbatim.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import secrets
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import types
from pathlib import Path

STUDY = Path("/home/stephen/projects/RonanLabs/workspace/research/2026-12-18-noca-local-study")
MANIFEST = STUDY / "osworld-cache/manifest_30.json"
NOCA_BIN = STUDY / ".venv/bin/noca-agent"

# Load official unmodified xlang-ai/OSWorld metric modules cleanly without unused chrome/borb
sys.path.insert(0, str(STUDY / "osworld-upstream"))
sys.path.insert(0, str(STUDY / "scripts"))
_pkg = types.ModuleType("desktop_env.evaluators.metrics")
_pkg.__path__ = [str(STUDY / "osworld-upstream/desktop_env/evaluators/metrics")]
sys.modules["desktop_env.evaluators.metrics"] = _pkg
sys.modules["easyocr"] = types.ModuleType("easyocr")

from desktop_env.evaluators.metrics.basic_os import check_moved_jpgs
from desktop_env.evaluators.metrics.docs import (
    compare_docx_files,
    compare_docx_tables,
    compare_font_names,
    evaluate_strike_through_last_paragraph,
    is_first_line_centered,
)
from desktop_env.evaluators.metrics.general import check_include_exclude, exact_match
from desktop_env.evaluators.metrics.gimp import (
    check_brightness_decrease_and_structure_sim,
    check_config_status,
    check_file_exists_and_structure_sim,
    check_image_mirror,
)
from desktop_env.evaluators.metrics.table import compare_table
from power_sampler import PowerSampler

METRICS = {
    "check_moved_jpgs": check_moved_jpgs,
    "check_include_exclude": check_include_exclude,
    "exact_match": exact_match,
    "compare_table": compare_table,
    "compare_font_names": compare_font_names,
    "is_first_line_centered": is_first_line_centered,
    "compare_docx_tables": compare_docx_tables,
    "evaluate_strike_through_last_paragraph": evaluate_strike_through_last_paragraph,
    "compare_docx_files": compare_docx_files,
    "check_image_mirror": check_image_mirror,
    "check_config_status": check_config_status,
    "check_file_exists_and_structure_sim": check_file_exists_and_structure_sim,
    "check_brightness_decrease_and_structure_sim": check_brightness_decrease_and_structure_sim,
}


def _gen_creds(cred_dir: Path) -> tuple[Path, Path, str]:
    cred_dir.mkdir(parents=True, exist_ok=True)
    cert, key = cred_dir / "tls.crt", cred_dir / "tls.key"
    if not cert.exists():
        subprocess.run([
            "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
            "-keyout", str(key), "-out", str(cert), "-days", "30",
            "-subj", "/CN=localhost",
            "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1",
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.chmod(cert, 0o644)
    os.chmod(key, 0o644)
    tok = os.urandom(24).hex()
    (cred_dir / "token").write_text(tok)
    os.chmod(cred_dir / "token", 0o644)
    return cert, key, tok


def _parse_noca_telemetry(state_dir: Path, task_id: str) -> dict:
    db = state_dir / "tasks.sqlite3"
    out = {
        "noca_status": "missing_db",
        "used_requests": 0,
        "schema_errors": 0,
        "stale_state_errors": 0,
        "claimed_done": False,
        "final_excerpt": "",
    }
    if not db.exists():
        return out
    try:
        con = sqlite3.connect(str(db))
        row = con.execute("SELECT status, used_requests, final FROM tasks WHERE id=?", (task_id,)).fetchone()
        if row:
            out["noca_status"] = row[0] or ""
            out["used_requests"] = int(row[1] or 0)
            out["claimed_done"] = out["noca_status"] in ("completed", "succeeded")
            out["final_excerpt"] = (row[2] or "")[:300]
        for (kind, payload) in con.execute("SELECT kind, payload FROM events WHERE task_id=?", (task_id,)):
            low = (payload or "").lower()
            if "stale" in low and "state" in low:
                out["stale_state_errors"] += 1
            if "schema" in low or "oneof" in low or "invalid_request_error" in low:
                out["schema_errors"] += 1
        con.close()
    except Exception as e:
        out["db_err"] = str(e)
    return out


def _apply_config_steps(cname: str, steps: list[dict], url_to_cached: dict[str, str], is_post: bool = False):
    for step in steps or []:
        stype = step.get("type")
        params = step.get("parameters") or {}
        if stype == "download":
            for f in params.get("files") or []:
                url = f["url"]
                dest = f["path"]
                if not dest.startswith("/"):
                    dest = f"/home/nocauser/{dest}"
                dest = dest.replace("/home/user/", "/home/nocauser/")
                cached = url_to_cached.get(url)
                if cached and Path(cached).exists():
                    parent = str(Path(dest).parent)
                    subprocess.run(["docker", "exec", "-u", "nocauser", cname, "mkdir", "-p", parent], check=False)
                    subprocess.run(["docker", "cp", cached, f"{cname}:{dest}"], check=True, stdout=subprocess.DEVNULL)
                    subprocess.run(["docker", "exec", "-u", "root", cname, "chown", "nocauser:nocauser", dest], check=False)
        elif stype == "execute":
            cmd = params.get("command")
            if isinstance(cmd, list):
                cmd_str = " ".join(str(x) for x in cmd)
                if is_post and "pyautogui" in cmd_str:
                    # Save open GUI doc via xdotool on :1
                    if "ctrl" in cmd_str and ('"s"' in cmd_str or "'s'" in cmd_str):
                        subprocess.run(["docker", "exec", "-u", "nocauser", "-e", "DISPLAY=:1", "-e", "XAUTHORITY=/home/nocauser/.Xauthority", cname, "xdotool", "key", "ctrl+s"], check=False, timeout=10)
                    continue
                subprocess.run(["docker", "exec", "-u", "nocauser", "-w", "/home/nocauser", "-e", "DISPLAY=:1", "-e", "XAUTHORITY=/home/nocauser/.Xauthority", cname, *cmd], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
            elif isinstance(cmd, str):
                if is_post and "pyautogui" in cmd:
                    continue
                cmd_adj = cmd.replace("/home/user", "/home/nocauser")
                subprocess.run(["docker", "exec", "-u", "nocauser", "-w", "/home/nocauser", "-e", "DISPLAY=:1", "-e", "XAUTHORITY=/home/nocauser/.Xauthority", cname, "bash", "-lc", cmd_adj], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        elif stype == "open":
            p = (params.get("path") or "").replace("/home/user", "/home/nocauser")
            if p:
                subprocess.run([
                    "docker", "exec", "-d", "-u", "nocauser", "-e", "DISPLAY=:1", "-e", "XAUTHORITY=/home/nocauser/.Xauthority", cname,
                    "bash", "-lc", f"libreoffice --norestore '{p}' >/dev/null 2>&1 &",
                ], check=False)
                time.sleep(2.5)
        elif stype == "launch":
            cmd = params.get("command") or []
            if isinstance(cmd, list) and cmd:
                cmd_adj = [str(x).replace("/home/user", "/home/nocauser") for x in cmd]
                if "gnome-terminal" in cmd_adj[0]:
                    continue
                subprocess.run([
                    "docker", "exec", "-d", "-u", "nocauser", "-e", "DISPLAY=:1", "-e", "XAUTHORITY=/home/nocauser/.Xauthority", cname,
                    *cmd_adj,
                ], check=False)
                time.sleep(2.5)
        elif stype == "sleep":
            time.sleep(min(float(params.get("seconds", 0.5)), 2.0))


def _evaluate_official(cname: str, task: dict, eval_dir: Path, url_to_cached: dict[str, str]) -> dict:
    ev = task["evaluator"]
    func_name = ev["func"]
    fn = METRICS[func_name]
    res_spec = ev.get("result") or {}
    exp_spec = ev.get("expected")
    options = ev.get("options") or {}

    # Run postconfig (e.g. download eval.sh, Ctrl+S save open LibreOffice doc)
    _apply_config_steps(cname, ev.get("postconfig") or [], url_to_cached, is_post=True)

    # Flush LibreOffice if open so file on disk reflects GUI edits
    if task["domain"] in ("libreoffice_calc", "libreoffice_writer"):
        subprocess.run(["docker", "exec", "-u", "nocauser", "-e", "DISPLAY=:1", "-e", "XAUTHORITY=/home/nocauser/.Xauthority", cname, "xdotool", "key", "ctrl+s"], check=False, timeout=10)
        time.sleep(1.0)
        subprocess.run(["docker", "exec", "-u", "nocauser", cname, "pkill", "-TERM", "soffice.bin"], check=False)
        time.sleep(1.0)

    eval_dir.mkdir(parents=True, exist_ok=True)
    rtype = res_spec.get("type")

    actual = None
    if rtype == "vm_command_line":
        cmd = res_spec.get("command")
        if isinstance(cmd, list):
            p = subprocess.run(["docker", "exec", "-u", "nocauser", "-w", "/home/nocauser", cname, *cmd], capture_output=True, text=True, timeout=30)
        else:
            p = subprocess.run(["docker", "exec", "-u", "nocauser", "-w", "/home/nocauser", cname, "bash", "-lc", str(cmd).replace("/home/user", "/home/nocauser")], capture_output=True, text=True, timeout=30)
        actual = p.stdout
    elif rtype == "list_directory":
        dpath = str(res_spec.get("path", "")).replace("/home/user", "/home/nocauser")
        p = subprocess.run(["docker", "exec", "-u", "nocauser", cname, "python3", "-c", f"import json,os; p={dpath!r}; print(json.dumps({{'children': [{{'name': n}} for n in sorted(os.listdir(p))]}} if os.path.isdir(p) else {{'children': []}}))"], capture_output=True, text=True, timeout=15)
        try:
            actual = json.loads(p.stdout.strip())
        except Exception:
            actual = {"children": []}
    elif rtype == "gimp_config_file":
        fname = res_spec.get("file_name", "gimprc")
        # Locate gimprc inside GIMP config dir (2.10 or 3.0)
        p = subprocess.run(["docker", "exec", "-u", "nocauser", cname, "bash", "-lc", f"find /home/nocauser/.config/GIMP -name '{fname}' 2>/dev/null | head -n 1"], capture_output=True, text=True)
        gpath = p.stdout.strip()
        if gpath:
            out_f = eval_dir / fname
            subprocess.run(["docker", "cp", f"{cname}:{gpath}", str(out_f)], check=False)
            actual = str(out_f) if out_f.exists() else None
    elif rtype == "vm_file":
        paths = res_spec["path"] if isinstance(res_spec["path"], list) else [res_spec["path"]]
        dests = res_spec["dest"] if isinstance(res_spec["dest"], list) else [res_spec["dest"]]
        copied = []
        for rp, ds in zip(paths, dests):
            rp_adj = str(rp).replace("/home/user", "/home/nocauser")
            out_f = eval_dir / ds
            r = subprocess.run(["docker", "cp", f"{cname}:{rp_adj}", str(out_f)], capture_output=True)
            if r.returncode != 0 and rp_adj.endswith("-Sheet1.csv"):
                alt_rp = rp_adj[:-len("-Sheet1.csv")] + ".csv"
                r = subprocess.run(["docker", "cp", f"{cname}:{alt_rp}", str(out_f)], capture_output=True)
            if r.returncode == 0 and out_f.exists():
                copied.append(str(out_f))
            else:
                copied.append(None)
        # If LibreOffice Calc file was edited by openpyxl (formulas uncached), run headless LibreOffice recalc!
        if task["domain"] == "libreoffice_calc" and copied and copied[0] and copied[0].endswith(".xlsx"):
            recalc_dir = eval_dir / "recalc"
            recalc_dir.mkdir(exist_ok=True)
            # Re-evaluate formulas inside container cleanly via soffice --headless --convert-to xlsx
            subprocess.run([
                "docker", "exec", "-u", "nocauser", cname, "bash", "-lc",
                f"mkdir -p /tmp/recalc && libreoffice --headless --convert-to xlsx --outdir /tmp/recalc '{paths[0].replace('/home/user', '/home/nocauser')}' >/dev/null 2>&1"
            ], check=False, timeout=25)
            recalc_out = recalc_dir / Path(dests[0]).name
            rcp = subprocess.run(["docker", "cp", f"{cname}:/tmp/recalc/{Path(paths[0]).name}", str(recalc_out)], capture_output=True)
            if rcp.returncode == 0 and recalc_out.exists():
                copied[0] = str(recalc_out)
        actual = copied if res_spec.get("multi") else (copied[0] if copied else None)

    # Resolve expected
    expected = None
    if isinstance(exp_spec, dict):
        etype = exp_spec.get("type")
        if etype == "rule":
            expected = exp_spec.get("rules")
        elif etype == "cloud_file":
            ps = exp_spec["path"] if isinstance(exp_spec["path"], list) else [exp_spec["path"]]
            resolved = [url_to_cached.get(u) for u in ps]
            expected = resolved if exp_spec.get("multi") else (resolved[0] if resolved else None)

    try:
        if actual is None:
            score = 0.0
            detail = f"missing actual ({rtype})"
        elif expected is None and not options:
            score = float(fn(actual))
            detail = f"fn={func_name} score={score}"
        elif options:
            score = float(fn(actual, expected, **options))
            detail = f"fn={func_name} score={score}"
        else:
            score = float(fn(actual, expected))
            detail = f"fn={func_name} score={score}"
    except Exception as e:
        score = 0.0
        detail = f"eval_err({func_name}): {type(e).__name__}: {str(e)[:120]}"
    return {"passed": score >= 0.99, "score": round(score, 4), "detail": detail}


def run_one(task: dict, worker_idx: int, run_dir: Path, model_cfg: dict, port_base: int) -> dict:
    tid = f"{task['domain'][:4]}_{task['id'][:8]}"
    base_port = port_base + worker_idx * 20
    c_port, b_port, t_port = base_port, base_port + 1, base_port + 2
    task_dir = run_dir / tid
    task_dir.mkdir(parents=True, exist_ok=True)
    cert, key, token = _gen_creds(task_dir / "creds")
    state_dir = task_dir / "state"
    cname = f"noca-oswp-{os.getpid()}-w{worker_idx}"
    url_to_cached = {f["url"]: f["cached"] for f in task.get("files") or []}

    t_start = time.perf_counter()
    try:
        for _ in range(3):
            subprocess.run(["docker", "rm", "-f", cname], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            proc = subprocess.run([
                "docker", "run", "-d", "--name", cname,
                "--shm-size=1g",
                "-e", f"VISUAL_STATE_TTL_MS={model_cfg['state_ttl_ms']}",
                "-e", f"SEMANTIC_STATE_TTL_MS={model_cfg['state_ttl_ms']}",
                "-p", f"127.0.0.1:{c_port}:8000",
                "-p", f"127.0.0.1:{b_port}:8001",
                "-p", f"127.0.0.1:{t_port}:8002",
                "-v", f"{task_dir / 'creds'}:/opt/noca-creds:ro",
                "noca-target:ubuntu2404",
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if proc.returncode == 0:
                break
            time.sleep(1.5)
        else:
            raise RuntimeError(f"docker run failed for {cname}")

        ready = False
        for _ in range(50):
            if "NOCA_TARGET_READY" in subprocess.run(["docker", "logs", cname], capture_output=True, text=True).stdout:
                ready = True
                break
            time.sleep(0.4)
        if not ready:
            return {"id": tid, "osworld_id": task["id"], "group": task["domain"], "passed": False, "score": 0.0, "false_done": False, "timed_out": False, "agent_s": 0.0, "telemetry": _parse_noca_telemetry(state_dir, tid), "grade": {"detail": "container_not_ready"}}

        # Symlink /home/user -> /home/nocauser so verbatim OSWorld instructions & scripts work unchanged
        subprocess.run(["docker", "exec", "-u", "root", cname, "ln", "-sfn", "/home/nocauser", "/home/user"], check=True)
        _apply_config_steps(cname, task.get("config") or [], url_to_cached, is_post=False)

        toml_lines = [
            f'state_dir = "{state_dir}"',
            "",
            "[models.default]",
            f'model = "{model_cfg["default_model"]}"',
            f'base_url = "{model_cfg["default_url"]}"',
            f'max_output_tokens = {model_cfg["max_output_tokens"]}',
            f'context_window = {model_cfg["context_window"]}',
            'temperature = 0.0',
            f'schema_compatibility = "{model_cfg["schema_compatibility"]}"',
            "",
            "[services]",
            'base_host = "127.0.0.1"',
            f"computer_use_port = {c_port}",
            f"browser_port = {b_port}",
            f"terminal_use_port = {t_port}",
            f'ca_file = "{cert}"',
            'auth_header = "Authorization"',
            "",
            "[parser]",
            "enabled = false",
            "",
            "[limits]",
            "max_steps = 12",
            "max_substeps = 15",
            "concurrency = 1",
            "request_timeout_seconds = 120",
            f"max_model_requests = {model_cfg['max_requests']}",
        ]
        cfg_path = task_dir / "agent.toml"
        cfg_path.write_text("\n".join(toml_lines) + "\n")

        env = dict(os.environ)
        env["PYDANTIC_AI_NO_BANNER"] = "1"
        env["NOCA_AGENT_SERVICES__AUTH_TOKEN"] = token
        env["NOCA_AGENT_MODELS__DEFAULT__API_KEY"] = "local-key"

        t0 = time.perf_counter()
        timed_out = False
        out_log = task_dir / "agent_stdout.log"
        full_query = (
            task["instruction"]
            + "\n\n[Autonomous desktop execution: do not ask follow-up questions. "
            "Inspect the open desktop window or /home/user directly to locate any referenced files.]"
        )
        try:
            p = subprocess.run([
                str(NOCA_BIN), "--config", str(cfg_path), "run",
                "--task-id", tid, "--mode", "sequential", "--approve-tools",
                "--query", full_query,
            ], env=env, capture_output=True, text=True, timeout=model_cfg["task_timeout"])
            rc = p.returncode
            out_log.write_text((p.stdout or "") + "\n--- STDERR ---\n" + (p.stderr or ""))
        except subprocess.TimeoutExpired as te:
            timed_out = True
            rc = -1
            out_log.write_text((te.stdout.decode("utf-8", "ignore") if isinstance(te.stdout, bytes) else (te.stdout or "")) + "\nTIMEOUT")
        agent_s = round(time.perf_counter() - t0, 2)

        grade = _evaluate_official(cname, task, task_dir / "eval", url_to_cached)
        telem = _parse_noca_telemetry(state_dir, tid)
        passed = bool(grade["passed"])
        false_done = bool(telem["claimed_done"] and not passed)
        return {
            "id": tid,
            "osworld_id": task["id"],
            "group": task["domain"],
            "rc": rc,
            "timed_out": timed_out,
            "agent_s": agent_s,
            "total_s": round(time.perf_counter() - t_start, 2),
            "passed": passed,
            "score": grade["score"],
            "false_done": false_done,
            "grade": grade,
            "telemetry": telem,
        }
    finally:
        subprocess.run(["docker", "rm", "-f", cname], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm-name", required=True)
    ap.add_argument("--subset", default="all")
    ap.add_argument("--default-model", required=True)
    ap.add_argument("--default-url", required=True)
    ap.add_argument("--schema-compat", default="tagged_unions")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--port-base", type=int, default=48000)
    ap.add_argument("--task-timeout", type=int, default=210)
    ap.add_argument("--max-requests", type=int, default=24)
    ap.add_argument("--context-window", type=int, default=32768)
    ap.add_argument("--max-output-tokens", type=int, default=3072)
    ap.add_argument("--state-ttl-ms", type=int, default=30000)
    ap.add_argument("--power-host", default="")
    ap.add_argument("--power-gpu", type=int, default=-1)
    ap.add_argument("--power-host-2", default="")
    ap.add_argument("--power-gpu-2", type=int, default=-1)
    args = ap.parse_args()

    tasks = json.loads(MANIFEST.read_text())
    if args.subset != "all":
        tasks = [t for t in tasks if t["domain"] == args.subset or t["id"].startswith(args.subset)]

    run_dir = STUDY / "runs" / args.arm_name
    run_dir.mkdir(parents=True, exist_ok=True)
    results_jsonl = run_dir / "results.jsonl"

    model_cfg = {
        "default_model": args.default_model,
        "default_url": args.default_url,
        "schema_compatibility": args.schema_compat,
        "task_timeout": args.task_timeout,
        "max_requests": args.max_requests,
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

    slot_sem = threading.Semaphore(args.workers)
    slots = list(range(args.workers))
    slot_lock = threading.Lock()
    res_lock = threading.Lock()
    results = []
    t0 = time.perf_counter()

    def _exec(task):
        slot_sem.acquire()
        with slot_lock:
            widx = slots.pop(0)
        try:
            r = run_one(task, widx, run_dir, model_cfg, args.port_base)
            with res_lock:
                results.append(r)
                with open(results_jsonl, "a") as f:
                    f.write(json.dumps(r) + "\n")
                tag = "PASS" if r["passed"] else ("TOUT" if r["timed_out"] else "FAIL")
                fd = " [FALSE-DONE]" if r["false_done"] else ""
                print(f"[{len(results):02d}/{len(tasks):02d}] {r['id']:16s} ({r['group']:18s}) {tag} score={r['score']:.2f} t={r['agent_s']:5.1f}s req={r['telemetry']['used_requests']:2d}{fd} | {r['grade']['detail'][:60]}", flush=True)
            return r
        finally:
            with slot_lock:
                slots.append(widx)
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
    n_claimed = sum(1 for r in results if r["telemetry"]["claimed_done"])
    n_fd = sum(1 for r in results if r["false_done"])
    tot_req = sum(r["telemetry"]["used_requests"] for r in results)
    by_group = {}
    for r in results:
        g = r["group"]
        by_group.setdefault(g, {"n": 0, "passed": 0, "false_done": 0, "score_sum": 0.0})
        by_group[g]["n"] += 1
        by_group[g]["passed"] += int(r["passed"])
        by_group[g]["false_done"] += int(r["false_done"])
        by_group[g]["score_sum"] += r["score"]
    for g, v in by_group.items():
        v["mean_score"] = round(v.pop("score_sum") / v["n"], 4)

    summary = {
        "arm_name": args.arm_name,
        "suite": "osworld_public_30",
        "subset": args.subset,
        "default_model": args.default_model,
        "n_tasks": n,
        "passed": n_pass,
        "pass_rate": round(n_pass / n, 4) if n else 0.0,
        "mean_score": round(sum(r["score"] for r in results) / n, 4) if n else 0.0,
        "claimed_done": n_claimed,
        "false_done": n_fd,
        "false_done_rate_of_claimed": round(n_fd / n_claimed, 4) if n_claimed else 0.0,
        "timed_out": sum(1 for r in results if r["timed_out"]),
        "total_requests": tot_req,
        "schema_errors": sum(r["telemetry"]["schema_errors"] for r in results),
        "stale_state_errors": sum(r["telemetry"]["stale_state_errors"] for r in results),
        "wall_s": wall_s,
        "mean_task_s": round(sum(r["agent_s"] for r in results) / n, 2) if n else 0.0,
        "sec_per_request": round(sum(r["agent_s"] for r in results) / tot_req, 2) if tot_req else 0.0,
        "power": power_summary,
        "total_wh": round(total_wh, 5),
        "wh_per_passed_task": round(total_wh / n_pass, 5) if (total_wh and n_pass) else None,
        "by_group": by_group,
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    print("\n=== SUMMARY ===")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
