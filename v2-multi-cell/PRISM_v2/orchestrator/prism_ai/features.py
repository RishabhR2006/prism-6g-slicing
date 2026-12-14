"""Feature definition shared by training and run time (plain Python).

One feature vector per active slice per control period, built only from what the orchestrator
sees online: the per-100 ms KPI message from ns-3 (see slice-registry.cc CloseWindow) and the
slice catalogue. Training data from older runs (windows.jsonl) is mapped to the same KPI fields by
kpi_from_window(); the bridge logs the online messages themselves (kpi_log.jsonl), so later
training uses exactly what the controller sees.
"""
import math

FEATURE_VERSION = "fs1"
TYPES = ("URLLC", "eMBB", "MIoT")
N_LAGS = 3
BACKOFF_LEVELS = (2, 4, 6, 8, 10)     # URLLC MCS back-off choices (ns-3 default 4)
DEFAULT_BACKOFF = 4
MARGIN_MIN, MARGIN_MAX = 1.0, 6.0     # provisioning margin on demand (rule heuristic: 1.15-6.0)
SLOTS_PER_S = 4000.0                  # ns-3 carrier: 0.25 ms slots
SYM_PER_SLOT = 12.0                   # data symbols per slot (orchestrator "PRB")


def _f(x, default=0.0):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return default
    return x if math.isfinite(x) else default


def nines(frac):
    """0.9 -> 1, 0.99 -> 2, ... capped at 6: how many nines a success fraction has."""
    return min(6.0, -math.log10(max(1.0 - _f(frac, 1.0), 1e-6)))


def kpi_from_window(rec, last_bps=0.0, mcs_backoff=None):
    """windows.jsonl slice record -> the online KPI fields of the same window."""
    bps = _f(rec.get("bits_per_sym")) or last_bps
    k = {"demand_bps": _f(rec.get("offered_mbps")) * 1e6,
         "served_bps": _f(rec.get("served_mbps")) * 1e6,
         "bits_per_prb": bps,
         "sym_share": _f(rec.get("sym_share")),
         "retx_sym_share": _f(rec.get("retx_sym_share")),
         "unserved_ue_slots_per_slot": _f(rec.get("unserved_ue_slots_per_slot")),
         "delay_ok_frac": _f(rec.get("within_pdb"), 1.0),
         "tput_ok": bool(rec.get("tput_ok", True)),
         "in_contract": bool(rec.get("in_contract", True)),
         "loss_rate": 0.0}
    b = rec.get("mcs_backoff", mcs_backoff)
    if b is not None:
        k["mcs_backoff"] = int(b)
    return k


def slice_state(slice_type, gbr_mbps, hist, forecast_bps, others_sym, n_active):
    """hist: this slice's online KPI dicts, oldest first, newest = the period just closed."""
    f = [1.0 if slice_type == t else 0.0 for t in TYPES]
    for lag in range(N_LAGS):
        k = hist[max(0, len(hist) - 1 - lag)]
        d = _f(k.get("demand_bps"))
        f += [math.log1p(d / 1e6) / 4.0,
              min(2.0, _f(k.get("served_bps")) / d) if d > 1e3 else 1.0,
              _f(k.get("sym_share")),
              min(5.0, 100.0 * _f(k.get("retx_sym_share"))) / 5.0,
              min(5.0, 100.0 * _f(k.get("unserved_ue_slots_per_slot"))) / 5.0,
              _f(k.get("bits_per_prb")) / 8000.0,
              nines(k.get("delay_ok_frac", 1.0)) / 6.0]
    k = hist[-1]
    d = _f(k.get("demand_bps"))
    gbr = max(gbr_mbps * 1e6, 1e3)
    f += [1.0 if k.get("in_contract", True) else 0.0,
          1.0 if k.get("tput_ok", True) else 0.0,
          min(5.0, d / gbr) / 5.0,
          nines(1.0 - _f(k.get("loss_rate"))) / 6.0,
          _f(k.get("mcs_backoff", DEFAULT_BACKOFF if slice_type == "URLLC" else 0)) / 10.0,
          min(1.0, _f(others_sym)),
          n_active / 5.0,
          max(-2.0, min(2.0, math.log((max(forecast_bps, 1e3)) / max(d, 1e3)))) / 2.0]
    return f


STATE_DIM = len(TYPES) + 7 * N_LAGS + 8


def action_features(slice_type, quota_sym, bits_per_prb, demand_bps, backoff):
    """The action as it reaches the RAN in the next period: the quota (data symbols per slot),
    the capacity it buys relative to demand, and the URLLC MCS back-off."""
    cap_bps = quota_sym * max(bits_per_prb, 1.0) * SLOTS_PER_S
    ratio = cap_bps / max(demand_bps, 1e3)
    return [quota_sym / SYM_PER_SLOT,
            math.log(max(0.05, min(50.0, ratio))) / 4.0,
            (backoff if slice_type == "URLLC" else 0) / 10.0]


ACTION_DIM = 3
