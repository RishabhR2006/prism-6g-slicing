"""
kpi_campaign.py - the 5G / 6G standards KPI campaign (IMT-2020 / IMT-2030 evaluation).

Runs prism-slice-5g with --traffic=kpi-* for each radio profile and writes
<out>/<profile>/<test>/<policy>/seed<N>/. Finished runs (kpi.json present, rc 0) are skipped, so the
command can be re-run after an interruption. Then build the report with imt_report.py.

Runs inside WSL (Python standard library only):
    python3 kpi_campaign.py --out ~/prism_kpi/campaign --workers 4
    python3 imt_report.py ~/prism_kpi/campaign --out IMT_COMPLIANCE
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

# test -> (traffic args, cells, simTime s); the KPI window starts at 1.0 s (0.5 s after traffic starts)
TESTS = {
    "latency": (["--traffic=kpi-latency"], 3, 6.1),                 # >= 300k URLLC packets per seed
    "latency-mob30": (["--traffic=kpi-latency", "--ueSpeedKmh=30"], 3, 6.1),
    "latency-mob120": (["--traffic=kpi-latency", "--ueSpeedKmh=120"], 3, 6.1),
    "load-dl": (["--traffic=kpi-load", "--direction=dl"], 3, 2.0),
    "load-ul": (["--traffic=kpi-load", "--direction=ul"], 3, 2.0),
    "peak-dl": (["--traffic=kpi-peak", "--direction=dl", "--kpiStartS=1.5"], 1, 3.0),
    "peak-ul": (["--traffic=kpi-peak", "--direction=ul", "--kpiStartS=1.5"], 1, 3.0),
    # the unloaded test on one cell: user-plane latency as defined (one user, no handovers)
    "latency-1cell": (["--traffic=kpi-latency"], 1, 6.1),
}
# opt-in (--tests ...): handovers with a 110 ms time-to-trigger instead of ns-3's Threshold mode;
# compared with the Threshold runs by mobility_report.py, ignored by imt_report.py
TTT = ["--handoverMode=FixedTtt"]
OPTIONAL_TESTS = {
    "latency-ttt": (["--traffic=kpi-latency"] + TTT, 3, 6.1),
    "latency-mob30-ttt": (["--traffic=kpi-latency", "--ueSpeedKmh=30"] + TTT, 3, 6.1),
    "latency-mob120-ttt": (["--traffic=kpi-latency", "--ueSpeedKmh=120"] + TTT, 3, 6.1),
}
# opt-in (v2.2), docs/GAPS_AND_FIXES.md gap 2: why unloaded URLLC is ~10x slower on 3 cells than on
# one. Each run switches one suspected cause off; compare with "latency" (same 3-cell layout) and
# "latency-1cell" using diag_report.py. Note: NoAuto also stops a UE from returning to NR after an
# outage, so diag-noho can be slower for that reason alone; diag-all lowers the outage threshold too.
LAT = ["--traffic=kpi-latency"]
STATIC_CHANNEL = ["--ns3::ThreeGppChannelModel::UpdatePeriod=0s",           # 0 = never redrawn
                  "--ns3::ThreeGppChannelConditionModel::UpdatePeriod=0s"]
OPTIONAL_TESTS.update({
    "diag-noho": (LAT + ["--handoverMode=NoAuto"], 3, 6.1),
    "diag-staticchan": (LAT + STATIC_CHANNEL, 3, 6.1),
    "diag-lowoutage": (LAT + ["--outageDb=-15"], 3, 6.1),
    "diag-all": (LAT + ["--handoverMode=NoAuto", "--outageDb=-15"] + STATIC_CHANNEL, 3, 6.1),
})
DEFAULT_TESTS = list(TESTS)
TESTS.update(OPTIONAL_TESTS)
PROFILES = ["5g-fr1", "5g-fr2", "6g-fr3"]
# the slicing comparison (shared vs PRISM) matters under load; elsewhere PRISM only
POLICIES = {"load-dl": ["shared", "orch"]}
DEFAULT_POLICY = ["orch"]


def job_dir(out, prof, test, pol, seed):
    return os.path.join(out, prof, test, pol, f"seed{seed}")


def done(d):
    try:
        return os.path.exists(os.path.join(d, "kpi.json")) and json.load(open(os.path.join(d, "run.json")))["rc"] == 0
    except (OSError, ValueError, KeyError):
        return False


def one(job):
    out, prof, test, pol, seed = job
    d = job_dir(out, prof, test, pol, seed)
    if done(d):
        return job, "skipped", 0.0
    args, cells, sim = TESTS[test]
    extra = [f"--radioProfile={prof}"] + args
    r = ns3_bridge.run(pol, "in_contract", seed, d, sim, predictive=True, extra=extra, cells=cells)
    with open(os.path.join(d, "run.json"), "w") as f:
        json.dump(dict(r, profile=prof, test=test, policy=pol, seed=seed, extra=extra), f)
    return job, f"rc={r['rc']}", r["wall_s"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--profiles", nargs="+", default=PROFILES)
    ap.add_argument("--tests", nargs="+", default=DEFAULT_TESTS, choices=list(TESTS))
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2])
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    jobs = [(a.out, p, t, pol, s) for t in a.tests for p in a.profiles
            for pol in POLICIES.get(t, DEFAULT_POLICY) for s in a.seeds]
    # cheapest first, so partial results arrive early
    cost = {t: TESTS[t][1] * TESTS[t][2] * (6 if t.startswith("load") else 1) for t in TESTS}
    jobs.sort(key=lambda j: cost[j[2]])
    os.makedirs(a.out, exist_ok=True)
    log = open(os.path.join(a.out, "campaign.log"), "a")
    t0 = time.time()
    with Pool(a.workers) as pool:
        for i, (job, res, wall) in enumerate(pool.imap_unordered(one, jobs), 1):
            line = (f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {i}/{len(jobs)} {job[1]} {job[2]} {job[3]} "
                    f"seed{job[4]}: {res} ({wall / 60:.1f} min, campaign {(time.time() - t0) / 3600:.1f} h)")
            print(line, flush=True)
            log.write(line + "\n")
            log.flush()


if __name__ == "__main__":
    main()
