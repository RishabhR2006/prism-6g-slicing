"""
slice_forecasters.py — per-slice-type demand predictors used by the orchestrator (pure Python).

Every forecaster has update(x) (x = demand in bit/s measured over the last 100 ms control period)
and forecast() -> expected peak demand (bit/s) over the next 3 control periods (300 ms).

Model per slice type is chosen on held-out traffic by train_forecasters.py and stored in
models/slice_forecasters.json:
  URLLC — conservative (high-quantile) forecast: under-provisioning a delay-critical slice is costly
  eMBB  — mean forecast of video / flash-crowd demand
  MIoT  — conservative forecast of bursty device reports (reconnection storms)
Candidates (v1.1): persistence, EWMA, Holt, GRU, LSTM and a one-layer Transformer, each neural
model trained for the mean (MSE) and for a high quantile (pinball loss).
Inference is plain Python so the ns-3 bridge needs no numpy/torch.
"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_MODEL_FILE = os.path.join(HERE, "models", "slice_forecasters.json")


class PersistenceForecaster:
    kind = "persistence"

    def __init__(self, **_):
        self.last = 0.0

    def update(self, x):
        self.last = x

    def forecast(self, h=3):
        return self.last


class EwmaForecaster:
    kind = "ewma"

    def __init__(self, alpha=0.3, **_):
        self.a, self.v = alpha, None

    def update(self, x):
        self.v = x if self.v is None else self.a * x + (1 - self.a) * self.v

    def forecast(self, h=3):
        return 0.0 if self.v is None else self.v


class HoltForecaster:
    """Double exponential smoothing (level + trend)."""
    kind = "holt"

    def __init__(self, alpha=0.5, beta=0.3, **_):
        self.a, self.b, self.level, self.trend = alpha, beta, None, 0.0

    def update(self, x):
        if self.level is None:
            self.level = x
            return
        prev = self.level
        self.level = self.a * x + (1 - self.a) * (self.level + self.trend)
        self.trend = self.b * (self.level - prev) + (1 - self.b) * self.trend

    def forecast(self, h=3):
        return 0.0 if self.level is None else max(0.0, self.level + h * self.trend)


def _sigmoid(v):
    if v >= 0:
        return 1.0 / (1.0 + math.exp(-v))
    e = math.exp(v)
    return e / (1.0 + e)


class GruForecaster:
    """Single-layer GRU (PyTorch gate order r, z, n) + linear head, run one step per control period.
    Input and output are log1p(demand / scale); the hidden state starts at zero when the slice is
    activated, exactly as in training."""
    kind = "gru"

    def __init__(self, weights, scale, **_):
        self.H = len(weights["b_hh"]) // 3
        self.W_ih = weights["W_ih"]      # 3H x 1
        self.W_hh = weights["W_hh"]      # 3H x H
        self.b_ih = weights["b_ih"]
        self.b_hh = weights["b_hh"]
        self.W_out = weights["W_out"]    # H
        self.b_out = weights["b_out"]
        self.scale = scale
        self.h = [0.0] * self.H
        self.y = 0.0

    def update(self, x):
        H, h = self.H, self.h
        u = math.log1p(max(0.0, x) / self.scale)
        hh = [sum(self.W_hh[i][j] * h[j] for j in range(H)) + self.b_hh[i] for i in range(3 * H)]
        ih = [self.W_ih[i][0] * u + self.b_ih[i] for i in range(3 * H)]
        new = [0.0] * H
        for k in range(H):
            r = _sigmoid(ih[k] + hh[k])
            z = _sigmoid(ih[H + k] + hh[H + k])
            n = math.tanh(ih[2 * H + k] + r * hh[2 * H + k])
            new[k] = (1.0 - z) * n + z * h[k]
        self.h = new
        self.y = sum(w * v for w, v in zip(self.W_out, new)) + self.b_out

    def forecast(self, h=3):
        return max(0.0, math.expm1(max(-20.0, min(20.0, self.y))) * self.scale)


class LstmForecaster:
    """Single-layer LSTM (PyTorch gate order i, f, g, o) + linear head, one step per control period.
    Same input/output convention as GruForecaster: log1p(demand / scale), state zero at activation."""
    kind = "lstm"

    def __init__(self, weights, scale, **_):
        self.H = len(weights["b_hh"]) // 4
        self.W_ih = weights["W_ih"]      # 4H x 1
        self.W_hh = weights["W_hh"]      # 4H x H
        self.b_ih = weights["b_ih"]
        self.b_hh = weights["b_hh"]
        self.W_out = weights["W_out"]    # H
        self.b_out = weights["b_out"]
        self.scale = scale
        self.h = [0.0] * self.H
        self.c = [0.0] * self.H
        self.y = 0.0

    def update(self, x):
        H, h = self.H, self.h
        u = math.log1p(max(0.0, x) / self.scale)
        g = [self.W_ih[i][0] * u + self.b_ih[i] + self.b_hh[i] + sum(self.W_hh[i][j] * h[j] for j in range(H))
             for i in range(4 * H)]
        new_h, new_c = [0.0] * H, [0.0] * H
        for k in range(H):
            i_g = _sigmoid(g[k])
            f_g = _sigmoid(g[H + k])
            c_g = math.tanh(g[2 * H + k])
            o_g = _sigmoid(g[3 * H + k])
            new_c[k] = f_g * self.c[k] + i_g * c_g
            new_h[k] = o_g * math.tanh(new_c[k])
        self.h, self.c = new_h, new_c
        self.y = sum(w * v for w, v in zip(self.W_out, new_h)) + self.b_out

    def forecast(self, h=3):
        return max(0.0, math.expm1(max(-20.0, min(20.0, self.y))) * self.scale)


def _matvec(W, v, b=None):
    out = [sum(wi * vi for wi, vi in zip(row, v)) for row in W]
    return out if b is None else [o + bi for o, bi in zip(out, b)]


def _layernorm(v, g, b, eps=1e-5):
    m = sum(v) / len(v)
    var = sum((x - m) ** 2 for x in v) / len(v)
    s = 1.0 / math.sqrt(var + eps)
    return [(x - m) * s * gi + bi for x, gi, bi in zip(v, g, b)]


class TransformerForecaster:
    """One-layer causal Transformer encoder (pre-LayerNorm, multi-head self-attention + feed-forward)
    over the last `window` control periods, with ALiBi recency bias instead of position embeddings
    so keys/values can be cached: each control period costs one token's worth of work.
    Input per period: [log1p(demand/scale), change since the previous period]; output: the forecast
    in log1p(demand/scale), read from the newest token. Matches train_forecasters.TransformerNet."""
    kind = "transformer"

    def __init__(self, weights, scale, **_):
        self.w = weights
        self.scale = scale
        self.d = len(weights["b_e"])
        self.nh = len(weights["slopes"])
        self.dh = self.d // self.nh
        self.window = int(weights["window"])
        self.keys, self.vals = [], []   # cached per-token keys/values, newest last
        self.prev_u = None
        self.y = 0.0

    def update(self, x):
        w, d, nh, dh = self.w, self.d, self.nh, self.dh
        u = math.log1p(max(0.0, x) / self.scale)
        du = 0.0 if self.prev_u is None else u - self.prev_u
        self.prev_u = u
        e = _matvec(w["W_e"], [u, du], w["b_e"])
        hn = _layernorm(e, w["ln1_g"], w["ln1_b"])
        qkv = _matvec(w["W_qkv"], hn, w["b_qkv"])
        q, k, v = qkv[:d], qkv[d:2 * d], qkv[2 * d:]
        self.keys.append(k)
        self.vals.append(v)
        if len(self.keys) > self.window:
            self.keys.pop(0)
            self.vals.pop(0)
        n = len(self.keys)
        att = []
        inv = 1.0 / math.sqrt(dh)
        for hd in range(nh):
            sl = slice(hd * dh, (hd + 1) * dh)
            qh = q[sl]
            sc = [sum(a * b for a, b in zip(qh, self.keys[j][sl])) * inv - w["slopes"][hd] * (n - 1 - j)
                  for j in range(n)]
            m = max(sc)
            ex = [math.exp(s - m) for s in sc]
            z = sum(ex)
            att.extend(sum(ex[j] / z * self.vals[j][hd * dh + c] for j in range(n)) for c in range(dh))
        r = [a + b for a, b in zip(e, _matvec(w["W_o"], att, w["b_o"]))]
        f = [max(0.0, t) for t in _matvec(w["W_1"], _layernorm(r, w["ln2_g"], w["ln2_b"]), w["b_1"])]
        z2 = [a + b for a, b in zip(r, _matvec(w["W_2"], f, w["b_2"]))]
        zf = _layernorm(z2, w["lnf_g"], w["lnf_b"])
        self.y = sum(a * b for a, b in zip(w["W_out"], zf)) + w["b_out"]

    def forecast(self, h=3):
        return max(0.0, math.expm1(max(-20.0, min(20.0, self.y))) * self.scale)


KINDS = {c.kind: c for c in (PersistenceForecaster, EwmaForecaster, HoltForecaster, GruForecaster,
                             LstmForecaster, TransformerForecaster)}


class ForecasterBank:
    """Creates the trained forecaster for a slice type from models/slice_forecasters.json."""

    def __init__(self, path=DEFAULT_MODEL_FILE):
        with open(path) as f:
            self.spec = json.load(f)

    def make(self, slice_type):
        s = self.spec["per_type"][slice_type]
        return KINDS[s["kind"]](**s.get("params", {}))

    def describe(self, slice_type):
        s = self.spec["per_type"][slice_type]
        return {"kind": s["kind"], "selection_metric": s.get("selection_metric"),
                "test_metrics": s.get("test_metrics")}
