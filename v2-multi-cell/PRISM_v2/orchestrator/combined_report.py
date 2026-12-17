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
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from compare_seeds import violation_rate  # noqa: E402
from milestone_report import RUNNING, frame_stats, orch_json, paired, viol_between  # noqa: E402
from slice_profiles import catalogue  # noqa: E402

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
                with open(os.path.join(p, "run.json")) as f:
                    ok = json.load(f)["rc"] == 0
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


def all_runs(root):
    for sc in ("in_contract", "stress"):
        d = os.path.join(root, sc)
        for cfg in (sorted(os.listdir(d)) if os.path.isdir(d) else []):
            for s, p in seeds_of(root, sc, cfg).items():
                yield sc, cfg, s, p


# ── S1: 3GPP slice management and O-RAN loop timing ──────────────────
NEAR_RT_LOOP_MS = (10.0, 1000.0)   # O-RAN near-RT RIC control loops: 10 ms to 1 s
DECISION_P99_MS = 10.0             # a decision must fit even the fastest near-RT loop
STANDARD_SST = range(1, 7)         # TS 23.501 standardized SST values 1-6
CREATE, CHANGE, DELETE = "notifyMOICreation", "notifyMOIAttributeValueChanges", "notifyMOIDeletion"
STATE_PAIRS = {("UNLOCKED", "ENABLED"), ("LOCKED", "DISABLED")}


def slice_of(dn):
    """NetworkSlice=X and ...,NetworkSliceSubnet=X-RAN both belong to slice X."""
    key, _, val = dn.split(",")[-1].partition("=")
    return val[:-4] if key == "NetworkSliceSubnet" and val.endswith("-RAN") else val


def ts_conformance(ts):
    """Independent audit of one run's management-plane record: every TS 28.531 operation must be
    legal in the slice's state at that time, must be announced by exactly the TS 28.532
    notifications it implies (one per NetworkSlice and one per NetworkSliceSubnet), and the
    TS 28.541 managed objects left at the end must match the operations. Returns the problems found."""
    errs, state, expected = [], {}, Counter()

    def need(name, allowed, op, t):
        if state.get(name) not in allowed:
            errs.append(f"{op} {name} at {t} s while {state.get(name) or 'not allocated'}")

    def expect(kind, name, t):
        expected[(kind, name, t)] += 2

    for o in ts.get("operations", []):
        op, name, t = o.get("operation"), o.get("slice"), o.get("t_s")
        accepted = str(o.get("result", "")).startswith("ACCEPTED")
        if op == "checkFeasibility":
            continue
        if op == "reserve":
            need(name, (None,), op, t)
            state[name] = "RESERVED"
            expect(CREATE, name, t)
        elif op == "reservationExpiry":
            need(name, ("RESERVED",), op, t)
            state[name] = None
            expect(DELETE, name, t)
        elif op == "allocateNsi":
            reserved = bool((o.get("details") or {}).get("from_reservation"))
            if reserved:
                need(name, ("RESERVED",), op, t)
            elif accepted:
                need(name, (None,), op, t)
            if accepted:
                state[name] = "LOCKED"
                if not reserved:
                    expect(CREATE, name, t)
            elif reserved:
                state[name] = None
                expect(DELETE, name, t)
        elif op == "activateNsi":
            need(name, ("LOCKED",), op, t)
            state[name] = "UNLOCKED"
            expect(CHANGE, name, t)
        elif op == "deactivateNsi":
            need(name, ("UNLOCKED",), op, t)
            state[name] = "LOCKED"
            expect(CHANGE, name, t)
        elif op == "modifyNsi":
            need(name, ("LOCKED", "UNLOCKED"), op, t)
            if accepted:
                expect(CHANGE, name, t)
        elif op == "deallocateNsi":
            need(name, ("LOCKED", "UNLOCKED"), op, t)
            state[name] = None
            expect(DELETE, name, t)
        else:
            errs.append(f"unknown operation {op} at {t} s")
    notes = ts.get("notifications", [])
    ids = [n.get("notificationId", 0) for n in notes]
    if any(b <= a for a, b in zip(ids, ids[1:])):
        errs.append("notificationId not strictly increasing")
    times = [n.get("eventTime", 0) for n in notes]
    if any(b < a for a, b in zip(times, times[1:])):
        errs.append("notification eventTime goes backwards")
    for n in notes:
        for ch in n.get("attributeListValueChanges", []):
            if "administrativeState" in ch and (ch["administrativeState"], ch.get("operationalState")) not in STATE_PAIRS:
                errs.append(f"{n.get('objectInstance')}: state pair {ch['administrativeState']}/{ch.get('operationalState')}")
    actual = Counter((n.get("notificationType"), slice_of(n.get("objectInstance", "")), n.get("eventTime")) for n in notes)
    for k in sorted(set(expected) | set(actual), key=str):
        if expected[k] != actual[k]:
            errs.append(f"{k[0]} for {k[1]} at {k[2]} s: {actual[k]} sent, {expected[k]} implied by the operations")
    end = ts.get("nrm_at_end", [])
    dns = {m.get("dn") for m in end}
    classes = {}
    for m in end:
        a, name = m.get("attributes", {}), slice_of(m.get("dn", ""))
        classes.setdefault(name, []).append(m.get("class"))
        if state.get(name) is None:
            errs.append(f"{m.get('dn')} still exists after its slice was deleted")
            continue
        st = (a.get("administrativeState"), a.get("operationalState"))
        want = ("UNLOCKED", "ENABLED") if state[name] == "UNLOCKED" else ("LOCKED", "DISABLED")
        if st != want:
            errs.append(f"{m.get('dn')} ends {st[0]}/{st[1]}, its operations give {want[0]}/{want[1]}")
        if m.get("class") == "NetworkSlice":
            sp = (a.get("serviceProfileList") or [{}])[0]
            sn = (sp.get("plmnInfoList") or [{}])[0].get("snssai", {})
            if sn.get("sst") not in STANDARD_SST or not sn.get("sd"):
                errs.append(f"{m.get('dn')}: S-NSSAI missing or SST not standardized")
            if a.get("networkSliceSubnetRef") not in dns:
                errs.append(f"{m.get('dn')}: networkSliceSubnetRef does not point to an existing subnet")
        elif not a.get("sliceProfileList"):
            errs.append(f"{m.get('dn')}: no sliceProfileList")
    for name, s in state.items():
        if s is not None and sorted(classes.get(name, [])) != ["NetworkSlice", "NetworkSliceSubnet"]:
            errs.append(f"{name}: managed objects missing at the end")
    return errs


