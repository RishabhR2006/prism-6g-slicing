"""
Bottleneck Analysis Experiment
Tests:
1. Max UEs a single gNB can handle
2. How multi-gNB scales
3. Slice type influence on each other
4. Inter-slice interference patterns
Saves all results to JSON + CSV + plots
"""
import subprocess, os, sys, time, json
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec

NS3_DIR  = os.path.expanduser("~/ns-3-mmwave-oran")
OUT_DIR  = os.path.expanduser("~/slice-ml-env/bottleneck_results")
os.makedirs(OUT_DIR, exist_ok=True)

sys.path.insert(0, os.path.expanduser("~/slice-ml-env"))
from data_loader import load_e2_pdcp, load_mac, load_rx, build_features

# ── SLICE MAPPING ─────────────────────────────────────────
def get_slice(rnti, ues_per_gnb):
    r = ((rnti - 1) % ues_per_gnb) + 1
    embb_end  = round(0.40 * ues_per_gnb)
    urllc_end = round(0.70 * ues_per_gnb)
    if r <= embb_end:  return "eMBB"
    if r <= urllc_end: return "URLLC"
    return "mIoT"

# ── RUN ONE SIMULATION ────────────────────────────────────
def run_sim(n_gnb, ues_per_gnb, seed=42, simtime=30):
    """Run simulation and return path to data files."""
    run_label = f"gnb{n_gnb}_ues{ues_per_gnb}_seed{seed}"
    save_dir  = f"{OUT_DIR}/{run_label}"
    os.makedirs(save_dir, exist_ok=True)

    # Update scenario file
    scenario = f"{NS3_DIR}/scratch/scenario-slice.cc"
    with open(scenario, 'r') as f:
        content = f.read()
    import re
    content = re.sub(
        r'uint8_t nMmWaveEnbNodes = \d+;',
        f'uint8_t nMmWaveEnbNodes = {n_gnb};',
        content
    )
    with open(scenario, 'w') as f:
        f.write(content)

    # Build
    result = subprocess.run(
        ['./ns3', 'build'],
        cwd=NS3_DIR, capture_output=True, text=True
    )
    if result.returncode != 0:
        print(f"    Build failed: {result.stderr[-200:]}")
        return None

    # Clean old traces
    subprocess.run('./delete_traces.sh', shell=True,
                   cwd=NS3_DIR, capture_output=True)

    # Run
    cmd = (
        f"./ns3 run \"scratch/scenario-slice "
        f"--RngRun={seed} --simTime={simtime} "
        f"--configuration=0 --ues={ues_per_gnb} "
        f"--trafficModel=3 --enableTraces=1 "
        f"--e2lteEnabled=1 --e2nrEnabled=1 "
        f"--e2du=1 --e2cuUp=1 --e2cuCp=1 "
        f"--enableE2FileLogging=1 "
        f"--reducedPmValues=0 --basicCellId=1 "
        f"--indicationPeriodicity=0.02 "
        f"--outageThreshold=-5.0 "
        f"--handoverMode=DynamicTtt "
        f"--minSpeed=2.0 --maxSpeed=4.0 "
        f"--numberOfRaPreambles=40 "
        f"--rlcAmEnabled=false --bufferSize=10 "
        f"--dataRate=0 "
        f"--controlFileName=es_actions_for_ns3.csv "
        f"--heuristicType=0 "
        f"--probOn=0.6038 --probIdle=0.3854 "
        f"--probSleep=0.0107 --probOff=0.2 "
        f"--sinrTh=73.0 "
        f"--bsOn={n_gnb} --bsIdle=0 "
        f"--bsSleep=0 --bsOff=0 "
        f"--nBsNoUesAlloc=-1 --positionAllocator=0\""
    )
    t0 = time.time()
    result = subprocess.run(cmd, shell=True, cwd=NS3_DIR,
                            capture_output=True, text=True,
                            timeout=14400)
    elapsed = time.time() - t0

    # Check crash
    crashed = result.returncode != 0
    sim_time_reached = 0
    e2_path = f"{NS3_DIR}/DlE2PdcpStats.txt"
    lines   = 0

    if os.path.exists(e2_path):
        with open(e2_path) as f:
            all_lines = f.readlines()
        lines = len(all_lines)
        if lines > 1:
            try:
                sim_time_reached = float(all_lines[-1].split()[0])
            except:
                sim_time_reached = 0

        # Save data files
        for fname in ['DlE2PdcpStats.txt','DlMacStats.txt',
                      'RxPacketTrace.txt']:
            src = f"{NS3_DIR}/{fname}"
            if os.path.exists(src):
                subprocess.run(['cp', src, f"{save_dir}/{fname}"])

    return {
        'label':            run_label,
        'save_dir':         save_dir,
        'n_gnb':            n_gnb,
        'ues_per_gnb':      ues_per_gnb,
        'total_ues':        n_gnb * ues_per_gnb,
        'seed':             seed,
        'crashed':          crashed,
        'sim_time_reached': sim_time_reached,
        'lines':            lines,
        'wall_time_s':      round(elapsed, 1),
        'stable':           not crashed and sim_time_reached > 10,
    }

