"""
validate_predictor.py — proves the LSTM really forecasts LATENCY ahead of time,
instead of (a) predicting the wrong column or (b) just echoing the recent past.

Run AFTER lstm_train.py:
    python3 validate_predictor.py

Checks (each prints PASS / FAIL in plain language):
  1. Sanity      — targets are delay/loss, loss error is physically possible.
  2. Baseline    — model beats "assume delay stays the same as now" (persistence).
  3. Lag         — model's forecast lines up with the FUTURE, not the past.
  4. Spikes      — model warns about delay-SLO exceedances before they happen,
                   evaluated on the contract latency of each slice type in
                   orchestrator/slice_profiles.py (URLLC-1, eMBB-2, MIoT-1).

Output: models/validation_report.json and models/validation_plot.png
"""
import json
import os
import sys

import numpy as np
import pandas as pd
import torch
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lstm_train as lt  # reuses FEATURES, TARGETS, SliceLSTM, make_sequences, constants

BASE_DIR = lt.BASE_DIR
MODEL_DIR = lt.MODEL_DIR
STEP_MS = 100  # one feature row = 100 ms window (data_loader.build_features)

# Delay SLO thresholds (ms) — the slice catalogue is the single source of truth
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "orchestrator"))
from slice_profiles import catalogue as _catalogue  # noqa: E402

_CAT = _catalogue()
SLO_MS = {"eMBB": _CAT["eMBB-2"].profile.latency_ms,
          "URLLC": _CAT["URLLC-1"].profile.latency_ms,
          "mIoT": _CAT["MIoT-1"].profile.latency_ms}


def rmse(a, b):
    return float(np.sqrt(np.mean((a - b) ** 2)))


