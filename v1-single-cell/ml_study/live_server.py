#!/usr/bin/env python3
"""
Live Demo Server for O-RAN Slice Management Project
Run this on your WSL2/Linux machine:
  python3 ~/oran-project/live_server.py

Then open in browser:
  http://localhost:8765
"""
import json, os, time, threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import subprocess

# ── PATHS ─────────────────────────────────────────────────
HOME        = Path.home()
BASE_DIR    = Path(os.environ.get("SLICE_ML_DIR", Path(__file__).resolve().parent))  # this ml_study folder
MODELS_DIR  = BASE_DIR / "models"
RUNS_DIR    = BASE_DIR / "runs"
NS3_DIR     = HOME / "ns-3-mmwave-oran"
FEATURES    = BASE_DIR / "data" / "features.parquet"

def safe_read_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except:
        return {}

def get_sim_status():
    """Check if simulation is currently running."""
    try:
        result = subprocess.run(
            ['pgrep', '-f', 'ns3.38'],
            capture_output=True, text=True
        )
        running = result.returncode == 0
        lines = 0
        simtime = 0.0
        e2_file = NS3_DIR / "DlE2PdcpStats.txt"
        if e2_file.exists():
            with open(e2_file) as f:
                all_lines = f.readlines()
            lines = len(all_lines)
            if lines > 1:
                try:
                    simtime = float(all_lines[-1].split()[0])
                except:
                    pass
        return {"running": running, "lines": lines, "simtime": round(simtime,2)}
    except:
        return {"running": False, "lines": 0, "simtime": 0.0}

def get_live_data():
    """Gather all live project data."""
    data = {
        "timestamp": time.time(),
        "metrics":   safe_read_json(MODELS_DIR / "metrics.json"),
        "anomaly":   safe_read_json(MODELS_DIR / "anomaly_results.json"),
        "e2e":       safe_read_json(MODELS_DIR / "e2e_results.json"),
        "trigger":   safe_read_json(MODELS_DIR / "trigger_results.json"),
        "sim":       get_sim_status(),
        "runs":      [],
        "features":  {},
    }

    # Run info
    if RUNS_DIR.exists():
        for seed_dir in sorted(RUNS_DIR.iterdir()):
            e2f = seed_dir / "DlE2PdcpStats.txt"
            if e2f.exists():
                try:
                    lines = sum(1 for _ in open(e2f))
                    last  = ""
                    with open(e2f) as f:
                        for line in f: last = line
                    simtime = float(last.split()[0]) if last else 0
                    data["runs"].append({
                        "seed":    seed_dir.name,
                        "lines":   lines,
                        "simtime": round(simtime,1)
                    })
                except:
                    pass

    # Feature matrix info
    if FEATURES.exists():
        try:
            import pandas as pd
            df = pd.read_parquet(FEATURES)
            data["features"] = {
                "rows":    len(df),
                "cols":    len(df.columns),
                "sla_viol":round(df["sla_violation"].mean()*100,1) if "sla_violation" in df else 0,
                "avg_tput":round(df["dl_tput_mean_mbps"].mean(),2) if "dl_tput_mean_mbps" in df else 0,
                "avg_delay":round(df["delay_mean_ms"].mean(),2)    if "delay_mean_ms" in df else 0,
                "time_max": round(df["time"].max(),2)              if "time" in df else 0,
            }
        except Exception as ex:
            data["features"] = {"error": str(ex)}

    return data