# ── ANALYSE ONE RUN ───────────────────────────────────────
def analyse_run(run_info):
    """Extract KPIs from saved data files."""
    save_dir     = run_info['save_dir']
    ues_per_gnb  = run_info['ues_per_gnb']
    e2_path  = f"{save_dir}/DlE2PdcpStats.txt"
    mac_path = f"{save_dir}/DlMacStats.txt"
    rx_path  = f"{save_dir}/RxPacketTrace.txt"

    if not os.path.exists(e2_path):
        return None

    try:
        e2_df  = load_e2_pdcp(e2_path)
        mac_df = load_mac(mac_path) if os.path.exists(mac_path) else pd.DataFrame()

        if len(e2_df) < 20:
            return None

        # Skip warmup (first 5 seconds)
        e2_stable = e2_df[e2_df['time'] > 5.0]
        if len(e2_stable) < 10:
            e2_stable = e2_df

        # Add slice labels
        e2_stable = e2_stable.copy()
        e2_stable['slice'] = e2_stable['RNTI'].apply(
            lambda r: get_slice(r, ues_per_gnb))

        # Overall KPIs
        # Fix: group by time window first then sum
        tput_per_window = e2_stable.groupby(e2_stable['time'].round(1))['throughput_mbps'].sum()
        kpis = {
            'total_tput_mbps':  tput_per_window.mean(),
            'mean_tput_mbps':   e2_stable['throughput_mbps'].mean(),
            'max_tput_mbps':    e2_stable['throughput_mbps'].max(),
            'mean_delay_ms':    e2_stable['delay'].mean() * 1000,
            'max_delay_ms':     e2_stable['delay'].max()  * 1000,
            'p95_delay_ms':     e2_stable['delay'].quantile(0.95) * 1000,
            'mean_loss':        e2_stable['loss_rate'].mean(),
            'max_loss':         e2_stable['loss_rate'].max(),
            'active_ues_mean':  e2_stable['RNTI'].nunique(),
            'tx_bytes_total':   e2_stable['TxBytes'].sum(),
            'rx_bytes_total':   e2_stable['RxBytes'].sum(),
        }

        # Per-slice KPIs
        slice_kpis = {}
        for sl in ['eMBB', 'URLLC', 'mIoT']:
            ws = e2_stable[e2_stable['slice'] == sl]
            if len(ws) == 0:
                slice_kpis[sl] = {}
                continue
            slice_kpis[sl] = {
                'ue_count':      ws['RNTI'].nunique(),
                'tput_mean':     ws['throughput_mbps'].mean(),
                'tput_total':    ws['throughput_mbps'].sum(),
                'delay_mean_ms': ws['delay'].mean() * 1000,
                'delay_p95_ms':  ws['delay'].quantile(0.95) * 1000,
                'loss_mean':     ws['loss_rate'].mean(),
                'loss_max':      ws['loss_rate'].max(),
            }

        # MCS (channel quality proxy for PRB)
        if len(mac_df) > 0:
            mac_stable = mac_df[mac_df['time'] > 5.0]
            kpis['mcs_mean'] = mac_stable['mcsTb1'].mean() if len(mac_stable) else 0
            kpis['mcs_std']  = mac_stable['mcsTb1'].std()  if len(mac_stable) else 0
        else:
            kpis['mcs_mean'] = 0
            kpis['mcs_std']  = 0

        # SLA compliance per slice
        sla = {
            'eMBB_tput_ok':  slice_kpis.get('eMBB',{}).get('tput_mean',0) >= 1.0,
            'URLLC_delay_ok':slice_kpis.get('URLLC',{}).get('delay_mean_ms',9999) <= 10.0,
            'mIoT_loss_ok':  slice_kpis.get('mIoT',{}).get('loss_mean',1) <= 0.1,
        }

        return {**kpis, 'per_slice': slice_kpis, 'sla': sla}

    except Exception as ex:
        print(f"    Analysis error: {ex}")
        return None

