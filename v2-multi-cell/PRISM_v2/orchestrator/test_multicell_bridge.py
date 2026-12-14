"""
test_multicell_bridge.py — checks the multi-cell (v2) ns-3 <-> orchestrator control loop over the full
120 s timeline without running ns-3: a stand-in sends network KPIs plus per-cell KPIs for 3 cells
through the same FIFOs every 100 ms, with unequal load per cell.

    python3 test_multicell_bridge.py        (Linux / WSL; standard library only)

Passes if: every reply parses and carries exactly one quota set per cell; eMBB-2 is active only in
[30 s, 100 s) in every cell; URLLC-2 is rejected network-wide; no cell's quotas exceed the 12 data
symbols per slot; the busier cell gets more eMBB-1 quota during the flash crowd; the rule audit
of every cell reports 0 violations; and the anomaly monitor runs through the whole timeline without
error and flags the flash crowd, the IoT storm and the URLLC burst of the stand-in traffic.
"""
import json
import os
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import ns3_bridge  # noqa: E402
import slice_profiles  # noqa: E402
from anomaly_monitor import AnomalyMonitor  # noqa: E402
from multicell import MultiCellOrchestrator  # noqa: E402

N_CELLS = 3
LOAD = [1.0, 0.7, 1.3]   # relative load of each cell (cell 2 is the hotspot)


def cell_demand(t):
    embb1_users = 6 if t < 40 else 6 + min(16, (t - 40) / 15 * 16) if t < 70 else max(6, 22 - (t - 70) / 10 * 16)
    return {
        "URLLC-1": 0.64e6 + (1.6e6 if 90 <= t < 92 else 0),
        "eMBB-1": embb1_users * 12e6,
        "MIoT-1": 0.8e6 + (1.33e6 if 60 <= t < 63 else 0),
        "eMBB-2": 32e6 if 30 <= t < 100 else 0.0,
    }


def message(t, bits_per_symbol=6000.0):
    if t <= 0:
        return {"t": t, "kpis": {}, "cells": [{} for _ in range(N_CELLS)]}
    d = cell_demand(t)
    kpis = {n: {"demand_bps": v * sum(LOAD), "backlog_bits": 0.0, "bits_per_prb": bits_per_symbol,
                "delay_ok_frac": 1.0, "delay_ok_frac_design": 1.0, "tput_ok": True, "loss_rate": 0.0}
            for n, v in d.items()}
    cells = [{n: {"demand_bps": v * LOAD[c], "backlog_bits": 0.0, "bits_per_prb": bits_per_symbol, "ues": 3}
              for n, v in d.items()} for c in range(N_CELLS)]
    return {"t": t, "kpis": kpis, "cells": cells}


def fake_ns3(kpi_path, ctrl_path, replies, errors):
    try:
        with open(kpi_path, "w") as kout, open(ctrl_path, "r") as cin:
            steps = [0.0] + [round(0.1 * i, 1) for i in range(1, 1201)]
            for t in steps:
                kout.write(json.dumps(message(t)) + "\n")
                kout.flush()
                line = cin.readline()
                if not line:
                    raise RuntimeError(f"no reply at t={t}")
                replies.append((t, line.strip()))
            kout.write('{"done":true}\n')
            kout.flush()
    except Exception as e:  # surfaced by the main thread
        errors.append(e)


def parse(line):
    """-> (active set, {cell: {slice: quota}}); raises on any malformed token."""
    active, cells, mode, cell = set(), {}, None, None
    toks = line.split()
    i = 0
    while i < len(toks):
        tok = toks[i]
        if tok in ("ACTIVE", "QUOTA"):
            mode = tok
        elif tok == "CQ":
            cell = int(toks[i + 1])
            if cell in cells:
                raise ValueError(f"cell {cell} twice")
            cells[cell] = {}
            mode = "CQ"
            i += 1
        elif mode == "ACTIVE":
            active.update(x for x in tok.split(",") if x)
        elif mode == "CQ":
            name, val = tok.split("=")
            cells[cell][name] = float(val)
        else:
            raise ValueError(f"unexpected token {tok!r}")
        i += 1
    return active, cells


