"""
check_runs.py — checks that every run of a PRISM v2 campaign folder finished correctly.

    python3 check_runs.py ~/prism_v2/results        (or ~/prism_v2/selftest)

For each run in plan.json: run_status.json rc 0; windows.jsonl, cells.jsonl, totals.json and
meta.json present and readable; the expected number of 100 ms windows; 3 cells and 51 UEs; no
error in the ns-3 log; for orchestrated runs orchestrator.json with its rule audit.
Prints one line per run and "ALL RUNS OK" or the list of problems. Exit code 1 on any problem.
"""
import json
import os
import sys

ROOT = os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else "~/prism_v2/results")
ERR_WORDS = ("abort", "assert", "fatal", "error", "terminate", "segmentation", "exception")


def check(d, sim_time):
    probs, info = [], {}
    try:
        st = json.load(open(os.path.join(d, "run_status.json")))
    except (OSError, ValueError):
        return ["not finished (no run_status.json)"], info
    if st.get("rc") != 0:
        probs.append(f"ns-3/bridge exit code {st.get('rc')} {st.get('error', '')}")
    info["hours"] = st.get("wall_s", 0) / 3600
    try:
        err = open(os.path.join(d, "ns3_stderr.txt"), errors="replace").read().splitlines()
        bad = [l for l in err if any(w in l.lower() for w in ERR_WORDS)]
        if bad:
            probs.append(f"ns-3 log: {bad[0][:160]}")
    except OSError:
        probs.append("ns3_stderr.txt missing")
    try:
        ws = [json.loads(l) for l in open(os.path.join(d, "windows.jsonl")) if l.strip()]
        # results become final 1 s after their window, so a run shorter than that has none
        want = max(0, int(round((sim_time - 1.0) / 0.1)))
        if sim_time > 1.1 and abs(len(ws) - want) > 1:
            probs.append(f"windows.jsonl has {len(ws)} windows, expected {want}")
        cl = [json.loads(l) for l in open(os.path.join(d, "cells.jsonl")) if l.strip()]
        if abs(len(cl) - int(round(sim_time / 0.1))) > 1 or any(len(c["cells"]) != 3 for c in cl):
            probs.append(f"cells.jsonl: {len(cl)} lines / wrong cell count")
        json.load(open(os.path.join(d, "totals.json")))
        m = json.load(open(os.path.join(d, "meta.json")))
        ues = sum(sum(c.values()) for c in m.get("uesServedAtEnd", []))
        if m.get("nCells") != 3 or ues != 51:
            probs.append(f"meta: nCells={m.get('nCells')} UEs={ues} (expected 3 / 51)")
        info["cell_changes"] = m.get("servingCellChanges")
        info["stuck_on_lte"] = sum(v.get("uesInOutageAtEnd", 0) for v in m.get("nrOutage", {}).values())
    except (OSError, ValueError, KeyError) as e:
        probs.append(f"result files: {e!r}")
    op = os.path.join(d, "orchestrator.json")
    if os.path.exists(op):
        try:
            o = json.load(open(op))
            info["rule_violations"] = o["audit"]["rule_violations"]
            info["control_periods"] = o["audit"]["control_periods_checked"]
        except (OSError, ValueError, KeyError) as e:
            probs.append(f"orchestrator.json: {e!r}")
    return probs, info


def main():
    try:
        plan = json.load(open(os.path.join(ROOT, "plan.json")))
    except OSError:
        print(f"no plan.json in {ROOT} - nothing to check")
        sys.exit(1)
    total_bad = []
    for sc, cfg, seed in plan["jobs"]:
        d = os.path.join(ROOT, sc, cfg, f"seed{seed}")
        probs, info = check(d, plan["sim_time"])
        name = f"{sc}/{cfg}/seed{seed}"
        extra = " ".join(f"{k}={round(v, 2) if isinstance(v, float) else v}" for k, v in info.items())
        print(f"  {'OK     ' if not probs else 'PROBLEM'}  {name:<32} {extra}")
        for p in probs:
            print(f"           - {p}")
        if probs:
            total_bad.append(name)
    if total_bad:
        print(f"PROBLEMS in {len(total_bad)} of {len(plan['jobs'])} runs: {total_bad}")
        sys.exit(1)
    print(f"ALL RUNS OK ({len(plan['jobs'])} runs)")


if __name__ == "__main__":
    main()