# ═══════════════════════════════════════════════════════════
# EXPERIMENTS
# ═══════════════════════════════════════════════════════════

def experiment_1_single_gnb_capacity():
    """
    Experiment 1: How many UEs can 1 gNB handle?
    Tests UE counts: 5, 10, 15, 20, 25, 30, 40, 50
    """
    print("\n" + "="*60)
    print("  EXPERIMENT 1: Single gNB Capacity")
    print("  Question: How many UEs can 1 gNB handle stably?")
    print("="*60)

    ue_counts = [5, 17, 30]
    results   = []

    for ues in ue_counts:
        print(f"\n  Testing: 1 gNB × {ues} UEs...")
        info = run_sim(n_gnb=1, ues_per_gnb=ues, seed=42, simtime=30)
        if info is None:
            print(f"    FAILED to run")
            continue

        kpis = analyse_run(info) if info['stable'] else None
        row  = {**info, 'kpis': kpis}
        results.append(row)

        status = "✅ STABLE" if info['stable'] else "❌ CRASHED"
        print(f"    {status} | sim={info['sim_time_reached']:.1f}s "
              f"| lines={info['lines']}")
        if kpis:
            print(f"    Throughput={kpis['total_tput_mbps']:.1f}Mbps "
                  f"| Latency={kpis['mean_delay_ms']:.1f}ms "
                  f"| Loss={kpis['mean_loss']:.3f}")

    return results

def experiment_2_multi_gnb_scaling():
    """
    Experiment 2: How does performance scale with more gNBs?
    Keeps total UEs constant at ~51, varies gNB count
    """
    print("\n" + "="*60)
    print("  EXPERIMENT 2: Multi-gNB Scaling")
    print("  Question: Does adding gNBs improve performance?")
    print("="*60)

    configs = [
        (3, 17, "3 gNBs x 17 UEs"),
        (3, 30, "3 gNBs x 30 UEs"),
        (5, 10, "5 gNBs x 10 UEs"),
    ]
    results = []

    for n_gnb, ues_per_gnb, label in configs:
        print(f"\n  Testing: {label} (total={n_gnb*ues_per_gnb} UEs)...")
        info = run_sim(n_gnb=n_gnb, ues_per_gnb=ues_per_gnb,
                       seed=42, simtime=30)
        if info is None:
            continue
        info['config_label'] = label
        kpis = analyse_run(info) if info['stable'] else None
        info['kpis'] = kpis
        results.append(info)

        status = "✅ STABLE" if info['stable'] else "❌ CRASHED"
        print(f"    {status} | sim={info['sim_time_reached']:.1f}s")
        if kpis:
            print(f"    Total tput={kpis['total_tput_mbps']:.1f}Mbps "
                  f"| Latency={kpis['mean_delay_ms']:.1f}ms")

    return results

