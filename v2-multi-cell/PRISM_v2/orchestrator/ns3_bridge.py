"""
ns3_bridge.py — runs one ns-3 PRISM slicing simulation, closing the loop with the orchestrator.

For the orchestrated policies the ns-3 scenario (scratch/prism-slice/prism-slice-5g.cc) sends
per-slice KPIs every 100 ms over a FIFO; this process runs the TS 28.531 lifecycle and the
orchestrator and answers with the active slice set and quotas (data symbols per slot). With several
NR cells (v2) ns-3 also reports each cell's demand/backlog/efficiency and gets per-cell quotas from
one allocation engine per cell (multicell.py).

Resource unit in ns-3: one OFDM data symbol per slot (the mmWave module is TDMA: 12 data symbols
per slot on the whole carrier; 0.25 ms slots with numerology 2, 0.125 ms with numerology 3).

Policies: shared | static | priority (ns-3 only) | orch_reactive (orchestrator, no forecast) |
orch (v2 orchestrator) | orch_v1 (the v1 controller: v1 forecasters and v1 4 MB RLC buffers).

Runs inside WSL (needs only the Python standard library):
    python3 ns3_bridge.py --policy orch --scenario in_contract --seed 1 --cells 3 --out <dir>
"""
import argparse
import collections
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import slice_profiles  # noqa: E402

NS3_ROOT = os.environ.get("NS3_ROOT", os.path.expanduser("~/ns-3-mmwave-oran"))
EMBB2_WINDOW = (30.0, 100.0)
V1_FORECASTERS = os.path.join(HERE, "models", "slice_forecasters_v1.json")
V1_BUFFER_KB = 4096   # v1 RLC transmit buffer (orch_v1 keeps it; v2 runs pass --bufferKb)

# Carrier as seen by the ns-3 scheduler: n78, 100 MHz, 60 kHz SCS -> 139 RBs x 12 subcarriers per
# symbol, 1 reference subcarrier per RB, 12 data symbols per slot.
NS3_CARRIER = {
    "band": "n78 (3.5 GHz)",
    "bandwidth_mhz": 100,
    "scs_khz": 60,
    "n_prb": 12,              # resource units per slot = OFDM data symbols (TDMA)
    "slot_ms": 0.25,
    "re_per_prb_slot": 139 * 12,
    "overhead": 1.0 / 12,
    "resource_unit": "OFDM data symbol per slot",
}


