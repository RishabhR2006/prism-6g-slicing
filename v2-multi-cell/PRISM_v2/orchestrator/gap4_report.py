"""gap4_report.py - Ishaan's gap 4 (URLLC 99.999 % of packets within 1 ms, rare long stalls), judged by
the rules fixed in v2.2-combined/GAP4_PREREG.md.

    python3 gap4_report.py --root ~/prism_v22/runs [--out ../../../v2.2-combined/GAP4_RESULTS.md]

Baseline: orch_nr2 (the rules, AM RLC, 0.25 ms slots; the ai_eval runs, reused). Variants:
orch_um_nr2 (unacknowledged-mode RLC) and orch_nr3 (0.125 ms slots). Seeds 21-28, both scenarios.

G1  URLLC packets late or lost (%, 100 x (1 - share within 1 ms), lost packets count as late):
    variant vs baseline, paired by seed; "improves" only if the 95 % interval lies entirely below zero
G2  the 5G target: pooled share within 1 ms >= 99.999 % over the 8 runs of a scenario
G3  long stalls: URLLC packets delivered 100 ms or more after they were sent, and packets lost (reported)
G4  no harm: SLA violation rate not significantly worse than the baseline, and eMBB served throughput
    not more than 2 % below it (lower end of the 95 % interval), in both scenarios
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ai_report import SEEDS_NEEDED, embb_served_mbps, paired     # noqa: E402
from combined_report import seeds_of, share_within              # noqa: E402
from compare_seeds import violation_rate                        # noqa: E402
import combined_campaign as cc                                  # noqa: E402

BASE = "orch_nr2"
VARIANTS = {"orch_um_nr2": "UM RLC", "orch_nr3": "0.125 ms slots"}
SCENARIOS = ("in_contract", "stress")
TARGET = 1 - 1e-5


def totals(run_dir):
    with open(os.path.join(run_dir, "totals.json")) as f:
        return json.load(f)


def late_pct(windows_path):
    """Metric for ai_report.paired (it passes the run's windows.jsonl path)."""
    v, _ = share_within(totals(os.path.dirname(windows_path)), "URLLC-1", 1.0)
    return 100.0 * (1.0 - v)


def run_set(root, sc, cfg):
    runs = {s: p for s, p in seeds_of(root, sc, cfg).items() if s in cc.SEEDS_EVAL}
    ok = sent = stalls = lost = 0
    for p in runs.values():
        t = totals(p)
        v, n = share_within(t, "URLLC-1", 1.0)
        u = t["URLLC-1"]
        ok += v * n
        sent += n
        stalls += u["packets_delivered"] - sum(u["delay_hist_quarter_ms_first_400"])
        lost += u["packets_lost"]
    return {"runs": len(runs), "share": ok / sent if sent else None, "stalls_100ms": stalls, "lost": lost}


def judge(root):
    R = {"base": {sc: run_set(root, sc, BASE) for sc in SCENARIOS}, "variants": {}}
    for var in VARIANTS:
        g1 = {sc: paired(root, sc, var, BASE, late_pct) for sc in SCENARIOS}
        sets = {sc: run_set(root, sc, var) for sc in SCENARIOS}
        viol = {sc: paired(root, sc, var, BASE, violation_rate) for sc in SCENARIOS}
        embb = {sc: paired(root, sc, var, BASE, embb_served_mbps, relative=True) for sc in SCENARIOS}
        complete = all(len(g1[sc]["seeds"]) >= SEEDS_NEEDED and sets[sc]["runs"] >= SEEDS_NEEDED
                       for sc in SCENARIOS)
        v = {
            "G1": {"per_scenario": g1,
                   "met": all(g1[sc]["verdict"] == "improves" for sc in SCENARIOS) if complete else None,
                   "partly": any(g1[sc]["verdict"] == "improves" for sc in SCENARIOS)},
            "G2": {"per_scenario": sets,
                   "met": all(sets[sc]["share"] >= TARGET for sc in SCENARIOS) if complete else None},
            "G4": {"violation_rate": viol, "embb": embb,
                   "met": (all(viol[sc]["verdict"] != "worse" and embb[sc]["ci95"][0] >= -2.0 for sc in SCENARIOS)
                           if complete else None)},
        }
        v["verdict"] = verdict(v)
        R["variants"][var] = v
    return R


def verdict(v):
    if v["G1"]["met"] is None:
        return "incomplete"
    if not v["G4"]["met"]:
        return "harms the other services or the SLA (G4 not met)"
    if v["G2"]["met"]:
        return "reaches the 5G target (99.999 % within 1 ms) without harm"
    if v["G1"]["met"]:
        return "improves URLLC within 1 ms in both scenarios, but below the 5G target"
    if v["G1"]["partly"]:
        return "improves URLLC within 1 ms in one scenario only, below the 5G target"
    return "no improvement"


def pct(x, d=5):
    return "-" if x is None else f"{100 * x:.{d}f} %"


def to_md(R):
    L = ["# PRISM v2.2 - Ishaan's gap 4: URLLC 99.999 % within 1 ms", "",
         "Rules: `GAP4_PREREG.md`, fixed and uploaded before any `orch_um_nr2` or `orch_nr3` run on these seeds. "
         "Baseline `orch_nr2` = the ai_eval rule runs (reused). Seeds 21-28.", "",
         "## Packets within 1 ms and long stalls (all runs of each set)", "",
         "| scenario | configuration | runs | URLLC within 1 ms (lost = late) | delivered >= 100 ms late | lost |",
         "|---|---|---|---|---|---|"]
    for sc in SCENARIOS:
        rows = [("rules (AM RLC, 0.25 ms slots)", R["base"][sc])]
        rows += [(VARIANTS[v], R["variants"][v]["G2"]["per_scenario"][sc]) for v in VARIANTS]
        for name, x in rows:
            L.append(f"| {sc} | {name} | {x['runs']} | {pct(x['share'])} | {x['stalls_100ms']} | {x['lost']} |")
    L += ["", "5G target (ITU-R M.2410): 99.999 % of packets within 1 ms. Every packet of the loaded 120 s "
          "storyline counts.", ""]
    for var, name in VARIANTS.items():
        v = R["variants"][var]
        L += [f"## {name} (`{var}`) vs the rules", "",
              "| scenario | G1 late or lost, mean variant | mean rules | mean diff | 95 % interval | better/worse | verdict |",
              "|---|---|---|---|---|---|---|"]
        for sc in SCENARIOS:
            r = v["G1"]["per_scenario"][sc]
            if "ci95" not in r:
                L.append(f"| {sc} | | | | | | {r['verdict']} |")
                continue
            ma, mb = sum(r[var]) / len(r[var]), sum(r[BASE]) / len(r[BASE])
            L.append(f"| {sc} | {ma:.4f} % | {mb:.4f} % | {r['mean_diff']:+.4f} | "
                     f"[{r['ci95'][0]:+.4f}, {r['ci95'][1]:+.4f}] | {r['better']}/{r['worse']} | {r['verdict']} |")
        L += [""]
        for sc in SCENARIOS:
            vr, eb = v["G4"]["violation_rate"][sc], v["G4"]["embb"][sc]
            if "ci95" in vr and "ci95" in eb:
                L.append(f"- G4 {sc}: SLA violation rate diff {vr['mean_diff']:+.3f} "
                         f"[{vr['ci95'][0]:+.3f}, {vr['ci95'][1]:+.3f}] ({vr['verdict']}); eMBB throughput "
                         f"{eb['mean_diff']:+.2f} % [{eb['ci95'][0]:+.2f}, {eb['ci95'][1]:+.2f}]")
        word = lambda m: "incomplete" if m is None else ("met" if m else "not met")  # noqa: E731
        L += ["", f"G1 {word(v['G1']['met'])}{' (partly)' if v['G1']['met'] is False and v['G1']['partly'] else ''}; "
              f"G2 {word(v['G2']['met'])}; G4 {word(v['G4']['met'])}.", "",
              f"**Verdict: {v['verdict']}**", ""]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.expanduser("~/prism_v22/runs"))
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    R = judge(a.root)
    md = to_md(R)
    print(md)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(md)
        with open(os.path.splitext(a.out)[0] + ".json", "w") as f:
            json.dump(R, f, indent=1)


if __name__ == "__main__":
    main()
