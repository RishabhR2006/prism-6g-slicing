"""
compare_seeds.py — v1.1: is the forecast-driven orchestrator better than the reactive one?

    python compare_seeds.py <runs dir> [--a orch] [--b orch_reactive] [--md out.md]

<runs dir>/<scenario>/<policy>/seed<N>/windows.jsonl, as written by ns3_run_all.py.
Per run: SLA violation rate = share of active slice-windows (after the 1 s warm-up) in which a
slice missed throughput, latency or reliability. This is exactly ns3_report.efficiency(); the
v1 reference runs reproduce NS3_REFERENCE_RESULTS.md (0.93 / 1.14 / 1.47 / 1.18 %).
Per scenario, over the seeds both policies share:
  - mean of each policy, and the paired difference a - b with a 95 % t-interval
  - exact two-sided Wilcoxon signed-rank p-value (all 2^n sign patterns enumerated)
  - how many seeds a was better / worse / tied
The criterion is decided in advance: "a improves on b" only if the 95 % interval of a - b lies
entirely below zero. Otherwise the result is "no significant difference" or "worse".
"""
import argparse
import itertools
import json
import math
import os

# two-sided 95 % Student-t critical values, df = 1..30 (scipy.stats.t.ppf(0.975, df), 6 d.p.)
T95 = [12.706205, 4.302653, 3.182446, 2.776445, 2.570582, 2.446912, 2.364624, 2.306004,
       2.262157, 2.228139, 2.200985, 2.178813, 2.160369, 2.144787, 2.131450, 2.119905, 2.109816,
       2.100922, 2.093024, 2.085963, 2.079614, 2.073873, 2.068658, 2.063899, 2.059539, 2.055529,
       2.051831, 2.048407, 2.045230, 2.042272]


WARMUP_S = 1.0  # same warm-up cut as ns3_report.py (load_run) and validate_checklist.py
NAMES = ["URLLC-1", "eMBB-1", "MIoT-1", "eMBB-2"]  # same slices as ns3_report.efficiency()


def violation_rate(path):
    viol = act = 0
    with open(path) as f:
        for line in f:
            if not line.strip():
                continue
            w = json.loads(line)
            if w["t_s"] <= WARMUP_S:
                continue
            for name in NAMES:
                x = w.get(name)
                if not x or not x.get("active"):
                    continue
                act += 1
                viol += not (x["tput_ok"] and x["lat_ok"] and x["rel_ok"])
    return 100.0 * viol / max(1, act)


def rates(root, scenario, policy):
    d = os.path.join(root, scenario, policy)
    out = {}
    if os.path.isdir(d):
        for s in os.listdir(d):
            p = os.path.join(d, s, "windows.jsonl")
            if s.startswith("seed") and os.path.isfile(p) and os.path.getsize(p) > 0:
                out[int(s[4:])] = violation_rate(p)
    return out


def wilcoxon_exact(diffs):
    d = [x for x in diffs if abs(x) > 1e-12]
    n = len(d)
    if n == 0:
        return 1.0
    order = sorted(range(n), key=lambda i: abs(d[i]))
    ranks = [0.0] * n
    i = 0
    while i < n:  # average ranks for ties
        j = i
        while j + 1 < n and abs(abs(d[order[j + 1]]) - abs(d[order[i]])) < 1e-12:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    w_obs = sum(r for r, x in zip(ranks, d) if x > 0)
    mean = sum(ranks) / 2
    dev_obs = abs(w_obs - mean)
    hits = sum(1 for signs in itertools.product((0, 1), repeat=n)
               if abs(sum(r for r, s in zip(ranks, signs) if s) - mean) >= dev_obs - 1e-12)
    return hits / 2 ** n


def compare(root, a, b):
    res = {}
    for sc in ("in_contract", "stress"):
        ra, rb = rates(root, sc, a), rates(root, sc, b)
        seeds = sorted(set(ra) & set(rb))
        if len(seeds) < 2:
            res[sc] = {"seeds": seeds, "note": "fewer than 2 shared seeds"}
            continue
        diffs = [ra[s] - rb[s] for s in seeds]
        n = len(diffs)
        md = sum(diffs) / n
        sd = math.sqrt(sum((x - md) ** 2 for x in diffs) / (n - 1))
        half = T95[min(n - 1, 30) - 1] * sd / math.sqrt(n)
        lo, hi = md - half, md + half
        verdict = "improves" if hi < 0 else ("worse" if lo > 0 else "no significant difference")
        res[sc] = {"seeds": seeds, a: [round(ra[s], 3) for s in seeds], b: [round(rb[s], 3) for s in seeds],
                   f"mean_{a}": sum(ra[s] for s in seeds) / n, f"mean_{b}": sum(rb[s] for s in seeds) / n,
                   "mean_diff": md, "ci95": [lo, hi], "wilcoxon_p": wilcoxon_exact(diffs),
                   "better": sum(x < 0 for x in diffs), "worse": sum(x > 0 for x in diffs),
                   "tied": sum(x == 0 for x in diffs), "verdict": verdict}
    return res


def to_md(res, a, b):
    lines = [f"| Scenario | seeds | {a} mean | {b} mean | difference ({a} − {b}) | 95 % interval | Wilcoxon p | {a} better / worse | verdict |",
             "|---|---|---|---|---|---|---|---|---|"]
    for sc, r in res.items():
        if "verdict" not in r:
            lines.append(f"| {sc} | {r['seeds']} | – | – | – | – | – | – | {r['note']} |")
            continue
        lines.append(f"| {sc} | {len(r['seeds'])} | {r[f'mean_{a}']:.2f} % | {r[f'mean_{b}']:.2f} % | "
                     f"{r['mean_diff']:+.2f} pp | [{r['ci95'][0]:+.2f}, {r['ci95'][1]:+.2f}] | {r['wilcoxon_p']:.3f} | "
                     f"{r['better']} / {r['worse']} | **{r['verdict']}** |")
    return "\n".join(lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("runs")
    ap.add_argument("--a", default="orch")
    ap.add_argument("--b", default="orch_reactive")
    ap.add_argument("--md", default="")
    ap.add_argument("--json", default="")
    o = ap.parse_args()
    r = compare(o.runs, o.a, o.b)
    print(to_md(r, o.a, o.b))
    for sc, x in r.items():
        print(sc, {k: v for k, v in x.items() if k in (o.a, o.b, "seeds")})
    if o.md:
        with open(o.md, "w", encoding="utf-8") as f:
            f.write(to_md(r, o.a, o.b) + "\n")
    if o.json:
        with open(o.json, "w") as f:
            json.dump(r, f, indent=1)
