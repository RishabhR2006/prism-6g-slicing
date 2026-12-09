"""
Task 3.2 — Anomaly Detection Trigger System
Simulates real-time KPI stream monitoring.
When anomaly detected → triggers LSTM re-prediction.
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

# ── LOAD MODELS ───────────────────────────────────────────
class Autoencoder(nn.Module):
    def __init__(self, input_dim):
        super().__init__()
        self.encoder = nn.Sequential(
            nn.Linear(input_dim, 32), nn.ReLU(),
            nn.Linear(32, 16),        nn.ReLU(),
            nn.Linear(16, 8),
        )
        self.decoder = nn.Sequential(
            nn.Linear(8, 16),  nn.ReLU(),
            nn.Linear(16, 32), nn.ReLU(),
            nn.Linear(32, input_dim),
        )
    def forward(self, x):
        return self.decoder(self.encoder(x))

FEATURES = [
    'dl_tput_mean_mbps','dl_tput_total_mbps','dl_tput_std','dl_tput_max',
    'delay_mean_ms','delay_max_ms','delay_std_ms',
    'loss_rate_mean','loss_rate_max','active_ues','active_cells',
    'mcs_mean','mcs_std','tb_size_mean','sinr_mean_db','sinr_min_db',
    'sinr_std_db','corrupt_rate','tbler_mean',
    'tx_bytes_total','rx_bytes_total'
]

def load_models():
    # Scaler
    mean  = np.load(f"{MODEL_DIR}/anomaly_scaler_mean.npy")
    scale = np.load(f"{MODEL_DIR}/anomaly_scaler_std.npy")

    # Isolation Forest
    with open(f"{MODEL_DIR}/isolation_forest.pkl", "rb") as f:
        iso = pickle.load(f)

    # Autoencoder
    ae = Autoencoder(len(FEATURES))
    ae.load_state_dict(torch.load(
        f"{MODEL_DIR}/autoencoder.pt", weights_only=True))
    ae.eval()

    threshold = np.load(f"{MODEL_DIR}/ae_threshold.npy")[0]
    return iso, ae, mean, scale, threshold

# ── REAL-TIME MONITOR ─────────────────────────────────────
class AnomalyMonitor:
    def __init__(self):
        print("Loading anomaly detection models...")
        self.iso, self.ae, self.mean, self.scale, self.threshold = load_models()
        self.alert_count     = 0
        self.consecutive_alerts = 0
        self.backoff_until   = 0   # alert throttling
        self.detection_times = []
        print("Models loaded ✓")

    def scale_sample(self, x):
        return (x - self.mean) / (self.scale + 1e-8)

    def detect(self, sample):
        """
        Cascade detection:
        Step 1: Isolation Forest (fast, < 1ms)
        Step 2: Autoencoder confirms (only if ISO flags)
        Returns: (is_anomaly, confidence, detection_ms)
        """
        t0 = time.time()
        x  = self.scale_sample(sample).reshape(1, -1)

        # Step 1: Isolation Forest
        iso_flag = self.iso.predict(x)[0] == -1

        if not iso_flag:
            dt = (time.time() - t0) * 1000
            return False, 0.0, dt

        # Step 2: Autoencoder confirmation
        x_t   = torch.FloatTensor(x)
        with torch.no_grad():
            recon = self.ae(x_t).numpy()
        error = np.mean((x - recon)**2)
        is_anomaly = error > self.threshold
        confidence = min(error / self.threshold, 3.0)  # cap at 3x

        dt = (time.time() - t0) * 1000
        self.detection_times.append(dt)
        return is_anomaly, float(confidence), dt

    def should_alert(self, now):
        """Alert throttling — prevent alert storms.
        FIX: `now` is the KPI sample's own timestamp (network/simulation time),
        not the computer's wall clock. With wall-clock time, replaying 100 ms
        samples in ~2 ms each made a 2 s backoff silence ~1000 samples, so
        208 anomalies produced only 2 actions."""
        if now < getattr(self, "last_ts", -np.inf):
            # Timestamp went backwards -> next simulation run in the combined
            # dataset started; clear throttling state from the previous run.
            self.backoff_until = 0
            self.consecutive_alerts = 0
        self.last_ts = now
        return now >= self.backoff_until

    def process_sample(self, sample, timestamp, true_label=None):
        """Process one KPI sample from the stream."""
        is_anomaly, confidence, det_ms = self.detect(sample)
        if not is_anomaly:
            self.should_alert(timestamp)  # keep run-boundary tracking current

        result = {
            "timestamp":  timestamp,
            "anomaly":    is_anomaly,
            "confidence": confidence,
            "det_ms":     det_ms,
            "action":     "none",
            "true_label": true_label,
        }

        if is_anomaly and self.should_alert(timestamp):
            self.alert_count += 1
            self.consecutive_alerts += 1

            # Determine severity
            if confidence > 2.0:
                severity = "HIGH"
                action   = "EMERGENCY_RL_OVERRIDE"
                # Aggressive backoff for high severity
                self.backoff_until = timestamp + 0.5
            elif confidence > 1.5:
                severity = "MEDIUM"
                action   = "LSTM_REPREDICT"
                self.backoff_until = timestamp + 0.3
            else:
                severity = "LOW"
                action   = "LSTM_REPREDICT"
                self.backoff_until = timestamp + 0.1

            result["action"]   = action
            result["severity"] = severity

            # Reset consecutive after backoff
            if self.consecutive_alerts >= 3:
                self.backoff_until = timestamp + 2.0
                self.consecutive_alerts = 0
        else:
            # FIX: only a NORMAL sample breaks an alert streak; a throttled
            # anomaly used to reset it, so the 3-consecutive rule never fired.
            if not is_anomaly:
                self.consecutive_alerts = 0
            result["severity"] = "NONE"

        return result

def main():
    print("=" * 55)
    print("  TASK 3.2 — REAL-TIME TRIGGER INTEGRATION")
    print("=" * 55)

    # Load KPI stream
    df = pd.read_parquet(PARQUET)
    feat_cols = [c for c in FEATURES if c in df.columns]
    X = df[feat_cols].fillna(0).values
    y = df['sla_violation'].values
    times = df['time'].values

    print(f"\n  Simulating real-time stream: {len(X)} samples")
    print(f"  (1 sample = 100ms window of network KPIs)\n")

    monitor = AnomalyMonitor()

    # ── SIMULATE REAL-TIME STREAM ─────────────────────────
    results      = []
    actions_log  = []

    print(f"  {'Time':>6} {'Anomaly':<10} {'Severity':<10} "
          f"{'Confidence':<12} {'Action':<25} {'Det(ms)':<10} {'True'}")
    print("  " + "-" * 85)

    for i, (sample, ts, label) in enumerate(zip(X, times, y)):
        result = monitor.process_sample(sample, ts, label)
        results.append(result)

        # Print every alert or every 50th sample
        if result["anomaly"] or i % 50 == 0:
            mark = "⚠️ " if result["anomaly"] else "  "
            print(f"  {mark}{ts:>6.1f}s "
                  f"{'YES' if result['anomaly'] else 'no':<10}"
                  f"{result.get('severity','NONE'):<10}"
                  f"{result['confidence']:<12.3f}"
                  f"{result['action']:<25}"
                  f"{result['det_ms']:<10.3f}"
                  f"{'VIOL' if label else 'ok'}")

    # ── SUMMARY ───────────────────────────────────────────
    print("\n" + "=" * 55)
    print("  TRIGGER SYSTEM SUMMARY")
    print("=" * 55)

    total     = len(results)
    alerts    = sum(1 for r in results if r["anomaly"])
    actions   = sum(1 for r in results if r["action"] != "none")
    emergency = sum(1 for r in results
                    if r.get("action") == "EMERGENCY_RL_OVERRIDE")
    lstm_trig = sum(1 for r in results
                    if r.get("action") == "LSTM_REPREDICT")

    det_times = monitor.detection_times
    avg_det   = np.mean(det_times) if det_times else 0
    max_det   = np.max(det_times)  if det_times else 0

    print(f"  Total samples processed: {total}")
    print(f"  Anomalies detected:      {alerts} ({alerts/total*100:.1f}%)")
    print(f"  Emergency RL triggers:   {emergency}")
    print(f"  LSTM re-predictions:     {lstm_trig}")
    print(f"  Avg detection latency:   {avg_det:.3f} ms")
    print(f"  Max detection latency:   {max_det:.3f} ms")
    print(f"  Target (< 100ms):        "
          f"{'✅ MET' if max_det < 100 else '❌ EXCEEDED'}")

    # Accuracy vs ground truth
    preds = [1 if r["anomaly"] else 0 for r in results]
    true  = [r["true_label"] for r in results]
    if len(np.unique(true)) > 1:
        from sklearn.metrics import f1_score
        f1 = f1_score(true, preds, zero_division=0)
        print(f"  F1 vs ground truth:      {f1:.4f}")

    # Save results
    summary = {
        "total_samples":    total,
        "alerts":           alerts,
        "actions_issued":   actions,
        "emergency_triggers": emergency,
        "lstm_triggers":    lstm_trig,
        "avg_detection_ms": float(avg_det),
        "max_detection_ms": float(max_det),
        "latency_target_met": bool(max_det < 100),
    }
    with open(f"{MODEL_DIR}/trigger_results.json", "w") as f:
        json.dump(summary, f, indent=2)

    print(f"\n  Results saved: {MODEL_DIR}/trigger_results.json")
    print("\n  TASK 3.2 COMPLETE ✅")
    print("=" * 55)

if __name__ == "__main__":
    main()
