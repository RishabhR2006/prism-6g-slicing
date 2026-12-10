"""
train_forecasters.py — trains and selects the demand predictor for each slice type.

    python train_forecasters.py            (needs numpy + torch; writes models/slice_forecasters.json)

Data: per-slice demand per 100 ms control period from the scenario traffic generator
(ran_slice_sim.build_traffic), in-contract and stress variants, disjoint seed sets:
train 1000-1039, validation 2000-2009, test 3000-3009 (the evaluations use seeds 1-3).
Target: peak demand over the next 300 ms (what the orchestrator provisions for).
Candidates per slice type: persistence, EWMA, Holt, and three neural sequence models - GRU, LSTM and
a one-layer causal Transformer - each trained twice: for the mean (MSE) and for a quantile (pinball).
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
from slice_forecasters import (EwmaForecaster, GruForecaster, HoltForecaster, LstmForecaster,
                               PersistenceForecaster, TransformerForecaster)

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
torch.set_num_threads(4)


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
    """GRU (v1) or LSTM (v1.1) with a linear head; same size and training procedure for both."""

    def __init__(self, hidden=16, cell="gru"):
        super().__init__()
        self.cell = cell
        rnn = torch.nn.GRU if cell == "gru" else torch.nn.LSTM
        self.rnn = rnn(1, hidden, batch_first=True)
        self.head = torch.nn.Linear(hidden, 1)

    def forward(self, x):
        h, _ = self.rnn(x)
        return self.head(h).squeeze(-1)


class TransformerNet(torch.nn.Module):
    """One-layer causal Transformer encoder, pre-LayerNorm, ALiBi recency bias, attention limited to
    the last `window` control periods. Inputs per period: log1p(demand/scale) and its change since
    the previous period. Streaming twin: slice_forecasters.TransformerForecaster."""

    def __init__(self, d=16, heads=2, ff=32, window=30):
        super().__init__()
        self.d, self.nh, self.window = d, heads, window
        self.emb = torch.nn.Linear(2, d)
        self.ln1 = torch.nn.LayerNorm(d)
        self.qkv = torch.nn.Linear(d, 3 * d)
        self.o = torch.nn.Linear(d, d)
        self.ln2 = torch.nn.LayerNorm(d)
        self.ff1 = torch.nn.Linear(d, ff)
        self.ff2 = torch.nn.Linear(ff, d)
        self.lnf = torch.nn.LayerNorm(d)
        self.head = torch.nn.Linear(d, 1)
        self.log_slopes = torch.nn.Parameter(torch.log(torch.tensor([0.25, 0.03][:heads])))

    def forward(self, x):
        u = x[..., 0]
        B, L = u.shape
        du = torch.cat([torch.zeros(B, 1), u[:, 1:] - u[:, :-1]], dim=1)
        e = self.emb(torch.stack([u, du], dim=-1))
        q, k, v = self.qkv(self.ln1(e)).split(self.d, dim=-1)
        dh = self.d // self.nh
        q, k, v = (t.reshape(B, L, self.nh, dh).transpose(1, 2) for t in (q, k, v))
        sc = q @ k.transpose(-1, -2) / math.sqrt(dh)
        i = torch.arange(L)[:, None]
        j = torch.arange(L)[None, :]
        age = (i - j).float()
        sc = sc - torch.exp(self.log_slopes)[None, :, None, None] * age
        sc = sc.masked_fill((j > i) | (i - j >= self.window), float("-inf"))
        a = (torch.softmax(sc, dim=-1) @ v).transpose(1, 2).reshape(B, L, self.d)
        r = e + self.o(a)
        z = r + self.ff2(torch.relu(self.ff1(self.ln2(r))))
        return self.head(self.lnf(z)).squeeze(-1)

    def export(self):
        sd = {k: v.detach() for k, v in self.state_dict().items()}
        t = lambda n: sd[n].tolist()
        return {"W_e": t("emb.weight"), "b_e": t("emb.bias"), "ln1_g": t("ln1.weight"), "ln1_b": t("ln1.bias"),
                "W_qkv": t("qkv.weight"), "b_qkv": t("qkv.bias"), "W_o": t("o.weight"), "b_o": t("o.bias"),
                "ln2_g": t("ln2.weight"), "ln2_b": t("ln2.bias"), "W_1": t("ff1.weight"), "b_1": t("ff1.bias"),
                "W_2": t("ff2.weight"), "b_2": t("ff2.bias"), "lnf_g": t("lnf.weight"), "lnf_b": t("lnf.bias"),
                "W_out": sd["head.weight"][0].tolist(), "b_out": float(sd["head.bias"][0]),
                "slopes": torch.exp(sd["log_slopes"]).tolist(), "window": self.window}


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


def make_loss(loss_kind, tau):
    def loss_fn(p, y, m):
        e = y - p
        l = e ** 2 if loss_kind == "mse" else torch.maximum(tau * e, (tau - 1) * e)
        return (l * m).sum() / m.sum()
    return loss_fn


def parity(forecaster, net, d, scale):
    """Largest relative gap between the pure-Python streaming forecaster and the PyTorch model."""
    with torch.no_grad():
        ref = np.expm1(net(torch.tensor(np.log1p(d / scale), dtype=torch.float32)[None, :, None])[0].numpy()) * scale
    mine = []
    for x in d:
        forecaster.update(x)
        mine.append(math.expm1(forecaster.y) * scale)
    return float(np.max(np.abs(np.array(mine) - ref) / (np.abs(ref) + 1e3)))


def train_rnn(typ, loss_kind, tau, train, val, cell="gru", epochs=250, patience=30):
    torch.manual_seed(0)
    scale = SCALE[typ]
    Xt, Yt, Mt = to_tensors(train, scale)
    Xv, Yv, Mv = to_tensors(val, scale)
    net = Net(cell=cell)
    opt = torch.optim.Adam(net.parameters(), lr=0.01)
    loss_fn = make_loss(loss_kind, tau)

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
    weights = {"W_ih": sd["rnn.weight_ih_l0"].tolist(), "W_hh": sd["rnn.weight_hh_l0"].tolist(),
               "b_ih": sd["rnn.bias_ih_l0"].tolist(), "b_hh": sd["rnn.bias_hh_l0"].tolist(),
               "W_out": sd["head.weight"][0].tolist(), "b_out": float(sd["head.bias"][0])}
    # parity check: pure-Python streaming inference == PyTorch
    fc = (GruForecaster if cell == "gru" else LstmForecaster)(weights, scale)
    return weights, {"epochs": ep + 1, "best_val_loss": best, "parity_rel_err": parity(fc, net, val[0], scale),
                     "parameters": sum(p.numel() for p in net.parameters())}


def train_transformer(typ, loss_kind, tau, train, val, epochs=150, patience=20, batch=16):
    torch.manual_seed(0)
    scale = SCALE[typ]
    Xt, Yt, Mt = to_tensors(train, scale)
    Xv, Yv, Mv = to_tensors(val, scale)
    net = TransformerNet()
    opt = torch.optim.Adam(net.parameters(), lr=0.003)
    loss_fn = make_loss(loss_kind, tau)
    g = torch.Generator().manual_seed(0)
    best, best_state, bad = float("inf"), None, 0
    for ep in range(epochs):
        net.train()
        for idx in torch.randperm(len(Xt), generator=g).split(batch):
            opt.zero_grad()
            loss = loss_fn(net(Xt[idx]), Yt[idx], Mt[idx])
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
        net.eval()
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
    net.eval()
    weights = net.export()
    fc = TransformerForecaster(weights, scale)
    return weights, {"epochs": ep + 1, "best_val_loss": best, "parity_rel_err": parity(fc, net, val[0], scale),
                     "parameters": sum(p.numel() for p in net.parameters())}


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
        neural = {"gru": (GruForecaster, lambda *a: train_rnn(*a, cell="gru")),
                  "lstm": (LstmForecaster, lambda *a: train_rnn(*a, cell="lstm")),
                  "transformer": (TransformerForecaster, train_transformer)}
        for kind_n, (cls, trainer) in neural.items():
            for loss_kind in ("mse", "quantile"):
                tau = QUANTILE[typ]
                w, meta = trainer(typ, loss_kind, tau, train, val)
                name = f"{kind_n}_mean" if loss_kind == "mse" else f"{kind_n}_q{int(tau * 100)}"
                params = {"weights": w, "scale": SCALE[typ]}
                cands[name] = ((lambda p=params, c=cls: c(**p)), params)
                info[name] = meta
                print(f"{typ:6s} {name:16s} trained: {meta}  ({time.time() - t0:.0f}s)", flush=True)
        scores = {}
        for name, (fac, _) in cands.items():
            pv, yv = run_stream(fac, val)
            pt, yt = run_stream(fac, test)
            scores[name] = {"val": metric(typ, pv, yv), "test": metric(typ, pt, yt)}
        best = min(scores, key=lambda n: scores[n]["val"]["score"])
        kind = best.split("_")[0] if best.split("_")[0] in ("gru", "lstm", "transformer") else best
        print(f"{typ:6s} selection ({METRIC[typ][0]}{'' if METRIC[typ][1] is None else ' tau=' + str(METRIC[typ][1])}):")
        for n, s in sorted(scores.items(), key=lambda kv: kv[1]["val"]["score"]):
            print(f"    {n:16s} val={s['val']['score']:.4f} test={s['test']['score']:.4f} "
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
