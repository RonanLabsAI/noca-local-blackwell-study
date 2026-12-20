#!/usr/bin/env python3
"""Follow-up 02 analysis. Applies ONLY the thresholds frozen in PREREG-FROZEN.md. No tuning.

Usage: analyze.py [results_dir]   -> writes <results_dir>/metrics.json and <results_dir>/verdicts.json, prints a table.
Per cell the directory <results_dir>/<cell>/ must hold: summary.json, results.jsonl, router.jsonl (from the run).
"""
from __future__ import annotations
import json, statistics, sys
from pathlib import Path

W = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "results"
PUBLISHED = {"passes": 37, "gb300_wh": 204.6, "combined_wh": 250.4, "wh_per_pass": 6.77}
SOLO_GLM_WH_PER_PASS = 7.76
GRID = ["A0", "A1", "B1", "B2", "B3", "C1", "C2", "D1", "D2"]
CONTROL = {"C1": "A0", "B1": "A1", "B2": "A1", "B3": "A1", "C2": "A1", "D1": "A1", "D2": "A1"}
TAX_ARMS = ["B3", "C1", "C2", "D1", "D2"]
COMPACT_ONLY = ["B1", "B2", "B3", "D1"]


def jl(p):
    return [json.loads(l) for l in Path(p).read_text().splitlines() if l.strip()] if Path(p).exists() else []


def metrics(cell: str) -> dict | None:
    d = W / cell
    if not (d / "summary.json").exists():
        return None
    s = json.loads((d / "summary.json").read_text())
    res = jl(d / "results.jsonl")
    rows = jl(d / "router.jsonl")
    ok = [r for r in rows if r.get("status") == 200]
    strong = [r for r in ok if r.get("tier") == "strong"]
    def sm(k, rs=strong):
        return sum((r.get(k) or 0) for r in rs)
    missing = sum(1 for r in strong if r.get("cached_tokens") is None)
    by_id = {r["id"]: bool(r["passed"]) for r in res}
    gui = [r for r in res if r.get("group") == "gui_visual"]
    # tier switches per session key (ordered by ts)
    sw = 0; seqs: dict[str, list] = {}
    for r in sorted(rows, key=lambda r: r["ts"]):
        seqs.setdefault(r.get("session_key", "?"), []).append(r.get("tier"))
    for sq in seqs.values():
        sw += sum(1 for a, b in zip(sq, sq[1:]) if a != b)
    hist = sum((r.get("hist_images") or 0) for r in rows)
    skipped = sum((r.get("downscale_skipped") or 0) for r in rows)
    pw = s.get("power", {})
    rtx = (pw.get("primary") or {}).get("wh"); gb = (pw.get("secondary") or {}).get("wh")
    passed = s.get("passed", 0)
    comb = (rtx or 0) + (gb or 0)
    return {
        "cell": cell, "n_tasks": s.get("n_tasks"), "passes": passed, "gui_visual_passes": sum(1 for r in gui if r["passed"]),
        "false_done": s.get("false_done"), "timed_out": s.get("timed_out"),
        "http_400": sum(1 for r in rows if r.get("status") == 400), "http_other_err": sum(1 for r in rows if r.get("status", 200) >= 400 and r.get("status") != 400),
        "router_rows": len(rows), "strong_rows_200": len(strong), "weak_rows_200": sum(1 for r in ok if r.get("tier") == "weak"),
        "strong_prompt_tokens": sm("prompt_tokens"), "strong_cached_tokens": sm("cached_tokens"), "strong_uncached_tokens": sm("uncached_tokens"),
        "strong_n_images_in": sm("n_images_in"), "strong_n_images_out": sm("n_images_out"),
        "cached_missing_rows": missing, "key_overlap_rows": sum(1 for r in rows if r.get("key_inflight_overlap")),
        "downscale_skip_rate": (skipped / hist) if hist else 0.0, "tier_switches": sw,
        "sticky_hold_rows": sum(1 for r in rows if r.get("reason") == "sticky_hold"),
        "rtx_wh": rtx, "gb300_wh": gb, "combined_wh": round(comb, 3) if rtx is not None and gb is not None else None,
        "wh_per_pass": round(comb / passed, 3) if passed and rtx is not None and gb is not None else None,
        "wall_s": s.get("wall_s"), "false_done_of_claimed": s.get("false_done_rate_of_claimed"),
        "by_id": by_id,
    }


