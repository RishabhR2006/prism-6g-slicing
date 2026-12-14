"""
milestone_report.py - evaluates the v2.1 milestone runs against MILESTONES_V2.1_PREREG.md.

    python3 milestone_report.py <runs dir> --out MILESTONES_V2.1      (writes .md and .json)

<runs dir>/<experiment>/<scenario>/<policy>/seed<N>/ as written by milestone_campaign.py.
"""
import argparse
import json
import math
import os

from compare_seeds import T95, WARMUP_S, violation_rate, wilcoxon_exact

RUNNING = ["URLLC-1", "eMBB-1", "MIoT-1"]
JITTER_TARGET_MS = 5.0
EVENT_SCALE = 0.25
FLASH_REQUEST_S = 50.0 * EVENT_SCALE
FLASH_END_S = 80.0 * EVENT_SCALE
TENANT_C_STOP_S = 100.0 * EVENT_SCALE
IDLE_S, DEALLOC_S = 3.0, 2.0


def seeds_of(root, exp, scenario, policy):
    d = os.path.join(root, exp, scenario, policy)
    out = {}
    if os.path.isdir(d):
        for s in os.listdir(d):
            p = os.path.join(d, s)
            try:
                ok = json.load(open(os.path.join(p, "run.json")))["rc"] == 0
            except (OSError, ValueError, KeyError):
                ok = False
            if s.startswith("seed") and ok and os.path.getsize(os.path.join(p, "windows.jsonl")) > 0:
                out[int(s[4:])] = p
    return out


def windows(path):
    with open(os.path.join(path, "windows.jsonl")) as f:
        return [json.loads(x) for x in f if x.strip()]


def viol_between(path, names, t0, t1):
    viol = act = 0
    for w in windows(path):
        if not (t0 < w["t_s"] <= t1):
            continue
        for n in names:
            x = w.get(n)
            if x and x.get("active"):
                act += 1
                viol += not (x["tput_ok"] and x["lat_ok"] and x["rel_ok"])
    return 100.0 * viol / max(1, act), act


def paired(ra, rb):
    seeds = sorted(set(ra) & set(rb))
    if len(seeds) < 2:
        return {"seeds": seeds, "verdict": "fewer than 2 paired seeds"}
    d = [ra[s] - rb[s] for s in seeds]
    n = len(d)
    md = sum(d) / n
    sd = math.sqrt(sum((x - md) ** 2 for x in d) / (n - 1))
    half = T95[min(n - 1, 30) - 1] * sd / math.sqrt(n)
    lo, hi = md - half, md + half
    return {"seeds": seeds, "a": [round(ra[s], 3) for s in seeds], "b": [round(rb[s], 3) for s in seeds],
            "mean_a": sum(ra[s] for s in seeds) / n, "mean_b": sum(rb[s] for s in seeds) / n,
            "mean_diff": md, "ci95": [lo, hi], "wilcoxon_p": wilcoxon_exact(d),
            "better": sum(x < 0 for x in d), "worse": sum(x > 0 for x in d),
            "verdict": "improves" if hi < 0 else ("worse" if lo > 0 else "no significant difference")}


def rates(root, exp, scenario, policy):
    return {s: violation_rate(os.path.join(p, "windows.jsonl")) for s, p in seeds_of(root, exp, scenario, policy).items()}


def orch_json(path):
    with open(os.path.join(path, "orchestrator.json")) as f:
        return json.load(f)


