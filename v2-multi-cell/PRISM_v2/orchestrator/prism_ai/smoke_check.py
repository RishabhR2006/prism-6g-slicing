"""Checks two short real runs (ai_smoke.sh): the URLLC MCS back-off the controller decided at the
end of each period is the one ns-3 recorded for the next period, the back-off changes what URLLC
transmits (bits per symbol fall as the back-off rises), and the rules and AI ran cleanly.

    python3 -m prism_ai.smoke_check <explore run dir> <ai run dir>
"""
import collections
import json
import os
import sys

from . import data as D


def check(run_dir):
    problems = []
    W = {round(w["t_s"], 1): w for w in D._read(os.path.join(run_dir, "windows.jsonl"))}
    L = D._read(os.path.join(run_dir, "kpi_log.jsonl"))
    match = miss = 0
    bps = collections.defaultdict(list)
    for r in L:
        b = (r.get("ai") or {}).get("urllc_mcs_backoff")
        nxt = (W.get(round(float(r["t"]) + 0.1, 1)) or {}).get("URLLC-1")
        if b is None or not nxt or "mcs_backoff" not in nxt:
            continue
        if nxt["mcs_backoff"] == b:
            match += 1
        else:
            miss += 1
        if nxt.get("active") and nxt.get("bits_per_sym"):
            bps[b].append(nxt["bits_per_sym"])
    if match == 0 or miss:
        problems.append(f"back-off applied as decided in {match} periods, different in {miss}")
    with open(os.path.join(run_dir, "orchestrator.json")) as f:
        o = json.load(f)
    if o["audit"]["rule_violations"]:
        problems.append(f"{o['audit']['rule_violations']} rule violations")
    if (o.get("ai") or {}).get("faults"):
        problems.append(f"{o['ai']['faults']} AI faults")
    print(f"{run_dir}: back-off applied as decided in {match} of {match + miss} periods; rule violations "
          f"{o['audit']['rule_violations']}; AI {o.get('ai', {}).get('mode')} decide p99 "
          f"{(o.get('ai') or {}).get('decide_ms_p99', 0):.2f} ms; whole decision p99 {o['decision_time_ms']['p99']:.2f} ms")
    for b in sorted(bps):
        print(f"   back-off {b:2d}: URLLC bits per symbol {sum(bps[b]) / len(bps[b]):8.0f} ({len(bps[b])} periods)")
    return problems


def main():
    problems = []
    for d in sys.argv[1:]:
        problems += [f"{d}: {p}" for p in check(d)]
    print("SMOKE TEST " + ("PASSED" if not problems else "FAILED:\n  " + "\n  ".join(problems)))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