def standards_mgmt(root):
    runs = ops = notes = 0
    problems, worst, loop_ok = [], 0.0, True
    for sc, cfg, s, p in all_runs(root):
        j = orch_json(p)
        runs += 1
        ts = j.get("ts28531")
        if not ts:
            problems.append(f"{sc}/{cfg}/seed{s}: no TS 28.531 record")
            continue
        ops += len(ts.get("operations", []))
        notes += len(ts.get("notifications", []))
        problems += [f"{sc}/{cfg}/seed{s}: {e}" for e in ts_conformance(ts)]
        d = j.get("decision_time_ms", {})
        worst = max(worst, d.get("p99", float("inf")))
        loop_ok = loop_ok and NEAR_RT_LOOP_MS[0] <= d.get("control_period_ms", 0) <= NEAR_RT_LOOP_MS[1]
    if not runs:
        return {"status": "not run"}
    timing = loop_ok and worst <= DECISION_P99_MS
    return {"status": "done", "runs": runs, "operations": ops, "notifications": notes,
            "problems": len(problems), "examples": problems[:20], "decision_ms_p99_max": worst,
            "control_loop_in_near_rt_range": loop_ok, "conformance_met": not problems, "timing_met": timing,
            "met": not problems and timing}


# ── S2: 4G / 5G / 6G delay targets under load ────────────────────────
# key, label, slice, limit (ms), required share of packets (None = reported, no pass rule)
STD_TARGETS = [
    ("5g_urllc", "5G URLLC ≤ 1 ms (need 99.999 %)", "URLLC-1", 1.0, 1 - 1e-5),
    ("6g_urllc", "6G URLLC ≤ 0.5 ms (need 99.99999 %)", "URLLC-1", 0.5, 1 - 1e-7),
    ("5g_embb", "5G eMBB-1 ≤ 4 ms", "eMBB-1", 4.0, None),
    ("4g_urllc", "4G URLLC-1 ≤ 10 ms", "URLLC-1", 10.0, None),
    ("4g_embb", "4G eMBB-1 ≤ 10 ms", "eMBB-1", 10.0, None),
]
STD_JUDGED_SET = "in_contract/orch_flash"   # no lag, 8 seeds, tenant C judged by admission control


def share_within(tot, name, limit_ms):
    """Share of all packets sent (lost ones count as late) delivered within limit_ms. Exact where the
    limit is the slice's contract budget or design target; otherwise from the 0.25 ms delay histogram,
    counting only bins that end at or below the limit (slightly conservative)."""
    t = tot.get(name) or {}
    sent = t.get("packets_delivered", 0) + t.get("packets_lost", 0)
    if not sent:
        return None, 0
    if abs(catalogue()[name].profile.latency_ms - limit_ms) < 1e-9 and "frac_within_pdb_incl_drops" in t:
        return t["frac_within_pdb_incl_drops"], sent
    if abs(t.get("design_latency_ms", -1.0) - limit_ms) < 1e-9 and "frac_within_design_incl_drops" in t:
        return t["frac_within_design_incl_drops"], sent
    h = t.get("delay_hist_quarter_ms_first_400") or []
    return sum(c for b, c in enumerate(h) if (b + 1) * 0.25 <= limit_ms + 1e-9) / sent, sent


