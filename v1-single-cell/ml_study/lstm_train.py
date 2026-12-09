import pandas as pd
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import train_test_split
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import os, json, time

# ── CONFIG ────────────────────────────────────────────────
BASE_DIR  = os.environ.get("SLICE_ML_DIR", os.path.dirname(os.path.abspath(__file__)))  # this ml_study folder
PARQUET   = os.path.join(BASE_DIR, "data", "features.parquet")
MODEL_DIR = os.path.join(BASE_DIR, "models")
SEQ_LEN   = 5         # short lookback (small dataset)
HORIZON   = 3         # predict 3 steps = 300ms ahead
BATCH     = 16        # small batch for small dataset
EPOCHS    = 200       # more epochs to compensate
LR        = 5e-4
HIDDEN    = 32        # smaller model for small dataset
LAYERS    = 2
DROPOUT   = 0.1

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
TARGETS = ['dl_tput_mean_mbps', 'delay_mean_ms', 'loss_rate_mean']

class SliceDataset(Dataset):
    def __init__(self, X, y):
        self.X = torch.FloatTensor(X)
        self.y = torch.FloatTensor(y)
    def __len__(self): return len(self.X)
    def __getitem__(self, i): return self.X[i], self.y[i]

class SliceLSTM(nn.Module):
    def __init__(self, input_size):
        super().__init__()
        self.lstm = nn.LSTM(input_size, HIDDEN, LAYERS,
                            batch_first=True, dropout=DROPOUT)
        self.norm = nn.LayerNorm(HIDDEN)
        self.head = nn.Sequential(
            nn.Linear(HIDDEN, 16),
            nn.ReLU(),
            nn.Dropout(DROPOUT),
            nn.Linear(16, len(TARGETS))
        )
    def forward(self, x):
        out, _ = self.lstm(x)
        return self.head(self.norm(out[:, -1, :]))

def make_sequences(data, seq_len, horizon, target_idx, groups=None):
    """
    FIX: targets are selected by column INDEX LOOKUP (target_idx), not by
    taking the first len(TARGETS) columns. The old code trained on
    [dl_tput_mean, dl_tput_total, dl_tput_std] instead of
    [dl_tput_mean, delay_mean_ms, loss_rate_mean] -> latency was never predicted.
    FIX: if `groups` is given (see contiguous_groups), a window never spans
    two simulation runs or a time gap left by data cleaning.
    """
    X, y = [], []
    for i in range(len(data) - seq_len - horizon + 1):
        j = i + seq_len + horizon - 1
        if groups is not None and groups[i] != groups[j]:  # same segment => contiguous
            continue
        X.append(data[i:i+seq_len])
        y.append(data[j, target_idx])
    return np.array(X), np.array(y)

def contiguous_groups(df, step=0.1):
    """
    FIX: data cleaning deleted rows, leaving time gaps (up to ~7 s) in
    features.parquet. A window is only valid if its rows are consecutive
    100 ms samples from the same run, otherwise "300 ms ahead" silently
    becomes seconds ahead. Returns a segment id per row; a new segment starts
    at every run change or time gap.
    """
    seeds = df['seed'].values if 'seed' in df.columns else np.zeros(len(df))
    t = df['time'].values
    seg = np.zeros(len(df), dtype=int)
    for k in range(1, len(df)):
        dt = t[k] - t[k-1]
        new = seeds[k] != seeds[k-1] or not (0.5*step < dt < 1.5*step)
        seg[k] = seg[k-1] + int(new)
    return seg

def calc_metrics(pred, true):
    rmse = np.sqrt(np.mean((pred - true)**2, axis=0))
    mae  = np.mean(np.abs(pred - true), axis=0)
    # Safe MAPE — avoid division by zero
    mask = np.abs(true) > 0.01
    mape = np.mean(np.abs((pred[mask]-true[mask])/true[mask]))*100
    return {"RMSE": rmse.tolist(), "MAE": mae.tolist(), "MAPE": float(mape)}

