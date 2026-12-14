"""Plain-Python inference for small MLPs exported by train.py (no numpy needed)."""
import json
import math


def _act(name, v):
    if name == "relu":
        return [x if x > 0.0 else 0.0 for x in v]
    if name == "tanh":
        return [math.tanh(x) for x in v]
    if name == "linear":
        return v
    raise ValueError(f"unknown activation {name}")


class MLP:
    """layers: [{"w": [[out x in]], "b": [out], "act": "relu"|"tanh"|"linear"}, ...]
    Inputs are standardised with mean/std from training."""

    def __init__(self, spec):
        self.mean = spec["in_mean"]
        self.std = spec["in_std"]
        self.layers = spec["layers"]

    def __call__(self, x):
        if len(x) != len(self.mean):
            raise ValueError(f"MLP expects {len(self.mean)} inputs, got {len(x)}")
        v = [(xi - m) / s for xi, m, s in zip(x, self.mean, self.std)]
        for L in self.layers:
            v = _act(L["act"], [sum(wi * vi for wi, vi in zip(row, v)) + b for row, b in zip(L["w"], L["b"])])
        return v


def load(path):
    with open(path) as f:
        return json.load(f)


def sigmoid(x):
    return 1.0 / (1.0 + math.exp(-x)) if x >= 0 else math.exp(x) / (1.0 + math.exp(x))
