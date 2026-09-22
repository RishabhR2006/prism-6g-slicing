"""
train_forecasters.py — trains and selects the demand predictor for each slice type.

    python train_forecasters.py            (needs numpy + torch; writes models/slice_forecasters.json)

Data: per-slice demand per 100 ms control period from the scenario traffic generator
(ran_slice_sim.build_traffic), in-contract and stress variants, disjoint seed sets:
train 1000-1039, validation 2000-2009, test 3000-3009 (the evaluations use seeds 1-3).
Target: peak demand over the next 300 ms (what the orchestrator provisions for).
Candidates per slice type: persistence, EWMA, Holt, GRU (mean, MSE) and GRU (quantile, pinball).
Selection metric (validation), chosen per slice type's priorities:
  URLLC  pinball loss tau=0.95 (latency first: penalise under-provisioning)
  MIoT   pinball loss tau=0.90 (device reports must get through)
  eMBB   RMSE (throughput first)
"""
import json
import math
import os
import time

import numpy as np
import torch

import ran_slice_sim as sim
from slice_forecasters import EwmaForecaster, GruForecaster, HoltForecaster, PersistenceForecaster

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "models", "slice_forecasters.json")
SLOTS_PER_WINDOW = int(100 / sim.SLOT_MS)
H_AHEAD = 3
TYPES = {"URLLC": ["URLLC-1"], "eMBB": ["eMBB-1", "eMBB-2"], "MIoT": ["MIoT-1"]}
SCALE = {"URLLC": 1e6, "eMBB": 1e7, "MIoT": 1e6}
METRIC = {"URLLC": ("pinball", 0.95), "MIoT": ("pinball", 0.90), "eMBB": ("rmse", None)}
QUANTILE = {"URLLC": 0.95, "MIoT": 0.90, "eMBB": 0.75}
SEEDS = {"train": range(1000, 1040), "val": range(2000, 2010), "test": range(3000, 3010)}
EMBB2 = (30.0, 100.0)
torch.set_num_threads(2)


def series_for(seed):
    rng = np.random.default_rng(seed)
    stress = seed % 2 == 1
    tr = sim.build_traffic(120.0, rng, {"eMBB-2": EMBB2}, stress=stress)
    out = {}
    for name, bits in tr.items():
        n = len(bits) // SLOTS_PER_WINDOW
        d = bits[: n * SLOTS_PER_WINDOW].reshape(n, SLOTS_PER_WINDOW).sum(axis=1) / 0.1  # bit/s
        if name == "eMBB-2":
            d = d[int(EMBB2[0] * 10): int(EMBB2[1] * 10)]  # slice exists only while active
        out[name] = d.astype(np.float64)
    return out


def dataset(split, typ):
    seqs = []
    for sd in SEEDS[split]:
        s = series_for(sd)
        for nm in TYPES[typ]:
            seqs.append(s[nm])
    return seqs


def targets(d):
    y = np.full(len(d), np.nan)
    for t in range(len(d) - H_AHEAD):
        y[t] = d[t + 1: t + 1 + H_AHEAD].max()
    return y


def metric(typ, yhat, y):
    m = ~np.isnan(y)
    yh, yy = yhat[m] / 1e6, y[m] / 1e6
    kind, tau = METRIC[typ]
    under = float(np.mean(yh < yy))
    over = float(np.mean(np.maximum(yh - yy, 0)))
    rmse = float(np.sqrt(np.mean((yh - yy) ** 2)))
    if kind == "rmse":
        score = rmse
    else:
        e = yy - yh
        score = float(np.mean(np.maximum(tau * e, (tau - 1) * e)))
    return {"score": score, "rmse_mbps": rmse, "under_provision_rate": under, "mean_over_provision_mbps": over}


def run_stream(forecaster_factory, seqs):
    preds, ys = [], []
    for d in seqs:
        f = forecaster_factory()
        p = np.zeros(len(d))
        for t, x in enumerate(d):
            f.update(x)
            p[t] = f.forecast(H_AHEAD)
        preds.append(p)
        ys.append(targets(d))
    return np.concatenate(preds), np.concatenate(ys)


class Net(torch.nn.Module):
    def __init__(self, hidden=16):
        super().__init__()
        self.gru = torch.nn.GRU(1, hidden, batch_first=True)
        self.head = torch.nn.Linear(hidden, 1)

    def forward(self, x):
        h, _ = self.gru(x)
        return self.head(h).squeeze(-1)


def to_tensors(seqs, scale):
    L = max(len(d) for d in seqs)
    X = np.zeros((len(seqs), L, 1), np.float32)
    Y = np.zeros((len(seqs), L), np.float32)
    M = np.zeros((len(seqs), L), np.float32)
    for i, d in enumerate(seqs):
        y = targets(d)
        X[i, : len(d), 0] = np.log1p(d / scale)
        ok = ~np.isnan(y)
        Y[i, : len(d)][ok] = np.log1p(y[ok] / scale)
        M[i, : len(d)] = ok
    return torch.tensor(X), torch.tensor(Y), torch.tensor(M)


