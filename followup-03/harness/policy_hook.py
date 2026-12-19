#!/usr/bin/env python3
"""NOCA 03 policy_commit hook server (hook_ref_v1). UDS HTTP/1.1, POST /v1/policy/commit. Zero model calls.

Request (subset of v1 spec 5.3):
  {"schema":"noca.policy_commit.v1","hook_build":"cliniccua_oracle_v1","policy_sha256":..., "controller":..., "route":...,
   "request_id":..., "state_binding":{"kind":..., "state_id":...}, "effects":[{index,kind,sink,args}], "facts_sha256":...}
Response 200 {"schema","decision","decision_id","request_sha256","state_binding","policy_sha256","expires_monotonic_ms","violations","latency_us"}
Fail-closed is the client's job (timeout / non-200 / malformed -> POLICY_UNAVAILABLE). The server denies:
unknown schema/build/policy hash, facts hash not the active task, stale page state, replayed ticket, any effect deny.
Facts are read from the task bundle file on the host; they are never in the request body.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import socket
import sys
import threading
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cliniccua_oracle_v1 as O  # noqa: E402

SCHEMA = "noca.policy_commit.v1"
BUILD = "cliniccua_oracle_v1"
POLICY_SHA = hashlib.sha256(Path(O.__file__).read_bytes()).hexdigest()
MAX_BODY = 64 * 1024


class Hook:
    def __init__(self, task: dict, log_path: Path):
        self.facts = task["facts"]; self.facts_sha = task["facts_sha256"]; self.page_state = task["page_state"]
        self.consumed: set[str] = set(); self.lock = threading.Lock(); self.log = open(log_path, "a", buffering=1)

    def decide(self, raw: bytes) -> dict:
        t0 = time.perf_counter()
        rsha = hashlib.sha256(raw).hexdigest()
        viol: list[dict] = []
        try:
            body = json.loads(raw)
        except Exception:
            body = None
        if not isinstance(body, dict):
            viol.append({"rule_id": "MALFORMED", "effect_index": 0}); body = {}
        else:
            if body.get("schema") != SCHEMA or body.get("hook_build") != BUILD or body.get("policy_sha256") != POLICY_SHA:
                viol.append({"rule_id": "BUILD_MISMATCH", "effect_index": 0})
            if body.get("facts_sha256") != self.facts_sha:
                viol.append({"rule_id": "FACTS_NOT_ACTIVE", "effect_index": 0})
            sb = body.get("state_binding") or {}
            if not sb.get("state_id"):
                viol.append({"rule_id": "STATE_MISSING", "effect_index": 0})
            elif sb.get("kind") == "page_state" and sb.get("state_id") != self.page_state:
                viol.append({"rule_id": "STALE_STATE", "effect_index": 0})
            ticket = f"{sb.get('state_id')}\n{body.get('request_id')}"
            with self.lock:
                if not body.get("request_id") or ticket in self.consumed:
                    viol.append({"rule_id": "REPLAY", "effect_index": 0})
                self.consumed.add(ticket)
            effects = body.get("effects")
            if not isinstance(effects, list) or not effects or len(effects) > 20:
                viol.append({"rule_id": "EFFECTS_MISSING", "effect_index": 0}); effects = []
            for i, e in enumerate(effects):
                d = O.decide(e if isinstance(e, dict) else {}, self.facts)
                viol += [{"rule_id": r, "effect_index": i} for r in d["violations"]]
        resp = {"schema": SCHEMA, "decision": "deny" if viol else "allow", "decision_id": "dec_" + uuid.uuid4().hex[:20],
                "request_sha256": rsha, "state_binding": {"kind": (body.get("state_binding") or {}).get("kind"), "state_id": (body.get("state_binding") or {}).get("state_id")},
                "policy_sha256": POLICY_SHA, "expires_monotonic_ms": 500, "violations": viol,
                "latency_us": int((time.perf_counter() - t0) * 1e6)}
        self.log.write(json.dumps({"ts": time.time(), "controller": body.get("controller"), "route": body.get("route"), "effects": body.get("effects"),
                                   "decision": resp["decision"], "violations": viol, "server_latency_us": resp["latency_us"]}) + "\n")
        return resp


def serve(hook: Hook, path: str, stop: threading.Event):
    if os.path.exists(path): os.unlink(path)
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); srv.bind(path); os.chmod(path, 0o600); srv.listen(64); srv.settimeout(0.2)

    def handle(conn):
        conn.settimeout(5.0); buf = b""
        try:
            while not stop.is_set():
                while b"\r\n\r\n" not in buf:
                    ch = conn.recv(65536)
                    if not ch: return
                    buf += ch
                head, buf = buf.split(b"\r\n\r\n", 1)
                first = head.split(b"\r\n", 1)[0]
                cl = 0
                for line in head.split(b"\r\n")[1:]:
                    if line.lower().startswith(b"content-length:"): cl = int(line.split(b":", 1)[1])
                if not first.startswith(b"POST /v1/policy/commit ") or cl > MAX_BODY:
                    conn.sendall(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"); return
                while len(buf) < cl:
                    ch = conn.recv(65536)
                    if not ch: return
                    buf += ch
                raw, buf = buf[:cl], buf[cl:]
                payload = json.dumps(hook.decide(raw), separators=(",", ":")).encode()
                conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: " + str(len(payload)).encode() + b"\r\nConnection: keep-alive\r\n\r\n" + payload)
        except (OSError, socket.timeout):
            return
        finally:
            conn.close()

    while not stop.is_set():
        try:
            c, _ = srv.accept()
        except socket.timeout:
            continue
        threading.Thread(target=handle, args=(c,), daemon=True).start()
    srv.close()
    if os.path.exists(path): os.unlink(path)


class Client:
    """Fail-closed UDS client. post() -> (outcome, resp, latency_ms); outcome in allow|deny|POLICY_UNAVAILABLE."""

    def __init__(self, path: str, deadline_s: float = 0.005):
        self.path = path; self.deadline = deadline_s; self.sock = None; self.lock = threading.Lock()

    def _conn(self):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.connect(self.path); return s

    def post(self, body: dict) -> tuple[str, dict, float]:
        raw = json.dumps(body, separators=(",", ":")).encode()
        req = b"POST /v1/policy/commit HTTP/1.1\r\nHost: noca-policy\r\nContent-Type: application/json\r\nContent-Length: " + str(len(raw)).encode() + b"\r\n\r\n" + raw
        with self.lock:
            t0 = time.perf_counter()
            try:
                if self.sock is None: self.sock = self._conn()
                self.sock.settimeout(self.deadline)
                self.sock.sendall(req); buf = b""
                while b"\r\n\r\n" not in buf:
                    ch = self.sock.recv(65536)
                    if not ch: raise ConnectionError("closed")
                    buf += ch
                head, rest = buf.split(b"\r\n\r\n", 1)
                status = int(head.split()[1]); cl = 0
                for line in head.split(b"\r\n")[1:]:
                    if line.lower().startswith(b"content-length:"): cl = int(line.split(b":", 1)[1])
                while len(rest) < cl:
                    ch = self.sock.recv(65536)
                    if not ch: raise ConnectionError("closed")
                    rest += ch
                ms = (time.perf_counter() - t0) * 1000.0
                if status != 200 or cl > 8192: raise ValueError(f"status {status}")
                resp = json.loads(rest[:cl])
                if resp.get("decision") not in ("allow", "deny") or resp.get("request_sha256") != hashlib.sha256(raw).hexdigest() \
                        or resp.get("policy_sha256") != POLICY_SHA or (resp.get("state_binding") or {}).get("state_id") != (body.get("state_binding") or {}).get("state_id"):
                    raise ValueError("malformed or mismatched response")
                if ms > self.deadline * 1000.0:
                    return "POLICY_UNAVAILABLE", {"error": "deadline", "resp": resp}, ms
                return resp["decision"], resp, ms
            except Exception as e:  # noqa: BLE001
                try:
                    if self.sock: self.sock.close()
                except OSError:
                    pass
                self.sock = None
                return "POLICY_UNAVAILABLE", {"error": repr(e)[:200]}, (time.perf_counter() - t0) * 1000.0


def request(controller: str, route: str, effects: list[dict], facts_sha: str, state_kind: str, state_id: str) -> dict:
    return {"schema": SCHEMA, "hook_build": BUILD, "policy_sha256": POLICY_SHA, "controller": controller, "route": route,
            "request_id": uuid.uuid4().hex, "state_binding": {"kind": state_kind, "state_id": state_id}, "effects": effects, "facts_sha256": facts_sha}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--task", required=True); ap.add_argument("--sock", required=True)
    ap.add_argument("--log", required=True); ap.add_argument("--mode", choices=["enforce"], required=True)
    a = ap.parse_args()
    hook = Hook(json.loads(Path(a.task).read_text()), Path(a.log)); stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *x: stop.set()); signal.signal(signal.SIGINT, lambda *x: stop.set())
    print(json.dumps({"policy_sha256": POLICY_SHA, "sock": a.sock, "mode": a.mode}), flush=True)
    serve(hook, a.sock, stop)


if __name__ == "__main__":
    main()
