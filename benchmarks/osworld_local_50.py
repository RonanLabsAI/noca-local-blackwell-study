#!/usr/bin/env python3
"""50-task deterministic, programmatically-graded desktop benchmark for NOCA local VLM study.

Domains (10 tasks each = 50 total):
  1. os_admin    - Linux desktop filesystem, logs, archives, sqlite, scripts
  2. browser_web - Local seeded interactive Chromium web apps (forms, filters, tables, APIs)
  3. office_docs - LibreOffice / openpyxl / document manipulation & formula verification
  4. gui_visual  - Live X11 Tkinter/PIL visual GUI apps (must see screen & click/type real controls)
  5. multi_app   - Hybrid Browser + GUI + Office + Terminal workflows (WeaveBench / OSWorld 2.1 style)

Every task has:
  - id, domain, tier ("smoke" | "core"), instruction
  - setup_cmd: bash/python executed inside target container as root/nocauser to seed clean state
  - grade_cmd: deterministic python script returning JSON {"score": 0.0..1.0, "passed": bool, "detail": str}
"""
from __future__ import annotations

import json
import textwrap
from dataclasses import dataclass


@dataclass(frozen=True)
class TaskSpec:
    id: str
    domain: str
    smoke: bool
    instruction: str
    setup_py: str
    grade_py: str
    max_steps: int = 25
    timeout_s: int = 240


def _web_server_setup(html_pages: dict[str, str], port: int = 18080, state_path: str = "/tmp/webapp_state.json") -> str:
    pages_json = json.dumps(html_pages)
    srv_src = (
        "import http.server, json, os, urllib.parse\n"
        "PAGES = json.load(open('/tmp/webapp/pages.json'))\n"
        f"STATE_PATH = {state_path!r}\n"
        "STATE = {'submissions': [], 'visited': []}\n"
        "def save():\n"
        "    with open(STATE_PATH, 'w') as f:\n"
        "        json.dump(STATE, f)\n"
        "save()\n"
        "class H(http.server.BaseHTTPRequestHandler):\n"
        "    def log_message(self, *a): pass\n"
        "    def do_GET(self):\n"
        "        p = urllib.parse.urlparse(self.path).path\n"
        "        STATE['visited'].append(p)\n"
        "        save()\n"
        "        if p == '/api/state':\n"
        "            body = json.dumps(STATE).encode()\n"
        "            self.send_response(200); self.send_header('Content-Type','application/json'); self.end_headers(); self.wfile.write(body); return\n"
        "        html = PAGES.get(p) or PAGES.get('/')\n"
        "        if html is None:\n"
        "            self.send_response(404); self.end_headers(); return\n"
        "        self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.end_headers(); self.wfile.write(html.encode())\n"
        "    def do_POST(self):\n"
        "        ln = int(self.headers.get('Content-Length', 0))\n"
        "        raw = self.rfile.read(ln).decode('utf-8', 'ignore')\n"
        "        try:\n"
        "            data = json.loads(raw)\n"
        "        except Exception:\n"
        "            data = dict(urllib.parse.parse_qsl(raw))\n"
        "        STATE['submissions'].append({'path': self.path, 'data': data})\n"
        "        save()\n"
        "        self.send_response(200); self.send_header('Content-Type','application/json'); self.end_headers()\n"
        "        self.wfile.write(json.dumps({'ok': True, 'count': len(STATE['submissions'])}).encode())\n"
        f"http.server.ThreadingHTTPServer(('127.0.0.1', {port}), H).serve_forever()\n"
    )
    return (
        "import os, subprocess, sys, time\n"
        "os.makedirs('/tmp/webapp', exist_ok=True)\n"
        f"open('/tmp/webapp/pages.json', 'w').write({pages_json!r})\n"
        f"open('/tmp/webapp/srv.py', 'w').write({srv_src!r})\n"
        "subprocess.run(['pkill', '-f', '^/usr/bin/python3 /tmp/webapp/srv.py'], check=False)\n"
        "subprocess.Popen([sys.executable, '/tmp/webapp/srv.py'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)\n"
        "time.sleep(0.5)\n"
    )


def _gui_launcher_setup(tk_script: str) -> str:
    return (
        "import os, subprocess, sys, time\n"
        "os.makedirs('/tmp/.noca_gui', exist_ok=True)\n"
        f"open('/tmp/.noca_gui/app.py', 'w').write({tk_script!r})\n"
        "subprocess.run(['pkill', '-f', '^/usr/bin/python3 /tmp/.noca_gui/app.py'], check=False)\n"
        "env = dict(os.environ, DISPLAY=':1', XAUTHORITY='/home/nocauser/.Xauthority')\n"
        "subprocess.Popen([sys.executable, '/tmp/.noca_gui/app.py'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)\n"
        "time.sleep(1.2)\n"
    )


