"""ai_report.py - judges the v2.2 AI runs by the tests fixed in v2.2-combined/AI_PREREG.md.

    python3 ai_report.py --root ~/prism_v22/runs [--out ai_report.md]

A0  model gate     held-out URLLC AUC of the outcome model >= 0.70 (models/ai/validation.json)
A1  primary        SLA violation rate (compare_seeds.violation_rate): ai_nr2 vs orch_nr2
A2  URLLC          in-contract URLLC window miss rate: ai_nr2 vs orch_nr2
A3  adaptivity     A1 metric: ai_nr2 vs fixedbo_nr2 (the best fixed URLLC back-off)
A4  no harm        eMBB served throughput: ai_nr2 not more than 2 % below orch_nr2
A5  safety         every ai_nr2 run: 0 rule violations, 0 AI faults, decision time p99 <= 10 ms

A1-A3 use the v1.1 / v2.2 rule in each scenario: "improves" only if the 95 % Student-t interval of
the paired difference over the 8 seeds lies entirely below zero. Nothing here is tuned to the results.
"""
import argparse
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from combined_report import seeds_of        # noqa: E402
from compare_seeds import T95, WARMUP_S, violation_rate, wilcoxon_exact   # noqa: E402
import combined_campaign as cc              # noqa: E402

SEEDS_NEEDED = 8
EMBB = ("eMBB-1", "eMBB-2")


def urllc_miss_rate(path):
    miss = n = 0
    with open(path) as f:
        for line in f:
            if not line.strip():
                continue
            w = json.loads(line)
            u = w.get("URLLC-1")
            if w["t_s"] <= WARMUP_S or not u or not u.get("active") or not u.get("in_contract"):
                continue
            n += 1
            miss += not (u["lat_ok"] and u["rel_ok"])
    return 100.0 * miss / max(1, n)


def embb_served_mbps(path):
    tot = n = 0
    with open(path) as f:
        for line in f:
            if not line.strip():
                continue
            w = json.loads(line)
            if w["t_s"] <= WARMUP_S:
                continue
            n += 1
            tot += sum((w.get(s) or {}).get("served_mbps", 0.0) for s in EMBB)
    return tot / max(1, n)


def paired(root, scenario, a, b, metric, relative=False):
    ra = {s: metric(os.path.join(p, "windows.jsonl")) for s, p in seeds_of(root, scenario, a).items()}
    rb = {s: metric(os.path.join(p, "windows.jsonl")) for s, p in seeds_of(root, scenario, b).items()}
    seeds = sorted(set(ra) & set(rb) & set(cc.SEEDS_EVAL))
    res = {"seeds": seeds, a: [ra[s] for s in seeds], b: [rb[s] for s in seeds]}
    if len(seeds) < 2:
        res["verdict"] = "incomplete"
        return res
    d = [(ra[s] - rb[s]) / rb[s] * 100.0 if relative else ra[s] - rb[s] for s in seeds]
    n = len(d)
    md = sum(d) / n
    sd = math.sqrt(sum((x - md) ** 2 for x in d) / (n - 1))
    half = T95[min(n - 1, 30) - 1] * sd / math.sqrt(n)
    res.update({"mean_diff": md, "ci95": [md - half, md + half], "wilcoxon_p": wilcoxon_exact(d),
                "better": sum(x < 0 for x in d), "worse": sum(x > 0 for x in d)})
    res["verdict"] = "improves" if md + half < 0 else ("worse" if md - half > 0 else "no significant difference")
    if len(seeds) < SEEDS_NEEDED:
        res["verdict"] = "incomplete (" + res["verdict"] + f" on {len(seeds)} seeds)"
    return res


def a0():
    try:
        info = cc.ai_policy_info()
    except (OSError, KeyError, ValueError) as e:
        return {"met": False, "note": f"no trained policy ({e})"}
    return {"met": not info["problems"], "urllc_auc": info.get("a0_urllc_auc"), "problems": info["problems"],
            "policy_sha256": info["sha256"], "best_fixed_backoff": info["best_fixed_backoff"]}


def improvement_test(root, a, b, metric):
    per = {sc: paired(root, sc, a, b, metric) for sc in ("in_contract", "stress")}
    v = [per[sc]["verdict"] for sc in per]
    met = None if any(x.startswith("incomplete") for x in v) else all(x == "improves" for x in v)
    return {"per_scenario": per, "met": met, "partly": any(x == "improves" for x in v)}


def no_harm(root):
    per = {sc: paired(root, sc, "ai_nr2", "orch_nr2", embb_served_mbps, relative=True)
           for sc in ("in_contract", "stress")}
    met = None
    if all(len(r["seeds"]) >= SEEDS_NEEDED for r in per.values()):
        met = all(r["ci95"][0] >= -2.0 for r in per.values())
    return {"per_scenario": per, "met": met, "rule": "lower end of the 95 % interval of the relative change >= -2 %"}


