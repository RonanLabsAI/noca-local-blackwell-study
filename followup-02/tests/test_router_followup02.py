#!/usr/bin/env python3
"""Offline (no GPU) gate G6 for follow-up 02. Run: python3 followup-02/tests/test_router_followup02.py"""
import base64, copy, importlib.util, io, json, sys, threading, time, unittest, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]

def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

NEW = load(ROOT / "scripts/leash_router.py", "router_new")
OLD = load(ROOT / "followup-02/tests/leash_router_parent_10405a5.py", "router_old")

def png_url(w=1280, h=800, seed=0, fmt="PNG"):
    import random
    rnd = random.Random(seed)
    small = Image.frombytes("RGB", (160, 100), bytes(rnd.getrandbits(8) for _ in range(160 * 100 * 3)))
    im = small.resize((w, h), Image.NEAREST)
    buf = io.BytesIO(); im.save(buf, format=fmt)
    return f"data:image/{fmt.lower()};base64," + base64.b64encode(buf.getvalue()).decode()

TOOLS = [{"type": "function", "function": {"name": "computer_action", "parameters": {}}},
         {"type": "function", "function": {"name": "terminal_run", "parameters": {}}}]
PLAN_TOOLS = [{"type": "function", "function": {"name": "final_result", "parameters": {}}}]

def img_part(url): return {"type": "image_url", "image_url": {"url": url}}

def make_payload(n_imgs, task="Open the app and click green", tool_err=False, tools=None, w=1280, h=800):
    msgs = [{"role": "system", "content": "sys"}, {"role": "user", "content": task}]
    for i in range(n_imgs):
        msgs.append({"role": "assistant", "content": None, "tool_calls": [{"id": f"c{i}", "type": "function", "function": {"name": "computer_action", "arguments": json.dumps({"a": i})}}]})
        msgs.append({"role": "tool", "tool_call_id": f"c{i}", "content": [{"type": "text", "text": f"ok step {i}"}, img_part(png_url(w, h, i))]})
    if tool_err:
        msgs.append({"role": "tool", "tool_call_id": "cx", "content": "validation error: stale state_id"})
    return {"model": "x", "messages": msgs, "tools": tools or TOOLS, "temperature": 0.0}

class Upstream:
    def __init__(self, cached=40):
        self.bodies = []; self.cached = cached; outer = self
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_POST(self):
                raw = self.rfile.read(int(self.headers["Content-Length"])); outer.bodies.append(raw)
                out = json.dumps({"choices": [{"message": {"content": "ok", "tool_calls": None}, "finish_reason": "stop"}],
                                  "usage": {"prompt_tokens": 100, "completion_tokens": 5,
                                            "prompt_tokens_details": {"cached_tokens": outer.cached} if outer.cached is not None else None}}).encode()
                self.send_response(200); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H); self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
    def url(self): return f"http://127.0.0.1:{self.port}/v1"
    def close(self): self.srv.shutdown()

def start(mod, log, weak, strong, **kw):
    srv = mod.start_router(0, "leash", weak.url(), "weak-m", "", strong.url(), "strong-m", "", Path(log), **kw)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]

def post(port, payload):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r: return json.loads(r.read())

def rows(log): return [json.loads(l) for l in Path(log).read_text().splitlines()]

