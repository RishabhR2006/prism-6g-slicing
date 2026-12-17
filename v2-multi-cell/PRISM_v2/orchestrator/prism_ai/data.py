"""Training examples from recorded ns-3 runs (plain Python).

One example per (run, control period, active slice): the state the orchestrator saw when the
period closed, the action that reached the RAN in the next period (quota and URLLC back-off, as
recorded in windows.jsonl), and what happened in that next period (SLA violation as in
compare_seeds.violation_rate, symbol share, served/offered).

Two sources:
- v2.2 runs with kpi_log.jsonl (the bridge logs every online KPI message): exact online features,
  plus the exploration log (which choices were randomised, with their probabilities).
- older runs with only windows.jsonl (v1 / v1.1): the online fields are rebuilt from the same
  window record (kpi_from_window); delay_ok_frac uses the final within-PDB share. Close, not exact.
"""
import collections
import glob
import gzip
import json
import os

from . import features as F

WARMUP_S = 1.0
SMOOTH = 0.3          # orchestrator.SMOOTH (demand EWMA)


def _read(path):
    with (gzip.open(path, "rt") if path.endswith(".gz") else open(path)) as f:
        return [json.loads(l) for l in f if l.strip()]


def violated(rec):
    return not (rec["tput_ok"] and rec["lat_ok"] and rec["rel_ok"])


def run_info(run_dir):
    p = os.path.normpath(run_dir).replace("\\", "/").split("/")
    seed = int(p[-1][4:]) if p[-1].startswith("seed") else -1
    return {"dir": run_dir, "scenario": p[-3], "config": p[-2], "seed": seed}


def discover(roots):
    """Orchestrated runs under the given folders (configs whose name contains orch, reactive,
    explore, ai or fixedbo; static/priority/shared runs have no quotas and a different scheduler
    mode, so they are not used)."""
    keep = ("orch", "reactive", "explore", "ai_", "fixedbo")
    runs = []
    for root in roots:
        for w in glob.glob(os.path.join(root, "**", "windows.jsonl"), recursive=True):
            d = os.path.dirname(w)
            info = run_info(d)
            if info["seed"] >= 0 and any(k in info["config"] for k in keep):
                runs.append(info)
    return sorted(runs, key=lambda r: (r["scenario"], r["config"], r["seed"], r["dir"]))


class _SliceTrack:
    def __init__(self, spec, bank):
        self.spec = spec
        self.hist = collections.deque(maxlen=F.N_LAGS)
        self.fc = bank.make(spec.slice_type)
        self.ewma = -1.0

    def observe(self, k):
        self.hist.append(k)
        raw = F._f(k.get("demand_bps"))
        self.fc.update(raw)
        self.ewma = raw if self.ewma < 0 else SMOOTH * raw + (1 - SMOOTH) * self.ewma
        measured = max(raw, self.ewma) if self.spec.policy.delay_critical else self.ewma
        self.forecast = self.fc.forecast(h=3)
        self.demand_est = max(measured, self.forecast)     # predictive orchestrator's demand


def _example(info, spec, tr, kpis, active, nxt, t, explore=None, cur=None):
    name = spec.name
    k = kpis[name]
    others = sum(F._f(kpis[m].get("sym_share")) for m in active if m != name)
    urllc = spec.slice_type == "URLLC"
    backoff = int(nxt.get("mcs_backoff", F.DEFAULT_BACKOFF)) if urllc else 0
    bps = F._f(k.get("bits_per_prb")) or 1.0
    off = F._f(nxt.get("offered_mbps"))
    ex = {"run": info["dir"], "scenario": info["scenario"], "config": info["config"], "seed": info["seed"],
          "t": t, "slice": name, "type": spec.slice_type,
          "state": F.slice_state(spec.slice_type, spec.profile.dLThptPerSlice_guaranteed_mbps,
                                 list(tr.hist), tr.forecast, others, len(active)),
          "action": F.action_features(spec.slice_type, F._f(nxt.get("quota")), bps,
                                      F._f(k.get("demand_bps")), backoff),
          "y_viol": 1 if violated(nxt) else 0,
          "viol_now": 1 if cur and cur.get("active") and violated(cur) else 0,
          "y_sym": F._f(nxt.get("sym_share")),
          "y_served": min(2.0, F._f(nxt.get("served_mbps")) / off) if off > 1e-3 else 1.0,
          "in_contract_next": bool(nxt.get("in_contract", True)),
          "quota_next": F._f(nxt.get("quota")), "quota_now": F._f(k.get("quota", 0.0)),
          "demand_bps": F._f(k.get("demand_bps")), "demand_est_bps": tr.demand_est, "bits_per_prb": bps,
          "backlog_bits": F._f(k.get("backlog_bits")), "backoff": backoff,
          "backoff_explored": None, "backoff_propensity": None}
    if explore:
        ex["backoff_explored"] = bool(explore.get("explored", {}).get("backoff"))
        ex["backoff_propensity"] = explore.get("backoff_propensity")
    return ex


