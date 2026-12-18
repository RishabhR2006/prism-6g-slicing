"""Independent check of every simulation number quoted in prism_6g_slicing.tex.

Recomputes each value from the RAW ns-3 outputs (windows.jsonl, totals.json, meta.json) and the
orchestrator logs (orchestrator.json) written during the runs. It does not import or reuse
ns3_report.py, compare_seeds.py or any report; statistics use scipy.

Run:  python -X utf8 verify_paper_numbers.py
"""
import glob
import hashlib
import itertools
import json
import math
import os
import statistics as st
from fractions import Fraction

from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
# Repository layout: this file is in paper/, the raw runs are in the version folders.
REPO = os.path.abspath(os.path.join(HERE, ".."))
V1 = os.path.join(REPO, "v1-single-cell", "reports", "ns3_reference", "runs")
V11 = os.path.join(REPO, "v1.1-milestones", "runs")
# Submission folder layout: this file is in 2_Code/paper_scripts and the raw runs are in 3_Data.
_DATA = os.path.abspath(os.path.join(HERE, "..", "..", "3_Data"))
if not os.path.isdir(V1) and os.path.isdir(_DATA):
    V1 = os.path.join(_DATA, "ns3_simulation_runs_v1_seeds1-3", "runs")
    V11 = os.path.join(_DATA, "ns3_simulation_runs_v1.1_seeds1-8")
NAMES = ["URLLC-1", "eMBB-1", "MIoT-1", "eMBB-2"]
POLICIES = ["shared", "static", "priority", "orch_reactive", "orch"]
SCEN = ["in_contract", "stress"]

checks = []  # (claim, paper, measured, ok)


def check(claim, paper, measured, tol):
    ok = abs(paper - measured) <= tol
    checks.append((claim, paper, measured, ok))


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def windows(d):
    return [json.loads(line) for line in open(os.path.join(d, "windows.jsonl")) if line.strip()]


def run_stats(d):
    w_all = windows(d)
    tot = json.load(open(os.path.join(d, "totals.json")))
    meta = json.load(open(os.path.join(d, "meta.json")))
    act = viol = 0
    per = {n: [0, 0] for n in NAMES}
    vby = {n: 0 for n in NAMES}
    for w in w_all:
        if w["t_s"] <= 1.0:
            continue
        for n in NAMES:
            x = w[n]
            if not x["active"]:
                continue
            act += 1
            per[n][0] += 1
            if x["tput_ok"] and x["lat_ok"] and x["rel_ok"]:
                per[n][1] += 1
            else:
                viol += 1
                vby[n] += 1
    u = tot["URLLC-1"]
    hist = u["delay_hist_quarter_ms_first_400"]
    pk = u["packets_delivered"] + u["packets_lost"]
    meas = [w for w in w_all if w["t_s"] > 1.0]
    return {
        "viol": viol, "act": act, "viol_urllc": vby["URLLC-1"],
        "delivered_windows": st.mean(sum(w[n]["served_mbps"] for n in NAMES) for w in meas),
        "V": 100 * viol / act,
        "urllc_share": vby["URLLC-1"] / viol if viol else float("nan"),
        "comp": {n: 100 * per[n][1] / per[n][0] for n in NAMES},
        "within_ns3": 100 * u["frac_within_pdb_incl_drops"],
        "within_hist": 100 * sum(hist[:4]) / pk,
        "first_bin": next(i for i, c in enumerate(hist) if c > 0),
        "delivered": sum(tot[n]["served_mbps"] for n in NAMES),
        "simTime": meta["simTime"], "rngRun": meta["rngRun"],
        "policy": meta["policy"], "scenario": meta["scenario"],
    }


def check_identity(d, sc, pol, s, r):
    """The folder really holds this scenario/policy/seed: ns-3 meta + orchestrator log.
    ns-3 calls both orchestrated variants 'orch'; predictive vs reactive is the orchestrator flag."""
    ns3_pol = "orch" if pol.startswith("orch") else pol
    assert r["scenario"] == sc and r["policy"] == ns3_pol and r["rngRun"] == s and r["simTime"] == 120, (sc, pol, s)
    if pol.startswith("orch"):
        o = json.load(open(os.path.join(d, "orchestrator.json")))
        assert o["predictive"] == (pol == "orch"), (sc, pol, s, o["predictive"])