# ── H2 ────────────────────────────────────────────────────────────────
def h2(root):
    rows, decided = [], 0
    o = seeds_of(root, "flash", "in_contract", "orch")
    r = seeds_of(root, "flash", "in_contract", "orch_reactive")
    for s in sorted(set(o) & set(r)):
        row = {"seed": s}
        for pol, p in (("orch", o[s]), ("orch_reactive", r[s])):
            ev = [e for e in orch_json(p)["lifecycle"] if e["operation"] == "allocateNsi" and e["slice"] == "eMBB-2"]
            e = ev[0] if ev else {}
            det = e.get("details", {})
            row[pol] = {"t_s": e.get("t_s"), "accepted": e.get("result", "").startswith("ACCEPTED"),
                        "static_ok": det.get("static_ok"), "predictive_ok": det.get("predictive_ok"),
                        "projected_prb": det.get("projected_forecast_prb"),
                        "committed_prb": det.get("committed_guaranteed_prb"),
                        "requested_prb": det.get("requested_prb"),
                        "limit_prb": det.get("limit_prb"), "trigger": e.get("trigger")}
            row[pol]["running_viol_pct"], row[pol]["running_windows"] = viol_between(
                p, RUNNING, FLASH_REQUEST_S, FLASH_END_S)
        a, b = row["orch"], row["orch_reactive"]
        row["r6b_decisive"] = (not a["accepted"] and a["static_ok"] is True and a["predictive_ok"] is False
                               and b["accepted"])
        decided += row["r6b_decisive"]
        rows.append(row)
    return {"rows": rows, "decisive_seeds": decided, "seeds": len(rows),
            "met": len(rows) >= 4 and decided >= 3}


# ── H3 / H4 ───────────────────────────────────────────────────────────
def h3_h4(root):
    rows = []
    for pol in ("orch_reactive", "orch"):
        for s, p in sorted(seeds_of(root, "autonomy", "stress", pol).items()):
            j = orch_json(p)
            ops = j["ts28531"]["operations"]
            deact = [o for o in ops if o["operation"] == "deactivateNsi"]
            dealloc = [o for o in ops if o["operation"] == "deallocateNsi"]
            e2_deact = [o["t_s"] for o in deact if o["slice"] == "eMBB-2"]
            e2_dealloc = [o["t_s"] for o in dealloc if o["slice"] == "eMBB-2"]
            others = sorted({o["slice"] for o in deact + dealloc if o["slice"] != "eMBB-2"})
            deletions = [n for n in j["ts28531"]["notifications"]
                         if n["notificationType"] == "notifyMOIDeletion" and "eMBB-2" in n["objectInstance"]]
            counts = (j.get("autonomy") or {}).get("counts", {})
            ok = (len(e2_deact) == 1 and TENANT_C_STOP_S + IDLE_S - 1e-6 <= e2_deact[0] <= TENANT_C_STOP_S + IDLE_S + 0.5
                  and len(e2_dealloc) == 1 and abs(e2_dealloc[0] - e2_deact[0] - DEALLOC_S) <= 0.15
                  and not others and len(deletions) == 2
                  and all(o.get("trigger", "").startswith("autonomous") for o in deact + dealloc))
            rows.append({"policy": pol, "seed": s, "deactivate_t": e2_deact, "deallocate_t": e2_dealloc,
                         "other_slices_torn_down": others, "deletion_notifications": len(deletions),
                         "actions": counts, "alarms": j["anomalies"]["alarms"], "teardown_ok": ok})
    h3 = {"rows": rows, "met": bool(rows) and all(r["teardown_ok"] for r in rows)}
    wired = [r for r in rows if r["policy"] == "orch_reactive"]
    h4 = {"runs": len(wired), "runs_with_margin_boost": sum(r["actions"].get("margin_boost", 0) > 0 for r in wired),
          "runs_with_guard": sum(r["actions"].get("admission_guard_on", 0) > 0 for r in wired),
          "benefit_reactive": paired(rates(root, "autonomy", "stress", "orch_reactive"),
                                     rates(root, "lag", "stress", "orch_reactive")),
          "benefit_orch": paired(rates(root, "autonomy", "stress", "orch"), rates(root, "lag", "stress", "orch"))}
    h4["wired_met"] = h4["runs"] > 0 and h4["runs_with_margin_boost"] == h4["runs"]
    h4["benefit_met"] = h4["benefit_reactive"].get("verdict") == "improves"
    return h3, h4


