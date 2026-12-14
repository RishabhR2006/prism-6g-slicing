"""Run-time AI controller (plain Python, runs inside the ns-3 bridge every 100 ms).

mode "ai":      the trained policy (policy.json from train.py) decides every active slice's
                provisioning margin and the URLLC MCS back-off.
mode "explore": data collection. Each period, each decision is independently randomised with
                probability `explore_prob` (margin log-uniform in [MARGIN_MIN, MARGIN_MAX],
                back-off uniform over BACKOFF_LEVELS); otherwise the rule-based choice is kept
                (the orchestrator's headroom heuristic, the default back-off). The probability of
                every logged choice is recorded, so effects can be estimated without bias.

The controller never sets quotas itself: SliceOrchestrator turns its margins into quotas with
rules R1-R7 (floors, guarantees, priorities, caps, rate limit), and audits them every period.
"""
import collections
import math
import os
import random
import time

from . import features as F
from .mlp import MLP, load, sigmoid

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_POLICY = os.path.join(os.path.dirname(HERE), "models", "ai", "policy.json")


class AIController:
    def __init__(self, specs, mode="ai", policy_file=None, seed=0, forecaster_file=None,
                 explore_prob=0.5):
        if mode not in ("ai", "explore"):
            raise ValueError(f"unknown AI mode {mode!r}")
        self.mode = mode
        self.specs = dict(specs) if isinstance(specs, dict) else {s.name: s for s in specs}
        self.explore_prob = float(explore_prob)
        self.rng = random.Random(seed)
        self.hist = {}
        self.fc = {}
        self.last = None
        self.faults = 0
        self.periods = 0
        self.ms = []
        self.meta = {}
        if mode == "ai":
            from slice_forecasters import ForecasterBank, DEFAULT_MODEL_FILE
            self.bank = ForecasterBank(forecaster_file or DEFAULT_MODEL_FILE)
            spec = load(policy_file or DEFAULT_POLICY)
            if spec.get("feature_version") != F.FEATURE_VERSION:
                raise ValueError(f"policy built for features {spec.get('feature_version')}, "
                                 f"this code computes {F.FEATURE_VERSION}")
            self.policy = MLP(spec["policy"])
            self.levels = list(spec["backoff_levels"])
            self.allowed = set(spec["backoff_allowed"])
            self.mmin, self.mmax = spec["margin_range"]
            self.meta = spec.get("meta", {})
            self.policy_file = os.path.abspath(policy_file or DEFAULT_POLICY)

    # ------------------------------------------------------------------ helpers
    def _observe(self, active, kpis):
        for name in active:
            k = kpis.get(name)
            if k is None:
                continue
            h = self.hist.get(name)
            if h is None:
                h = self.hist[name] = collections.deque(maxlen=F.N_LAGS)
                if self.mode == "ai":
                    self.fc[name] = self.bank.make(self.specs[name].slice_type)
            h.append(k)
            if self.mode == "ai":
                self.fc[name].update(F._f(k.get("demand_bps")))

    def _policy(self, name, kpis, active):
        spec = self.specs[name]
        others = sum(F._f(kpis.get(n, {}).get("sym_share")) for n in active if n != name)
        x = F.slice_state(spec.slice_type, spec.profile.dLThptPerSlice_guaranteed_mbps,
                          list(self.hist[name]), self.fc[name].forecast(h=3), others, len(active))
        out = self.policy(x)
        if not all(math.isfinite(v) for v in out):
            raise FloatingPointError("non-finite policy output")
        margin = self.mmin + (self.mmax - self.mmin) * sigmoid(out[0])
        best = None
        if spec.slice_type == "URLLC":
            cand = [(out[1 + i], b) for i, b in enumerate(self.levels) if b in self.allowed]
            best = max(cand)[1]
        return margin, best

    # ------------------------------------------------------------------ main entry
    def decide(self, t, kpis, active):
        """kpis: the online KPI message of the period that just closed; active: names of the
        orchestrator's active slices. Returns margins per slice (None = keep the rule-based
        margin) and the URLLC MCS back-off for the next period (None = simulator default)."""
        t0 = time.perf_counter()
        active = sorted(n for n in active if n in kpis)
        self._observe(active, kpis)
        margins, backoff, explored, prop = {}, None, {}, 1.0
        has_urllc = any(self.specs[n].slice_type == "URLLC" for n in active)
        if self.mode == "explore":
            for n in active:
                if self.rng.random() < self.explore_prob:
                    margins[n] = math.exp(self.rng.uniform(math.log(F.MARGIN_MIN), math.log(F.MARGIN_MAX)))
                    explored[n] = True
                else:
                    margins[n] = None
            if has_urllc:
                if self.rng.random() < self.explore_prob:
                    backoff = self.rng.choice(F.BACKOFF_LEVELS)
                    explored["backoff"] = True
                else:
                    backoff = F.DEFAULT_BACKOFF
                p = self.explore_prob / len(F.BACKOFF_LEVELS)
                prop = p + (1 - self.explore_prob if backoff == F.DEFAULT_BACKOFF else 0.0)
        else:
            try:
                for n in active:
                    m, b = self._policy(n, kpis, active)
                    margins[n] = m
                    if b is not None:
                        backoff = b
            except (FloatingPointError, ValueError, OverflowError) as e:
                # fail safe, and count it: the rule-based margins and the default back-off
                self.faults += 1
                margins, backoff = {n: None for n in active}, None
                explored["fault"] = str(e)
        self.periods += 1
        self.last = {"t": t, "mode": self.mode, "margins": margins, "urllc_mcs_backoff": backoff,
                     "backoff_propensity": prop if has_urllc and self.mode == "explore" else None,
                     "explored": explored}
        self.ms.append((time.perf_counter() - t0) * 1e3)
        return self.last

    def control_suffix(self):
        """Text appended to the control line (parsed by prism-slice-5g.cc ApplyControlLine)."""
        b = (self.last or {}).get("urllc_mcs_backoff")
        if b is None:
            return ""
        b = int(b)
        if not 0 <= b <= 20:
            raise ValueError(f"URLLC MCS back-off {b} outside 0..20")
        return f" PARAM urllcMcsBackoff={b}"

    def describe(self):
        s = sorted(self.ms)
        d = {"mode": self.mode, "periods": self.periods, "faults": self.faults,
             "decide_ms_mean": sum(s) / len(s) if s else 0.0,
             "decide_ms_p99": s[int(0.99 * (len(s) - 1))] if s else 0.0,
             "feature_version": F.FEATURE_VERSION}
        if self.mode == "ai":
            d.update({"policy_file": os.path.basename(self.policy_file), "backoff_allowed": sorted(self.allowed),
                      "margin_range": [self.mmin, self.mmax], "model": self.meta})
        else:
            d.update({"explore_prob": self.explore_prob, "backoff_levels": list(F.BACKOFF_LEVELS),
                      "margin_range": [F.MARGIN_MIN, F.MARGIN_MAX]})
        return d
