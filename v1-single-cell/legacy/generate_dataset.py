"""
Task 1.3 — Full Dataset Generation
Runs 15 scenarios: Poisson/bursty/mixed + spike/degradation/cascade/mobility
Combines all into one large dataset for LSTM training
"""
import subprocess, os, sys, time, json
import pandas as pd
import numpy as np

NS3_DIR  = os.path.expanduser("~/ns-3-mmwave-oran")
DATA_DIR = os.path.expanduser("~/slice-ml-env/runs")
os.makedirs(DATA_DIR, exist_ok=True)

sys.path.insert(0, os.path.expanduser("~/slice-ml-env"))
from data_loader import load_e2_pdcp, load_mac, load_rx, build_features, label_sla

SCENARIOS = [
    # Traffic models
    {"name":"poisson_baseline",  "seed":42,  "ues":17, "simtime":150, "traffic":0, "label":"normal",      "severity":"baseline"},
    {"name":"selfsimilar_bursty","seed":43,  "ues":17, "simtime":150, "traffic":2, "label":"normal",      "severity":"baseline"},
    {"name":"mixed_daynight",    "seed":44,  "ues":17, "simtime":150, "traffic":3, "label":"normal",      "severity":"baseline"},
    # Spike scenarios
    {"name":"spike_low",         "seed":100, "ues":20, "simtime":100, "traffic":3, "label":"spike",       "severity":"low"},
    {"name":"spike_medium",      "seed":101, "ues":30, "simtime":100, "traffic":3, "label":"spike",       "severity":"medium"},
    {"name":"spike_high",        "seed":102, "ues":45, "simtime":100, "traffic":3, "label":"spike",       "severity":"high"},
    # Degradation scenarios (bsOff varies)
    {"name":"degradation_low",   "seed":200, "ues":17, "simtime":100, "traffic":3, "label":"degradation", "severity":"low",    "bsOn":2,"bsOff":1},
    {"name":"degradation_medium","seed":201, "ues":17, "simtime":100, "traffic":3, "label":"degradation", "severity":"medium", "bsOn":1,"bsOff":2},
    {"name":"degradation_high",  "seed":202, "ues":17, "simtime":100, "traffic":2, "label":"degradation", "severity":"high",   "bsOn":1,"bsOff":2},
    # Cascade scenarios
    {"name":"cascade_low",       "seed":300, "ues":25, "simtime":100, "traffic":1, "label":"cascade",     "severity":"low"},
    {"name":"cascade_medium",    "seed":301, "ues":35, "simtime":100, "traffic":2, "label":"cascade",     "severity":"medium"},
    {"name":"cascade_high",      "seed":302, "ues":45, "simtime":100, "traffic":2, "label":"cascade",     "severity":"high"},
    # Mobility / flash crowd
    {"name":"mobility_low",      "seed":400, "ues":17, "simtime":100, "traffic":3, "label":"mobility",    "severity":"low",    "minSpeed":5,  "maxSpeed":10},
    {"name":"mobility_medium",   "seed":401, "ues":25, "simtime":100, "traffic":3, "label":"mobility",    "severity":"medium", "minSpeed":10, "maxSpeed":20},
    {"name":"mobility_high",     "seed":402, "ues":40, "simtime":100, "traffic":2, "label":"mobility",    "severity":"high",   "minSpeed":15, "maxSpeed":30},
]

def run_sim(sc):
    bsOn     = sc.get("bsOn",  3)
    bsOff    = sc.get("bsOff", 0)
    minSpeed = sc.get("minSpeed", 2.0)
    maxSpeed = sc.get("maxSpeed", 4.0)

    # Update scenario file gNB count
    import re
    scenario = f"{NS3_DIR}/scratch/scenario-slice.cc"
    with open(scenario) as f: content = f.read()
    content = re.sub(r'uint8_t nMmWaveEnbNodes = \d+;', 'uint8_t nMmWaveEnbNodes = 3;', content)
    with open(scenario, 'w') as f: f.write(content)

    # Build
    subprocess.run(['./ns3','build'], cwd=NS3_DIR, capture_output=True)

    # Clean
    subprocess.run('./delete_traces.sh', shell=True, cwd=NS3_DIR, capture_output=True)

    cmd = (f"./ns3 run \"scratch/scenario-slice "
           f"--RngRun={sc['seed']} --simTime={sc['simtime']} "
           f"--configuration=0 --ues={sc['ues']} "
           f"--trafficModel={sc['traffic']} --enableTraces=1 "
           f"--e2lteEnabled=1 --e2nrEnabled=1 --e2du=1 --e2cuUp=1 --e2cuCp=1 "
           f"--enableE2FileLogging=1 --reducedPmValues=0 --basicCellId=1 "
           f"--indicationPeriodicity=0.02 --outageThreshold=-5.0 "
           f"--handoverMode=DynamicTtt --minSpeed={minSpeed} --maxSpeed={maxSpeed} "
           f"--numberOfRaPreambles=40 --rlcAmEnabled=false --bufferSize=10 "
           f"--dataRate=0 --controlFileName=es_actions_for_ns3.csv "
           f"--heuristicType=0 --probOn=0.6038 --probIdle=0.3854 "
           f"--probSleep=0.0107 --probOff=0.2 --sinrTh=73.0 "
           f"--bsOn={bsOn} --bsIdle=0 --bsSleep=0 --bsOff={bsOff} "
           f"--nBsNoUesAlloc=-1 --positionAllocator=0\"")

    result = subprocess.run(cmd, shell=True, cwd=NS3_DIR,
                            capture_output=True, text=True, timeout=21600)
    return result.returncode == 0

