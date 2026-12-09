import pandas as pd
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import classification_report, f1_score, confusion_matrix
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import os, json, time

BASE_DIR  = os.environ.get("SLICE_ML_DIR", os.path.dirname(os.path.abspath(__file__)))  # this ml_study folder
PARQUET   = os.path.join(BASE_DIR, "data", "features.parquet")
MODEL_DIR = os.path.join(BASE_DIR, "models")
os.makedirs(MODEL_DIR, exist_ok=True)

FEATURES = [
    'dl_tput_mean_mbps','dl_tput_total_mbps','dl_tput_std','dl_tput_max',
    'delay_mean_ms','delay_max_ms','delay_std_ms',
    'loss_rate_mean','loss_rate_max',
    'active_ues','active_cells',
    'mcs_mean','mcs_std','tb_size_mean',
    'sinr_mean_db','sinr_min_db','sinr_std_db',
    'corrupt_rate','tbler_mean',
    'tx_bytes_total','rx_bytes_total'
]

# ── AUTOENCODER ───────────────────────────────────────────
class Autoencoder(nn.Module):
    def __init__(self, input_dim):
        super().__init__()
        self.encoder = nn.Sequential(
            nn.Linear(input_dim, 32),
            nn.ReLU(),
            nn.Linear(32, 16),
            nn.ReLU(),
            nn.Linear(16, 8),
        )
        self.decoder = nn.Sequential(
            nn.Linear(8, 16),
            nn.ReLU(),
            nn.Linear(16, 32),
            nn.ReLU(),
            nn.Linear(32, input_dim),
        )
    def forward(self, x):
        return self.decoder(self.encoder(x))

def train_autoencoder(X_normal, epochs=150, lr=1e-3):
    X_t = torch.FloatTensor(X_normal)
    dl  = DataLoader(TensorDataset(X_t, X_t),
                     batch_size=16, shuffle=True)
    model = Autoencoder(X_normal.shape[1])
    opt   = torch.optim.Adam(model.parameters(), lr=lr)
    crit  = nn.MSELoss()

    print("    Training Autoencoder...")
    losses = []
    for ep in range(1, epochs+1):
        model.train()
        tl = 0
        for xb, _ in dl:
            opt.zero_grad()
            loss = crit(model(xb), xb)
            loss.backward()
            opt.step()
            tl += loss.item()
        tl /= len(dl)
        losses.append(tl)
        if ep % 30 == 0:
            print(f"      Epoch {ep}/{epochs}  loss={tl:.5f}")
    return model, losses

def get_recon_errors(model, X):
    model.eval()
    with torch.no_grad():
        X_t   = torch.FloatTensor(X)
        recon = model(X_t).numpy()
    return np.mean((X - recon)**2, axis=1)

