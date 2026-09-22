"""
forecast_study_v2.py — chooses the v2 demand forecasters on REAL ns-3 traffic (numpy only).

Data: per-slice offered demand per 100 ms control period measured by ns-3 in the v1 campaign
(reports/ns3_reference/runs/<scenario>/<policy>/seed<N>/windows.jsonl). Traffic is identical for
every policy of a seed/scenario, so there are 6 independent histories (3 seeds x 2 scenarios).

Target (same as v1, train_forecasters.py): peak demand over the next 3 periods (300 ms).
Protocol: leave-one-seed-out cross-validation (train on 2 seeds, test on the third, both
scenarios), every model run step by step through the same class the orchestrator uses live.
Metrics per slice type: MAPE (windows with target > 0.1 Mbps), RMSE (Mbps), under-provision rate
(forecast below the target), pinball loss.

Selection rule (fixed before looking at results):
  eMBB         lowest cross-validated MAPE
  URLLC, MIoT  lowest cross-validated MAPE among models whose under-provision rate is not higher
               than the v1 model's (under-provisioning these slices is the costly error)
  If no candidate beats the v1 model's MAPE, the v1 model is kept.

    python forecast_study_v2.py <v1 runs dir> [--gru] [--write]
--gru also trains GRUs (mean and quantile loss) on the ns-3 traffic of each fold (needs torch;
early stopping on one training seed, so the test seed is never seen).
--write stores the chosen models in models/slice_forecasters.json and the report in
models/forecast_study_v2.json (the v1 models stay in models/slice_forecasters_v1.json).
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from slice_forecasters import (ForecasterBank, EwmaForecaster, GruForecaster,  # noqa: E402
                               HoltForecaster, LinearLogForecaster, PersistenceForecaster,
                               RecentMaxForecaster)

USE_GRU = False
GRU_TRAINED = {}   # (typ, test_seed, loss) -> weights, for the final refit report

H = 3
TYPES = {"URLLC": ["URLLC-1"], "eMBB": ["eMBB-1", "eMBB-2"], "MIoT": ["MIoT-1"]}
SCALE = {"URLLC": 1e6, "eMBB": 1e7, "MIoT": 1e6}
TAU = {"URLLC": 0.95, "eMBB": 0.75, "MIoT": 0.90}
EMBB2 = (300, 1000)      # window indices of the eMBB-2 lifetime (30-100 s)
SEEDS = (1, 2, 3)
V1_FILE = os.path.join(HERE, "models", "slice_forecasters_v1.json")


def load(runs):
    data = {}
    for sc in ("in_contract", "stress"):
        for sd in SEEDS:
            path = os.path.join(runs, sc, "orch", f"seed{sd}", "windows.jsonl")
            ws = [json.loads(l) for l in open(path) if l.strip()]
            for typ, names in TYPES.items():
                for nm in names:
                    d = np.array([w[nm]["offered_mbps"] * 1e6 for w in ws])
                    if nm == "eMBB-2":
                        d = d[EMBB2[0]:EMBB2[1]]
                    data.setdefault(typ, []).append((sd, sc, nm, d))
    return data


def targets(d):
    y = np.full(len(d), np.nan)
    for t in range(len(d) - H):
        y[t] = d[t + 1:t + 1 + H].max()
    return y


def run(factory, seqs):
    P, Y = [], []
    for d in seqs:
        f = factory()
        p = np.zeros(len(d))
        for t, x in enumerate(d):
            f.update(float(x))
            p[t] = f.forecast(H)
        P.append(p)
        Y.append(targets(d))
    return np.concatenate(P), np.concatenate(Y)


def metrics(p, y, tau):
    m = ~np.isnan(y)
    p, y = p[m] / 1e6, y[m] / 1e6
    pos = y > 0.1
    e = y - p
    return {"mape_pct": float(np.mean(np.abs(p[pos] - y[pos]) / y[pos]) * 100),
            "rmse_mbps": float(np.sqrt(np.mean((p - y) ** 2))),
            "under_rate": float(np.mean(p < y - 1e-9)),
            "pinball": float(np.mean(np.maximum(tau * e, (tau - 1) * e))),
            "n": int(m.sum())}


def design(seqs, p, scale):
    """Rows exactly as LinearLogForecaster sees them at run time (zero-padded history)."""
    X, T = [], []
    for d in seqs:
        u = np.log1p(np.maximum(d, 0) / scale)
        hist = np.zeros(p)
        y = targets(d)
        for t in range(len(d)):
            hist = np.append(hist[1:], u[t])
            if not np.isnan(y[t]):
                X.append(hist.copy())
                T.append(math.log1p(y[t] / scale))
    return np.array(X), np.array(T)


def fit_ar(seqs, p, lam, scale, tau_offset):
    X, T = design(seqs, p, scale)
    A = np.hstack([X, np.ones((len(X), 1))])
    reg = lam * np.eye(A.shape[1])
    reg[-1, -1] = 0.0
    coef = np.linalg.solve(A.T @ A + reg, A.T @ T)
    w, b = coef[:-1], coef[-1]
    offset = 0.0
    if tau_offset:
        offset = float(np.quantile(T - (X @ w + b), tau_offset))
    return {"weights": [float(v) for v in w], "bias": float(b), "scale": scale, "offset": offset}


def candidates(typ, train, train_by_seed=None, test_seed=None):
    scale = SCALE[typ]
    c = {"v1": lambda: ForecasterBank(V1_FILE).make(typ), "persistence": PersistenceForecaster}
    for k in (2, 3, 4, 6):
        c[f"recent_max k={k}"] = (lambda k=k: RecentMaxForecaster(k=k))
    for a in (0.3, 0.5, 0.7):
        c[f"ewma a={a}"] = (lambda a=a: EwmaForecaster(alpha=a))
    for a, b in ((0.5, 0.3), (0.7, 0.3), (0.7, 0.1)):
        c[f"holt a={a} b={b}"] = (lambda a=a, b=b: HoltForecaster(alpha=a, beta=b))
    fitted = {}
    for p in (3, 6, 10):
        for lam in (0.01, 0.1, 1.0):
            for q in (0.0, 0.5, 0.75, TAU[typ]):
                prm = fit_ar(train, p, lam, scale, q)
                key = f"ar_log p={p} lam={lam} q={q}"
                fitted[key] = prm
                c[key] = (lambda prm=prm: LinearLogForecaster(**prm))
    if USE_GRU and train_by_seed:
        import train_forecasters as tf
        seeds = sorted(train_by_seed)
        for loss in ("mse", "quantile"):
            w, meta = tf.train_gru(typ, loss, TAU[typ], train_by_seed[seeds[0]], train_by_seed[seeds[1]])
            GRU_TRAINED[(typ, test_seed, loss)] = dict(meta, patience=30)
            c[f"gru_ns3 loss={loss}"] = (lambda w=w: GruForecaster(w, scale))
    return c, fitted


def study(data):
    out = {}
    for typ, series in data.items():
        folds = {}
        for test_seed in SEEDS:
            train = [d for sd, _, _, d in series if sd != test_seed]
            test = [d for sd, _, _, d in series if sd == test_seed]
            by_seed = {}
            for sd, _, _, d in series:
                if sd != test_seed:
                    by_seed.setdefault(sd, []).append(d)
            cands, _ = candidates(typ, train, by_seed, test_seed)
            for name, fac in cands.items():
                p, y = run(fac, test)
                folds.setdefault(name, []).append(metrics(p, y, TAU[typ]))
        cv = {name: {k: float(np.mean([f[k] for f in fl])) for k in fl[0]} for name, fl in folds.items()}
        v1 = cv["v1"]
        if typ == "eMBB":
            ok = cv
        else:
            ok = {n: m for n, m in cv.items() if m["under_rate"] <= v1["under_rate"] + 1e-12}
        best = min(ok, key=lambda n: ok[n]["mape_pct"])
        if cv[best]["mape_pct"] >= v1["mape_pct"]:
            best = "v1"
        out[typ] = {"cv": cv, "best": best, "v1": v1, "chosen": cv[best]}
    return out


def final_spec(typ, best, data):
    """Refit the chosen configuration on all six histories for deployment."""
    seqs = [d for _, _, _, d in data[typ]]
    if best == "v1":
        return json.load(open(V1_FILE))["per_type"][typ]
    if best == "persistence":
        return {"kind": "persistence", "model": "persistence (the last measured demand)", "params": {}}
    kind, *kv = best.split()
    prm = dict(x.split("=") for x in kv)
    if kind == "recent_max":
        return {"kind": "recent_max", "model": f"peak of the last {prm['k']} control periods",
                "params": {"k": int(prm["k"])}}
    if kind == "ewma":
        return {"kind": "ewma", "model": f"exponential moving average (alpha {prm['a']})",
                "params": {"alpha": float(prm["a"])}}
    if kind == "holt":
        return {"kind": "holt", "model": f"double exponential smoothing (alpha {prm['a']}, beta {prm['b']})",
                "params": {"alpha": float(prm["a"]), "beta": float(prm["b"])}}
    if kind == "gru_ns3":
        # retrain on all six histories for the median best epoch found by early stopping in the
        # cross-validation folds (no data left for early stopping once every history is used)
        import train_forecasters as tf
        loss = dict(x.split("=") for x in kv)["loss"]
        best_epochs = sorted(m["epochs"] - m["patience"] for (t, _, l), m in GRU_TRAINED.items()
                             if t == typ and l == loss)
        n_ep = max(20, best_epochs[len(best_epochs) // 2])
        w, meta = tf.train_gru(typ, loss, TAU[typ], seqs, seqs, epochs=n_ep, patience=10 ** 9)
        if meta["parity_rel_err"] > 1e-3:
            raise RuntimeError(f"pure-Python GRU does not match PyTorch: {meta}")
        return {"kind": "gru",
                "model": f"single-layer GRU (16 hidden) on log1p(demand), {loss} loss, retrained on the "
                         f"ns-3 traffic of the v1 campaign",
                "params": {"weights": w, "scale": SCALE[typ]},
                "training": {"data": "ns-3 v1 campaign, all 6 histories", "loss": loss, "epochs": n_ep,
                             "cv_best_epochs": best_epochs, "parity_rel_err": meta["parity_rel_err"]}}
    if kind == "ar_log":
        return {"kind": "ar_log",
                "model": f"linear autoregression on log1p(demand), {prm['p']} past periods, ridge "
                         f"{prm['lam']}, quantile offset {prm['q']}",
                "params": fit_ar(seqs, int(prm["p"]), float(prm["lam"]), SCALE[typ], float(prm["q"]))}
    raise ValueError(best)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--gru", action="store_true")
    a = ap.parse_args()
    global USE_GRU
    USE_GRU = a.gru
    data = load(a.runs)
    res = study(data)
    total_v1 = total_new = n_tot = 0
    for typ, r in res.items():
        v1, ch = r["v1"], r["chosen"]
        n = ch["n"]
        total_v1 += v1["mape_pct"] * n
        total_new += ch["mape_pct"] * n
        n_tot += n
        print(f"{typ:5}  v1: MAPE {v1['mape_pct']:6.2f}%  under {v1['under_rate']*100:5.1f}%  RMSE {v1['rmse_mbps']:6.3f}"
              f"   ->  {r['best']:<28} MAPE {ch['mape_pct']:6.2f}%  under {ch['under_rate']*100:5.1f}%  "
              f"RMSE {ch['rmse_mbps']:6.3f}")
        top = sorted(r["cv"].items(), key=lambda kv: kv[1]["mape_pct"])[:5]
        for name, m in top:
            print(f"         {name:<30} MAPE {m['mape_pct']:6.2f}%  under {m['under_rate']*100:5.1f}%  "
                  f"RMSE {m['rmse_mbps']:6.3f}")
    print(f"ALL    v1 MAPE {total_v1 / n_tot:.2f}%  ->  v2 MAPE {total_new / n_tot:.2f}%  (window-weighted, cross-validated)")
    if a.write:
        v1spec = json.load(open(V1_FILE))
        spec = {"description": "v2 forecasters chosen on real ns-3 traffic by forecast_study_v2.py "
                               "(leave-one-seed-out CV over the 6 v1 ns-3 traffic histories)",
                "horizon_windows": H, "window_ms": 100,
                "data": "per-slice demand of the v1 ns-3 campaign: 3 seeds x 2 scenarios, 120 s each",
                "selection": "leave-one-seed-out cross-validation; eMBB by lowest MAPE, URLLC/MIoT by "
                             "lowest MAPE without a higher under-provision rate than the v1 model",
                "per_type": {}}
        for typ, r in res.items():
            s = final_spec(typ, r["best"], data)
            s = dict(s)
            s.setdefault("candidates", sorted(r["cv"]))
            s["selection_metric"] = {"name": "cv_mape_pct", "rule": "min MAPE" + (
                "" if typ == "eMBB" else " with under-provision rate <= v1")}
            s["test_metrics"] = {"cv_mape_pct": r["chosen"]["mape_pct"], "cv_rmse_mbps": r["chosen"]["rmse_mbps"],
                                 "cv_under_provision_rate": r["chosen"]["under_rate"],
                                 "v1_cv_mape_pct": r["v1"]["mape_pct"], "v1_cv_under_provision_rate": r["v1"]["under_rate"],
                                 "chosen": r["best"]}
            spec["per_type"][typ] = s
        json.dump(spec, open(os.path.join(HERE, "models", "slice_forecasters.json"), "w"), indent=1)
        json.dump({"results": {t: {"best": r["best"], "v1": r["v1"], "chosen": r["chosen"], "cv": r["cv"]}
                               for t, r in res.items()},
                   "overall": {"v1_mape_pct": total_v1 / n_tot, "v2_mape_pct": total_new / n_tot},
                   "v1_models": {t: v1spec["per_type"][t]["kind"] for t in TYPES}},
                  open(os.path.join(HERE, "models", "forecast_study_v2.json"), "w"), indent=1)
        print("written models/slice_forecasters.json and models/forecast_study_v2.json")


if __name__ == "__main__":
    main()