def load_and_tag(sc):
    e2_path  = f"{NS3_DIR}/DlE2PdcpStats.txt"
    mac_path = f"{NS3_DIR}/DlMacStats.txt"
    rx_path  = f"{NS3_DIR}/RxPacketTrace.txt"
    try:
        e2_df  = load_e2_pdcp(e2_path)
        mac_df = load_mac(mac_path) if os.path.exists(mac_path) else pd.DataFrame()
        rx_df  = load_rx(rx_path)  if os.path.exists(rx_path)  else pd.DataFrame()

        # Skip warmup
        e2_df = e2_df[e2_df['time'] > 15.0]
        if len(e2_df) < 50:
            return None

        # Filter outliers
        lat_cap = e2_df['delay'].quantile(0.99)
        e2_df   = e2_df[e2_df['delay'] <= lat_cap]
        e2_df   = e2_df[e2_df['loss_rate'] < 0.95]

        if len(mac_df) > 0: mac_df = mac_df[mac_df['time'] > 15.0]
        if len(rx_df)  > 0: rx_df  = rx_df[rx_df['time']   > 15.0]

        features = build_features(
            e2_df,
            mac_df if len(mac_df) > 0 else e2_df,
            rx_df  if len(rx_df)  > 0 else e2_df,
            window=0.1
        )
        features = label_sla(features)
        features['scenario']    = sc['name']
        features['event_label'] = sc['label']
        features['severity']    = sc['severity']
        return features
    except Exception as ex:
        print(f"    Error: {ex}")
        return None

def main():
    print("=" * 60)
    print(f"  GENERATE DATASET — {len(SCENARIOS)} scenarios")
    print("=" * 60)

    all_dfs = []
    success = 0
    failed  = 0
    t_total = time.time()

    for i, sc in enumerate(SCENARIOS):
        print(f"\n[{i+1}/{len(SCENARIOS)}] {sc['name']}")
        print(f"  UEs={sc['ues']} simTime={sc['simtime']}s "
              f"traffic={sc['traffic']} label={sc['label']}")
        t0 = time.time()
        ok = run_sim(sc)
        elapsed = time.time() - t0

        if not ok:
            print(f"  ❌ CRASHED ({elapsed:.0f}s)")
            failed += 1
            continue

        df = load_and_tag(sc)
        if df is None or len(df) < 5:
            print(f"  ⚠️  Too little data")
            failed += 1
            continue

        # Save individual run
        save_dir = f"{DATA_DIR}/scenario_{sc['name']}"
        os.makedirs(save_dir, exist_ok=True)
        df.to_parquet(f"{save_dir}/features.parquet", index=False)

        all_dfs.append(df)
        success += 1
        print(f"  ✅ {len(df)} rows ({elapsed:.0f}s)")

    print("\n" + "=" * 60)
    if not all_dfs:
        print("❌ No data collected!")
        return

    combined = pd.concat(all_dfs, ignore_index=True)

    # Final cleaning
    combined = combined[combined['delay_mean_ms'] < 500]
    combined = combined[combined['loss_rate_mean'] < 0.5]
    combined = combined.reset_index(drop=True)

    print(f"  Rows:     {len(combined)}")
    print(f"  Features: {len(combined.columns)}")
    print(f"  Success:  {success}/{len(SCENARIOS)}")
    print(f"  Failed:   {failed}")
    print(f"  SLA viol: {combined['sla_violation'].mean()*100:.1f}%")
    print(f"  Time:     {(time.time()-t_total)/3600:.1f} hours")

    # Label distribution
    print(f"\n  Event distribution:")
    for lbl in combined['event_label'].unique():
        n = (combined['event_label']==lbl).sum()
        print(f"    {lbl:<15} {n:>5} rows ({n/len(combined)*100:.1f}%)")

    # Save
    out = os.path.expanduser("~/slice-ml-env/features.parquet")
    combined.to_parquet(out, index=False)
    print(f"\n  Saved: {out}")
    print("  Now run: python3 ~/slice-ml-env/lstm_train.py")
    print("=" * 60)

if __name__ == "__main__":
    main()
