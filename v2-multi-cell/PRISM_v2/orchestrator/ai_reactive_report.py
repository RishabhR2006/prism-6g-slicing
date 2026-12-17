"""ai_reactive_report.py - judges the AI against the reactive orchestrator by the rules fixed in
v2.2-combined/AI_REACTIVE_PREREG.md (milestone 8: "SLA violations lower than reactive").

    python3 ai_reactive_report.py --root ~/prism_v22/runs [--out ../../../v2.2-combined/AI_REACTIVE_RESULTS.md]

R1  primary   SLA violation rate (compare_seeds.violation_rate): ai_nr2 vs reactive_nr2
R2  URLLC     in-contract URLLC window miss rate: ai_nr2 vs reactive_nr2
R3  no harm   eMBB served throughput: ai_nr2 not more than 2 % below reactive_nr2

Seeds 21-28, both scenarios, paired by seed. "Improves" only if the 95 % Student-t interval of the
paired difference over the 8 seeds lies entirely below zero (the v1.1 / v2.2 rule). The ai_nr2 runs
are those of ai_eval, reused as AI_REACTIVE_PREREG.md states. Nothing here is tuned to the results.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ai_report import SEEDS_NEEDED, embb_served_mbps, paired, urllc_miss_rate        # noqa: E402
from compare_seeds import violation_rate                                            # noqa: E402

A, B = "ai_nr2", "reactive_nr2"
SCENARIOS = ("in_contract", "stress")


def improvement(root, metric):
    per = {sc: paired(root, sc, A, B, metric) for sc in SCENARIOS}
    v = [per[sc]["verdict"] for sc in SCENARIOS]
    met = None if any(x.startswith("incomplete") for x in v) else all(x == "improves" for x in v)
    return {"per_scenario": per, "met": met, "partly": any(x == "improves" for x in v)}


def no_harm(root):
    per = {sc: paired(root, sc, A, B, embb_served_mbps, relative=True) for sc in SCENARIOS}
    met = None
    if all(len(r["seeds"]) >= SEEDS_NEEDED for r in per.values()):
        met = all(r["ci95"][0] >= -2.0 for r in per.values())
    return {"per_scenario": per, "met": met}


def milestone(R):
    """Milestone 8 verdict as AI_REACTIVE_PREREG.md defines it."""
    if R["R1"]["met"] is None or R["R3"]["met"] is None:
        return "incomplete"
    if R["R1"]["met"] and R["R3"]["met"]:
        return "met"
    if R["R1"]["partly"] and R["R3"]["met"]:
        return "partly met"
    return "not met"


def word(t):
    return "incomplete" if t["met"] is None else ("met" if t["met"] else ("partly met" if t.get("partly") else "not met"))


def to_md(R):
    L = ["# PRISM v2.2 - the AI vs the reactive orchestrator (milestone 8)", "",
         "Rules: `AI_REACTIVE_PREREG.md`, fixed and uploaded before any `reactive_nr2` run. "
         "AI = `ai_nr2` (the ai_eval runs, reused); reactive = `reactive_nr2` (the rules without forecasting, "
         "otherwise identical to `orch_nr2`). Seeds 21-28, paired by seed.", ""]
    for key, title in (("R1", "SLA violation rate (%), AI vs reactive"),
                       ("R2", "in-contract URLLC miss rate (%), AI vs reactive")):
        L += [f"## {key} {title}", "",
              "| scenario | seeds | mean AI | mean reactive | mean diff | 95 % interval | better/worse | verdict |",
              "|---|---|---|---|---|---|---|---|"]
        for sc in SCENARIOS:
            r = R[key]["per_scenario"][sc]
            if "ci95" not in r:
                L.append(f"| {sc} | {len(r['seeds'])} | | | | | | {r['verdict']} |")
                continue
            ma, mb = sum(r[A]) / len(r[A]), sum(r[B]) / len(r[B])
            L.append(f"| {sc} | {len(r['seeds'])} | {ma:.3f} | {mb:.3f} | {r['mean_diff']:.3f} | "
                     f"[{r['ci95'][0]:.3f}, {r['ci95'][1]:.3f}] | {r['better']}/{r['worse']} | {r['verdict']} |")
        L += ["", f"**{key}: {word(R[key])}**", ""]
    L += ["## R3 eMBB served throughput, relative change AI vs reactive (%)", ""]
    for sc in SCENARIOS:
        r = R["R3"]["per_scenario"][sc]
        L.append(f"- {sc}: " + (f"mean {r['mean_diff']:.2f} %, 95 % interval [{r['ci95'][0]:.2f}, {r['ci95'][1]:.2f}] "
                                f"({len(r['seeds'])} seeds)" if "ci95" in r else r["verdict"]))
    L += ["", f"**R3: {'incomplete' if R['R3']['met'] is None else ('met' if R['R3']['met'] else 'not met')}** "
          "(lower end of the 95 % interval of the relative change >= -2 %)", "",
          "## Milestone 8: SLA violations lower than reactive", "",
          f"**{milestone(R)}** (met = R1 met in both scenarios and R3 met; partly met = R1 in one scenario and R3 met).",
          "", "The AI runs are the ai_eval runs, so the safety result A5 in `AI_RESULTS.md` (decision p99 above "
          "10 ms in 5 of 16 runs) applies to them unchanged; this test does not judge it again.", ""]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.expanduser("~/prism_v22/runs"))
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    R = {"R1": improvement(a.root, violation_rate), "R2": improvement(a.root, urllc_miss_rate),
         "R3": no_harm(a.root)}
    R["milestone_8"] = milestone(R)
    md = to_md(R)
    print(md)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(md)
        with open(os.path.splitext(a.out)[0] + ".json", "w") as f:
            json.dump(R, f, indent=1)


if __name__ == "__main__":
    main()
