"""ai_explain.py - EXPLORATORY look at the v2.2 AI evaluation runs (not pre-registered).

    python3 ai_explain.py --root ~/prism_v22/runs [--out ../../../v2.2-combined/AI_EXPLORATORY.md]

The tests A0-A5 in v2.2-combined/AI_PREREG.md, judged by ai_report.py, are the only results of the
AI evaluation. This script asks why those results came out as they did. It was written after the
interim looks and the final results, so nothing here is a test and nothing here supports a claim;
it only suggests what a later, separately pre-registered version could test. It reads the runs and
changes nothing.

E1  the rules locked to the best fixed URLLC back-off (fixedbo_nr2) against the normal rules
    (orch_nr2), with the A1 and A2 metrics and the same paired 95 % interval
E2  violating slice-windows by slice and by missed KPI, summed over the evaluation seeds
E3  URLLC throughput misses by the URLLC MCS back-off in force in that window
E4  share of URLLC packets delivered within 1 ms, per run (lost packets count as late)
E5  decision time: the whole control period and the AI's own part
"""
import argparse
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ai_report import fmt, paired, urllc_miss_rate          # noqa: E402
from combined_report import seeds_of, share_within          # noqa: E402
from compare_seeds import NAMES, WARMUP_S, violation_rate   # noqa: E402
import combined_campaign as cc                              # noqa: E402

SCENARIOS = ("in_contract", "stress")
CONFIGS = ("ai_nr2", "orch_nr2", "fixedbo_nr2")
LABEL = {"ai_nr2": "AI", "orch_nr2": "rules", "fixedbo_nr2": "rules, fixed back-off"}
KPIS = ("tput_ok", "lat_ok", "rel_ok")


def windows(path):
    with open(os.path.join(path, "windows.jsonl")) as f:
        for line in f:
            if line.strip():
                w = json.loads(line)
                if w["t_s"] > WARMUP_S:
                    yield w


def eval_runs(root, scenario, config):
    return {s: p for s, p in seeds_of(root, scenario, config).items() if s in cc.SEEDS_EVAL}


def e1(root):
    rows = []
    for metric_name, metric in (("SLA violation rate (A1 metric)", violation_rate),
                                ("in-contract URLLC miss rate (A2 metric)", urllc_miss_rate)):
        for a, b in (("fixedbo_nr2", "orch_nr2"), ("ai_nr2", "fixedbo_nr2")):
            for sc in SCENARIOS:
                r = paired(root, sc, a, b, metric)
                rows.append({"metric": metric_name, "a": a, "b": b, "scenario": sc, **r})
    return rows


def e2(root):
    out = {}
    for sc in SCENARIOS:
        for cfg in CONFIGS:
            viol, kind, ctr = collections.Counter(), collections.Counter(), collections.Counter()
            for p in eval_runs(root, sc, cfg).values():
                for w in windows(p):
                    for n in NAMES:
                        x = w.get(n)
                        if not x or not x.get("active"):
                            continue
                        if not (x["tput_ok"] and x["lat_ok"] and x["rel_ok"]):
                            viol[n] += 1
                            for k in KPIS:
                                kind[n, k] += not x[k]
                            if n == "URLLC-1":
                                ctr["in contract" if x.get("in_contract") else "over contract"] += 1
            out[sc, cfg] = {"viol": viol, "kind": kind, "urllc_contract": ctr,
                            "runs": len(eval_runs(root, sc, cfg))}
    return out


def e3(root):
    out = {}
    for sc in SCENARIOS:
        for cfg in CONFIGS:
            n, miss = collections.Counter(), collections.Counter()
            for p in eval_runs(root, sc, cfg).values():
                for w in windows(p):
                    u = w.get("URLLC-1")
                    if not u or not u.get("active"):
                        continue
                    b = u.get("mcs_backoff")
                    n[b] += 1
                    miss[b] += not u["tput_ok"]
            out[sc, cfg] = {"windows": n, "misses": miss}
    return out


def e4(root):
    out = {}
    for sc in SCENARIOS:
        for cfg in CONFIGS:
            per = {}
            for s, p in eval_runs(root, sc, cfg).items():
                try:
                    with open(os.path.join(p, "totals.json")) as f:
                        v, _ = share_within(json.load(f), "URLLC-1", 1.0)
                except (OSError, ValueError):
                    v = None
                per[s] = v
            out[sc, cfg] = per
    return out


def e5(root):
    out = {}
    for sc in SCENARIOS:
        for cfg in CONFIGS:
            rows = []
            for p in eval_runs(root, sc, cfg).values():
                with open(os.path.join(p, "orchestrator.json")) as f:
                    o = json.load(f)
                ai = o.get("ai") or {}
                rows.append((o["decision_time_ms"]["mean"], o["decision_time_ms"]["p99"],
                             ai.get("decide_ms_mean"), ai.get("decide_ms_p99")))
            out[sc, cfg] = rows
    return out


def span(vals, d=2):
    vals = [v for v in vals if v is not None]
    return "-" if not vals else f"{min(vals):.{d}f}-{max(vals):.{d}f}"


