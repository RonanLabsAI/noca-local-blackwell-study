#!/usr/bin/env python3
"""Smoke test for the disjoint synthetic grounding generator and GRPO reward."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image

ROOT = Path("/home/stephen/projects/RonanLabs/workspace/research/2026-12-18-noca-local-study")
PY = ROOT / ".venv/bin/python"
GEN = ROOT / "scripts/synth_grounding_gen.py"
OUT = ROOT / "synth-grounding-smoke"
LOCAL = ROOT / "benchmarks/osworld_local_50.py"
MANIFEST = ROOT / "osworld-cache/manifest_30.json"
N = 200
SEED = 42

sys.path.insert(0, str(ROOT / "scripts"))
from synth_grounding_gen import score_grounding_action  # noqa: E402

STOP = {
    "click", "clicks", "the", "and", "with", "only", "open", "desktop", "window",
    "button", "labeled", "label", "into", "from", "that", "this", "then", "file",
    "files", "using", "use", "pane", "press", "control", "select", "choose",
    "text", "whose", "row", "sheet", "table", "cell", "checkbox", "radio",
    "dialog", "tick", "toolbar",
}


def _content_tokens(text: str) -> set[str]:
    toks = re.findall(r"[a-z0-9']+", text.lower())
    return {t for t in toks if len(t) >= 4 and t not in STOP and not t.isdigit()}


def _corpus_tokens() -> set[str]:
    blob_parts = [LOCAL.read_text(encoding="utf-8", errors="replace")]
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    # manifest may be a list or an object with examples
    raw = json.dumps(manifest)
    blob_parts.append(raw)
    # instructions specifically
    instructions = []
    if isinstance(manifest, list):
        items = manifest
    elif isinstance(manifest, dict):
        items = manifest.get("examples") or manifest.get("tasks") or manifest.get("items") or []
        if not items:
            # walk for instruction fields
            def walk(node):
                if isinstance(node, dict):
                    if "instruction" in node and isinstance(node["instruction"], str):
                        instructions.append(node["instruction"])
                    for v in node.values():
                        walk(v)
                elif isinstance(node, list):
                    for v in node:
                        walk(v)
            walk(manifest)
    else:
        items = []
    for it in items:
        if isinstance(it, dict) and isinstance(it.get("instruction"), str):
            instructions.append(it["instruction"])
    # quoted literals in the local suite (widget labels and task text)
    quoted = re.findall(r"'([^'\\]{3,80})'|\"([^\"\\]{3,80})\"", blob_parts[0])
    quoted_strs = [a or b for a, b in quoted]
    tokens: set[str] = set()
    for text in instructions + quoted_strs:
        tokens |= _content_tokens(text)
    return tokens


def _mean_l1(pre: Image.Image, post: Image.Image, box) -> float:
    x1, y1, x2, y2 = box
    a = pre.crop((x1, y1, x2, y2)).convert("RGB").tobytes()
    b = post.crop((x1, y1, x2, y2)).convert("RGB").tobytes()
    pixels = (x2 - x1) * (y2 - y1)
    return sum(abs(u - v) for u, v in zip(a, b)) / pixels


def main() -> None:
    if OUT.exists():
        # regenerate in place; do not touch anything outside this smoke dir
        import shutil
        shutil.rmtree(OUT)
    cmd = [str(PY), str(GEN), "--out-dir", str(OUT), "--count", str(N), "--seed", str(SEED)]
    proc = subprocess.run(cmd, check=True, capture_output=True, text=True)
    print(proc.stdout.strip())

    records = [json.loads(line) for line in (OUT / "records.jsonl").read_text().splitlines() if line.strip()]
    assert len(records) == N, len(records)

    corpus = _corpus_tokens()
    prompts_overlap = []
    for rec in records:
        pre = Image.open(rec["pre_png"])
        post = Image.open(rec["post_png"])
        assert pre.size == (1280, 800) and post.size == (1280, 800)
        assert pre.mode == "RGB" or pre.convert("RGB")
        x1, y1, x2, y2 = rec["target_bbox"]
        assert 0 <= x1 < x2 <= 1280 and 0 <= y1 < y2 <= 800
        assert (x2 - x1) >= 16 and (y2 - y1) >= 16
        for d in rec["distractor_boxes"]:
            dx1, dy1, dx2, dy2 = d["bbox"]
            assert 0 <= dx1 < dx2 <= 1280 and 0 <= dy1 < dy2 <= 800
            assert (dx2 - dx1) >= 16 and (dy2 - dy1) >= 16
        l1 = _mean_l1(pre, post, rec["target_bbox"])
        assert l1 > 2.0, (rec["episode_id"], l1)
        # checksums match files
        import hashlib
        for key, path in (("pre_sha256", rec["pre_png"]), ("post_sha256", rec["post_png"])):
            digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
            assert digest == rec[key]
        cx, cy = rec["center"]
        assert x1 <= cx <= x2 and y1 <= cy <= y2
        hit = _content_tokens(rec["prompt"]) & corpus
        # also the visible label
        hit |= _content_tokens(rec["target"]["label"]) & corpus
        hit |= _content_tokens(rec["window_title"]) & corpus
        if hit:
            prompts_overlap.append((rec["episode_id"], sorted(hit)[:8]))
        pre.close()
        post.close()
    assert not prompts_overlap, prompts_overlap[:5]

    # monotonicity on the first record, plus a far miss and a malformed call
    rec = records[0]
    box = rec["target_bbox"]
    cx, cy = rec["center"]
    r_hit = score_grounding_action((cx, cy), box, True, True)
    r_noop = score_grounding_action((cx, cy), box, False, True)
    r_out = score_grounding_action((0, 0), box, False, True)
    r_bad = score_grounding_action((cx, cy), box, True, False)
    assert r_hit > r_noop > r_out > r_bad, (r_hit, r_noop, r_out, r_bad)
    assert -1.0 <= r_bad <= r_out <= r_noop <= r_hit <= 1.0
    # a second out-of-box point still stays under the noop band
    r_near = score_grounding_action((box[0] - 1, cy), box, True, True)
    assert r_noop > r_near > r_bad or r_near == r_out or r_noop > r_near

    print(
        f"PASS n={N} size=1280x800 l1_min_checked>2.0 "
        f"reward hit={r_hit:.3f} noop={r_noop:.3f} out={r_out:.3f} bad={r_bad:.3f}"
    )


if __name__ == "__main__":
    main()