# ── MAIN ──────────────────────────────────────────────────
def main():
    print("=" * 55)
    print("  TASK 3.1 — ANOMALY DETECTION MODULE")
    print("=" * 55)

    # Load data
    print("\n[1] Loading feature matrix...")
    df = pd.read_parquet(PARQUET)
    print(f"    Rows: {len(df)}")
    print(f"    SLA violations: {df['sla_violation'].mean()*100:.1f}%")

    feat_cols = [c for c in FEATURES if c in df.columns]
    X = df[feat_cols].fillna(0).values
    y = df['sla_violation'].values

    # Scale
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    # Split: train on normal only (unsupervised)
    normal_mask = y == 0
    anomaly_mask = y == 1
    X_normal  = X_scaled[normal_mask]
    X_anomaly = X_scaled[anomaly_mask]

    print(f"    Normal samples:  {normal_mask.sum()}")
    print(f"    Anomaly samples: {anomaly_mask.sum()}")

    if normal_mask.sum() < 10:
        print("\n⚠️  Not enough normal samples!")
        print("    Using all data for unsupervised training...")
        X_normal = X_scaled

    # ── DETECTOR 1: Isolation Forest ─────────────────────
    print("\n[2] Training Isolation Forest (fast pre-filter)...")
    t0 = time.time()
    iso = IsolationForest(
        n_estimators=200,
        contamination=0.3,
        random_state=42,
        n_jobs=-1
    )
    iso.fit(X_normal if len(X_normal) > 10 else X_scaled)

    # Predict on all data
    iso_scores = iso.decision_function(X_scaled)
    iso_preds  = (iso.predict(X_scaled) == -1).astype(int)
    iso_time   = (time.time() - t0) * 1000 / len(X_scaled)

    print(f"    Inference time: {iso_time:.3f} ms/sample")
    print(f"    Anomalies detected: {iso_preds.sum()}/{len(iso_preds)}")

    # ── DETECTOR 2: Autoencoder ───────────────────────────
    print("\n[3] Training Autoencoder (precise detector)...")
    t0 = time.time()
    ae_model, ae_losses = train_autoencoder(
        X_normal if len(X_normal) > 10 else X_scaled
    )
    ae_errors = get_recon_errors(ae_model, X_scaled)
    ae_time   = (time.time() - t0) * 1000 / len(X_scaled)

    # Tune threshold using 75th percentile of normal errors
    normal_errors = get_recon_errors(ae_model,
        X_normal if len(X_normal) > 10 else X_scaled)
    ae_threshold  = np.percentile(normal_errors, 75)
    ae_preds      = (ae_errors > ae_threshold).astype(int)

    print(f"    Threshold: {ae_threshold:.5f}")
    print(f"    Inference time: {ae_time:.3f} ms/sample")
    print(f"    Anomalies detected: {ae_preds.sum()}/{len(ae_preds)}")

    # ── DETECTOR 3: CASCADE (ISO → AE) ───────────────────
    print("\n[4] Cascade detector (Isolation Forest → Autoencoder)...")
    # First pass: Isolation Forest flags suspects
    # Second pass: Autoencoder confirms
    cascade_preds = np.zeros(len(X_scaled), dtype=int)
    suspects = iso_preds == 1
    if suspects.sum() > 0:
        ae_confirm = (ae_errors[suspects] > ae_threshold).astype(int)
        cascade_preds[suspects] = ae_confirm
    cascade_time = iso_time + ae_time * (suspects.sum() / len(X_scaled))

    print(f"    Suspects from ISO: {suspects.sum()}")
    print(f"    Confirmed by AE:   {cascade_preds.sum()}")
    print(f"    Avg inference time: {cascade_time:.3f} ms/sample")

    # ── EVALUATION ────────────────────────────────────────
    print("\n[5] Evaluation Results:")
    print("=" * 55)

    detectors = {
        "Isolation Forest": iso_preds,
        "Autoencoder":      ae_preds,
        "Cascade":          cascade_preds,
    }

    results = {}
    for name, preds in detectors.items():
        if len(np.unique(y)) > 1 and len(np.unique(preds)) > 1:
            f1  = f1_score(y, preds, zero_division=0)
            cm  = confusion_matrix(y, preds)
            tn, fp, fn, tp = cm.ravel() if cm.size==4 else (0,0,0,0)
            fpr = fp / (fp + tn) if (fp + tn) > 0 else 0
            rec = tp / (tp + fn) if (tp + fn) > 0 else 0
        else:
            f1, fpr, rec = 0, 0, 0
            tn, fp, fn, tp = 0, 0, 0, 0

        results[name] = {
            "F1": float(f1),
            "FPR": float(fpr),
            "Recall": float(rec),
            "TP": int(tp), "FP": int(fp),
            "TN": int(tn), "FN": int(fn)
        }
        print(f"\n  {name}:")
        print(f"    F1 Score:    {f1:.4f}")
        print(f"    Recall:      {rec:.4f}")
        print(f"    False Pos Rate: {fpr:.4f}")
        print(f"    TP:{tp} FP:{fp} TN:{tn} FN:{fn}")

    print("=" * 55)

    # ── SAVE MODELS ───────────────────────────────────────
    torch.save(ae_model.state_dict(),
               f"{MODEL_DIR}/autoencoder.pt")
    np.save(f"{MODEL_DIR}/ae_threshold.npy",
            np.array([ae_threshold]))
    np.save(f"{MODEL_DIR}/anomaly_scaler_mean.npy", scaler.mean_)
    np.save(f"{MODEL_DIR}/anomaly_scaler_std.npy",  scaler.scale_)

    with open(f"{MODEL_DIR}/anomaly_results.json", "w") as f:
        json.dump(results, f, indent=2)

    import pickle
    with open(f"{MODEL_DIR}/isolation_forest.pkl", "wb") as f:
        pickle.dump(iso, f)

    # ── PLOTS ─────────────────────────────────────────────
    fig, axes = plt.subplots(1, 3, figsize=(15, 4))

    # Plot 1: Autoencoder training loss
    axes[0].plot(ae_losses, color='blue', alpha=0.8)
    axes[0].set_title('Autoencoder Training Loss')
    axes[0].set_xlabel('Epoch')
    axes[0].set_ylabel('MSE Loss')
    axes[0].grid(True, alpha=0.3)

    # Plot 2: Reconstruction errors
    axes[1].scatter(range(len(ae_errors)),
                    ae_errors,
                    c=['red' if p==1 else 'blue' for p in y],
                    alpha=0.6, s=20)
    axes[1].axhline(y=ae_threshold, color='orange',
                    linestyle='--', label=f'Threshold={ae_threshold:.4f}')
    axes[1].set_title('Autoencoder Reconstruction Errors')
    axes[1].set_xlabel('Sample index')
    axes[1].set_ylabel('Reconstruction Error')
    axes[1].legend()
    axes[1].grid(True, alpha=0.3)

    # Plot 3: Anomaly scores over time
    axes[2].plot(df['time'].values, iso_scores,
                 color='purple', alpha=0.7, label='ISO Score')
    axes[2].axhline(y=0, color='red', linestyle='--',
                    label='Anomaly threshold')
    axes[2].set_title('Isolation Forest Scores Over Time')
    axes[2].set_xlabel('Simulation time (s)')
    axes[2].set_ylabel('Anomaly Score')
    axes[2].legend()
    axes[2].grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(f"{MODEL_DIR}/anomaly_results.png",
                dpi=150, bbox_inches='tight')
    print(f"\n  Plot saved: {MODEL_DIR}/anomaly_results.png")

    print("\n" + "=" * 55)
    print("  TASK 3.1 COMPLETE ✅")
    print(f"  Autoencoder:      {MODEL_DIR}/autoencoder.pt")
    print(f"  Isolation Forest: {MODEL_DIR}/isolation_forest.pkl")
    print(f"  Results:          {MODEL_DIR}/anomaly_results.json")
    print("=" * 55)

if __name__ == "__main__":
    main()