def to_md(root):
    L = ["# PRISM v2.2 AI - exploratory analysis (NOT pre-registered)", "",
         "The results of the AI evaluation are the pre-registered tests in `AI_RESULTS.md` "
         "(rules in `AI_PREREG.md`). This file was written after those results were known. It looks for "
         "reasons and makes no claim; anything it suggests needs a new, separately pre-registered test.", "",
         "Runs: the 48 evaluation runs (seeds 21-28, both scenarios; AI = `ai_nr2`, rules = `orch_nr2`, "
         "rules with the URLLC back-off fixed at the best value from the training data = `fixedbo_nr2`).", ""]

    L += ["## E1 Is a fixed, more cautious URLLC setting enough?", "",
          "Same paired 95 % interval as the tests (negative = the first configuration has fewer misses).", "",
          "| metric | comparison | scenario | mean first | mean second | mean diff | 95 % interval | better/worse |",
          "|---|---|---|---|---|---|---|---|"]
    for r in e1(root):
        if "ci95" not in r:
            L.append(f"| {r['metric']} | {LABEL[r['a']]} vs {LABEL[r['b']]} | {r['scenario']} | | | | "
                     f"{r['verdict']} | |")
            continue
        ma, mb = (sum(r[r[k]]) / len(r[r[k]]) for k in ("a", "b"))
        L.append(f"| {r['metric']} | {LABEL[r['a']]} vs {LABEL[r['b']]} | {r['scenario']} | {ma:.3f} | {mb:.3f} | "
                 f"{r['mean_diff']:+.3f} | [{r['ci95'][0]:+.3f}, {r['ci95'][1]:+.3f}] | {r['better']}/{r['worse']} |")
    L += [""]

    E2 = e2(root)
    L += ["## E2 Where the misses are", "",
          "Violating slice-windows summed over the 8 seeds; in brackets the windows that missed throughput / "
          "latency / reliability (a window can miss more than one).", "",
          "| scenario | slice | " + " | ".join(LABEL[c] for c in CONFIGS) + " |", "|---|---|" + "---|" * len(CONFIGS)]
    for sc in SCENARIOS:
        tot = [sum(E2[sc, c]["viol"].values()) for c in CONFIGS]
        L.append(f"| {sc} | all slices | " + " | ".join(str(t) for t in tot) + " |")
        for n in NAMES:
            cells = []
            for c in CONFIGS:
                k = E2[sc, c]["kind"]
                cells.append(f"{E2[sc, c]['viol'][n]} ({k[n, 'tput_ok']} / {k[n, 'lat_ok']} / {k[n, 'rel_ok']})")
            L.append(f"| {sc} | {n} | " + " | ".join(cells) + " |")
        for part in ("in contract", "over contract"):
            L.append(f"| {sc} | URLLC-1 misses {part} | " +
                     " | ".join(str(E2[sc, c]["urllc_contract"][part]) for c in CONFIGS) + " |")
    L += [""]

    E3 = e3(root)
    L += ["## E3 URLLC throughput misses by the URLLC MCS back-off in force", "",
          "A URLLC window misses throughput when data is still waiting at its end and less than 95 % of "
          "the guaranteed rate was served (`slice-registry.cc`).", "",
          "| scenario | configuration | back-off | windows | throughput misses | share |", "|---|---|---|---|---|---|"]
    for sc in SCENARIOS:
        for c in CONFIGS:
            d = E3[sc, c]
            for b in sorted(d["windows"], key=lambda x: (x is None, x)):
                n, m = d["windows"][b], d["misses"][b]
                L.append(f"| {sc} | {LABEL[c]} | {fmt(b)} | {n} | {m} | {100.0 * m / max(1, n):.2f} % |")
    L += [""]

    E4 = e4(root)
    L += ["## E4 URLLC packets delivered within 1 ms, per run", "",
          "Share of all URLLC packets sent (lost packets count as late), seeds 21-28 in order.", "",
          "| scenario | configuration | per run (%) | worst run |", "|---|---|---|---|"]
    for sc in SCENARIOS:
        for c in CONFIGS:
            per = E4[sc, c]
            vals = [per[s] for s in sorted(per)]
            ok = [v for v in vals if v is not None]
            L.append(f"| {sc} | {LABEL[c]} | " + ", ".join("-" if v is None else f"{100 * v:.3f}" for v in vals) +
                     f" | {'-' if not ok else f'{100 * min(ok):.3f} %'} |")
    L += [""]

    E5 = e5(root)
    L += ["## E5 Decision time per control period (ms; range over the runs)", "",
          "The A5 rule is on the whole period's p99. In the AI runs the whole period includes the rules "
          "and the bridge as well as the AI.", "",
          "| scenario | configuration | mean, whole period | p99, whole period | mean, AI part | p99, AI part |",
          "|---|---|---|---|---|---|"]
    for sc in SCENARIOS:
        for c in CONFIGS:
            rows = E5[sc, c]
            L.append(f"| {sc} | {LABEL[c]} | " + " | ".join(span([r[i] for r in rows]) for i in range(4)) + " |")
    L += [""]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.expanduser("~/prism_v22/runs"))
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    md = to_md(a.root)
    print(md)
    if a.out:
        with open(a.out, "w") as f:
            f.write(md)


if __name__ == "__main__":
    main()