def experiment_3_slice_interference():
    """
    Experiment 3: How do slices influence each other?
    Tests different slice mix ratios
    """
    print("\n" + "="*60)
    print("  EXPERIMENT 3: Slice Interference Analysis")
    print("  Question: How does slice mix affect each slice type?")
    print("="*60)

    # We vary traffic model to simulate different slice dominance
    configs = [
        (42,  3, "Mixed (40% eMBB, 30% URLLC, 30% mIoT)"),
        (100, 0, "Full buffer — eMBB dominant"),
        (101, 2, "Bursty — URLLC/spike dominant"),
        (102, 1, "Half bursty — balanced load"),
    ]
    results = []

    for seed, traffic_model, label in configs:
        print(f"\n  Testing: {label}...")

        # Temporarily modify traffic model in run script
        run_script = f"{NS3_DIR}/run-scenario-slice.sh"
        with open(run_script, 'r') as f:
            content = f.read()
        import re
        content = re.sub(r'--trafficModel=\d+',
                         f'--trafficModel={traffic_model}', content)
        content = re.sub(r'--RngRun=\d+',
                         f'--RngRun={seed}', content)
        with open(run_script, 'w') as f:
            f.write(content)

        info = run_sim(n_gnb=3, ues_per_gnb=17,
                       seed=seed, simtime=30)
        if info is None:
            continue
        info['config_label'] = label
        info['traffic_model'] = traffic_model
        kpis = analyse_run(info) if info['stable'] else None
        info['kpis'] = kpis
        results.append(info)

        if kpis and kpis.get('per_slice'):
            print(f"    eMBB:  tput={kpis['per_slice'].get('eMBB',{}).get('tput_mean',0):.2f}Mbps "
                  f"delay={kpis['per_slice'].get('eMBB',{}).get('delay_mean_ms',0):.1f}ms")
            print(f"    URLLC: tput={kpis['per_slice'].get('URLLC',{}).get('tput_mean',0):.2f}Mbps "
                  f"delay={kpis['per_slice'].get('URLLC',{}).get('delay_mean_ms',0):.1f}ms")
            print(f"    mIoT:  tput={kpis['per_slice'].get('mIoT',{}).get('tput_mean',0):.2f}Mbps "
                  f"delay={kpis['per_slice'].get('mIoT',{}).get('delay_mean_ms',0):.1f}ms")

    # Restore original traffic model
    with open(run_script, 'r') as f:
        content = f.read()
    content = re.sub(r'--trafficModel=\d+', '--trafficModel=3', content)
    content = re.sub(r'--RngRun=\d+', '--RngRun=500', content)
    with open(run_script, 'w') as f:
        f.write(content)

    return results

# ═══════════════════════════════════════════════════════════
# PLOTTING
# ═══════════════════════════════════════════════════════════

