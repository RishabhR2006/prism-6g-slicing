"""
summary.py — headline table of a PRISM v2 campaign folder (standard library only).

    python3 summary.py ~/prism_v2/results

Per run: share of 100 ms windows in which each slice met all its SLOs, URLLC packets within 1 ms
and within 0.5 ms (6G target), eMBB-1 delay (median / 95th / 99th percentile), delivered traffic,
share of slice-windows with any SLO violated, orchestrator rule violations. Then the mean per
configuration and scenario over the seeds found.
"""
import glob
import json
import os
import sys

ROOT = os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else "~/prism_v2/results")
NAMES = ("URLLC-1", "eMBB-1", "MIoT-1", "eMBB-2")
CONFIGS = ("orch", "orch_v1", "orch_reactive", "priority", "shared", "orch_6g")


def ok(x):
    return x["tput_ok"] and x["lat_ok"] and x["rel_ok"]


def run_row(d):
    ws = [json.loads(l) for l in open(os.path.join(d, "windows.jsonl")) if l.strip()]
    ws = [w for w in ws if w["t_s"] > 1.0]
    tot = json.load(open(os.path.join(d, "totals.json")))
    comp = {}
    for n in NAMES:
        a = [w[n] for w in ws if w[n]["active"]]
        comp[n] = 100.0 * sum(ok(x) for x in a) / len(a) if a else float("nan")
    act = [(w, n) for w in ws for n in NAMES if w[n]["active"]]
    viol = 100.0 * sum(not ok(w[n]) for w, n in act) / max(1, len(act))
    served = sum(sum(w[n]["served_mbps"] for n in NAMES) for w in ws) / max(1, len(ws))
    u, e = tot["URLLC-1"], tot["eMBB-1"]
    rv = ""
    op = os.path.join(d, "orchestrator.json")
    if os.path.exists(op):
        rv = json.load(open(op))["audit"]["rule_violations"]
    return {"comp": comp, "u1ms": 100 * u["frac_within_pdb_incl_drops"],
            "u05ms": 100 * u["frac_within_design_incl_drops"], "e_p50": e["p50_ms"], "e_p95": e["p95_ms"],
            "e_p99": e["p99_ms"], "mbps": served, "viol": viol, "rules": rv}


HEAD = (f"{'run':<34}{'URLLC':>7}{'eMBB1':>7}{'MIoT':>7}{'eMBB2':>7}{'U<=1ms%':>10}{'U<=.5ms%':>10}"
        f"{'eMBB1 p50/p95/p99 ms':>22}{'Mbps':>7}{'viol%':>7}{'rules':>6}")


def fmt(name, r):
    return (f"{name:<34}" + "".join(f"{r['comp'][n]:7.1f}" for n in NAMES) + f"{r['u1ms']:10.4f}{r['u05ms']:10.4f}"
            f"{r['e_p50']:>8.2f}/{r['e_p95']:>6.1f}/{r['e_p99']:>6.1f}{r['mbps']:7.1f}{r['viol']:7.2f}{str(r['rules']):>6}")


def main():
    rows = {}
    print(HEAD)
    for sc in ("in_contract", "stress"):
        for cfg in CONFIGS:
            for d in sorted(glob.glob(os.path.join(ROOT, sc, cfg, "seed*"))):
                if not os.path.exists(os.path.join(d, "windows.jsonl")):
                    continue
                try:
                    r = run_row(d)
                except (OSError, ValueError, KeyError) as ex:
                    print(f"{sc}/{cfg}/{os.path.basename(d)}: unreadable ({ex!r})")
                    continue
                rows.setdefault((sc, cfg), []).append(r)
                print(fmt(f"{sc}/{cfg}/{os.path.basename(d)}", r))
        print()
    print("mean over seeds")
    print(HEAD)
    for (sc, cfg), rs in rows.items():
        m = {"comp": {n: sum(r["comp"][n] for r in rs) / len(rs) for n in NAMES}}
        for k in ("u1ms", "u05ms", "e_p50", "e_p95", "e_p99", "mbps", "viol"):
            m[k] = sum(r[k] for r in rs) / len(rs)
        m["rules"] = sum(r["rules"] for r in rs) if all(isinstance(r["rules"], int) for r in rs) else ""
        print(fmt(f"{sc}/{cfg} ({len(rs)} seed{'s' if len(rs) > 1 else ''})", m))


if __name__ == "__main__":
    main()
