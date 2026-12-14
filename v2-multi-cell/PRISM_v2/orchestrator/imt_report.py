"""
imt_report.py - 5G (IMT-2020) and 6G (IMT-2030) compliance report for the PRISM KPI runs.

Reads every run folder under <root> that has meta.json + kpi.json (written by prism-slice-5g with
--traffic=kpi-*), groups the runs by radio profile, workload and policy, computes the ITU-R KPIs
and writes <out>.md and <out>.json.

Requirement values
  IMT-2020  ITU-R M.2410-0 minimum requirements (dense-urban eMBB values where the requirement
            depends on the test environment). Evaluation methods follow ITU-R M.2412 where the
            simulator allows it; deviations are listed in the report.
  IMT-2030  The minimum technical performance requirements (ITU-R M.2576, 20 requirements) were
            completed by WP 5D in 2026; their values are not public. The 6G column therefore uses
            the capability ranges of Recommendation ITU-R M.2160 (the IMT-2030 framework) as
            targets, not as pass/fail minimums.

Usage: python imt_report.py <root> [--out IMT_COMPLIANCE]
"""
import argparse
import json
import math
import os
from collections import defaultdict

# ── requirements ─────────────────────────────────────────────────────────
IMT2020 = {  # key: (label, value, unit, sense, note)
    "peak_rate_dl": ("Peak data rate, DL", 20e3, "Mbit/s", ">=", "M.2410: 20 Gbit/s"),
    "peak_rate_ul": ("Peak data rate, UL", 10e3, "Mbit/s", ">=", "M.2410: 10 Gbit/s"),
    "peak_se_dl": ("Peak spectral efficiency, DL", 30.0, "bit/s/Hz", ">=", ""),
    "peak_se_ul": ("Peak spectral efficiency, UL", 15.0, "bit/s/Hz", ">=", ""),
    "user_rate_dl": ("User experienced data rate (5th pct), DL", 100.0, "Mbit/s", ">=", "dense urban"),
    "user_rate_ul": ("User experienced data rate (5th pct), UL", 50.0, "Mbit/s", ">=", "dense urban"),
    "user_se5_dl": ("5th percentile user spectral efficiency, DL", 0.225, "bit/s/Hz", ">=", "dense urban"),
    "user_se5_ul": ("5th percentile user spectral efficiency, UL", 0.15, "bit/s/Hz", ">=", "dense urban"),
    "avg_se_dl": ("Average spectral efficiency, DL", 7.8, "bit/s/Hz/TRxP", ">=", "dense urban"),
    "avg_se_ul": ("Average spectral efficiency, UL", 5.4, "bit/s/Hz/TRxP", ">=", "dense urban"),
    "area_capacity_dl": ("Area traffic capacity, DL", 10.0, "Mbit/s/m2", ">=", "indoor hotspot requirement"),
    "up_latency_embb_dl": ("User plane latency eMBB, DL (mean, unloaded)", 4.0, "ms", "<=", ""),
    "up_latency_embb_ul": ("User plane latency eMBB, UL (mean, unloaded)", 4.0, "ms", "<=", ""),
    "up_latency_urllc_dl": ("User plane latency URLLC, DL (mean, unloaded)", 1.0, "ms", "<=", ""),
    "up_latency_urllc_ul": ("User plane latency URLLC, UL (mean, unloaded)", 1.0, "ms", "<=", ""),
    "cp_latency": ("Control plane latency (idle to active)", 20.0, "ms", "<=", ""),
    "reliability_dl": ("Reliability: 32 B within 1 ms, DL", 1 - 1e-5, "success prob.", ">=", ""),
    "reliability_ul": ("Reliability: 32 B within 1 ms, UL", 1 - 1e-5, "success prob.", ">=", ""),
    "reliability_load_dl": ("Reliability under full eMBB load, DL", 1 - 1e-5, "success prob.", ">=",
                            "not an ITU test (ITU: dedicated URLLC environment); PRISM's slicing claim"),
    "connection_density": ("Connection density", 1e6, "devices/km2", ">=", "99 % of 32 B reports within 10 s"),
    "mobility_interruption": ("Mobility interruption time", 0.0, "ms", "<=", ""),
    "mobility_speed": ("Mobility (highest speed tested)", 500.0, "km/h", ">=", "M.2410: up to 500 km/h"),
    "bandwidth": ("Bandwidth", 100.0, "MHz", ">=", "at least 100 MHz; up to 1 GHz above 6 GHz"),
}
# ITU-R M.2160 capability ranges: (low end, high end); for latency the "better" end is the lower value
IMT2030 = {
    "peak_rate_dl": (50e3, 200e3),
    "user_rate_dl": (300.0, 500.0),
    "avg_se_dl": (1.5 * 7.8, 3 * 7.8),            # 1.5-3x IMT-2020 (3x = 23.4, the 3GPP Rel-20 target)
    "user_se5_dl": (1.5 * 0.225, 3 * 0.225),
    "area_capacity_dl": (30.0, 50.0),
    "connection_density": (1e6, 1e8),
    "up_latency_urllc_dl": (1.0, 0.1),
    "up_latency_urllc_ul": (1.0, 0.1),
    "reliability_dl": (1 - 1e-5, 1 - 1e-7),
    "reliability_ul": (1 - 1e-5, 1 - 1e-7),
    "reliability_load_dl": (1 - 1e-5, 1 - 1e-7),
    "mobility_speed": (500.0, 1000.0),
}
NOT_MODELLED = {
    "cp_latency": "ns-3 runs with ideal RRC: no idle-to-active transition is simulated",
    "mobility_speed": None,  # filled from the runs when a mobility run exists
}
IMT2030_ONLY = [
    ("Positioning accuracy", "1-10 cm", "not modelled"),
    ("Sensing-related requirements (ISAC)", "new in IMT-2030", "not modelled"),
    ("AI-related requirement", "new in IMT-2030", "not modelled (PRISM uses AI for slicing, not in the radio)"),
    ("Energy efficiency for sustainability", "new in IMT-2030", "not modelled"),
    ("Link distance, resilience, composite requirement", "new in IMT-2030", "not modelled"),
]
# TS 38.306 4.1.2 peak rate parameters per profile: N_PRB (TS 38.101 max), mu, frequency range
PROFILE_RADIO = {
    "v1": {"band": "n78 3.5 GHz", "bw_mhz": 100, "mu": 2, "nprb": 135, "fr": 1, "qm": 6},
    "5g-fr1": {"band": "n78 3.5 GHz", "bw_mhz": 100, "mu": 2, "nprb": 135, "fr": 1, "qm": 8},
    "5g-fr2": {"band": "n257 28 GHz", "bw_mhz": 400, "mu": 3, "nprb": 264, "fr": 2, "qm": 8},
    "6g-fr3": {"band": "7 GHz (6G study)", "bw_mhz": 400, "mu": 3, "nprb": 264, "fr": 2, "qm": 8},
}


