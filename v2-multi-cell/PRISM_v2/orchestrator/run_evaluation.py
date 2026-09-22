"""
run_evaluation.py — compares slice-management approaches on the 5G NR test bench.

    python3 run_evaluation.py            # 120 s scenario x 3 seeds, ~1-2 min
Outputs in ./eval_out/: evaluation.json, lifecycle_log.json, compliance.png, timeline.png
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import ran_slice_sim as sim
from orchestrator import SliceOrchestrator
from slice_profiles import CARRIER, catalogue

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "eval_out")
DURATION = 120.0
SEEDS = [1, 2, 3]
NAMES = ["URLLC-1", "eMBB-1", "MIoT-1", "eMBB-2"]
POLICIES = ["shared", "static", "priority", "orch_reactive", "orch_predictive"]
LABELS = {"shared": "No slicing\n(current twin)", "static": "Fixed split", "priority": "Priority only\n(no orchestrator)",
          "orch_reactive": "Orchestrator\n(reactive)", "orch_predictive": "Orchestrator\n(+forecast)"}
EMBB2_WINDOW = (30.0, 100.0)


def lifecycle(specs):
    def start(o, a, t):
        for n in ["URLLC-1", "eMBB-1", "MIoT-1"]:
            if o.allocate_nsi(specs[n], t):
                o.activate_nsi(n, t)
        a["eMBB-2"] = False
        o.control_step(t, {})

    def add_tenant_c(o, a, t):
        if o.allocate_nsi(specs["eMBB-2"], t):
            o.activate_nsi("eMBB-2", t)
            a["eMBB-2"] = True

    def request_urllc2(o, a, t):
        o.allocate_nsi(specs["URLLC-2"], t)

    def remove_tenant_c(o, a, t):
        o.deactivate_nsi("eMBB-2", t)
        a["eMBB-2"] = False

    def decommission_tenant_c(o, a, t):
        o.deallocate_nsi("eMBB-2", t)

    return [(0.0, start), (EMBB2_WINDOW[0], add_tenant_c), (50.0, request_urllc2),
            (EMBB2_WINDOW[1], remove_tenant_c), (110.0, decommission_tenant_c)]


def summarise(windows, totals, specs):
    res = {}
    for nm in NAMES:
        ws = [w[nm] for w in windows if w[nm]["active"]]
        if not ws:
            continue
        w_ = specs[nm].policy.kpi_weights
        all_ok = [x["tput_ok"] and x["lat_ok"] and x["rel_ok"] for x in ws]
        score = [w_.get("throughput", 0) * x["tput_ok"] + w_.get("latency", 0) * x["lat_ok"]
                 + w_.get("reliability", 0) * x["rel_ok"] for x in ws]
        res[nm] = {
            "sla_compliant_windows_pct": 100 * float(np.mean(all_ok)),
            "kpi_weighted_score_pct": 100 * float(np.mean(score)),
            "throughput_guarantee_met_pct": 100 * float(np.mean([x["tput_ok"] for x in ws])),
            "latency_met_pct": 100 * float(np.mean([x["lat_ok"] for x in ws])),
            "loss_met_pct": 100 * float(np.mean([x["rel_ok"] for x in ws])),
            **{k: float(v) for k, v in totals[nm].items()},
        }
    return res


def main():
    os.makedirs(OUT, exist_ok=True)
    specs = catalogue()
    SCEN = ["in_contract", "stress"]
    results = {sc: {p: [] for p in POLICIES} for sc in SCEN}
    audit = {}
    lifecycle_log = None
    timeline = None

    for sc, seed in [(sc, sd) for sc in SCEN for sd in SEEDS]:
        rng = np.random.default_rng(seed)
        traffic = sim.build_traffic(DURATION, rng, {"eMBB-2": EMBB2_WINDOW}, stress=(sc == "stress"))
        n = len(traffic["eMBB-1"])
        channel = sim.build_channel(NAMES, {k: specs[k].policy.nominal_se_bits_per_re for k in NAMES}, n, rng)
        for pol in POLICIES:
            orch = SliceOrchestrator(predictive=(pol == "orch_predictive")) if pol.startswith("orch") else None
            windows, totals = sim.run(pol, specs, traffic, channel, DURATION, orch,
                                      lifecycle(specs) if orch else [])
            results[sc][pol].append(summarise(windows, totals, specs))
            if orch:
                a = audit.setdefault(f"{sc}/{pol}", {"control_periods_checked": 0, "rule_violations": 0, "examples": []})
                a["control_periods_checked"] += orch.audit_checks
                a["rule_violations"] += len(orch.audit_violations)
                a["examples"] += orch.audit_violations[:5]
                if pol == "orch_predictive" and seed == SEEDS[0] and sc == "in_contract":
                    lifecycle_log = [e for e in orch.events if e["operation"] != "modifyNsi"]
                    lifecycle_log.append({"modifyNsi_count": sum(e["operation"] == "modifyNsi" for e in orch.events)})
                    timeline = windows
            print(f"{sc} seed {seed} {pol:<16} done")

    # aggregate over seeds (mean, min)
    AGG = {}
    for sc in SCEN:
        AGG[sc] = {}
        for pol in POLICIES:
            AGG[sc][pol] = {}
            rs = results[sc][pol]
            for nm in NAMES:
                keys = rs[0][nm].keys()
                AGG[sc][pol][nm] = {k: {"mean": float(np.mean([r[nm][k] for r in rs])),
                                        "worst": float(min(r[nm][k] for r in rs)
                                                       if ("pct" in k or "frac" in k) else
                                                       max(r[nm][k] for r in rs))}
                                    for k in keys}

    specs_out = {nm: {"rfc9543": specs[nm].to_rfc9543(),
                      "5QI": specs[nm].qos.__dict__, "policy": specs[nm].policy.__dict__,
                      "guaranteed_prb": specs[nm].guaranteed_prb()} for nm in specs}
    with open(f"{OUT}/evaluation.json", "w") as f:
        json.dump({"carrier": CARRIER, "duration_s": DURATION, "seeds": SEEDS,
                   "results": AGG, "rule_audit": audit, "slices": specs_out}, f, indent=2)
    with open(f"{OUT}/lifecycle_log.json", "w") as f:
        json.dump(lifecycle_log, f, indent=2)

    # ── Figure 1: SLA compliance per slice per policy, both scenarios ──
    fig, axes = plt.subplots(2, 4, figsize=(18, 9), sharey=True)
    colors = ["#b0b0b0", "#8fa8c8", "#e0a060", "#6fbf73", "#2e7d32"]
    titles = {"in_contract": "All tenants within contract",
              "stress": "Stress: URLLC-1 and MIoT-1 BREACH their contracts"}
    for r, sc in enumerate(SCEN):
        for ax, nm in zip(axes[r], NAMES):
            vals = [AGG[sc][p][nm]["sla_compliant_windows_pct"]["mean"] for p in POLICIES]
            worst = [AGG[sc][p][nm]["sla_compliant_windows_pct"]["worst"] for p in POLICIES]
            bars = ax.bar(range(len(POLICIES)), vals, color=colors)
            ax.scatter(range(len(POLICIES)), worst, color="black", marker="_", s=200, zorder=3)
            for bb, v in zip(bars, vals):
                ax.text(bb.get_x() + bb.get_width() / 2, v + 1, f"{v:.0f}", ha="center", fontsize=8)
            breach = sc == "stress" and nm in ("URLLC-1", "MIoT-1")
            ax.set_title(f"{nm}{'  (breaching)' if breach else ''}\n{titles[sc] if nm == NAMES[0] else ''}",
                         fontsize=9, color="firebrick" if breach else "black")
            ax.set_xticks(range(len(POLICIES)))
            ax.set_xticklabels([LABELS[p] for p in POLICIES], fontsize=7)
            ax.set_ylim(0, 112)
        axes[r][0].set_ylabel("% of 100 ms windows meeting ALL SLOs\n(bar = mean of 3 seeds, dash = worst)")
    plt.suptitle("Per-slice SLA compliance — 5G NR n78, 100 MHz, 273 PRB, 120 s dynamic multi-tenant scenario")
    plt.tight_layout()
    plt.savefig(f"{OUT}/compliance.png", dpi=130)

    # ── Figure 2: timeline of the orchestrator ──
    t = [w["t_s"] for w in timeline]
    fig, ax = plt.subplots(3, 1, figsize=(14, 9), sharex=True)
    for nm in NAMES:
        ax[0].plot(t, [w[nm]["offered_mbps"] for w in timeline], label=nm)
        ax[1].plot(t, [w[nm]["quota"] for w in timeline], label=nm)
    ax[0].set_ylabel("offered load (Mbps)")
    ax[1].set_ylabel("orchestrator quota (PRB)")
    ax[1].axhline(CARRIER["n_prb"], color="k", lw=0.6, ls="--")
    ax[2].plot(t, [100 * w["URLLC-1"]["within_pdb"] for w in timeline], label="URLLC-1 % within 1 ms", color="C0")
    ax[2].plot(t, [100 * float(w["eMBB-1"]["tput_ok"]) for w in timeline], label="eMBB-1 guarantee met", color="C1", alpha=.6)
    ax[2].plot(t, [100 * float(w["MIoT-1"]["lat_ok"] and w["MIoT-1"]["rel_ok"]) for w in timeline],
               label="MIoT-1 SLO met", color="C2", alpha=.6)
    ax[2].set_ylabel("%")
    ax[2].set_ylim(-5, 105)
    for a_ in ax:
        for x, txt in [(30, "Tenant C joins"), (40, "flash crowd"), (50, "URLLC-2 rejected"), (60, "IoT storm"),
                       (90, "URLLC alarm burst"), (100, "Tenant C leaves")]:
            a_.axvline(x, color="gray", lw=0.6, ls=":")
        a_.legend(fontsize=7, loc="upper right")
    for x, txt in [(30, "Tenant C joins"), (40, "flash crowd"), (50, "URLLC-2 rejected"), (60, "IoT storm"),
                   (90, "URLLC alarm"), (100, "Tenant C leaves")]:
        ax[0].text(x + 0.5, ax[0].get_ylim()[1] * 0.92, txt, fontsize=7, color="gray")
    ax[2].set_xlabel("time (s)")
    plt.suptitle("Orchestrator (+forecast), seed 1")
    plt.tight_layout()
    plt.savefig(f"{OUT}/timeline.png", dpi=130)

    # ── console table ──
    for sc in SCEN:
        print(f"\n[{sc}] SLA-compliant windows % — mean (worst seed)")
        print(f"{'':<18}" + "".join(f"{nm:>16}" for nm in NAMES))
        for p in POLICIES:
            print(f"{p:<18}" + "".join(
                f"{AGG[sc][p][nm]['sla_compliant_windows_pct']['mean']:>9.1f} ({AGG[sc][p][nm]['sla_compliant_windows_pct']['worst']:>4.0f})"
                for nm in NAMES))
        print(f"[{sc}] URLLC-1 packets within 1 ms incl. drops, worst seed:",
              {p: round(AGG[sc][p]['URLLC-1']['frac_within_pdb_incl_drops']['worst'] * 100, 4) for p in POLICIES})
    print("\nRule audit:", {k: (v['control_periods_checked'], v['rule_violations']) for k, v in audit.items()})


if __name__ == "__main__":
    main()
