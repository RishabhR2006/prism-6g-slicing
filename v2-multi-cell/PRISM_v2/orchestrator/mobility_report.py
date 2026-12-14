"""
mobility_report.py - handover behaviour of the 3-cell latency runs: ns-3's Threshold handover mode
(kpi_campaign tests latency, latency-mob30, latency-mob120) against a 110 ms time-to-trigger
(FixedTtt; tests latency-ttt, latency-mob30-ttt, latency-mob120-ttt). Only the eMBB-1 UEs move.

    python3 mobility_report.py ~/prism_kpi/campaign ~/prism_kpi/campaign_ttt --out MOBILITY

Reads kpi.json (cellChanges = [t, imsi, from cell, to cell]) and meta.json of every run.
"""
import argparse
import json
import os

SPEEDS = [("static", "latency"), ("30 km/h", "latency-mob30"), ("120 km/h", "latency-mob120")]
PROFILES = ["5g-fr1", "5g-fr2", "6g-fr3"]
PINGPONG_S = 1.0  # a handover back to the previous cell within this time counts as ping-pong


def run_stats(d):
    k = json.load(open(os.path.join(d, "kpi.json")))
    m = json.load(open(os.path.join(d, "meta.json")))
    t0, t1 = k["kpiStartS"], k["kpiEndS"]
    dur = t1 - t0
    sl = {u["imsi"]: u["slice"] for u in k["ues"]}
    mov = {i for i, s in sl.items() if s == "eMBB-1"}
    sta = set(sl) - mov
    ch = [c for c in k["cellChanges"] if t0 <= c[0] <= t1]
    last, pp = {}, 0
    for t, imsi, a, b in ch:
        if imsi in last and last[imsi][1] == b and t - last[imsi][0] < PINGPONG_S:
            pp += 1
        last[imsi] = (t, a)

    def delivered(name):
        s = sum(u["sent"] for u in k["ues"] if u["slice"] == name)
        r = sum(u["delivered"] for u in k["ues"] if u["slice"] == name)
        return r / s if s else None

    return {"handover_mode": m.get("handoverMode"), "speed_kmh": m.get("ueSpeedKmh"),
            "ho_per_s_moving": sum(c[1] in mov for c in ch) / len(mov) / dur if mov else None,
            "ho_per_s_static": sum(c[1] in sta for c in ch) / len(sta) / dur if sta else None,
            "pingpong_share": pp / len(ch) if ch else 0.0, "handovers": len(ch),
            "embb1_delivered": delivered("eMBB-1"), "urllc1_delivered": delivered("URLLC-1")}


def collect(roots):
    rows = []
    for root in roots:
        for prof in PROFILES:
            for sp, test in SPEEDS:
                for suf in ("", "-ttt"):
                    base = os.path.join(root, prof, test + suf, "orch")
                    if not os.path.isdir(base):
                        continue
                    for seed in sorted(os.listdir(base)):
                        d = os.path.join(base, seed)
                        if os.path.exists(os.path.join(d, "kpi.json")):
                            rows.append(dict(profile=prof, speed=sp, seed=seed, **run_stats(d)))
    return rows


def rng(vals, f):
    vals = [v for v in vals if v is not None]
    if not vals:
        return "-"
    return f(vals[0]) if len(vals) == 1 else f"{f(min(vals))}–{f(max(vals))}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("roots", nargs="+")
    ap.add_argument("--out", default="MOBILITY")
    a = ap.parse_args()
    rows = collect(a.roots)
    modes = sorted({r["handover_mode"] for r in rows}, key=lambda m: (m != "Threshold", m))
    L = ["# Handovers in the 3-cell latency runs", "",
         "3 cells, inter-site distance 200 m, unloaded probes (32 B every 1 ms). Only the eMBB-1 UEs move "
         "(random walk); all other UEs are static. Handovers counted inside the KPI window; 'back within 1 s' "
         "is the share of handovers that return a UE to the cell it just left within 1 s (ping-pong). "
         "Ranges are over 3 radio profiles x 2 seeds.", "",
         "| handover rule | UE speed | runs | handovers/s per moving eMBB-1 UE | handovers/s per static UE | "
         "back within 1 s | eMBB-1 delivered | URLLC-1 delivered |",
         "|---|---|---|---|---|---|---|---|"]
    for mode in modes:
        for sp, _ in SPEEDS:
            r = [x for x in rows if x["handover_mode"] == mode and x["speed"] == sp]
            if not r:
                continue
            g = lambda key: [x[key] for x in r]  # noqa: E731
            label = "FixedTtt (110 ms time-to-trigger)" if mode == "FixedTtt" else mode
            L.append(f"| {label} | {sp} | {len(r)} | {rng(g('ho_per_s_moving'), lambda v: f'{v:.1f}')} | "
                     f"{rng(g('ho_per_s_static'), lambda v: f'{v:.1f}')} | "
                     f"{rng(g('pingpong_share'), lambda v: f'{100 * v:.0f} %')} | "
                     f"{rng(g('embb1_delivered'), lambda v: f'{100 * v:.2f} %')} | "
                     f"{rng(g('urllc1_delivered'), lambda v: f'{100 * v:.2f} %')} |")
    # paired: the same UEs (same profile and seed) moving vs static
    idx = {(r["handover_mode"], r["profile"], r["seed"], r["speed"]): r for r in rows}
    L += ["", "Paired by radio profile and seed: handovers/s of the eMBB-1 UEs when moving minus the same UEs "
          "when static (positive = movement causes handovers).", "",
          "| handover rule | UE speed | pairs | difference (handovers/s) | pairs with more handovers when moving |",
          "|---|---|---|---|---|"]
    for mode in modes:
        for sp, _ in SPEEDS[1:]:
            diffs = [r["ho_per_s_moving"] - idx[(m, p, s, "static")]["ho_per_s_moving"]
                     for (m, p, s, v), r in idx.items()
                     if m == mode and v == sp and (m, p, s, "static") in idx]
            if diffs:
                label = "FixedTtt (110 ms time-to-trigger)" if mode == "FixedTtt" else mode
                L.append(f"| {label} | {sp} | {len(diffs)} | {rng(diffs, lambda v: f'{v:+.1f}')} | "
                         f"{sum(d > 0 for d in diffs)} of {len(diffs)} |")
    with open(a.out + ".md", "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    with open(a.out + ".json", "w") as f:
        json.dump(rows, f, indent=1)
    print("\n".join(L))


if __name__ == "__main__":
    main()
