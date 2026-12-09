"""
Task 2.4 — Transformer Model for 5G Traffic Prediction
Temporal Fusion Transformer (simplified) vs LSTM baseline
"""
import pandas as pd
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader
from sklearn.preprocessing import StandardScaler
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import os, json, time

BASE_DIR  = os.environ.get("SLICE_ML_DIR", os.path.dirname(os.path.abspath(__file__)))  # this ml_study folder
PARQUET   = os.path.join(BASE_DIR, "data", "features.parquet")
MODEL_DIR = os.path.join(BASE_DIR, "models")
os.makedirs(MODEL_DIR, exist_ok=True)

SEQ_LEN  = 5
HORIZON  = 3
BATCH    = 16
EPOCHS   = 200
LR       = 5e-4
D_MODEL  = 64     # Transformer dimension
N_HEADS  = 4      # Attention heads
N_LAYERS = 2      # Transformer encoder layers
DROPOUT  = 0.1
TARGETS  = ['dl_tput_mean_mbps','delay_mean_ms','loss_rate_mean']
FEATURES = [
    'dl_tput_mean_mbps','dl_tput_total_mbps','dl_tput_std','dl_tput_max',
    'delay_mean_ms','delay_max_ms','delay_std_ms',
    'loss_rate_mean','loss_rate_max','active_ues','active_cells',
    'mcs_mean','mcs_std','tb_size_mean','sinr_mean_db','sinr_min_db',
    'sinr_std_db','corrupt_rate','tbler_mean','tx_bytes_total','rx_bytes_total'
]

class DS(Dataset):
    def __init__(self,X,y): self.X=torch.FloatTensor(X); self.y=torch.FloatTensor(y)
    def __len__(self): return len(self.X)
    def __getitem__(self,i): return self.X[i],self.y[i]

# ── POSITIONAL ENCODING ───────────────────────────────────
class PositionalEncoding(nn.Module):
    def __init__(self, d_model, max_len=100):
        super().__init__()
        pe = torch.zeros(max_len, d_model)
        pos = torch.arange(0, max_len).unsqueeze(1).float()
        div = torch.exp(torch.arange(0,d_model,2).float()
                        * (-np.log(10000.0)/d_model))
        pe[:,0::2] = torch.sin(pos*div)
        pe[:,1::2] = torch.cos(pos*div)
        self.register_buffer('pe', pe.unsqueeze(0))
    def forward(self,x):
        return x + self.pe[:,:x.size(1)]

# ── TRANSFORMER MODEL ─────────────────────────────────────
class SliceTransformer(nn.Module):
    def __init__(self, n_feat, n_out=len(TARGETS)):
        super().__init__()
        # Input projection
        self.input_proj = nn.Linear(n_feat, D_MODEL)
        self.pos_enc    = PositionalEncoding(D_MODEL)
        self.dropout    = nn.Dropout(DROPOUT)

        # Transformer encoder
        enc_layer = nn.TransformerEncoderLayer(
            d_model=D_MODEL, nhead=N_HEADS,
            dim_feedforward=D_MODEL*4,
            dropout=DROPOUT, batch_first=True
        )
        self.transformer = nn.TransformerEncoder(enc_layer, num_layers=N_LAYERS)

        # Output head
        self.norm = nn.LayerNorm(D_MODEL)
        self.head = nn.Sequential(
            nn.Linear(D_MODEL, 32),
            nn.ReLU(),
            nn.Dropout(DROPOUT),
            nn.Linear(32, n_out)
        )

    def forward(self, x):
        # x: [batch, seq_len, n_feat]
        x = self.input_proj(x)      # → [batch, seq_len, D_MODEL]
        x = self.pos_enc(x)         # add positional encoding
        x = self.dropout(x)
        x = self.transformer(x)     # self-attention across time
        x = self.norm(x[:,-1,:])    # take last timestep
        return self.head(x)