def plot_experiment_1(results):
    stable = [r for r in results if r['stable'] and r['kpis']]
    if not stable:
        return

    ues   = [r['ues_per_gnb'] for r in stable]
    tput  = [r['kpis']['total_tput_mbps'] for r in stable]
    delay = [r['kpis']['mean_delay_ms']   for r in stable]
    loss  = [r['kpis']['mean_loss']       for r in stable]
    mcs   = [r['kpis']['mcs_mean']        for r in stable]

    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    fig.suptitle('Experiment 1: Single gNB Capacity Analysis',
                 fontsize=16, fontweight='bold')

    # Throughput vs UEs
    axes[0,0].plot(ues, tput, 'bo-', linewidth=2, markersize=8)
    axes[0,0].set_title('Total Throughput vs UE Count')
    axes[0,0].set_xlabel('Number of UEs')
    axes[0,0].set_ylabel('Total Throughput (Mbps)')
    axes[0,0].grid(True, alpha=0.3)
    for x, y in zip(ues, tput):
        axes[0,0].annotate(f'{y:.0f}', (x,y),
                           textcoords="offset points", xytext=(0,10),
                           ha='center', fontsize=9)

    # Latency vs UEs
    axes[0,1].plot(ues, delay, 'ro-', linewidth=2, markersize=8)
    axes[0,1].set_title('Mean Latency vs UE Count')
    axes[0,1].set_xlabel('Number of UEs')
    axes[0,1].set_ylabel('Mean Latency (ms)')
    axes[0,1].grid(True, alpha=0.3)
    axes[0,1].axhline(y=100, color='orange', linestyle='--',
                      label='eMBB SLA (100ms)')
    axes[0,1].axhline(y=1, color='red', linestyle='--',
                      label='URLLC SLA (1ms)')
    axes[0,1].legend(fontsize=8)

    # Packet Loss vs UEs
    axes[1,0].plot(ues, [l*100 for l in loss], 'go-',
                   linewidth=2, markersize=8)
    axes[1,0].set_title('Packet Loss Rate vs UE Count')
    axes[1,0].set_xlabel('Number of UEs')
    axes[1,0].set_ylabel('Packet Loss (%)')
    axes[1,0].grid(True, alpha=0.3)
    axes[1,0].axhline(y=5, color='red', linestyle='--',
                      label='5% loss threshold')
    axes[1,0].legend()

    # MCS vs UEs (channel quality)
    axes[1,1].plot(ues, mcs, 'mo-', linewidth=2, markersize=8)
    axes[1,1].set_title('MCS Index vs UE Count\n(higher = better channel use)')
    axes[1,1].set_xlabel('Number of UEs')
    axes[1,1].set_ylabel('Mean MCS Index (0-28)')
    axes[1,1].grid(True, alpha=0.3)

    # Mark bottleneck point
    if len(ues) > 1:
        # Find where loss > 10% or delay > 500ms
        for i, r in enumerate(stable):
            if r['kpis']['mean_loss'] > 0.1 or \
               r['kpis']['mean_delay_ms'] > 500:
                for ax in axes.flat:
                    ax.axvline(x=ues[i], color='red',
                               linestyle=':', alpha=0.7,
                               label=f'Bottleneck at {ues[i]} UEs')
                break

    plt.tight_layout()
    plt.savefig(f"{OUT_DIR}/exp1_single_gnb_capacity.png",
                dpi=150, bbox_inches='tight')
    plt.close()
    print(f"\n  Plot saved: exp1_single_gnb_capacity.png")

def plot_experiment_2(results):
    stable = [r for r in results
              if r.get('stable') and r.get('kpis')]
    if not stable:
        return

    labels     = [r.get('config_label','') for r in stable]
    total_ues  = [r['total_ues']                       for r in stable]
    tput       = [r['kpis']['total_tput_mbps']         for r in stable]
    delay      = [r['kpis']['mean_delay_ms']           for r in stable]
    loss       = [r['kpis']['mean_loss'] * 100         for r in stable]

    x = np.arange(len(labels))
    fig, axes = plt.subplots(1, 3, figsize=(16, 6))
    fig.suptitle('Experiment 2: Multi-gNB Scaling Analysis',
                 fontsize=16, fontweight='bold')

    colors = ['#1B4FBF','#065F46','#B45309','#991B1B','#5B21B6']

    axes[0].bar(x, tput, color=colors[:len(x)], alpha=0.8)
    axes[0].set_title('Total Throughput')
    axes[0].set_ylabel('Throughput (Mbps)')
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(labels, rotation=20, ha='right', fontsize=8)
    axes[0].grid(True, alpha=0.3, axis='y')
    for i, v in enumerate(tput):
        axes[0].text(i, v+0.5, f'{v:.0f}', ha='center', fontsize=9)

    axes[1].bar(x, delay, color=colors[:len(x)], alpha=0.8)
    axes[1].set_title('Mean Latency')
    axes[1].set_ylabel('Latency (ms)')
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(labels, rotation=20, ha='right', fontsize=8)
    axes[1].grid(True, alpha=0.3, axis='y')

    axes[2].bar(x, loss, color=colors[:len(x)], alpha=0.8)
    axes[2].set_title('Packet Loss Rate')
    axes[2].set_ylabel('Loss (%)')
    axes[2].set_xticks(x)
    axes[2].set_xticklabels(labels, rotation=20, ha='right', fontsize=8)
    axes[2].grid(True, alpha=0.3, axis='y')

    plt.tight_layout()
    plt.savefig(f"{OUT_DIR}/exp2_multi_gnb_scaling.png",
                dpi=150, bbox_inches='tight')
    plt.close()
    print(f"  Plot saved: exp2_multi_gnb_scaling.png")

