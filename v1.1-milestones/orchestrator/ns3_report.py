"""
ns3_report.py — tables and figures for the ns-3 slicing comparison produced by ns3_run_all.py.

    python ns3_report.py <results dir>        (Windows venv or any Python with numpy + matplotlib)
Writes <results dir>/ns3_evaluation.json, ns3_compliance.png, ns3_urllc_latency.png, ns3_timeline.png
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

NAMES = ["URLLC-1", "eMBB-1", "MIoT-1", "eMBB-2"]
POLICIES = ["shared", "static", "priority", "orch_reactive", "orch"]
LABELS = {"shared": "No slicing\n(ns-3 RR)", "static": "Fixed split", "priority": "Priority only",
          "orch_reactive": "Orchestrator\nreactive (old)", "orch": "Orchestrator\n+ trained predictors"}
KPI_WEIGHTS = {"URLLC-1": {"latency": 0.5, "reliability": 0.4, "throughput": 0.1},
               "eMBB-1": {"throughput": 0.6, "latency": 0.3, "reliability": 0.1},
               "MIoT-1": {"reliability": 0.6, "latency": 0.2, "throughput": 0.2},
               "eMBB-2": {"throughput": 0.6, "latency": 0.3, "reliability": 0.1}}
WARMUP_S = 1.0


def load_run(d):
    with open(os.path.join(d, "windows.jsonl")) as f:
        windows = [json.loads(l) for l in f if l.strip()]
    windows = [w for w in windows if w["t_s"] > WARMUP_S]
    with open(os.path.join(d, "totals.json")) as f:
        totals = json.load(f)
    orch = None
    p = os.path.join(d, "orchestrator.json")
    if os.path.exists(p):
        with open(p) as f:
            orch = json.load(f)
    return windows, totals, orch


def efficiency(windows):
    """Whole-system view: SLA violation rate over all active slice-windows, radio resource use and
    delivered Mbps per % of data symbols."""
    act = [(w, nm) for w in windows for nm in NAMES if w[nm]["active"]]
    viol = sum(not (w[nm]["tput_ok"] and w[nm]["lat_ok"] and w[nm]["rel_ok"]) for w, nm in act)
    viol_ex_urllc = [(w, nm) for w, nm in act if nm != "URLLC-1"]
    v2 = sum(not (w[nm]["tput_ok"] and w[nm]["lat_ok"] and w[nm]["rel_ok"]) for w, nm in viol_ex_urllc)
    use = [sum(w[nm]["sym_share"] for nm in NAMES) for w in windows]
    served = [sum(w[nm]["served_mbps"] for nm in NAMES) for w in windows]
    mean_use = float(np.mean(use)) if use else 0.0
    return {"sla_violation_rate_pct": 100.0 * viol / max(1, len(act)),
            "sla_violation_rate_excl_urllc_pct": 100.0 * v2 / max(1, len(viol_ex_urllc)),
            "mean_symbol_utilisation_pct": 100.0 * mean_use,
            "mean_delivered_mbps": float(np.mean(served)) if served else 0.0,
            "mbps_per_pct_symbols": (float(np.mean(served)) / (100.0 * mean_use)) if mean_use > 0 else 0.0}


def sixg_eval(nm, windows, totals, meta):
    """Per-slice comparison with the contract jitter and the 6G-oriented targets (slice_profiles)."""
    from slice_profiles import catalogue
    spec = catalogue()[nm]
    t, g = totals[nm], spec.sixg
    hist = t.get("delay_hist_quarter_ms_first_400") or []
    sent = t.get("packets_delivered", 0) + t.get("packets_lost", 0)
    within_6g = (sum(hist[: int(g.latency_ms / 0.25)]) / sent) if (hist and sent) else float("nan")
    jit = t.get("jitter_p99_p50_ms", t.get("p99_ms", 0.0) - t.get("p50_ms", 0.0))
    out = {
        "contract_jitter_ms": spec.profile.jitter_ms, "jitter_ms": jit,
        "contract_jitter_met": jit <= spec.profile.jitter_ms,
        "sixg_latency_ms": g.latency_ms, "sixg_reliability": g.reliability,
        "frac_within_sixg_latency_incl_drops": within_6g,
        "sixg_latency_reliability_met": within_6g >= g.reliability,
        "sixg_jitter_ms": g.jitter_ms, "sixg_jitter_met": jit <= g.jitter_ms,
    }
    act = [w[nm] for w in windows if w[nm]["active"]]
    if nm.startswith("eMBB") and act:
        users = 22 if nm == "eMBB-1" else 4  # peak users in the scenario
        rate = float(np.mean([x["served_mbps"] for x in act]))
        out.update({"sixg_user_rate_mbps": g.user_rate_mbps, "slice_mean_served_mbps": rate})
    if nm == "MIoT-1":
        radius_km = float(meta.get("cellRadiusM", 120.0)) / 1000.0
        density = spec.profile.maxNumberofUEs / (math.pi * radius_km ** 2)
        share = float(np.mean([x["sym_share"] for x in act])) if act else 0.0
        duty = share * (12.0 / 14.0) / spec.profile.maxNumberofUEs  # data transmission only
        out.update({"connection_density_per_km2": density, "sixg_connection_density_per_km2": g.connection_density_per_km2,
                    "sixg_density_met": density >= g.connection_density_per_km2,
                    "device_data_duty_cycle": duty, "sixg_max_device_duty_cycle": g.max_device_duty_cycle,
                    "sixg_duty_met": duty <= g.max_device_duty_cycle,
                    "duty_cycle_note": "data transmission airtime only; control-channel monitoring not modelled"})
    return out


def summarise(windows, totals):
    res = {}
    for nm in NAMES:
        ws = [w[nm] for w in windows if w[nm]["active"]]
        if not ws:
            continue
        wt = KPI_WEIGHTS[nm]
        ok = [x["tput_ok"] and x["lat_ok"] and x["rel_ok"] for x in ws]
        score = [wt["throughput"] * x["tput_ok"] + wt["latency"] * x["lat_ok"] + wt["reliability"] * x["rel_ok"]
                 for x in ws]
        res[nm] = {
            "sla_compliant_windows_pct": 100 * float(np.mean(ok)),
            "kpi_weighted_score_pct": 100 * float(np.mean(score)),
            "throughput_guarantee_met_pct": 100 * float(np.mean([x["tput_ok"] for x in ws])),
            "latency_met_pct": 100 * float(np.mean([x["lat_ok"] for x in ws])),
            "loss_met_pct": 100 * float(np.mean([x["rel_ok"] for x in ws])),
            "mean_served_mbps": float(np.mean([x["served_mbps"] for x in ws])),
            **{k: float(v) for k, v in totals[nm].items() if isinstance(v, (int, float))},
        }
        hist = totals[nm].get("delay_hist_quarter_ms_first_400")
        sent = totals[nm].get("packets_delivered", 0) + totals[nm].get("packets_lost", 0)
        if hist and sent:
            # 0.25 ms bins; bin b holds delays in [b/4, (b+1)/4) ms
            res[nm]["frac_within_5ms_incl_drops"] = float(sum(hist[:20]) / sent)
            res[nm]["frac_within_10ms_incl_drops"] = float(sum(hist[:40]) / sent)
        if "jitter_p99_p50_ms" not in res[nm]:
            res[nm]["jitter_p99_p50_ms"] = res[nm].get("p99_ms", 0.0) - res[nm].get("p50_ms", 0.0)
    return res


def main(root):
    scenarios = [s for s in ["in_contract", "stress"] if os.path.isdir(os.path.join(root, s))]
    AGG, audit, timeline, lifecycle, raw = {}, {}, None, None, {}
    for sc in scenarios:
        AGG[sc] = {}
        for pol in POLICIES:
            pdir = os.path.join(root, sc, pol)
            if not os.path.isdir(pdir):
                continue
            runs = []
            for sd in sorted(os.listdir(pdir)):
                d = os.path.join(pdir, sd)
                if not os.path.exists(os.path.join(d, "windows.jsonl")):
                    continue
                windows, totals, orch = load_run(d)
                if not windows:
                    continue
                runs.append(summarise(windows, totals))
                runs[-1]["_system"] = efficiency(windows)
                mp = os.path.join(d, "meta.json")
                run_meta = json.load(open(mp)) if os.path.exists(mp) else {}
                runs[-1]["_sixg"] = {nm: sixg_eval(nm, windows, totals, run_meta) for nm in NAMES
                                     if any(w[nm]["active"] for w in windows)}
                raw[f"{sc}/{pol}/{sd}"] = runs[-1]
                if orch:
                    a = audit.setdefault(f"{sc}/{pol}", {"control_periods_checked": 0, "rule_violations": 0,
                                                         "examples": []})
                    a["control_periods_checked"] += orch["audit"]["control_periods_checked"]
                    a["rule_violations"] += orch["audit"]["rule_violations"]
                    a["examples"] += orch["audit"]["examples"][:3]
                    # the timeline figure shows the full orchestrator (trained predictors), not the reactive baseline
                    if sc == "in_contract" and pol == "orch" and timeline is None:
                        timeline, lifecycle = windows, orch["lifecycle"]
            if not runs:
                continue
            AGG[sc][pol] = {"seeds": len(runs)}
            AGG[sc][pol]["system"] = {k: float(np.mean([r["_system"][k] for r in runs])) for k in runs[0]["_system"]}
            AGG[sc][pol]["sixg_and_jitter"] = runs[0]["_sixg"]  # first seed; per_run has all seeds
            for nm in NAMES:
                vals = [r[nm] for r in runs if nm in r]
                if not vals:
                    continue
                AGG[sc][pol][nm] = {k: {"mean": float(np.mean([v[k] for v in vals])),
                                        "worst": float(min(v[k] for v in vals) if ("pct" in k or "frac" in k)
                                                       else max(v[k] for v in vals))}
                                    for k in vals[0]}

    meta = {}
    for sc in scenarios:
        for pol in POLICIES:
            pdir = os.path.join(root, sc, pol)
            if os.path.isdir(pdir):
                for sd in os.listdir(pdir):
                    mp = os.path.join(pdir, sd, "meta.json")
                    if os.path.exists(mp):
                        with open(mp) as f:
                            meta = json.load(f)
                        break
            if meta:
                break

    with open(os.path.join(root, "ns3_evaluation.json"), "w") as f:
        json.dump({"ns3_config": meta, "results": AGG, "rule_audit": audit, "lifecycle": lifecycle,
                   "per_run": raw}, f, indent=2)

    # ── compliance figure ──
    pols = [p for p in POLICIES if any(p in AGG[sc] for sc in scenarios)]
    fig, axes = plt.subplots(len(scenarios), 4, figsize=(17, 4.3 * len(scenarios)), squeeze=False, sharey=True)
    colors = {"shared": "#b0b0b0", "static": "#8fa8c8", "priority": "#e0a060", "orch_reactive": "#8bc48a",
              "orch": "#2e7d32"}
    for r, sc in enumerate(scenarios):
        for ax, nm in zip(axes[r], NAMES):
            ps = [p for p in pols if p in AGG[sc] and nm in AGG[sc][p]]
            vals = [AGG[sc][p][nm]["sla_compliant_windows_pct"]["mean"] for p in ps]
            worst = [AGG[sc][p][nm]["sla_compliant_windows_pct"]["worst"] for p in ps]
            bars = ax.bar(range(len(ps)), vals, color=[colors[p] for p in ps])
            ax.scatter(range(len(ps)), worst, color="black", marker="_", s=200, zorder=3)
            for b, v in zip(bars, vals):
                ax.text(b.get_x() + b.get_width() / 2, v + 1, f"{v:.0f}", ha="center", fontsize=8)
            breach = sc == "stress" and nm in ("URLLC-1", "MIoT-1")
            ax.set_title(f"{nm}{'  (breaching contract)' if breach else ''}  [{sc}]", fontsize=9,
                         color="firebrick" if breach else "black")
            ax.set_xticks(range(len(ps)))
            ax.set_xticklabels([LABELS[p] for p in ps], fontsize=7)
            ax.set_ylim(0, 112)
        axes[r][0].set_ylabel("% of 100 ms windows meeting ALL SLOs\n(bar = mean over seeds, dash = worst)")
    plt.suptitle("ns-3 (mmWave/ns-O-RAN): per-slice SLA compliance — n78 3.5 GHz, 100 MHz, 60 kHz SCS, EN-DC")
    plt.tight_layout()
    plt.savefig(os.path.join(root, "ns3_compliance.png"), dpi=130)

    # ── URLLC latency figure: per-packet view (the per-window 99.999 % target is rarely met in ns-3) ──
    fig, axes = plt.subplots(1, len(scenarios), figsize=(6.5 * len(scenarios), 4.2), squeeze=False)
    for ax, sc in zip(axes[0], scenarios):
        ps = [p for p in pols if p in AGG[sc] and "URLLC-1" in AGG[sc][p]]
        x = np.arange(len(ps))
        for off, metric, lab, col in [(-0.2, "frac_within_pdb_incl_drops", "within 1 ms (TR 38.913)", "#1f77b4"),
                                      (0.2, "frac_within_10ms_incl_drops", "within 10 ms (5QI 82 PDB)", "#9ecae1")]:
            vals = [100 * AGG[sc][p]["URLLC-1"].get(metric, {"mean": np.nan})["mean"] for p in ps]
            bars = ax.bar(x + off, vals, width=0.38, color=col, label=lab)
            for b, v in zip(bars, vals):
                ax.text(b.get_x() + b.get_width() / 2, min(v, 100) - 6, f"{v:.2f}", ha="center", fontsize=7,
                        color="white" if metric.endswith("pdb_incl_drops") else "black", rotation=90)
        lo = min([100 * AGG[sc][p]["URLLC-1"]["frac_within_pdb_incl_drops"]["mean"] for p in ps] + [90])
        ax.set_ylim(max(0, lo - 5), 100.5)
        ax.set_xticks(x)
        ax.set_xticklabels([LABELS[p] for p in ps], fontsize=7)
        ax.set_title(f"URLLC-1 packets delivered in time [{sc}]", fontsize=9)
        ax.set_ylabel("% of packets (losses count as late)")
        ax.legend(fontsize=7, loc="lower right")
    plt.tight_layout()
    plt.savefig(os.path.join(root, "ns3_urllc_latency.png"), dpi=130)

    # ── timeline figure (orchestrator, first in-contract seed) ──
    if timeline:
        t = [w["t_s"] for w in timeline]
        fig, ax = plt.subplots(4, 1, figsize=(14, 11), sharex=True)
        for nm in NAMES:
            ax[0].plot(t, [w[nm]["offered_mbps"] for w in timeline], label=nm, lw=0.8)
            ax[1].plot(t, [w[nm]["served_mbps"] for w in timeline], label=nm, lw=0.8)
            ax[2].plot(t, [100 * w[nm]["sym_share"] for w in timeline], label=nm, lw=0.8)
        ax[0].set_ylabel("offered (Mbps)")
        ax[1].set_ylabel("delivered (Mbps)")
        ax[2].set_ylabel("share of data symbols (%)")
        ax[3].plot(t, [100 * w["URLLC-1"]["within_pdb"] for w in timeline], label="URLLC-1 % within 1 ms", lw=0.8)
        ax[3].plot(t, [w["eMBB-1"]["p95_ms"] for w in timeline], label="eMBB-1 p95 delay (ms)", lw=0.8)
        ax[3].set_ylabel("% / ms")
        for a_ in ax:
            for x in (30, 40, 50, 60, 90, 100):
                a_.axvline(x, color="gray", lw=0.6, ls=":")
            a_.legend(fontsize=7, loc="upper right")
        for x, txt in [(30, "Tenant C joins"), (40, "flash crowd"), (50, "URLLC-2 rejected"), (60, "IoT storm"),
                       (90, "URLLC alarm"), (100, "Tenant C leaves")]:
            ax[0].text(x + 0.5, ax[0].get_ylim()[1] * 0.9, txt, fontsize=7, color="gray")
        ax[3].set_xlabel("time (s)")
        plt.suptitle("ns-3 closed loop: orchestrator with trained per-slice predictors + slice-aware MAC "
                     "(in-contract scenario, seed 1)")
        plt.tight_layout()
        plt.savefig(os.path.join(root, "ns3_timeline.png"), dpi=130)

    for sc in scenarios:
        print(f"\n[{sc}] SLA-compliant windows % — mean (worst seed)")
        print(f"{'':<12}" + "".join(f"{nm:>16}" for nm in NAMES))
        for p in pols:
            if p not in AGG[sc]:
                continue
            row = ""
            for nm in NAMES:
                v = AGG[sc][p].get(nm)
                row += f"{v['sla_compliant_windows_pct']['mean']:>9.1f} ({v['sla_compliant_windows_pct']['worst']:>4.0f})" if v else f"{'-':>16}"
            print(f"{p:<12}" + row)
        for metric, label in [("frac_within_pdb_incl_drops", "within 1 ms"),
                              ("frac_within_10ms_incl_drops", "within 10 ms (5QI 82 PDB)")]:
            print(f"[{sc}] URLLC-1 packets {label} incl. losses, mean (worst seed) %:",
                  {p: (round(100 * AGG[sc][p]["URLLC-1"][metric]["mean"], 3),
                       round(100 * AGG[sc][p]["URLLC-1"][metric]["worst"], 3))
                   for p in pols if p in AGG[sc] and metric in AGG[sc][p].get("URLLC-1", {})})
        print(f"[{sc}] system: SLA violation rate / excl. URLLC / symbol utilisation / delivered Mbps / Mbps per % symbols")
        for p in pols:
            if p in AGG[sc]:
                s_ = AGG[sc][p]["system"]
                print(f"    {p:<10} {s_['sla_violation_rate_pct']:6.2f}%  {s_['sla_violation_rate_excl_urllc_pct']:6.2f}%  "
                      f"{s_['mean_symbol_utilisation_pct']:6.2f}%  {s_['mean_delivered_mbps']:7.2f}  {s_['mbps_per_pct_symbols']:.3f}")
        for p in pols:
            if p in AGG[sc]:
                sx = AGG[sc][p]["sixg_and_jitter"]
                print(f"    6G/jitter {p:<13}", {nm: {k: (round(v, 6) if isinstance(v, float) else v) for k, v in d.items()
                                                    if k.endswith("_met") or k.startswith("frac_within") or k in
                                                    ("jitter_ms", "connection_density_per_km2", "device_data_duty_cycle")}
                                               for nm, d in sx.items()})
        print(f"[{sc}] jitter (p99 - p50 delay) ms, mean over seeds:",
              {p: {nm: round(AGG[sc][p][nm]["jitter_p99_p50_ms"]["mean"], 2) for nm in NAMES if nm in AGG[sc][p]}
               for p in pols if p in AGG[sc]})
        print(f"[{sc}] p95 delay ms, mean over seeds:",
              {p: {nm: round(AGG[sc][p][nm]["p95_ms"]["mean"], 2) for nm in NAMES if nm in AGG[sc][p]}
               for p in pols if p in AGG[sc]})
    print("\nRule audit:", {k: (v["control_periods_checked"], v["rule_violations"]) for k, v in audit.items()})


if __name__ == "__main__":
    main(sys.argv[1])