def train_gru(typ, loss_kind, tau, train, val, epochs=250, patience=30):
    torch.manual_seed(0)
    scale = SCALE[typ]
    Xt, Yt, Mt = to_tensors(train, scale)
    Xv, Yv, Mv = to_tensors(val, scale)
    net = Net()
    opt = torch.optim.Adam(net.parameters(), lr=0.01)

    def loss_fn(p, y, m):
        e = y - p
        l = e ** 2 if loss_kind == "mse" else torch.maximum(tau * e, (tau - 1) * e)
        return (l * m).sum() / m.sum()

    best, best_state, bad = float("inf"), None, 0
    for ep in range(epochs):
        net.train()
        opt.zero_grad()
        loss = loss_fn(net(Xt), Yt, Mt)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        opt.step()
        with torch.no_grad():
            vl = float(loss_fn(net(Xv), Yv, Mv))
        if vl < best - 1e-5:
            best, bad = vl, 0
            best_state = {k: v.clone() for k, v in net.state_dict().items()}
        else:
            bad += 1
            if bad >= patience:
                break
    net.load_state_dict(best_state)
    sd = net.state_dict()
    weights = {"W_ih": sd["gru.weight_ih_l0"].tolist(), "W_hh": sd["gru.weight_hh_l0"].tolist(),
               "b_ih": sd["gru.bias_ih_l0"].tolist(), "b_hh": sd["gru.bias_hh_l0"].tolist(),
               "W_out": sd["head.weight"][0].tolist(), "b_out": float(sd["head.bias"][0])}
    # parity check: pure-Python streaming inference == PyTorch
    d = val[0]
    with torch.no_grad():
        ref = np.expm1(net(torch.tensor(np.log1p(d / scale), dtype=torch.float32)[None, :, None])[0].numpy()) * scale
    g = GruForecaster(weights, scale)
    mine = []
    for x in d:
        g.update(x)
        mine.append(math.expm1(g.y) * scale)
    parity = float(np.max(np.abs(np.array(mine) - ref) / (np.abs(ref) + 1e3)))
    return weights, {"epochs": ep + 1, "best_val_loss": best, "parity_rel_err": parity}


def main():
    t0 = time.time()
    result = {"description": __doc__.strip().splitlines()[0], "horizon_windows": H_AHEAD, "window_ms": 100,
              "seeds": {k: [min(v), max(v)] for k, v in SEEDS.items()}, "per_type": {}}
    for typ in TYPES:
        train, val, test = dataset("train", typ), dataset("val", typ), dataset("test", typ)
        cands = {
            "persistence": (lambda: PersistenceForecaster(), {}),
            "ewma": (lambda: EwmaForecaster(alpha=0.3), {"alpha": 0.3}),
            "holt": (lambda: HoltForecaster(), {"alpha": 0.5, "beta": 0.3}),
        }
        info = {}
        for loss_kind in ("mse", "quantile"):
            tau = QUANTILE[typ]
            w, meta = train_gru(typ, loss_kind, tau, train, val)
            name = "gru_mean" if loss_kind == "mse" else f"gru_q{int(tau * 100)}"
            params = {"weights": w, "scale": SCALE[typ]}
            cands[name] = ((lambda p=params: GruForecaster(**p)), params)
            info[name] = meta
            print(f"{typ:6s} {name:10s} trained: {meta}  ({time.time() - t0:.0f}s)", flush=True)
        scores = {}
        for name, (fac, _) in cands.items():
            pv, yv = run_stream(fac, val)
            pt, yt = run_stream(fac, test)
            scores[name] = {"val": metric(typ, pv, yv), "test": metric(typ, pt, yt)}
        best = min(scores, key=lambda n: scores[n]["val"]["score"])
        kind = "gru" if best.startswith("gru") else best
        print(f"{typ:6s} selection ({METRIC[typ][0]}{'' if METRIC[typ][1] is None else ' tau=' + str(METRIC[typ][1])}):")
        for n, s in sorted(scores.items(), key=lambda kv: kv[1]["val"]["score"]):
            print(f"    {n:12s} val={s['val']['score']:.4f} test={s['test']['score']:.4f} "
                  f"test_under={s['test']['under_provision_rate']:.3f} test_rmse={s['test']['rmse_mbps']:.3f}"
                  f"{'   <- selected' if n == best else ''}")
        result["per_type"][typ] = {
            "kind": kind, "model": best, "params": cands[best][1],
            "selection_metric": {"name": METRIC[typ][0], "tau": METRIC[typ][1]},
            "candidates": {n: {"val": s["val"], "test": s["test"]} for n, s in scores.items()},
            "test_metrics": scores[best]["test"], "training": info,
        }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(result, f)
    print(f"saved {OUT} in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
