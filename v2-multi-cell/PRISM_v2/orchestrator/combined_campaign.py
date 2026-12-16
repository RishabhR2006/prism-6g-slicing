"""
combined_campaign.py - v2.2: the v2.1 features tested the v1.1 way.

v2.1 tested its new features (anomaly alarms that act, predictive admission inside the flash crowd,
autonomous teardown, actuation lag) in 31 s runs with the storyline compressed 4x. v2.2 runs the same
features in the full 120 s storyline with 8 seeds, like the v1.1 forecasting test, and switches the
alarms on without the autonomous teardown so the two effects are not mixed. Every configuration uses
v2's 384 kB RLC buffer (README_v2 item 15). The tests and pass rules are fixed in
v2.2-combined/COMBINED_PREREG.md before any run.

Plans:
  core      C1 alarms (stress) + C2 admission in the flash crowd                       32 runs
  extended  C3 alarms (in_contract), C4 forecast vs reactive under lag, C5 autonomous
            teardown, E1 6G-style 0.125 ms slots                 32 more after core (40 alone)
  all       core + extended                                                           64 runs
  ai_collect  AI training data: randomised margins and URLLC link protection (explore), 16 runs
  ai_eval     AI vs the rule-based orchestrator vs the best fixed URLLC back-off,
              8 NEW seeds (21-28) x 2 scenarios x 3 configurations                    48 runs
              (refuses to start unless models/ai/policy.json was trained on ai_collect data and
              passed the A0 validation gate; see v2.2-combined/AI_PREREG.md)
  ai_reactive the AI vs the reactive orchestrator (rules without forecasting) on the ai_eval seeds
              21-28: 16 new reactive_nr2 runs; the ai_nr2 runs of ai_eval are reused, not re-run
              (v2.2-combined/AI_REACTIVE_PREREG.md; same refusal rule as ai_eval)    16 new runs
  gap4        Ishaan's gap 4 (URLLC 99.999 % within 1 ms): the rules with UM RLC and with 0.125 ms
              slots on seeds 21-28; the orch_nr2 runs of ai_eval are reused
              (v2.2-combined/GAP4_PREREG.md)                                          32 new runs

Output: <out>/<scenario>/<config>/seed<N>/ (windows.jsonl, frames.jsonl, orchestrator.json, totals.json,
meta.json, run.json). A configuration shared by two tests is run once. Finished runs are skipped, so an
interrupted campaign continues where it stopped. Runs inside WSL:
    NS3_ROOT=~/prism_v22/ns-3-mmwave-oran python3 combined_campaign.py --plan core --out ~/prism_v22/runs
    python3 combined_campaign.py --plan all --dry-run          (lists the runs, starts nothing)
"""
import argparse
import json
import os
import sys
import time
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ns3_bridge  # noqa: E402

SIM_TIME = 120.0          # the full storyline, no compression
EVENT_SCALE = 1.0
LAG_MS = 300.0            # E2/O1 reconfiguration delay, as in v2.1
BUFFER = "--bufferKb=384"  # v2 RLC transmit buffer (v2.1's milestone runs used the 4 MB v1 default)
SEEDS8 = list(range(1, 9))
SEEDS_COLLECT = list(range(101, 109))   # AI training data (never evaluated)
SEEDS_EVAL = list(range(21, 29))        # AI evaluation (never used in training or model selection)
AI_POLICY = os.path.join(HERE, "models", "ai", "policy.json")
AI_VALIDATION = os.path.join(HERE, "models", "ai", "validation.json")
A0_MIN_URLLC_AUC = 0.70                 # pre-registered gate (AI_PREREG.md)

# configuration -> bridge settings. The name is the run folder.
CONFIGS = {
    "orch_lag":        dict(policy="orch", lifecycle="scenario", lag_ms=LAG_MS, autonomy=False, numerology=2),
    "orch_lag_alarms": dict(policy="orch", lifecycle="scenario", lag_ms=LAG_MS, autonomy="alarms", numerology=2),
    "reactive_lag":    dict(policy="orch_reactive", lifecycle="scenario", lag_ms=LAG_MS, autonomy=False, numerology=2),
    "orch_flash":      dict(policy="orch", lifecycle="flash_admission", lag_ms=0.0, autonomy=False, numerology=2),
    "reactive_flash":  dict(policy="orch_reactive", lifecycle="flash_admission", lag_ms=0.0, autonomy=False,
                            numerology=2),
    "orch_teardown":   dict(policy="orch", lifecycle="autonomous", lag_ms=0.0, autonomy="teardown", numerology=2),
    "orch_nr2":        dict(policy="orch", lifecycle="scenario", lag_ms=0.0, autonomy=False, numerology=2),
    "orch_nr3":        dict(policy="orch", lifecycle="scenario", lag_ms=0.0, autonomy=False, numerology=3),
    # v2.2 AI (single cell, no lag, scenario storyline; rule-based baseline = orch_nr2)
    "explore_nr2":     dict(policy="orch", lifecycle="scenario", lag_ms=0.0, autonomy=False, numerology=2,
                            ai="explore"),
    "ai_nr2":          dict(policy="orch", lifecycle="scenario", lag_ms=0.0, autonomy=False, numerology=2,
                            ai="ai"),
    "fixedbo_nr2":     dict(policy="orch", lifecycle="scenario", lag_ms=0.0, autonomy=False, numerology=2,
                            fixed_backoff=True),
    # milestone 8 (AI_REACTIVE_PREREG.md): the rules without forecasting, otherwise exactly orch_nr2
    "reactive_nr2":    dict(policy="orch_reactive", lifecycle="scenario", lag_ms=0.0, autonomy=False, numerology=2),
    # gap 4 (GAP4_PREREG.md): orch_nr2 with unacknowledged-mode RLC (--rlcAm=false, all bearers)
    "orch_um_nr2":     dict(policy="orch", lifecycle="scenario", lag_ms=0.0, autonomy=False, numerology=2,
                            rlc_am=False),
}

