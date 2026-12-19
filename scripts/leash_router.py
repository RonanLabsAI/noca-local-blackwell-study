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
import json
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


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


def decide_route(
    payload: dict, mode: str, loop_window: int = 2, deep_turn: int = 8, escalate_vision: bool = False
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

    # 1b. Optional modality-aware routing: escalate pixel-grounding computer_action turns with screenshots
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
            tier, reason = decide_route(payload, mode, escalate_vision=escalate_vision)
            n_imgs = _count_images(payload.get("messages") or [])

            if tier == "weak":
                weak_status, body, ms = _forward(weak_url, weak_key, payload, weak_model)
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
                        status, body, ms2 = _forward(strong_url, strong_key, payload, strong_model)
                        ms += ms2
                        tier = "strong"
                        fb_tag = "http" if weak_status >= 400 else ("trunc" if truncated else "empty")
                        reason = f"fallback_{reason}_{fb_tag}"
            else:
                status, body, ms = _forward(strong_url, strong_key, payload, strong_model)
                fallback = False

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
    args = ap.parse_args()
    srv = start_router(
        args.port, args.mode,
        args.weak_url, args.weak_model, args.weak_key,
        args.strong_url, args.strong_model, args.strong_key,
        Path(args.log),
        escalate_vision=args.escalate_vision,
    )
    print(f"LEASH router listening on 127.0.0.1:{args.port} mode={args.mode}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