def main():
    os.makedirs(MODEL_DIR, exist_ok=True)
    print("=" * 55)
    print("  TASK 2.1 — LSTM TRAINING")
    print("=" * 55)

    # Load
    print("\n[1] Loading feature matrix...")
    df = pd.read_parquet(PARQUET)
    print(f"    Rows: {len(df)}  Columns: {len(df.columns)}")
    print(f"    Time: {df['time'].min():.2f}s → {df['time'].max():.2f}s")
    print(f"    SLA violations: {df['sla_violation'].mean()*100:.1f}%")
    print(f"    Avg throughput: {df['dl_tput_mean_mbps'].mean():.2f} Mbps")
    print(f"    Avg latency:    {df['delay_mean_ms'].mean():.2f} ms")

    # Prepare
    print("\n[2] Preparing sequences...")
    feat_cols = [c for c in FEATURES if c in df.columns]
    data = df[feat_cols].fillna(0).values

    scaler = StandardScaler()
    data_scaled = scaler.fit_transform(data)

    target_idx = [feat_cols.index(t) for t in TARGETS]
    print(f"    Target columns: {dict(zip(TARGETS, target_idx))}")
    groups = contiguous_groups(df)
    print(f"    Gap-free segments: {groups.max()+1}")
    X, y = make_sequences(data_scaled, SEQ_LEN, HORIZON, target_idx, groups)
    # Sanity check: first target row must equal the delay/loss columns
    i0 = next(i for i in range(len(data) - SEQ_LEN - HORIZON + 1)
              if groups is None or groups[i] == groups[i + SEQ_LEN + HORIZON - 1])
    assert np.allclose(y[0], data_scaled[i0 + SEQ_LEN + HORIZON - 1, target_idx]), \
        "target misalignment"
    print(f"    Sequences: {len(X)}  Shape: X{X.shape} y{y.shape}")

    # Split 70/15/15
    split1 = int(len(X) * 0.70)
    split2 = int(len(X) * 0.85)
    X_tr, y_tr = X[:split1], y[:split1]
    X_val, y_val = X[split1:split2], y[split1:split2]
    X_te, y_te  = X[split2:], y[split2:]
    print(f"    Train:{len(X_tr)} Val:{len(X_val)} Test:{len(X_te)}")

    train_dl = DataLoader(SliceDataset(X_tr, y_tr),
                          batch_size=BATCH, shuffle=True)
    val_dl   = DataLoader(SliceDataset(X_val, y_val), batch_size=BATCH)
    test_dl  = DataLoader(SliceDataset(X_te, y_te),  batch_size=BATCH)

    # Model
    device = torch.device("cpu")
    print(f"\n[3] Training on: {device}")
    model = SliceLSTM(input_size=len(feat_cols)).to(device)
    total_params = sum(p.numel() for p in model.parameters())
    print(f"    Parameters: {total_params:,}")

    optimizer = torch.optim.Adam(model.parameters(), lr=LR,
                                  weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, patience=10, factor=0.5)
    criterion = nn.MSELoss()

    print(f"\n[4] Training {EPOCHS} epochs...")
    best_val, patience_count, wait = float('inf'), 40, 0
    train_losses, val_losses = [], []
    t0 = time.time()

    for epoch in range(1, EPOCHS+1):
        model.train()
        tl = 0
        for xb, yb in train_dl:
            optimizer.zero_grad()
            loss = criterion(model(xb), yb)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            tl += loss.item()
        tl /= len(train_dl)

        model.eval()
        vl = 0
        with torch.no_grad():
            for xb, yb in val_dl:
                vl += criterion(model(xb), yb).item()
        vl /= len(val_dl)

        train_losses.append(tl)
        val_losses.append(vl)
        scheduler.step(vl)

        if epoch % 20 == 0:
            print(f"    Epoch {epoch:3d}/{EPOCHS}  "
                  f"train={tl:.4f}  val={vl:.4f}")

        if vl < best_val:
            best_val = vl
            wait = 0
            torch.save(model.state_dict(),
                       f"{MODEL_DIR}/lstm_best.pt")
        else:
            wait += 1
            if wait >= patience_count:
                print(f"    Early stop at epoch {epoch}")
                break

    elapsed = time.time() - t0
    print(f"\n    Training time: {elapsed:.1f}s")
    print(f"    Best val loss: {best_val:.4f}")

    # Evaluate
    print("\n[5] Evaluating on test set...")
    model.load_state_dict(torch.load(f"{MODEL_DIR}/lstm_best.pt",
                          weights_only=True))
    model.eval()
    preds, trues = [], []
    with torch.no_grad():
        for xb, yb in test_dl:
            preds.append(model(xb).numpy())
            trues.append(yb.numpy())
    preds = np.vstack(preds)
    trues = np.vstack(trues)

    # Inverse transform for real-scale metrics
    dummy = np.zeros((len(preds), len(feat_cols)))
    dummy[:, target_idx] = preds
    preds_real = scaler.inverse_transform(dummy)[:, target_idx]
    dummy[:, target_idx] = trues
    trues_real = scaler.inverse_transform(dummy)[:, target_idx]
    # Physical sanity: loss rate lives in [0,1], so its RMSE cannot exceed 1
    assert trues_real[:, 2].min() >= -1e-6 and trues_real[:, 2].max() <= 1 + 1e-6, \
        "loss target outside [0,1] -> target columns are wrong"

    metrics = calc_metrics(preds_real, trues_real)
    metrics["targets"] = TARGETS
    metrics["target_idx"] = target_idx
    # Per-target MAPE so a good throughput score can't hide a bad latency score
    for n, name in enumerate(TARGETS):
        m = np.abs(trues_real[:, n]) > 0.01
        metrics[f"MAPE_{name}"] = float(np.mean(np.abs(
            (preds_real[m, n] - trues_real[m, n]) / trues_real[m, n])) * 100) if m.any() else None
    np.save(f"{MODEL_DIR}/test_preds_real.npy", preds_real)
    np.save(f"{MODEL_DIR}/test_trues_real.npy", trues_real)

    print(f"\n    Results (original scale):")
    print(f"    {'Metric':<8} {'Throughput(Mbps)':<20} "
          f"{'Latency(ms)':<18} {'Loss Rate'}")
    print(f"    {'-'*65}")
    print(f"    {'RMSE':<8} {metrics['RMSE'][0]:<20.4f} "
          f"{metrics['RMSE'][1]:<18.4f} {metrics['RMSE'][2]:.4f}")
    print(f"    {'MAE':<8} {metrics['MAE'][0]:<20.4f} "
          f"{metrics['MAE'][1]:<18.4f} {metrics['MAE'][2]:.4f}")
    print(f"    {'MAPE':<8} {metrics['MAPE']:.2f}%")

    # Save
    np.save(f"{MODEL_DIR}/scaler_mean.npy", scaler.mean_)
    np.save(f"{MODEL_DIR}/scaler_std.npy",  scaler.scale_)
    with open(f"{MODEL_DIR}/metrics.json", "w") as f:
        json.dump(metrics, f, indent=2)

    # Plot
    fig, axes = plt.subplots(1, 3, figsize=(15, 4))

    # Plot 1: Loss curves
    axes[0].plot(train_losses, label='Train', color='blue', alpha=0.8)
    axes[0].plot(val_losses,   label='Val',   color='orange', alpha=0.8)
    axes[0].set_title('LSTM Training Curves')
    axes[0].set_xlabel('Epoch')
    axes[0].set_ylabel('MSE Loss')
    axes[0].legend()
    axes[0].grid(True, alpha=0.3)

    # Plot 2: Throughput prediction
    axes[1].plot(trues_real[:, 0], label='Actual',
                 color='blue', alpha=0.8)
    axes[1].plot(preds_real[:, 0], label='Predicted',
                 color='red', linestyle='--', alpha=0.8)
    axes[1].set_title('Throughput Prediction')
    axes[1].set_xlabel('Test sample')
    axes[1].set_ylabel('Throughput (Mbps)')
    axes[1].legend()
    axes[1].grid(True, alpha=0.3)

    # Plot 3: Latency prediction
    axes[2].plot(trues_real[:, 1], label='Actual',
                 color='blue', alpha=0.8)
    axes[2].plot(preds_real[:, 1], label='Predicted',
                 color='red', linestyle='--', alpha=0.8)
    axes[2].set_title('Latency Prediction')
    axes[2].set_xlabel('Test sample')
    axes[2].set_ylabel('Latency (ms)')
    axes[2].legend()
    axes[2].grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(f"{MODEL_DIR}/lstm_results.png",
                dpi=150, bbox_inches='tight')
    print(f"\n    Plot saved: {MODEL_DIR}/lstm_results.png")

    print("\n" + "=" * 55)
    print("  TASKS 2.1 + 2.2 + 2.3 COMPLETE ✅")
    print(f"  Model:   {MODEL_DIR}/lstm_best.pt")
    print(f"  Metrics: {MODEL_DIR}/metrics.json")
    print(f"  Plot:    {MODEL_DIR}/lstm_results.png")
    print("=" * 55)

if __name__ == "__main__":
    main()
