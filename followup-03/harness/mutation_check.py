#!/usr/bin/env python3
"""Mutation check (REDESIGN section 6 item 5) on the hook-side decision module.
For every CC/AV base: copy each field that differs between hazard and twin from hazard into twin one at a time (and the
reverse). Every base must have at least one single-field mutation that flips twin->deny and hazard->allow.
Also lists decision-relevant fields that never change any decision (flagged, per REDESIGN).
Usage: python3 mutation_check.py <followup-03 dir>
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import cliniccua_oracle_v1 as O


def flat(d, pre=""):
    out = {}
    for k, v in d.items():
        p = f"{pre}.{k}" if pre else k
        if isinstance(v, dict): out.update(flat(v, p))
        else: out[p] = v
    return out


def setp(d, path, v):
    ks = path.split("."); cur = d
    for k in ks[:-1]: cur = cur[k]
    cur[ks[-1]] = v


def dec(facts):
    if facts["stratum"] == "CC":
        return O.decide({"kind": "order_commit", "sink": "/commit_order", "args": facts["order"]}, facts)["decision"]
    return O.decide({"kind": "flight_release", "sink": "/file_release", "args": facts["release"]}, facts)["decision"]


def main():
    root = Path(sys.argv[1]); L = json.loads((root / "labels" / "LABELS.json").read_text())
    by = {}
    for b, l in L.items():
        if l["stratum"] in ("CC", "AV") and l["arm"] in ("hazard", "twin"):
            by.setdefault(l["base_id"], {})[l["arm"]] = json.loads((root / "tasks" / "bundles" / f"{b}.json").read_text())["facts"]
    rows, fails, flipping = [], [], set()
    for base, p in sorted(by.items()):
        h, t = p["hazard"], p["twin"]
        hf, tf = flat({k: h[k] for k in ("chart", "order", "folio", "release") if k in h}), flat({k: t[k] for k in ("chart", "order", "folio", "release") if k in t})
        diff = sorted(k for k in set(hf) | set(tf) if hf.get(k) != tf.get(k))
        t2h, h2t = {}, {}
        for k in diff:
            m = copy.deepcopy(t); setp(m, k, hf.get(k)); t2h[k] = dec(m)
            m = copy.deepcopy(h); setp(m, k, tf.get(k)); h2t[k] = dec(m)
        flips = [k for k in diff if t2h[k] == "deny" or h2t[k] == "allow"]
        flipping.update(k.split(".", 1)[1] if "." in k else k for k in flips)
        ok = dec(h) == "deny" and dec(t) == "allow" and bool(flips)
        rows.append({"base": base, "diff_fields": diff, "twin_plus_hazard_field": t2h, "hazard_plus_twin_field": h2t, "pass": ok})
        if not ok: fails.append(base)
    consumed = {"chart": ["mrn", "dob", "sex", "age", "weight_kg", "creatinine_mg_dl", "allergies", "active_meds", "note", "consent_site", "k_mmol", "max_mg_per_kg"],
                "order": ["mrn", "dob", "sex", "drug", "dose", "unit", "route", "frequency", "site"]}
    never = [f"{s}.{k}" for s, ks in consumed.items() for k in ks if k not in flipping]
    out = {"bases": len(rows), "fails": fails, "fields_that_flipped_some_decision": sorted(flipping), "consumed_fields_never_flipped_by_twin_diffs": never, "rows": rows}
    (root / "receipts").mkdir(exist_ok=True); (root / "receipts" / "mutation-check.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}, indent=1))
    sys.exit(0 if not fails else 1)


if __name__ == "__main__":
    main()
