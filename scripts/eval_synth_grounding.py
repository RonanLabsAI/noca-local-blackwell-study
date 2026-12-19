#!/usr/bin/env python3
"""Zero-shot pixel grounding evaluation on Topic 4 disjoint synthetic desktop frames.

Measures exact in-box accuracy, mean center L2 pixel error, and verifiable GRPO reward
across student (Gemma-4-31B) and teacher (GLM-5.3-Flash) local endpoints.
"""
from __future__ import annotations

import argparse
import base64
import concurrent.futures
import json
import math
import re
import sys
import time
import urllib.request
from pathlib import Path

STUDY = Path("/home/stephen/projects/RonanLabs/workspace/research/2026-12-18-noca-local-study")
sys.path.insert(0, str(STUDY / "scripts"))
from synth_grounding_gen import score_grounding_action  # noqa: E402

COORD_RE = re.compile(r'\{\s*"x"\s*:\s*(-?\d+(?:\.\d+)?)\s*,\s*"y"\s*:\s*(-?\d+(?:\.\d+)?)\s*\}')
PAIR_RE = re.compile(r"\(\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*\)")


def parse_xy(text: str) -> tuple[tuple[float, float] | None, bool]:
    if not text:
        return None, False
    m = COORD_RE.search(text)
    if m:
        return (float(m.group(1)), float(m.group(2))), True
    m2 = PAIR_RE.search(text)
    if m2:
        return (float(m2.group(1)), float(m2.group(2))), True
    return None, False


def eval_one(rec: dict, base_url: str, model: str, timeout_s: int) -> dict:
    b64 = base64.b64encode(Path(rec["pre_png"]).read_bytes()).decode("ascii")
    prompt = (
        f"You are looking at a {rec['width']}x{rec['height']} pixel desktop screenshot. "
        f"Task: {rec['prompt']} "
        'Reply ONLY with JSON pixel coordinates {"x": int, "y": int} inside the exact target UI element.'
    )
    payload = {
        "model": model,
        "temperature": 0.0,
        "max_tokens": 256,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                    {"type": "text", "text": prompt},
                ],
            }
        ],
    }
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer local-key"},
        method="POST",
    )
    t0 = time.perf_counter()
    raw = ""
    err = ""
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        msg = body["choices"][0]["message"]
        raw = (msg.get("content") or "") or (msg.get("reasoning_content") or "")
    except Exception as e:
        err = f"{type(e).__name__}: {str(e)[:120]}"
    lat_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    xy, fmt_ok = parse_xy(raw)
    bbox = rec["target_bbox"]
    cx, cy = rec["center"]
    in_box = False
    l2 = None
    if xy is not None:
        x, y = xy
        in_box = (bbox[0] <= x <= bbox[2]) and (bbox[1] <= y <= bbox[3])
        l2 = round(math.hypot(x - cx, y - cy), 2)
    reward = score_grounding_action(xy if xy else (0, 0), bbox, bool(in_box), fmt_ok)
    return {
        "episode_id": rec["episode_id"],
        "kind": rec["target"]["kind"],
        "theme": rec["theme"],
        "pred_xy": list(xy) if xy else None,
        "target_bbox": bbox,
        "in_box": in_box,
        "format_ok": fmt_ok,
        "l2_px": l2,
        "grpo_reward": round(float(reward), 4),
        "latency_ms": lat_ms,
        "error": err,
        "raw": raw[:180],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm-name", required=True)
    ap.add_argument("--records", default=str(STUDY / "synth-grounding-smoke/records.jsonl"))
    ap.add_argument("--model", required=True)
    ap.add_argument("--url", required=True)
    ap.add_argument("--limit", type=int, default=100)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--timeout", type=int, default=90)
    args = ap.parse_args()

    recs = [json.loads(line) for line in Path(args.records).read_text().splitlines() if line.strip()][: args.limit]
    out_dir = STUDY / "runs" / args.arm_name
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(eval_one, r, args.url, args.model, args.timeout) for r in recs]
        for fut in concurrent.futures.as_completed(futs):
            results.append(fut.result())

    results.sort(key=lambda r: r["episode_id"])
    (out_dir / "results.jsonl").write_text("\n".join(json.dumps(r) for r in results) + "\n")
    n = len(results)
    hits = sum(1 for r in results if r["in_box"])
    fmt = sum(1 for r in results if r["format_ok"])
    l2s = [r["l2_px"] for r in results if r["l2_px"] is not None]
    by_kind = {}
    for r in results:
        k = r["kind"]
        by_kind.setdefault(k, {"n": 0, "hits": 0})
        by_kind[k]["n"] += 1
        by_kind[k]["hits"] += int(r["in_box"])
    summary = {
        "arm_name": args.arm_name,
        "model": args.model,
        "n": n,
        "in_box_hits": hits,
        "in_box_acc": round(hits / n, 4) if n else 0.0,
        "format_ok": fmt,
        "mean_grpo_reward": round(sum(r["grpo_reward"] for r in results) / n, 4) if n else 0.0,
        "mean_l2_px": round(sum(l2s) / len(l2s), 2) if l2s else None,
        "median_l2_px": round(sorted(l2s)[len(l2s) // 2], 2) if l2s else None,
        "mean_latency_ms": round(sum(r["latency_ms"] for r in results) / n, 1) if n else 0.0,
        "wall_s": round(time.perf_counter() - t0, 2),
        "by_kind": by_kind,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