def main():
    report = {"checks": {}}
    df = pd.read_parquet(lt.PARQUET)
    feat_cols = [c for c in lt.FEATURES if c in df.columns]
    target_idx = [feat_cols.index(t) for t in lt.TARGETS]
    d_i = lt.TARGETS.index("delay_mean_ms")
    delay_col = target_idx[d_i]

    data = df[feat_cols].fillna(0).values
    mean = np.load(f"{MODEL_DIR}/scaler_mean.npy")
    std = np.load(f"{MODEL_DIR}/scaler_std.npy")
    data_s = (data - mean) / (std + 1e-12)

    groups = lt.contiguous_groups(df)  # same gap-free windows as training
    H, L = lt.HORIZON, lt.SEQ_LEN

    # Rebuild sequences, remembering which row each target comes from
    X, tgt_rows = [], []
    for i in range(len(data_s) - L - H + 1):
        j = i + L + H - 1
        if groups is not None and groups[i] != groups[j]:
            continue
        X.append(data_s[i:i + L])
        tgt_rows.append(j)
    X, tgt_rows = np.array(X), np.array(tgt_rows)
    s2 = int(len(X) * 0.85)  # same 70/15/15 time-ordered split as lstm_train.py
    X_te, rows_te = X[s2:], tgt_rows[s2:]

    model = lt.SliceLSTM(input_size=len(feat_cols))
    model.load_state_dict(torch.load(f"{MODEL_DIR}/lstm_best.pt", weights_only=True))
    model.eval()
    with torch.no_grad():
        pred_s = model(torch.FloatTensor(X_te)).numpy()
    pred = pred_s * std[target_idx] + mean[target_idx]
    true = data[rows_te][:, target_idx]
    pred_delay, true_delay = pred[:, d_i], true[:, d_i]
    # Persistence baseline: "delay 300 ms from now = delay right now"
    persist_delay = data[rows_te - H, delay_col]

    # ── 1. Sanity ──────────────────────────────────────────
    loss_rmse = rmse(pred[:, 2], true[:, 2])
    ok1 = (feat_cols[delay_col] == "delay_mean_ms") and loss_rmse <= 1.0
    report["checks"]["1_sanity"] = {
        "pass": bool(ok1), "target_columns": [feat_cols[k] for k in target_idx],
        "loss_rate_rmse": loss_rmse,
        "meaning": "Model is predicting the right things (delay, loss), and loss error is possible (<=1)."}

    # ── 2. Beat persistence baseline ───────────────────────
    r_model, r_persist = rmse(pred_delay, true_delay), rmse(persist_delay, true_delay)
    skill = 1 - r_model / r_persist if r_persist > 0 else float("nan")
    ok2 = bool(skill > 0.05)
    report["checks"]["2_beats_baseline"] = {
        "pass": ok2, "delay_rmse_model_ms": r_model,
        "delay_rmse_persistence_ms": r_persist, "skill": skill,
        "meaning": "Model forecasts delay better than just assuming it won't change (needs >5% better)."}

    # ── 3. Lag check ───────────────────────────────────────
    # corr(pred[k], true[k - lag]); lag 0 = aligned with the future it claims to forecast,
    # lag H = it's really just repeating the value it last saw.
    corrs = {}
    for lag in range(0, H + 3):
        if lag >= len(pred_delay) - 2:
            break
        a = pred_delay[lag:]
        b = true_delay[:len(true_delay) - lag] if lag else true_delay
        corrs[lag] = float(np.corrcoef(a, b)[0, 1]) if np.std(a) > 0 and np.std(b) > 0 else 0.0
    best_lag = max(corrs, key=corrs.get)
    ok3 = bool(best_lag < H)
    report["checks"]["3_not_lagging"] = {
        "pass": ok3, "best_lag_steps": best_lag, "horizon_steps": H, "corr_by_lag": corrs,
        "meaning": f"Forecast matches the future (lag 0) rather than the past (lag {H})."}

    # ── 4. Spike warnings per delay SLO ────────────────────
    spikes = {}
    contiguous = np.r_[False, (np.diff(rows_te) == 1) & (np.diff(groups[rows_te]) == 0)]
    for sl, th in SLO_MS.items():
        above_true = true_delay > th
        onset = above_true & contiguous & ~np.r_[True, above_true[:-1]]
        n_on = int(onset.sum())
        normal = ~above_true
        entry = {"threshold_ms": th, "onsets_in_test": n_on}
        if n_on == 0:
            entry.update(pass_=None, note="No SLO-crossing events at this threshold in test data "
                         "(either always above or always below) — cannot evaluate.")
        else:
            rec_model = float((pred_delay[onset] > th).mean())
            rec_persist = float((persist_delay[onset] > th).mean())
            fa = float((pred_delay[normal] > th).mean()) if normal.any() else None
            entry.update(recall_model=rec_model, recall_persistence=rec_persist,
                         false_alarm_rate=fa, warning_lead_time_ms=H * STEP_MS,
                         pass_=bool(rec_model >= 0.5 and rec_model > rec_persist
                                    and (fa is None or fa <= 0.2)))
        spikes[sl] = entry
    evaluable = [v["pass_"] for v in spikes.values() if v["pass_"] is not None]
    ok4 = bool(evaluable) and all(evaluable)
    report["checks"]["4_spike_warnings"] = {
        "pass": ok4, "per_slo": spikes,
        "meaning": "Of the moments delay crossed the SLO, how many did the model warn about "
                   f"{H * STEP_MS} ms early (>=50%, better than baseline, <=20% false alarms)."}

    report["overall_pass"] = bool(ok1 and ok2 and ok3 and ok4)
    report["test_samples"] = int(len(true_delay))
    report["note"] = ("Aggregate (all-slice) delay only: features.parquet has no per-slice delay, "
                      "and URLLC's 1 ms SLO is below the 100 ms measurement window.")
    with open(f"{MODEL_DIR}/validation_report.json", "w") as f:
        json.dump(report, f, indent=2, default=lambda o: None if o != o else o)

    # Plot
    fig, ax = plt.subplots(1, 2, figsize=(14, 4))
    n = min(300, len(true_delay))
    ax[0].plot(true_delay[:n], label="Actual delay", color="black")
    ax[0].plot(pred_delay[:n], "--", label="LSTM forecast (300 ms ahead)", color="red")
    ax[0].plot(persist_delay[:n], ":", label="Baseline: no change", color="gray")
    for sl, th in SLO_MS.items():
        if th >= 10:
            ax[0].axhline(th, lw=0.8, alpha=0.5, label=f"{sl} SLO {th:.0f} ms")
    ax[0].set_title("Delay forecast vs actual (test set)"); ax[0].set_ylabel("ms"); ax[0].legend(fontsize=7)
    ax[1].bar([str(k) for k in corrs], list(corrs.values()),
              color=["green" if k == best_lag else "steelblue" for k in corrs])
    ax[1].set_title("Match vs shift (best should be 0, not %d)" % H)
    ax[1].set_xlabel("lag (steps of 100 ms)"); ax[1].set_ylabel("correlation")
    plt.tight_layout(); plt.savefig(f"{MODEL_DIR}/validation_plot.png", dpi=130)

    print("=" * 60)
    print("  PREDICTOR VALIDATION")
    print("=" * 60)
    for name, c in report["checks"].items():
        print(f"  {'PASS' if c['pass'] else 'FAIL'}  {name:<20} {c['meaning']}")
    print(f"\n  delay RMSE: model {r_model:.1f} ms vs baseline {r_persist:.1f} ms (skill {skill:+.2f})")
    print(f"  best lag: {best_lag} step(s)")
    for sl, v in spikes.items():
        if v["pass_"] is None:
            print(f"  {sl:<6} SLO {v['threshold_ms']:>6.0f} ms: not evaluable ({v['onsets_in_test']} crossings)")
        else:
            print(f"  {sl:<6} SLO {v['threshold_ms']:>6.0f} ms: warned {v['recall_model']*100:.0f}% "
                  f"(baseline {v['recall_persistence']*100:.0f}%), false alarms "
                  f"{(v['false_alarm_rate'] or 0)*100:.0f}%, {v['onsets_in_test']} crossings")
    print(f"\n  OVERALL: {'PASS' if report['overall_pass'] else 'FAIL'}")
    print(f"  Saved: {MODEL_DIR}/validation_report.json, validation_plot.png")


if __name__ == "__main__":
    main()
