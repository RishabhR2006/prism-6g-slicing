"""
milestone_campaign.py - v2.1 ns-3 runs that close the open milestones of the December report.
The hypotheses and decision rules are fixed in MILESTONES_V2.1_PREREG.md before any run.

Experiments (single-cell v1 layout, the 120 s scenario compressed 4x: --eventScale=0.25, 30 s; runs last 31 s):
  lag         stress, quota changes reach the RAN 300 ms late (E2/O1 reconfiguration delay),
              orch vs orch_reactive, seeds 1-8                          -> M3 / proactive scaling
  flash       in_contract, tenant C requests its slice inside the eMBB-1 flash crowd,
              orch (R6+R6b) vs orch_reactive (R6 only), seeds 1-4       -> R6b decisive
  autonomy    stress, 300 ms lag, closed loop on (anomaly alarms act on margin/admission; tenant C
              never sends teardown requests: idle slices are torn down by the orchestrator),
              orch_reactive and orch, seeds 1-8                         -> anomaly->action, lifecycle
  nolag       as lag without the delay (control for the lag experiment), seeds 1-8

Output: <out>/<experiment>/<scenario>/<policy>/seed<N>/ (windows.jsonl, frames.jsonl,
orchestrator.json, run.json). Finished runs are skipped. Runs inside WSL:
    NS3_ROOT=... python3 milestone_campaign.py --out ~/prism_ms/runs --workers 8
    python3 milestone_report.py ~/prism_ms/runs --out MILESTONES_V2.1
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

EVENT_SCALE = 0.25
SIM_TIME = 31.0   # 30 s timeline + 1 s so the autonomous deallocation (due at 30 s) is seen
LAG_MS = 300.0
SEEDS8 = list(range(1, 9))

# experiment -> (scenario, lifecycle, autonomy, lag_ms, policies, seeds); run order = list order
EXPERIMENTS = {
    "flash": ("in_contract", "flash_admission", False, 0.0, ["orch", "orch_reactive"], [1, 2, 3, 4]),
    "lag": ("stress", "scenario", False, LAG_MS, ["orch", "orch_reactive"], SEEDS8),
    "autonomy": ("stress", "autonomous", True, LAG_MS, ["orch_reactive", "orch"], SEEDS8),
    "nolag": ("stress", "scenario", False, 0.0, ["orch", "orch_reactive"], SEEDS8),
}


def job_dir(out, exp, scenario, pol, seed):
    return os.path.join(out, exp, scenario, pol, f"seed{seed}")


def done(d):
    try:
        return (os.path.getsize(os.path.join(d, "windows.jsonl")) > 0
                and json.load(open(os.path.join(d, "run.json")))["rc"] == 0)
    except (OSError, ValueError, KeyError):
        return False


def one(job):
    out, exp, seed, pol = job
    scenario, lifecycle, autonomy, lag, _, _ = EXPERIMENTS[exp]
    d = job_dir(out, exp, scenario, pol, seed)
    if done(d):
        return job, "skipped", 0.0
    r = ns3_bridge.run(pol, scenario, seed, d, SIM_TIME, predictive=True, lifecycle=lifecycle, cells=1,
                       event_scale=EVENT_SCALE, autonomy=autonomy, lag_ms=lag)
    with open(os.path.join(d, "run.json"), "w") as f:
        json.dump(dict(r, experiment=exp, scenario=scenario, lifecycle=lifecycle, autonomy=autonomy,
                       lag_ms=lag, policy=pol, seed=seed, event_scale=EVENT_SCALE, sim_time=SIM_TIME), f)
    return job, f"rc={r['rc']}", r["wall_s"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--experiments", nargs="+", default=list(EXPERIMENTS))
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    jobs = []
    for exp in a.experiments:
        _, _, _, _, pols, seeds = EXPERIMENTS[exp]
        jobs += [(a.out, exp, s, p) for s in seeds for p in pols]   # pairs finish together
    os.makedirs(a.out, exist_ok=True)
    log = open(os.path.join(a.out, "campaign.log"), "a")
    t0 = time.time()
    with Pool(a.workers) as pool:
        for i, (job, res, wall) in enumerate(pool.imap_unordered(one, jobs), 1):
            line = (f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {i}/{len(jobs)} {job[1]} {job[3]} seed{job[2]}: "
                    f"{res} ({wall / 60:.1f} min, campaign {(time.time() - t0) / 3600:.1f} h)")
            print(line, flush=True)
            log.write(line + "\n")
            log.flush()


if __name__ == "__main__":
    main()
