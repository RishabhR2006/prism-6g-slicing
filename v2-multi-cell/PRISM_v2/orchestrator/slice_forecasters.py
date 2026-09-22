"""
slice_forecasters.py — per-slice-type demand predictors used by the orchestrator (pure Python).

Every forecaster has update(x) (x = demand in bit/s measured over the last 100 ms control period)
and forecast() -> expected peak demand (bit/s) over the next 3 control periods (300 ms).

Model per slice type is chosen on held-out traffic by train_forecasters.py and stored in
models/slice_forecasters.json:
  URLLC — conservative (high-quantile) forecast: under-provisioning a delay-critical slice is costly
  eMBB  — mean forecast of video / flash-crowd demand
  MIoT  — conservative forecast of bursty device reports (reconnection storms)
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


class RecentMaxForecaster:
    """Peak of the last k control periods (conservative, no parameters to fit)."""
    kind = "recent_max"

    def __init__(self, k=3, **_):
        self.k, self.hist = int(k), []

    def update(self, x):
        self.hist = (self.hist + [max(0.0, x)])[-self.k:]

    def forecast(self, h=3):
        return max(self.hist) if self.hist else 0.0


class LinearLogForecaster:
    """Linear autoregression on log1p(demand / scale) (v2). Inputs: the last p periods (oldest
    first, zero-padded at slice activation, as in training). Output: log1p(peak demand over the
    next h periods / scale) plus a fitted offset (0 = mean forecast; > 0 = conservative quantile)."""
    kind = "ar_log"

    def __init__(self, weights, bias, scale, offset=0.0, **_):
        self.w = list(weights)
        self.b = float(bias)
        self.scale = float(scale)
        self.offset = float(offset)
        self.hist = [0.0] * len(self.w)

    def update(self, x):
        self.hist = self.hist[1:] + [math.log1p(max(0.0, x) / self.scale)]

    def forecast(self, h=3):
        y = sum(w * v for w, v in zip(self.w, self.hist)) + self.b + self.offset
        return max(0.0, math.expm1(max(-20.0, min(20.0, y))) * self.scale)


KINDS = {c.kind: c for c in (PersistenceForecaster, EwmaForecaster, HoltForecaster, GruForecaster,
                             RecentMaxForecaster, LinearLogForecaster)}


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