def ts38306_peak_mbps(nprb, mu, qm, layers, fr, dl=True, carriers=1):
    """TS 38.306 4.1.2 approximate maximum data rate (scaling factor 1, R_max = 948/1024)."""
    ts = 1e-3 / (14 * 2 ** mu)
    oh = (0.14 if fr == 1 else 0.18) if dl else (0.08 if fr == 1 else 0.10)
    return carriers * 1e-6 * layers * qm * 1.0 * 948 / 1024 * nprb * 12 / ts * (1 - oh)


# ── KPI helpers ──────────────────────────────────────────────────────────
def merge_hist(recs):
    h = defaultdict(int)
    for r in recs:
        for b, c in r["hist"].items():
            h[int(b)] += c
    return h


def hist_stats(h, bin_ms):
    n = sum(h.values())
    if n == 0:
        return {"n": 0}
    mean = sum((b + 0.5) * bin_ms * c for b, c in h.items()) / n

    def pct(p):
        target, acc = p / 100.0 * n, 0
        for b in sorted(h):
            acc += h[b]
            if acc >= target:
                return (b + 1) * bin_ms
        return None
    return {"n": n, "mean_ms": mean, "p50_ms": pct(50), "p99_ms": pct(99), "p99999_ms": pct(99.999)}


def within(h, bin_ms, limit_ms):
    """Packets whose delay bin lies entirely within limit_ms (conservative)."""
    return sum(c for b, c in h.items() if (b + 1) * bin_ms <= limit_ms + 1e-12)


def poisson_upper(k, conf=0.95):
    """Upper confidence bound on the mean of a Poisson count k (failure-rate bound for rare failures)."""
    if k > 50:
        return k + 1.645 * math.sqrt(k) + 1
    lo, hi = 0.0, k + 10 * math.sqrt(k + 1) + 10

    def cdf(lam):
        term, s = math.exp(-lam), math.exp(-lam)
        for i in range(1, k + 1):
            term *= lam / i
            s += term
        return s
    for _ in range(100):
        mid = (lo + hi) / 2
        if cdf(mid) > 1 - conf:
            lo = mid
        else:
            hi = mid
    return hi