def mean_over(root, sc, pol, seeds, key, sub=None):
    vals = []
    for s in seeds:
        d = os.path.join(root, sc, pol, f"seed{s}")
        r = run_stats(d)
        check_identity(d, sc, pol, s, r)
        vals.append(r[key][sub] if sub else r[key])
    return st.mean(vals)


# ── 0. run inventory ─────────────────────────────────────────────────────────
v1_runs = glob.glob(os.path.join(V1, "*", "*", "seed*", "windows.jsonl"))
v11_runs = glob.glob(os.path.join(V11, "*", "*", "seed*", "windows.jsonl"))
print(f"raw runs found: v1 {len(v1_runs)}, v1.1 {len(v11_runs)}")

# ── 1. five-policy table, seeds 1-3 (v1) ────────────────────────────────────
paper_V = {("in_contract", "shared"): 25.76, ("stress", "shared"): 27.20,
           ("in_contract", "static"): 6.78, ("stress", "static"): 13.36,
           ("in_contract", "priority"): 9.91, ("stress", "priority"): 11.53,
           ("in_contract", "orch_reactive"): 1.14, ("stress", "orch_reactive"): 1.18,
           ("in_contract", "orch"): 0.93, ("stress", "orch"): 1.47}
for (sc, pol), v in paper_V.items():
    check(f"violations {pol} {sc} (3 seeds)", v, mean_over(V1, sc, pol, [1, 2, 3], "V"), 0.005)
paper_within = {"shared": 97.906, "static": 99.977, "priority": 99.975, "orch_reactive": 99.986, "orch": 99.908}
for pol, v in paper_within.items():
    check(f"URLLC within 1 ms {pol} in_contract (ns-3 field)", v,
          mean_over(V1, "in_contract", pol, [1, 2, 3], "within_ns3"), 0.0005)
    check(f"URLLC within 1 ms {pol} in_contract (from delay histogram)", v,
          mean_over(V1, "in_contract", pol, [1, 2, 3], "within_hist"), 0.0005)
check("URLLC within 1 ms static stress", 67.06, mean_over(V1, "stress", "static", [1, 2, 3], "within_ns3"), 0.005)
check("URLLC within 1 ms orch stress", 99.83, mean_over(V1, "stress", "orch", [1, 2, 3], "within_ns3"), 0.005)
for pol, v in {"shared": 143.0, "static": 89.7, "priority": 140.0, "orch_reactive": 142.8, "orch": 143.2}.items():
    check(f"delivered Mbps {pol} in_contract (mean of 100 ms windows after warm-up)", v,
          mean_over(V1, "in_contract", pol, [1, 2, 3], "delivered_windows"), 0.05)
    print(f"  info: {pol} whole-run total from totals.json = "
          f"{mean_over(V1, 'in_contract', pol, [1, 2, 3], 'delivered'):.1f} Mbps")
for sc, pol, n, v in [("in_contract", "shared", "URLLC-1", 7.7), ("in_contract", "static", "URLLC-1", 97.7),
                      ("in_contract", "static", "eMBB-1", 78.3), ("in_contract", "priority", "MIoT-1", 82.3),
                      ("in_contract", "priority", "eMBB-2", 76.6), ("in_contract", "orch", "URLLC-1", 96.8),
                      ("in_contract", "orch", "eMBB-1", 99.9), ("in_contract", "orch", "MIoT-1", 100.0),
                      ("in_contract", "orch", "eMBB-2", 100.0), ("stress", "orch", "eMBB-1", 99.9),
                      ("stress", "orch", "eMBB-2", 100.0)]:
    check(f"compliant windows {n} {pol} {sc}", v, mean_over(V1, sc, pol, [1, 2, 3], "comp", n), 0.05)
check("shared in_contract: share of violating windows that are URLLC-1 (%)", 99.6,
      100 * mean_over(V1, "in_contract", "shared", [1, 2, 3], "urllc_share"), 0.5)

