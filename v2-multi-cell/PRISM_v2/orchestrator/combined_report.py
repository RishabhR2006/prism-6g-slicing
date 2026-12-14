"""
combined_report.py - results of the v2.2 combined campaign (combined_campaign.py), judged by the rules
fixed in v2.2-combined/COMBINED_PREREG.md before any run.

    python3 combined_report.py ~/prism_v22/runs --out ../../../v2.2-combined/COMBINED_RESULTS

Writes <out>.md and <out>.json. Tests whose runs are missing are reported as "not run"; nothing is
estimated or filled in.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from compare_seeds import violation_rate  # noqa: E402
from milestone_report import RUNNING, frame_stats, orch_json, paired, viol_between  # noqa: E402

FLASH_REQUEST_S, FLASH_END_S = 50.0, 80.0      # tenant C's request inside the eMBB-1 flash crowd (120 s storyline)
TENANT_C_STOP_S, IDLE_S, DEALLOC_S = 100.0, 3.0, 2.0
JITTER_SHARE = 0.95
SEEDS_NEEDED = 8            # a paired test with fewer seeds is incomplete, not judged (COMBINED_PREREG.md)


def judged(res):
    """True / False by the paired rule, or None when fewer than SEEDS_NEEDED paired seeds exist."""
    if len(res.get("seeds", [])) < SEEDS_NEEDED:
        return None
    return res.get("verdict") == "improves"


def seeds_of(root, scenario, config):
    d = os.path.join(root, scenario, config)
    out = {}
    if os.path.isdir(d):
        for s in sorted(os.listdir(d)):
            p = os.path.join(d, s)
            try:
                ok = json.load(open(os.path.join(p, "run.json")))["rc"] == 0
                ok = ok and os.path.getsize(os.path.join(p, "windows.jsonl")) > 0
            except (OSError, ValueError, KeyError):
                ok = False
            if s.startswith("seed") and ok:
                out[int(s[4:])] = p
    return out


def rates(root, scenario, config):
    return {s: violation_rate(os.path.join(p, "windows.jsonl")) for s, p in seeds_of(root, scenario, config).items()}


def action_counts(path):
    return (orch_json(path).get("autonomy") or {}).get("counts", {})


# ── C1 / C3: anomaly alarms acting on margin and admission ───────────
def alarms_test(root, scenario):
    on, off = seeds_of(root, scenario, "orch_lag_alarms"), seeds_of(root, scenario, "orch_lag")
    if not on or not off:
        return {"status": "not run"}
    acted = sum(action_counts(p).get("margin_boost", 0) > 0 for p in on.values())
    torn = sum(action_counts(p).get("deactivateNsi", 0) + action_counts(p).get("deallocateNsi", 0) > 0
               for p in on.values())
    res = paired(rates(root, scenario, "orch_lag_alarms"), rates(root, scenario, "orch_lag"))
    return {"status": "done", "runs_with_alarm_action": acted, "runs": len(on), "runs_with_teardown": torn,
            "comparison": res, "met": judged(res)}


# ── C2: predictive admission inside the flash crowd ──────────────────
def admission_test(root):
    o, r = seeds_of(root, "in_contract", "orch_flash"), seeds_of(root, "in_contract", "reactive_flash")
    seeds = sorted(set(o) & set(r))
    if not seeds:
        return {"status": "not run"}
    rows, decided = [], 0
    run_o, run_r = {}, {}
    for s in seeds:
        row = {"seed": s}
        for pol, p in (("orch", o[s]), ("reactive", r[s])):
            ev = [e for e in orch_json(p).get("lifecycle", [])
                  if e.get("operation") == "allocateNsi" and e.get("slice") == "eMBB-2"]
            e = ev[0] if ev else {}
            det = e.get("details", {})
            row[pol] = {"t_s": e.get("t_s"), "accepted": str(e.get("result", "")).startswith("ACCEPTED"),
                        "static_ok": det.get("static_ok"), "predictive_ok": det.get("predictive_ok")}
            row[pol]["running_viol_pct"], _ = viol_between(p, RUNNING, FLASH_REQUEST_S, FLASH_END_S)
        a, b = row["orch"], row["reactive"]
        row["r6b_decisive"] = (not a["accepted"] and a["static_ok"] is True and a["predictive_ok"] is False
                               and b["accepted"])
        decided += row["r6b_decisive"]
        run_o[s], run_r[s] = a["running_viol_pct"], b["running_viol_pct"]
        rows.append(row)
    benefit = paired(run_o, run_r)
    return {"status": "done", "rows": rows, "seeds": len(seeds), "decisive_seeds": decided,
            "decides_met": (decided >= 6) if len(seeds) >= SEEDS_NEEDED else None,
            "benefit": benefit, "helps_met": judged(benefit)}


# ── C4: forecast vs reactive under actuation lag ─────────────────────
def forecast_lag_test(root):
    a, b = rates(root, "stress", "orch_lag"), rates(root, "stress", "reactive_lag")
    if not a or not b:
        return {"status": "not run"}
    res = paired(a, b)
    return {"status": "done", "comparison": res, "met": judged(res)}


# ── C5: autonomous teardown in the full storyline ────────────────────
def teardown_test(root):
    runs = seeds_of(root, "stress", "orch_teardown")
    if not runs:
        return {"status": "not run"}
    rows = []
    for s, p in runs.items():
        j = orch_json(p)
        ts = j.get("ts28531", {})
        ops = ts.get("operations", [])
        deact = [x for x in ops if x.get("operation") == "deactivateNsi"]
        dealloc = [x for x in ops if x.get("operation") == "deallocateNsi"]
        e2_deact = [x["t_s"] for x in deact if x.get("slice") == "eMBB-2"]
        e2_dealloc = [x["t_s"] for x in dealloc if x.get("slice") == "eMBB-2"]
        others = sorted({x["slice"] for x in deact + dealloc if x.get("slice") != "eMBB-2"})
        deletions = [n for n in ts.get("notifications", [])
                     if n.get("notificationType") == "notifyMOIDeletion" and "eMBB-2" in n.get("objectInstance", "")]
        ok = (len(e2_deact) == 1 and TENANT_C_STOP_S + IDLE_S - 1e-6 <= e2_deact[0] <= TENANT_C_STOP_S + IDLE_S + 0.5
              and len(e2_dealloc) == 1 and abs(e2_dealloc[0] - e2_deact[0] - DEALLOC_S) <= 0.15
              and not others and len(deletions) == 2)
        rows.append({"seed": s, "deactivate_t": e2_deact, "deallocate_t": e2_dealloc,
                     "other_slices_torn_down": others, "deletion_notifications": len(deletions), "ok": ok})
    return {"status": "done", "rows": rows, "met": all(x["ok"] for x in rows) if len(rows) >= 4 else None}


# ── C6: eMBB-1 frame jitter with the 384 kB buffer ───────────────────
def jitter_test(root):
    out = {}
    for sc in ("in_contract", "stress"):
        for cfg in sorted(os.listdir(os.path.join(root, sc))) if os.path.isdir(os.path.join(root, sc)) else []:
            agg = {"runs": 0, "windows": 0, "frame_jitter_ok": 0, "frame_p99_ms": []}
            for s, p in seeds_of(root, sc, cfg).items():
                st = frame_stats(p)
                if not st:
                    continue
                agg["runs"] += 1
                agg["windows"] += st["windows"]
                agg["frame_jitter_ok"] += st["frame_jitter_ok"]
                agg["frame_p99_ms"].append(st["frame_p99_ms"])
            if agg["runs"]:
                agg["share_ok"] = agg["frame_jitter_ok"] / max(1, agg["windows"])
                out[f"{sc}/{cfg}"] = agg
    ref = out.get("in_contract/orch_flash")
    if not out:
        return {"status": "not run"}
    return {"status": "done", "by_run_set": out, "met": bool(ref) and ref["share_ok"] >= JITTER_SHARE}


# ── E1: 6G-style 0.125 ms slots (exploratory, seed 1) ────────────────
def sixg_test(root):
    rows = []
    for sc in ("stress", "in_contract"):
        for cfg in ("orch_nr2", "orch_nr3"):
            p = seeds_of(root, sc, cfg).get(1)
            if not p:
                continue
            with open(os.path.join(p, "totals.json")) as f:
                u = json.load(f).get("URLLC-1", {})
            rows.append({"scenario": sc, "config": cfg, "slot_ms": 0.25 if cfg == "orch_nr2" else 0.125,
                         "p50_ms": u.get("p50_ms"), "p99999_ms": u.get("p99999_ms"),
                         "within_0_5ms": u.get("frac_within_design_incl_drops"),
                         "within_contract": u.get("frac_within_pdb_incl_drops"),
                         "violation_pct": violation_rate(os.path.join(p, "windows.jsonl"))})
    if not rows:
        return {"status": "not run"}
    return {"status": "done", "rows": rows, "sixg_target": "URLLC 99.99999 % within 0.5 ms (exploratory, no pass rule)"}


def audit(root):
    periods = viol = runs = 0
    worst = []
    for sc in ("in_contract", "stress"):
        d = os.path.join(root, sc)
        for cfg in (sorted(os.listdir(d)) if os.path.isdir(d) else []):
            for s, p in seeds_of(root, sc, cfg).items():
                j = orch_json(p)
                a = j.get("audit", {})
                periods += a.get("control_periods_checked", 0)
                viol += a.get("rule_violations", 0)
                runs += 1
                worst.append(j.get("decision_time_ms", {}).get("p99", 0.0))
    return {"runs": runs, "control_periods_checked": periods, "rule_violations": viol,
            "decision_ms_p99_max": max(worst) if worst else None}


# ── markdown ─────────────────────────────────────────────────────────
def pct(x):
    return "–" if x is None else f"{x:.2f} %"


def paired_row(title, r):
    if "mean_a" not in r:
        return f"| {title} | {r.get('seeds')} | – | – | – | – | – | – | {r.get('verdict')} |"
    lo, hi = r["ci95"]
    return (f"| {title} | {len(r['seeds'])} | {r['mean_a']:.2f} % | {r['mean_b']:.2f} % | {r['mean_diff']:+.2f} pp | "
            f"[{lo:+.2f}, {hi:+.2f}] | {r['wilcoxon_p']:.3f} | {r['better']} / {r['worse']} | **{r['verdict']}** |")


HEAD = "| Comparison (A vs B) | seeds | A mean | B mean | A − B | 95 % interval | Wilcoxon p | A better / worse | verdict |\n|---|---|---|---|---|---|---|---|---|"


def verdict(t, key="met"):
    if t.get("status") != "done":
        return "not run yet"
    if t.get(key) is None:
        return "incomplete (too few seeds; not judged)"
    return "**met**" if t.get(key) else "**not met**"


def to_md(R):
    L = ["# v2.2 combined campaign: results", "",
         "Rules: `COMBINED_PREREG.md`, fixed before the runs. Single cell, full 120 s storyline, 8 seeds, "
         "384 kB RLC buffer. SLA violation rate = share of active slice-windows after the 1 s warm-up that "
         "missed throughput, latency or reliability (lower is better).", "",
         "## Summary", "", "| Test | Question | Result |", "|---|---|---|",
         f"| C1 | Alarms that act lower SLA violations (stress, 300 ms lag) | {verdict(R['C1'])} |",
         f"| C2a | Predictive admission decides inside the flash crowd | {verdict(R['C2'], 'decides_met')} |",
         f"| C2b | ... and that protects the running slices | {verdict(R['C2'], 'helps_met')} |",
         f"| C3 | Alarms that act lower SLA violations (in contract, 300 ms lag) | {verdict(R['C3'])} |",
         f"| C4 | Forecasting beats reactive under a 300 ms lag (full storyline) | {verdict(R['C4'])} |",
         f"| C5 | Autonomous teardown in the full storyline | {verdict(R['C5'])} |",
         f"| C6 | eMBB-1 frame jitter ≤ 5 ms in ≥ 95 % of windows (384 kB buffer) | {verdict(R['C6'])} |",
         f"| E1 | 6G-style 0.125 ms slots (exploratory) | {'see below' if R['E1'].get('status') == 'done' else 'not run yet'} |",
         ""]
    for key, title in (("C1", "C1: alarms, stress"), ("C3", "C3: alarms, in contract")):
        t = R[key]
        L += [f"## {title}", ""]
        if t["status"] != "done":
            L += ["Not run yet.", ""]
            continue
        L += [f"Alarms raised a margin in {t['runs_with_alarm_action']} of {t['runs']} runs; "
              f"runs with any teardown (must be 0): {t['runs_with_teardown']}.", "", HEAD,
              paired_row("orch + alarms (A) vs orch (B), 300 ms lag", t["comparison"]), ""]
    t = R["C2"]
    L += ["## C2: predictive admission inside the flash crowd", ""]
    if t["status"] != "done":
        L += ["Not run yet.", ""]
    else:
        L += ["| seed | orch decision | static / forecast fit | reactive decision | running-slice violations 50–80 s: orch / reactive |",
              "|---|---|---|---|---|"]
        for x in t["rows"]:
            a, b = x["orch"], x["reactive"]
            L.append(f"| {x['seed']} | {'ACCEPTED' if a['accepted'] else 'REJECTED'} | {a['static_ok']} / {a['predictive_ok']} | "
                     f"{'ACCEPTED' if b['accepted'] else 'REJECTED'} | {pct(a['running_viol_pct'])} / {pct(b['running_viol_pct'])} |")
        L += ["", f"R6b decided the request in {t['decisive_seeds']} of {t['seeds']} seeds.", "", HEAD,
              paired_row("running slices 50–80 s: orch (A) vs reactive (B)", t["benefit"]), ""]
    t = R["C4"]
    L += ["## C4: forecast vs reactive under a 300 ms lag", ""]
    L += ["Not run yet.", ""] if t["status"] != "done" else [HEAD, paired_row("orch (A) vs orch_reactive (B), stress", t["comparison"]), ""]
    t = R["C5"]
    L += ["## C5: autonomous teardown (tenant C's traffic stops at 100 s)", ""]
    if t["status"] != "done":
        L += ["Not run yet.", ""]
    else:
        L += ["| seed | eMBB-2 deactivated (s) | deallocated (s) | other slices torn down | deletion notifications | ok |",
              "|---|---|---|---|---|---|"]
        L += [f"| {x['seed']} | {x['deactivate_t']} | {x['deallocate_t']} | {', '.join(x['other_slices_torn_down']) or '–'} | "
              f"{x['deletion_notifications']} | {'yes' if x['ok'] else 'no'} |" for x in t["rows"]] + [""]
    t = R["C6"]
    L += ["## C6: eMBB-1 frame jitter", ""]
    if t["status"] != "done":
        L += ["Not run yet.", ""]
    else:
        L += ["| run set | runs | windows | frame jitter ≤ 5 ms | frame delay p99 per run (ms) |", "|---|---|---|---|---|"]
        L += [f"| {k} | {v['runs']} | {v['windows']} | {100 * v['share_ok']:.1f} % | "
              f"{', '.join(f'{x:.1f}' for x in v['frame_p99_ms'] if x is not None)} |" for k, v in t["by_run_set"].items()] + [""]
    t = R["E1"]
    L += ["## E1: 6G-style 0.125 ms slots (exploratory, seed 1)", ""]
    if t["status"] != "done":
        L += ["Not run yet.", ""]
    else:
        L += ["| scenario | slot | URLLC-1 p50 | p99.999 | within 0.5 ms | within contract budget | SLA violations |",
              "|---|---|---|---|---|---|---|"]
        f = lambda v: "–" if v is None else f"{100 * v:.3f} %"  # noqa: E731
        L += [f"| {x['scenario']} | {x['slot_ms']} ms | {x['p50_ms']} ms | {x['p99999_ms']} ms | {f(x['within_0_5ms'])} | "
              f"{f(x['within_contract'])} | {x['violation_pct']:.2f} % |" for x in t["rows"]]
        L += ["", f"6G target: {t['sixg_target']}. One seed: a first look, not a test.", ""]
    a = R["audit"]
    L += ["## Rule audit (all runs)", "",
          f"{a['runs']} runs, {a['control_periods_checked']} control periods checked, "
          f"{a['rule_violations']} rule violations; slowest decision (p99 per run, max): {a['decision_ms_p99_max']} ms.", ""]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=os.path.expanduser("~/prism_v22/runs"))
    ap.add_argument("--out", default=os.path.join(HERE, "..", "..", "..", "v2.2-combined", "COMBINED_RESULTS"))
    a = ap.parse_args()
    R = {"C1": alarms_test(a.root, "stress"), "C2": admission_test(a.root), "C3": alarms_test(a.root, "in_contract"),
         "C4": forecast_lag_test(a.root), "C5": teardown_test(a.root), "C6": jitter_test(a.root),
         "E1": sixg_test(a.root), "audit": audit(a.root)}
    with open(a.out + ".json", "w") as f:
        json.dump(R, f, indent=1)
    with open(a.out + ".md", "w", encoding="utf-8") as f:
        f.write(to_md(R) + "\n")
    print(f"wrote {a.out}.md and .json")


if __name__ == "__main__":
    main()