def safety(root):
    rows, ok = [], True
    for sc in ("in_contract", "stress"):
        for s, p in seeds_of(root, sc, "ai_nr2").items():
            try:
                with open(os.path.join(p, "orchestrator.json")) as f:
                    o = json.load(f)
            except (OSError, ValueError):
                ok = False
                continue
            r = {"run": f"{sc}/seed{s}", "rule_violations": o["audit"]["rule_violations"],
                 "ai_faults": (o.get("ai") or {}).get("faults"),
                 "decision_p99_ms": o["decision_time_ms"]["p99"]}
            r["ok"] = r["rule_violations"] == 0 and r["ai_faults"] == 0 and r["decision_p99_ms"] <= 10.0
            ok &= r["ok"]
            rows.append(r)
    return {"runs": rows, "met": (ok if len(rows) >= 2 * SEEDS_NEEDED else None)}


def fmt(x, d=3):
    return "-" if x is None else (f"{x:.{d}f}" if isinstance(x, float) else str(x))


def to_md(R):
    L = ["# PRISM v2.2 AI - results of the pre-registered tests", "",
         "Tests and rules: `v2.2-combined/AI_PREREG.md` (fixed before any AI run).", ""]
    a = R["A0"]
    L += [f"**A0 model gate:** {'met' if a['met'] else 'NOT met'} (held-out URLLC AUC {fmt(a.get('urllc_auc'))})"
          + ("" if not a.get("problems") else " - " + "; ".join(a["problems"])), ""]
    for key, title in (("A1", "A1 SLA violation rate (%), AI vs rules"),
                       ("A2", "A2 in-contract URLLC miss rate (%), AI vs rules"),
                       ("A3", "A3 SLA violation rate (%), AI vs best fixed back-off")):
        t = R[key]
        L += [f"## {title}", "", "| scenario | seeds | mean AI | mean other | mean diff | 95 % interval | better/worse | verdict |",
              "|---|---|---|---|---|---|---|---|"]
        for sc, r in t["per_scenario"].items():
            vals = list(r.values())
            ma = sum(vals[1]) / len(vals[1]) if vals[1] else None
            mb = sum(vals[2]) / len(vals[2]) if vals[2] else None
            ci = r.get("ci95")
            L.append(f"| {sc} | {len(r['seeds'])} | {fmt(ma)} | {fmt(mb)} | {fmt(r.get('mean_diff'))} | "
                     f"{'-' if not ci else f'[{ci[0]:.3f}, {ci[1]:.3f}]'} | {r.get('better', '-')}/{r.get('worse', '-')} | {r['verdict']} |")
        L += ["", f"**{key}: {'incomplete' if t['met'] is None else ('met' if t['met'] else ('partly met' if t['partly'] else 'not met'))}**", ""]
    t = R["A4"]
    L += ["## A4 eMBB served throughput, relative change AI vs rules (%)", ""]
    for sc, r in t["per_scenario"].items():
        ci = r.get("ci95")
        L.append(f"- {sc}: mean {fmt(r.get('mean_diff'), 2)} %, 95 % interval "
                 f"{'-' if not ci else f'[{ci[0]:.2f}, {ci[1]:.2f}]'} ({len(r['seeds'])} seeds)")
    L += ["", f"**A4: {'incomplete' if t['met'] is None else ('met' if t['met'] else 'not met')}** ({t['rule']})", ""]
    t = R["A5"]
    bad = [r for r in t["runs"] if not r["ok"]]
    L += ["## A5 safety", "", f"{len(t['runs'])} AI runs, {len(bad)} failing the rule (every run: 0 rule violations, "
          "0 AI faults, decision time p99 <= 10 ms)", "",
          "| run | rule violations | AI faults | decision p99 (ms) | ok |", "|---|---|---|---|---|"]
    L += [f"| {r['run']} | {r['rule_violations']} | {r['ai_faults']} | {fmt(r['decision_p99_ms'], 2)} | "
          f"{'yes' if r['ok'] else 'NO'} |" for r in t["runs"]]
    L += ["", f"**A5: {'incomplete' if t['met'] is None else ('met' if t['met'] else 'not met')}**", ""]
    improves = bool(R["A1"]["met"] and R["A4"]["met"] and R["A5"]["met"])
    claim = ("The AI decision-maker improves on the rule-based orchestrator" if improves else
             "No claim that the AI improves on the rules (A1, A4 and A5 are all needed)")
    # AI_PREREG.md: "its gain comes from adapting URLLC protection" only if A3 is met as well
    L += ["## Conclusion", "", claim + ("; and its gain comes from adapting the URLLC protection (A3)."
                                         if improves and R["A3"]["met"] else "."), ""]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.expanduser("~/prism_v22/runs"))
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    R = {"A0": a0(),
         "A1": improvement_test(a.root, "ai_nr2", "orch_nr2", violation_rate),
         "A2": improvement_test(a.root, "ai_nr2", "orch_nr2", urllc_miss_rate),
         "A3": improvement_test(a.root, "ai_nr2", "fixedbo_nr2", violation_rate),
         "A4": no_harm(a.root), "A5": safety(a.root)}
    md = to_md(R)
    print(md)
    if a.out:
        with open(a.out, "w") as f:
            f.write(md)
        with open(os.path.splitext(a.out)[0] + ".json", "w") as f:
            json.dump(R, f, indent=1)


if __name__ == "__main__":
    main()