# ── HTML PAGE ─────────────────────────────────────────────
HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>O-RAN AI — Live Dashboard</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');
  :root{--bg:#0a0e1a;--card:#161f35;--border:#1e2d4a;--cyan:#00d4ff;--green:#10b981;--amber:#f59e0b;--red:#ef4444;--purple:#7c3aed;--white:#e2e8f0;--muted:#64748b;}
  *{box-sizing:border-box;margin:0;padding:0;}
  body{background:var(--bg);color:var(--white);font-family:'Space Grotesk',sans-serif;min-height:100vh;}
  nav{background:rgba(10,14,26,.97);border-bottom:1px solid var(--border);padding:0 2rem;display:flex;align-items:center;height:54px;position:sticky;top:0;z-index:100;}
  .logo{color:var(--cyan);font-weight:700;font-size:.95rem;margin-right:2rem;}
  .live-badge{background:rgba(16,185,129,.1);border:1px solid rgba(16,185,129,.3);color:var(--green);padding:3px 10px;border-radius:4px;font-size:.72rem;display:flex;align-items:center;gap:6px;margin-left:auto;}
  .pulse{width:7px;height:7px;background:var(--green);border-radius:50%;animation:pulse 1.5s infinite;}
  @keyframes pulse{0%,100%{opacity:1}50%{opacity:.4}}
  .refresh-info{font-size:.7rem;color:var(--muted);margin-left:1rem;}
  main{max-width:1400px;margin:0 auto;padding:2rem;}
  h2{font-size:1.2rem;font-weight:600;color:var(--cyan);margin-bottom:1rem;}
  h3{font-size:.95rem;font-weight:600;margin-bottom:.6rem;}
  .grid-5{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:1rem;margin-bottom:1.5rem;}
  .grid-3{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:1.2rem;margin-bottom:1.5rem;}
  .grid-2{display:grid;grid-template-columns:repeat(auto-fit,minmax(460px,1fr));gap:1.2rem;margin-bottom:1.5rem;}
  .card{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:1.4rem;}
  .kpi{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:1.2rem;position:relative;overflow:hidden;}
  .kpi::before{content:'';position:absolute;top:0;left:0;right:0;height:3px;}
  .kpi.c::before{background:var(--cyan)}.kpi.g::before{background:var(--green)}.kpi.a::before{background:var(--amber)}.kpi.r::before{background:var(--red)}.kpi.p::before{background:var(--purple)}
  .kpi-val{font-size:2rem;font-weight:700;margin:.2rem 0;}
  .kpi-lbl{font-size:.68rem;color:var(--muted);text-transform:uppercase;letter-spacing:.06em;}
  .kpi-sub{font-size:.75rem;color:var(--muted);margin-top:.2rem;}
  .badge{display:inline-block;padding:2px 8px;border-radius:4px;font-size:.68rem;font-weight:600;margin-top:.4rem;}
  .bg{background:rgba(16,185,129,.12);color:var(--green);border:1px solid rgba(16,185,129,.25);}
  .ba{background:rgba(245,158,11,.12);color:var(--amber);border:1px solid rgba(245,158,11,.25);}
  .br{background:rgba(239,68,68,.12);color:var(--red);border:1px solid rgba(239,68,68,.25);}
  .metric-row{display:flex;align-items:center;gap:.8rem;margin-bottom:.6rem;}
  .metric-lbl{font-size:.8rem;min-width:160px;}
  .metric-bar{flex:1;height:7px;background:rgba(255,255,255,.06);border-radius:3px;overflow:hidden;}
  .metric-fill{height:100%;border-radius:3px;transition:width .8s ease;}
  .metric-val{font-size:.8rem;font-family:'JetBrains Mono',monospace;min-width:80px;text-align:right;}
  table{width:100%;border-collapse:collapse;font-size:.82rem;}
  th{text-align:left;padding:.6rem .8rem;border-bottom:1px solid var(--border);color:var(--muted);font-size:.68rem;text-transform:uppercase;letter-spacing:.06em;}
  td{padding:.6rem .8rem;border-bottom:1px solid rgba(30,45,74,.4);}
  tr:last-child td{border:none;}
  .mono{font-family:'JetBrains Mono',monospace;}
  .section{margin-bottom:3rem;}
  canvas{width:100%!important;display:block;}
  .sim-status{display:flex;align-items:center;gap:.8rem;padding:.8rem 1.2rem;border-radius:8px;margin-bottom:1rem;}
  .sim-on{background:rgba(16,185,129,.08);border:1px solid rgba(16,185,129,.2);}
  .sim-off{background:rgba(100,116,139,.08);border:1px solid rgba(100,116,139,.2);}
  footer{border-top:1px solid var(--border);padding:1rem 2rem;text-align:center;color:var(--muted);font-size:.72rem;}
</style>
</head>
<body>
<nav>
  <span class="logo">🛰 O-RAN Slice AI — Live Dashboard</span>
  <span class="refresh-info" id="refresh-info">Refreshing every 5s...</span>
  <div class="live-badge"><span class="pulse"></span> LIVE DATA</div>
</nav>
<main>

<!-- SIM STATUS -->
<div class="section">
  <div id="sim-status-box" class="sim-status sim-off">
    <span id="sim-icon">⏸</span>
    <div>
      <div style="font-weight:600;font-size:.9rem" id="sim-status-text">Checking simulation...</div>
      <div style="font-size:.75rem;color:var(--muted)" id="sim-detail"></div>
    </div>
  </div>
</div>

<!-- KPI CARDS -->
<div class="section">
  <h2>📊 Current Model Performance — Live from your metrics.json</h2>
  <div class="grid-5">
    <div class="kpi c"><div class="kpi-lbl">LSTM MAPE</div><div class="kpi-val" id="kpi-mape" style="color:var(--cyan)">—</div><div class="kpi-sub">Target &lt; 20%</div><div id="badge-mape" class="badge">—</div></div>
    <div class="kpi p"><div class="kpi-lbl">RMSE Throughput</div><div class="kpi-val" id="kpi-rmse-t" style="color:var(--purple)">—</div><div class="kpi-sub">Mbps · Target &lt;0.30</div><div id="badge-rmse" class="badge">—</div></div>
    <div class="kpi g"><div class="kpi-lbl">AE F1 Score</div><div class="kpi-val" id="kpi-f1" style="color:var(--green)">—</div><div class="kpi-sub">Target &gt; 0.85</div><div id="badge-f1" class="badge">—</div></div>
    <div class="kpi a"><div class="kpi-lbl">E2E Latency</div><div class="kpi-val" id="kpi-e2e" style="color:var(--amber)">—</div><div class="kpi-sub">ms · Target &lt;500ms</div><div id="badge-e2e" class="badge">—</div></div>
    <div class="kpi g"><div class="kpi-lbl">Cascade FPR</div><div class="kpi-val" id="kpi-fpr" style="color:var(--green)">—</div><div class="kpi-sub">Target &lt; 20%</div><div id="badge-fpr" class="badge">—</div></div>
  </div>
</div>

<!-- DATASET STATUS -->
<div class="section">
  <h2>🗃 Dataset Status — Live from your features.parquet</h2>
  <div class="grid-3">
    <div class="card">
      <h3>Feature Matrix</h3>
      <div class="metric-row"><div class="metric-lbl">Rows collected</div><div class="metric-bar"><div class="metric-fill" id="bar-rows" style="background:var(--cyan);width:0%"></div></div><div class="metric-val" id="val-rows">—</div></div>
      <div class="metric-row"><div class="metric-lbl">Features per row</div><div class="metric-bar"><div class="metric-fill" id="bar-cols" style="background:var(--purple);width:0%"></div></div><div class="metric-val" id="val-cols">—</div></div>
      <div class="metric-row"><div class="metric-lbl">SLA violations</div><div class="metric-bar"><div class="metric-fill" id="bar-sla" style="background:var(--amber);width:0%"></div></div><div class="metric-val" id="val-sla">—</div></div>
      <div class="metric-row"><div class="metric-lbl">Avg throughput</div><div class="metric-bar"><div class="metric-fill" id="bar-tput" style="background:var(--green);width:0%"></div></div><div class="metric-val" id="val-tput">—</div></div>
      <div class="metric-row"><div class="metric-lbl">Sim time covered</div><div class="metric-bar"><div class="metric-fill" id="bar-time" style="background:var(--blue);width:0%"></div></div><div class="metric-val" id="val-time">—</div></div>
    </div>
    <div class="card">
      <h3>Simulation Runs Collected</h3>
      <table>
        <thead><tr><th>Seed</th><th>Lines</th><th>Sim Time</th><th>Status</th></tr></thead>
        <tbody id="runs-table"></tbody>
      </table>
    </div>
    <div class="card">
      <h3>Current Simulation</h3>
      <canvas id="simProgressChart" height="160"></canvas>
    </div>
  </div>
</div>

<!-- ANOMALY RESULTS -->
<div class="section">
  <h2>🚨 Anomaly Detection Results — Live from anomaly_results.json</h2>
  <div class="grid-3">
    <div class="card">
      <h3>Isolation Forest</h3>
      <div id="iso-metrics"></div>
    </div>
    <div class="card">
      <h3>Autoencoder</h3>
      <div id="ae-metrics"></div>
    </div>
    <div class="card" style="border-color:rgba(16,185,129,.3)">
      <h3 style="color:var(--green)">★ Cascade (Production)</h3>
      <div id="cascade-metrics"></div>
    </div>
  </div>
</div>

<!-- FULL RESULTS TABLE -->
<div class="section">
  <h2>📋 Complete Results vs Targets</h2>
  <div class="card">
    <table>
      <thead><tr><th>Metric</th><th>Your Current Result</th><th>Target</th><th>Status</th></tr></thead>
      <tbody id="results-table"></tbody>
    </table>
  </div>
</div>

<!-- E2E -->
<div class="section">
  <h2>⚡ End-to-End Pipeline — Live from e2e_results.json</h2>
  <div class="grid-3">
    <div class="card"><h3>Samples Processed</h3><div id="e2e-samples" style="font-size:2rem;font-weight:700;color:var(--cyan)">—</div><div style="font-size:.78rem;color:var(--muted)">Total samples through pipeline</div></div>
    <div class="card"><h3>Anomalies Detected</h3><div id="e2e-anomalies" style="font-size:2rem;font-weight:700;color:var(--amber)">—</div><div style="font-size:.78rem;color:var(--muted)">Auto-triggered LSTM predictions</div></div>
    <div class="card"><h3>Pipeline Speed</h3><div id="e2e-speed" style="font-size:2rem;font-weight:700;color:var(--green)">—</div><div style="font-size:.78rem;color:var(--muted)">ms average end-to-end</div></div>
  </div>
</div>

</main>
<footer>O-RAN Slice AI Live Dashboard · Auto-refreshes every 5 seconds · Data from the ml_study models/ folder</footer>

<script>
let lastUpdate = Date.now();

function badge(val, target, higher=false) {
  const met = higher ? val >= target : val <= target;
  return met
    ? `<span class="badge bg">✅ ${met?'Target Met':'Below Target'}</span>`
    : `<span class="badge ba">⚠️ ${val > target*3 ? 'Needs Data' : 'Improving'}</span>`;
}

function bar(id, pct, maxPct=100) {
  const el = document.getElementById(id);
  if(el) el.style.width = Math.min(100, (pct/maxPct)*100) + '%';
}

function renderDetector(containerId, data, color) {
  if(!data) return;
  document.getElementById(containerId).innerHTML = `
    <div style="font-size:2rem;font-weight:700;color:${color};margin:.3rem 0">${data.F1?.toFixed(4)||'—'}</div>
    <div style="font-size:.72rem;color:var(--muted);margin-bottom:.8rem">F1 Score</div>
    <div class="metric-row"><div class="metric-lbl">Recall</div><div class="metric-bar"><div class="metric-fill" style="width:${(data.Recall||0)*100}%;background:${color}"></div></div><div class="metric-val">${((data.Recall||0)*100).toFixed(1)}%</div></div>
    <div class="metric-row"><div class="metric-lbl">FPR</div><div class="metric-bar"><div class="metric-fill" style="width:${(data.FPR||0)*100}%;background:var(--red)"></div></div><div class="metric-val">${((data.FPR||0)*100).toFixed(1)}%</div></div>
    <div style="display:grid;grid-template-columns:1fr 1fr 1fr 1fr;gap:.5rem;margin-top:.8rem;font-size:.78rem;text-align:center">
      <div style="background:rgba(16,185,129,.1);border-radius:4px;padding:.4rem"><div style="font-weight:600;color:var(--green)">${data.TP||0}</div><div style="color:var(--muted)">TP</div></div>
      <div style="background:rgba(239,68,68,.1);border-radius:4px;padding:.4rem"><div style="font-weight:600;color:var(--red)">${data.FP||0}</div><div style="color:var(--muted)">FP</div></div>
      <div style="background:rgba(16,185,129,.1);border-radius:4px;padding:.4rem"><div style="font-weight:600;color:var(--green)">${data.TN||0}</div><div style="color:var(--muted)">TN</div></div>
      <div style="background:rgba(239,68,68,.1);border-radius:4px;padding:.4rem"><div style="font-weight:600;color:var(--red)">${data.FN||0}</div><div style="color:var(--muted)">FN</div></div>
    </div>
  `;
}

function updateDashboard(data) {
  lastUpdate = Date.now();
  document.getElementById('refresh-info').textContent =
    `Last updated: ${new Date().toLocaleTimeString()}`;

  // Sim status
  const sim = data.sim || {};
  const simBox = document.getElementById('sim-status-box');
  simBox.className = 'sim-status ' + (sim.running ? 'sim-on' : 'sim-off');
  document.getElementById('sim-icon').textContent = sim.running ? '▶' : '⏸';
  document.getElementById('sim-status-text').textContent =
    sim.running ? '🟢 Simulation RUNNING' : '⏸ No simulation running';
  document.getElementById('sim-detail').textContent =
    `Lines: ${(sim.lines||0).toLocaleString()} · Sim time reached: ${sim.simtime||0}s`;

  // KPI Cards
  const m = data.metrics || {};
  if(m.MAPE !== undefined) {
    const mape = m.MAPE;
    document.getElementById('kpi-mape').textContent = mape.toFixed(2) + '%';
    document.getElementById('badge-mape').outerHTML =
      `<div id="badge-mape" class="badge ${mape<20?'bg':'ba'}">${mape<20?'✅ Target Met':'⚠️ Improving'}</div>`;
  }
  if(m.RMSE) {
    const rmse = m.RMSE[0];
    document.getElementById('kpi-rmse-t').textContent = rmse.toFixed(4);
    document.getElementById('badge-rmse').outerHTML =
      `<div id="badge-rmse" class="badge ${rmse<0.3?'bg':'ba'}">${rmse<0.3?'✅ Met':'⚠️ Needs Data'}</div>`;
  }

  // Anomaly
  const an = data.anomaly || {};
  if(an.Autoencoder) {
    document.getElementById('kpi-f1').textContent = (an.Autoencoder.F1||0).toFixed(4);
    const f1 = an.Autoencoder.F1||0;
    document.getElementById('badge-f1').outerHTML =
      `<div id="badge-f1" class="badge ${f1>0.85?'bg':'ba'}">${f1>0.85?'✅ Target Met':'⚠️ Below'}</div>`;
    renderDetector('iso-metrics', an['Isolation Forest'], 'var(--cyan)');
    renderDetector('ae-metrics', an['Autoencoder'], 'var(--purple)');
    renderDetector('cascade-metrics', an['Cascade'], 'var(--green)');
    if(an.Cascade) {
      document.getElementById('kpi-fpr').textContent = ((an.Cascade.FPR||0)*100).toFixed(1)+'%';
      const fpr = (an.Cascade.FPR||0)*100;
      document.getElementById('badge-fpr').outerHTML =
        `<div id="badge-fpr" class="badge ${fpr<20?'bg':'ba'}">${fpr<20?'✅ Met':'⚠️'}</div>`;
    }
  }

  // E2E
  const e2e = data.e2e || {};
  document.getElementById('e2e-samples').textContent   = e2e.total_samples||'—';
  document.getElementById('e2e-anomalies').textContent = e2e.anomalies||'—';
  document.getElementById('e2e-speed').textContent     = e2e.avg_e2e_ms ? e2e.avg_e2e_ms.toFixed(2)+'ms' : '—';
  document.getElementById('kpi-e2e').textContent       = e2e.avg_e2e_ms ? e2e.avg_e2e_ms.toFixed(2) : '—';
  const latOk = (e2e.avg_e2e_ms||999) < 500;
  document.getElementById('badge-e2e').outerHTML =
    `<div id="badge-e2e" class="badge ${latOk?'bg':'br'}">${latOk?'✅ 188× faster':'❌'}</div>`;

  // Dataset
  const ft = data.features || {};
  if(ft.rows) {
    document.getElementById('val-rows').textContent = ft.rows.toLocaleString();
    document.getElementById('val-cols').textContent = ft.cols;
    document.getElementById('val-sla').textContent  = ft.sla_viol + '%';
    document.getElementById('val-tput').textContent = ft.avg_tput + ' Mbps';
    document.getElementById('val-time').textContent = ft.time_max + 's';
    bar('bar-rows', ft.rows, 5000);
    bar('bar-cols', ft.cols, 150);
    bar('bar-sla',  ft.sla_viol, 100);
    bar('bar-tput', ft.avg_tput, 100);
    bar('bar-time', ft.time_max, 300);
  }

  // Runs table
  const tbody = document.getElementById('runs-table');
  tbody.innerHTML = (data.runs||[]).map(r => `
    <tr>
      <td class="mono">${r.seed}</td>
      <td class="mono">${r.lines.toLocaleString()}</td>
      <td class="mono">${r.simtime}s</td>
      <td><span class="badge ${r.simtime>100?'bg':r.simtime>30?'ba':'br'}">${r.simtime>100?'✅ Good':r.simtime>30?'⚠️ Short':'❌ Too short'}</span></td>
    </tr>
  `).join('');

  // Results table
  const rows = [
    ['LSTM MAPE', m.MAPE?(m.MAPE.toFixed(2)+'%'):'—', '< 20%', m.MAPE&&m.MAPE<20],
    ['LSTM RMSE Throughput', m.RMSE?(m.RMSE[0].toFixed(4)+' Mbps'):'—', '< 0.30 Mbps', m.RMSE&&m.RMSE[0]<0.3],
    ['LSTM RMSE Latency', m.RMSE?(m.RMSE[1].toFixed(2)+'ms'):'—', '< 300ms', m.RMSE&&m.RMSE[1]<300],
    ['AE F1 Score', an.Autoencoder?(an.Autoencoder.F1.toFixed(4)):'—', '> 0.85', an.Autoencoder&&an.Autoencoder.F1>0.85],
    ['Cascade F1 Score', an.Cascade?(an.Cascade.F1.toFixed(4)):'—', '> 0.85', an.Cascade&&an.Cascade.F1>0.85],
    ['Cascade FPR', an.Cascade?(((an.Cascade.FPR||0)*100).toFixed(1)+'%'):'—', '< 20%', an.Cascade&&an.Cascade.FPR<0.2],
    ['E2E Avg Latency', e2e.avg_e2e_ms?(e2e.avg_e2e_ms.toFixed(2)+'ms'):'—', '< 500ms', e2e.avg_e2e_ms&&e2e.avg_e2e_ms<500],
    ['E2E Max Latency', e2e.max_e2e_ms?(e2e.max_e2e_ms.toFixed(2)+'ms'):'—', '< 500ms', e2e.max_e2e_ms&&e2e.max_e2e_ms<500],
    ['Training Rows', ft.rows?ft.rows.toLocaleString():'—', '> 900', ft.rows&&ft.rows>900],
    ['Features Extracted', ft.cols?ft.cols:'—', '> 40', ft.cols&&ft.cols>40],
  ];
  document.getElementById('results-table').innerHTML = rows.map(([name,val,target,ok]) => `
    <tr>
      <td>${name}</td>
      <td class="mono" style="color:${ok?'var(--green)':'var(--amber)'}">${val}</td>
      <td class="mono" style="color:var(--muted)">${target}</td>
      <td><span class="badge ${ok?'bg':'ba'}">${ok?'✅ Met':'⚠️ In Progress'}</span></td>
    </tr>
  `).join('');

  // Sim progress chart
  drawSimProgress(sim);
}

function drawSimProgress(sim) {
  const canvas = document.getElementById('simProgressChart');
  canvas.width = canvas.offsetWidth; canvas.height = 160;
  const ctx = canvas.getContext('2d');
  const W = canvas.width, H = canvas.height;
  ctx.clearRect(0,0,W,H);

  const target = 300, current = sim.simtime || 0;
  const pct = Math.min(100, (current/target)*100);

  // Background arc
  ctx.beginPath();
  ctx.arc(W/2, H/2+10, 55, Math.PI*0.75, Math.PI*2.25);
  ctx.strokeStyle = 'rgba(255,255,255,.06)';
  ctx.lineWidth = 12; ctx.lineCap = 'round'; ctx.stroke();

  // Progress arc
  const end = Math.PI*0.75 + (Math.PI*1.5)*(pct/100);
  const grad = ctx.createLinearGradient(0,0,W,0);
  grad.addColorStop(0, '#00d4ff'); grad.addColorStop(1, '#10b981');
  ctx.beginPath();
  ctx.arc(W/2, H/2+10, 55, Math.PI*0.75, end);
  ctx.strokeStyle = grad; ctx.lineWidth = 12; ctx.stroke();

  // Text
  ctx.fillStyle = '#e2e8f0'; ctx.font = 'bold 20px Space Grotesk';
  ctx.textAlign = 'center';
  ctx.fillText(current + 's', W/2, H/2+15);
  ctx.fillStyle = '#64748b'; ctx.font = '11px Space Grotesk';
  ctx.fillText(`of ${target}s target`, W/2, H/2+32);
  ctx.fillText(`${pct.toFixed(0)}% complete`, W/2, H/2+50);

  const statusColor = sim.running ? '#10b981' : '#64748b';
  ctx.fillStyle = statusColor; ctx.font = 'bold 11px Space Grotesk';
  ctx.fillText(sim.running ? '● RUNNING' : '● IDLE', W/2, H-10);
}

// ── FETCH LIVE DATA ───────────────────────────────────────
async function fetchAndUpdate() {
  try {
    const r = await fetch('/api/data');
    const data = await r.json();
    updateDashboard(data);
  } catch(e) {
    document.getElementById('refresh-info').textContent =
      'Connection error — is server running?';
  }
}

fetchAndUpdate();
setInterval(fetchAndUpdate, 5000);
</script>
</body>
</html>"""

# ── HTTP HANDLER ──────────────────────────────────────────
class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # suppress default logging

    def do_GET(self):
        if self.path == '/':
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.end_headers()
            self.wfile.write(HTML.encode())

        elif self.path == '/api/data':
            data = get_live_data()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps(data).encode())

        else:
            self.send_response(404)
            self.end_headers()

# ── MAIN ──────────────────────────────────────────────────
if __name__ == '__main__':
    PORT = 8765
    server = HTTPServer(('0.0.0.0', PORT), Handler)
    print(f"""
╔══════════════════════════════════════════════════════╗
║   O-RAN AI — Live Dashboard Server                  ║
╠══════════════════════════════════════════════════════╣
║   Open in your browser:                             ║
║   http://localhost:{PORT}                              ║
║                                                      ║
║   Dashboard auto-refreshes every 5 seconds          ║
║   Reading live data from this folder (ml_study/):    ║
║   • models/metrics.json                              ║
║   • models/anomaly_results.json                      ║
║   • models/e2e_results.json                          ║
║   • data/features.parquet                            ║
║   • runs/ (all seeds)                                ║
║   • ns-3 simulation (checks if running)             ║
║                                                      ║
║   Press Ctrl+C to stop                              ║
╚══════════════════════════════════════════════════════╝
    """)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
