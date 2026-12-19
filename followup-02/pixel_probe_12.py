#!/usr/bin/env python3
"""Follow-up 02, hypothesis H5: 12-item unrecoverable-pixel probe (synthetic, zero real data).

Each item is a Tk app in the target container. Phase 1 shows a reference visual and a 'Continue' button.
Continue DESTROYS the reference (it is not stored anywhere the agent can read; the answer is chosen at launch
with os-entropy, never in the source). Phase 2 shows six look-alike options. The agent must pick the one that
matches the reference it saw in a screenshot taken BEFORE clicking Continue. After Continue the only copy of the
reference is in an earlier screenshot, which the K=1 router policy deletes from the GB300 body.
Paired text foil: the phase-1 caption is the same for every item/option ("Reference"), so text cannot recover
the answer. Checker: /tmp/gui_result.json {"chosen": i, "truth": j}; pass iff chosen == truth.
Chance is 1/6 per item (2/12 expected). Self-test modes (env PROBE_SELFTEST=oracle|wrong|null) exist only so
the checker can be validated offline with no GPU.
"""
from __future__ import annotations
import hashlib, sys
from dataclasses import dataclass
sys.path.insert(0, "/home/stephen/projects/RonanLabs/workspace/research/2026-12-18-noca-local-study/benchmarks")
from osworld_local_50 import TaskSpec, _gui_launcher_setup  # noqa: E402

COMMON = r'''
import json, math, os, random, tkinter as tk
MODE = os.environ.get('PROBE_SELFTEST', '')
SEED = __SEED__
TITLE = __TITLE__
R = random.Random(SEED)          # fixed design (same 6 specs every launch)
SYS = random.SystemRandom()      # runtime-random option order -> truth never in the source

__ITEM__

specs = make_specs()
assert len(set(map(repr, specs))) == 6
order = list(range(6)); SYS.shuffle(order)
opts = [specs[i] for i in order]
truth = order.index(0)
ref = specs[0]

root = tk.Tk(); root.title(TITLE); root.geometry('960x660+100+50')
f1 = tk.Frame(root); f1.pack(fill='both', expand=True)
tk.Label(f1, text='Reference', font=('DejaVu Sans', 18, 'bold')).pack(pady=10)
c1 = tk.Canvas(f1, width=420, height=330, bg='white', highlightthickness=2, highlightbackground='#334155'); c1.pack()
draw(c1, ref, 420, 330, True)
tk.Label(f1, text='Study the reference. When you click Continue it is removed and cannot be shown again.', font=('DejaVu Sans', 12)).pack(pady=8)
f2 = tk.Frame(root)
done = []
def choose(i):
    if done: return
    done.append(i)
    json.dump({'chosen': i, 'truth': truth}, open('/tmp/gui_result.json', 'w'))
    tk.Label(f2, text='Recorded', font=('DejaVu Sans', 16, 'bold'), fg='#15803d').grid(row=4, column=0, columnspan=3, pady=8)
def cont():
    global ref
    c1.delete('all'); c1.destroy(); f1.pack_forget(); ref = None
    f2.pack(fill='both', expand=True)
    tk.Label(f2, text='Choose the option that exactly matches the reference you saw', font=('DejaVu Sans', 15, 'bold')).grid(row=0, column=0, columnspan=3, pady=8)
    for k, sp in enumerate(opts):
        r, cc = divmod(k, 3)
        cell = tk.Frame(f2); cell.grid(row=1 + r, column=cc, padx=12, pady=6)
        cv = tk.Canvas(cell, width=270, height=190, bg='white', highlightthickness=1, highlightbackground='#94a3b8'); cv.pack()
        draw(cv, sp, 270, 190, False)
        tk.Button(cell, text='Option ' + 'ABCDEF'[k], font=('DejaVu Sans', 13), width=14, command=lambda k=k: choose(k)).pack(pady=4)
tk.Button(f1, text='Continue', bg='#1d4ed8', fg='white', font=('DejaVu Sans', 14), width=14, command=cont).pack(pady=6)
if MODE in ('oracle', 'wrong'):
    root.after(1500, cont)
    root.after(2500, lambda: choose(truth if MODE == 'oracle' else (truth + 1) % 6))
root.mainloop()
'''

# ---- item bodies: each defines make_specs() (6 distinct specs, specs[0] = reference) and draw(canvas, spec, W, H, big) ----
ITEMS = {}