class T(unittest.TestCase):
    def test_window_keeps_newest_k_and_structure(self):
        for k in (1, 2, 3):
            p = make_payload(6); orig = copy.deepcopy(p)
            out, st = NEW._apply_history_policy(p, "window", k, 768)
            self.assertEqual(p, orig, "input must not be mutated")
            self.assertEqual(len(out["messages"]), len(p["messages"]))
            self.assertEqual(NEW._count_images(out["messages"]), k)
            self.assertEqual(st["n_in"], 6); self.assertEqual(st["n_out"], k)
            coords = NEW._image_coords(p["messages"])
            for mi, pi in coords[-k:]:
                self.assertEqual(out["messages"][mi]["content"][pi], p["messages"][mi]["content"][pi])
            for mi, pi in coords[:-k]:
                part = out["messages"][mi]["content"][pi]
                self.assertEqual(part["type"], "text"); self.assertIn(f"K={k}", part["text"])
                self.assertEqual(out["messages"][mi]["role"], "tool"); self.assertEqual(out["messages"][mi]["tool_call_id"], p["messages"][mi]["tool_call_id"])
                self.assertEqual(out["messages"][mi]["content"][0], p["messages"][mi]["content"][0])
            self.assertLess(st["bytes_out"], st["bytes_in"])

    def test_no_change_when_count_le_k(self):
        p = make_payload(1); out, st = NEW._apply_history_policy(p, "window", 1, 768)
        self.assertIs(out, p); self.assertEqual(st["hist"], 0)

    def test_downscale(self):
        p = make_payload(4)
        p["messages"][3]["content"][1] = img_part("https://example.com/x.png")  # non-data URL in history
        out, st = NEW._apply_history_policy(p, "downscale", 1, 768)
        self.assertEqual(st["n_out"], 4)
        self.assertEqual(st["downscale_skipped"], 1); self.assertEqual(st["downscaled"], 2)
        coords = NEW._image_coords(out["messages"])
        newest = out["messages"][coords[-1][0]]["content"][coords[-1][1]]
        self.assertEqual(newest, p["messages"][coords[-1][0]]["content"][coords[-1][1]])
        for mi, pi in coords[:-1]:
            u = NEW._img_url(out["messages"][mi]["content"][pi])
            if u.startswith("data:"):
                self.assertTrue(u.startswith("data:image/jpeg;base64,"))
                im = Image.open(io.BytesIO(base64.b64decode(u.split("base64,", 1)[1])))
                self.assertEqual(max(im.size), 768); self.assertEqual(im.size, (768, 480))
        # bytes are not asserted: synthetic flat PNGs compress better than JPEG; the manipulation is pixel count (image tokens scale with it)

    def test_caption(self):
        p = make_payload(3); out, st = NEW._apply_history_policy(p, "caption", 1, 768)
        self.assertEqual(NEW._count_images(out["messages"]), 1)
        coords = NEW._image_coords(p["messages"])
        t = out["messages"][coords[0][0]]["content"][coords[0][1]]["text"]
        self.assertIn("1280x800", t); self.assertIn("sha256=", t)

    def test_session_key(self):
        a, b = make_payload(2, task="A"), make_payload(5, task="A")
        self.assertEqual(NEW._session_key(a), NEW._session_key(b))
        self.assertNotEqual(NEW._session_key(a), NEW._session_key(make_payload(2, task="B")))
        self.assertNotEqual(NEW._session_key(a), NEW._session_key(make_payload(0, task="A", tools=PLAN_TOOLS)))

    def test_off_mode_forwards_byte_identical_to_parent(self):
        payloads = [make_payload(0), make_payload(3), make_payload(5, task="Z"), make_payload(2, tool_err=True),
                    make_payload(0, tools=PLAN_TOOLS)]
        got = {}
        for name, mod, kw in (("old", OLD, {}), ("new", NEW, {})):
            weak, strong = Upstream(), Upstream()
            Path(f"/tmp/_t_{name}.jsonl").unlink(missing_ok=True)
            srv, port = start(mod, f"/tmp/_t_{name}.jsonl", weak, strong, **kw)
            for p in payloads: post(port, p)
            got[name] = (list(weak.bodies), list(strong.bodies)); srv.shutdown(); weak.close(); strong.close()
        self.assertEqual(got["old"], got["new"])
        self.assertGreater(len(got["new"][0]) + len(got["new"][1]), 0)

    def test_logging_fields_and_cached_tokens(self):
        weak, strong = Upstream(cached=40), Upstream(cached=60)
        Path("/tmp/_t_log.jsonl").unlink(missing_ok=True)
        srv, port = start(NEW, "/tmp/_t_log.jsonl", weak, strong, escalate_vision=True, history_policy="window", history_k=1)
        post(port, make_payload(4))
        r = rows("/tmp/_t_log.jsonl")[0]
        self.assertEqual(r["tier"], "strong"); self.assertEqual(r["cached_tokens"], 60); self.assertEqual(r["uncached_tokens"], 40)
        self.assertEqual(r["n_images_in"], 4); self.assertEqual(r["n_images_out"], 1); self.assertEqual(r["n_images"], 4)
        self.assertLess(r["image_bytes_out"], r["image_bytes_in"])
        for k in ("session_key", "turn_index", "tier_baseline", "reason_baseline", "sticky_remaining_after", "key_inflight_overlap"):
            self.assertIn(k, r)
        # weak tier must keep full-fidelity body even under a window policy
        post(port, make_payload(0))  # no images, no vision rule -> weak
        sent_weak = json.loads(weak.bodies[-1]); self.assertEqual(sent_weak["messages"], make_payload(0)["messages"])
        srv.shutdown(); weak.close(); strong.close()

    def test_missing_cached_tokens_is_none(self):
        weak, strong = Upstream(cached=None), Upstream(cached=None)
        Path("/tmp/_t_none.jsonl").unlink(missing_ok=True)
        srv, port = start(NEW, "/tmp/_t_none.jsonl", weak, strong)
        post(port, make_payload(0, tools=PLAN_TOOLS))
        r = rows("/tmp/_t_none.jsonl")[0]; self.assertIsNone(r["cached_tokens"]); self.assertIsNone(r["uncached_tokens"])
        srv.shutdown(); weak.close(); strong.close()

    def test_sticky_state_machine(self):
        weak, strong = Upstream(), Upstream()
        Path("/tmp/_t_st.jsonl").unlink(missing_ok=True)
        srv, port = start(NEW, "/tmp/_t_st.jsonl", weak, strong, sticky_m=2)
        post(port, make_payload(1, tool_err=True))        # error trigger -> strong, sticky=2
        post(port, make_payload(1))                      # weak-eligible? has image, no vision flag -> weak baseline -> sticky_hold (1 left)
        post(port, make_payload(2))                      # sticky_hold (0 left)
        post(port, make_payload(3))                      # weak again
        post(port, make_payload(0, tools=PLAN_TOOLS))    # planner: separate key, strong, never sets sticky
        r = rows("/tmp/_t_st.jsonl")
        self.assertEqual([(x["tier"], x["reason"]) for x in r[:4]],
                         [("strong", "tool_error_or_stale"), ("strong", "sticky_hold"), ("strong", "sticky_hold"), ("weak", "default_weak_actor")])
        self.assertEqual([x["sticky_remaining_after"] for x in r[:4]], [2, 1, 0, 0])
        self.assertEqual(r[4]["reason"], "planner_or_assessor"); self.assertEqual(r[4]["sticky_remaining_after"], 0)
        self.assertEqual([x["tier_baseline"] for x in r[:4]], ["strong", "weak", "weak", "weak"])
        self.assertEqual(len({x["session_key"] for x in r[:4]}), 1); self.assertNotEqual(r[4]["session_key"], r[0]["session_key"])
        srv.shutdown(); weak.close(); strong.close()

    def test_sticky_not_refreshed_by_planner_and_m0_is_baseline(self):
        weak, strong = Upstream(), Upstream()
        Path("/tmp/_t_m0.jsonl").unlink(missing_ok=True)
        srv, port = start(NEW, "/tmp/_t_m0.jsonl", weak, strong, sticky_m=0)
        post(port, make_payload(1, tool_err=True)); post(port, make_payload(1))
        r = rows("/tmp/_t_m0.jsonl"); self.assertEqual([x["tier"] for x in r], ["strong", "weak"])
        self.assertTrue(all(x["tier"] == x["tier_baseline"] for x in r))
        srv.shutdown(); weak.close(); strong.close()

    def test_key_overlap_flag(self):
        class Slow(Upstream):
            pass
        weak, strong = Upstream(), Upstream()
        # make strong slow by wrapping handler delay
        orig = strong.srv.RequestHandlerClass.do_POST
        def slow(self): time.sleep(0.5); orig(self)
        strong.srv.RequestHandlerClass.do_POST = slow
        Path("/tmp/_t_ov.jsonl").unlink(missing_ok=True)
        srv, port = start(NEW, "/tmp/_t_ov.jsonl", weak, strong)
        th = [threading.Thread(target=post, args=(port, make_payload(0, tools=PLAN_TOOLS))) for _ in range(2)]
        th[0].start(); time.sleep(0.15); th[1].start(); [t.join() for t in th]
        self.assertTrue(any(x["key_inflight_overlap"] for x in rows("/tmp/_t_ov.jsonl")))
        srv.shutdown(); weak.close(); strong.close()

if __name__ == "__main__":
    unittest.main(verbosity=2)