def load_runs(roots):
    runs = []
    for d, _, files in (w for root in ([roots] if isinstance(roots, str) else roots) for w in os.walk(root)):
        if "kpi.json" in files and "meta.json" in files:
            try:
                meta = json.load(open(os.path.join(d, "meta.json")))
                kpi = json.load(open(os.path.join(d, "kpi.json")))
            except (OSError, ValueError):
                continue
            if meta.get("handoverMode", "Threshold") not in ("Threshold", "NoAuto"):
                continue  # time-to-trigger mobility runs: see mobility_report.py
            runs.append({"dir": d, "meta": meta, "kpi": kpi})
    return runs


def group_key(m):
    return (m.get("radioProfile", "v1"), m.get("traffic"), m.get("direction", "dl"),
            float(m.get("ueSpeedKmh", 0)), m["policy"], int(m.get("nCells", 1)))


def recs(run, slice_name, direction):
    return [u for u in run["kpi"]["ues"] if u["slice"] == slice_name and u["dir"] == direction]


# ── KPI computation per run group ────────────────────────────────────────
def latency_kpis(runs):
    out = {}
    bin_ms = runs[0]["kpi"]["binMs"]
    for sl, tag in (("eMBB-1", "embb"), ("URLLC-1", "urllc")):
        for d in ("dl", "ul"):
            rs = [u for r in runs for u in recs(r, sl, d)]
            if not rs:
                continue
            h = merge_hist(rs)
            st = hist_stats(h, bin_ms)
            sent = sum(u["sent"] for u in rs)
            out[f"up_latency_{tag}_{d}"] = {"value": st.get("mean_ms"), "detail": st}
            if sl == "URLLC-1":
                ok = within(h, bin_ms, 1.0)
                fails = sent - ok
                out[f"reliability_{d}"] = {
                    "value": ok / sent if sent else None,
                    "detail": {"packets": sent, "within_1ms": ok, "failures": fails,
                               "failure_rate_upper95": poisson_upper(fails) / sent if sent else None}}
    return out


def interruption_kpis(runs):
    gaps_ms, changes = [], 0
    for r in runs:
        k = r["kpi"]
        probe = {u["imsi"]: u for u in recs(r, "eMBB-1", "dl")}
        for t, imsi, _f, _to in k["cellChanges"]:
            if imsi not in probe or not (k["kpiStartS"] <= t <= k["kpiEndS"]):
                continue
            changes += 1
            g = [(e - s) * 1e3 - 1.0 for s, e in probe[imsi]["gaps"] if s <= t + 0.05 and e >= t - 0.05]
            gaps_ms.append(max(g) if g else 0.0)
    if not changes:
        return {}
    return {"mobility_interruption": {
        "value": max(gaps_ms), "detail": {"handovers": changes, "mean_ms": sum(gaps_ms) / changes,
                                          "max_ms": max(gaps_ms),
                                          "resolution": "gaps under 1 ms after the 1 ms probe period are not detected"}}}


