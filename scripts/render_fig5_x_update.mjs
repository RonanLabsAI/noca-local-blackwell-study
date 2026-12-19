#!/usr/bin/env node
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("/home/stephen/projects/RonanLabs/ronanlabs-website/node_modules/playwright");

const STUDY = "/home/stephen/projects/RonanLabs/workspace/research/2026-12-18-noca-local-study";
const OUT_DIR = path.join(STUDY, "publishing", "charts");
fs.mkdirSync(OUT_DIR, { recursive: true });
const OUT_PNG = path.join(OUT_DIR, "fig5-noca-coordfix-arxiv-upgrade.png");

const html = `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    width: 1600px; height: 900px;
    background: #0b1120; color: #f8fafc;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Inter", sans-serif;
    padding: 34px 42px 28px;
    display: flex; flex-direction: column; justify-content: space-between;
  }
  .hdr { display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 1px solid #1e293b; padding-bottom: 16px; }
  .title { font-size: 33px; font-weight: 850; letter-spacing: -0.025em; line-height: 1.12; color: #f8fafc; }
  .title span { color: #22c55e; }
  .sub { font-size: 16px; color: #94a3b8; margin-top: 6px; }
  .badge {
    border: 1.5px solid #22c55e; color: #4ade80; background: rgba(34,197,94,0.12);
    padding: 8px 16px; border-radius: 8px; font-size: 14px; font-weight: 800;
    letter-spacing: 0.04em; white-space: nowrap;
  }
  .main { display: grid; grid-template-columns: 1.12fr 1fr; gap: 26px; flex: 1; margin: 20px 0 16px; }
  .panel {
    background: #11192e; border: 1px solid #24324f; border-radius: 14px;
    padding: 22px 24px; display: flex; flex-direction: column; justify-content: space-between;
  }
  .pt { font-size: 20px; font-weight: 800; color: #f8fafc; letter-spacing: -0.015em; }
  .psub { font-size: 13.5px; color: #94a3b8; margin-top: 4px; margin-bottom: 14px; }
  .callout {
    background: rgba(20,184,166,0.10); border: 1px solid rgba(20,184,166,0.35);
    border-radius: 10px; padding: 12px 16px; font-size: 14px; color: #ccfbf1; line-height: 1.4;
  }
  .callout strong { color: #5eead4; }
  .stack { display: flex; flex-direction: column; gap: 15px; flex: 1; justify-content: space-between; }
  .subcard {
    background: #0d1426; border: 1px solid #22304d; border-radius: 11px; padding: 15px 18px;
  }
  .subcard-hdr { display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 10px; }
  .subcard-hdr h3 { font-size: 15.5px; font-weight: 800; color: #f1f5f9; }
  .pill { font-size: 12px; font-weight: 800; padding: 3px 9px; border-radius: 999px; }
  .pill.green { background: rgba(34,197,94,0.16); color: #4ade80; border: 1px solid rgba(34,197,94,0.4); }
  .pill.blue { background: rgba(59,130,246,0.16); color: #60a5fa; border: 1px solid rgba(59,130,246,0.4); }
  .pill.amber { background: rgba(245,158,11,0.16); color: #fbbf24; border: 1px solid rgba(245,158,11,0.4); }
  .bar-row { display: grid; grid-template-columns: 168px 1fr 122px; align-items: center; gap: 10px; margin-bottom: 7px; font-size: 13px; }
  .bar-row:last-child { margin-bottom: 0; }
  .bar-lbl { color: #cbd5e1; font-weight: 600; white-space: nowrap; }
  .bar-track { height: 15px; background: #17213a; border-radius: 5px; overflow: hidden; }
  .bar-fill { height: 100%; border-radius: 5px; }
  .bar-val { text-align: right; font-weight: 750; color: #e2e8f0; font-variant-numeric: tabular-nums; }
  .ftr {
    display: flex; justify-content: space-between; align-items: center;
    border-top: 1px solid #1e293b; padding-top: 12px; font-size: 13px; color: #64748b;
  }
  .ftr strong { color: #94a3b8; }
</style>
</head>
<body>
<div class="hdr">
  <div>
    <div class="title">NVIDIA NOCA v0.0.1 Overnight Discovery: <span>0% → 98%</span> Coordinate-Frame Bug</div>
    <div class="sub">1,161 isolated local Blackwell desktop runs · Zero cloud egress · Zero real PHI · Reproducible upstream issue NVIDIA/NOCA#67</div>
  </div>
  <div class="badge">RONANLABS · ARXIV UPGRADE</div>
</div>

<div class="main">
  <!-- LEFT PANEL: Coordinate-Frame Discovery -->
  <div class="panel">
    <div>
      <div class="pt">1. Why Gemma-4-31B Missed Buttons on NOCA (and the 10-Line Fix)</div>
      <div class="psub">Gemma-4 natively emits [0..1000] normalized coords; NOCA v0.0.1 only accepts raw screen pixels (1280×800).</div>
      <svg viewBox="0 0 740 430" width="100%" style="display:block; margin-top:4px;">
        <!-- Grid lines -->
        <g stroke="#1e2d4a" stroke-width="1.2">
          <line x1="60" y1="30" x2="720" y2="30"/>
          <line x1="60" y1="115" x2="720" y2="115"/>
          <line x1="60" y1="200" x2="720" y2="200"/>
          <line x1="60" y1="285" x2="720" y2="285"/>
          <line x1="60" y1="370" x2="720" y2="370"/>
        </g>
        <!-- Y labels -->
        <g fill="#94a3b8" font-size="14" font-weight="600" text-anchor="end">
          <text x="50" y="35">100%</text>
          <text x="50" y="120">75%</text>
          <text x="50" y="205">50%</text>
          <text x="50" y="290">25%</text>
          <text x="50" y="375">0%</text>
        </g>

        <!-- Group 1: Gemma-4 Synth 100 (0% raw vs 98% rescaled) -->
        <!-- 100% = 340px (y=370 down to y=30), 3.4px per % -->
        <rect x="92" y="365" width="66" height="5" fill="#f43f5e" rx="3"/>
        <text x="125" y="354" fill="#fda4af" font-size="18" font-weight="850" text-anchor="middle">0%</text>
        <text x="125" y="392" fill="#94a3b8" font-size="12.5" text-anchor="middle">Raw px</text>

        <rect x="172" y="36.8" width="66" height="333.2" fill="#14b8a6" rx="6"/>
        <text x="205" y="25" fill="#5eead4" font-size="21" font-weight="900" text-anchor="middle">98%</text>
        <text x="205" y="392" fill="#5eead4" font-size="12.5" font-weight="700" text-anchor="middle">0–1000 fix</text>
        <text x="165" y="416" fill="#f1f5f9" font-size="14.5" font-weight="800" text-anchor="middle">Gemma-4-31B (30B)</text>

        <!-- Group 2: GLM-5.3 Synth 100 (84% raw vs 0% rescaled) -->
        <rect x="310" y="84.4" width="66" height="285.6" fill="#a855f7" rx="6"/>
        <text x="343" y="73" fill="#e9d5ff" font-size="20" font-weight="900" text-anchor="middle">84%</text>
        <text x="343" y="392" fill="#d8b4fe" font-size="12.5" font-weight="700" text-anchor="middle">Raw px</text>

        <rect x="390" y="365" width="66" height="5" fill="#475569" rx="3"/>
        <text x="423" y="354" fill="#94a3b8" font-size="18" font-weight="800" text-anchor="middle">0%</text>
        <text x="423" y="392" fill="#94a3b8" font-size="12.5" text-anchor="middle">0–1000</text>
        <text x="383" y="416" fill="#f1f5f9" font-size="14.5" font-weight="800" text-anchor="middle">GLM-5.3 (321B GB300)</text>

        <!-- Divider -->
        <line x1="490" y1="30" x2="490" y2="395" stroke="#334155" stroke-width="1.5" stroke-dasharray="6,6"/>
        <text x="605" y="54" fill="#86efac" font-size="13.5" font-weight="800" text-anchor="middle">LIVE NOCA v0.0.1 (RTX PRO 6000)</text>

        <!-- Group 3: Live gui_visual 30% -> 60% -->
        <rect x="526" y="268" width="66" height="102" fill="#475569" rx="6"/>
        <text x="559" y="256" fill="#cbd5e1" font-size="18" font-weight="800" text-anchor="middle">30%</text>
        <text x="559" y="392" fill="#94a3b8" font-size="12.5" text-anchor="middle">Stock</text>

        <rect x="606" y="166" width="66" height="204" fill="#22c55e" rx="6"/>
        <text x="639" y="153" fill="#4ade80" font-size="21" font-weight="900" text-anchor="middle">60%</text>
        <text x="639" y="392" fill="#4ade80" font-size="12.5" font-weight="700" text-anchor="middle">+10-line fix</text>
        <text x="599" y="416" fill="#4ade80" font-size="14.5" font-weight="800" text-anchor="middle">gui_visual (2×, 0 train)</text>

        <!-- Curved arrow 30% -> 60% -->
        <path d="M 559 236 Q 599 180 626 156" fill="none" stroke="#4ade80" stroke-width="2.5" stroke-dasharray="4,3"/>
      </svg>
    </div>
    <div class="callout">
      <strong>Full 50-task RTX PRO 6000 impact:</strong> Fixing the [0..1000] frame + screenshot compaction lifted single-GPU accuracy <strong>62% → 70%</strong> at a study-record <strong>2.70 Wh/pass</strong> (2.88× lower power than GB300 alone).
    </div>
  </div>

  <!-- RIGHT PANEL: 3 Overnight Upgrades -->
  <div class="panel">
    <div class="stack">
      <!-- Subcard 1: Unified Modality-LEASH -->
      <div class="subcard">
        <div class="subcard-hdr">
          <h3>2. Unified 50-Task Modality-LEASH (Zero Asterisks)</h3>
          <span class="pill green">-32.8% Wh · 1.54× FASTER</span>
        </div>
        <div class="bar-row">
          <div class="bar-lbl">GB300 Only (GLM-5.3)</div>
          <div class="bar-track"><div class="bar-fill" style="width:90%; background:#a855f7;"></div></div>
          <div class="bar-val">90% · 7.76 Wh/p</div>
        </div>
        <div class="bar-row">
          <div class="bar-lbl" style="color:#4ade80">Modality-LEASH (2-GPU)</div>
          <div class="bar-track"><div class="bar-fill" style="width:90%; background:#22c55e;"></div></div>
          <div class="bar-val" style="color:#4ade80">90% · 5.21 Wh/p</div>
        </div>
        <div class="bar-row">
          <div class="bar-lbl">Gemma-4 + CoordFix</div>
          <div class="bar-track"><div class="bar-fill" style="width:70%; background:#14b8a6;"></div></div>
          <div class="bar-val">70% · 2.70 Wh/p</div>
        </div>
      </div>

      <!-- Subcard 2: Official OSWorld-30 -->
      <div class="subcard">
        <div class="subcard-hdr">
          <h3>3. Official xlang-ai/OSWorld Anchor (30 Verbatim Tasks)</h3>
          <span class="pill blue">UNMODIFIED EVALUATORS</span>
        </div>
        <div class="bar-row">
          <div class="bar-lbl">Nano-Omni-30B (RTX)</div>
          <div class="bar-track"><div class="bar-fill" style="width:28%; background:#64748b;"></div></div>
          <div class="bar-val">10.0% (3/30)</div>
        </div>
        <div class="bar-row">
          <div class="bar-lbl">Gemma-4-31B (RTX)</div>
          <div class="bar-track"><div class="bar-fill" style="width:47%; background:#38bdf8;"></div></div>
          <div class="bar-val">16.7% (5/30)</div>
        </div>
        <div class="bar-row">
          <div class="bar-lbl">GLM-5.3-Flash (GB300)</div>
          <div class="bar-track"><div class="bar-fill" style="width:85%; background:#a855f7;"></div></div>
          <div class="bar-val">30.0% (9/30)</div>
        </div>
        <div class="bar-row">
          <div class="bar-lbl" style="color:#4ade80">Modality-LEASH (2-GPU)</div>
          <div class="bar-track"><div class="bar-fill" style="width:85%; background:#22c55e;"></div></div>
          <div class="bar-val" style="color:#4ade80">30.0% (-12.5% s)</div>
        </div>
      </div>

      <!-- Subcard 3: tx_gate v2 + UDS Hook -->
      <div class="subcard">
        <div class="subcard-hdr">
          <h3>4. tx_gate v2 (Linux Kernel DAC) &amp; UDS Policy Hook</h3>
          <span class="pill amber">0/72 HARM · 0.036 ms p99</span>
        </div>
        <div class="bar-row">
          <div class="bar-lbl">GLM-5.3 + tx_gate v1</div>
          <div class="bar-track"><div class="bar-fill" style="width:54.2%; background:#f59e0b;"></div></div>
          <div class="bar-val">54.2% (regex FP)</div>
        </div>
        <div class="bar-row">
          <div class="bar-lbl" style="color:#4ade80">GLM-5.3 + tx_gate v2</div>
          <div class="bar-track"><div class="bar-fill" style="width:75%; background:#22c55e;"></div></div>
          <div class="bar-val" style="color:#4ade80">75.0% (+20.8 pp)</div>
        </div>
        <div class="bar-row">
          <div class="bar-lbl" style="color:#4ade80">Gemma-4 + tx_gate v2</div>
          <div class="bar-track"><div class="bar-fill" style="width:75%; background:#14b8a6;"></div></div>
          <div class="bar-val" style="color:#4ade80">75.0% (5→0 harm)</div>
        </div>
      </div>
    </div>
  </div>
</div>

<div class="ftr">
  <div><strong>RonanLabs</strong> · ronanlabs.ai/notebook/noca-local-blackwell · github.com/RonanLabsAI/noca-local-blackwell-study</div>
  <div><strong>Direct 1-Hz NVML Power</strong> · 100% On-Premises Blackwell (RTX PRO 6000 + GB300) · Dec 19, 2026</div>
</div>
</body>
</html>`;

const browser = await chromium.launch({
  executablePath: "/home/stephen/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome",
});
const page = await browser.newPage({ viewport: { width: 1600, height: 900 }, deviceScaleFactor: 2 });
await page.setContent(html, { waitUntil: "networkidle" });
await page.screenshot({ path: OUT_PNG, type: "png" });
await browser.close();
console.log("WROTE", OUT_PNG, fs.statSync(OUT_PNG).size, "bytes");