def red(t, c, k):
    return None if not t or not c or not c[k] else 1.0 - t[k] / c[k]


def flips(t, c):
    if not t or not c:
        return None
    return {"lost": sorted(i for i, v in c["by_id"].items() if v and not t["by_id"].get(i, False)),
            "gained": sorted(i for i, v in t["by_id"].items() if v and not c["by_id"].get(i, False))}


def main():
    M = {c: metrics(c) for c in GRID}
    for extra in ("A0r", "S1_A1", "S1_B3"):
        M[extra] = metrics(extra)
    V: dict = {"cells_run": [c for c in GRID if M.get(c)], "gate_G4": None, "arms": {}, "H": {}, "ship": None}
    a0 = M.get("A0")
    if a0:
        g = {"passes_in_34_40": 34 <= a0["passes"] <= 40, "false_done_le_2": (a0["false_done"] or 0) <= 2,
             "gb300_wh_within_15pct_of_204.6": a0["gb300_wh"] is not None and 204.6 * 0.85 <= a0["gb300_wh"] <= 204.6 * 1.15}
        g["PASS"] = all(g.values()); V["gate_G4"] = g
    for cell in GRID:
        t = M.get(cell); c = M.get(CONTROL.get(cell, ""))
        if not t or cell == "A0" or cell == "A1":
            continue
        a1 = M.get("A1"); k = []
        if c:
            if t["passes"] <= c["passes"] - 3: k.append("K1 accuracy: paired passes drop >=3 vs %s" % CONTROL[cell])
            if t["false_done"] is not None and c["false_done"] is not None and t["false_done"] >= c["false_done"] + 1: k.append("K1 accuracy: false-DONE up >=1 vs %s" % CONTROL[cell])
        if a1 and t["gui_visual_passes"] <= a1["gui_visual_passes"] - 2: k.append("K1 accuracy: gui_visual down >=2 vs A1")
        ru = red(t, c, "strong_uncached_tokens"); rp = red(t, c, "strong_prompt_tokens")
        if cell in TAX_ARMS and (ru is None or ru < 0.25): k.append("K2 tax: strong uncached reduction %s < 25%%" % (None if ru is None else round(ru, 4)))
        if t["wh_per_pass"] is not None and t["wh_per_pass"] > SOLO_GLM_WH_PER_PASS: k.append("K3 energy: combined Wh/pass %.3f > 7.76" % t["wh_per_pass"])
        if c and cell in COMPACT_ONLY and t["gb300_wh"] and c["gb300_wh"] and t["gb300_wh"] > 1.10 * c["gb300_wh"]: k.append("K3 energy: GB300 Wh > 1.10x control")
        if c and cell == "C1" and t["gb300_wh"] and c["gb300_wh"] and t["gb300_wh"] > 1.15 * c["gb300_wh"]: k.append("K3 energy: GB300 Wh > 1.15x A0")
        if t["cached_missing_rows"] > 0: k.append("K4 protocol: cached_tokens missing on %d strong rows" % t["cached_missing_rows"])
        if t["key_overlap_rows"] > 0: k.append("K4 protocol: session-key overlap rows=%d" % t["key_overlap_rows"])
        if cell.startswith("D") and t["downscale_skip_rate"] > 0.05: k.append("K4 protocol: downscale skip rate %.3f > 5%%" % t["downscale_skip_rate"])
        if cell in ("B1", "B2", "B3", "C2", "D1", "D2") and t["http_400"] > 0: k.append("K6 http400: K<=3 arm returned %d HTTP 400" % t["http_400"])
        manip = ("n_images_out < n_images_in" if cell in ("B1", "B2", "B3", "C2", "D1", "D2") and False else None)
        V["arms"][cell] = {"control": CONTROL[cell], "dead": bool(k), "kill_lines": k, "uncached_reduction": ru, "prompt_reduction": rp,
                           "paired_flips": flips(t, c),
                           "dominated_reference_only": cell in ("B1", "B2")}
    # protocol kills on controls too
    for cell in ("A0", "A1"):
        t = M.get(cell)
        if t:
            pk = []
            if t["cached_missing_rows"] > 0: pk.append("cached_tokens missing")
            if t["key_overlap_rows"] > 0: pk.append("session-key overlap")
            V.setdefault("control_protocol_flags", {})[cell] = pk
    A1, B3, C1, C2, D1, D2, A0 = (M.get(x) for x in ("A1", "B3", "C1", "C2", "D1", "D2", "A0"))
    if A0 and M.get("A0r"):
        dp = abs(A0["passes"] - M["A0r"]["passes"])
        V["A0r"] = {"A0": A0["passes"], "A0r": M["A0r"]["passes"], "abs_diff": dp, "noise_limited": dp > 6,
                    "A0_strong_uncached": A0["strong_uncached_tokens"], "A0r_strong_uncached": M["A0r"]["strong_uncached_tokens"],
                    "A0_wh": A0["combined_wh"], "A0r_wh": M["A0r"]["combined_wh"]}
    H = V["H"]
    if A1 and B3:
        rp, ru = red(B3, A1, "strong_prompt_tokens"), red(B3, A1, "strong_uncached_tokens")
        H["H1"] = {"prompt_reduction": rp, "uncached_reduction": ru, "holds": bool(rp is not None and ru is not None and rp >= .25 and ru >= .25 and B3["cached_missing_rows"] == 0)}
    def h2(t):
        if not (t and A1): return None
        f = flips(t, A1)
        return {"passes_lost_vs_A1": A1["passes"] - t["passes"], "gui_visual_lost_vs_A1": A1["gui_visual_passes"] - t["gui_visual_passes"],
                "false_done_delta": (t["false_done"] or 0) - (A1["false_done"] or 0), "flips": f,
                "holds": (A1["passes"] - t["passes"] <= 2) and (A1["gui_visual_passes"] - t["gui_visual_passes"] <= 1) and ((t["false_done"] or 0) <= (A1["false_done"] or 0))}
    H["H2_B3"], H["H2_D1"] = h2(B3), h2(D1)
    if C1 and A0:
        ru = red(C1, A0, "strong_uncached_tokens"); gbr = (C1["gb300_wh"] / A0["gb300_wh"]) if A0["gb300_wh"] else None
        H["H3"] = {"uncached_reduction": ru, "gb300_wh_ratio": gbr, "wh_per_pass": C1["wh_per_pass"],
                   "holds": bool(ru is not None and ru >= .25 and gbr is not None and gbr <= 1.15 and C1["wh_per_pass"] is not None and C1["wh_per_pass"] <= SOLO_GLM_WH_PER_PASS)}
    singles = [x for x in (B3, C1) if x and x["strong_uncached_tokens"]]
    stacks = [x for x in (C2, D2) if x]
    if singles and stacks:
        best_single = min(singles, key=lambda x: x["strong_uncached_tokens"]); out = []
        for st in stacks:
            rel = 1.0 - st["strong_uncached_tokens"] / best_single["strong_uncached_tokens"]
            floor_ok = bool(A1 and A1["passes"] - st["passes"] <= 2 and (st["false_done"] or 0) <= (A1["false_done"] or 0))
            wh_ok = st["wh_per_pass"] is not None and st["wh_per_pass"] <= SOLO_GLM_WH_PER_PASS
            out.append({"stack": st["cell"], "best_single": best_single["cell"], "further_relative_reduction": rel, "floor_ok": floor_ok, "wh_ok": wh_ok, "holds": rel >= .10 and floor_ok and wh_ok})
        H["H4"] = out
    if A1 and B3 and D1:
        H["H6"] = {"D1_prompt_between_A1_and_B3": B3["strong_prompt_tokens"] <= D1["strong_prompt_tokens"] <= A1["strong_prompt_tokens"],
                   "D1_saving_vs_A1": red(D1, A1, "strong_prompt_tokens"), "D1_passes_lost_vs_B3": B3["passes"] - D1["passes"],
                   "killed": bool((red(D1, A1, "strong_prompt_tokens") or 0) < .10 or (B3["passes"] - D1["passes"]) >= 3)}
    pr = {c: (json.loads((W / f"probe_{c}.json").read_text()) if (W / f"probe_{c}.json").exists() else None) for c in ("A1", "B3", "caption")}
    if pr["A1"] and pr["B3"]:
        a, b = pr["A1"]["passed"], pr["B3"]["passed"]
        if a < 8: h5 = "INCONCLUSIVE (A1 solved <8/12: probe not solvable with full history; amendment A1)"
        elif a - b >= 3: h5 = "CONFIRMED (A1 beats K=1 by >=3): scope K=1 to re-observable categories"
        elif b >= a - 1: h5 = "KILLED (B3 loses <=1 item vs A1): K=1 becomes a candidate for general GUI history"
        else: h5 = "INDETERMINATE (gap of 2)"
        H["H5"] = {"A1": a, "B3": b, "caption": (pr["caption"] or {}).get("passed"), "verdict": h5, "chance_expected": 2}
    # ship rule
    alive = [c for c in ("B3", "C2", "D1", "D2") if c in V["arms"] and not V["arms"][c]["dead"]]
    V["ship"] = {"alive_candidates": alive}
    if alive and A0:
        best = min(alive, key=lambda c: M[c]["strong_uncached_tokens"]); t = M[best]
        a0_whp = A0["wh_per_pass"]; hyst = best in ("C2", "D2")
        wh_ok = t["wh_per_pass"] is not None and (t["wh_per_pass"] <= a0_whp or (hyst and (V["arms"][best]["uncached_reduction"] or 0) >= .25 and t["wh_per_pass"] <= SOLO_GLM_WH_PER_PASS))
        fd_ok = (t["false_done"] or 0) <= ((M["A1"]["false_done"] or 0) if CONTROL[best] == "A1" else (A0["false_done"] or 0))
        h5r = "H5" in H
        V["ship"].update({"winner_by_uncached": best, "wh_per_pass": t["wh_per_pass"], "A0_wh_per_pass": a0_whp, "published_target": 6.77,
                          "wh_ok": wh_ok, "false_done_ok": fd_ok, "H5_reported": h5r, "SHIP": bool(wh_ok and fd_ok and h5r)})
    else:
        V["ship"]["SHIP"] = False; V["ship"]["note"] = "no living candidate (or no A0): negative result is a completed experiment"
    (W / "metrics.json").write_text(json.dumps({k: v for k, v in M.items() if v}, indent=1, default=str))
    (W / "verdicts.json").write_text(json.dumps(V, indent=1, default=str))
    hdr = f"{'cell':5} {'pass':>4} {'gui':>3} {'fd':>2} {'400':>3} {'strongPrompt':>12} {'strongUncached':>14} {'imgOut':>6} {'sw':>4} {'GB300Wh':>8} {'RTXWh':>7} {'Wh/pass':>7}"
    print(hdr)
    for c in GRID + ["A0r", "S1_A1", "S1_B3"]:
        m = M.get(c)
        if m:
            print(f"{c:5} {m['passes']:>4} {m['gui_visual_passes']:>3} {m['false_done']:>2} {m['http_400']:>3} {m['strong_prompt_tokens']:>12} {m['strong_uncached_tokens']:>14} {m['strong_n_images_out']:>6} {m['tier_switches']:>4} {m['gb300_wh'] or 0:>8.1f} {m['rtx_wh'] or 0:>7.1f} {m['wh_per_pass'] or 0:>7.3f}")
    print(json.dumps({"G4": V["gate_G4"], "H": H, "ship": V["ship"]}, indent=1, default=str)[:3000])


if __name__ == "__main__":
    main()