# ── H5 ────────────────────────────────────────────────────────────────
def frame_stats(path, name="eMBB-1"):
    fp = os.path.join(path, "frames.jsonl")
    if not os.path.exists(fp):
        return None
    tot = ok = 0
    summary = {}
    with open(fp) as f:
        for line in f:
            x = json.loads(line)
            if "summary" in x:
                summary = x["summary"].get(name, {})
                continue
            if x["t_s"] <= WARMUP_S or name not in x:
                continue
            tot += 1
            ok += x[name]["jitter_ms"] <= JITTER_TARGET_MS + 1e-9
    pk_tot = pk_ok = 0
    for w in windows(path):
        x = w.get(name)
        if w["t_s"] <= WARMUP_S or not x or not x.get("active") or x.get("jitter_p99_p50_ms") is None:
            continue
        pk_tot += 1
        pk_ok += x["jitter_p99_p50_ms"] <= JITTER_TARGET_MS + 1e-9
    return {"windows": tot, "frame_jitter_ok": ok, "packet_windows": pk_tot, "packet_jitter_ok": pk_ok,
            "frame_p50_ms": summary.get("p50_ms"), "frame_p99_ms": summary.get("p99_ms"),
            "frames": summary.get("frames"), "frames_lost": summary.get("lost")}


def h5(root):
    out = {}
    for exp, sc in (("flash", "in_contract"), ("nolag", "stress"), ("lag", "stress"), ("autonomy", "stress")):
        for pol in ("orch", "orch_reactive"):
            agg = {"windows": 0, "frame_jitter_ok": 0, "packet_windows": 0, "packet_jitter_ok": 0, "runs": 0,
                   "frame_p99_ms": []}
            for s, p in sorted(seeds_of(root, exp, sc, pol).items()):
                st = frame_stats(p)
                if not st:
                    continue
                agg["runs"] += 1
                for k in ("windows", "frame_jitter_ok", "packet_windows", "packet_jitter_ok"):
                    agg[k] += st[k]
                agg["frame_p99_ms"].append(st["frame_p99_ms"])
            if agg["runs"]:
                agg["frame_share_ok"] = agg["frame_jitter_ok"] / max(1, agg["windows"])
                agg["packet_share_ok"] = agg["packet_jitter_ok"] / max(1, agg["packet_windows"])
                out[f"{exp}/{pol}"] = agg
    ref = out.get("flash/orch")
    return {"by_run_set": out, "met": bool(ref) and ref["frame_share_ok"] >= 0.95}