# test -> (plan, [(scenario, config, seeds)]); the report pairs the configurations by seed
TESTS = {
    "C1_alarms_stress":   ("core", [("stress", "orch_lag_alarms", SEEDS8), ("stress", "orch_lag", SEEDS8)]),
    "C2_flash_admission": ("core", [("in_contract", "orch_flash", SEEDS8), ("in_contract", "reactive_flash", SEEDS8)]),
    "C3_alarms_contract": ("extended", [("in_contract", "orch_lag_alarms", SEEDS8), ("in_contract", "orch_lag", SEEDS8)]),
    "C4_forecast_lag":    ("extended", [("stress", "orch_lag", SEEDS8), ("stress", "reactive_lag", SEEDS8)]),
    "C5_teardown":        ("extended", [("stress", "orch_teardown", [1, 2, 3, 4])]),
    "E1_6g_slots":        ("extended", [("stress", "orch_nr3", [1]), ("stress", "orch_nr2", [1]),
                                        ("in_contract", "orch_nr3", [1]), ("in_contract", "orch_nr2", [1])]),
    "AI_collect":         ("ai_collect", [("in_contract", "explore_nr2", SEEDS_COLLECT),
                                          ("stress", "explore_nr2", SEEDS_COLLECT)]),
    "A1_ai_vs_rules":     ("ai_eval", [(sc, cfg, SEEDS_EVAL) for sc in ("in_contract", "stress")
                                       for cfg in ("ai_nr2", "orch_nr2")]),
    "A3_adaptivity":      ("ai_eval", [(sc, cfg, SEEDS_EVAL) for sc in ("in_contract", "stress")
                                       for cfg in ("ai_nr2", "fixedbo_nr2")]),
    "R1_ai_vs_reactive":  ("ai_reactive", [(sc, cfg, SEEDS_EVAL) for sc in ("in_contract", "stress")
                                           for cfg in ("ai_nr2", "reactive_nr2")]),
    "G4_urllc_1ms":       ("gap4", [(sc, cfg, SEEDS_EVAL) for sc in ("in_contract", "stress")
                                    for cfg in ("orch_nr2", "orch_um_nr2", "orch_nr3")]),
}
PLANS = {"core": ["core"], "extended": ["extended"], "all": ["core", "extended"],
         "ai_collect": ["ai_collect"], "ai_eval": ["ai_eval"], "ai_reactive": ["ai_reactive"],
         "gap4": ["gap4"]}


def job_dir(out, scenario, config, seed):
    return os.path.join(out, scenario, config, f"seed{seed}")


def plan_jobs(plan):
    """Unique (scenario, config, seed) jobs, seed-major so the two arms of a pair finish together."""
    wanted = PLANS[plan]
    jobs = []
    for test, (tier, parts) in TESTS.items():
        if tier not in wanted:
            continue
        for seed in sorted({s for _, _, seeds in parts for s in seeds}):
            for scenario, config, seeds in parts:
                if seed in seeds and (scenario, config, seed) not in jobs:
                    jobs.append((scenario, config, seed))
    # the 6G-style runs are the slowest: start them first so they do not finish last on their own
    return sorted(jobs, key=lambda j: (CONFIGS[j[1]]["numerology"] != 3,))


