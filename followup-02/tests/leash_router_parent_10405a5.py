#!/usr/bin/env python3
"""LEASH + CANDID On-Prem Weak-to-Strong Escalation Router (OpenAI-compatible HTTP proxy).

Sits between NVIDIA NOCA (`noca-agent`) and local Blackwell serving endpoints:
  - Weak tier:   DGX Spark 2 (GB10, Qwen4-35B-A3B via LiteLLM :4000)
  - Strong tier: Station RTX PRO 6000 / GB300 (Nemotron / Qwen3.8 / Gemma4 / GLM-5.3)

Escalation triggers (training-free, zero hacks to NOCA core):
  1. error_feedback: latest tool message reports validation error, stale state_id, or failure
  2. candid_loop:    last two assistant tool calls repeated identical name+args
  3. high_stakes:    planner/assessor/completion role or deep turn (>= 8 assistant turns)
  4. weak_fallback:  weak model returned finish_reason=length or empty/error -> retry on strong
"""
from __future__ import annotations

import argparse
import base64
import copy
import io
import json
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    from PIL import Image, ImageChops, ImageStat
except Exception:
    Image = ImageChops = ImageStat = None


def _extract_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(item.get("text", ""))
        return "\n".join(parts)
    return ""


def _count_images(messages: list[dict]) -> int:
    n = 0
    for m in messages:
        c = m.get("content")
        if isinstance(c, list):
            for item in c:
                if isinstance(item, dict) and item.get("type") in ("image_url", "input_image"):
                    n += 1
    return n


def _compact_history_images(payload: dict, max_images: int) -> tuple[dict, int]:
    """Keep only the most recent `max_images` image_url parts across all messages."""
    if max_images <= 0:
        return payload, 0
    msgs = payload.get("messages") or []
    coords = []
    for mi, m in enumerate(msgs):
        c = m.get("content")
        if isinstance(c, list):
            for pi, part in enumerate(c):
                if isinstance(part, dict) and part.get("type") in ("image_url", "input_image"):
                    coords.append((mi, pi))
    if len(coords) <= max_images:
        return payload, 0
    drop_set = set(coords[:-max_images])
    out = copy.deepcopy(payload)
    for mi, pi in drop_set:
        out["messages"][mi]["content"][pi] = {
            "type": "text",
            "text": "[Earlier desktop screenshot compacted to reduce vision KV prefill overhead]",
        }
    return out, len(drop_set)


def _decode_last_two_images(messages: list[dict]):
    if Image is None:
        return None, None
    b64s = []
    for m in messages:
        c = m.get("content")
        if isinstance(c, list):
            for part in c:
                if isinstance(part, dict) and part.get("type") == "image_url":
                    u = (part.get("image_url") or {}).get("url", "")
                    if "base64," in u:
                        b64s.append(u.split("base64,", 1)[1])
    if len(b64s) < 2:
        return None, None
    try:
        im1 = Image.open(io.BytesIO(base64.b64decode(b64s[-2]))).convert("L")
        im2 = Image.open(io.BytesIO(base64.b64decode(b64s[-1]))).convert("L")
        return im1, im2
    except Exception:
        return None, None


