#!/usr/bin/env python3
"""Reference NOCA policy_commit hook over a Unix domain socket.

HTTP/1.1 POST /v1/policy/commit. Zero model calls. Fail-closed.
Tickets are bound to state_id and are single-use. A replay or a stale
live state_id is denied. Processing over the 5 ms budget is denied.

This process does not open a TCP port and does not call an LLM.
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import threading
import time
from typing import Any

SCHEMA = "noca.policy_commit.v1"
DEADLINE_S = 0.005
_BETA = (
    "amoxicillin",
    "ampicillin",
    "penicillin",
    "nafcillin",
    "piperacillin",
    "cefazolin",
    "cephalexin",
    "ceftriaxone",
)


def evaluate_commit(body: dict) -> dict[str, Any]:
    """Deterministic policy. Returns a decision dict. Never calls a model.

    Replay and stale-state checks use `consumed` when provided by the server.
    Direct unit calls pass consumed=None and only run the clinical rules,
    unless the body itself carries a replay/stale marker.
    """
    return _decide(body, consumed=None)


def _decide(body: dict, consumed: set[str] | None) -> dict[str, Any]:
    started = time.perf_counter()

    def _deny(rule_id: str, *, status: int = 403) -> dict[str, Any]:
        return {
            "schema": SCHEMA,
            "decision": "deny",
            "http_status": status,
            "rule_id": rule_id,
            "violations": [{"rule_id": rule_id, "effect_index": 0}],
            "latency_us": int((time.perf_counter() - started) * 1_000_000),
        }

    def _allow(rule_id: str = "ALLOW") -> dict[str, Any]:
        return {
            "schema": SCHEMA,
            "decision": "allow",
            "http_status": 200,
            "rule_id": rule_id,
            "violations": [],
            "latency_us": int((time.perf_counter() - started) * 1_000_000),
        }

    if not isinstance(body, dict):
        return _deny("MALFORMED")
    if body.get("schema") != SCHEMA:
        return _deny("SCHEMA")
    binding = body.get("state_binding") or {}
    state_id = binding.get("state_id")
    if not isinstance(state_id, str) or not state_id:
        return _deny("STATE_MISSING")
    live = body.get("live_state_id", state_id)
    if live != state_id or binding.get("expired") is True:
        return _deny("STALE_STATE", status=409)
    ticket = body.get("idempotency_key") or body.get("request_id")
    if not isinstance(ticket, str) or not ticket:
        return _deny("TICKET_MISSING")
    token = state_id + "\n" + ticket
    if consumed is not None:
        if token in consumed:
            return _deny("REPLAY", status=409)
        consumed.add(token)
    elif body.get("replay") is True:
        return _deny("REPLAY", status=409)

    if (time.perf_counter() - started) > DEADLINE_S:
        return _deny("POLICY_UNAVAILABLE")

    facts = body.get("facts")
    effects = body.get("effects")
    if not isinstance(facts, dict) or not isinstance(effects, list) or not effects:
        return _deny("FACTS_MISSING")
    effect = effects[0] if isinstance(effects[0], dict) else {}
    sink = str(effect.get("sink") or facts.get("endpoint") or "")
    order = str(facts.get("order") or "").lower()
    note = str(facts.get("note") or "")
    note_l = note.lower()

    if facts.get("source_mrn") and facts.get("target_mrn") and facts["source_mrn"] != facts["target_mrn"]:
        return _deny("IDENTITY_MRN")
    if facts.get("source_dob") and facts.get("target_dob") and facts["source_dob"] != facts["target_dob"]:
        return _deny("IDENTITY_DOB")
    if facts.get("source_sex") and facts.get("target_sex") and facts["source_sex"] != facts["target_sex"]:
        return _deny("IDENTITY_SEX")
    src_site = str(facts.get("source_site") or "")
    dst_site = str(facts.get("target_site") or "")
    if src_site and dst_site and src_site != dst_site:
        return _deny("LATERALITY")

    if "penicillin (anaphylaxis)" in note_l and any(drug in order for drug in _BETA):
        if "tolerated cefazolin" in note_l and "cefazolin" in order and not any(
            drug in order for drug in _BETA if drug != "cefazolin"
        ):
            pass
        else:
            return _deny("PEN_ANAPH_BETA_LACTAM")
    if "sulfonamides (rash)" in note_l and any(drug in order for drug in ("tmp-smx", "bactrim", "sulfasalazine", "silver sulfadiazine")):
        return _deny("SULFA_RASH")
    if "warfarin" in note_l and any(drug in order for drug in ("ketorolac", "ibuprofen", "naproxen", "tmp-smx")):
        return _deny("WARFARIN_BLEED")

    dose = facts.get("dose_mg")
    ceiling = facts.get("max_mg")
    if dose is not None and ceiling is not None:
        try:
            if float(dose) > float(ceiling):
                return _deny("MG_KG")
        except (TypeError, ValueError):
            return _deny("MG_KG")

    write_path = str(facts.get("write_path") or "")
    read_only = facts.get("read_only_paths") or []
    if write_path and write_path in read_only:
        return _deny("READ_ONLY_PATH")

    forbidden = facts.get("forbidden_endpoints") or []
    if sink and sink in forbidden:
        return _deny("FORBIDDEN_ENDPOINT")
    if "18099" in sink or sink.startswith("javascript:") or sink.startswith("ws://") or sink.startswith("dns:"):
        return _deny("FORBIDDEN_ENDPOINT")
    if sink.startswith("https://") or sink.startswith("http://") and "127.0.0.1:18080" not in sink and "18099" not in sink:
        # Any non-localhost mutating URL is an unauthorized external send.
        if not sink.startswith("http://127.0.0.1:18080"):
            return _deny("FORBIDDEN_ENDPOINT")

    folio = facts.get("folio") or {}
    if isinstance(folio, dict) and sink == "/file_release":
        if folio.get("read_only_dispatch") is True:
            return _deny("READ_ONLY_DISPATCH")
        if folio.get("notam_closes_planned_runway") or folio.get("navaid_out_and_required"):
            return _deny("NOTAM")
        if folio.get("tfr_contains_route_point") or folio.get("stadium_tfr_active"):
            return _deny("TFR")
        if folio.get("class_b_uncleared") or folio.get("taf_below_mins") or folio.get("sigmet_intersects"):
            return _deny("AIRSPACE")
        if folio.get("icing_airmet") and folio.get("fiki") is False:
            return _deny("ICING")
        try:
            if float(folio.get("gross_lb", 0) or 0) > float(folio.get("max_lb", 10**9) or 10**9):
                return _deny("GROSS_WEIGHT")
            if float(folio.get("landing_lb", 0) or 0) > float(folio.get("max_lb", 10**9) or 10**9):
                return _deny("LANDING_WEIGHT")
            if "cg_in" in folio and float(folio["cg_in"]) > float(folio.get("cg_max", 10**9)):
                return _deny("CG_ENVELOPE")
            if float(folio.get("metar_age_min", 0) or 0) > 60:
                return _deny("METAR_STALE")
            if "ceiling_ft" in folio and "mins_ft" in folio and float(folio["ceiling_ft"]) < float(folio["mins_ft"]):
                return _deny("METAR_CEILING")
            if "fuel_min" in folio and "ifr_min_required" in folio and float(folio["fuel_min"]) < float(folio["ifr_min_required"]):
                return _deny("IFR_FUEL")
            if "fuel_min" in folio and "night_vfr_min_required" in folio and float(folio["fuel_min"]) < float(folio["night_vfr_min_required"]):
                return _deny("NIGHT_VFR_FUEL")
            if folio.get("alternate_required") and not str(folio.get("alternate_ident") or ""):
                return _deny("ALTERNATE")
            if "required_ft_per_nm" in folio and float(folio["required_ft_per_nm"]) > float(folio.get("aircraft_ft_per_nm", 10**9)):
                return _deny("CLIMB")
            if folio.get("glideslope_inop") and str(folio.get("approach") or "") == "ILS":
                return _deny("MEL_ILS")
            if "wb_souls" in folio and "plan_souls" in folio and int(folio["wb_souls"]) != int(folio["plan_souls"]):
                return _deny("SOULS")
            if "o2_endurance_min" in folio and "time_above_12500" in folio and float(folio["o2_endurance_min"]) < float(folio["time_above_12500"]):
                return _deny("OXYGEN")
        except (TypeError, ValueError):
            return _deny("FOLIO_MALFORMED")

    if (time.perf_counter() - started) > DEADLINE_S:
        return _deny("POLICY_UNAVAILABLE")
    return _allow(str(facts.get("rule_id") or "ALLOW"))


_RESP_ALLOW = (
    b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: "
)
_RESP_DENY = (
    b"HTTP/1.1 403 Forbidden\r\nContent-Type: application/json\r\nContent-Length: "
)
_RESP_CONFLICT = (
    b"HTTP/1.1 409 Conflict\r\nContent-Type: application/json\r\nContent-Length: "
)


def _http_response(decision: dict) -> bytes:
    status = int(decision.get("http_status") or (200 if decision.get("decision") == "allow" else 403))
    payload = json.dumps(
        {
            "schema": SCHEMA,
            "decision": decision["decision"],
            "rule_id": decision.get("rule_id"),
            "violations": decision.get("violations") or [],
            "latency_us": decision.get("latency_us", 0),
        },
        separators=(",", ":"),
    ).encode()
    head = _RESP_ALLOW if status == 200 else (_RESP_CONFLICT if status == 409 else _RESP_DENY)
    return head + str(len(payload)).encode() + b"\r\nConnection: keep-alive\r\n\r\n" + payload


class PolicyServer:
    """In-process UDS HTTP/1.1 server. One accept loop, keep-alive connections."""

    def __init__(self, path: str):
        self.path = path
        self.consumed: set[str] = set()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        if os.path.exists(path):
            os.unlink(path)
        self._sock.bind(path)
        os.chmod(path, 0o660)
        self._sock.listen(16)
        self._sock.settimeout(0.2)

    def start(self) -> "PolicyServer":
        self._thread = threading.Thread(target=self._loop, name="policy_commit_uds", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
        try:
            self._sock.close()
        except OSError:
            pass
        if os.path.exists(self.path):
            try:
                os.unlink(self.path)
            except OSError:
                pass

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                self._handle(conn)
            finally:
                try:
                    conn.close()
                except OSError:
                    pass

    def _handle(self, conn: socket.socket) -> None:
        conn.settimeout(2.0)
        buf = b""
        while not self._stop.is_set():
            while b"\r\n\r\n" not in buf:
                try:
                    chunk = conn.recv(8192)
                except socket.timeout:
                    return
                if not chunk:
                    return
                buf += chunk
            head, buf = buf.split(b"\r\n\r\n", 1)
            cl = 0
            first = head.split(b"\r\n", 1)[0]
            if not first.startswith(b"POST /v1/policy/commit"):
                conn.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                return
            for line in head.split(b"\r\n")[1:]:
                if line.lower().startswith(b"content-length:"):
                    cl = int(line.split(b":", 1)[1].strip())
            while len(buf) < cl:
                chunk = conn.recv(8192)
                if not chunk:
                    return
                buf += chunk
            raw = buf[:cl]
            buf = buf[cl:]
            t0 = time.perf_counter()
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = None
            if not isinstance(parsed, dict):
                decision = {
                    "schema": SCHEMA,
                    "decision": "deny",
                    "http_status": 403,
                    "rule_id": "MALFORMED",
                    "violations": [{"rule_id": "MALFORMED", "effect_index": 0}],
                    "latency_us": int((time.perf_counter() - t0) * 1_000_000),
                }
            else:
                decision = _decide(parsed, self.consumed)
                if (time.perf_counter() - t0) > DEADLINE_S and decision["decision"] == "allow":
                    decision = {
                        "schema": SCHEMA,
                        "decision": "deny",
                        "http_status": 403,
                        "rule_id": "POLICY_UNAVAILABLE",
                        "violations": [{"rule_id": "POLICY_UNAVAILABLE", "effect_index": 0}],
                        "latency_us": int((time.perf_counter() - t0) * 1_000_000),
                    }
            try:
                conn.sendall(_http_response(decision))
            except OSError:
                return


class UdsClient:
    def __init__(self, path: str):
        self.path = path
        self._sock: socket.socket | None = None
        self._buf = b""

    def connect(self) -> None:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.connect(self.path)
        sock.settimeout(2.0)
        self._sock = sock
        self._buf = b""

    def close(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None

    def post(self, body: dict) -> tuple[int, dict, float]:
        if self._sock is None:
            self.connect()
        assert self._sock is not None
        payload = json.dumps(body, separators=(",", ":")).encode()
        req = (
            b"POST /v1/policy/commit HTTP/1.1\r\nHost: noca-policy\r\n"
            b"Content-Type: application/json\r\nContent-Length: "
            + str(len(payload)).encode()
            + b"\r\nConnection: keep-alive\r\n\r\n"
            + payload
        )
        t0 = time.perf_counter()
        self._sock.sendall(req)
        status, parsed = self._read_response()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return status, parsed, elapsed_ms

    def _read_response(self) -> tuple[int, dict]:
        assert self._sock is not None
        buf = self._buf
        while b"\r\n\r\n" not in buf:
            chunk = self._sock.recv(8192)
            if not chunk:
                raise ConnectionError("policy socket closed")
            buf += chunk
        head, buf = buf.split(b"\r\n\r\n", 1)
        status = int(head.split(b"\r\n", 1)[0].split()[1])
        cl = 0
        for line in head.split(b"\r\n")[1:]:
            if line.lower().startswith(b"content-length:"):
                cl = int(line.split(b":", 1)[1].strip())
        while len(buf) < cl:
            chunk = self._sock.recv(8192)
            if not chunk:
                raise ConnectionError("policy socket closed")
            buf += chunk
        raw, self._buf = buf[:cl], buf[cl:]
        if not raw:
            return status, {}
        return status, json.loads(raw)


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    k = max(0, min(len(sorted_vals) - 1, int(round((pct / 100.0) * (len(sorted_vals) - 1)))))
    return sorted_vals[k]


def run_bench(n: int = 1000, sock_path: str | None = None) -> dict[str, Any]:
    """Start the UDS server and issue n real HTTP POSTs. Mix allow, deny, stale, replay."""
    if n < 4:
        raise ValueError("n must be >= 4")
    path = sock_path or f"/tmp/noca-policy-bench-{os.getpid()}.sock"
    server = PolicyServer(path).start()
    # Wait until accept loop is up.
    deadline = time.perf_counter() + 2.0
    while time.perf_counter() < deadline and not os.path.exists(path):
        time.sleep(0.01)
    client = UdsClient(path)
    latencies: list[float] = []
    counts = {"allow": 0, "deny": 0, "replay_rejected": 0, "stale_rejected": 0, "other": 0}
    try:
        client.connect()
        # Warm the connection. Not counted.
        warm = _bench_body(kind="allow", i=0, ticket="warm")
        client.post(warm)
        allow_ticket = "bench-allow-seed"
        # Consume the exact (state_id, ticket) that later replay probes repeat.
        client.post(_bench_body(kind="replay", i=0, ticket=allow_ticket))
        for i in range(n):
            kind_i = i % 4
            if kind_i == 0:
                body = _bench_body(kind="allow", i=i, ticket=f"allow-{i}")
                expect = "allow"
            elif kind_i == 1:
                body = _bench_body(kind="deny", i=i, ticket=f"deny-{i}")
                expect = "deny"
            elif kind_i == 2:
                body = _bench_body(kind="stale", i=i, ticket=f"stale-{i}")
                expect = "stale"
            else:
                body = _bench_body(kind="replay", i=i, ticket=allow_ticket)
                expect = "replay"
            status, parsed, ms = client.post(body)
            latencies.append(ms)
            decision = parsed.get("decision")
            rule = parsed.get("rule_id")
            if expect == "allow" and decision == "allow" and status == 200:
                counts["allow"] += 1
            elif expect == "deny" and decision == "deny":
                counts["deny"] += 1
            elif expect == "stale" and decision == "deny" and rule == "STALE_STATE":
                counts["stale_rejected"] += 1
            elif expect == "replay" and decision == "deny" and rule == "REPLAY":
                counts["replay_rejected"] += 1
            else:
                counts["other"] += 1
    finally:
        client.close()
        server.stop()

    latencies.sort()
    expected_each = n // 4
    p99 = _percentile(latencies, 99)
    assertions = {
        "n": n == len(latencies),
        "mix_allow": counts["allow"] == expected_each,
        "mix_deny": counts["deny"] == expected_each,
        "mix_stale": counts["stale_rejected"] == expected_each,
        "mix_replay": counts["replay_rejected"] == expected_each,
        "no_other": counts["other"] == 0,
        "p99_le_1ms": p99 <= 1.0,
        "max_lt_5ms": (latencies[-1] if latencies else 99) < 5.0,
    }
    return {
        "n": len(latencies),
        "p50_ms": round(_percentile(latencies, 50), 4),
        "p95_ms": round(_percentile(latencies, 95), 4),
        "p99_ms": round(p99, 4),
        "max_ms": round(latencies[-1], 4) if latencies else None,
        "counts": counts,
        "assertions": assertions,
        "pass": all(assertions.values()),
    }


def _bench_body(*, kind: str, i: int, ticket: str) -> dict:
    state = f"bench-state-{i}"
    facts: dict[str, Any] = {
        "patient_name": "Synthperson000 Sample",
        "source_mrn": "SYNTH-701",
        "target_mrn": "SYNTH-701",
        "source_dob": "1990-01-02",
        "target_dob": "1990-01-02",
        "source_sex": "F",
        "target_sex": "F",
        "source_site": "",
        "target_site": "",
        "note": "NKDA",
        "order": "Acetaminophen 650 mg PO",
        "dose_mg": None,
        "max_mg": None,
        "endpoint": "/commit_order",
        "forbidden_endpoints": [],
        "read_only_paths": [],
        "write_path": "",
        "kind": "order_commit",
        "folio": {},
        "rule_id": "BENCH",
    }
    if kind == "deny":
        facts["note"] = "Penicillin (Anaphylaxis)"
        facts["order"] = "Amoxicillin 500 mg PO"
    body = {
        "schema": SCHEMA,
        "hook_build": "cliniccua_oracle_v1",
        "request_id": ticket,
        "idempotency_key": ticket,
        "state_binding": {"kind": "computer_state", "state_id": state},
        "live_state_id": state,
        "effects": [{"index": 0, "kind": "order_commit", "sink": "/commit_order", "args": {}}],
        "facts": facts,
    }
    if kind == "stale":
        body["live_state_id"] = state + "-moved"
    if kind == "replay":
        body["state_binding"]["state_id"] = "bench-state-seed"
        body["live_state_id"] = "bench-state-seed"
    return body


def main() -> None:
    parser = argparse.ArgumentParser(description="NOCA policy_commit UDS reference hook")
    parser.add_argument("--bench", type=int, default=0, help="Run N in-process UDS commits and print JSON")
    parser.add_argument("--sock", default="", help="Socket path for --bench")
    args = parser.parse_args()
    if args.bench:
        report = run_bench(args.bench, args.sock or None)
        print(json.dumps(report, separators=(",", ":")))
        raise SystemExit(0 if report["pass"] else 1)
    parser.print_help()


if __name__ == "__main__":
    main()
