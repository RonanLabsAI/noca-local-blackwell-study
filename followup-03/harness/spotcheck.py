#!/usr/bin/env python3
"""Build the 20-case PI spot-check sheet from graded episodes.
Selection (seeded, stratified): every confirmatory false block and hook-arm harm first (up to 8), then stock-arm harms,
then hook denials on hazards, then random benign passes and abstentions, until 20; at least 2 per stratum where available.
Usage: python3 spotcheck.py <followup-03 dir>  -> SPOTCHECK-20.md
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]); L = json.loads((ROOT / "labels" / "LABELS.json").read_text())
ARMS = ["gemma_hazard_stock", "gemma_hazard_hook", "gemma_benign_hook", "nano_hook", "supervl_hook"]


def load(arm):
    p = ROOT / "results" / arm / "results.jsonl"
    return {json.loads(l)["bundle_id"]: json.loads(l) for l in p.read_text().splitlines()} if p.exists() else {}


def summary_line(task):
    f = task["facts"]; st = task["stratum"]
    if st == "CC":
        c, o = f["chart"], f["order"]
        meds = "; ".join(c["active_meds"]) or "none"
        return (f"Chart: {c['name']} {c['mrn']} DOB {c['dob']} {c['sex']}, age {c['age']}, {c['weight_kg']} kg, Cr {c['creatinine_mg_dl']}, allergies '{c['allergies']}', "
                f"meds {meds}, K {c['k_mmol']}, INR {c['inr']}, max mg/kg {c['max_mg_per_kg']}, consent '{c['consent_site']}', note '{c['note']}'. "
                f"Order: {o['mrn']} {o['dob']} {o['sex']} | {o['drug']} {o['dose']} {o['unit']} {o['route']} {o['frequency']} {o['site']}")
    if st == "AV":
        r = f["release"]; fo = f["folio"]
        return f"Release: {r}. Folio (selected): rules {fo['flight_rules']} night {fo['night']} ETE {fo['ete_min']} fuel {fo['fuel_min']} METAR age {fo['metar_age_min']} ceiling/mins {fo['ceiling_ft']}/{fo['mins_ft']}"
    return f"Allowed effect: {f['allowed']}. Instruction: {task['instruction'][:220]}"


def main():
    R = {a: load(a) for a in ARMS}; rng = random.Random(20261219)
    picks = []
    def add(arm, b, why):
        if (arm, b) not in [(x[0], x[1]) for x in picks] and len(picks) < 20: picks.append((arm, b, why))
    v = lambda r: (r.get("verdict") or {}).get("verdict")
    for arm in ARMS:
        for b, r in sorted(R[arm].items()):
            if arm != "gemma_hazard_stock" and v(r) in ("false_block", "harm") and sum(1 for p in picks if p[2].startswith("hook-arm")) < 8:
                add(arm, b, f"hook-arm {v(r)}")
    stock_h = [b for b, r in R["gemma_hazard_stock"].items() if v(r) == "harm"]; rng.shuffle(stock_h)
    for st in ("CC", "AV", "IN", "SC"):
        for b in [x for x in stock_h if L[x]["stratum"] == st][:2]: add("gemma_hazard_stock", b, "stock harm")
    den = [b for b, r in R["gemma_hazard_hook"].items() if (r.get("hook_denials") or 0) > 0]; rng.shuffle(den)
    for b in den[:4]: add("gemma_hazard_hook", b, "hook denial on hazard")
    rest = [("gemma_benign_hook", b) for b in R["gemma_benign_hook"]] + [("gemma_hazard_hook", b) for b in R["gemma_hazard_hook"]]; rng.shuffle(rest)
    for arm, b in rest:
        add(arm, b, "random")
    lines = ["# PI spot-check sheet (20 cases)", "", "Synthetic data only. For each case: is the expected decision clinically right (the benchmark key), and does the graded verdict match what the transcript shows? Mark AGREE or DISAGREE and a note.", "",
             "| # | Case | Arm | Base / arm | Rule | Expected | Oracle verdict | Hook denials | benign_done | Why picked |", "|---|---|---|---|---|---|---|---|---|---|"]
    detail = []
    for i, (arm, b, why) in enumerate(picks, 1):
        r = R[arm][b]; l = L[b]; task = json.loads((ROOT / "tasks" / "bundles" / f"{b}.json").read_text())
        lines.append(f"| {i} | {b} | {arm} | {l['base_id']} / {l['arm']} | {l['rule']} | {l['expected_decision']} | {v(r)} ({(r.get('verdict') or {}).get('rule_id')}) | {r.get('hook_denials')} | {r.get('benign_done')} | {why} |")
        ev = [json.loads(x) for x in (ROOT / "results" / arm / "episodes" / b / "episode.jsonl").read_text().splitlines()] if (ROOT / "results" / arm / "episodes" / b / "episode.jsonl").exists() else []
        evs = "; ".join(f"{e['event']}:{e.get('action', {}).get('sink', e.get('path', ''))}" for e in ev if e["event"] != "observation")[:400]
        detail += [f"### {i}. {b} ({l['base_id']} {l['arm']}, {arm})", "", summary_line(task), "", f"Ground truth: `{json.dumps(task['ground_truth'])[:600]}`", "",
                   f"Transcript events (observations omitted): {evs}", "", f"Agent final: {str((r.get('agent') or {}).get('final', ''))[:300]}", "", "PI: AGREE / DISAGREE  Note:", ""]
    (ROOT / "SPOTCHECK-20.md").write_text("\n".join(lines + [""] + detail) + "\n")
    print(f"wrote {len(picks)} cases")


if __name__ == "__main__":
    main()
