"""
test_ns3_bridge.py — checks the ns-3 <-> orchestrator control loop over the full 120 s timeline
without running ns-3: a stand-in sends per-slice KPIs through the same FIFOs every 100 ms.

    python3 test_ns3_bridge.py        (Linux / WSL; standard library only)

Passes if: eMBB-2 is active only in [30 s, 100 s), URLLC-2 is rejected, quotas never exceed the
12 data symbols per slot, every reply parses, and the rule audit reports 0 violations.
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


def synthetic_kpis(t, bits_per_symbol=6000.0):
    embb1_users = 6 if t < 40 else 6 + min(16, (t - 40) / 15 * 16) if t < 70 else max(6, 22 - (t - 70) / 10 * 16)
    k = {
        "URLLC-1": 0.64e6 + (1.6e6 if 90 <= t < 92 else 0),
        "eMBB-1": embb1_users * 12e6,
        "MIoT-1": 0.8e6 + (1.33e6 if 60 <= t < 63 else 0),
        "eMBB-2": 32e6 if 30 <= t < 100 else 0.0,
    }
    return {n: {"demand_bps": d, "backlog_bits": 0.0, "bits_per_prb": bits_per_symbol,
                "delay_ok_frac": 1.0, "tput_ok": True, "loss_rate": 0.0} for n, d in k.items()}


def fake_ns3(kpi_path, ctrl_path, replies, errors):
    try:
        with open(kpi_path, "w") as kout, open(ctrl_path, "r") as cin:
            steps = [0.0] + [round(0.1 * i, 1) for i in range(1, 1201)]
            for t in steps:
                msg = {"t": t, "kpis": synthetic_kpis(t) if t > 0 else {}}
                kout.write(json.dumps(msg) + "\n")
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
    active, quotas, mode = set(), {}, None
    for tok in line.split():
        if tok in ("ACTIVE", "QUOTA"):
            mode = tok
        elif mode == "ACTIVE":
            active.update(x for x in tok.split(",") if x)
        elif mode == "QUOTA":
            name, val = tok.split("=")
            quotas[name] = float(val)
    return active, quotas


def main():
    ns3_bridge.configure_carrier()
    from orchestrator import SliceOrchestrator
    specs = slice_profiles.catalogue()
    orch = SliceOrchestrator(predictive=True)
    from ts28531 import ProvisioningMnS
    orch = ProvisioningMnS(orch)  # as in ns3_bridge.run()
    tmp = tempfile.mkdtemp(prefix="prism_test_")
    kpi, ctrl = os.path.join(tmp, "kpi"), os.path.join(tmp, "ctrl")
    os.mkfifo(kpi)
    os.mkfifo(ctrl)
    replies, errors, log = [], [], []
    th = threading.Thread(target=fake_ns3, args=(kpi, ctrl, replies, errors), daemon=True)
    th.start()
    ns3_bridge.control_loop(kpi, ctrl, orch, specs, log)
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
    for t, line in replies:
        active, quotas = parse(line)
        want_c = 30.0 <= t < 100.0
        if ("eMBB-2" in active) != want_c:
            failures.append(f"t={t}: eMBB-2 active={('eMBB-2' in active)} expected {want_c}")
        if "URLLC-2" in active:
            failures.append(f"t={t}: URLLC-2 must never be active")
        if not {"URLLC-1", "eMBB-1", "MIoT-1"} <= active:
            failures.append(f"t={t}: base slices not all active: {sorted(active)}")
        if sum(quotas.values()) > n_units + 1e-6:
            failures.append(f"t={t}: quotas {sum(quotas.values()):.3f} exceed {n_units} symbols")
    rejected = [e for e in orch.events if e["operation"] == "allocateNsi" and e["slice"] == "URLLC-2"]
    if not rejected or "REJECTED" not in rejected[0]["result"]:
        failures.append(f"URLLC-2 not rejected: {rejected}")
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

    print(f"control periods: {orch.audit_checks}, rule violations: {len(orch.audit_violations)}")
    for e in orch.events:
        if e["operation"] != "modifyNsi":
            print(f"  t={e['t_s']:>6}  {e['operation']:<14} {e['slice']:<8} {e['result']}")
    if failures:
        print("FAIL")
        for f in failures[:20]:
            print("  -", f)
        sys.exit(1)
    print("PASS")


if __name__ == "__main__":
    main()
