"""
ns3_run_all.py — runs the ns-3 slicing comparison (policies x scenarios x seeds) in parallel.

Inside WSL:
    python3 ns3_run_all.py --out /home/oran/prism_ns3_out --seeds 1 2 3 --workers 4
Then, on Windows, `python ns3_report.py <out>` builds the tables and figures.
"""
import argparse
import json
import os
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import ns3_bridge  # noqa: E402

POLICIES = ["shared", "static", "priority", "orch_reactive", "orch"]
SCENARIOS = ["in_contract", "stress"]


def one(job):
    policy, scenario, seed, out, sim_time, extra = job
    d = os.path.join(out, scenario, policy, f"seed{seed}")
    if os.path.exists(os.path.join(d, "windows.jsonl")) and os.path.getsize(os.path.join(d, "windows.jsonl")) > 0:
        return job, {"rc": 0, "wall_s": 0, "cached": True}
    r = ns3_bridge.run(policy, scenario, seed, d, sim_time, predictive=True, extra=extra)
    return job, r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    ap.add_argument("--policies", nargs="+", default=POLICIES)
    ap.add_argument("--scenarios", nargs="+", default=SCENARIOS)
    ap.add_argument("--simTime", type=float, default=120.0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--copyTo", default="", help="copy results here when done (e.g. the Windows project)")
    ap.add_argument("extra", nargs="*")
    a = ap.parse_args()

    print("ns-3 binary:", ns3_bridge.find_binary(), flush=True)  # fail fast if NS3_ROOT is wrong
    jobs = [(p, s, sd, a.out, a.simTime, a.extra) for s in a.scenarios for sd in a.seeds for p in a.policies]
    t0 = time.time()
    status = {}
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        futs = [ex.submit(one, j) for j in jobs]
        for f in as_completed(futs):
            job, r = f.result()
            key = f"{job[1]}/{job[0]}/seed{job[2]}"
            status[key] = r
            print(f"[{time.time() - t0:7.0f}s] {key:<32} rc={r['rc']} wall={r['wall_s']:.0f}s", flush=True)
    with open(os.path.join(a.out, "run_status.json"), "w") as f:
        json.dump(status, f, indent=2)
    if a.copyTo:
        for root, _, files in os.walk(a.out):
            rel = os.path.relpath(root, a.out)
            for fn in files:
                if fn.endswith((".json", ".jsonl", ".txt")):
                    dst = os.path.join(a.copyTo, rel)
                    os.makedirs(dst, exist_ok=True)
                    shutil.copy2(os.path.join(root, fn), os.path.join(dst, fn))
    bad = [k for k, v in status.items() if v["rc"] != 0]
    print("failed runs:", bad if bad else "none")


if __name__ == "__main__":
    main()
