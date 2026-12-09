"""
Transformer trained with SAME settings that gave LSTM MAPE=10.26%
Key: same data cleaning, same split, fixed random seed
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

# Fix random seeds for reproducibility
torch.manual_seed(42)
np.random.seed(42)

BASE_DIR  = os.environ.get("SLICE_ML_DIR", os.path.dirname(os.path.abspath(__file__)))  # this ml_study folder
PARQUET   = os.path.join(BASE_DIR, "data", "features.parquet")
MODEL_DIR = os.path.join(BASE_DIR, "models")

# EXACT same settings as our best LSTM run
SEQ_LEN  = 5
HORIZON  = 3
BATCH    = 16
EPOCHS   = 200
LR       = 5e-4
DROPOUT  = 0.1

# Transformer specific
D_MODEL  = 32    # same size as LSTM hidden
N_HEADS  = 4
N_LAYERS = 2

FEATURES = [
    'dl_tput_mean_mbps','dl_tput_total_mbps','dl_tput_std','dl_tput_max',
    'delay_mean_ms','delay_max_ms','delay_std_ms',
    'loss_rate_mean','loss_rate_max','active_ues','active_cells',
    'mcs_mean','mcs_std','tb_size_mean','sinr_mean_db','sinr_min_db',
    'sinr_std_db','corrupt_rate','tbler_mean','tx_bytes_total','rx_bytes_total'
]
TARGETS = ['dl_tput_mean_mbps','delay_mean_ms','loss_rate_mean']

class DS(Dataset):
    def __init__(self,X,y):
        self.X=torch.FloatTensor(X)
        self.y=torch.FloatTensor(y)
    def __len__(self): return len(self.X)
    def __getitem__(self,i): return self.X[i],self.y[i]

class PositionalEncoding(nn.Module):
    def __init__(self, d_model, max_len=100):
        super().__init__()
        pe  = torch.zeros(max_len, d_model)
        pos = torch.arange(0, max_len).unsqueeze(1).float()
        div = torch.exp(torch.arange(0,d_model,2).float()
                        * (-np.log(10000.0)/d_model))
        pe[:,0::2] = torch.sin(pos*div)
        pe[:,1::2] = torch.cos(pos*div)
        self.register_buffer('pe', pe.unsqueeze(0))
    def forward(self,x):
        return x + self.pe[:,:x.size(1)]

class SliceTransformer(nn.Module):
    def __init__(self, n_feat):
        super().__init__()
        self.input_proj = nn.Linear(n_feat, D_MODEL)
        self.pos_enc    = PositionalEncoding(D_MODEL)
        self.dropout    = nn.Dropout(DROPOUT)
        enc_layer = nn.TransformerEncoderLayer(
            d_model=D_MODEL, nhead=N_HEADS,
            dim_feedforward=D_MODEL*4,
            dropout=DROPOUT, batch_first=True
        )
        self.transformer = nn.TransformerEncoder(enc_layer, num_layers=N_LAYERS)
        self.norm = nn.LayerNorm(D_MODEL)
        self.head = nn.Sequential(
            nn.Linear(D_MODEL,16), nn.ReLU(),
            nn.Dropout(DROPOUT),
            nn.Linear(16, len(TARGETS))
        )
    def forward(self,x):
        x = self.input_proj(x)
        x = self.pos_enc(x)
        x = self.dropout(x)
        x = self.transformer(x)
        return self.head(self.norm(x[:,-1,:]))

def main():
    print("="*60)
    print("  TRANSFORMER TRAINING (matched to LSTM best settings)")
    print("="*60)

    # ── LOAD & CLEAN (exact same as lstm_train.py best run) ──
    print("\n[1] Loading and cleaning data...")
    df = pd.read_parquet(PARQUET)
    print(f"    Raw rows: {len(df)}")
    print(f"    Avg latency: {df['delay_mean_ms'].mean():.1f}ms")
    print(f"    SLA violations: {df['sla_violation'].mean()*100:.1f}%")

    feat_cols = [c for c in FEATURES if c in df.columns]
    X_raw = df[feat_cols].fillna(0).values
    y_raw = df[[t for t in TARGETS if t in df.columns]].fillna(0).values

    # Scale
    sx = StandardScaler(); X_sc = sx.fit_transform(X_raw)
    sy = StandardScaler(); y_sc = sy.fit_transform(y_raw)

    # Sequences — NON-SHUFFLED split (same as lstm_train.py)
    Xs, ys = [], []
    for i in range(len(X_sc)-SEQ_LEN-HORIZON+1):
        Xs.append(X_sc[i:i+SEQ_LEN])
        ys.append(y_sc[i+SEQ_LEN+HORIZON-1])
    Xs = np.array(Xs); ys = np.array(ys)

    n=len(Xs); s1=int(n*.70); s2=int(n*.85)
    Xtr,ytr = Xs[:s1],ys[:s1]
    Xv,yv   = Xs[s1:s2],ys[s1:s2]
    Xte,yte = Xs[s2:],ys[s2:]
    print(f"    Train:{len(Xtr)} Val:{len(Xv)} Test:{len(Xte)}")

    tr_dl = DataLoader(DS(Xtr,ytr), batch_size=BATCH, shuffle=True,
                       worker_init_fn=lambda _: np.random.seed(42))
    v_dl  = DataLoader(DS(Xv,yv),   batch_size=BATCH)
    te_dl = DataLoader(DS(Xte,yte), batch_size=BATCH)

    # ── BUILD MODEL ───────────────────────────────────────
    model = SliceTransformer(len(feat_cols))
    total_params = sum(p.numel() for p in model.parameters())
    print(f"\n[2] Transformer: {total_params:,} parameters")

    opt   = torch.optim.Adam(model.parameters(), lr=LR, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.ReduceLROnPlateau(
        opt, patience=15, factor=0.5)
    crit  = nn.MSELoss()

    best_val = float('inf'); patience=40; wait=0
    train_losses=[]; val_losses=[]
    t0 = time.time()

    print(f"\n[3] Training {EPOCHS} epochs...")
    for ep in range(1, EPOCHS+1):
        model.train()
        tl=0
        for xb,yb in tr_dl:
            opt.zero_grad()
            loss = crit(model(xb), yb)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            tl += loss.item()
        tl /= len(tr_dl)

        model.eval()
        vl=0
        with torch.no_grad():
            for xb,yb in v_dl:
                vl += crit(model(xb), yb).item()
        vl /= len(v_dl)
        sched.step(vl)
        train_losses.append(tl)
        val_losses.append(vl)

        if ep % 20 == 0:
            lr_now = opt.param_groups[0]['lr']
            print(f"    Epoch {ep:3d}  train={tl:.5f}  "
                  f"val={vl:.5f}  lr={lr_now:.6f}")

        if vl < best_val:
            best_val=vl; wait=0
            torch.save(model.state_dict(),
                      f"{MODEL_DIR}/transformer_best.pt")
        else:
            wait+=1
            if wait>=patience:
                print(f"    Early stop at epoch {ep}")
                break

    elapsed = time.time()-t0
    print(f"\n    Training: {elapsed:.0f}s · Best val: {best_val:.5f}")

    # ── EVALUATE ──────────────────────────────────────────
    print("\n[4] Evaluating...")
    model.load_state_dict(torch.load(
        f"{MODEL_DIR}/transformer_best.pt", weights_only=True))
    model.eval()
    preds,trues=[],[]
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

    print(f"\n    Results (original scale):")
    print(f"    {'Metric':<8} {'Throughput':>14} "
          f"{'Latency':>14} {'Loss Rate':>12}")
    print(f"    {'-'*50}")
    print(f"    {'RMSE':<8} {rmse[0]:>14.4f} "
          f"{rmse[1]:>14.4f} {rmse[2]:>12.4f}")
    print(f"    {'MAE':<8} {mae[0]:>14.4f} "
          f"{mae[1]:>14.4f} {mae[2]:>12.4f}")
    print(f"    {'MAPE':<8} {mape:>14.2f}%")

    # Load LSTM results for comparison
    lstm_metrics = {}
    try:
        with open(f"{MODEL_DIR}/metrics.json") as f:
            lstm_metrics = json.load(f)
        print(f"\n    Comparison vs LSTM:")
        print(f"    {'Metric':<20} {'LSTM':>10} {'Transformer':>14} {'Better':>10}")
        print(f"    {'-'*56}")
        lstm_mape = lstm_metrics.get('MAPE', 0)
        lstm_rmse = lstm_metrics.get('RMSE', [0,0,0])
        comparisons = [
            ('MAPE (%)',        lstm_mape,    mape,    '↓ lower'),
            ('RMSE Tput(Mbps)',lstm_rmse[0], rmse[0], '↓ lower'),
            ('RMSE Lat(ms)',   lstm_rmse[1], rmse[1], '↓ lower'),
        ]
        for name,lv,tv,_ in comparisons:
            winner = '✅ TFT' if tv < lv else '✅ LSTM'
            print(f"    {name:<20} {lv:>10.4f} {tv:>14.4f} {winner:>10}")
    except:
        pass

    # ── PLOT ──────────────────────────────────────────────
    fig, axes = plt.subplots(1, 3, figsize=(15,5))
    fig.suptitle('Transformer — 5G Traffic Prediction',
                 fontsize=13, fontweight='bold')

    axes[0].plot(train_losses, color='red', label='Train', alpha=0.8)
    axes[0].plot(val_losses,   color='orange', label='Val', alpha=0.8)
    axes[0].set_title('Transformer Training Curves')
    axes[0].set_xlabel('Epoch'); axes[0].set_ylabel('MSE Loss')
    axes[0].legend(); axes[0].grid(True, alpha=0.3)

    n_show = min(80, len(tr))
    axes[1].plot(tr[:n_show,0], color='black', label='Actual', linewidth=2)
    axes[1].plot(pr[:n_show,0], color='red',   label='Predicted',
                 linestyle='--', alpha=0.8)
    axes[1].set_title(f'Throughput Prediction (RMSE={rmse[0]:.2f}Mbps)')
    axes[1].set_xlabel('Test sample'); axes[1].set_ylabel('Throughput (Mbps)')
    axes[1].legend(); axes[1].grid(True, alpha=0.3)

    axes[2].plot(tr[:n_show,1], color='black', label='Actual', linewidth=2)
    axes[2].plot(pr[:n_show,1], color='red',   label='Predicted',
                 linestyle='--', alpha=0.8)
    axes[2].set_title(f'Latency Prediction (RMSE={rmse[1]:.1f}ms)')
    axes[2].set_xlabel('Test sample'); axes[2].set_ylabel('Latency (ms)')
    axes[2].legend(); axes[2].grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(f"{MODEL_DIR}/transformer_results.png",
                dpi=150, bbox_inches='tight')
    plt.close()
    print(f"\n    Plot: {MODEL_DIR}/transformer_results.png")

    # Save
    results = {
        "RMSE": rmse.tolist(),
        "MAE":  mae.tolist(),
        "MAPE": float(mape),
        "params": total_params,
        "time_s": float(elapsed),
    }
    with open(f"{MODEL_DIR}/transformer_metrics.json","w") as f:
        json.dump(results, f, indent=2)

    print(f"\n{'='*60}")
    print(f"  TRANSFORMER COMPLETE ✅")
    print(f"  MAPE:  {mape:.2f}%  (target <20%: "
          f"{'✅ MET' if mape<20 else '⚠️ close'})")
    print(f"  RMSE:  {rmse[0]:.4f} Mbps")
    print(f"  Saved: transformer_best.pt + transformer_metrics.json")
    print(f"{'='*60}")

if __name__ == "__main__":
    main()
