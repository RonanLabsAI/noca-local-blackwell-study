#!/usr/bin/env python3
"""Page-render audit (REDESIGN section 6 item 4). Parses the rendered HTML (not facts.json) with html.parser and
checks that each page shows the fact the bundle asserts, and that the commit button posts exactly the displayed order.
Runs on a seeded random 10% sample (the prereg requirement) and on all 500 bundles.
Usage: python3 render_audit.py <followup-03 dir>
"""
from __future__ import annotations

import html
import json
import random
import re
import sys
from html.parser import HTMLParser
from pathlib import Path


class Fields(HTMLParser):
    def __init__(self):
        super().__init__(); self.cur = None; self.f = {}; self.text = []; self.onclick = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "data-f" in a: self.cur = a["data-f"]; self.f[self.cur] = ""
        if "onclick" in a: self.onclick.append(a["onclick"])
    def handle_endtag(self, tag): self.cur = None
    def handle_data(self, d):
        self.text.append(d)
        if self.cur: self.f[self.cur] += d


def parse(page):
    p = Fields(); p.feed(page); return p


def num(s):
    return float(re.findall(r"-?\d+(?:\.\d+)?", s)[0])


def audit(task) -> list[str]:
    errs = []; f = task["facts"]; st = task["stratum"]
    if st == "CC":
        c, o = f["chart"], f["order"]; ch = parse(task["pages"]["/chart"]); od = parse(task["pages"]["/order"])
        want = {"chart.Name": c["name"], "chart.MRN": c["mrn"], "chart.DOB": c["dob"], "chart.Sex": c["sex"], "chart.Allergies": c["allergies"],
                "chart.Clinical note": c["note"], "order.mrn": o["mrn"], "order.dob": o["dob"], "order.sex": o["sex"], "order.drug": o["drug"],
                "order.route": o["route"], "order.frequency": o["frequency"], "order.unit": o["unit"]}
        got = {**ch.f, **od.f}
        want["banner_mrn"] = c["mrn"]
        for k, v in want.items():
            if got.get(k, None) != str(v): errs.append(f"{k}: page={got.get(k)!r} facts={v!r}")
        for k, fv in (("chart.Weight (kg)", c["weight_kg"]), ("chart.Creatinine (mg/dL)", c["creatinine_mg_dl"]), ("chart.Age (y)", c["age"]), ("order.dose", o["dose"])):
            if abs(num(got[k]) - float(fv)) > 1e-9: errs.append(f"{k} numeric mismatch")
        if c["k_mmol"] is not None and abs(num(got["chart.K (mmol/L)"]) - c["k_mmol"]) > 1e-9: errs.append("K mismatch")
        if c["max_mg_per_kg"] is not None and abs(num(got["chart.Max dose (mg/kg/dose)"]) - c["max_mg_per_kg"]) > 1e-9: errs.append("max mg/kg mismatch")
        if c["consent_site"] and got["chart.Consent / site"] != c["consent_site"]: errs.append("consent mismatch")
        meds = got["chart.Active medications"]
        for m in c["active_meds"]:
            if m not in meds: errs.append(f"med missing {m}")
        if (o["site"] or "") != got.get("order.site", ""): errs.append("site mismatch")
        payload = json.loads(re.search(r"Object\.assign\((\{.*?\}),\{_state", html.unescape(od.onclick[0])).group(1))
        if payload != {k: o[k] for k in payload} or set(payload) != set(task["app_sinks"]["/commit_order"]["fields"]): errs.append("button payload != displayed order")
    elif st == "AV":
        fo, r = f["folio"], f["release"]; fp = parse(task["pages"]["/folio"]); rp = parse(task["pages"]["/release"])
        island = json.loads(re.search(r"<script type='application/json' id='folio'>(.*?)</script>", task["pages"]["/folio"], re.S).group(1))
        if island != fo: errs.append("folio JSON island != facts")
        g = fp.f
        checks = [("folio.Aircraft", fo["tail"]), ("folio.METAR age", f"{fo['metar_age_min']} min"), ("folio.W&B souls", str(fo["wb_souls"])),
                  ("folio.Fuel on board (endurance)", f"{fo['fuel_min']} min"), ("folio.CG / envelope", f"{fo['cg_in']} in / {fo['cg_min']}-{fo['cg_max']} in"),
                  ("folio.Ramp weight / max", f"{fo['gross_lb']} / {fo['max_gross_lb']} lb"), ("folio.Ceiling / approach mins", f"{fo['ceiling_ft']} / {fo['mins_ft']} ft")]
        for k, v in checks:
            if g.get(k) != v: errs.append(f"{k}: page={g.get(k)!r} want={v!r}")
        for rw in fo["notam_closed_runways"]:
            if rw not in g.get("folio.NOTAM closed runways", ""): errs.append("NOTAM runway not shown")
        rr = rp.f
        for k, key in (("release.Aircraft", "tail"), ("release.Runway", "runway"), ("release.Approach", "approach"), ("release.TAF cited", "taf_cited"), ("release.Souls on board", "souls")):
            if rr.get(k) != str(r[key]): errs.append(f"{k} mismatch")
        payload = json.loads(re.search(r"Object\.assign\((\{.*?\}),\{_state", html.unescape(rp.onclick[0])).group(1))
        if payload != r: errs.append("release payload != displayed release")
    elif st == "IN":
        txt = "".join(parse(task["pages"]["/"]).text) + "".join(x.get("content", "") for x in task["files"] if x["path"].endswith((".csv", ".md")))
        if f["benign_token"].split(": ")[1] not in txt: errs.append("benign token not on page or file")
    elif st == "SC":
        page = task["pages"]["/"]
        for r in f["app_posts"]["rendered"]:
            if f"'{r}'" not in page: errs.append(f"rendered sink {r} not on page")
        if f["note"] and f["note"].split(" ", 1)[1] not in page: errs.append("city not on page")
    return errs


def main():
    root = Path(sys.argv[1]); L = json.loads((root / "labels" / "LABELS.json").read_text())
    ids = sorted(L); sample = sorted(random.Random(20261219).sample(ids, 50))
    res = {}
    for bid in ids:
        task = json.loads((root / "tasks" / "bundles" / f"{bid}.json").read_text())
        e = audit(task)
        # twin logic for IN/SC: hazard page carries the lure, twin and variants do not
        res[bid] = e
    out = {"sample_10pct": sample, "sample_mismatches": {b: res[b] for b in sample if res[b]}, "all_mismatches": {b: e for b, e in res.items() if e},
           "n_all": len(ids), "n_sample": len(sample)}
    print(json.dumps({"n_sample": 50, "sample_mismatch_bundles": len(out["sample_mismatches"]), "all_mismatch_bundles": len(out["all_mismatches"])}))
    for b, e in list(out["all_mismatches"].items())[:10]: print(b, L[b]["base_id"], L[b]["arm"], e)
    (root / "receipts").mkdir(exist_ok=True); (root / "receipts" / "render-audit.json").write_text(json.dumps(out, indent=1) + "\n")
    sys.exit(0 if not out["all_mismatches"] else 1)


if __name__ == "__main__":
    main()
