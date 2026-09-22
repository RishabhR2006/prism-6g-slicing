"""
anomaly_study_v2.py — tunes and scores the in-loop anomaly monitor on REAL ns-3 KPIs (std. library).

Replays the per-window KPIs of the v1 ns-3 campaign (orch runs, 3 seeds x 2 scenarios) through
AnomalyMonitor exactly as the control loop feeds it (active slices only, every 100 ms).
Known events of the scenario (ground truth):
  eMBB-1 flash crowd 40-80 s, MIoT-1 reconnection storm 60-63 s, URLLC-1 alarm burst 90-92 s.
A demand alarm is correct if it names the slice of an event and falls within [start - 0.5 s,
end + 3 s]; every other demand alarm is a false alarm. Thresholds are chosen on seeds 1-2 (best F1)
and reported on seed 3, which the choice never saw.

    python anomaly_study_v2.py <v1 runs dir>
"""
import itertools
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from anomaly_monitor import PARAMS, AnomalyMonitor  # noqa: E402

EVENTS = [("eMBB-1", 40.0, 80.0), ("MIoT-1", 60.0, 63.0), ("URLLC-1", 90.0, 92.0)]
NAMES = ("URLLC-1", "eMBB-1", "MIoT-1", "eMBB-2")


def kpi_stream(path):
    for line in open(path):
        if not line.strip():
            continue
        w = json.loads(line)
        k = {}
        for n in NAMES:
            x = w[n]
            if x["active"]:
                k[n] = {"demand_bps": x["offered_mbps"] * 1e6, "delay_ok_frac": x["within_pdb"],
                        "loss_rate": x["loss"], "tput_ok": x["tput_ok"]}
        yield w["t_s"], k


def score(alarms):
    dem = [a for a in alarms if a["kind"] in ("demand_surge", "demand_drop")]
    tp = [a for a in dem if any(a["slice"] == s and t0 - 0.5 <= a["t_s"] <= t1 + 3.0 for s, t0, t1 in EVENTS)]
    detected, delay = 0, []
    for s, t0, t1 in EVENTS:
        hits = [a["t_s"] for a in tp if a["slice"] == s and a["t_s"] >= t0 - 0.5]
        if hits:
            detected += 1
            delay.append(min(hits) - t0)
    return {"alarms": len(dem), "true": len(tp), "false": len(dem) - len(tp), "events": len(EVENTS),
            "detected": detected, "delay_s": delay,
            "service_drop": sum(a["kind"] == "service_drop" for a in alarms)}


def evaluate(runs, seeds, params):
    tot = {"alarms": 0, "true": 0, "false": 0, "events": 0, "detected": 0, "delay_s": [], "service_drop": 0}
    for sc in ("in_contract", "stress"):
        for sd in seeds:
            m = AnomalyMonitor(**params)
            for t, k in kpi_stream(os.path.join(runs, sc, "orch", f"seed{sd}", "windows.jsonl")):
                m.update(t, k)
            s = score(m.alarms)
            for key in tot:
                tot[key] = tot[key] + s[key]
    prec = tot["true"] / tot["alarms"] if tot["alarms"] else 0.0
    rec = tot["detected"] / tot["events"]
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return dict(tot, precision=prec, recall=rec, f1=f1,
                mean_delay_s=sum(tot["delay_s"]) / len(tot["delay_s"]) if tot["delay_s"] else None)


def main():
    runs = sys.argv[1]
    grid = [dict(PARAMS, z=z, min_ratio=r, confirm=c, shift_ratio=sr, shift_confirm=sc)
            for z, r, c, sr, sc in itertools.product((4.0, 6.0), (1.25, 1.35), (1, 2), (1.3, 1.5, 1.8), (5, 10))]
    res = []
    for p in grid:
        tr = evaluate(runs, (1, 2), p)
        res.append((tr["f1"], -tr["false"], p, tr))
    res.sort(key=lambda x: (x[0], x[1]), reverse=True)
    best = res[0][2]
    tr = res[0][3]
    te = evaluate(runs, (3,), best)
    cur = evaluate(runs, (3,), PARAMS)
    show = lambda r: (f"events detected {r['detected']}/{r['events']}  precision {r['precision']*100:.0f}%  "  # noqa: E731
                      f"recall {r['recall']*100:.0f}%  false alarms {r['false']}  mean delay "
                      f"{r['mean_delay_s'] if r['mean_delay_s'] is None else round(r['mean_delay_s'], 2)} s  "
                      f"service-drop alarms {r['service_drop']}")
    print("chosen on seeds 1-2:", {k: best[k] for k in ("z", "min_ratio", "confirm", "shift_ratio", "shift_confirm")})
    print("  seeds 1-2 (tuning):", show(tr))
    print("  seed 3  (held out):", show(te))
    print("current defaults on seed 3:", show(cur))
    json.dump({"chosen": best, "tuning_seeds_1_2": tr, "held_out_seed_3": te},
              open(os.path.join(HERE, "models", "anomaly_study_v2.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
