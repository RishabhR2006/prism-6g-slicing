"""
Combines data from multiple simulation runs
then retrains LSTM on the full combined dataset
"""
import pandas as pd
import numpy as np
import os, sys, glob

BASE_DIR  = os.environ.get("SLICE_ML_DIR", os.path.dirname(os.path.abspath(__file__)))  # this ml_study folder
RUNS_DIR  = os.path.join(BASE_DIR, "runs")
OUT_DIR   = os.path.join(BASE_DIR, "data")
sys.path.insert(0, OUT_DIR)

from data_loader import (load_e2_pdcp, load_mac, load_rx,
                          build_features, label_sla)

print("=" * 55)
print("  COMBINING ALL SIMULATION RUNS")
print("=" * 55)

# Find all run directories
run_dirs = sorted(glob.glob(f"{RUNS_DIR}/seed_*"))
print(f"\n  Found {len(run_dirs)} simulation runs:")

all_features = []
total_rows   = 0

for run_dir in run_dirs:
    seed = os.path.basename(run_dir)
    e2_file  = f"{run_dir}/DlE2PdcpStats.txt"
    mac_file = f"{run_dir}/DlMacStats.txt"
    rx_file  = f"{run_dir}/RxPacketTrace.txt"

    if not os.path.exists(e2_file):
        print(f"  {seed}: missing E2 file — skipping")
        continue

    try:
        e2_df  = load_e2_pdcp(e2_file)
        mac_df = load_mac(mac_file)
        rx_df  = load_rx(rx_file) if os.path.exists(rx_file) else pd.DataFrame()

        if len(e2_df) < 100:
            print(f"  {seed}: too little data ({len(e2_df)} rows) — skipping")
            continue

        features = build_features(e2_df, mac_df,
                   rx_df if len(rx_df) > 0 else e2_df,
                   window=0.1)
        features = label_sla(features)
        features['seed'] = seed

        all_features.append(features)
        total_rows += len(features)
        sim_time = e2_df['time'].max()
        print(f"  {seed}: {len(features)} rows · {sim_time:.1f}s simulated")

    except Exception as ex:
        print(f"  {seed}: ERROR — {ex}")

if not all_features:
    print("\n❌ No valid runs found!")
    sys.exit(1)

# Combine
print(f"\n  Combining {len(all_features)} runs...")
combined = pd.concat(all_features, ignore_index=True)
print(f"  Total rows: {len(combined)}")
print(f"  SLA violations: {combined['sla_violation'].mean()*100:.1f}%")

# Save combined dataset
out_path = f"{OUT_DIR}/features.parquet"
combined.to_parquet(out_path, index=False)
print(f"\n  Saved: {out_path}")
print(f"  Shape: {combined.shape}")

# Now retrain LSTM
print("\n" + "=" * 55)
print("  RETRAINING LSTM ON COMBINED DATA")
print("=" * 55)
os.system(f"python3 {OUT_DIR}/lstm_train.py")
