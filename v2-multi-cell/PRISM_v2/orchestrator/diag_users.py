"""diag_users.py - v2.2, gap 2 of docs/GAPS_AND_FIXES.md: the diagnosis runs user by user.

Exploratory (not planned before the runs). Reads kpi.json, meta.json and windows.jsonl directly, not
through imt_report.py, so it also rechecks the table of diag_report.py.

    python3 diag_users.py --root ~/prism_v22/diag

"fast" = every packet delivered and a mean delay of at most 1.2 ms (all six one-cell users are fast).
Delays above the histogram's end (50 ms) count as 50 ms, so means are lower bounds.
"""
import argparse
import json
import os

ORDER = ["latency-1cell", "latency", "diag-noho", "diag-staticchan", "diag-lowoutage", "diag-all"]
FAST_MS = 1.2


def mean(v):
    return sum(v) / len(v)


def load(root, profile, test):
    base = os.path.join(root, profile, test, "orch")
    out = {"users": [], "changes": [], "outages": 0, "retx": []}
    for seed in sorted(os.listdir(base)):
        d = os.path.join(base, seed)
        with open(os.path.join(d, "kpi.json"), encoding="utf-8") as f:
            kpi = json.load(f)
        with open(os.path.join(d, "meta.json"), encoding="utf-8") as f:
            meta = json.load(f)
        with open(os.path.join(d, "windows.jsonl"), encoding="utf-8") as f:
            win = [json.loads(line)["URLLC-1"] for line in f if line.strip()]
        out["changes"].append(meta.get("servingCellChanges", 0))
        out["outages"] += sum(v["episodes"] for v in meta["nrOutage"].values())
        out["retx"].append(100.0 * mean([w["retx_sym_share"] for w in win if w["active"]]))
        b = kpi["binMs"]
        for u in kpi["ues"]:
            if u["slice"] != "URLLC-1" or u["dir"] != "dl":
                continue
            h = {int(k): c for k, c in u["hist"].items()}
            n = sum(h.values())
            assert n == u["delivered"], (seed, u["imsi"])
            out["users"].append({
                "seed": seed, "ue": u["imsi"], "sent": u["sent"], "delivered": n,
                "delay_sum": sum(c * (k + 0.5) * b for k, c in h.items()),
                "within": sum(c for k, c in h.items() if (k + 1) * b <= 1.0 + 1e-9),
                "over": h.get(kpi["overflowBin"], 0)})
    return out


def is_fast(u):
    return u["delivered"] == u["sent"] and u["delay_sum"] / u["delivered"] <= FAST_MS


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.expanduser("~/prism_v22/diag"))
    ap.add_argument("--profile", default="5g-fr1")
    a = ap.parse_args()
    data = {t: load(a.root, a.profile, t) for t in ORDER}
    print("| test | mean (ms) | within 1 ms | not delivered | over 50 ms | outages | cell changes per seed "
          "| airtime spent on retransmissions per seed | fast users |")
    print("|---|---|---|---|---|---|---|---|---|")
    for t, r in data.items():
        us = r["users"]
        sent, got = sum(u["sent"] for u in us), sum(u["delivered"] for u in us)
        print(f"| {t} | {sum(u['delay_sum'] for u in us) / got:.2f} "
              f"| {100.0 * sum(u['within'] for u in us) / sent:.2f} % | {100.0 * (sent - got) / sent:.2f} % "
              f"| {100.0 * sum(u['over'] for u in us) / sent:.2f} % | {r['outages']} "
              f"| {', '.join(str(c) for c in r['changes'])} | {', '.join(f'{x:.1f} %' for x in r['retx'])} "
              f"| {sum(map(is_fast, us))} of {len(us)} |")
    us = data["diag-staticchan"]["users"]
    fast = [u for u in us if is_fast(u)]
    print(f"\ndiag-staticchan, the {len(fast)} fast users: mean "
          f"{sum(u['delay_sum'] for u in fast) / sum(u['delivered'] for u in fast):.2f} ms, "
          f"{100.0 * sum(u['within'] for u in fast) / sum(u['sent'] for u in fast):.2f} % within 1 ms")
    late = sum(u["sent"] - u["within"] for u in us)
    print(f"The other {len(us) - len(fast)} have "
          f"{100.0 * sum(u['sent'] - u['within'] for u in us if not is_fast(u)) / late:.1f} % of all late or "
          f"undelivered packets:")
    for u in us:
        if not is_fast(u):
            m = f"mean {u['delay_sum'] / u['delivered']:.1f} ms" if u["delivered"] else "nothing delivered"
            print(f"- {u['seed']}, UE {u['ue']}: {m}, {100.0 * u['within'] / u['sent']:.1f} % within 1 ms")


if __name__ == "__main__":
    main()
