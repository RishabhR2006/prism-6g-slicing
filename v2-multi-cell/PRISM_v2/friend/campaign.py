"""
campaign.py — runs the PRISM v2 ns-3 campaign on this computer (resumable; standard library only).
Normally started through run.sh / selftest.sh, not by hand.

    python3 campaign.py --plan full --workers 8

Every run: 3 NR cells, 51 UEs (17 per cell), 120 simulated seconds, RLC buffer 384 kB
(orch_v1 keeps the v1 4 MB buffer). Configurations:
  orch           PRISM v2 orchestrator (per-cell engines, v2 forecasters)
  orch_v1        the v1 controller on the same network (v1 forecasters, v1 4 MB buffers)
  orch_reactive  PRISM orchestrator with forecasting switched off
  priority       strict 5QI priority scheduler (no orchestrator)
  shared         unmodified ns-3 round robin (no slicing) - the "without AI" baseline
  orch_6g        PRISM v2 with 0.125 ms slots (NR numerology 3), a 6G-style short-slot profile

Plans:
  full      core runs for seeds 1 and 2, then the two 6G-profile runs          (22 runs)
  laptopA   seed 1 core runs + 6G profile  } to split the campaign over two     (12 runs)
  laptopB   seed 2 core runs               } computers; merge the result zips   (10 runs)
  quick     seed 1 core runs only                                               (10 runs)
  core      only the comparison that matters most: PRISM v2, the v1 controller and the
            no-forecast orchestrator, both scenarios, seed 1                    (6 runs)
  selftest  every configuration for 3 simulated seconds (separate folder, checks only)
  preflight the two heaviest configurations through the WHOLE storyline compressed into 10 s
            (flash crowd, IoT storm, URLLC breach, tenant joining and leaving): a robustness test
            that would catch a crash in about an hour instead of after days of campaign runs.
            Compressed runs are never used as results.

A finished run has run_status.json with rc 0 and is skipped when the plan is started again, so an
interrupted campaign continues where it stopped (a run cut off half-way restarts from 0 s).
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
V2 = os.path.dirname(HERE)
WORK = os.environ.get("PRISM_WORK", os.path.expanduser("~/prism_v2"))
os.environ.setdefault("NS3_ROOT", os.path.join(WORK, "ns-3-mmwave-oran"))
sys.path.insert(0, os.path.join(V2, "orchestrator"))

import ns3_bridge  # noqa: E402

CELLS = 3
BUFFER = "--bufferKb=384"
SIM_TIME = 120.0
SELFTEST_TIME = 3.0
PREFLIGHT_TIME = 10.0
SCENARIO_LENGTH = 120.0     # the storyline the event times belong to
# development only: shorter runs to test start / stop / resume / pack (recorded in plan.json)
if os.environ.get("PRISM_TEST_SIM_TIME"):
    SIM_TIME = float(os.environ["PRISM_TEST_SIM_TIME"])
if os.environ.get("PRISM_TEST_SELFTEST_TIME"):
    SELFTEST_TIME = float(os.environ["PRISM_TEST_SELFTEST_TIME"])
if os.environ.get("PRISM_TEST_PREFLIGHT_TIME"):
    PREFLIGHT_TIME = float(os.environ["PRISM_TEST_PREFLIGHT_TIME"])
# name: (bridge policy, numerology, extra ns-3 arguments)
CONFIGS = {
    "orch": ("orch", 2, [BUFFER]),
    "orch_v1": ("orch_v1", 2, [BUFFER]),       # the bridge appends --bufferKb=4096 (v1), which wins
    "orch_reactive": ("orch_reactive", 2, [BUFFER]),
    "priority": ("priority", 2, [BUFFER]),
    "shared": ("shared", 2, [BUFFER]),
    "orch_6g": ("orch", 3, [BUFFER]),
}
CORE_ORDER = [("stress", "orch"), ("stress", "orch_v1"), ("in_contract", "orch"), ("in_contract", "orch_v1"),
              ("stress", "orch_reactive"), ("in_contract", "orch_reactive"),
              ("stress", "priority"), ("in_contract", "priority"),
              ("stress", "shared"), ("in_contract", "shared")]
SIXG = [("stress", "orch_6g", 1), ("in_contract", "orch_6g", 1)]


def plan_jobs(plan):
    core = lambda seed: [(sc, cfg, seed) for sc, cfg in CORE_ORDER]  # noqa: E731
    if plan == "full":
        return core(1) + core(2) + SIXG
    if plan == "laptopA":
        return core(1) + SIXG
    if plan == "laptopB":
        return core(2)
    if plan == "quick":
        return core(1)
    if plan == "core":
        return [(sc, cfg, 1) for sc, cfg in CORE_ORDER[:6]]
    if plan == "selftest":
        return [("stress", cfg, 1) for cfg in ("orch", "orch_v1", "orch_reactive", "priority", "shared", "orch_6g")]
    if plan == "preflight":
        return [("stress", "orch", 1), ("stress", "orch_v1", 1)]
    raise SystemExit(f"unknown plan {plan}")


def plan_settings(plan):
    """(run length in simulated seconds, event-time compression, output folder)"""
    if plan == "selftest":
        return SELFTEST_TIME, 1.0, "selftest"
    if plan == "preflight":
        return PREFLIGHT_TIME, PREFLIGHT_TIME / SCENARIO_LENGTH, "preflight"
    return SIM_TIME, 1.0, "results"


def run_dir(out, job):
    sc, cfg, seed = job
    return os.path.join(out, sc, cfg, f"seed{seed}")


def finished(d, sim_time):
    """True if the run completed without error AND with the run length of this campaign."""
    try:
        st = json.load(open(os.path.join(d, "run_status.json")))
        return st.get("rc") == 0 and abs(float(st.get("sim_time", -1)) - sim_time) < 1e-9
    except (OSError, ValueError, TypeError):
        return False


def one(args):
    job, out, sim_time, event_scale = args
    sc, cfg, seed = job
    d = run_dir(out, job)
    if finished(d, sim_time):
        return job, {"rc": 0, "cached": True}
    if os.path.isdir(d):
        shutil.rmtree(d)  # left over from an interrupted run: start it again cleanly
    policy, numerology, extra = CONFIGS[cfg]
    t0 = time.time()
    try:
        r = ns3_bridge.run(policy, sc, seed, d, sim_time, extra=list(extra), cells=CELLS,
                           numerology=numerology, event_scale=event_scale)
    except Exception as e:  # the bridge failed (e.g. ns-3 stopped with an error)
        r = {"rc": -1, "error": repr(e)}
    r["wall_s"] = time.time() - t0
    r.update({"scenario": sc, "config": cfg, "seed": seed, "sim_time": sim_time,
              "event_scale": event_scale, "finished_at": time.strftime("%F %T")})
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "run_status.json"), "w") as f:
        json.dump(r, f, indent=1)
    return job, r


class MemorySampler(threading.Thread):
    """Largest resident memory of any v2 ns-3 process, sampled every 10 s."""

    def __init__(self):
        super().__init__(daemon=True)
        self.max_mb = 0.0
        self.max_total_mb = 0.0
        self.stop = False

    def run(self):
        pattern = os.path.join(os.environ["NS3_ROOT"], "build", "scratch", "prism-slice")
        while not self.stop:
            try:
                out = subprocess.run(["ps", "-eo", "rss=,args="], capture_output=True, text=True).stdout
                rss = [int(l.split(None, 1)[0]) / 1024 for l in out.splitlines()
                       if pattern in l and "--policy" in l]
                if rss:
                    self.max_mb = max(self.max_mb, max(rss))
                    self.max_total_mb = max(self.max_total_mb, sum(rss))
            except Exception:
                pass
            time.sleep(10)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True,
                    choices=["full", "laptopA", "laptopB", "quick", "core", "selftest", "preflight"])
    ap.add_argument("--workers", type=int, required=True)
    a = ap.parse_args()
    sim_time, event_scale, folder = plan_settings(a.plan)
    out = os.path.join(WORK, folder)
    if folder != "results" and os.path.isdir(out):
        shutil.rmtree(out)   # a check always runs from scratch
    os.makedirs(out, exist_ok=True)
    jobs = plan_jobs(a.plan)
    binary = ns3_bridge.find_binary()
    with open(os.path.join(out, "plan.json"), "w") as f:
        json.dump({"plan": a.plan, "workers": a.workers, "sim_time": sim_time, "cells": CELLS,
                   "event_scale": event_scale,
                   "jobs": [list(j) for j in jobs], "binary": binary, "started": time.strftime("%F %T")}, f, indent=1)
    log = open(os.path.join(out, "campaign.log"), "a")

    def say(msg):
        line = f"[{time.strftime('%F %T')}] {msg}"
        print(line, flush=True)
        log.write(line + "\n")
        log.flush()

    say(f"plan={a.plan} runs={len(jobs)} workers={a.workers} sim_time={sim_time}s "
        f"event_scale={event_scale} binary={binary}")
    sampler = MemorySampler()
    status = {}
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        futs = [ex.submit(one, (j, out, sim_time, event_scale)) for j in jobs]
        sampler.start()  # after the worker processes exist (no thread is running when they fork)
        for fut in as_completed(futs):
            job, r = fut.result()
            key = "/".join([job[0], job[1], f"seed{job[2]}"])
            status[key] = r
            state = "already done" if r.get("cached") else ("OK" if r["rc"] == 0 else f"FAILED rc={r['rc']}")
            say(f"{key:<32} {state:<14} wall={r.get('wall_s', 0) / 3600:5.2f} h   "
                f"({len(status)}/{len(jobs)} runs finished, {(time.time() - t0) / 3600:.2f} h elapsed)")
    sampler.stop = True
    failed = sorted(k for k, v in status.items() if v["rc"] != 0)
    summary = {"plan": a.plan, "runs": len(jobs), "ok": len(jobs) - len(failed), "failed": failed,
               "hours": (time.time() - t0) / 3600, "max_process_mb": round(sampler.max_mb),
               "max_total_mb": round(sampler.max_total_mb), "finished": time.strftime("%F %T")}
    with open(os.path.join(out, "campaign_summary.json"), "w") as f:
        json.dump(summary, f, indent=1)
    say(f"CAMPAIGN END: {summary['ok']}/{len(jobs)} runs OK" + (f", FAILED: {failed}" if failed else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