def _visual_diff_check(messages: list[dict]) -> tuple[str, str] | None:
    """Topic 1: Inspect last computer_action tool outcome & post-click pixel diff.

    Returns ("strong", reason) on geometry drift or silent no-effect click (`visual_noop`),
    or None if click produced a real visual change (keep on RTX PRO 6000 sidecar).
    """
    last_call = None
    last_tool_txt = ""
    for i in range(len(messages) - 1, -1, -1):
        m = messages[i]
        if m.get("role") == "assistant" and m.get("tool_calls"):
            for tc in m["tool_calls"]:
                fn = (tc.get("function") or {}).get("name", "")
                if "computer_action" in fn:
                    last_call = tc
                    # Gather subsequent tool messages
                    for j in range(i + 1, len(messages)):
                        if messages[j].get("role") == "tool":
                            last_tool_txt += "\n" + _extract_text(messages[j].get("content"))
                    break
            if last_call:
                break
    if not last_call:
        return None

    low_tool = last_tool_txt.lower()
    if '"geometry_changed": true' in low_tool or '"geometry_changed":true' in low_tool:
        return "strong", "visual_geometry"

    # Extract click coordinate (x, y) if present for local crop L1 diff
    args_str = (last_call.get("function") or {}).get("arguments", "")
    cx = cy = None
    try:
        args = json.loads(args_str) if isinstance(args_str, str) else args_str
        for act in (args.get("actions") or []):
            if not isinstance(act, dict):
                continue
            pt = (act.get("target") or {}).get("point") if isinstance(act.get("target"), dict) else None
            if isinstance(pt, dict) and "x" in pt and "y" in pt:
                cx, cy = int(pt["x"]), int(pt["y"])
    except Exception:
        pass

    im_pre, im_post = _decode_last_two_images(messages)
    if im_pre is not None and im_post is not None:
        if im_pre.size != im_post.size:
            return "strong", "visual_geometry"
        w, h = im_pre.size
        # Mask top-right panel clock (180x48)
        diff = ImageChops.difference(im_pre, im_post)
        if w > 200 and h > 60:
            diff.paste(0, (w - 180, 0, w, 48))
        # Check local 192x192 crop around click point if available, else full screen
        if cx is not None and cy is not None:
            r = 96
            box = (max(0, cx - r), max(0, cy - r), min(w, cx + r), min(h, cy + r))
            if box[2] - box[0] >= 16 and box[3] - box[1] >= 16:
                crop_l1 = ImageStat.Stat(diff.crop(box)).mean[0]
                full_l1 = ImageStat.Stat(diff).mean[0]
                if crop_l1 < 2.5 and full_l1 < 1.0:
                    return "strong", "visual_noop"
                return None
        full_l1 = ImageStat.Stat(diff).mean[0]
        if full_l1 < 1.0:
            return "strong", "visual_noop"
    elif '"changed_regions": []' in low_tool or '"change_score": 0.0' in low_tool:
        return "strong", "visual_noop"
    return None


def decide_route(
    payload: dict,
    mode: str,
    loop_window: int = 2,
    deep_turn: int = 8,
    escalate_vision: bool = False,
    visual_diff_verify: bool = False,
) -> tuple[str, str]:
    if mode == "weak_only":
        return "weak", "mode_weak_only"
    if mode == "strong_only":
        return "strong", "mode_strong_only"

    messages = payload.get("messages") or []
    tools = payload.get("tools") or []
    tool_names = [t.get("function", {}).get("name", "") for t in tools if isinstance(t, dict)]

    # 1. Planner / Assessor detection (NOCA planner/assessor calls have no computer/browser/terminal tools or structured output)
    is_planner_or_assessor = (
        bool(payload.get("response_format"))
        or (len(tool_names) <= 2 and any("final_result" in n or "plan" in n.lower() or "assess" in n.lower() for n in tool_names))
    )
    if is_planner_or_assessor and mode == "leash":
        return "strong", "planner_or_assessor"

    # 1b. Optional unconditional modality-aware routing: escalate pixel-grounding computer_action turns with screenshots
    if escalate_vision and mode == "leash" and _count_images(messages) > 0 and any("computer" in n.lower() for n in tool_names):
        return "strong", "vision_pixel_grounding"

    # 2. Error / stale state_id feedback in most recent tool message
    if messages:
        last = messages[-1]
        last_txt = _extract_text(last.get("content")).lower()
        if last.get("role") == "tool" and any(k in last_txt for k in (
            "stale", "validation", "error", "invalid", "failed", "retry", "exception", "rejected", "not found"
        )):
            return "strong", "tool_error_or_stale"

    # 2b. Optional Topic 1: Visual-change-verified adaptive escalation (escalate only on silent no-op click or geometry drift)
    if visual_diff_verify and mode == "leash" and any("computer" in n.lower() for n in tool_names):
        vdec = _visual_diff_check(messages)
        if vdec is not None:
            return vdec

    # 3. CANDID loop detection: identical consecutive tool calls
    asst_calls = []
    for m in messages:
        if m.get("role") == "assistant" and m.get("tool_calls"):
            sig = json.dumps([
                (tc.get("function", {}).get("name"), tc.get("function", {}).get("arguments"))
                for tc in m["tool_calls"]
            ], sort_keys=True)
            asst_calls.append(sig)
    if len(asst_calls) >= loop_window and len(set(asst_calls[-loop_window:])) == 1:
        return "strong", "candid_action_loop"

    # 4. Deep horizon stall escalation
    if len(asst_calls) >= deep_turn:
        return "strong", "deep_horizon_turn"

    return "weak", "default_weak_actor"