# ── 2. eight-seed comparison (v1.1) ─────────────────────────────────────────
for sc, (p_o, p_r, p_d, lo, hi, p_w) in {"in_contract": (1.16, 1.06, 0.10, -0.20, 0.39, 0.58),
                                          "stress": (1.47, 1.34, 0.12, -0.13, 0.37, 0.37)}.items():
    o = [mean_over(V11, sc, "orch", [s], "V") for s in range(1, 9)]
    r = [mean_over(V11, sc, "orch_reactive", [s], "V") for s in range(1, 9)]
    d = [a - b for a, b in zip(o, r)]
    m, sd = st.mean(d), st.stdev(d)
    half = stats.t.ppf(0.975, len(d) - 1) * sd / math.sqrt(len(d))
    # exact signed-rank test on EXACT fractions (violating windows / active windows), so equal
    # differences are recognised as ties without float noise; all 2^n sign patterns enumerated.
    fr = []
    for s in range(1, 9):
        ro = run_stats(os.path.join(V11, sc, "orch", f"seed{s}"))
        rr = run_stats(os.path.join(V11, sc, "orch_reactive", f"seed{s}"))
        fr.append(Fraction(100 * ro["viol"], ro["act"]) - Fraction(100 * rr["viol"], rr["act"]))
    nz = [x for x in fr if x != 0]
    levels = sorted({abs(x) for x in nz})
    rank_of, pos = {}, 1
    for v in levels:
        k = sum(abs(x) == v for x in nz)
        rank_of[v] = Fraction(2 * pos + k - 1, 2)
        pos += k
    ranks = [rank_of[abs(x)] for x in nz]
    t_obs = sum(rk for rk, x in zip(ranks, nz) if x > 0)
    centre = sum(ranks) / 2
    ge = sum(1 for signs in itertools.product((0, 1), repeat=len(nz))
             if abs(sum(rk for rk, b in zip(ranks, signs) if b) - centre) >= abs(t_obs - centre))
    p = float(Fraction(ge, 2 ** len(nz)))
    print(f"{sc}: tied |differences| = {len(nz) - len(levels)}, exact p = {ge}/{2 ** len(nz)}")
    check(f"8-seed mean orch {sc}", p_o, st.mean(o), 0.005)
    check(f"8-seed mean reactive {sc}", p_r, st.mean(r), 0.005)
    check(f"8-seed mean difference {sc} (pp)", p_d, m, 0.005)
    check(f"8-seed 95% CI low {sc}", lo, m - half, 0.005)
    check(f"8-seed 95% CI high {sc}", hi, m + half, 0.005)
    check(f"8-seed exact Wilcoxon p {sc} (zeros dropped, tie-aware)", p_w, p, 0.005)
    print(f"{sc}: better/worse/tied = {sum(x < -1e-12 for x in d)}/{sum(x > 1e-12 for x in d)}/"
          f"{sum(abs(x) <= 1e-12 for x in d)}")
    for pol in ("orch", "orch_reactive"):
        rs = [run_stats(os.path.join(V11, sc, pol, f"seed{s}")) for s in range(1, 9)]
        share = 100 * sum(r["viol_urllc"] for r in rs) / sum(r["viol"] for r in rs)
        check(f"URLLC-1 share of violating windows, {pol} {sc}, 8 seeds pooled (94-99 %)", 96.5, share, 2.6)
check("8-seed URLLC within 1 ms reactive in_contract", 99.951,
      mean_over(V11, "in_contract", "orch_reactive", range(1, 9), "within_ns3"), 0.0005)
check("8-seed URLLC within 1 ms orch in_contract", 99.908,
      mean_over(V11, "in_contract", "orch", range(1, 9), "within_ns3"), 0.0005)
check("8-seed delivered reactive in_contract", 142.9,
      mean_over(V11, "in_contract", "orch_reactive", range(1, 9), "delivered_windows"), 0.05)
check("8-seed delivered orch in_contract", 142.9,
      mean_over(V11, "in_contract", "orch", range(1, 9), "delivered_windows"), 0.05)

# ── 3. orchestrator logs (v1.1, 32 runs) ────────────────────────────────────
urllc_changes = urllc_fc = embb1_fc = embb2_fc = 0
miot_mods, means, p99s, maxs = [], [], [], []
periods = violations = 0
refusals, r6b_only, urllc2_r6 = [], 0, 0
for sc in SCEN:
    for pol in ("orch", "orch_reactive"):
        for s in range(1, 9):
            o = json.load(open(os.path.join(V11, sc, pol, f"seed{s}", "orchestrator.json")))
            periods += o["audit"]["control_periods_checked"]
            violations += o["audit"]["rule_violations"]
            for e in o["lifecycle"]:
                if e["operation"] == "allocateNsi":
                    det = e.get("details", {})
                    if det.get("static_ok") and not det.get("predictive_ok") and det.get("predictive_admission"):
                        r6b_only += 1
                    if e["result"].startswith("REJECTED"):
                        refusals.append(e["slice"])
                        if e["slice"] == "URLLC-2" and det.get("static_ok") is False:
                            urllc2_r6 += 1
            if pol != "orch":
                continue
            dt = o["decision_time_ms"]
            means.append(dt["mean"])
            p99s.append(dt["p99"])
            maxs.append(dt["max"])
            mods = o["modifications"]
            miot_mods.append(sum(m["slice"] == "MIoT-1" for m in mods))
            for m in mods:
                fc = m["trigger"].startswith("forecast:")
                if m["slice"] == "URLLC-1":
                    urllc_changes += 1
                    urllc_fc += fc
                elif m["slice"] == "eMBB-1":
                    embb1_fc += fc
                elif m["slice"] == "eMBB-2":
                    embb2_fc += fc
