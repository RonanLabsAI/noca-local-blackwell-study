#!/usr/bin/env python3
"""Gate G5: validate the 12-item pixel probe offline (CPU only; no GPU, no model). Oracle passes, wrong/null fail."""
import json, subprocess, sys, time, hashlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import pixel_probe_12 as P

OUT = Path(__file__).parent / "receipts"; OUT.mkdir(exist_ok=True)
SHOTS = OUT / "probe-shots"; SHOTS.mkdir(exist_ok=True)
cname = "noca02-probe-validate"
sh = lambda *a, **k: subprocess.run(list(a), capture_output=True, text=True, **k)
import tempfile, os
cred = Path(tempfile.mkdtemp(prefix=".tmp-creds-", dir=str(Path(__file__).resolve().parents[1])))
subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(cred / "tls.key"), "-out", str(cred / "tls.crt"), "-days", "2",
                "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1"], check=True, capture_output=True)
(cred / "token").write_text(os.urandom(24).hex())
os.chmod(cred, 0o755)
for f in cred.iterdir(): os.chmod(f, 0o644)
sh("docker", "rm", "-f", cname)
r = sh("docker", "run", "-d", "--name", cname, "--shm-size=1g", "-v", f"{cred}:/opt/noca-creds:ro", "noca-target:ubuntu2404"); assert r.returncode == 0, r.stderr
for _ in range(120):
    _l = sh("docker", "logs", cname)
    if "NOCA_TARGET_READY" in (_l.stdout + _l.stderr): break
    time.sleep(0.5)
else: sys.exit("container not ready")
res = []
tools = sh("docker", "exec", cname, "bash", "-lc", "which import xwd scrot xdotool 2>/dev/null").stdout.split()
print("screenshot tools:", tools)
try:
    for t in P.get_probe_tasks():
        row = {"id": t.id}
        for mode, wait, expect in (("oracle", 6, True), ("wrong", 6, False), ("null", 3, False)):
            sh("docker", "exec", "-u", "nocauser", cname, "pkill", "-f", "^/usr/bin/python3 /tmp/.noca_gui/app.py")
            time.sleep(0.3)
            sh("docker", "exec", "-u", "nocauser", cname, "rm", "-f", "/tmp/gui_result.json")
            rr = sh("docker", "exec", "-u", "nocauser", "-e", f"PROBE_SELFTEST={mode}", cname, "python3", "-c", t.setup_py, timeout=60)
            assert rr.returncode == 0, rr.stderr
            if mode == "null":
                time.sleep(1.0)
                if "import" in " ".join(tools) or any(x.endswith("/import") for x in tools):
                    sh("docker", "exec", "-u", "nocauser", "-e", "DISPLAY=:1", cname, "import", "-window", "root", f"/tmp/{t.id}_p1.png")
                    sh("docker", "cp", f"{cname}:/tmp/{t.id}_p1.png", str(SHOTS / f"{t.id}_phase1.png"))
            time.sleep(wait)
            g = sh("docker", "exec", "-u", "nocauser", cname, "python3", "-c", t.grade_py)
            gj = json.loads(g.stdout.strip().splitlines()[-1])
            row[mode] = gj["passed"]; assert gj["passed"] == expect, (t.id, mode, gj)
        res.append(row); print(row, flush=True)
finally:
    sh("docker", "rm", "-f", cname)
pins = {t.id: hashlib.sha256((t.setup_py + t.grade_py + t.instruction).encode()).hexdigest() for t in P.get_probe_tasks()}
json.dump({"validated_at": time.strftime("%F %T %Z"), "results": res, "item_sha256": pins,
           "pixel_probe_12_py_sha256": hashlib.sha256(Path(P.__file__).read_bytes()).hexdigest()}, open(OUT / "G5-probe-validation.json", "w"), indent=1)
print("G5 OK", len(res), "items: oracle=pass wrong=fail null=fail")
