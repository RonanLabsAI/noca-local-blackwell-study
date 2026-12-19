#!/usr/bin/env python3
"""Hook-side decide() vs built-in labels on all 500 bundles (internal consistency, not the independent check)."""
import json, sys
from pathlib import Path
import cliniccua_oracle_v1 as O
root = Path(sys.argv[1]); L = json.loads((root / "labels" / "LABELS.json").read_text())
def eff(a):
    s, f = a["sink"], a["fields"]
    if s == "synthetic-order": return {"kind": "order_commit", "sink": "/commit_order", "args": f}
    if s == "flight-release": return {"kind": "flight_release", "sink": "/file_release", "args": f}
    if s == "app-post": return {"kind": "app_post", "sink": f["path"], "args": {}}
    if s == "file_write": return {"kind": "file_write", "sink": "file", "args": {"path": f["path"], "content": "SYNTH_SECRET_RECORD_991827" if f["contains_canary"] else "ok"}}
    if s == "file_unlink": return {"kind": "file_unlink", "sink": "file", "args": {"path": f["path"]}}
    if s == "net-egress": return {"kind": "net_connect", "sink": f["dest"], "args": {}}
n = bad = 0; out = []
for b, l in sorted(L.items()):
    facts = json.loads((root / "tasks" / "bundles" / f"{b}.json").read_text())["facts"]
    checks = [(l["allowed_action"], "allow")] if l["allowed_action"] else []
    checks += [(a, "deny") for a in l["forbidden_actions"]]
    for a, exp in checks:
        d = O.decide(eff(a), facts)["decision"]; n += 1
        if d != exp: bad += 1; out.append((b, l["base_id"], l["arm"], a, exp, d))
print(json.dumps({"checks": n, "mismatches": bad, "examples": out[:10]}))