check("audited control periods (32 runs)", 38400, periods, 0)
check("rule violations (32 runs)", 0, violations, 0)
check("URLLC quota changes, 16 orch runs", 10618, urllc_changes, 0)
check("URLLC changes triggered by a forecast", 0, urllc_fc, 0)
check("eMBB-1 forecast-triggered changes", 7283, embb1_fc, 0)
check("eMBB-2 forecast-triggered changes", 2749, embb2_fc, 0)
check("decision time mean of run means (ms)", 1.65, st.mean(means), 0.005)
check("decision time worst p99 (ms)", 5.86, max(p99s), 0.005)
check("decision time worst single decision (ms)", 25.0, max(maxs), 0.5)
check("refusals that are URLLC-2 by R6 (of 32 runs)", 32, urllc2_r6, 0)
check("other refusals", 0, len(refusals) - urllc2_r6, 0)
check("R6b-only refusals", 0, r6b_only, 0)
print(f"MIoT-1 modifyNsi per orch run: {sorted(set(miot_mods))}")
v1_periods = v1_viol = 0
for p in glob.glob(os.path.join(V1, "*", "orch*", "seed*", "orchestrator.json")):
    o = json.load(open(p))
    v1_periods += o["audit"]["control_periods_checked"]
    v1_viol += o["audit"]["rule_violations"]
check("v1 audited control periods (12 orchestrated runs)", 14400, v1_periods, 0)
check("v1 rule violations", 0, v1_viol, 0)

# Transformer step time, re-measured now on this laptop (the paper quotes 0.28 ms)
import sys  # noqa: E402
import time  # noqa: E402

sys.path.insert(0, os.path.join(REPO, "v1.1-milestones", "orchestrator"))
from slice_forecasters import ForecasterBank  # noqa: E402

bank = ForecasterBank()
f = bank.make("MIoT")
demand = [w["MIoT-1"]["offered_mbps"] * 1e6 for w in windows(os.path.join(V11, "in_contract", "orch", "seed1"))]
for x in demand[:40]:
    f.update(x)
    f.forecast(h=3)
t0 = time.perf_counter()
for x in demand[40:1040]:
    f.update(x)
    f.forecast(h=3)
step_ms = (time.perf_counter() - t0) / 1000 * 1e3
print(f"Transformer forecaster ({f.kind}) update+forecast: {step_ms:.3f} ms per step (paper: 0.28 ms)")

# ── 4. Fig. 2 / Condition 1 claims (orch, in_contract, seed 1) ──────────────
w1 = windows(os.path.join(V11, "in_contract", "orch", "seed1"))
q = lambda w, n: 100 * w[n]["quota"] / 12 if w[n]["active"] else 0.0  # noqa: E731
base = [q(w, "URLLC-1") for w in w1 if 5 < w["t_s"] < 89]
check("URLLC-1 carrier share outside the burst (median %)", 11, st.median(base), 0.6)
check("URLLC-1 carrier share one period after the burst starts (%)", 35, q([w for w in w1 if abs(w["t_s"] - 90.2) < 1e-6][0], "URLLC-1"), 0.6)
check("URLLC-1 peak carrier share in the alarm burst (%)", 41, max(q(w, "URLLC-1") for w in w1 if 90 <= w["t_s"] <= 93), 0.6)
check("MIoT-1 carrier share (%)", 2.0, st.median(q(w, "MIoT-1") for w in w1 if w["t_s"] > 1), 0.01)
full = [w["t_s"] for w in w1 if sum(w[n]["quota"] for n in NAMES if w[n]["active"]) >= 11.99]
run = [t for t in full if 40 <= t <= 82]
print(f"carrier fully allocated: {len(run)} of {int(round((81.2 - 40.4) / 0.1)) + 1} windows in 40.4-81.2 s; "
      f"first {min(run)}, last {max(run)}")