def standards_radio(root):
    sets = {}
    for sc, cfg, s, p in all_runs(root):
        try:
            with open(os.path.join(p, "totals.json")) as f:
                tot = json.load(f)
        except (OSError, ValueError):
            continue
        row = sets.setdefault(f"{sc}/{cfg}", {"runs": 0, "acc": {}})
        row["runs"] += 1
        for key, _, name, lim, _ in STD_TARGETS:
            v, n = share_within(tot, name, lim)
            if v is None:
                continue
            a = row["acc"].setdefault(key, {"ok": 0.0, "sent": 0, "worst_run": 1.0})
            a["ok"] += v * n
            a["sent"] += n
            a["worst_run"] = min(a["worst_run"], v)
    if not sets:
        return {"status": "not run"}
    for row in sets.values():
        for a in row["acc"].values():
            a["share"] = a["ok"] / a["sent"] if a["sent"] else None
    j = sets.get(STD_JUDGED_SET)

    def met(key, need):
        a = (j or {}).get("acc", {}).get(key)
        if not j or j["runs"] < SEEDS_NEEDED or not a or a["share"] is None:
            return None
        return a["share"] >= need
    return {"status": "done", "judged_set": STD_JUDGED_SET, "by_run_set": sets,
            "targets": [{"key": k, "label": lab, "slice": n, "limit_ms": lim, "need": need}
                        for k, lab, n, lim, need in STD_TARGETS],
            "met_5g": met("5g_urllc", 1 - 1e-5), "met_6g": met("6g_urllc", 1 - 1e-7)}


def audit(root):
    periods = viol = runs = 0
    worst = []
    for sc, cfg, s, p in all_runs(root):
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
    R = dict(R)
    for k in ("S1", "S2"):
        R.setdefault(k, {"status": "not run"})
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
         f"| S1 | Slices managed as 3GPP TS 28.531/28.532/28.541 describe; decisions fit the O-RAN near-RT loop | {verdict(R['S1'])} |",
         f"| S2a | 5G URLLC under load: 99.999 % of packets within 1 ms | {verdict(R['S2'], 'met_5g')} |",
         f"| S2b | 6G URLLC under load: 99.99999 % within 0.5 ms | {verdict(R['S2'], 'met_6g')} |",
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
    t = R["S1"]
    L += ["## S1: 3GPP slice management and O-RAN loop timing (all runs)", ""]
    if t["status"] != "done":
        L += ["Not run yet.", ""]
    else:
        L += [f"{t['runs']} runs: {t['operations']} TS 28.531 operations checked against {t['notifications']} "
              f"TS 28.532 notifications and the TS 28.541 managed objects left at the end. "
              f"Problems found: **{t['problems']}**.", ""]
        L += [f"- {e}" for e in t["examples"]] + ([""] if t["examples"] else [])
        L += [f"Control loop 100 ms (O-RAN near-RT RIC range 10 ms–1 s): "
              f"{'yes' if t['control_loop_in_near_rt_range'] else 'no'}. Slowest decision (p99 per run, max): "
              f"{t['decision_ms_p99_max']:.2f} ms (rule ≤ {DECISION_P99_MS:.0f} ms).", ""]
    t = R["S2"]
    L += ["## S2: 4G / 5G / 6G delay targets under load", ""]
    if t["status"] != "done":
        L += ["Not run yet.", ""]
    else:
        L += ["Share of all packets sent (lost packets count as late), pooled over the seeds of each run set; "
              "worst single run in brackets.", "",
              "| run set | runs | " + " | ".join(x["label"] for x in t["targets"]) + " |",
              "|---|---|" + "---|" * len(t["targets"])]
        for k, row in t["by_run_set"].items():
            cells = []
            for x in t["targets"]:
                a = row["acc"].get(x["key"])
                cells.append("–" if not a or a["share"] is None else
                             f"{100 * a['share']:.5f} % ({100 * a['worst_run']:.5f} %)")
            L.append(f"| {k}{' (judged)' if k == t['judged_set'] else ''} | {row['runs']} | " + " | ".join(cells) + " |")
        L += ["", "5G: ITU-R M.2410 (IMT-2020) URLLC reliability 1 − 10⁻⁵ within 1 ms; eMBB user-plane latency 4 ms. "
              "4G: IMT-Advanced user-plane latency 10 ms. 6G: PRISM's 6G design target (IMT-2030 gives ranges, "
              "not final values). The IMT latency figures are defined for unloaded test conditions; here every "
              "packet of the loaded 120 s storyline counts, which is stricter. Only the two URLLC columns have "
              "pass rules.", ""]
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
         "E1": sixg_test(a.root), "S1": standards_mgmt(a.root), "S2": standards_radio(a.root),
         "audit": audit(a.root)}
    with open(a.out + ".json", "w") as f:
        json.dump(R, f, indent=1)
    with open(a.out + ".md", "w", encoding="utf-8") as f:
        f.write(to_md(R) + "\n")
    print(f"wrote {a.out}.md and .json")


if __name__ == "__main__":
    main()