def examples_from_run(info, specs, bank):
    d = info["dir"]
    W = _read(os.path.join(d, "windows.jsonl"))
    by_t = {round(w["t_s"], 1): w for w in W}
    tracks = {}
    out = []
    log_path = os.path.join(d, "kpi_log.jsonl")
    if not os.path.exists(log_path) and os.path.exists(log_path + ".gz"):
        log_path += ".gz"                      # the copy collect.sh keeps in the repository
    if os.path.exists(log_path):
        for r in _read(log_path):
            t = round(float(r["t"]), 1)
            kpis = r.get("kpis") or {}
            active = [n for n in r.get("active", []) if n in kpis and n in specs]
            for n in active:
                kpis[n].setdefault("quota", (r.get("quotas") or {}).get(n, 0.0))
                tracks.setdefault(n, _SliceTrack(specs[n], bank)).observe(kpis[n])
            nxt = by_t.get(round(t + 0.1, 1))
            if nxt is None or t <= WARMUP_S:
                continue
            for n in active:
                y = nxt.get(n)
                if y and y.get("active"):
                    out.append(_example(info, specs[n], tracks[n], kpis, active, y, t, r.get("ai"),
                                        (by_t.get(t) or {}).get(n)))
        return out
    # older runs: rebuild the online view from windows.jsonl
    last_bps = {}
    for i, w in enumerate(W):
        t = round(w["t_s"], 1)
        active = [n for n in specs if (w.get(n) or {}).get("active")]
        kpis = {}
        for n in active:
            k = F.kpi_from_window(w[n], last_bps.get(n, 0.0),
                                  F.DEFAULT_BACKOFF if specs[n].slice_type == "URLLC" else None)
            if i >= 10 and W[i - 10].get(n):
                k["loss_rate"] = F._f(W[i - 10][n].get("loss"))
            k["quota"] = F._f(w[n].get("quota"))
            last_bps[n] = k["bits_per_prb"]
            kpis[n] = k
            tracks.setdefault(n, _SliceTrack(specs[n], bank)).observe(k)
        if i + 1 >= len(W) or t <= WARMUP_S:
            continue
        nxt = W[i + 1]
        for n in active:
            y = nxt.get(n)
            if y and y.get("active"):
                out.append(_example(info, specs[n], tracks[n], kpis, active, y, t, None, w[n]))
    return out


def load_examples(roots, processes=1):
    """All examples from all orchestrated runs under `roots`."""
    from slice_profiles import catalogue
    from slice_forecasters import ForecasterBank, DEFAULT_MODEL_FILE
    runs = discover(roots)
    if processes > 1:
        import multiprocessing as mp
        with mp.Pool(processes) as pool:
            parts = pool.map(_load_one, runs)
    else:
        parts = [_load_one(r) for r in runs]
    return runs, [e for p in parts for e in p]


def _load_one(info):
    from slice_profiles import catalogue
    from slice_forecasters import ForecasterBank, DEFAULT_MODEL_FILE
    return examples_from_run(info, catalogue(), ForecasterBank(DEFAULT_MODEL_FILE))