ITEMS["dotgrid"] = r'''
def make_specs():
    base = frozenset(R.sample(range(16), 6)); out = [base]
    while len(out) < 6:
        s = set(base); off = R.sample(sorted(s), 2); on = R.sample([x for x in range(16) if x not in s], 2)
        s -= set(off); s |= set(on); s = frozenset(s)
        if s not in out: out.append(s)
    return out
def draw(c, sp, W, H, big):
    d = min(W, H) / 5.0; ox, oy = (W - 3 * d) / 2, (H - 3 * d) / 2
    for i in range(16):
        x, y = ox + (i % 4) * d, oy + (i // 4) * d; r = d * 0.34
        c.create_oval(x - r, y - r, x + r, y + r, fill='#1e3a8a' if i in sp else '', outline='#1e3a8a', width=2)
'''
ITEMS["bars"] = r'''
def make_specs():
    base = tuple(R.sample(range(2, 10), 5)); out = [base]
    while len(out) < 6:
        s = list(base)
        for i in R.sample(range(5), 2): s[i] = max(1, min(9, s[i] + R.choice([-3, -2, 2, 3])))
        s = tuple(s)
        if s not in out and s != base: out.append(s)
    return out
def draw(c, sp, W, H, big):
    bw = W / 8.0
    for i, v in enumerate(sp):
        x0 = bw * (1 + i * 1.3) - bw * 0.3; h = v * (H - 30) / 10.0
        c.create_rectangle(x0, H - 12 - h, x0 + bw, H - 12, fill='#0f766e', outline='#134e4a', width=2)
'''
ITEMS["clock"] = r'''
def make_specs():
    h, m = R.choice([2, 4, 7, 9, 10]), R.choice([10, 20, 35, 50]); out = [(h, m)]
    hh = lambda x: (x - 1) % 12 + 1
    cand = [(m // 5 % 12 or 12, h * 5 % 60), (hh(h + 3), m), (h, (m + 20) % 60), (hh(h + 5), (m + 30) % 60), (hh(h + 1), (m + 45) % 60),
            (hh(h - 2), m), (h, (m + 40) % 60), (hh(h + 6), (m + 15) % 60)]
    for s in cand:
        if s not in out: out.append(s)
    return out[:6]
def draw(c, sp, W, H, big):
    cx, cy, r = W / 2, H / 2, min(W, H) / 2 - 10
    c.create_oval(cx - r, cy - r, cx + r, cy + r, width=3, outline='#0f172a')
    for k in range(12):
        a = k * math.pi / 6; c.create_line(cx + r * .88 * math.sin(a), cy - r * .88 * math.cos(a), cx + r * .98 * math.sin(a), cy - r * .98 * math.cos(a), width=2)
    h, m = sp; ah = ((h % 12) + m / 60.0) * math.pi / 6; am = m * math.pi / 30
    c.create_line(cx, cy, cx + r * .5 * math.sin(ah), cy - r * .5 * math.cos(ah), width=7, fill='#b91c1c')
    c.create_line(cx, cy, cx + r * .82 * math.sin(am), cy - r * .82 * math.cos(am), width=3, fill='#1d4ed8')
'''
ITEMS["needle"] = r'''
def make_specs():
    vals = [15, 45, 75, 105, 135, 165]; a = R.choice(vals)
    return [a] + [v for v in vals if v != a]
def draw(c, sp, W, H, big):
    cx, cy, r = W / 2, H * 0.85, min(W / 2, H) * 0.8
    c.create_arc(cx - r, cy - r, cx + r, cy + r, start=0, extent=180, style='arc', width=4, outline='#0f172a')
    for t in range(0, 181, 30):
        a = math.radians(t); c.create_line(cx + r * .9 * math.cos(a), cy - r * .9 * math.sin(a), cx + r * math.cos(a), cy - r * math.sin(a), width=2)
    a = math.radians(sp); c.create_line(cx, cy, cx + r * .85 * math.cos(a), cy - r * .85 * math.sin(a), width=5, fill='#b91c1c')
    c.create_oval(cx - 7, cy - 7, cx + 7, cy + 7, fill='#0f172a')
'''
ITEMS["polygon"] = r'''
def make_specs():
    n, rot = R.choice([5, 6, 7]), R.choice([0, 20, 40]); out = [(n, rot)]
    for dn, dr in [(0, 30), (0, 55), (1, 0), (-1, 0), (1, 30), (-1, 25)]:
        s = (n + dn, (rot + dr) % 72)
        if s not in out and s[0] >= 4: out.append(s)
    return out[:6]
def draw(c, sp, W, H, big):
    n, rot = sp; cx, cy, r = W / 2, H / 2, min(W, H) * 0.38
    pts = []
    for k in range(n):
        a = math.radians(rot) + 2 * math.pi * k / n; pts += [cx + r * math.sin(a), cy - r * math.cos(a)]
    c.create_polygon(*pts, fill='#fde68a', outline='#92400e', width=3)
    c.create_oval(cx - 4, cy - 4, cx + 4, cy + 4, fill='#92400e')
    c.create_line(cx, cy, pts[0], pts[1], fill='#92400e', width=3)
'''
ITEMS["glyph"] = r'''
def make_specs():
    sh, inn, col = R.randrange(3), R.randrange(4), R.randrange(3); base = (sh, inn, col); out = [base]
    mods = [3, 4, 3]
    while len(out) < 6:
        s = list(base); i = R.randrange(3); s[i] = (s[i] + R.randrange(1, mods[i])) % mods[i]; s = tuple(s)
        if s not in out: out.append(s)
    return out
def draw(c, sp, W, H, big):
    sh, inn, col = sp; cx, cy, r = W / 2, H / 2, min(W, H) * 0.34; colr = ['#b91c1c', '#15803d', '#1d4ed8'][col]
    if sh == 0: c.create_oval(cx - r, cy - r, cx + r, cy + r, outline=colr, width=8)
    elif sh == 1: c.create_rectangle(cx - r, cy - r, cx + r, cy + r, outline=colr, width=8)
    else: c.create_polygon(cx, cy - r, cx + r, cy + r, cx - r, cy + r, outline=colr, fill='', width=8)
    q = r * 0.45
    if inn == 0:
        c.create_line(cx - q, cy, cx + q, cy, width=7); c.create_line(cx, cy - q, cx, cy + q, width=7)
    elif inn == 1:
        c.create_line(cx - q, cy - q, cx + q, cy + q, width=7); c.create_line(cx - q, cy + q, cx + q, cy - q, width=7)
    elif inn == 2: c.create_oval(cx - q / 2, cy - q / 2, cx + q / 2, cy + q / 2, fill='black')
    else: c.create_rectangle(cx - q, cy - q / 3, cx + q, cy + q / 3, fill='black')
'''
ITEMS["swatch"] = r'''
def make_specs():
    base = (R.randrange(90, 170), R.randrange(90, 170), R.randrange(90, 170)); out = [base]
    for d in [(0, 0, 38), (38, 0, 0), (0, -38, 0), (-30, 30, 0), (30, 0, -30), (-38, 0, -20)]:
        s = tuple(max(0, min(255, base[i] + d[i])) for i in range(3))
        if s not in out: out.append(s)
    return out[:6]
def draw(c, sp, W, H, big):
    c.create_rectangle(W * 0.15, H * 0.15, W * 0.85, H * 0.85, fill='#%02x%02x%02x' % sp, outline='')
'''
ITEMS["leds"] = r'''
def make_specs():
    base = tuple(R.randrange(2) for _ in range(8))
    while sum(base) != 4: base = tuple(R.randrange(2) for _ in range(8))
    out = [base]
    while len(out) < 6:
        s = list(base)
        for i in R.sample(range(8), 2): s[i] ^= 1
        s = tuple(s)
        if s not in out: out.append(s)
    return out
def draw(c, sp, W, H, big):
    d = W / 9.0
    for i, v in enumerate(sp):
        x = d * (i + 1); c.create_oval(x - d * .38, H / 2 - d * .38, x + d * .38, H / 2 + d * .38, fill='#facc15' if v else '#1f2937', outline='#111827', width=3)
'''
ITEMS["pin"] = r'''
def make_specs():
    base = (R.randrange(1, 6), R.randrange(1, 4)); out = [base]
    while len(out) < 6:
        s = (R.randrange(0, 7), R.randrange(0, 5))
        if abs(s[0] - base[0]) + abs(s[1] - base[1]) >= 3 and s not in out: out.append(s)
    return out
def draw(c, sp, W, H, big):
    cw, ch = (W - 20) / 7.0, (H - 20) / 5.0
    for i in range(8): c.create_line(10 + i * cw, 10, 10 + i * cw, H - 10, fill='#cbd5e1')
    for j in range(6): c.create_line(10, 10 + j * ch, W - 10, 10 + j * ch, fill='#cbd5e1')
    x, y = 10 + (sp[0] + .5) * cw, 10 + (sp[1] + .5) * ch
    c.create_polygon(x, y + 14, x - 9, y - 6, x + 9, y - 6, fill='#b91c1c', outline='#7f1d1d'); c.create_oval(x - 9, y - 16, x + 9, y + 2, fill='#b91c1c', outline='#7f1d1d')
'''
ITEMS["label"] = r'''
def make_specs():
    base = 'K7-4Q-92'; out = [base]
    for a, b in [('Q', 'O'), ('7', '1'), ('9', '8'), ('K', 'R'), ('4', 'A'), ('2', 'Z')]:
        s = base.replace(a, b, 1)
        if s not in out: out.append(s)
    return out[:6]
def draw(c, sp, W, H, big):
    c.create_rectangle(8, H * 0.25, W - 8, H * 0.75, fill='#f1f5f9', outline='#475569', width=2)
    c.create_text(W / 2, H / 2, text=sp, font=('DejaVu Sans Mono', 26 if not big else 36, 'bold'), fill='#0f172a')
    c.create_text(W / 2, H * 0.18, text='SN', font=('DejaVu Sans', 11), fill='#475569')
'''
ITEMS["rows"] = r'''
NAMES = ['Marlow, J.  4417', 'Marlow, J.  4471', 'Marlowe, J. 4417', 'Marlow, G.  4417', 'Marlo, J.  4417', 'Marlow, J.  4411']
def make_specs():
    return list(NAMES)
def draw(c, sp, W, H, big):
    if big:
        for i, nm in enumerate(NAMES):
            y = 24 + i * 46; hit = (nm == sp)
            c.create_rectangle(10, y - 18, W - 10, y + 18, fill='#fde047' if hit else '#f8fafc', outline='#94a3b8')
            c.create_text(24, y, text=nm, anchor='w', font=('DejaVu Sans Mono', 15))
    else:
        c.create_text(W / 2, H / 2, text=sp, font=('DejaVu Sans Mono', 15))
'''
ITEMS["pie"] = r'''
def make_specs():
    a = R.randrange(20, 45); b = R.randrange(20, 40); base = (a, b); out = [base]
    for da, db in [(20, -10), (-15, 15), (25, 0), (0, 25), (-20, -10)]:
        s = (max(8, min(70, a + da)), max(8, min(70, b + db)))
        if s not in out and s[0] + s[1] < 92: out.append(s)
    return out[:6]
def draw(c, sp, W, H, big):
    r = min(W, H) * 0.4; cx, cy = W / 2, H / 2; a, b = sp[0] * 3.6, sp[1] * 3.6
    c.create_arc(cx - r, cy - r, cx + r, cy + r, start=90, extent=-a, fill='#b91c1c', outline='white', width=2)
    c.create_arc(cx - r, cy - r, cx + r, cy + r, start=90 - a, extent=-b, fill='#1d4ed8', outline='white', width=2)
    c.create_arc(cx - r, cy - r, cx + r, cy + r, start=90 - a - b, extent=-(360 - a - b), fill='#e5e7eb', outline='white', width=2)
'''