# ── markdown ──────────────────────────────────────────────────────────
def fmt_paired(title, r, a, b):
    if "mean_a" not in r:
        return f"| {title} | {r['seeds']} | – | – | – | – | – | – | {r['verdict']} |"
    return (f"| {title} | {len(r['seeds'])} | {r['mean_a']:.2f} % | {r['mean_b']:.2f} % | {r['mean_diff']:+.2f} pp | "
            f"[{r['ci95'][0]:+.2f}, {r['ci95'][1]:+.2f}] | {r['wilcoxon_p']:.3f} | {r['better']} / {r['worse']} | "
            f"**{r['verdict']}** |")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs")
    ap.add_argument("--out", default="MILESTONES_V2.1")
    a = ap.parse_args()
    root = a.runs
    res = {"h1_lag": paired(rates(root, "lag", "stress", "orch"), rates(root, "lag", "stress", "orch_reactive")),
           "h1_control_nolag": paired(rates(root, "nolag", "stress", "orch"),
                                      rates(root, "nolag", "stress", "orch_reactive")),
           "h2": h2(root)}
    res["h3"], res["h4"] = h3_h4(root)
    res["h5"] = h5(root)
    res["h1_met"] = res["h1_lag"].get("verdict") == "improves"
    with open(a.out + ".json", "w") as f:
        json.dump(res, f, indent=1)

    hdr = ("| Comparison | seeds | A mean | B mean | A − B | 95 % interval | Wilcoxon p | A better / worse | verdict |\n"
           "|---|---|---|---|---|---|---|---|---|")
    L = ["# v2.1 milestone results", "",
         "Decision rules: `MILESTONES_V2.1_PREREG.md`, fixed before the runs. SLA violation rate = share of "
         "active slice-windows after the 1 s warm-up that missed throughput, latency or reliability (lower "
         "is better). Single-cell ns-3 layout, scenario compressed 4× (31 s runs).", "",
         "## H1: forecast vs reactive under a 300 ms actuation lag (M3, proactive scaling)", "", hdr,
         fmt_paired("lag 300 ms: orch (A) vs orch_reactive (B)", res["h1_lag"], "orch", "orch_reactive"),
         fmt_paired("control, no lag: orch (A) vs orch_reactive (B)", res["h1_control_nolag"], "orch", "orch_reactive"),
         "", f"**H1 {'met' if res['h1_met'] else 'not met'}.**", "",
         "## H2: predictive admission (R6b) inside the flash crowd", "",
         "| seed | orch decision | static / forecast fit | guarantees / forecast + request vs limit (ns-3 cell PRB) | orch_reactive decision | "
         "running-slice violations 12.5–20 s: orch / reactive |", "|---|---|---|---|---|---|"]
    for r in res["h2"]["rows"]:
        o, b = r["orch"], r["orch_reactive"]
        proj = (f"{o['committed_prb']:.2f} / {o['projected_prb']:.2f} + {o['requested_prb']:.2f} vs {o['limit_prb']:.2f}"
                if o["projected_prb"] is not None else "–")
        L.append(f"| {r['seed']} | {'ACCEPTED' if o['accepted'] else 'REJECTED'} | {o['static_ok']} / {o['predictive_ok']} | "
                 f"{proj} | {'ACCEPTED' if b['accepted'] else 'REJECTED'} | "
                 f"{o['running_viol_pct']:.2f} % / {b['running_viol_pct']:.2f} % |")
    L += ["", f"R6b decided the request in {res['h2']['decisive_seeds']} of {res['h2']['seeds']} seeds. "
          f"**H2 {'met' if res['h2']['met'] else 'not met'}.**", "",
          "## H3: autonomous teardown", "",
          "| policy | seed | eMBB-2 deactivated (s) | deallocated (s) | other slices torn down | deletion notifications | ok |",
          "|---|---|---|---|---|---|---|"]
    for r in res["h3"]["rows"]:
        L.append(f"| {r['policy']} | {r['seed']} | {r['deactivate_t']} | {r['deallocate_t']} | "
                 f"{r['other_slices_torn_down'] or '–'} | {r['deletion_notifications']} | {'yes' if r['teardown_ok'] else 'NO'} |")
    L += ["", f"Tenant C's traffic stops at {TENANT_C_STOP_S:.1f} s; the threshold is {IDLE_S:.0f} s idle, then "
          f"{DEALLOC_S:.0f} s to deallocation. **H3 {'met' if res['h3']['met'] else 'not met'}.**", "",
          "## H4: anomaly alarms acting on margin and admission", ""]
    h = res["h4"]
    L += [f"Runs where an alarm raised a margin: {h['runs_with_margin_boost']} of {h['runs']} (orch_reactive); "
          f"runs where a surge switched on the admission guard R6c: {h['runs_with_guard']} of {h['runs']}. "
          f"**Detection wired to action: {'met' if h['wired_met'] else 'not met'}.**", "", hdr,
          fmt_paired("orch_reactive + closed loop (A) vs orch_reactive (B), 300 ms lag", h["benefit_reactive"], "", ""),
          fmt_paired("orch + closed loop (A) vs orch (B), 300 ms lag", h["benefit_orch"], "", ""),
          "", f"**Benefit (reactive) {'met' if h['benefit_met'] else 'not met'}.**", "",
          "## H5: eMBB-1 jitter at frame level (target 5 ms)", "",
          "| runs | policy | windows | frame jitter ≤ 5 ms | packet jitter ≤ 5 ms (v2 metric) | frame delay p99 per run (ms) |",
          "|---|---|---|---|---|---|"]
    for k, v in res["h5"]["by_run_set"].items():
        p99 = ", ".join(f"{x:.1f}" for x in v["frame_p99_ms"] if x is not None)
        L.append(f"| {k.split('/')[0]} | {k.split('/')[1]} | {v['windows']} | {100 * v['frame_share_ok']:.1f} % | "
                 f"{100 * v['packet_share_ok']:.1f} % | {p99} |")
    L += ["", f"**H5 {'met' if res['h5']['met'] else 'not met'}** (rule: ≥ 95 % of eMBB-1 windows within 5 ms in the "
          "in_contract runs, orch)."]
    with open(a.out + ".md", "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