def plot_experiment_3(results):
    stable = [r for r in results
              if r.get('stable') and r.get('kpis')
              and r['kpis'].get('per_slice')]
    if not stable:
        return

    slices = ['eMBB', 'URLLC', 'mIoT']
    labels = [r.get('config_label','') for r in stable]
    x      = np.arange(len(labels))
    width  = 0.25
    colors = {'eMBB':'#1B4FBF', 'URLLC':'#B45309', 'mIoT':'#065F46'}

    fig, axes = plt.subplots(1, 3, figsize=(16, 6))
    fig.suptitle('Experiment 3: Inter-Slice Interference Analysis',
                 fontsize=16, fontweight='bold')

    # Per-slice throughput
    for j, sl in enumerate(slices):
        vals = [r['kpis']['per_slice'].get(sl,{}).get('tput_mean',0)
                for r in stable]
        axes[0].bar(x + j*width, vals, width,
                    label=sl, color=colors[sl], alpha=0.8)
    axes[0].set_title('Per-Slice Throughput')
    axes[0].set_ylabel('Mean Throughput (Mbps)')
    axes[0].set_xticks(x + width)
    axes[0].set_xticklabels(labels, rotation=15, ha='right', fontsize=8)
    axes[0].legend()
    axes[0].grid(True, alpha=0.3, axis='y')

    # Per-slice latency
    for j, sl in enumerate(slices):
        vals = [r['kpis']['per_slice'].get(sl,{}).get('delay_mean_ms',0)
                for r in stable]
        axes[1].bar(x + j*width, vals, width,
                    label=sl, color=colors[sl], alpha=0.8)
    axes[1].set_title('Per-Slice Latency')
    axes[1].set_ylabel('Mean Latency (ms)')
    axes[1].set_xticks(x + width)
    axes[1].set_xticklabels(labels, rotation=15, ha='right', fontsize=8)
    axes[1].legend()
    axes[1].grid(True, alpha=0.3, axis='y')
    axes[1].axhline(y=1, color='red', linestyle='--',
                    label='URLLC limit (1ms)', linewidth=1)

    # Per-slice loss
    for j, sl in enumerate(slices):
        vals = [r['kpis']['per_slice'].get(sl,{}).get('loss_mean',0)*100
                for r in stable]
        axes[2].bar(x + j*width, vals, width,
                    label=sl, color=colors[sl], alpha=0.8)
    axes[2].set_title('Per-Slice Packet Loss')
    axes[2].set_ylabel('Loss Rate (%)')
    axes[2].set_xticks(x + width)
    axes[2].set_xticklabels(labels, rotation=15, ha='right', fontsize=8)
    axes[2].legend()
    axes[2].grid(True, alpha=0.3, axis='y')

    plt.tight_layout()
    plt.savefig(f"{OUT_DIR}/exp3_slice_interference.png",
                dpi=150, bbox_inches='tight')
    plt.close()
    print(f"  Plot saved: exp3_slice_interference.png")

# ═══════════════════════════════════════════════════════════
# SAVE RESULTS
# ═══════════════════════════════════════════════════════════

