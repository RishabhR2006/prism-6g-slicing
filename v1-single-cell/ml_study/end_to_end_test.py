"""
Task 3.3 — End-to-End Integration Test
Tests the complete pipeline:
Anomaly Detection → LSTM Re-prediction → Response time
"""
import pandas as pd
import numpy as np
import torch
import torch.nn as nn
import pickle
import json
import time
import os

BASE_DIR  = os.environ.get("SLICE_ML_DIR", os.path.dirname(os.path.abspath(__file__)))  # this ml_study folder
MODEL_DIR = os.path.join(BASE_DIR, "models")
PARQUET   = os.path.join(BASE_DIR, "data", "features.parquet")

FEATURES = [
    'dl_tput_mean_mbps','dl_tput_total_mbps','dl_tput_std','dl_tput_max',
    'delay_mean_ms','delay_max_ms','delay_std_ms',
    'loss_rate_mean','loss_rate_max','active_ues','active_cells',
    'mcs_mean','mcs_std','tb_size_mean','sinr_mean_db','sinr_min_db',
    'sinr_std_db','corrupt_rate','tbler_mean',
    'tx_bytes_total','rx_bytes_total'
]
TARGETS = ['dl_tput_mean_mbps', 'delay_mean_ms', 'loss_rate_mean']
# FIX: position of each target inside FEATURES (was wrongly assumed to be 0,1,2)
TARGET_IDX = [FEATURES.index(t) for t in TARGETS]

# ── LOAD ALL MODELS ───────────────────────────────────────
class Autoencoder(nn.Module):
    def __init__(self, d):
        super().__init__()
        self.encoder = nn.Sequential(
            nn.Linear(d,32), nn.ReLU(),
            nn.Linear(32,16), nn.ReLU(),
            nn.Linear(16,8))
        self.decoder = nn.Sequential(
            nn.Linear(8,16), nn.ReLU(),
            nn.Linear(16,32), nn.ReLU(),
            nn.Linear(32,d))
    def forward(self, x):
        return self.decoder(self.encoder(x))

class SliceLSTM(nn.Module):
    def __init__(self, d):
        super().__init__()
        self.lstm = nn.LSTM(d, 32, 2, batch_first=True, dropout=0.1)
        self.norm = nn.LayerNorm(32)
        self.head = nn.Sequential(
            nn.Linear(32,16), nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(16, len(TARGETS)))
    def forward(self, x):
        out, _ = self.lstm(x)
        return self.head(self.norm(out[:,-1,:]))

def load_all():
    # Anomaly models
    ae = Autoencoder(len(FEATURES))
    ae.load_state_dict(torch.load(
        f"{MODEL_DIR}/autoencoder.pt", weights_only=True))
    ae.eval()
    with open(f"{MODEL_DIR}/isolation_forest.pkl","rb") as f:
        iso = pickle.load(f)
    ae_thresh = np.load(f"{MODEL_DIR}/ae_threshold.npy")[0]
    a_mean  = np.load(f"{MODEL_DIR}/anomaly_scaler_mean.npy")
    a_scale = np.load(f"{MODEL_DIR}/anomaly_scaler_std.npy")

    # LSTM model
    lstm = SliceLSTM(len(FEATURES))
    try:
        lstm.load_state_dict(torch.load(
            f"{MODEL_DIR}/lstm_best.pt", weights_only=True))
        lstm.eval()
        l_mean  = np.load(f"{MODEL_DIR}/scaler_mean.npy")
        l_scale = np.load(f"{MODEL_DIR}/scaler_std.npy")
        lstm_ok = True
    except:
        lstm_ok = False
        l_mean = l_scale = None

    return ae, iso, ae_thresh, a_mean, a_scale, lstm, l_mean, l_scale, lstm_ok

# ── END TO END PIPELINE ───────────────────────────────────
def run_pipeline(X, y, times, ae, iso, ae_thresh,
                 a_mean, a_scale, lstm, l_mean, l_scale,
                 lstm_ok, seq_len=5):

    results = []
    total_e2e_times = []

    for i in range(seq_len, len(X)):
        t_start = time.time()

        # ── STEP 1: Anomaly Detection ─────────────────────
        sample   = X[i]
        x_scaled = (sample - a_mean) / (a_scale + 1e-8)
        x_r      = x_scaled.reshape(1,-1)

        t_anomaly = time.time()
        iso_flag  = iso.predict(x_r)[0] == -1
        is_anomaly = False
        confidence = 0.0

        if iso_flag:
            with torch.no_grad():
                recon = ae(torch.FloatTensor(x_r)).numpy()
            error = np.mean((x_r - recon)**2)
            is_anomaly = error > ae_thresh
            confidence = float(min(error/ae_thresh, 3.0))
        t_anomaly = (time.time() - t_anomaly) * 1000

        # ── STEP 2: LSTM Re-prediction (if anomaly) ───────
        lstm_pred = None
        t_lstm    = 0.0

        if is_anomaly and lstm_ok:
            t_lstm_start = time.time()
            seq = X[i-seq_len:i]
            seq_scaled = (seq - l_mean) / (l_scale + 1e-8)
            seq_t = torch.FloatTensor(seq_scaled).unsqueeze(0)
            with torch.no_grad():
                pred_scaled = lstm(seq_t).numpy()[0]
            # Inverse transform
            dummy = np.zeros(len(FEATURES))
            dummy[TARGET_IDX] = pred_scaled
            dummy_unscaled = dummy * l_scale + l_mean
            lstm_pred = dummy_unscaled[TARGET_IDX]
            t_lstm = (time.time() - t_lstm_start) * 1000

        # ── STEP 3: Total E2E time ─────────────────────────
        e2e_ms = (time.time() - t_start) * 1000
        total_e2e_times.append(e2e_ms)

        results.append({
            "time":        times[i],
            "is_anomaly":  is_anomaly,
            "confidence":  confidence,
            "true_label":  int(y[i]),
            "anomaly_ms":  t_anomaly,
            "lstm_ms":     t_lstm,
            "e2e_ms":      e2e_ms,
            "lstm_pred":   lstm_pred.tolist() if lstm_pred is not None else None,
        })

    return results, total_e2e_times

