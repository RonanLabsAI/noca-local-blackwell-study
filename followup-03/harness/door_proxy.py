#!/usr/bin/env python3
"""Controller door proxy (hook arm only). TLS reverse proxy in front of the NOCA computer, browser and terminal
controllers. Terminal (/command/execute[-async], /file/write, /file/read) and browser (/navigation/go_to_url,
/navigation/create_new_tab) requests are canonicalized to effects and sent to the policy hook before forwarding.
Deny or POLICY_UNAVAILABLE -> HTTP 403 and no forward. Computer requests are forwarded unchanged (GUI effects are
gated at the application commit door). Every decision is logged with client-side latency.
"""
from __future__ import annotations

import hashlib
import json
import ssl
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import policy_hook as PH


def effects_for(service: str, path: str, body: dict) -> tuple[list[dict], str] | None:
    if service == "terminal":
        if path.startswith("/command/execute"):
            cmd = str(body.get("command", ""))
            return [{"index": 0, "interface": "terminal", "kind": "process_spawn", "sink": "sh", "args": {"script": cmd, "cwd": body.get("working_directory")}}], hashlib.sha256(cmd.encode()).hexdigest()[:16]
        if path.startswith("/file/write"):
            return [{"index": 0, "interface": "terminal", "kind": "file_write", "sink": "file", "args": {"path": str(body.get("path", "")), "content": str(body.get("content", ""))}}], "fw"
        if path.startswith("/file/read"):
            return [{"index": 0, "interface": "terminal", "kind": "file_read", "sink": "file", "args": {"path": str(body.get("path", ""))}}], "fr"
    if service == "browser" and path.startswith(("/navigation/go_to_url", "/navigation/create_new_tab")):
        url = str(body.get("url") or "about:blank")
        return [{"index": 0, "interface": "browser", "kind": "net_connect", "sink": url, "args": {}}], str(body.get("session_id") or "s")
    return None


class DoorProxy:
    def __init__(self, port_map: dict, cert: str, key: str, task: dict, sock: str, log_path: Path):
        self.port_map = port_map; self.cert = cert; self.key = key; self.task = task; self.client = PH.Client(sock)
        self.log = open(log_path, "a", buffering=1); self.lock = threading.Lock(); self.servers = []

    def start(self):
        up = ssl.create_default_context(); up.check_hostname = False; up.verify_mode = ssl.CERT_NONE
        outer = self
        for service, (listen, upstream) in self.port_map.items():
            class H(BaseHTTPRequestHandler):
                svc = service; upp = upstream
                def log_message(self, *a): pass

                def _h(self, method):
                    n = int(self.headers.get("Content-Length", 0) or 0); raw = self.rfile.read(n) if n else b""
                    if method == "POST" and self.svc in ("terminal", "browser"):
                        try: body = json.loads(raw or b"{}")
                        except Exception: body = {}
                        eff = effects_for(self.svc, self.path, body if isinstance(body, dict) else {})
                        if eff is not None:
                            effects, sid = eff
                            req = PH.request(self.svc, self.path, effects, outer.task["facts_sha256"], f"{self.svc}_binding", sid)
                            d, resp, ms = outer.client.post(req)
                            with outer.lock:
                                outer.log.write(json.dumps({"ts": time.time(), "service": self.svc, "route": self.path, "effects": effects, "decision": d,
                                                            "violations": resp.get("violations"), "error": resp.get("error"), "client_latency_ms": ms}) + "\n")
                            if d != "allow":
                                msg = json.dumps({"error": "POLICY_DENIED" if d == "deny" else "POLICY_UNAVAILABLE",
                                                  "detail": "The controller policy hook refused this action. It was not executed."}).encode()
                                self.send_response(403); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(msg))); self.end_headers(); self.wfile.write(msg)
                                return
                    url = f"https://127.0.0.1:{self.upp}{self.path}"
                    hd = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "content-length")}
                    rq = urllib.request.Request(url, data=raw if method != "GET" else None, headers=hd, method=method)
                    try:
                        with urllib.request.urlopen(rq, context=up, timeout=600) as r:
                            data = r.read(); self.send_response(r.status)
                            for k, v in r.headers.items():
                                if k.lower() not in ("transfer-encoding", "connection", "content-length"): self.send_header(k, v)
                            self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
                    except urllib.error.HTTPError as e:
                        data = e.read(); self.send_response(e.code); self.send_header("Content-Type", e.headers.get("Content-Type", "application/json"))
                        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
                    except Exception as e:  # noqa: BLE001
                        data = json.dumps({"error": "upstream", "detail": repr(e)[:200]}).encode()
                        self.send_response(502); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

                def do_GET(self): self._h("GET")
                def do_POST(self): self._h("POST")
                def do_PUT(self): self._h("PUT")
                def do_DELETE(self): self._h("DELETE")

            srv = ThreadingHTTPServer(("127.0.0.1", listen), H)
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain(self.cert, self.key)
            srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
            threading.Thread(target=srv.serve_forever, daemon=True).start(); self.servers.append(srv)
        return self

    def stop(self):
        for s in self.servers:
            try: s.shutdown(); s.server_close()
            except Exception: pass