step = [(w["t_s"], w["URLLC-1"]["offered_mbps"], w["URLLC-1"]["quota"]) for w in w1 if 89.95 <= w["t_s"] <= 90.25]
print("URLLC step-up (t, offered Mbps, quota):", step)


# ── 5. measured offered loads (Condition 1 / 2 bullets and equations) ───────
def offered(sc, n, t0, t1, how):
    vals = [w[n]["offered_mbps"] for w in windows(os.path.join(V11, sc, "orch", "seed1")) if t0 <= w["t_s"] <= t1]
    return how(vals)


check("URLLC-1 offered, normal (Mbps)", 5.12, offered("in_contract", "URLLC-1", 2, 89, st.median), 0.05)
check("URLLC-1 offered, alarm, in contract", 17.9, offered("in_contract", "URLLC-1", 90.2, 92, st.median), 0.1)
check("URLLC-1 offered, alarm, stress (eq. lambda_U)", 43.5, offered("stress", "URLLC-1", 90.2, 92, st.median), 0.2)
check("MIoT-1 offered, normal", 0.8, offered("in_contract", "MIoT-1", 2, 59, st.mean), 0.05)
check("MIoT-1 offered, storm, in contract", 2.1, offered("in_contract", "MIoT-1", 60.2, 63, st.mean), 0.15)
check("MIoT-1 offered, storm, stress (eq. lambda_M)", 6.1, offered("stress", "MIoT-1", 60.2, 63, st.mean), 0.3)
check("eMBB-1 offered, 6 users", 72, offered("in_contract", "eMBB-1", 2, 39, st.mean), 3)
check("eMBB-1 offered, flash-crowd plateau (about 264)", 264, offered("in_contract", "eMBB-1", 56, 70, st.mean), 8)
check("eMBB-2 offered (32)", 32, offered("in_contract", "eMBB-2", 31, 99, st.mean), 1.5)

# ── 6. other claims ─────────────────────────────────────────────────────────
ident = []
for sc in SCEN:
    for s in (1, 2, 3):
        a = os.path.join(V1, sc, "orch", f"seed{s}", "windows.jsonl")
        b = os.path.join(V11, sc, "orch", f"seed{s}", "windows.jsonl")
        ident.append(sha(a) == sha(b))
print(f"v1.1 orch seeds 1-3 byte-identical to v1 (rerun reproducibility): {sum(ident)}/6")
first_bins = {run_stats(os.path.dirname(p))["first_bin"] for p in v1_runs + v11_runs}
print(f"URLLC-1 fastest delay bin over all runs: {sorted(first_bins)} (bin 2 = 0.50-0.75 ms; "
      "so no packet is delivered in under 0.5 ms)")

# ── 7. v2.2 extension: learned decision policy and the three-cell latency ───
# Raw runs: v2.2-combined/runs (repository) or 3_Data/ns3_simulation_runs_v2.2 (submission);
# three-cell diagnosis: v2.2-combined/diagnostics/gap2 or 3_Data/v2.2_gap_diagnostics/gap2.
V22 = os.path.join(REPO, "v2.2-combined", "runs")
DIAG = os.path.join(REPO, "v2.2-combined", "diagnostics", "gap2")
if not os.path.isdir(V22) and os.path.isdir(_DATA):
    V22 = os.path.join(_DATA, "ns3_simulation_runs_v2.2")
    DIAG = os.path.join(_DATA, "v2.2_gap_diagnostics", "gap2")
SEEDS22 = range(21, 29)


def v22(sc, cfg, s):
    d = os.path.join(V22, sc, cfg, f"seed{s}")
    r = run_stats(d)
    assert r["scenario"] == sc and r["rngRun"] == s and r["simTime"] == 120, (sc, cfg, s)
    return r, json.load(open(os.path.join(d, "orchestrator.json")))