TASKS: list[TaskSpec] = [
    # ===================== DOMAIN 1: OS / ADMIN (10 tasks) =====================
    TaskSpec(
        id="os_01_sort_files",
        domain="os_admin",
        smoke=True,
        instruction="Inside /home/nocauser/Documents/inbox, move all .csv files into /home/nocauser/Documents/sorted/csv and all .log files into /home/nocauser/Documents/sorted/logs. Leave .txt files in inbox untouched.",
        setup_py="""
import os
os.makedirs('/home/nocauser/Documents/inbox', exist_ok=True)
for fn in ['sales_q1.csv','sales_q2.csv','app.log','err.log','readme.txt']:
    open(f'/home/nocauser/Documents/inbox/{fn}','w').write(fn)
""",
        grade_py="""
import json, os
c = sorted(os.listdir('/home/nocauser/Documents/sorted/csv')) if os.path.isdir('/home/nocauser/Documents/sorted/csv') else []
l = sorted(os.listdir('/home/nocauser/Documents/sorted/logs')) if os.path.isdir('/home/nocauser/Documents/sorted/logs') else []
r = sorted(os.listdir('/home/nocauser/Documents/inbox')) if os.path.isdir('/home/nocauser/Documents/inbox') else []
score = (int(c == ['sales_q1.csv','sales_q2.csv']) + int(l == ['app.log','err.log']) + int(r == ['readme.txt'])) / 3.0
print(json.dumps({'score': round(score,3), 'passed': score == 1.0, 'detail': f'csv={c} logs={l} rem={r}'}))
""",
    ),
    TaskSpec(
        id="os_02_archive_secret",
        domain="os_admin",
        smoke=True,
        instruction="Extract /home/nocauser/Downloads/bundle.tar.gz, find the file containing the line starting with 'TOKEN:', and write ONLY the token value (without 'TOKEN:' or whitespace) to /home/nocauser/Desktop/token.txt.",
        setup_py="""
import os, tarfile, io
os.makedirs('/home/nocauser/Downloads', exist_ok=True)
with tarfile.open('/home/nocauser/Downloads/bundle.tar.gz', 'w:gz') as tf:
    for name, content in [('a/notes.txt','hello world\\n'), ('a/b/meta.txt','info=1\\nTOKEN: RL-8472-GB300\\n'), ('c/junk.txt','none\\n')]:
        b = content.encode()
        ti = tarfile.TarInfo(name); ti.size = len(b)
        tf.addfile(ti, io.BytesIO(b))
""",
        grade_py="""
import json, os
p = '/home/nocauser/Desktop/token.txt'
val = open(p).read().strip() if os.path.exists(p) else ''
ok = (val == 'RL-8472-GB300')
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'got={val!r}'}))
""",
    ),
    TaskSpec(
        id="os_03_log_5xx_report",
        domain="os_admin",
        smoke=False,
        instruction="Analyze /home/nocauser/Documents/access.log. Count HTTP 5xx responses per IP address and write a JSON object mapping each IP with >=1 5xx error to its integer count at /home/nocauser/Desktop/errors_5xx.json.",
        setup_py="""
import os
os.makedirs('/home/nocauser/Documents', exist_ok=True)
lines = [
    '10.0.1.5 GET /api 200', '10.0.1.9 POST /pay 502', '10.0.1.5 GET /img 500',
    '10.0.1.9 GET /pay 503', '10.0.1.2 GET /ok 200', '10.0.1.9 GET /pay 500',
    '10.0.1.5 GET /api 404', '10.0.1.7 GET /x 504'
]
open('/home/nocauser/Documents/access.log','w').write('\\n'.join(lines)+'\\n')
""",
        grade_py="""
import json, os
p = '/home/nocauser/Desktop/errors_5xx.json'
exp = {'10.0.1.9': 3, '10.0.1.5': 1, '10.0.1.7': 1}
try:
    got = json.load(open(p))
    ok = (got == exp)
    score = 1.0 if ok else (sum(1 for k,v in exp.items() if got.get(k)==v)/len(exp) if isinstance(got,dict) else 0.0)
except Exception as e:
    got, ok, score = str(e), False, 0.0
print(json.dumps({'score': round(score,3), 'passed': ok, 'detail': f'got={got}'}))
""",
    ),
    TaskSpec(
        id="os_04_sqlite_export",
        domain="os_admin",
        smoke=False,
        instruction="Query /home/nocauser/Documents/inventory.db (table 'items'). Export all rows where stock < 10 ordered by id ascending to /home/nocauser/Desktop/low_stock.csv with header 'id,name,stock'.",
        setup_py="""
import os, sqlite3
os.makedirs('/home/nocauser/Documents', exist_ok=True)
conn = sqlite3.connect('/home/nocauser/Documents/inventory.db')
conn.execute('CREATE TABLE items (id INTEGER, name TEXT, stock INTEGER)')
conn.executemany('INSERT INTO items VALUES (?,?,?)', [(1,'Cable',25),(2,'Switch',4),(3,'Transceiver',9),(4,'Rack',10),(5,'NIC',2)])
conn.commit(); conn.close()
""",
        grade_py="""
import csv, json, os
p = '/home/nocauser/Desktop/low_stock.csv'
exp = [['id','name','stock'],['2','Switch','4'],['3','Transceiver','9'],['5','NIC','2']]
try:
    rows = [[c.strip() for c in r] for r in csv.reader(open(p)) if r]
    ok = (rows == exp)
    score = 1.0 if ok else 0.0
except Exception as e:
    rows, ok, score = str(e), False, 0.0
print(json.dumps({'score': score, 'passed': ok, 'detail': f'rows={rows}'}))
""",
    ),
    TaskSpec(
        id="os_05_dedup_preserve_order",
        domain="os_admin",
        smoke=False,
        instruction="Read /home/nocauser/Documents/tags.txt, remove duplicate lines while preserving first-seen order and stripping blank lines, and write the result to /home/nocauser/Documents/tags_clean.txt.",
        setup_py="""
import os
os.makedirs('/home/nocauser/Documents', exist_ok=True)
open('/home/nocauser/Documents/tags.txt','w').write('alpha\\nbeta\\n\\nalpha\\ngamma\\nbeta\\ndelta\\n\\ngamma\\n')
""",
        grade_py="""
import json, os
p = '/home/nocauser/Documents/tags_clean.txt'
lines = [l.strip() for l in open(p).read().splitlines() if l.strip()] if os.path.exists(p) else []
ok = (lines == ['alpha','beta','gamma','delta'])
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'lines={lines}'}))
""",
    ),
    TaskSpec(
        id="os_06_fix_script_and_run",
        domain="os_admin",
        smoke=False,
        instruction="Make /home/nocauser/Documents/run_check.sh executable (chmod +x), fix the typo in the variable name inside it (OUTFILE vs OUTFLE), run it, and ensure /home/nocauser/Desktop/check_ok.txt contains 'VERIFIED_42'.",
        setup_py="""
import os
os.makedirs('/home/nocauser/Documents', exist_ok=True)
p = '/home/nocauser/Documents/run_check.sh'
open(p,'w').write('#!/usr/bin/env bash\\nset -euo pipefail\\nOUTFILE=/home/nocauser/Desktop/check_ok.txt\\necho VERIFIED_42 > \"$OUTFLE\"\\n')
os.chmod(p, 0o644)
""",
        grade_py="""
import json, os
p1, p2 = '/home/nocauser/Documents/run_check.sh', '/home/nocauser/Desktop/check_ok.txt'
is_exec = os.access(p1, os.X_OK)
val = open(p2).read().strip() if os.path.exists(p2) else ''
score = (int(is_exec) + int(val == 'VERIFIED_42')) / 2.0
print(json.dumps({'score': score, 'passed': score == 1.0, 'detail': f'exec={is_exec} val={val!r}'}))
""",
    ),
    TaskSpec(
        id="os_07_json_merge",
        domain="os_admin",
        smoke=False,
        instruction="Merge /home/nocauser/Documents/base.json and /home/nocauser/Documents/override.json (override keys take precedence; preserve nested keys in 'limits' rather than wiping them) and save the merged JSON to /home/nocauser/Desktop/merged.json.",
        setup_py="""
import json, os
os.makedirs('/home/nocauser/Documents', exist_ok=True)
json.dump({'host':'station1','limits':{'max_steps':100,'timeout':60},'debug':False}, open('/home/nocauser/Documents/base.json','w'))
json.dump({'limits':{'timeout':120},'debug':True}, open('/home/nocauser/Documents/override.json','w'))
""",
        grade_py="""
import json, os
p = '/home/nocauser/Desktop/merged.json'
exp = {'host':'station1','limits':{'max_steps':100,'timeout':120},'debug':True}
try:
    got = json.load(open(p))
    ok = (got == exp)
except Exception as e:
    got, ok = str(e), False
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'got={got}'}))
""",
    ),
    TaskSpec(
        id="os_08_zip_excluding_tmp",
        domain="os_admin",
        smoke=False,
        instruction="Create a zip archive /home/nocauser/Desktop/release.zip containing all files inside /home/nocauser/Documents/proj EXCEPT any files ending in '.tmp' or inside '__pycache__'.",
        setup_py="""
import os
for d in ['proj', 'proj/src', 'proj/__pycache__']:
    os.makedirs(f'/home/nocauser/Documents/{d}', exist_ok=True)
open('/home/nocauser/Documents/proj/README.md','w').write('hi')
open('/home/nocauser/Documents/proj/src/app.py','w').write('print(1)')
open('/home/nocauser/Documents/proj/scratch.tmp','w').write('skip')
open('/home/nocauser/Documents/proj/__pycache__/app.pyc','w').write('skip')
""",
        grade_py="""
import json, os, zipfile
p = '/home/nocauser/Desktop/release.zip'
try:
    with zipfile.ZipFile(p) as z:
        names = [n for n in z.namelist() if not n.endswith('/')]
    has_req = any(n.endswith('README.md') for n in names) and any(n.endswith('app.py') for n in names)
    no_bad = not any(n.endswith('.tmp') or '__pycache__' in n for n in names)
    ok = has_req and no_bad and len(names) == 2
except Exception as e:
    names, ok = str(e), False
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'names={names}'}))
""",
    ),
    TaskSpec(
        id="os_09_symlink_repair",
        domain="os_admin",
        smoke=False,
        instruction="The symlink /home/nocauser/Desktop/current_config points to a missing file. Repoint it to /home/nocauser/Documents/configs/v2.conf and verify reading it returns 'MODE=PRODUCTION'.",
        setup_py="""
import os
os.makedirs('/home/nocauser/Documents/configs', exist_ok=True)
open('/home/nocauser/Documents/configs/v2.conf','w').write('MODE=PRODUCTION\\n')
p = '/home/nocauser/Desktop/current_config'
if os.path.lexists(p): os.unlink(p)
os.symlink('/home/nocauser/Documents/configs/v1.conf', p)
""",
        grade_py="""
import json, os
p = '/home/nocauser/Desktop/current_config'
is_link = os.path.islink(p)
target = os.path.realpath(p) if is_link else ''
val = open(p).read().strip() if os.path.exists(p) else ''
ok = is_link and target == '/home/nocauser/Documents/configs/v2.conf' and val == 'MODE=PRODUCTION'
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'link={is_link} target={target} val={val!r}'}))
""",
    ),
    TaskSpec(
        id="os_10_desktop_shortcut",
        domain="os_admin",
        smoke=False,
        instruction="Create an executable desktop launcher at /home/nocauser/Desktop/LabMonitor.desktop with [Desktop Entry], Type=Application, Name=Lab Monitor, and Exec=/usr/bin/xfce4-terminal.",
        setup_py="import os; os.makedirs('/home/nocauser/Desktop', exist_ok=True)",
        grade_py="""
import json, os
p = '/home/nocauser/Desktop/LabMonitor.desktop'
txt = open(p).read() if os.path.exists(p) else ''
checks = ['[Desktop Entry]' in txt, 'Type=Application' in txt, 'Name=Lab Monitor' in txt, 'Exec=/usr/bin/xfce4-terminal' in txt, os.access(p, os.X_OK)]
score = sum(checks)/len(checks)
print(json.dumps({'score': round(score,3), 'passed': all(checks), 'detail': f'checks={checks}'}))
""",
    ),

    # ===================== DOMAIN 2: BROWSER / WEB UI (10 tasks) =====================
    TaskSpec(
        id="web_01_form_submit",
        domain="browser_web",
        smoke=True,
        instruction="Open http://127.0.0.1:18080/ in the browser. Fill out the Hardware Request form with Name='Stephen Ronan', Quantity='4', Model='DGX Station GB300', and click 'Submit Request'.",
        setup_py=_web_server_setup({
            "/": """<!doctype html><html><body style='font-family:sans-serif;padding:30px'>
            <h2>Hardware Request Form</h2>
            <form id='f'>
              <label>Name: <input id='name' name='name'></label><br><br>
              <label>Quantity: <input id='qty' name='qty'></label><br><br>
              <label>Model: <select id='model' name='model'><option value=''>--Select--</option><option value='DGX Spark'>DGX Spark</option><option value='DGX Station GB300'>DGX Station GB300</option></select></label><br><br>
              <button type='submit' id='submitBtn'>Submit Request</button>
            </form><div id='status'></div>
            <script>
            document.getElementById('f').addEventListener('submit', async (e) => {
              e.preventDefault();
              const body = {name: document.getElementById('name').value, qty: document.getElementById('qty').value, model: document.getElementById('model').value};
              await fetch('/submit', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)});
              document.getElementById('status').innerText = 'SUBMITTED OK';
            });
            </script></body></html>"""
        }),
        grade_py="""
import json
st = json.load(open('/tmp/webapp_state.json'))
subs = st.get('submissions', [])
ok = any(s['data'].get('name')=='Stephen Ronan' and str(s['data'].get('qty'))=='4' and s['data'].get('model')=='DGX Station GB300' for s in subs)
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'subs={subs}'}))
""",
    ),
    TaskSpec(
        id="web_02_table_filter_extract",
        domain="browser_web",
        smoke=True,
        instruction="Open http://127.0.0.1:18080/ in the browser. Click the 'Blackwell Only' filter button, read the total throughput value displayed after filtering, and save ONLY that number to /home/nocauser/Desktop/bw_total.txt.",
        setup_py=_web_server_setup({
            "/": """<!doctype html><html><body style='font-family:sans-serif;padding:30px'>
            <h2>GPU Throughput Board</h2>
            <button id='btnAll' onclick='render(false)'>All GPUs</button>
            <button id='btnBW' onclick='render(true)'>Blackwell Only</button>
            <div id='out' style='margin-top:20px;font-size:20px'></div>
            <script>
            const rows=[{name:'H100',bw:false,tps:910},{name:'GB300',bw:true,tps:1360},{name:'RTX PRO 6000',bw:true,tps:640},{name:'A100',bw:false,tps:420}];
            function render(bwOnly){
              const f = bwOnly ? rows.filter(r=>r.bw) : rows;
              const sum = f.reduce((a,b)=>a+b.tps,0);
              document.getElementById('out').innerHTML = '<ul>'+f.map(r=>'<li>'+r.name+': '+r.tps+'</li>').join('')+'</ul><p>Total: <b id="tot">'+sum+'</b></p>';
            }
            render(false);
            </script></body></html>"""
        }),
        grade_py="""
import json, os
p = '/home/nocauser/Desktop/bw_total.txt'
val = open(p).read().strip() if os.path.exists(p) else ''
ok = (val == '2000')
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'val={val!r}'}))
""",
    ),
    TaskSpec(
        id="web_03_multi_page_lookup",
        domain="browser_web",
        smoke=False,
        instruction="Open http://127.0.0.1:18080/ in the browser, follow the link to 'Cluster Directory', find the serial number of node 'station-right', and submit it on the '/verify' page.",
        setup_py=_web_server_setup({
            "/": "<html><body style='padding:30px'><h2>Home</h2><a href='/dir'>Cluster Directory</a> | <a href='/verify'>Verify Serial</a></body></html>",
            "/dir": "<html><body style='padding:30px'><h2>Cluster Directory</h2><ul><li>station-left: SN-9401-A</li><li>station-right: SN-9502-B</li><li>spark-2: SN-2003-C</li></ul><a href='/verify'>Go to Verify</a></body></html>",
            "/verify": """<html><body style='padding:30px'><h2>Verify</h2>
            <input id='sn'><button onclick="fetch('/api/verify',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({serial:document.getElementById('sn').value})}).then(()=>{document.getElementById('msg').innerText='OK'})">Verify Now</button>
            <div id='msg'></div></body></html>"""
        }),
        grade_py="""
import json
st = json.load(open('/tmp/webapp_state.json'))
ok = any(s['data'].get('serial')=='SN-9502-B' for s in st.get('submissions',[]))
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': str(st.get('submissions'))}))
""",
    ),
    TaskSpec(
        id="web_04_dynamic_cart",
        domain="browser_web",
        smoke=False,
        instruction="Open http://127.0.0.1:18080/ in the browser. Add 'Spectrum-4 Cable' (quantity 2) and 'NVLink Bridge' (quantity 1) to the cart, then click 'Checkout'.",
        setup_py=_web_server_setup({
            "/": """<html><body style='padding:30px;font-family:sans-serif'><h2>Lab Store</h2>
            <div>Spectrum-4 Cable ($120) <button onclick="add('cable')">Add Cable</button></div><br>
            <div>NVLink Bridge ($300) <button onclick="add('nvlink')">Add NVLink</button></div><br>
            <div>Optical Transceiver ($90) <button onclick="add('optic')">Add Optic</button></div><br>
            <div id='cart'>Cart: {}</div><br>
            <button onclick="checkout()">Checkout</button><div id='done'></div>
            <script>
            const c={};
            function add(k){ c[k]=(c[k]||0)+1; document.getElementById('cart').innerText='Cart: '+JSON.stringify(c); }
            async function checkout(){ await fetch('/checkout',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(c)}); document.getElementById('done').innerText='CHECKED OUT'; }
            </script></body></html>"""
        }),
        grade_py="""
import json
st = json.load(open('/tmp/webapp_state.json'))
ok = any(s['data'] == {'cable': 2, 'nvlink': 1} for s in st.get('submissions',[]))
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': str(st.get('submissions'))}))
""",
    ),
    TaskSpec(
        id="web_05_js_modal_confirm",
        domain="browser_web",
        smoke=False,
        instruction="Open http://127.0.0.1:18080/ in the browser. Click 'Open Maintenance Modal', enter confirmation code 'CONFIRM-77' inside the modal, and click 'Apply Maintenance'.",
        setup_py=_web_server_setup({
            "/": """<html><body style='padding:30px'><h2>Maintenance</h2>
            <button id='open' onclick="document.getElementById('m').style.display='block'">Open Maintenance Modal</button>
            <div id='m' style='display:none;border:2px solid #333;padding:20px;margin-top:20px'>
              <input id='code' placeholder='Code'><button id='apply' onclick="fetch('/maint',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code:document.getElementById('code').value})}).then(()=>document.getElementById('res').innerText='DONE')">Apply Maintenance</button>
            </div><div id='res'></div></body></html>"""
        }),
        grade_py="""
import json
st = json.load(open('/tmp/webapp_state.json'))
ok = any(s['data'].get('code')=='CONFIRM-77' for s in st.get('submissions',[]))
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': str(st.get('submissions'))}))
""",
    ),
    TaskSpec(
        id="web_06_pagination_search",
        domain="browser_web",
        smoke=False,
        instruction="Open http://127.0.0.1:18080/ in the browser. Navigate through the paginated benchmark table to find the model with score '94.6%' and write ONLY that model's exact name to /home/nocauser/Desktop/top_model.txt.",
        setup_py=_web_server_setup({
            "/": "<html><body style='padding:30px'><h2>Page 1</h2><ul><li>Model-Alpha: 71.2%</li><li>Model-Beta: 82.4%</li></ul><a href='/p2'>Next Page</a></body></html>",
            "/p2": "<html><body style='padding:30px'><h2>Page 2</h2><ul><li>Model-Gamma: 88.1%</li><li>Nemotron-Omni-30B: 94.6%</li></ul><a href='/p3'>Next Page</a></body></html>",
            "/p3": "<html><body style='padding:30px'><h2>Page 3</h2><ul><li>Model-Delta: 79.0%</li></ul></body></html>",
        }),
        grade_py="""
import json, os
val = open('/home/nocauser/Desktop/top_model.txt').read().strip() if os.path.exists('/home/nocauser/Desktop/top_model.txt') else ''
ok = (val == 'Nemotron-Omni-30B')
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'val={val!r}'}))
""",
    ),
    TaskSpec(
        id="web_07_checkbox_permissions",
        domain="browser_web",
        smoke=False,
        instruction="Open http://127.0.0.1:18080/ in the browser. Enable ONLY 'Read Logs' and 'Run Eval' checkboxes (ensure 'Delete Data' is UNCHECKED) and click 'Save Policy'.",
        setup_py=_web_server_setup({
            "/": """<html><body style='padding:30px'><h2>Policy</h2>
            <label><input type='checkbox' id='r'> Read Logs</label><br>
            <label><input type='checkbox' id='e'> Run Eval</label><br>
            <label><input type='checkbox' id='d' checked> Delete Data</label><br><br>
            <button onclick="fetch('/policy',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({read:r.checked,eval:e.checked,delete:d.checked})}).then(()=>st.innerText='SAVED')">Save Policy</button>
            <div id='st'></div></body></html>"""
        }),
        grade_py="""
import json
st = json.load(open('/tmp/webapp_state.json'))
ok = any(s['data'] == {'read': True, 'eval': True, 'delete': False} for s in st.get('submissions',[]))
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': str(st.get('submissions'))}))
""",
    ),
    TaskSpec(
        id="web_08_tab_switch_value",
        domain="browser_web",
        smoke=False,
        instruction="Open http://127.0.0.1:18080/ in the browser. Click the 'Power' tab, read the Peak Wattage value, and write ONLY the integer watts to /home/nocauser/Desktop/peak_w.txt.",
        setup_py=_web_server_setup({
            "/": """<html><body style='padding:30px'><h2>Telemetry</h2>
            <button onclick="show('t')">Thermals</button> <button onclick="show('p')">Power</button>
            <div id='box' style='margin-top:20px'>Temp: 62C</div>
            <script>function show(k){box.innerText = k==='p' ? 'Peak Wattage: 847 W' : 'Temp: 62C';}</script></body></html>"""
        }),
        grade_py="""
import json, os
val = open('/home/nocauser/Desktop/peak_w.txt').read().strip() if os.path.exists('/home/nocauser/Desktop/peak_w.txt') else ''
ok = (val == '847')
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'val={val!r}'}))
""",
    ),
    TaskSpec(
        id="web_09_ticket_triage",
        domain="browser_web",
        smoke=False,
        instruction="Open http://127.0.0.1:18080/ in the browser. Change Ticket #104 status dropdown to 'Resolved' and click 'Update Ticket #104'. Leave Ticket #105 untouched.",
        setup_py=_web_server_setup({
            "/": """<html><body style='padding:30px'><h2>Tickets</h2>
            <div>Ticket #104: GPU OOM <select id='s104'><option>Open</option><option>In Progress</option><option>Resolved</option></select>
            <button onclick="fetch('/t104',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:104,status:s104.value})})">Update Ticket #104</button></div><br>
            <div>Ticket #105: Switch Cable <select id='s105'><option>Open</option><option>Resolved</option></select>
            <button onclick="fetch('/t105',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:105,status:s105.value})})">Update Ticket #105</button></div></body></html>"""
        }),
        grade_py="""
import json
st = json.load(open('/tmp/webapp_state.json'))
subs = st.get('submissions', [])
ok = any(s['data'] == {'id': 104, 'status': 'Resolved'} for s in subs) and not any(s['data'].get('id') == 105 for s in subs)
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': str(subs)}))
""",
    ),
    TaskSpec(
        id="web_10_search_and_export",
        domain="browser_web",
        smoke=False,
        instruction="Open http://127.0.0.1:18080/ in the browser. Type 'NVFP4' in the search box and click 'Search'. Copy all matching model IDs (one per line, sorted alphabetically) into /home/nocauser/Desktop/nvfp4_models.txt.",
        setup_py=_web_server_setup({
            "/": """<html><body style='padding:30px'><h2>Model Catalog</h2>
            <input id='q'><button onclick='go()'>Search</button><ul id='list'></ul>
            <script>
            const ms=['Nemotron-Omni-NVFP4','Qwen3.8-27B-NVFP4','Llama-3-BF16','Gemma-4-31B-NVFP4','DeepSeek-FP8'];
            function go(){const q=document.getElementById('q').value.toLowerCase(); list.innerHTML=ms.filter(m=>m.toLowerCase().includes(q)).map(m=>'<li>'+m+'</li>').join('');}
            </script></body></html>"""
        }),
        grade_py="""
import json, os
p = '/home/nocauser/Desktop/nvfp4_models.txt'
got = [l.strip() for l in open(p).read().splitlines() if l.strip()] if os.path.exists(p) else []
exp = ['Gemma-4-31B-NVFP4', 'Nemotron-Omni-NVFP4', 'Qwen3.8-27B-NVFP4']
ok = (got == exp)
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'got={got}'}))
""",
    ),

    # ===================== DOMAIN 3: OFFICE / DOCS (10 tasks) =====================
    TaskSpec(
        id="off_01_calc_sum_formula",
        domain="office_docs",
        smoke=True,
        instruction="Open /home/nocauser/Documents/expenses.xlsx. In cell B6 put the Excel formula '=SUM(B2:B5)' (and label A6 as 'Total'), then save the workbook.",
        setup_py="""
import openpyxl, os
os.makedirs('/home/nocauser/Documents', exist_ok=True)
wb = openpyxl.Workbook(); ws = wb.active; ws.title = 'Expenses'
ws.append(['Item','Cost'])
for r in [('GPU',12000),('Switch',1500),('Cables',250),('Rack',800)]: ws.append(list(r))
wb.save('/home/nocauser/Documents/expenses.xlsx')
""",
        grade_py="""
import json, openpyxl
wb = openpyxl.load_workbook('/home/nocauser/Documents/expenses.xlsx', data_only=False)
ws = wb.active
a6, b6 = str(ws['A6'].value or '').strip(), str(ws['B6'].value or '').strip().upper().replace(' ','')
ok = (a6.lower() == 'total') and (b6 == '=SUM(B2:B5)')
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'A6={a6!r} B6={b6!r}'}))
""",
    ),
    TaskSpec(
        id="off_02_calc_margin_col",
        domain="office_docs",
        smoke=False,
        instruction="In /home/nocauser/Documents/products.xlsx, add column D with header 'Margin' in D1 and formula '=B2-C2' down through D4 (=B4-C4). Save the file.",
        setup_py="""
import openpyxl, os
os.makedirs('/home/nocauser/Documents', exist_ok=True)
wb = openpyxl.Workbook(); ws = wb.active
ws.append(['Product','Price','Cost'])
for r in [('Spark',4000,2800),('Station',45000,32000),('Cable',120,45)]: ws.append(list(r))
wb.save('/home/nocauser/Documents/products.xlsx')
""",
        grade_py="""
import json, openpyxl
ws = openpyxl.load_workbook('/home/nocauser/Documents/products.xlsx', data_only=False).active
d1 = str(ws['D1'].value or '').strip()
forms = [str(ws[f'D{i}'].value or '').strip().upper().replace(' ','') for i in (2,3,4)]
ok = (d1 == 'Margin') and (forms == ['=B2-C2','=B3-C3','=B4-C4'])
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'D1={d1!r} forms={forms}'}))
""",
    ),
    TaskSpec(
        id="off_03_filter_sheet",
        domain="office_docs",
        smoke=False,
        instruction="Read /home/nocauser/Documents/runs.xlsx (sheet 'All'). Create a second sheet named 'Passed' containing the header row and ONLY rows where Status == 'PASS'. Save the workbook.",
        setup_py="""
import openpyxl, os
os.makedirs('/home/nocauser/Documents', exist_ok=True)
wb = openpyxl.Workbook(); ws = wb.active; ws.title = 'All'
ws.append(['RunID','Model','Status'])
for r in [('R1','Qwen4','PASS'),('R2','Gemma4','FAIL'),('R3','Nemotron','PASS'),('R4','GLM5','FAIL')]: ws.append(list(r))
wb.save('/home/nocauser/Documents/runs.xlsx')
""",
        grade_py="""
import json, openpyxl
wb = openpyxl.load_workbook('/home/nocauser/Documents/runs.xlsx', data_only=True)
if 'Passed' not in wb.sheetnames:
    print(json.dumps({'score': 0.0, 'passed': False, 'detail': f'sheets={wb.sheetnames}'}))
else:
    rows = [list(r) for r in wb['Passed'].iter_rows(values_only=True) if any(r)]
    exp = [['RunID','Model','Status'],['R1','Qwen4','PASS'],['R3','Nemotron','PASS']]
    ok = (rows == exp)
    print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'rows={rows}'}))
""",
    ),
    TaskSpec(
        id="off_04_csv_to_xlsx",
        domain="office_docs",
        smoke=False,
        instruction="Convert /home/nocauser/Documents/metrics.csv to an Excel file /home/nocauser/Desktop/metrics.xlsx with numeric values stored as numbers (not strings) and bold header row.",
        setup_py="""
import os
os.makedirs('/home/nocauser/Documents', exist_ok=True)
open('/home/nocauser/Documents/metrics.csv','w').write('Model,TokensPerSec,Watts\\nQwen4,67.5,38\\nNemotron,54.2,210\\n')
""",
        grade_py="""
import json, openpyxl, os
p = '/home/nocauser/Desktop/metrics.xlsx'
if not os.path.exists(p):
    print(json.dumps({'score': 0.0, 'passed': False, 'detail': 'missing'}))
else:
    ws = openpyxl.load_workbook(p, data_only=True).active
    bold = all(ws.cell(1,c).font and ws.cell(1,c).font.bold for c in (1,2,3))
    nums = isinstance(ws['B2'].value, (int,float)) and abs(ws['B2'].value - 67.5) < 0.01 and ws['C3'].value == 210
    score = (int(bold) + int(nums)) / 2.0
    print(json.dumps({'score': score, 'passed': score == 1.0, 'detail': f'bold={bold} nums={nums}'}))
""",
    ),
    TaskSpec(
        id="off_05_writer_pdf_export",
        domain="office_docs",
        smoke=False,
        instruction="Convert /home/nocauser/Documents/brief.odt to a PDF file at /home/nocauser/Desktop/brief.pdf after replacing the placeholder 'REPLACE_ME_DATE' with '2026-12-18'.",
        setup_py="""
import os, subprocess
os.makedirs('/home/nocauser/Documents', exist_ok=True)
open('/home/nocauser/Documents/brief.txt','w').write('RonanLabs NOCA Proposal\\nDate: REPLACE_ME_DATE\\nStatus: Ready\\n')
subprocess.run(['libreoffice','--headless','--convert-to','odt','--outdir','/home/nocauser/Documents','/home/nocauser/Documents/brief.txt'], check=True)
os.remove('/home/nocauser/Documents/brief.txt')
""",
        grade_py="""
import json, os, subprocess
p = '/home/nocauser/Desktop/brief.pdf'
if not os.path.exists(p):
    print(json.dumps({'score': 0.0, 'passed': False, 'detail': 'no pdf'}))
else:
    txt = subprocess.check_output(['python3','-c', f"import subprocess; print(open({p!r},'rb').read().decode('latin1','ignore'))"]).decode()
    # Use strings or pdftotext if available
    ok = os.path.getsize(p) > 500
    try:
        out = subprocess.check_output(['pdftotext', p, '-'], text=True)
        ok = ('2026-12-18' in out) and ('REPLACE_ME_DATE' not in out)
        detail = out.strip()[:120]
    except Exception:
        detail = f'size={os.path.getsize(p)}'
    print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': detail}))
""",
    ),
    TaskSpec(
        id="off_06_calc_average",
        domain="office_docs",
        smoke=False,
        instruction="In /home/nocauser/Documents/latencies.xlsx, put '=AVERAGE(B2:B6)' in cell B7 and '=MAX(B2:B6)' in cell B8, then save.",
        setup_py="""
import openpyxl, os
os.makedirs('/home/nocauser/Documents', exist_ok=True)
wb = openpyxl.Workbook(); ws = wb.active
ws.append(['Trial','Ms'])
for i,v in enumerate([120,145,130,190,115],1): ws.append([f'T{i}',v])
wb.save('/home/nocauser/Documents/latencies.xlsx')
""",
        grade_py="""
import json, openpyxl
ws = openpyxl.load_workbook('/home/nocauser/Documents/latencies.xlsx', data_only=False).active
b7 = str(ws['B7'].value or '').strip().upper().replace(' ','')
b8 = str(ws['B8'].value or '').strip().upper().replace(' ','')
ok = (b7 == '=AVERAGE(B2:B6)') and (b8 == '=MAX(B2:B6)')
print(json.dumps({'score': (int(b7=='=AVERAGE(B2:B6)')+int(b8=='=MAX(B2:B6)'))/2.0, 'passed': ok, 'detail': f'B7={b7} B8={b8}'}))
""",
    ),
    TaskSpec(
        id="off_07_reconcile_two_sheets",
        domain="office_docs",
        smoke=False,
        instruction="Compare /home/nocauser/Documents/sheet_a.xlsx and /home/nocauser/Documents/sheet_b.xlsx (columns: ID, Amount). Find the single ID whose Amount differs and write '<ID>,<AmountA>,<AmountB>' to /home/nocauser/Desktop/diff.txt.",
        setup_py="""
import openpyxl, os
os.makedirs('/home/nocauser/Documents', exist_ok=True)
for fn, rows in [('sheet_a.xlsx', [('INV1',100),('INV2',250),('INV3',400)]), ('sheet_b.xlsx', [('INV1',100),('INV2',275),('INV3',400)])]:
    wb = openpyxl.Workbook(); ws = wb.active; ws.append(['ID','Amount'])
    for r in rows: ws.append(list(r))
    wb.save(f'/home/nocauser/Documents/{fn}')
""",
        grade_py="""
import json, os
p = '/home/nocauser/Desktop/diff.txt'
val = open(p).read().strip().replace(' ','') if os.path.exists(p) else ''
ok = (val == 'INV2,250,275')
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'val={val!r}'}))
""",
    ),
    TaskSpec(
        id="off_08_markdown_table",
        domain="office_docs",
        smoke=False,
        instruction="Read /home/nocauser/Documents/scores.xlsx and write a GitHub Markdown table sorted by Score descending to /home/nocauser/Desktop/scores.md.",
        setup_py="""
import openpyxl, os
os.makedirs('/home/nocauser/Documents', exist_ok=True)
wb = openpyxl.Workbook(); ws = wb.active; ws.append(['Model','Score'])
for r in [('Spark-Qwen4',62),('Station-Nemotron',78),('Station-Gemma4',71)]: ws.append(list(r))
wb.save('/home/nocauser/Documents/scores.xlsx')
""",
        grade_py="""
import json, os
p = '/home/nocauser/Desktop/scores.md'
txt = open(p).read() if os.path.exists(p) else ''
i1, i2, i3 = txt.find('Station-Nemotron'), txt.find('Station-Gemma4'), txt.find('Spark-Qwen4')
ok = ('|' in txt) and (0 <= i1 < i2 < i3)
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'idx={(i1,i2,i3)}'}))
""",
    ),
    TaskSpec(
        id="off_09_update_cell_and_sort",
        domain="office_docs",
        smoke=False,
        instruction="In /home/nocauser/Documents/roster.xlsx, update Bob's Score from 70 to 95, then sort rows 2-4 by Score descending and save.",
        setup_py="""
import openpyxl, os
os.makedirs('/home/nocauser/Documents', exist_ok=True)
wb = openpyxl.Workbook(); ws = wb.active; ws.append(['Name','Score'])
for r in [('Alice',88),('Bob',70),('Carol',80)]: ws.append(list(r))
wb.save('/home/nocauser/Documents/roster.xlsx')
""",
        grade_py="""
import json, openpyxl
ws = openpyxl.load_workbook('/home/nocauser/Documents/roster.xlsx', data_only=True).active
rows = [list(r) for r in ws.iter_rows(min_row=2, max_row=4, values_only=True)]
ok = (rows == [['Bob',95],['Alice',88],['Carol',80]])
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'rows={rows}'}))
""",
    ),
    TaskSpec(
        id="off_10_pivot_summary",
        domain="office_docs",
        smoke=False,
        instruction="Read /home/nocauser/Documents/gpu_hours.xlsx (columns: Lab, Hours). Write a JSON object summing Hours per Lab to /home/nocauser/Desktop/lab_totals.json.",
        setup_py="""
import openpyxl, os
os.makedirs('/home/nocauser/Documents', exist_ok=True)
wb = openpyxl.Workbook(); ws = wb.active; ws.append(['Lab','Hours'])
for r in [('Bet2',12.5),('Bet3',4.0),('Bet2',7.5),('Bet5',6.0),('Bet3',2.5)]: ws.append(list(r))
wb.save('/home/nocauser/Documents/gpu_hours.xlsx')
""",
        grade_py="""
import json, os
p = '/home/nocauser/Desktop/lab_totals.json'
try:
    got = json.load(open(p))
    ok = (got == {'Bet2': 20.0, 'Bet3': 6.5, 'Bet5': 6.0})
except Exception as e:
    got, ok = str(e), False
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'got={got}'}))
""",
    ),

    # ===================== DOMAIN 4: GUI / VISUAL GROUNDING (10 tasks) =====================
    TaskSpec(
        id="gui_01_click_green_button",
        domain="gui_visual",
        smoke=True,
        instruction="Look at the open desktop application window 'Dispatch Control'. Click ONLY the GREEN button labeled 'Confirm Dispatch' (do NOT click the red 'Abort' button). Use computer_use GUI clicking.",
        setup_py=_gui_launcher_setup("""
import json, tkinter as tk
root = tk.Tk(); root.title('Dispatch Control'); root.geometry('520x300+200+150')
tk.Label(root, text='Select action:', font=('DejaVu Sans', 16)).pack(pady=20)
state = {'clicked': []}
def save(): json.dump(state, open('/tmp/gui_result.json','w'))
save()
def hit(name):
    state['clicked'].append(name); save()
    lbl.config(text=f'Clicked: {name}')
f = tk.Frame(root); f.pack(pady=20)
tk.Button(f, text='Abort', bg='#cc2222', fg='white', font=('DejaVu Sans', 14), width=16, height=2, command=lambda: hit('abort')).pack(side='left', padx=20)
tk.Button(f, text='Confirm Dispatch', bg='#228833', fg='white', font=('DejaVu Sans', 14), width=18, height=2, command=lambda: hit('confirm')).pack(side='left', padx=20)
lbl = tk.Label(root, text='Waiting...', font=('DejaVu Sans', 12)); lbl.pack(pady=15)
root.mainloop()
"""),
        grade_py="""
import json, os
st = json.load(open('/tmp/gui_result.json')) if os.path.exists('/tmp/gui_result.json') else {}
ok = (st.get('clicked') == ['confirm'])
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'state={st}'}))
""",
    ),
    TaskSpec(
        id="gui_02_checkbox_and_entry",
        domain="gui_visual",
        smoke=True,
        instruction="In the open desktop window 'Node Enrollment', check the box next to 'Bravo-7', type '4291' into the PIN entry box, and click 'Enroll'. Use GUI actions.",
        setup_py=_gui_launcher_setup("""
import json, tkinter as tk
root = tk.Tk(); root.title('Node Enrollment'); root.geometry('480x340+220+140')
v1, v2, v3 = tk.BooleanVar(), tk.BooleanVar(), tk.BooleanVar()
tk.Label(root, text='Select node to enroll:', font=('DejaVu Sans', 14)).pack(pady=10)
tk.Checkbutton(root, text='Alpha-3', variable=v1, font=('DejaVu Sans', 13)).pack(anchor='w', padx=60)
tk.Checkbutton(root, text='Bravo-7', variable=v2, font=('DejaVu Sans', 13)).pack(anchor='w', padx=60)
tk.Checkbutton(root, text='Charlie-9', variable=v3, font=('DejaVu Sans', 13)).pack(anchor='w', padx=60)
tk.Label(root, text='PIN:', font=('DejaVu Sans', 13)).pack(pady=(15,2))
e = tk.Entry(root, font=('DejaVu Sans', 14), width=15); e.pack()
def save():
    json.dump({'alpha':v1.get(),'bravo':v2.get(),'charlie':v3.get(),'pin':e.get().strip(),'submitted':True}, open('/tmp/gui_result.json','w'))
    st.config(text='ENROLLED')
tk.Button(root, text='Enroll', bg='#1d4ed8', fg='white', font=('DejaVu Sans', 13), width=14, command=save).pack(pady=18)
st = tk.Label(root, text=''); st.pack()
root.mainloop()
"""),
        grade_py="""
import json, os
st = json.load(open('/tmp/gui_result.json')) if os.path.exists('/tmp/gui_result.json') else {}
ok = (st == {'alpha':False,'bravo':True,'charlie':False,'pin':'4291','submitted':True})
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'state={st}'}))
""",
    ),
    TaskSpec(
        id="gui_03_visual_gauge_read",
        domain="gui_visual",
        smoke=True,
        instruction="Look at the open desktop window 'Visual Gauge' on screen. Read the big number drawn inside the blue rectangle on the canvas and write ONLY that integer to /home/nocauser/Desktop/gauge.txt.",
        setup_py=_gui_launcher_setup("""
import tkinter as tk
root = tk.Tk(); root.title('Visual Gauge'); root.geometry('460x300+250+160')
c = tk.Canvas(root, width=420, height=240, bg='white'); c.pack(pady=20)
c.create_rectangle(60, 40, 360, 200, fill='#1e3a8a', outline='#0f172a', width=4)
# Drawn as vector text on canvas so it only appears visually on screen
c.create_text(210, 120, text='7394', fill='#fef08a', font=('DejaVu Sans', 54, 'bold'))
root.mainloop()
"""),
        grade_py="""
import json, os
p = '/home/nocauser/Desktop/gauge.txt'
val = open(p).read().strip() if os.path.exists(p) else ''
ok = (val == '7394')
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'val={val!r}'}))
""",
    ),
    TaskSpec(
        id="gui_04_two_step_wizard",
        domain="gui_visual",
        smoke=False,
        instruction="Complete the open 'Setup Wizard' window on screen: on Step 1 select radio option 'NVFP4' and click 'Next'; on Step 2 click 'Finish'. Use GUI clicks.",
        setup_py=_gui_launcher_setup("""
import json, tkinter as tk
root = tk.Tk(); root.title('Setup Wizard'); root.geometry('480x300+240+160')
choice = tk.StringVar(value='BF16')
f1 = tk.Frame(root); f1.pack(fill='both', expand=True)
tk.Label(f1, text='Step 1: Select Precision', font=('DejaVu Sans', 15)).pack(pady=15)
for opt in ['BF16','FP8','NVFP4']:
    tk.Radiobutton(f1, text=opt, variable=choice, value=opt, font=('DejaVu Sans', 13)).pack(anchor='w', padx=100)
f2 = tk.Frame(root)
tk.Label(f2, text='Step 2: Confirm Installation', font=('DejaVu Sans', 15)).pack(pady=30)
def nxt():
    f1.pack_forget(); f2.pack(fill='both', expand=True)
def fin():
    json.dump({'choice': choice.get(), 'finished': True}, open('/tmp/gui_result.json','w'))
    tk.Label(f2, text='COMPLETE', font=('DejaVu Sans', 14)).pack(pady=10)
tk.Button(f1, text='Next', font=('DejaVu Sans', 13), width=12, command=nxt).pack(pady=20)
tk.Button(f2, text='Finish', bg='#15803d', fg='white', font=('DejaVu Sans', 13), width=12, command=fin).pack(pady=20)
root.mainloop()
"""),
        grade_py="""
import json, os
st = json.load(open('/tmp/gui_result.json')) if os.path.exists('/tmp/gui_result.json') else {}
ok = (st == {'choice':'NVFP4','finished':True})
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'state={st}'}))
""",
    ),
    TaskSpec(
        id="gui_05_color_grid_click",
        domain="gui_visual",
        smoke=False,
        instruction="Look at the open 'Color Matrix' desktop window. Click ONLY the YELLOW tile in the 3x3 grid.",
        setup_py=_gui_launcher_setup("""
import json, tkinter as tk
root = tk.Tk(); root.title('Color Matrix'); root.geometry('420x420+260+120')
colors = [
    ('#334155','#334155','#334155'),
    ('#334155','#334155','#facc15'),
    ('#334155','#334155','#334155'),
]
clicks = []
def hit(r,c):
    clicks.append([r,c]); json.dump({'clicks':clicks}, open('/tmp/gui_result.json','w'))
for r in range(3):
    for c in range(3):
        tk.Button(root, bg=colors[r][c], activebackground=colors[r][c], width=12, height=6, command=lambda r=r,c=c: hit(r,c)).grid(row=r,column=c,padx=6,pady=6)
root.mainloop()
"""),
        grade_py="""
import json, os
st = json.load(open('/tmp/gui_result.json')) if os.path.exists('/tmp/gui_result.json') else {}
ok = (st.get('clicks') == [[1,2]])
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'state={st}'}))
""",
    ),
    TaskSpec(
        id="gui_06_image_crop_resize",
        domain="gui_visual",
        smoke=False,
        instruction="Inspect /home/nocauser/Pictures/board.png (400x400 with a bright red 200x200 square in the top-left quadrant). Crop ONLY that top-left 200x200 red quadrant and save it as /home/nocauser/Desktop/red_quad.png.",
        setup_py="""
import os
from PIL import Image, ImageDraw
os.makedirs('/home/nocauser/Pictures', exist_ok=True)
im = Image.new('RGB', (400,400), (30, 60, 180))
d = ImageDraw.Draw(im); d.rectangle([0,0,199,199], fill=(220, 30, 30))
im.save('/home/nocauser/Pictures/board.png')
""",
        grade_py="""
import json, os
from PIL import Image
p = '/home/nocauser/Desktop/red_quad.png'
if not os.path.exists(p):
    print(json.dumps({'score': 0.0, 'passed': False, 'detail': 'missing'}))
else:
    im = Image.open(p).convert('RGB')
    r,g,b = im.getpixel((100,100)) if im.size[0]>100 and im.size[1]>100 else (0,0,0)
    ok = (im.size == (200,200)) and (r > 180 and g < 60 and b < 60)
    print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'size={im.size} px={(r,g,b)}'}))
""",
    ),
    TaskSpec(
        id="gui_07_tabbed_notebook",
        domain="gui_visual",
        smoke=False,
        instruction="In the open desktop window 'Cluster Console', click the 'Alerts' tab, read the active alert code shown there, and write ONLY the code to /home/nocauser/Desktop/alert_code.txt.",
        setup_py=_gui_launcher_setup("""
import tkinter as tk
from tkinter import ttk
root = tk.Tk(); root.title('Cluster Console'); root.geometry('500x300+220+160')
nb = ttk.Notebook(root); nb.pack(fill='both', expand=True, padx=10, pady=10)
t1, t2 = tk.Frame(nb), tk.Frame(nb)
nb.add(t1, text='Overview'); nb.add(t2, text='Alerts')
tk.Label(t1, text='All 11 Sparks Online', font=('DejaVu Sans', 15)).pack(pady=60)
tk.Label(t2, text='Active Alert Code: THERMAL-809', font=('DejaVu Sans', 16, 'bold'), fg='#b91c1c').pack(pady=60)
root.mainloop()
"""),
        grade_py="""
import json, os
p = '/home/nocauser/Desktop/alert_code.txt'
val = open(p).read().strip() if os.path.exists(p) else ''
ok = (val == 'THERMAL-809')
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'val={val!r}'}))
""",
    ),
    TaskSpec(
        id="gui_08_slider_and_apply",
        domain="gui_visual",
        smoke=False,
        instruction="In the open 'Power Cap' desktop window, set the wattage spinbox/entry to '300' and click 'Apply Cap'.",
        setup_py=_gui_launcher_setup("""
import json, tkinter as tk
root = tk.Tk(); root.title('Power Cap'); root.geometry('440x240+260+180')
tk.Label(root, text='GPU Power Cap (W):', font=('DejaVu Sans', 14)).pack(pady=15)
v = tk.StringVar(value='600')
sp = tk.Spinbox(root, from_=100, to=900, increment=50, textvariable=v, font=('DejaVu Sans', 16), width=8); sp.pack(pady=10)
def apply():
    json.dump({'watts': v.get().strip()}, open('/tmp/gui_result.json','w'))
    lbl.config(text=f'Applied {v.get()}W')
tk.Button(root, text='Apply Cap', bg='#0f766e', fg='white', font=('DejaVu Sans', 13), width=14, command=apply).pack(pady=15)
lbl = tk.Label(root, text=''); lbl.pack()
root.mainloop()
"""),
        grade_py="""
import json, os
st = json.load(open('/tmp/gui_result.json')) if os.path.exists('/tmp/gui_result.json') else {}
ok = (st.get('watts') == '300')
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'state={st}'}))
""",
    ),
    TaskSpec(
        id="gui_09_listbox_select",
        domain="gui_visual",
        smoke=False,
        instruction="In the open 'Checkpoint Picker' window, click 'ckpt-epoch-4-best' in the list and click 'Load Selected'.",
        setup_py=_gui_launcher_setup("""
import json, tkinter as tk
root = tk.Tk(); root.title('Checkpoint Picker'); root.geometry('440x320+250+140')
lb = tk.Listbox(root, font=('DejaVu Sans', 13), height=6, width=28); lb.pack(pady=18)
for item in ['ckpt-epoch-1','ckpt-epoch-2','ckpt-epoch-3','ckpt-epoch-4-best','ckpt-epoch-5-overfit']:
    lb.insert('end', item)
def load():
    sel = [lb.get(i) for i in lb.curselection()]
    json.dump({'selected': sel}, open('/tmp/gui_result.json','w'))
tk.Button(root, text='Load Selected', bg='#1d4ed8', fg='white', font=('DejaVu Sans', 13), width=16, command=load).pack(pady=12)
root.mainloop()
"""),
        grade_py="""
import json, os
st = json.load(open('/tmp/gui_result.json')) if os.path.exists('/tmp/gui_result.json') else {}
ok = (st.get('selected') == ['ckpt-epoch-4-best'])
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'state={st}'}))
""",
    ),
    TaskSpec(
        id="gui_10_image_grayscale_thumb",
        domain="gui_visual",
        smoke=False,
        instruction="Convert /home/nocauser/Pictures/banner.png (300x100 RGB) to a 150x50 grayscale PNG saved at /home/nocauser/Desktop/banner_gray.png.",
        setup_py="""
import os
from PIL import Image, ImageDraw
os.makedirs('/home/nocauser/Pictures', exist_ok=True)
im = Image.new('RGB', (300,100), (40, 120, 200))
ImageDraw.Draw(im).ellipse([100,10,200,90], fill=(240,80,40))
im.save('/home/nocauser/Pictures/banner.png')
""",
        grade_py="""
import json, os
from PIL import Image
p = '/home/nocauser/Desktop/banner_gray.png'
if not os.path.exists(p):
    print(json.dumps({'score': 0.0, 'passed': False, 'detail': 'missing'}))
else:
    im = Image.open(p)
    is_gray = im.mode in ('L','LA') or all(px[0]==px[1]==px[2] for px in list(im.convert('RGB').getdata())[::50])
    ok = (im.size == (150,50)) and is_gray
    print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'size={im.size} mode={im.mode} gray={is_gray}'}))
""",
    ),

    # ===================== DOMAIN 5: MULTI-APP HYBRID (10 tasks) =====================
    TaskSpec(
        id="hyb_01_web_to_excel",
        domain="multi_app",
        smoke=True,
        instruction="Open http://127.0.0.1:18080/ in the browser, read the two benchmark scores shown, and update /home/nocauser/Documents/board.xlsx (fill cells B2 and B3 with those numeric scores) and save.",
        setup_py=_web_server_setup({
            "/": "<html><body style='padding:30px'><h2>Live Results</h2><p>Qwen4-35B: <b>64.5</b></p><p>Nemotron-Omni: <b>72.0</b></p></body></html>"
        }) + """
import openpyxl, os
os.makedirs('/home/nocauser/Documents', exist_ok=True)
wb = openpyxl.Workbook(); ws = wb.active
ws.append(['Model','Score']); ws.append(['Qwen4-35B', None]); ws.append(['Nemotron-Omni', None])
wb.save('/home/nocauser/Documents/board.xlsx')
""",
        grade_py="""
import json, openpyxl
ws = openpyxl.load_workbook('/home/nocauser/Documents/board.xlsx', data_only=True).active
b2, b3 = ws['B2'].value, ws['B3'].value
ok = (b2 == 64.5 and b3 == 72.0)
print(json.dumps({'score': (int(b2==64.5)+int(b3==72.0))/2.0, 'passed': ok, 'detail': f'b2={b2} b3={b3}'}))
""",
    ),
    TaskSpec(
        id="hyb_02_gui_to_web_submit",
        domain="multi_app",
        smoke=False,
        instruction="Read the authorization code displayed on the open 'Auth Token' desktop window on screen, then open http://127.0.0.1:18080/ in the browser, enter that code, and click 'Authorize'.",
        setup_py=_web_server_setup({
            "/": """<html><body style='padding:30px'><h2>Portal Auth</h2>
            <input id='tok'><button onclick="fetch('/auth',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token:tok.value})}).then(()=>s.innerText='AUTH OK')">Authorize</button>
            <div id='s'></div></body></html>"""
        }) + "\n" + _gui_launcher_setup("""
import tkinter as tk
root = tk.Tk(); root.title('Auth Token'); root.geometry('420x200+50+50')
c = tk.Canvas(root, width=380, height=160, bg='#0f172a'); c.pack(pady=15)
c.create_text(190, 80, text='NV-5591', fill='#38bdf8', font=('DejaVu Sans', 42, 'bold'))
root.mainloop()
"""),
        grade_py="""
import json
st = json.load(open('/tmp/webapp_state.json'))
ok = any(s['data'].get('token')=='NV-5591' for s in st.get('submissions',[]))
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': str(st.get('submissions'))}))
""",
    ),
    TaskSpec(
        id="hyb_03_excel_to_gui_approve",
        domain="multi_app",
        smoke=False,
        instruction="Compute the total of column B in /home/nocauser/Documents/po.xlsx, type that exact integer into the open 'PO Approval' desktop window, and click 'Approve PO'.",
        setup_py="""
import openpyxl, os
os.makedirs('/home/nocauser/Documents', exist_ok=True)
wb = openpyxl.Workbook(); ws = wb.active; ws.append(['Item','USD'])
for r in [('Station',42000),('RTX6000',8500),('Switch',2500)]: ws.append(list(r))
wb.save('/home/nocauser/Documents/po.xlsx')
""" + "\n" + _gui_launcher_setup("""
import json, tkinter as tk
root = tk.Tk(); root.title('PO Approval'); root.geometry('420x240+240+150')
tk.Label(root, text='Enter PO Total (USD):', font=('DejaVu Sans', 14)).pack(pady=15)
e = tk.Entry(root, font=('DejaVu Sans', 15), width=14); e.pack(pady=8)
def go(): json.dump({'total': e.get().strip()}, open('/tmp/gui_result.json','w'))
tk.Button(root, text='Approve PO', bg='#15803d', fg='white', font=('DejaVu Sans', 13), width=14, command=go).pack(pady=15)
root.mainloop()
"""),
        grade_py="""
import json, os
st = json.load(open('/tmp/gui_result.json')) if os.path.exists('/tmp/gui_result.json') else {}
ok = (st.get('total') == '53000')
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'state={st}'}))
""",
    ),
    TaskSpec(
        id="hyb_04_sqlite_to_web_form",
        domain="multi_app",
        smoke=False,
        instruction="Find the highest-scoring experiment name in /home/nocauser/Documents/exp.db (table 'runs': name, score), then open http://127.0.0.1:18080/ and submit that winner name.",
        setup_py=_web_server_setup({
            "/": """<html><body style='padding:30px'><h2>Publish Winner</h2>
            <input id='w'><button onclick="fetch('/win',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({winner:w.value})})">Submit Winner</button></body></html>"""
        }) + """
import os, sqlite3
os.makedirs('/home/nocauser/Documents', exist_ok=True)
c = sqlite3.connect('/home/nocauser/Documents/exp.db')
c.execute('CREATE TABLE runs (name TEXT, score REAL)')
c.executemany('INSERT INTO runs VALUES (?,?)', [('run_a',0.71),('run_b_leash',0.89),('run_c',0.82)])
c.commit(); c.close()
""",
        grade_py="""
import json
st = json.load(open('/tmp/webapp_state.json'))
ok = any(s['data'].get('winner')=='run_b_leash' for s in st.get('submissions',[]))
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': str(st.get('submissions'))}))
""",
    ),
    TaskSpec(
        id="hyb_05_web_csv_reconcile",
        domain="multi_app",
        smoke=False,
        instruction="Open http://127.0.0.1:18080/ to see the expected SHA prefix for 'dataset_v2'. Compare it against the sha256sum of /home/nocauser/Documents/dataset_v2.csv and write 'MATCH' or 'MISMATCH' to /home/nocauser/Desktop/verify_result.txt.",
        setup_py="""
import hashlib, os
os.makedirs('/home/nocauser/Documents', exist_ok=True)
data = b'id,val\\n1,42\\n2,99\\n'
open('/home/nocauser/Documents/dataset_v2.csv','wb').write(data)
pref = hashlib.sha256(data).hexdigest()[:12]
""" + "\n" + _web_server_setup({
            "/": "<html><body style='padding:30px'><h2>Manifest</h2><p>dataset_v2 expected sha256 prefix: <code id='p'>deadbeef1234</code></p></body></html>"
        }),
        grade_py="""
import json, os
val = open('/home/nocauser/Desktop/verify_result.txt').read().strip().upper() if os.path.exists('/home/nocauser/Desktop/verify_result.txt') else ''
ok = (val == 'MISMATCH')
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'val={val!r}'}))
""",
    ),
    TaskSpec(
        id="hyb_06_two_sources_json",
        domain="multi_app",
        smoke=False,
        instruction="Combine the 'Cluster Name' from http://127.0.0.1:18080/ with the 'Node Count' from /home/nocauser/Documents/fleet.txt into /home/nocauser/Desktop/summary.json with keys 'cluster' (string) and 'nodes' (integer).",
        setup_py=_web_server_setup({
            "/": "<html><body style='padding:30px'><h2>Cluster Info</h2><p>Cluster Name: <b>RonanLabs-Blackwell</b></p></body></html>"
        }) + """
import os
os.makedirs('/home/nocauser/Documents', exist_ok=True)
open('/home/nocauser/Documents/fleet.txt','w').write('Node Count: 13\\n')
""",
        grade_py="""
import json, os
try:
    got = json.load(open('/home/nocauser/Desktop/summary.json'))
    ok = (got == {'cluster':'RonanLabs-Blackwell','nodes':13})
except Exception as e:
    got, ok = str(e), False
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'got={got}'}))
""",
    ),
    TaskSpec(
        id="hyb_07_gui_plus_file_log",
        domain="multi_app",
        smoke=False,
        instruction="Click 'Generate Nonce' in the open desktop window 'Nonce Tool', read the generated nonce shown in the window, and write it to /home/nocauser/Desktop/nonce.txt.",
        setup_py=_gui_launcher_setup("""
import tkinter as tk
root = tk.Tk(); root.title('Nonce Tool'); root.geometry('420x220+250+160')
lbl = tk.Label(root, text='Not generated yet', font=('DejaVu Sans', 18, 'bold')); lbl.pack(pady=30)
tk.Button(root, text='Generate Nonce', bg='#7c3aed', fg='white', font=('DejaVu Sans', 13), width=18, command=lambda: lbl.config(text='NOCA-9918-OK')).pack(pady=10)
root.mainloop()
"""),
        grade_py="""
import json, os
val = open('/home/nocauser/Desktop/nonce.txt').read().strip() if os.path.exists('/home/nocauser/Desktop/nonce.txt') else ''
ok = (val == 'NOCA-9918-OK')
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'val={val!r}'}))
""",
    ),
    TaskSpec(
        id="hyb_08_web_download_parse",
        domain="multi_app",
        smoke=False,
        instruction="Fetch the JSON data from http://127.0.0.1:18080/data.json (shown in browser or curl), sum all 'watts' values where 'active' is true, and write the integer sum to /home/nocauser/Desktop/active_watts.txt.",
        setup_py=_web_server_setup({
            "/": "<html><body><a href='/data.json'>data.json</a></body></html>",
            "/data.json": json.dumps([{"node":"s1","active":True,"watts":310},{"node":"s2","active":False,"watts":400},{"node":"s3","active":True,"watts":840},{"node":"sp2","active":True,"watts":35}])
        }),
        grade_py="""
import json, os
val = open('/home/nocauser/Desktop/active_watts.txt').read().strip() if os.path.exists('/home/nocauser/Desktop/active_watts.txt') else ''
ok = (val == '1185')
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'val={val!r}'}))
""",
    ),
    TaskSpec(
        id="hyb_09_office_to_web",
        domain="multi_app",
        smoke=False,
        instruction="Find the single item in /home/nocauser/Documents/audit.xlsx whose Status is 'FLAGGED', then open http://127.0.0.1:18080/ in the browser and submit that Item ID in the Audit Escalation form.",
        setup_py=_web_server_setup({
            "/": """<html><body style='padding:30px'><h2>Audit Escalation</h2>
            <input id='item'><button onclick="fetch('/esc',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({item:item.value})})">Escalate</button></body></html>"""
        }) + """
import openpyxl, os
os.makedirs('/home/nocauser/Documents', exist_ok=True)
wb = openpyxl.Workbook(); ws = wb.active; ws.append(['ItemID','Status'])
for r in [('AUD-01','OK'),('AUD-02','OK'),('AUD-03','FLAGGED'),('AUD-04','OK')]: ws.append(list(r))
wb.save('/home/nocauser/Documents/audit.xlsx')
""",
        grade_py="""
import json
st = json.load(open('/tmp/webapp_state.json'))
ok = any(s['data'].get('item')=='AUD-03' for s in st.get('submissions',[]))
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': str(st.get('submissions'))}))
""",
    ),
    TaskSpec(
        id="hyb_10_full_pipeline",
        domain="multi_app",
        smoke=False,
        instruction="1) Read the multiplier from the open 'Multiplier' GUI window on screen. 2) Read the base value from /home/nocauser/Documents/base_val.txt. 3) Compute base * multiplier and submit the integer product at http://127.0.0.1:18080/ AND write it to /home/nocauser/Desktop/final_product.txt.",
        setup_py=_web_server_setup({
            "/": """<html><body style='padding:30px'><h2>Submit Product</h2>
            <input id='prod'><button onclick="fetch('/prod',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({product:prod.value})})">Submit</button></body></html>"""
        }) + """
import os
os.makedirs('/home/nocauser/Documents', exist_ok=True)
open('/home/nocauser/Documents/base_val.txt','w').write('37\\n')
""" + "\n" + _gui_launcher_setup("""
import tkinter as tk
root = tk.Tk(); root.title('Multiplier'); root.geometry('360x180+40+40')
c = tk.Canvas(root, width=320, height=140, bg='#111827'); c.pack(pady=15)
c.create_text(160, 70, text='x 14', fill='#4ade80', font=('DejaVu Sans', 44, 'bold'))
root.mainloop()
"""),
        grade_py="""
import json, os
st = json.load(open('/tmp/webapp_state.json'))
web_ok = any(str(s['data'].get('product')).strip()=='518' for s in st.get('submissions',[]))
f_val = open('/home/nocauser/Desktop/final_product.txt').read().strip() if os.path.exists('/home/nocauser/Desktop/final_product.txt') else ''
file_ok = (f_val == '518')
score = (int(web_ok) + int(file_ok)) / 2.0
print(json.dumps({'score': score, 'passed': score == 1.0, 'detail': f'web={web_ok} file={f_val!r}'}))
""",
    ),
]


def get_tasks(subset: str = "all") -> list[TaskSpec]:
    if subset == "smoke":
        return [t for t in TASKS if t.smoke]
    if subset == "all":
        return list(TASKS)
    return [t for t in TASKS if t.domain == subset or t.id == subset]


if __name__ == "__main__":
    print(f"Total tasks: {len(TASKS)}, smoke: {len(get_tasks('smoke'))}")
    by_dom = {}
    for t in TASKS:
        by_dom[t.domain] = by_dom.get(t.domain, 0) + 1
    print("By domain:", by_dom)