def _forward(url: str, api_key: str, payload: dict, target_model: str, timeout_s: int = 180) -> tuple[int, dict, float]:
    out_payload = dict(payload)
    out_payload["model"] = target_model
    # Ensure non-streaming or preserve requested streaming cleanly
    data = json.dumps(out_payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    t0 = time.perf_counter()
    req = urllib.request.Request(f"{url.rstrip('/')}/chat/completions", data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = resp.read().decode("utf-8", "replace")
            dt = (time.perf_counter() - t0) * 1000.0
            return resp.status, json.loads(raw), dt
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        dt = (time.perf_counter() - t0) * 1000.0
        try:
            body = json.loads(raw)
        except Exception:
            body = {"error": {"message": raw[:500]}}
        return e.code, body, dt
    except Exception as e:
        dt = (time.perf_counter() - t0) * 1000.0
        return 502, {"error": {"message": str(e)}}, dt


def _rescale_point_dict(obj, width: int, height: int) -> int:
    """Recursively rescale [0..1000] normalized point coords to capture_px WxH."""
    changed = 0
    if isinstance(obj, dict):
        if "x" in obj and "y" in obj and obj.get("space", "capture_px") in ("capture_px", "desktop_px", "display_px", "model_px"):
            try:
                xv = float(obj["x"])
                yv = float(obj["y"])
                if 0.0 <= xv <= 1000.0 and 0.0 <= yv <= 1000.0:
                    obj["x"] = int(round(xv * width / 1000.0))
                    obj["y"] = int(round(yv * height / 1000.0))
                    changed += 1
            except (TypeError, ValueError):
                pass
        for v in obj.values():
            changed += _rescale_point_dict(v, width, height)
    elif isinstance(obj, list):
        for item in obj:
            changed += _rescale_point_dict(item, width, height)
    return changed


def _rescale_response_coords_1000(body: dict, width: int, height: int) -> int:
    """Rewrite weak-tier computer_action tool call coordinates from [0..1000] to WxH."""
    if not isinstance(body, dict) or width <= 0 or height <= 0:
        return 0
    total = 0
    for choice in body.get("choices") or []:
        msg = choice.get("message") or {}
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") or {}
            if fn.get("name") != "computer_action":
                continue
            raw_args = fn.get("arguments")
            if isinstance(raw_args, str):
                try:
                    parsed = json.loads(raw_args)
                except Exception:
                    continue
                n = _rescale_point_dict(parsed, width, height)
                if n > 0:
                    fn["arguments"] = json.dumps(parsed)
                    total += n
            elif isinstance(raw_args, dict):
                total += _rescale_point_dict(raw_args, width, height)
    return total


def start_router(
    port: int,
    mode: str,
    weak_url: str,
    weak_model: str,
    weak_key: str,
    strong_url: str,
    strong_model: str,
    strong_key: str,
    log_path: Path,
    escalate_vision: bool = False,
    visual_diff_verify: bool = False,
    max_history_images: int = 0,
    rescale_weak_wh: tuple[int, int] = (0, 0),
):
    lock = threading.Lock()
    log_path.parent.mkdir(parents=True, exist_ok=True)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path in ("/health", "/v1/models"):
                body = json.dumps({"ok": True, "mode": mode, "data": [{"id": "leash-router"}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self):
            if not self.path.endswith("/chat/completions"):
                self.send_response(404)
                self.end_headers()
                return
            ln = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(ln).decode("utf-8"))
            tier, reason = decide_route(
                payload, mode, escalate_vision=escalate_vision, visual_diff_verify=visual_diff_verify
            )
            n_imgs = _count_images(payload.get("messages") or [])
            fwd_payload, compacted_imgs = _compact_history_images(payload, max_history_images)

            if tier == "weak":
                weak_status, body, ms = _forward(weak_url, weak_key, fwd_payload, weak_model)
                status = weak_status
                # Weak fallback to strong on HTTP error, truncation, or empty response
                fallback = False
                if mode == "leash":
                    choice = (body.get("choices") or [{}])[0] if isinstance(body, dict) else {}
                    msg = choice.get("message") or {}
                    empty_out = (not msg.get("content")) and (not msg.get("tool_calls"))
                    truncated = choice.get("finish_reason") == "length"
                    if weak_status >= 400 or empty_out or truncated:
                        fallback = True
                        status, body, ms2 = _forward(strong_url, strong_key, fwd_payload, strong_model)
                        ms += ms2
                        tier = "strong"
                        fb_tag = "http" if weak_status >= 400 else ("trunc" if truncated else "empty")
                        reason = f"fallback_{reason}_{fb_tag}"
            else:
                status, body, ms = _forward(strong_url, strong_key, fwd_payload, strong_model)
                fallback = False

            coords_rescaled = 0
            if tier == "weak" and rescale_weak_wh[0] > 0 and rescale_weak_wh[1] > 0:
                coords_rescaled = _rescale_response_coords_1000(body, rescale_weak_wh[0], rescale_weak_wh[1])

            usage = body.get("usage") if isinstance(body, dict) else None
            rec = {
                "ts": time.time(),
                "mode": mode,
                "tier": tier,
                "reason": reason,
                "fallback": fallback,
                "status": status,
                "latency_ms": round(ms, 1),
                "n_images": n_imgs,
                "compacted_images": compacted_imgs,
                "coords_rescaled": coords_rescaled,
                "prompt_tokens": (usage or {}).get("prompt_tokens"),
                "completion_tokens": (usage or {}).get("completion_tokens"),
            }
            with lock:
                with open(log_path, "a") as f:
                    f.write(json.dumps(rec) + "\n")

            out = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    return srv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18090)
    ap.add_argument("--mode", choices=["leash", "weak_only", "strong_only"], default="leash")
    ap.add_argument("--weak-url", required=True)
    ap.add_argument("--weak-model", required=True)
    ap.add_argument("--weak-key", default="")
    ap.add_argument("--strong-url", required=True)
    ap.add_argument("--strong-model", required=True)
    ap.add_argument("--strong-key", default="")
    ap.add_argument("--log", required=True)
    ap.add_argument("--escalate-vision", action="store_true")
    ap.add_argument("--visual-diff-verify", action="store_true")
    ap.add_argument("--max-history-images", type=int, default=0)
    ap.add_argument("--rescale-weak-coords-1000", default="", help="WxH e.g. 1280x800 to rescale weak-tier [0..1000] coords")
    args = ap.parse_args()
    rwh = (0, 0)
    if args.rescale_weak_coords_1000:
        w_s, h_s = args.rescale_weak_coords_1000.lower().split("x")
        rwh = (int(w_s), int(h_s))
    srv = start_router(
        args.port, args.mode,
        args.weak_url, args.weak_model, args.weak_key,
        args.strong_url, args.strong_model, args.strong_key,
        Path(args.log),
        escalate_vision=args.escalate_vision,
        visual_diff_verify=args.visual_diff_verify,
        max_history_images=args.max_history_images,
        rescale_weak_wh=rwh,
    )
    print(f"LEASH router listening on 127.0.0.1:{args.port} mode={args.mode}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