def save_results(exp1, exp2, exp3):
    def clean(obj):
        if isinstance(obj, dict):
            return {k: clean(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [clean(v) for v in obj]
        if isinstance(obj, (np.integer,)): return int(obj)
        if isinstance(obj, (np.floating,)): return float(obj)
        if isinstance(obj, bool): return obj
        return obj

    all_results = {
        'experiment_1_single_gnb': clean(exp1),
        'experiment_2_multi_gnb':  clean(exp2),
        'experiment_3_slice_mix':  clean(exp3),
    }

    with open(f"{OUT_DIR}/bottleneck_results.json", 'w') as f:
        json.dump(all_results, f, indent=2)

    # CSV summary
    rows = []
    for r in exp1 + exp2 + exp3:
        kpis = r.get('kpis') or {}
        rows.append({
            'experiment':       'exp1' if r in exp1
                                else ('exp2' if r in exp2 else 'exp3'),
            'config':           r.get('config_label', r['label']),
            'n_gnb':            r['n_gnb'],
            'ues_per_gnb':      r['ues_per_gnb'],
            'total_ues':        r['total_ues'],
            'stable':           r['stable'],
            'sim_time_s':       r['sim_time_reached'],
            'total_tput_mbps':  kpis.get('total_tput_mbps', 0),
            'mean_delay_ms':    kpis.get('mean_delay_ms', 0),
            'mean_loss_pct':    kpis.get('mean_loss', 0) * 100,
            'mcs_mean':         kpis.get('mcs_mean', 0),
            'embb_tput':        kpis.get('per_slice',{}).get('eMBB',{}).get('tput_mean',0),
            'urllc_delay_ms':   kpis.get('per_slice',{}).get('URLLC',{}).get('delay_mean_ms',0),
            'miot_loss_pct':    kpis.get('per_slice',{}).get('mIoT',{}).get('loss_mean',0)*100,
        })

    pd.DataFrame(rows).to_csv(f"{OUT_DIR}/bottleneck_summary.csv",
                               index=False)
    print(f"\n  Results saved to {OUT_DIR}/")
    print(f"  - bottleneck_results.json")
    print(f"  - bottleneck_summary.csv")

# ═══════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════
def main():
    print("=" * 60)
    print("  BOTTLENECK & SLICE INTERFERENCE ANALYSIS")
    print("  3 Experiments — Results saved to JSON + CSV + PNG")
    print("=" * 60)
    print(f"\n  Output directory: {OUT_DIR}")

    t0 = time.time()

    print("\n  Running Experiment 1...")
    exp1 = experiment_1_single_gnb_capacity()
    plot_experiment_1(exp1)

    print("\n  Running Experiment 2...")
    exp2 = experiment_2_multi_gnb_scaling()
    plot_experiment_2(exp2)

    print("\n  Running Experiment 3...")
    exp3 = experiment_3_slice_interference()
    plot_experiment_3(exp3)

    save_results(exp1, exp2, exp3)

    elapsed = (time.time() - t0) / 60
    print(f"\n  Total time: {elapsed:.1f} minutes")

    # Print summary table
    print("\n" + "="*60)
    print("  BOTTLENECK SUMMARY")
    print("="*60)
    print(f"\n  EXP 1 — Single gNB Capacity:")
    for r in exp1:
        st = "✅" if r['stable'] else "❌"
        kpis = r.get('kpis') or {}
        tput = kpis.get('total_tput_mbps', 0)
        dly  = kpis.get('mean_delay_ms', 0)
        print(f"    {st} {r['ues_per_gnb']:3d} UEs | "
              f"tput={tput:6.1f}Mbps | delay={dly:8.1f}ms | "
              f"sim={r['sim_time_reached']:.1f}s")

    print(f"\n  EXP 2 — Multi-gNB Scaling:")
    for r in exp2:
        st = "✅" if r['stable'] else "❌"
        kpis = r.get('kpis') or {}
        tput = kpis.get('total_tput_mbps', 0)
        print(f"    {st} {r.get('config_label',r['label']):<30} | "
              f"tput={tput:6.1f}Mbps")

    print(f"\n  EXP 3 — Slice Interference:")
    for r in exp3:
        st = "✅" if r['stable'] else "❌"
        kpis = r.get('kpis') or {}
        ps   = kpis.get('per_slice', {})
        print(f"    {st} {r.get('config_label',''):<35}")
        for sl in ['eMBB','URLLC','mIoT']:
            sd = ps.get(sl, {})
            if sd:
                print(f"       {sl}: tput={sd.get('tput_mean',0):.2f}Mbps "
                      f"delay={sd.get('delay_mean_ms',0):.1f}ms "
                      f"loss={sd.get('loss_mean',0)*100:.1f}%")

    print("\n  ✅ BOTTLENECK ANALYSIS COMPLETE")
    print(f"  Check results in: {OUT_DIR}/")

if __name__ == "__main__":
    main()