def main():
    ns3_bridge.configure_carrier()
    specs = slice_profiles.catalogue()
    orch = MultiCellOrchestrator(N_CELLS, predictive=True)
    from ts28531 import ProvisioningMnS
    orch = ProvisioningMnS(orch)  # as in ns3_bridge.run()
    tmp = tempfile.mkdtemp(prefix="prism_mc_test_")
    kpi, ctrl = os.path.join(tmp, "kpi"), os.path.join(tmp, "ctrl")
    os.mkfifo(kpi)
    os.mkfifo(ctrl)
    replies, errors, log = [], [], []
    th = threading.Thread(target=fake_ns3, args=(kpi, ctrl, replies, errors), daemon=True)
    th.start()
    monitor = AnomalyMonitor()
    ns3_bridge.control_loop(kpi, ctrl, orch, specs, log, monitor=monitor)
    th.join(timeout=10)
    os.remove(kpi)
    os.remove(ctrl)
    os.rmdir(tmp)

    failures = []
    if errors:
        failures.append(f"stand-in error: {errors[0]}")
    if len(replies) != 1201:
        failures.append(f"expected 1201 replies, got {len(replies)}")
    n_units = ns3_bridge.NS3_CARRIER["n_prb"]
    hot_more = 0
    flash = 0
    for t, line in replies:
        try:
            active, cells = parse(line)
        except Exception as e:
            failures.append(f"t={t}: unparseable reply {line!r}: {e}")
            continue
        if sorted(cells) != list(range(N_CELLS)):
            failures.append(f"t={t}: quota sets for cells {sorted(cells)}, expected 0..{N_CELLS - 1}")
            continue
        want_c = 30.0 <= t < 100.0
        if ("eMBB-2" in active) != want_c:
            failures.append(f"t={t}: eMBB-2 active={('eMBB-2' in active)} expected {want_c}")
        if "URLLC-2" in active:
            failures.append(f"t={t}: URLLC-2 must never be active")
        if t > 0 and not {"URLLC-1", "eMBB-1", "MIoT-1"} <= active:
            failures.append(f"t={t}: base slices not all active: {sorted(active)}")
        for c, q in cells.items():
            if sum(q.values()) > n_units + 1e-6:
                failures.append(f"t={t}: cell {c} quotas {sum(q.values()):.3f} exceed {n_units} symbols")
            if t > 0 and set(q) != active:
                failures.append(f"t={t}: cell {c} quotas for {sorted(q)} but active {sorted(active)}")
        if 45 <= t < 70:
            flash += 1
            hot_more += cells[2].get("eMBB-1", 0) > cells[1].get("eMBB-1", 0) + 1e-9
    if flash and hot_more < 0.9 * flash:
        failures.append(f"hotspot cell got more eMBB-1 quota in only {hot_more}/{flash} flash-crowd periods")
    rejected = [e for e in orch.events if e["operation"] == "allocateNsi" and e["slice"] == "URLLC-2"]
    if not rejected or "REJECTED" not in rejected[0]["result"]:
        failures.append(f"URLLC-2 not rejected: {rejected}")
    for i, c in enumerate(orch.cells):
        if "URLLC-2" in c.slices:
            failures.append(f"cell {i} holds a URLLC-2 instance")
    # TS 28.531 layer (the bridge wraps every orchestrator in it): managed objects at the end
    states = {o["dn"]: (o["attributes"]["administrativeState"], o["attributes"]["operationalState"])
              for o in orch.nrm() if o["class"] == "NetworkSlice"}
    want = {f"NetworkSlice={n}": ("UNLOCKED", "ENABLED") for n in ("URLLC-1", "eMBB-1", "MIoT-1")}
    if states != want:
        failures.append(f"NRM at the end {states}, expected {want}")
    if not any(n["notificationType"] == "notifyMOIDeletion" and n["objectInstance"] == "NetworkSlice=eMBB-2"
               for n in orch.notifications):
        failures.append("no notifyMOIDeletion for tenant C's network slice")
    if orch.audit_violations:
        failures.append(f"rule audit: {len(orch.audit_violations)} violations, e.g. {orch.audit_violations[:2]}")
    if monitor.error:
        failures.append(f"anomaly monitor: {monitor.error}")
    flagged = {a["slice"] for a in monitor.alarms if a["kind"] in ("demand_surge", "demand_drop")}
    if not {"eMBB-1", "MIoT-1", "URLLC-1"} <= flagged:
        failures.append(f"anomaly monitor flagged {sorted(flagged)}, expected eMBB-1, MIoT-1 and URLLC-1")
    mods = orch.modifications()
    if not mods or any("cell" not in m for m in mods):
        failures.append("modifyNsi records missing or without cell index")

    print(f"cells: {N_CELLS}, control periods (all cells): {orch.audit_checks}, "
          f"rule violations: {len(orch.audit_violations)}, quota changes: {len(mods)}")
    print(f"hotspot cell above the light cell for eMBB-1 in {hot_more}/{flash} flash-crowd periods")
    print(f"anomaly monitor: {monitor.checks} checks, alarms "
          f"{[(a['t_s'], a['slice'], a['kind']) for a in monitor.alarms]}")
    for e in orch.events:
        print(f"  t={e['t_s']:>6}  {e['operation']:<14} {e['slice']:<8} {e['result']}")
    if failures:
        print("FAIL")
        for f in failures[:20]:
            print("  -", f)
        sys.exit(1)
    print("PASS")


if __name__ == "__main__":
    main()