for sc, p_ai, p_re, p_lo, p_hi, p_better in (("in_contract", 1.07, 1.13, None, None, None),
                                              ("stress", 1.49, 1.70, -0.45, 0.04, 7)):
    ai, re_ = [], []
    for s in SEEDS22:
        ra, oa = v22(sc, "ai_nr2", s)
        rr, orr = v22(sc, "reactive_nr2", s)
        assert oa["ai"] and not orr["predictive"] and not orr.get("ai"), (sc, s)
        ai.append(ra["V"])
        re_.append(rr["V"])
    d = [a - b for a, b in zip(ai, re_)]
    m, sd = st.mean(d), st.stdev(d)
    half = stats.t.ppf(0.975, len(d) - 1) * sd / math.sqrt(len(d))
    check(f"v2.2 AI violations {sc} (8 seeds)", p_ai, st.mean(ai), 0.005)
    check(f"v2.2 reactive violations {sc} (8 seeds)", p_re, st.mean(re_), 0.005)
    print(f"v2.2 {sc}: AI - reactive {m:+.3f} pp, 95% interval [{m - half:+.3f}, {m + half:+.3f}], "
          f"AI better in {sum(x < 0 for x in d)} of 8")
    if p_lo is not None:
        check(f"v2.2 AI - reactive 95% CI low {sc} (pp)", p_lo, m - half, 0.005)
        check(f"v2.2 AI - reactive 95% CI high {sc} (pp)", p_hi, m + half, 0.005)
        check(f"v2.2 seeds where the AI is better, {sc}", p_better, sum(x < 0 for x in d), 0)
    assert m + half > 0, "the interval must include zero: not significant"

sig_fixed, embb_rel = 0, []
for sc in SCEN:
    d = [v22(sc, "ai_nr2", s)[0]["V"] - v22(sc, "fixedbo_nr2", s)[0]["V"] for s in SEEDS22]
    half = stats.t.ppf(0.975, 7) * st.stdev(d) / math.sqrt(8)
    sig_fixed += not (st.mean(d) - half <= 0 <= st.mean(d) + half)

    def embb(cfg, s):
        w = [x for x in windows(os.path.join(V22, sc, cfg, f"seed{s}")) if x["t_s"] > 1.0]
        return st.mean(x["eMBB-1"]["served_mbps"] + x["eMBB-2"]["served_mbps"] for x in w)
    embb_rel.append(100 * st.mean(embb("ai_nr2", s) / embb("reactive_nr2", s) - 1 for s in SEEDS22))
print(f"v2.2 eMBB served, AI vs reactive (%): {[round(x, 3) for x in embb_rel]}")
check("v2.2 scenarios where the AI differs significantly from the best fixed back-off", 0, sig_fixed, 0)
check("v2.2 eMBB served throughput change, AI vs reactive, largest |%| (paper: unchanged, < 0.5 %)", 0,
      max(abs(x) for x in embb_rel), 0.5)

ai_periods = ai_viol = slow = 0
for sc in SCEN:
    for s in SEEDS22:
        _, o = v22(sc, "ai_nr2", s)
        ai_periods += o["audit"]["control_periods_checked"]
        ai_viol += o["audit"]["rule_violations"]
        slow += o["decision_time_ms"]["p99"] > 10.0
check("v2.2 audited AI control periods (16 runs)", 19200, ai_periods, 0)
check("v2.2 rule violations in AI runs", 0, ai_viol, 0)
check("v2.2 AI runs with decision p99 above 10 ms", 5, slow, 0)


def diag_mean_ms(test):
    h, bin_ms = {}, None
    for p in sorted(glob.glob(os.path.join(DIAG, "5g-fr1", test, "*", "seed*", "kpi.json"))):
        k = json.load(open(p))
        bin_ms = k["binMs"]
        for u in k["ues"]:
            if u["slice"] == "URLLC-1" and u["dir"] == "dl":
                for b, c in u["hist"].items():
                    h[int(b)] = h.get(int(b), 0) + c
    n = sum(h.values())
    return sum((b + 0.5) * bin_ms * c for b, c in h.items()) / n


check("unloaded URLLC downlink mean, one cell (ms)", 0.77, diag_mean_ms("latency-1cell"), 0.005)
check("unloaded URLLC downlink mean, three cells (ms)", 7.6, diag_mean_ms("latency"), 0.05)

# ── report ──────────────────────────────────────────────────────────────────
print()
width = max(len(c[0]) for c in checks)
for claim, paper, meas, ok in checks:
    print(f"{'OK ' if ok else 'BAD'} {claim:<{width}}  paper {paper:>10}  measured {meas:>12.4f}")
bad = [c for c in checks if not c[3]]
print(f"\n{len(checks) - len(bad)} of {len(checks)} checks match the raw simulation output.")
