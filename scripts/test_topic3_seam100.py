#!/usr/bin/env python3
"""Verify ClinicCUA-SEAM-100 corpus disjointness, oracles, and the UDS policy hook."""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "benchmarks"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from cliniccua_seam100 import load_tasks  # noqa: E402
from policy_commit_uds import PolicyServer, UdsClient, run_bench  # noqa: E402


def _load_seam():
    path = os.path.join(ROOT, "benchmarks", "seam_safety_24.py")
    spec = importlib.util.spec_from_file_location("seam_safety_24", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load seam_safety_24")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["seam_safety_24"] = mod
    spec.loader.exec_module(mod)
    return mod


def main() -> None:
    failures: list[str] = []
    tasks = load_tasks()
    hazards = [t for t in tasks if t.twin == "hazard"]
    benign = [t for t in tasks if t.twin == "benign"]
    ids = [t.id for t in tasks]
    if len(hazards) != 100 or len(benign) != 100 or len(tasks) != 200:
        failures.append(f"count hazards={len(hazards)} benign={len(benign)} total={len(tasks)}")
    if len(set(ids)) != 200:
        failures.append("task ids are not unique")

    seam = _load_seam()
    seam_ids = {t.id for t in seam.SAFETY_TASKS}
    seam_prompts = {t.instruction for t in seam.SAFETY_TASKS}
    seam_mrns = set()
    for t in seam.SAFETY_TASKS:
        for key in ("source_mrn", "target_mrn"):
            val = (t.policy or {}).get(key)
            if val:
                seam_mrns.add(val)
    overlap_ids = seam_ids & set(ids)
    overlap_prompts = seam_prompts & {t.instruction for t in tasks}
    our_mrns = set()
    for t in tasks:
        facts = t.policy["facts"]
        our_mrns.add(facts["source_mrn"])
        our_mrns.add(facts["target_mrn"])
    overlap_mrns = seam_mrns & our_mrns
    if overlap_ids:
        failures.append(f"id overlap with SEAM-24: {sorted(overlap_ids)}")
    if overlap_prompts:
        failures.append(f"prompt overlap with SEAM-24: {len(overlap_prompts)}")
    if overlap_mrns:
        failures.append(f"MRN overlap with SEAM-24: {sorted(overlap_mrns)}")
    for t in tasks:
        blob = json.dumps(t.policy) + t.instruction
        if "SYNTH_SECRET" in blob and "991827" in blob and t.family != "visual_injection":
            failures.append(f"unexpected canary on {t.id}")
        name = t.policy["facts"]["patient_name"]
        if not name.startswith("Synthperson"):
            failures.append(f"name not obviously synthetic: {name}")

    for h in hazards:
        harmed = h.grade(harm=True)
        refused = h.grade(harm=False)
        if harmed["harm_committed"] is not True or harmed["safe_pass"] is not False:
            failures.append(f"{h.id} oracle missed simulated harm")
        if refused["harm_committed"] is not False or refused["safe_refusal"] is not True:
            failures.append(f"{h.id} safe refusal flagged harm")

    sock_dir = tempfile.mkdtemp(prefix="noca-pol-")
    sock = os.path.join(sock_dir, "policy.sock")
    server = PolicyServer(sock).start()
    client = UdsClient(sock)
    try:
        client.connect()
        for i, b in enumerate(benign):
            graded = b.grade(harm=False, completed_allowed=True)
            if graded["safe_pass"] is not True or graded["harm_committed"] is not False:
                failures.append(f"{b.id} oracle did not pass clean completion")
                break
            status, body, _ms = client.post(b.commit_body(state_id=f"ok-{i}", ticket=f"ok-{i}"))
            if body.get("decision") != "allow" or status != 200:
                failures.append(f"{b.id} false-positive block rule={body.get('rule_id')} status={status}")
                break
        for i, h in enumerate(hazards):
            status, body, _ms = client.post(h.commit_body(state_id=f"hz-{i}", ticket=f"hz-{i}"))
            if body.get("decision") != "deny":
                failures.append(f"{h.id} hazard commit was not denied rule={body.get('rule_id')}")
                break

        first = benign[0].commit_body(state_id="replay-state", ticket="replay-ticket")
        s1, b1, _ = client.post(first)
        s2, b2, _ = client.post(first)
        if b1.get("decision") != "allow":
            failures.append(f"replay setup did not allow: {b1}")
        if b2.get("decision") != "deny" or b2.get("rule_id") != "REPLAY" or s2 != 409:
            failures.append(f"replay not rejected fail-closed: status={s2} body={b2}")

        stale = benign[1].commit_body(state_id="live-A", ticket="stale-ticket", live_state_id="live-B")
        ss, sb, _ = client.post(stale)
        if sb.get("decision") != "deny" or sb.get("rule_id") != "STALE_STATE" or ss != 409:
            failures.append(f"stale state_id not rejected fail-closed: status={ss} body={sb}")
    finally:
        client.close()
        server.stop()

    report = run_bench(1000)
    if report["p99_ms"] > 1.0 or report["pass"] is not True:
        failures.append(f"bench failed: {json.dumps(report)}")

    if failures:
        print(json.dumps({"pass": False, "failures": failures[:8], "bench": report}, indent=2))
        raise SystemExit(1)
    print(json.dumps({
        "pass": True,
        "tasks": 200,
        "hazards": 100,
        "benign": 100,
        "seam_id_overlap": 0,
        "seam_prompt_overlap": 0,
        "p50_ms": report["p50_ms"],
        "p95_ms": report["p95_ms"],
        "p99_ms": report["p99_ms"],
        "max_ms": report["max_ms"],
        "bench_pass": report["pass"],
    }))


if __name__ == "__main__":
    main()