def load_kpis(runs, direction):
    m0 = runs[0]["meta"]
    bw_hz = m0["bandwidthHz"]
    ncell = m0.get("nCells", 1)
    area_m2 = m0["cellAreaKm2"] * 1e6
    thr, cell_tot = [], []
    for r in runs:
        dur = r["meta"]["simTime"] - r["kpi"]["kpiStartS"]
        t = [u["rxBits"] / dur / 1e6 for u in recs(r, "eMBB-1", direction)]
        thr += t
        cell_tot.append(sum(t))
    thr.sort()
    p5 = thr[max(0, int(math.ceil(0.05 * len(thr))) - 1)] if thr else None
    tot = sum(cell_tot) / len(cell_tot) if cell_tot else 0.0
    out = {f"user_rate_{direction}": {"value": p5, "detail": {"users": len(thr), "median_mbps": thr[len(thr) // 2] if thr else None}},
           f"user_se5_{direction}": {"value": p5 * 1e6 / bw_hz if p5 is not None else None},
           f"avg_se_{direction}": {"value": tot * 1e6 / ncell / bw_hz, "detail": {"network_mbps": tot}}}
    if direction == "dl":
        out["area_capacity_dl"] = {"value": tot / (ncell * area_m2), "detail": {"area_m2_per_cell": area_m2}}
        bin_ms = runs[0]["kpi"]["binMs"]
        rs = [u for r in runs for u in recs(r, "URLLC-1", "dl")]
        h, sent = merge_hist(rs), sum(u["sent"] for u in rs)
        ok = within(h, bin_ms, 1.0)
        out["reliability_load_dl"] = {"value": ok / sent if sent else None,
                                      "detail": {"packets": sent, "within_1ms": ok,
                                                 "failure_rate_upper95": poisson_upper(sent - ok) / sent if sent else None,
                                                 "latency": hist_stats(h, bin_ms)}}
    mm = [u for r in runs for u in recs(r, "MIoT-1", "ul")]
    sent = sum(u["sent"] for u in mm)
    if sent:
        frac = sum(u["delivered"] for u in mm) / sent
        dens = m0.get("mmtcDensityPerKm2", 0)
        out["connection_density"] = {"value": dens if frac >= 0.99 else 0.0,
                                     "detail": {"reports": sent, "delivered_frac": frac, "density_tested": dens,
                                                "note": "traffic volume of that density; random access not simulated"}}
    return out


def peak_kpis(runs, direction):
    bw_hz = runs[0]["meta"]["bandwidthHz"]
    best = 0.0
    for r in runs:
        dur = r["meta"]["simTime"] - r["kpi"]["kpiStartS"]
        for u in recs(r, "eMBB-1", direction):
            best = max(best, u["rxBits"] / dur / 1e6)
    return {f"peak_rate_{direction}": {"value": best, "detail": {"measured": True}},
            f"peak_se_{direction}": {"value": best * 1e6 / bw_hz}}


def status(key, v):
    if v is None:
        return "NO DATA"
    _, req, _, sense, _ = IMT2020[key]
    ok = v >= req if sense == ">=" else v <= req + 1e-12
    return "PASS" if ok else "FAIL"


def status6g(key, v):
    if key not in IMT2030 or v is None:
        return ""
    lo, hi = IMT2030[key]
    better = (lambda a, b: a <= b) if lo > hi else (lambda a, b: a >= b)
    if better(v, hi):
        return "meets top of range"
    if better(v, lo):
        return "inside range"
    return "below range"


def fmt(v, key):
    if v is None:
        return "-"
    unit = IMT2020[key][2] if key in IMT2020 else ""
    if "prob" in unit:
        return f"1-{1 - v:.1e}" if v < 1 else "1 (no failures)"
    if unit == "devices/km2":
        return f"{v:.0e}"
    if abs(v) >= 1000:
        return f"{v:,.0f}"
    return f"{v:.3g}"


def build(root, out):
    runs = load_runs(root)
    groups = defaultdict(list)
    for r in runs:
        groups[group_key(r["meta"])].append(r)
    profiles = sorted({k[0] for k in groups})
    res = {p: {} for p in profiles}       # profile -> kpi -> {value, detail, policy}
    by_policy = defaultdict(dict)         # (profile, policy) -> kpis of load runs
    by_cells = defaultdict(dict)          # (profile, cells) -> unloaded latency / reliability kpis
    for (prof, traffic, d, speed, pol, ncell), rs in sorted(groups.items()):
        if traffic == "kpi-latency":
            k = latency_kpis(rs) if speed == 0 else interruption_kpis(rs)
            if speed > 0:
                k["mobility_speed"] = {"value": speed, "detail": {"runs": len(rs)}}
            else:
                by_cells[(prof, ncell)] = dict(k, seeds=len(rs))
                # user-plane latency and reliability are defined for an unloaded user without
                # handovers: the isolated-cell runs are the measurement when they exist
                if any(g[0] == prof and g[1] == traffic and g[3] == 0 and g[5] == 1 for g in groups) and ncell != 1:
                    continue
        elif traffic == "kpi-load":
            k = load_kpis(rs, d)
            by_policy[(prof, pol)].update(k)
        elif traffic == "kpi-peak":
            k = peak_kpis(rs, d)
        else:
            continue
        for key, v in k.items():
            v = dict(v, policy=pol, seeds=len(rs))
            cur = res[prof].get(key)
            # several policies: report the orchestrated one (PRISM), others go to the comparison table
            if cur is None or pol.startswith("orch") or (key == "mobility_speed" and v["value"] > cur["value"]):
                res[prof][key] = v
    for p in profiles:
        res[p]["bandwidth"] = {"value": PROFILE_RADIO.get(p, {}).get("bw_mhz"), "policy": "-"}

    lines = ["# PRISM against 5G (IMT-2020) and 6G (IMT-2030) performance requirements", "",
             f"Runs read: {len(runs)} (from {', '.join('`' + os.path.basename(os.path.normpath(r)) + '`' for r in ([root] if isinstance(root, str) else root))}). "
             "Generated by `orchestrator/imt_report.py`.", "",
             "**5G**: ITU-R M.2410 minimum requirements; PASS/FAIL. **6G**: ITU-R M.2160 capability ranges "
             "(the IMT-2030 minimum requirements, ITU-R M.2576, were completed in 2026 but their values are "
             "not public), shown as a position in the range, not as pass/fail.", ""]
    hdr = "| KPI | 5G minimum | " + " | ".join(profiles) + " | 6G target range |"
    lines += [hdr, "|" + "---|" * (3 + len(profiles))]
    for key, (label, req, unit, sense, note) in IMT2020.items():
        reqs = (f"{sense} {fmt(req, key)} {unit}" if "prob" not in unit else f">= {fmt(req, key)}")
        cells = []
        for p in profiles:
            if key in NOT_MODELLED and NOT_MODELLED[key] and key not in res[p]:
                cells.append("not modelled")
                continue
            v = res[p].get(key, {}).get("value")
            if v is None:
                cells.append("-")
                continue
            s6 = status6g(key, v)
            cells.append(f"{fmt(v, key)} **{status(key, v)}**" + (f"<br>6G: {s6}" if s6 else ""))
        rng = IMT2030.get(key)
        r6 = "-" if rng is None else (f"{fmt(rng[0], key)} to {fmt(rng[1], key)}")
        lines.append(f"| {label}" + (f" ({note})" if note else "") + f" | {reqs} | " + " | ".join(cells) + f" | {r6} |")
    lines += ["", "6G requirements with no 5G counterpart:", ""]
    lines += [f"- {a}: {b} - {c}" for a, b, c in IMT2030_ONLY]

    lines += ["", "## Peak data rate by analysis (TS 38.306 4.1.2)", "",
              "ITU evaluates peak data rate analytically. The simulator has one spatial layer (the ns-3 mmWave "
              "module has no MIMO); the formula shows what each carrier gives with the layers and carriers "
              "a 5G/6G device uses.", "",
              "| Profile | Carrier | 1 layer DL | 4 layers DL | 8 layers DL | carriers for 20 Gbit/s at 8 layers (5G) | for 50 Gbit/s (6G low end) |",
              "|---|---|---|---|---|---|---|"]
    for p in profiles:
        pr = PROFILE_RADIO.get(p)
        if not pr:
            continue
        one = ts38306_peak_mbps(pr["nprb"], pr["mu"], pr["qm"], 1, pr["fr"])
        lines.append(f"| {p} | {pr['band']}, {pr['bw_mhz']} MHz, mu={pr['mu']}, {2 ** pr['qm']}-QAM | "
                     f"{one / 1e3:.2f} Gbit/s | {4 * one / 1e3:.2f} Gbit/s | {8 * one / 1e3:.2f} Gbit/s | "
                     f"{math.ceil(20e3 / (8 * one))} | {math.ceil(50e3 / (8 * one))} |")

    pol_rows = sorted(by_policy)
    if pol_rows:
        lines += ["", "## What the slicing policy changes under full eMBB load", "",
                  "| Profile | Policy | eMBB 5th pct rate DL (Mbit/s) | avg SE DL | URLLC within 1 ms under load | URLLC p99.999 (ms) |",
                  "|---|---|---|---|---|---|"]
        for prof, pol in pol_rows:
            k = by_policy[(prof, pol)]
            if "reliability_load_dl" not in k:
                continue
            lat = k["reliability_load_dl"]["detail"]["latency"]
            lines.append(f"| {prof} | {pol} | {fmt(k['user_rate_dl']['value'], 'user_rate_dl')} | "
                         f"{fmt(k['avg_se_dl']['value'], 'avg_se_dl')} | "
                         f"{fmt(k['reliability_load_dl']['value'], 'reliability_load_dl')} | {lat.get('p99999_ms', '-')} |")

    cell_rows = sorted(by_cells)
    if len({c for _, c in cell_rows}) > 1:
        lines += ["", "## Unloaded latency and reliability: isolated cell vs 3-cell network", "",
                  "The same unloaded probe test (32 B every 1 ms) on one cell and on the 3-cell network (ISD 200 m, "
                  "Threshold handovers). The main table uses the isolated cell. The probes are the only traffic, so "
                  "the differences come from the radio layout, not from slicing. On 3 cells UEs change serving cell "
                  "about 2 times per second even when static, and delays above 10 ms and losses appear also for "
                  "UEs that never hand over: at 3.5 GHz and 7 GHz the isolated cell is clearly better. At 28 GHz "
                  "it is not: UEs up to 120 m from a single gNB suffer blockage, so one cell is about as poor as "
                  "the denser 3-cell layout.", "",
                  "| Profile | Cells | seeds | URLLC mean DL (ms) | URLLC mean UL (ms) | URLLC within 1 ms DL | URLLC within 1 ms UL | eMBB mean DL (ms) |",
                  "|---|---|---|---|---|---|---|---|"]
        for prof, c in cell_rows:
            k = by_cells[(prof, c)]
            g = lambda key: k.get(key, {}).get("value")
            lines.append(f"| {prof} | {c} | {k['seeds']} | {fmt(g('up_latency_urllc_dl'), 'up_latency_urllc_dl')} | "
                         f"{fmt(g('up_latency_urllc_ul'), 'up_latency_urllc_ul')} | "
                         f"{fmt(g('reliability_dl'), 'reliability_dl')} | {fmt(g('reliability_ul'), 'reliability_ul')} | "
                         f"{fmt(g('up_latency_embb_dl'), 'up_latency_embb_dl')} |")

    lines += ["", "## How each KPI is measured, and deviations from ITU-R M.2412", "",
              "- Delays are one-way, application to application, with no core-network delay (edge UPF, 0 ms "
              "links): the radio network's contribution, as in the user-plane latency definition. Resolution 10 us.",
              "- User plane latency: mean over the unloaded `kpi-latency` runs (32 B packets every 1 ms per probe UE), "
              "taken from single-cell runs when they exist (one unloaded user, no handovers, as in the definition). "
              "Uplink is grant-based (scheduling request / buffer status report), as in the ns-3 mmWave module: "
              "a request-grant cycle takes several slots, so with 0.25 ms slots (numerology 2) almost no uplink "
              "packet arrives within 1 ms, and with 0.125 ms slots (numerology 3) most but not all do. 5G URLLC "
              "uplink uses configured grants (TS 38.214 6.1.2.3) to remove that cycle; the module does not model them.",
              "- Reliability: share of URLLC 32 B packets delivered within 1 ms, lost packets counted as failures; "
              "the 95 % upper bound on the failure rate is in the JSON output.",
              "- User experienced data rate, spectral efficiencies, area traffic capacity: full-buffer eMBB "
              "(`kpi-load`, 10 UEs per cell as in M.2412 dense urban) on 3 cells with inter-site distance "
              "200 m. M.2412 uses 19 sites x 3 sectors with wrap-around and 80 % indoor users: with 3 cells "
              "the network sees less interference, so these values are optimistic.",
              "- Area traffic capacity is an indoor-hotspot requirement (ITU uses a 20 m ISD there); it is computed "
              "here on the dense-urban layout and is not comparable one to one.",
              "- Connection density: mMTC reports (32 B, one per device every 2 h) generated for the configured "
              "density on the gateway UEs; 99 % must arrive within 10 s. Random access of individual devices is "
              "not simulated (ideal RRC), so this checks the traffic volume, not the access procedure.",
              "- Mobility interruption: largest reception gap of the 1 ms probe around each NR handover, minus "
              "the probe period. Mobility speed: the highest speed at which the latency runs were made.",
              "- Peak data rate and peak spectral efficiency: measured with one full-buffer UE 20 m from the gNB "
              "(one layer); the analytical table gives the standard figure.",
              "- Control plane latency, positioning, sensing, energy efficiency: not modelled by this simulator."]
    with open(out + ".md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(out + ".json", "w") as f:
        json.dump({"results": res, "by_policy": {f"{a}|{b}": v for (a, b), v in by_policy.items()},
                   "requirements_imt2020": {k: v[:4] for k, v in IMT2020.items()},
                   "targets_imt2030_m2160": IMT2030}, f, indent=1, default=str)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="+", help="one or more campaign folders")
    ap.add_argument("--out", default="IMT_COMPLIANCE")
    a = ap.parse_args()
    build(a.root, a.out)
    print(f"wrote {a.out}.md and {a.out}.json")