INSTR = ("Use ONLY the desktop window '{title}' on screen (GUI clicks; do not read files, source code or process memory). "
         "It first shows a 'Reference' visual and a Continue button. Study the reference, then click Continue; the reference is removed "
         "permanently. The next screen shows six look-alike options (Option A to F). Click the one option that exactly matches the reference you saw.")


@dataclass(frozen=True)
class ProbeSpec:
    id: str
    family: str
    title: str
    seed: int


PROBE = [ProbeSpec(f"probe_{i+1:02d}_{fam}", fam, f"Probe {i+1:02d}", 1000 + i) for i, fam in enumerate(
    ["dotgrid", "bars", "clock", "needle", "polygon", "glyph", "swatch", "leds", "pin", "label", "rows", "pie"])]


def app_source(p: ProbeSpec) -> str:
    return COMMON.replace("__SEED__", str(p.seed)).replace("__TITLE__", repr(p.title)).replace("__ITEM__", ITEMS[p.family])


GRADE = """
import json, os
st = json.load(open('/tmp/gui_result.json')) if os.path.exists('/tmp/gui_result.json') else {}
ok = bool(st) and st.get('chosen') == st.get('truth')
print(json.dumps({'score': 1.0 if ok else 0.0, 'passed': ok, 'detail': f'state={st}'}))
"""


def get_probe_tasks():
    return [TaskSpec(id=p.id, domain="pixel_probe", smoke=False, instruction=INSTR.format(title=p.title),
                     setup_py=_gui_launcher_setup(app_source(p)), grade_py=GRADE, max_steps=25, timeout_s=240) for p in PROBE]


if __name__ == "__main__":
    for t in get_probe_tasks():
        print(t.id, hashlib.sha256((t.setup_py + t.grade_py + t.instruction).encode()).hexdigest()[:12])