def carrier_for(numerology=2, bandwidth_mhz=100):
    """NS3_CARRIER for another numerology (3 = 120 kHz, 0.125 ms slots). Numerology 2 at 100 MHz
    returns exactly NS3_CARRIER."""
    if numerology not in (2, 3):
        raise ValueError("numerology must be 2 or 3")
    scs_khz = 15 * 2 ** numerology
    n_rb = -(-int(round(bandwidth_mhz * 1e3)) // (12 * scs_khz))    # ceil(bw / (12 * scs))
    c = dict(NS3_CARRIER)
    c.update({"bandwidth_mhz": bandwidth_mhz, "scs_khz": scs_khz, "slot_ms": 1.0 / 2 ** numerology,
              "re_per_prb_slot": n_rb * 12})
    return c


# --radioProfile of the ns-3 scenario -> (numerology, bandwidth MHz); must match prism-slice-5g.cc
RADIO_PROFILES = {"v1": (2, 100), "5g-fr1": (2, 100), "5g-fr2": (3, 400), "6g-fr3": (3, 400)}


def _arg(extra, name):
    """Last value of --name=value in the extra ns-3 arguments (ns-3's CommandLine: last one wins)."""
    val = None
    for a in extra:
        if a.startswith(f"--{name}="):
            val = a.split("=", 1)[1]
    return val


def configure_carrier(carrier=None):
    slice_profiles.CARRIER.clear()
    slice_profiles.CARRIER.update(carrier or NS3_CARRIER)


def find_binary():
    d = os.path.join(NS3_ROOT, "build", "scratch", "prism-slice")
    if os.path.isdir(d):
        for f in sorted(os.listdir(d)):
            if "prism-slice-5g" in f:
                return os.path.join(d, f)
    raise FileNotFoundError(f"prism-slice-5g binary not found under {d}. Set NS3_ROOT to your "
                            "ns-3-mmwave-oran folder (export NS3_ROOT=...) and run ns3/install.sh first.")


def scale_events(events, scale):
    """Compress the lifecycle timeline by `scale` (robustness testing; 1.0 = the 120 s scenario)."""
    return [(t * scale, fn) for t, fn in events]


def lifecycle_events(specs):
    def start(o, t):
        for n in ["URLLC-1", "eMBB-1", "MIoT-1"]:
            if o.allocate_nsi(specs[n], t):
                o.activate_nsi(n, t)

    def add_tenant_c(o, t):
        if o.allocate_nsi(specs["eMBB-2"], t):
            o.activate_nsi("eMBB-2", t)

    def request_urllc2(o, t):
        o.allocate_nsi(specs["URLLC-2"], t)

    def remove_tenant_c(o, t):
        if "eMBB-2" in o.slices and o.slices["eMBB-2"].state == "ACTIVE":
            o.deactivate_nsi("eMBB-2", t)

    def decommission_tenant_c(o, t):
        if "eMBB-2" in o.slices:
            o.deallocate_nsi("eMBB-2", t)

    return [(0.0, start), (EMBB2_WINDOW[0], add_tenant_c), (50.0, request_urllc2),
            (EMBB2_WINDOW[1], remove_tenant_c), (110.0, decommission_tenant_c)]


def full_lifecycle_events(specs):
    """Create -> automatic scaling -> teardown for every slice type within 48 s of the scenario
    (tenant C's traffic starts at 30 s, the eMBB-1 flash crowd at 40 s)."""
    def create(names):
        def fn(o, t):
            for n in names:
                if o.allocate_nsi(specs[n], t):
                    o.activate_nsi(n, t)
        return fn

    def deactivate(n):
        return lambda o, t: o.deactivate_nsi(n, t) if n in o.slices and o.slices[n].state == "ACTIVE" else None

    def deallocate(n):
        return lambda o, t: o.deallocate_nsi(n, t) if n in o.slices else None

    return [(0.0, create(["URLLC-1", "eMBB-1", "MIoT-1"])), (30.0, create(["eMBB-2"])),
            (34.0, deactivate("MIoT-1")), (35.0, deallocate("MIoT-1")),
            (37.0, deactivate("URLLC-1")), (38.0, deallocate("URLLC-1")),
            (45.0, deactivate("eMBB-2")), (46.0, deallocate("eMBB-2")),
            (47.0, deactivate("eMBB-1")), (47.5, deallocate("eMBB-1"))]


def autonomous_events(specs):
    """The scenario without the tenant's teardown requests: tenant C's traffic ends at 100 s and the
    autonomy agent (autonomy.py) has to detect the idle slice and tear it down on its own."""
    return [e for e in lifecycle_events(specs) if e[0] < EMBB2_WINDOW[1]]


FLASH_REQUEST_S = 50.0   # inside the eMBB-1 flash crowd (ramp 40-55 s, peak until 70 s)


def flash_admission_events(specs):
    """Tenant C asks for its slice during the eMBB-1 flash crowd instead of before it. Its contracted
    guarantee still fits (R6 accepts), but the running slices' forecast demand leaves no room, so
    predictive admission (R6b) - or the anomaly guard R6c - decides the request."""
    ev = [e for e in lifecycle_events(specs) if e[0] != EMBB2_WINDOW[0]]

    def add_tenant_c(o, t):
        if o.allocate_nsi(specs["eMBB-2"], t):
            o.activate_nsi("eMBB-2", t)

    return sorted(ev + [(FLASH_REQUEST_S, add_tenant_c)], key=lambda e: e[0])


LIFECYCLES = {"scenario": lifecycle_events, "full": full_lifecycle_events,
              "autonomous": autonomous_events, "flash_admission": flash_admission_events}


def control_loop(kpi_path, ctrl_path, orch, specs, log, lifecycle="scenario", monitor=None,
                 event_scale=1.0, agent=None, lag_periods=0, ai_ctrl=None, kpi_log=None):
    """lag_periods > 0: each quota set reaches the RAN `lag_periods` control periods after it was
    computed (E2/O1 reconfiguration delay); the ACTIVE list is applied at once.
    ai_ctrl (v2.2): the AI controller inside `orch`; its URLLC MCS back-off travels with the quotas
    of the same decision ("PARAM urllcMcsBackoff=v"), so it sees the same actuation lag.
    kpi_log (v2.2): open file; every online KPI message is logged with the decision (AI training data)."""
    events = sorted(scale_events(LIFECYCLES[lifecycle](specs), event_scale), key=lambda e: e[0])
    li = 0
    pending = collections.deque()
    with open(kpi_path, "r") as kin, open(ctrl_path, "w") as cout:
        for line in kin:
            msg = json.loads(line)
            if msg.get("done"):
                break
            t = float(msg["t"])
            while li < len(events) and events[li][0] <= t + 1e-9:
                events[li][1](orch, t)
                li += 1
            kpis = msg.get("kpis", {})
            cells = msg.get("cells")
            if cells is not None:
                # multi-cell: one quota set per cell
                per_cell = orch.control_step(t, kpis, cells) if kpis else [{} for _ in cells]
                active = sorted(orch.active().keys())
                quota_part = " ".join(
                    f"CQ {i} " + " ".join(f"{n}={q:.6f}" for n, q in qc.items())
                    for i, qc in enumerate(per_cell))
                log.append({"t": t, "quotas_per_cell": per_cell, "active": active})
            else:
                quotas = orch.control_step(t, kpis) if kpis else {}
                active = sorted(orch.active().keys())
                quota_part = " ".join(f"{n}={q:.6f}" for n, q in quotas.items())
                ai_last = ai_ctrl.last if ai_ctrl is not None and kpis else None
                if ai_last is not None:
                    quota_part += ai_ctrl.control_suffix()
                entry = {"t": t, "quotas": quotas, "active": active}
                if ai_last is not None:
                    entry["ai"] = {"margins": ai_last["margins"], "urllc_mcs_backoff": ai_last["urllc_mcs_backoff"]}
                log.append(entry)
                if kpi_log is not None and kpis:
                    kpi_log.write(json.dumps({"t": t, "active": active, "kpis": kpis, "quotas": quotas,
                                              "ai": ai_last}) + "\n")
            pending.append(quota_part)
            while len(pending) > lag_periods + 1:
                pending.popleft()
            cout.write("ACTIVE " + ",".join(active) + " QUOTA " + pending[0] + "\n")
            cout.flush()
            alarms = []
            if monitor is not None and kpis:
                # anomaly monitor: watches the active slices' network KPIs
                alarms = monitor.update(t, {n: kpis[n] for n in active if n in kpis})
            if agent is not None:
                # v2.1 closed loop: alarms act on margins/admission; idle slices are torn down
                agent.on_alarms(t, alarms)
                agent.observe(t, kpis, cells)


# autonomy modes (v2.2): which of the two closed loops of autonomy.py are on.
#   full      both (the v2.1 behaviour of --autonomy)
#   alarms    anomaly alarms act on margin and admission; no autonomous teardown
#   teardown  idle slices are torn down; alarms do not act
AUTONOMY_MODES = {"full": {}, "alarms": {"teardown": False}, "teardown": {"anomaly_actions": False}}


def autonomy_mode(autonomy):
    """False/None -> None (no agent); True -> 'full' (v2.1); or one of AUTONOMY_MODES."""
    if not autonomy:
        return None
    mode = "full" if autonomy is True else autonomy
    if mode not in AUTONOMY_MODES:
        raise ValueError(f"unknown autonomy mode {autonomy!r} (choose from {sorted(AUTONOMY_MODES)})")
    return mode


def run(policy, scenario, seed, out_dir, sim_time=120.0, predictive=True, extra=None, lifecycle="scenario",
        score_against=None, cells=1, numerology=2, event_scale=1.0, autonomy=False, lag_ms=0.0,
        ai=None, ai_policy=None, ai_explore_prob=0.5):
    """policy: shared | static | priority | orch | orch_reactive (orchestrator without forecast) |
    orch_v1 (v1 controller: v1 forecasters, v1 RLC buffer). cells > 1 = v2 multi-cell network.
    ai (v2.2, single cell): "ai" = the trained policy decides margins and URLLC link protection;
    "explore" = randomised decisions for training data (seeded by the run seed)."""
    os.makedirs(out_dir, exist_ok=True)
    binary = find_binary()
    forecaster_file = None
    extra = list(extra or [])
    if policy == "orch_reactive":
        policy, predictive = "orch", False
    elif policy == "orch_v1":
        policy = "orch"
        forecaster_file = V1_FORECASTERS
        extra = extra + [f"--bufferKb={V1_BUFFER_KB}"]   # later value wins in ns-3's CommandLine
    profile = _arg(extra, "radioProfile")
    bandwidth_mhz = 100
    if profile is not None:
        if profile not in RADIO_PROFILES:
            raise ValueError(f"unknown --radioProfile {profile}")
        numerology, bandwidth_mhz = RADIO_PROFILES[profile]
    if _arg(extra, "numerology") is not None:
        numerology = int(_arg(extra, "numerology"))
    if _arg(extra, "bandwidth") is not None:
        bandwidth_mhz = float(_arg(extra, "bandwidth")) / 1e6
    args = [binary, f"--policy={policy}", f"--scenario={scenario}", f"--simTime={sim_time}",
            f"--outDir={out_dir}", f"--RngRun={seed}", f"--nCells={cells}",
            f"--numerology={numerology}", f"--eventScale={event_scale}"] + [
                a for a in extra if not a.startswith("--numerology=")]
    t0 = time.time()
    stderr_path = os.path.join(out_dir, "ns3_stderr.txt")
    if policy != "orch":
        with open(stderr_path, "w") as err:
            rc = subprocess.call(args, stdout=subprocess.DEVNULL, stderr=err, cwd=out_dir)
        return {"rc": rc, "wall_s": time.time() - t0}

    carrier = carrier_for(numerology, bandwidth_mhz)
    configure_carrier(carrier)
    from orchestrator import SliceOrchestrator
    specs = slice_profiles.catalogue()
    score_against = score_against or os.environ.get("PRISM_SCORE_AGAINST", "design")
    kw = dict(predictive=predictive, score_against=score_against, forecaster_file=forecaster_file)
    ai_ctrl = None
    if ai:
        if cells > 1:
            raise ValueError("the AI decision-maker is single-cell only (cells=1)")
        from prism_ai.controller import AIController
        ai_ctrl = AIController(specs, mode=ai, policy_file=ai_policy, seed=10007 + int(seed),
                               forecaster_file=forecaster_file, explore_prob=ai_explore_prob)
    if cells > 1:
        from multicell import MultiCellOrchestrator
        orch = MultiCellOrchestrator(cells, **kw)
    else:
        orch = SliceOrchestrator(ai=ai_ctrl, **kw)
    from ts28531 import ProvisioningMnS
    orch = ProvisioningMnS(orch)   # TS 28.531 provisioning + TS 28.541 managed objects around the engine
    from anomaly_monitor import AnomalyMonitor
    monitor = AnomalyMonitor()
    agent = None
    mode = autonomy_mode(autonomy)
    if mode:
        from autonomy import AutonomyAgent
        agent = AutonomyAgent(orch, **AUTONOMY_MODES[mode])
    lag_periods = int(round(lag_ms / 100.0))
    tmp = tempfile.mkdtemp(prefix="prism_fifo_")
    kpi_path, ctrl_path = os.path.join(tmp, "kpi"), os.path.join(tmp, "ctrl")
    os.mkfifo(kpi_path)
    os.mkfifo(ctrl_path)
    args += [f"--kpiFifo={kpi_path}", f"--ctrlFifo={ctrl_path}"]
    ctrl_log = []
    kpi_log = open(os.path.join(out_dir, "kpi_log.jsonl"), "w") if cells == 1 else None
    with open(stderr_path, "w") as err:
        proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=err, cwd=out_dir)
        try:
            control_loop(kpi_path, ctrl_path, orch, specs, ctrl_log, lifecycle, monitor=monitor,
                         event_scale=event_scale, agent=agent, lag_periods=lag_periods,
                         ai_ctrl=ai_ctrl, kpi_log=kpi_log)
        finally:
            rc = proc.wait()
            if kpi_log is not None:
                kpi_log.close()
    os.remove(kpi_path)
    os.remove(ctrl_path)
    os.rmdir(tmp)

    steps = sorted(orch.step_ms)
    decision_ms = {"count": len(steps),
                   "mean": sum(steps) / len(steps) if steps else 0.0,
                   "p99": steps[int(0.99 * (len(steps) - 1))] if steps else 0.0,
                   "max": steps[-1] if steps else 0.0,
                   "control_period_ms": 100.0}
    mods = orch.modifications() if cells > 1 else [e for e in orch.events if e["operation"] == "modifyNsi"]
    with open(os.path.join(out_dir, "orchestrator.json"), "w") as f:
        json.dump({
            "carrier": carrier,
            "cells": cells,
            "event_scale": event_scale,
            "forecaster_file": os.path.basename(forecaster_file) if forecaster_file else "slice_forecasters.json",
            "predictive": predictive,
            "forecasters": {t: orch.bank.describe(t) for t in ("URLLC", "eMBB", "MIoT")} if orch.bank else None,
            "targets": orch.targets,
            "score_against": orch.score_against,
            "lifecycle_mode": lifecycle,
            "decision_time_ms": decision_ms,
            "lifecycle": [e for e in orch.events if e["operation"] != "modifyNsi"],
            "modifications": mods,
            "modifyNsi_count": len(mods),
            "audit": {"control_periods_checked": orch.audit_checks,
                      "rule_violations": len(orch.audit_violations),
                      "examples": orch.audit_violations[:10]},
            "admission": {n: s.spec.guaranteed_prb() for n, s in orch.slices.items()},
            "anomalies": monitor.report(),
            "actuation_lag_ms": lag_periods * 100.0,
            "autonomy": agent.report() if agent else None,
            "ai": ai_ctrl.describe() if ai_ctrl else None,
            "ts28531": orch.report(),
            "control": ctrl_log,
        }, f)
    return {"rc": rc, "wall_s": time.time() - t0}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--policy", default="orch",
                    choices=["shared", "static", "priority", "orch", "orch_reactive", "orch_v1"])
    ap.add_argument("--cells", type=int, default=3, help="NR cells (1 = the v1 single-cell layout)")
    ap.add_argument("--numerology", type=int, default=2, choices=[2, 3])
    ap.add_argument("--eventScale", type=float, default=1.0,
                    help="compress the scenario timeline (robustness testing only)")
    ap.add_argument("--scenario", default="in_contract", choices=["in_contract", "stress"])
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--simTime", type=float, default=120.0)
    ap.add_argument("--reactive", action="store_true", help="orchestrator without demand forecast")
    ap.add_argument("--scoreAgainst", choices=["design", "contract"], default=None,
                    help="latency target of the SLA score driving the margin (default: $PRISM_SCORE_AGAINST or design)")
    ap.add_argument("--lifecycle", default="scenario", choices=sorted(LIFECYCLES),
                    help="scenario = 120 s multi-tenant timeline; full = create/scale/teardown of every "
                         "slice type (use --simTime 48)")
    ap.add_argument("--autonomy", action="store_true",
                    help="v2.1 closed loop: anomaly alarms act on margins/admission, idle slices torn down")
    ap.add_argument("--autonomyMode", choices=sorted(AUTONOMY_MODES), default=None,
                    help="v2.2: switch on only one closed loop (alarms or teardown); full = --autonomy")
    ap.add_argument("--actuationLagMs", type=float, default=0.0,
                    help="delay before a quota set reaches the RAN (multiple of the 100 ms period)")
    ap.add_argument("--ai", choices=["ai", "explore"], default=None,
                    help="v2.2 AI decision-maker (single cell): ai = trained policy, explore = data collection")
    ap.add_argument("--aiPolicy", default=None, help="policy.json (default models/ai/policy.json)")
    ap.add_argument("--out", required=True)
    ap.add_argument("extra", nargs="*", help="extra ns-3 arguments, e.g. --cellRadius=150")
    a = ap.parse_args()
    r = run(a.policy, a.scenario, a.seed, a.out, a.simTime, predictive=not a.reactive, extra=a.extra,
            lifecycle=a.lifecycle, score_against=a.scoreAgainst, cells=a.cells, numerology=a.numerology,
            event_scale=a.eventScale, autonomy=a.autonomyMode or a.autonomy, lag_ms=a.actuationLagMs,
            ai=a.ai, ai_policy=a.aiPolicy)
    print(json.dumps(r))
    sys.exit(r["rc"])


if __name__ == "__main__":
    main()