def train_model(model, tr_dl, v_dl, model_path):
    opt   = torch.optim.Adam(model.parameters(), lr=LR, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.ReduceLROnPlateau(opt, patience=15, factor=0.5)
    crit  = nn.MSELoss()
    best_val = float('inf'); patience_count = 40; wait = 0
    train_losses = []; val_losses = []
    t0 = time.time()

    for ep in range(1, EPOCHS+1):
        model.train()
        tl = 0
        for xb,yb in tr_dl:
            opt.zero_grad()
            loss = crit(model(xb), yb)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            tl += loss.item()
        tl /= len(tr_dl)

        model.eval()
        vl = 0
        with torch.no_grad():
            for xb,yb in v_dl:
                vl += crit(model(xb), yb).item()
        vl /= len(v_dl)
        sched.step(vl)

        train_losses.append(tl)
        val_losses.append(vl)

        if ep % 40 == 0:
            print(f"    Epoch {ep:3d}/{EPOCHS}  train={tl:.5f}  val={vl:.5f}")

        if vl < best_val:
            best_val = vl; wait = 0
            torch.save(model.state_dict(), model_path)
        else:
            wait += 1
            if wait >= patience_count:
                print(f"    Early stop at epoch {ep}")
                break

    elapsed = time.time() - t0
    return elapsed, best_val, train_losses, val_losses

def evaluate(model, te_dl, sy, model_path):
    model.load_state_dict(torch.load(model_path, weights_only=True))
    model.eval()
    preds, trues = [], []
    with torch.no_grad():
        for xb,yb in te_dl:
            preds.append(model(xb).numpy())
            trues.append(yb.numpy())
    pr = sy.inverse_transform(np.vstack(preds))
    tr = sy.inverse_transform(np.vstack(trues))
    rmse = np.sqrt(np.mean((pr-tr)**2, axis=0))
    mae  = np.mean(np.abs(pr-tr), axis=0)
    mask = np.abs(tr) > 0.01
    mape = np.mean(np.abs((pr[mask]-tr[mask])/tr[mask]))*100
    return rmse, mae, mape, pr, tr

def main():
    print("=" * 60)
    print("  TASK 2.4 — TRANSFORMER vs LSTM COMPARISON")
    print("=" * 60)

    # Load data
    print("\n[1] Loading data...")
    df = pd.read_parquet(PARQUET)
    print(f"    Rows: {len(df)} · Avg tput: {df['dl_tput_mean_mbps'].mean():.2f}Mbps")

    feat_cols = [c for c in FEATURES if c in df.columns]
    X_raw = df[feat_cols].fillna(0).values
    y_raw = df[[t for t in TARGETS if t in df.columns]].fillna(0).values

    sx = StandardScaler(); X_sc = sx.fit_transform(X_raw)
    sy = StandardScaler(); y_sc = sy.fit_transform(y_raw)

    Xs, ys = [], []
    for i in range(len(X_sc)-SEQ_LEN-HORIZON+1):
        Xs.append(X_sc[i:i+SEQ_LEN])
        ys.append(y_sc[i+SEQ_LEN+HORIZON-1])
    Xs = np.array(Xs); ys = np.array(ys)

    n=len(Xs); s1=int(n*.70); s2=int(n*.85)
    tr_dl = DataLoader(DS(Xs[:s1], ys[:s1]), batch_size=BATCH, shuffle=True)
    v_dl  = DataLoader(DS(Xs[s1:s2], ys[s1:s2]), batch_size=BATCH)
    te_dl = DataLoader(DS(Xs[s2:], ys[s2:]),  batch_size=BATCH)
    print(f"    Train:{s1} Val:{s2-s1} Test:{n-s2}")

    # ── TRAIN LSTM (baseline) ─────────────────────────────
    print("\n[2] Training LSTM (baseline)...")
    from lstm_train import SliceLSTM
    lstm = SliceLSTM(len(feat_cols))
    lstm_params = sum(p.numel() for p in lstm.parameters())
    print(f"    Parameters: {lstm_params:,}")
    lstm_time, lstm_val, lstm_tl, lstm_vl = train_model(
        lstm, tr_dl, v_dl, f"{MODEL_DIR}/lstm_best.pt")
    lstm_rmse, lstm_mae, lstm_mape, lstm_pr, lstm_tr = evaluate(
        lstm, te_dl, sy, f"{MODEL_DIR}/lstm_best.pt")
    print(f"    Done in {lstm_time:.0f}s · Best val: {lstm_val:.5f}")
    print(f"    RMSE: {lstm_rmse[0]:.4f} Mbps · MAPE: {lstm_mape:.2f}%")

    # ── TRAIN TRANSFORMER ─────────────────────────────────
    print("\n[3] Training Transformer...")
    tft = SliceTransformer(len(feat_cols))
    tft_params = sum(p.numel() for p in tft.parameters())
    print(f"    Parameters: {tft_params:,}")
    tft_time, tft_val, tft_tl, tft_vl = train_model(
        tft, tr_dl, v_dl, f"{MODEL_DIR}/transformer_best.pt")
    tft_rmse, tft_mae, tft_mape, tft_pr, tft_tr = evaluate(
        tft, te_dl, sy, f"{MODEL_DIR}/transformer_best.pt")
    print(f"    Done in {tft_time:.0f}s · Best val: {tft_val:.5f}")
    print(f"    RMSE: {tft_rmse[0]:.4f} Mbps · MAPE: {tft_mape:.2f}%")

    # ── COMPARISON TABLE ──────────────────────────────────
    print("\n" + "=" * 60)
    print("  ABLATION STUDY — LSTM vs TRANSFORMER")
    print("=" * 60)
    print(f"\n  {'Metric':<25} {'LSTM':>12} {'Transformer':>14} {'Winner':>10}")
    print(f"  {'-'*63}")

    comparisons = [
        ('RMSE Throughput (Mbps)', lstm_rmse[0], tft_rmse[0], 'lower'),
        ('RMSE Latency (ms)',      lstm_rmse[1], tft_rmse[1], 'lower'),
        ('RMSE Loss Rate',         lstm_rmse[2], tft_rmse[2], 'lower'),
        ('MAE Throughput (Mbps)',  lstm_mae[0],  tft_mae[0],  'lower'),
        ('MAPE (%)',               lstm_mape,    tft_mape,    'lower'),
        ('Parameters',             lstm_params,  tft_params,  'lower'),
        ('Training Time (s)',      lstm_time,    tft_time,    'lower'),
    ]

    for name, lv, tv, better in comparisons:
        winner = 'LSTM' if (lv <= tv if better=='lower' else lv >= tv) else 'TFT'
        print(f"  {name:<25} {lv:>12.4f} {tv:>14.4f} {winner:>10}")

    # ── PLOTS ─────────────────────────────────────────────
    fig, axes = plt.subplots(2, 3, figsize=(16, 10))
    fig.suptitle('LSTM vs Transformer — 5G O-RAN Traffic Prediction',
                 fontsize=14, fontweight='bold')

    # Training curves
    axes[0,0].plot(lstm_tl, color='blue', alpha=0.8, label='LSTM Train')
    axes[0,0].plot(lstm_vl, color='blue', alpha=0.5, linestyle='--', label='LSTM Val')
    axes[0,0].plot(tft_tl,  color='red',  alpha=0.8, label='TFT Train')
    axes[0,0].plot(tft_vl,  color='red',  alpha=0.5, linestyle='--', label='TFT Val')
    axes[0,0].set_title('Training Curves Comparison')
    axes[0,0].set_xlabel('Epoch'); axes[0,0].set_ylabel('MSE Loss')
    axes[0,0].legend(fontsize=8); axes[0,0].grid(True, alpha=0.3)

    # Throughput predictions
    n_show = min(80, len(lstm_tr))
    axes[0,1].plot(lstm_tr[:n_show,0], color='black', alpha=0.8, label='Actual', linewidth=2)
    axes[0,1].plot(lstm_pr[:n_show,0], color='blue',  alpha=0.7, linestyle='--', label=f'LSTM (RMSE={lstm_rmse[0]:.2f})')
    axes[0,1].plot(tft_pr[:n_show,0],  color='red',   alpha=0.7, linestyle=':',  label=f'TFT  (RMSE={tft_rmse[0]:.2f})')
    axes[0,1].set_title('Throughput Prediction')
    axes[0,1].set_xlabel('Test sample'); axes[0,1].set_ylabel('Throughput (Mbps)')
    axes[0,1].legend(fontsize=8); axes[0,1].grid(True, alpha=0.3)

    # Latency predictions
    axes[0,2].plot(lstm_tr[:n_show,1], color='black', alpha=0.8, label='Actual', linewidth=2)
    axes[0,2].plot(lstm_pr[:n_show,1], color='blue',  alpha=0.7, linestyle='--', label=f'LSTM (RMSE={lstm_rmse[1]:.1f}ms)')
    axes[0,2].plot(tft_pr[:n_show,1],  color='red',   alpha=0.7, linestyle=':',  label=f'TFT  (RMSE={tft_rmse[1]:.1f}ms)')
    axes[0,2].set_title('Latency Prediction')
    axes[0,2].set_xlabel('Test sample'); axes[0,2].set_ylabel('Latency (ms)')
    axes[0,2].legend(fontsize=8); axes[0,2].grid(True, alpha=0.3)

    # RMSE bar chart
    metrics_names = ['Tput\n(Mbps)', 'Latency\n(ms÷10)', 'Loss×100']
    lstm_bars = [lstm_rmse[0], lstm_rmse[1]/10, lstm_rmse[2]*100]
    tft_bars  = [tft_rmse[0],  tft_rmse[1]/10,  tft_rmse[2]*100]
    x = np.arange(len(metrics_names))
    axes[1,0].bar(x-0.2, lstm_bars, 0.35, label='LSTM', color='blue', alpha=0.8)
    axes[1,0].bar(x+0.2, tft_bars,  0.35, label='TFT',  color='red',  alpha=0.8)
    axes[1,0].set_title('RMSE Comparison (normalised)')
    axes[1,0].set_xticks(x); axes[1,0].set_xticklabels(metrics_names)
    axes[1,0].legend(); axes[1,0].grid(True, alpha=0.3, axis='y')

    # MAPE comparison
    axes[1,1].bar(['LSTM','Transformer'], [lstm_mape, tft_mape],
                  color=['blue','red'], alpha=0.8)
    axes[1,1].axhline(y=20, color='orange', linestyle='--', label='Target 20%')
    axes[1,1].set_title('MAPE Comparison')
    axes[1,1].set_ylabel('MAPE (%)')
    axes[1,1].legend(); axes[1,1].grid(True, alpha=0.3, axis='y')
    for i,(v,c) in enumerate([(lstm_mape,'blue'),(tft_mape,'red')]):
        axes[1,1].text(i, v+0.3, f'{v:.2f}%', ha='center', fontweight='bold', color=c)

    # Parameters vs performance
    axes[1,2].scatter([lstm_params], [lstm_mape], color='blue', s=200,
                      label=f'LSTM ({lstm_params:,} params)', zorder=5)
    axes[1,2].scatter([tft_params],  [tft_mape],  color='red',  s=200,
                      label=f'TFT ({tft_params:,} params)',  zorder=5)
    axes[1,2].set_title('Model Complexity vs MAPE')
    axes[1,2].set_xlabel('Parameters'); axes[1,2].set_ylabel('MAPE (%)')
    axes[1,2].legend(fontsize=8); axes[1,2].grid(True, alpha=0.3)

    plt.tight_layout()
    out_png = f"{MODEL_DIR}/lstm_vs_transformer.png"
    plt.savefig(out_png, dpi=150, bbox_inches='tight')
    plt.close()
    print(f"\n  Plot saved: {out_png}")

    # Save results
    results = {
        "LSTM":        {"RMSE":lstm_rmse.tolist(),"MAE":lstm_mae.tolist(),"MAPE":float(lstm_mape),"params":lstm_params,"time_s":float(lstm_time)},
        "Transformer": {"RMSE":tft_rmse.tolist(), "MAE":tft_mae.tolist(), "MAPE":float(tft_mape), "params":tft_params, "time_s":float(tft_time)},
        "winner_mape": "LSTM" if lstm_mape <= tft_mape else "Transformer",
        "winner_rmse": "LSTM" if lstm_rmse[0] <= tft_rmse[0] else "Transformer",
    }
    with open(f"{MODEL_DIR}/ablation_results.json","w") as f:
        json.dump(results, f, indent=2)

    print(f"\n  Ablation results: {MODEL_DIR}/ablation_results.json")
    print("\n" + "=" * 60)
    print("  TASK 2.4 + 2.5 COMPLETE ✅")
    print(f"  LSTM MAPE:        {lstm_mape:.2f}%")
    print(f"  Transformer MAPE: {tft_mape:.2f}%")
    print(f"  Winner:           {results['winner_mape']}")
    print("=" * 60)

if __name__ == "__main__":
    main()