def ai_policy_info():
    """The trained policy the ai_eval plan uses, and whether it may be used (AI_PREREG.md)."""
    import hashlib
    with open(AI_POLICY, "rb") as f:
        raw = f.read()
    meta = json.loads(raw)["meta"]
    info = {"sha256": hashlib.sha256(raw).hexdigest()[:16], "best_fixed_backoff": int(meta["best_fixed_backoff"]),
            "trained_on_v22_collect": bool(meta.get("trained_on_v22_collect")), "problems": []}
    if not info["trained_on_v22_collect"]:
        info["problems"].append("policy.json was not trained on ai_collect runs (it is the preliminary model)")
    seeds = set(meta.get("all_seeds", []))
    if seeds & set(SEEDS_EVAL):
        info["problems"].append(f"training data contain evaluation seeds {sorted(seeds & set(SEEDS_EVAL))}")
    try:
        with open(AI_VALIDATION) as f:
            v = json.load(f)
        urllc = v["outcome_validation"]["by_type"]["URLLC"]["auc"]
        info["a0_urllc_auc"] = urllc
        if urllc is None or urllc < A0_MIN_URLLC_AUC:
            info["problems"].append(f"A0 gate failed: held-out URLLC AUC {urllc} < {A0_MIN_URLLC_AUC}")
        if v["meta"].get("data_sha256") != meta.get("data_sha256"):
            info["problems"].append("validation.json does not belong to policy.json")
    except (OSError, KeyError, ValueError) as e:
        info["problems"].append(f"no usable validation.json ({e})")
    return info


def done(d):
    try:
        return (os.path.getsize(os.path.join(d, "windows.jsonl")) > 0
                and json.load(open(os.path.join(d, "run.json")))["rc"] == 0)
    except (OSError, ValueError, KeyError):
        return False


def one(job):
    out, scenario, config, seed = job
    d = job_dir(out, scenario, config, seed)
    if done(d):
        return job, "skipped", 0.0
    c = CONFIGS[config]
    extra = [BUFFER]
    if c.get("rlc_am") is False:
        extra.append("--rlcAm=false")
    ai_info = {}
    if c.get("fixed_backoff"):
        b = ai_policy_info()["best_fixed_backoff"]
        extra.append(f"--urllcMcsBackoff={b}")
        ai_info = {"urllc_mcs_backoff": b}
    if c.get("ai") == "ai":
        ai_info = {"policy_sha256": ai_policy_info()["sha256"]}
    r = ns3_bridge.run(c["policy"], scenario, seed, d, SIM_TIME, predictive=True, extra=extra,
                       lifecycle=c["lifecycle"], cells=1, numerology=c["numerology"], event_scale=EVENT_SCALE,
                       autonomy=c["autonomy"], lag_ms=c["lag_ms"], ai=c.get("ai"),
                       ai_policy=AI_POLICY if c.get("ai") == "ai" else None)
    with open(os.path.join(d, "run.json"), "w") as f:
        json.dump(dict(r, scenario=scenario, config=config, seed=seed, sim_time=SIM_TIME, event_scale=EVENT_SCALE,
                       buffer=BUFFER, **c, **ai_info), f)
    return job, f"rc={r['rc']}", r["wall_s"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", choices=sorted(PLANS), default="core")
    ap.add_argument("--out", default=os.path.expanduser("~/prism_v22/runs"))
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--dry-run", action="store_true", help="list the runs and exit; nothing is started")
    a = ap.parse_args()
    if a.plan in ("ai_eval", "ai_reactive"):
        info = ai_policy_info()
        if info["problems"]:
            print(f"{a.plan} refused:\n  " + "\n  ".join(info["problems"]))
            if not a.dry_run:
                sys.exit(2)
    jobs = plan_jobs(a.plan)
    todo = [j for j in jobs if not done(job_dir(a.out, *j))]
    print(f"plan {a.plan}: {len(jobs)} runs of {SIM_TIME:.0f} s, {len(jobs) - len(todo)} already finished, "
          f"{len(todo)} to run with {a.workers} at a time")
    if a.dry_run:
        for sc, cfg, seed in jobs:
            state = "done" if done(job_dir(a.out, sc, cfg, seed)) else "to run"
            print(f"  {sc:<12} {cfg:<16} seed{seed}  {state}")
        return
    os.makedirs(a.out, exist_ok=True)
    plan_file = "plan.json" if a.plan in ("core", "extended", "all") else f"plan_{a.plan}.json"
    with open(os.path.join(a.out, plan_file), "w") as f:
        json.dump({"plan": a.plan, "workers": a.workers, "sim_time": SIM_TIME, "event_scale": EVENT_SCALE,
                   "buffer": BUFFER, "lag_ms": LAG_MS, "configs": CONFIGS, "tests": TESTS,
                   "jobs": jobs, "started": time.strftime("%Y-%m-%d %H:%M:%S"),
                   "ns3_root": os.environ.get("NS3_ROOT"),
                   "ai_policy": ai_policy_info() if a.plan in ("ai_eval", "ai_reactive") else None}, f, indent=1)
    log = open(os.path.join(a.out, "campaign.log"), "a")
    t0 = time.time()
    with Pool(a.workers) as pool:
        for i, (job, res, wall) in enumerate(pool.imap_unordered(one, [(a.out, *j) for j in todo]), 1):
            line = (f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {i}/{len(todo)} {job[1]} {job[2]} seed{job[3]}: "
                    f"{res} ({wall / 3600:.2f} h, campaign {(time.time() - t0) / 3600:.1f} h)")
            print(line, flush=True)
            log.write(line + "\n")
            log.flush()
    log.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] CAMPAIGN END\n")


if __name__ == "__main__":
    main()