def main():
    print("=" * 60)
    print("  TASK 3.3 — END-TO-END INTEGRATION TEST")
    print("=" * 60)

    # Load data
    df = pd.read_parquet(PARQUET)
    feat_cols = [c for c in FEATURES if c in df.columns]
    X     = df[feat_cols].fillna(0).values
    y     = df['sla_violation'].values
    times = df['time'].values

    print(f"\n  Dataset: {len(X)} samples")

    # Load models
    print("  Loading all models...")
    (ae, iso, ae_thresh, a_mean, a_scale,
     lstm, l_mean, l_scale, lstm_ok) = load_all()
    print(f"  LSTM available: {lstm_ok}")

    # Run pipeline
    print("\n  Running end-to-end pipeline...")
    t0 = time.time()
    results, e2e_times = run_pipeline(
        X, y, times, ae, iso, ae_thresh,
        a_mean, a_scale, lstm, l_mean, l_scale, lstm_ok)
    total_time = time.time() - t0

    # ── RESULTS ───────────────────────────────────────────
    print("\n" + "=" * 60)
    print("  END-TO-END TEST RESULTS")
    print("=" * 60)

    anomalies = [r for r in results if r["is_anomaly"]]
    with_lstm  = [r for r in anomalies if r["lstm_pred"] is not None]

    print(f"\n  Pipeline Performance:")
    print(f"  {'─'*50}")
    print(f"  Total samples processed:  {len(results)}")
    print(f"  Anomalies detected:       {len(anomalies)}")
    print(f"  LSTM predictions made:    {len(with_lstm)}")
    print(f"  Total pipeline time:      {total_time:.2f}s")

    print(f"\n  Latency Breakdown (ms):")
    print(f"  {'─'*50}")
    if anomalies:
        avg_a = np.mean([r["anomaly_ms"] for r in results])
        max_a = np.max([r["anomaly_ms"]  for r in results])
        avg_l = np.mean([r["lstm_ms"]    for r in anomalies]) if anomalies else 0
        max_l = np.max([r["lstm_ms"]     for r in anomalies]) if anomalies else 0
        avg_e = np.mean(e2e_times)
        max_e = np.max(e2e_times)

        print(f"  Anomaly Detection:  avg={avg_a:.2f}ms  max={max_a:.2f}ms")
        print(f"  LSTM Prediction:    avg={avg_l:.2f}ms  max={max_l:.2f}ms")
        print(f"  End-to-End:         avg={avg_e:.2f}ms  max={max_e:.2f}ms")
        print(f"  Target (< 500ms):   "
              f"{'✅ MET' if max_e < 500 else '⚠️  Check'}")

    # LSTM prediction quality
    if with_lstm:
        print(f"\n  LSTM Prediction Samples (on anomalous windows):")
        print(f"  {'─'*50}")
        print(f"  {'Time':>6}  {'Pred Tput':>12}  "
              f"{'Pred Latency':>14}  {'Pred Loss':>10}")
        for r in with_lstm[:5]:
            p = r["lstm_pred"]
            print(f"  {r['time']:>6.1f}s  "
                  f"{p[0]:>12.2f}  {p[1]:>14.2f}  {p[2]:>10.4f}")

    # Ground truth comparison
    preds = [1 if r["is_anomaly"] else 0 for r in results]
    true  = [r["true_label"] for r in results]
    if len(np.unique(true)) > 1:
        from sklearn.metrics import f1_score, precision_score, recall_score
        f1   = f1_score(true, preds, zero_division=0)
        prec = precision_score(true, preds, zero_division=0)
        rec  = recall_score(true, preds, zero_division=0)
        print(f"\n  Detection Quality:")
        print(f"  {'─'*50}")
        print(f"  F1 Score:   {f1:.4f}")
        print(f"  Precision:  {prec:.4f}")
        print(f"  Recall:     {rec:.4f}")

    # Save
    summary = {
        "total_samples":    len(results),
        "anomalies":        len(anomalies),
        "lstm_predictions": len(with_lstm),
        "avg_e2e_ms":       float(np.mean(e2e_times)),
        "max_e2e_ms":       float(np.max(e2e_times)),
        "target_met":       bool(np.max(e2e_times) < 500),
    }
    with open(f"{MODEL_DIR}/e2e_results.json","w") as f:
        json.dump(summary, f, indent=2)

    print(f"\n  Results: {MODEL_DIR}/e2e_results.json")
    print("\n" + "=" * 60)
    print("  TASK 3.3 COMPLETE ✅")
    print("  Component 3 (Anomaly Detection) DONE ✅")
    print("=" * 60)

if __name__ == "__main__":
    main()
