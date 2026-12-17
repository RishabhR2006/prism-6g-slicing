"""
test_combined.py - checks the v2.2 combined campaign without ns-3: the autonomy modes of the bridge,
the run plan, and the report end to end on small synthetic run folders.

    python3 test_combined.py
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import combined_campaign as cc  # noqa: E402
import combined_report as cr  # noqa: E402
import ns3_bridge  # noqa: E402
from autonomy import AutonomyAgent  # noqa: E402
from orchestrator import SliceOrchestrator  # noqa: E402
from slice_profiles import catalogue  # noqa: E402
from ts28531 import ProvisioningMnS  # noqa: E402

SLICES = ["URLLC-1", "eMBB-1", "MIoT-1", "eMBB-2"]


def mns_record(teardown_at=None):
    """A real TS 28.531 record from ts28531.ProvisioningMnS: the scenario's slices, the rejected
    URLLC-2 request, and (optionally) eMBB-2 deactivated and deallocated 2 s later."""
    specs = catalogue()
    m = ProvisioningMnS(SliceOrchestrator(forecasters="holt"))
    for n in ("URLLC-1", "eMBB-1", "MIoT-1"):
        assert m.allocate_nsi(specs[n], 0.0)
        m.activate_nsi(n, 0.0)
    if m.allocate_nsi(specs["eMBB-2"], 30.0):
        m.activate_nsi("eMBB-2", 30.0)
    m.allocate_nsi(specs["URLLC-2"], 70.0)
    if teardown_at is not None:
        m.deactivate_nsi("eMBB-2", teardown_at, trigger="idle")
        m.deallocate_nsi("eMBB-2", teardown_at + 2.0, trigger="idle")
    return json.loads(json.dumps(m.report()))


def default_totals():
    h_urllc = [0] * 400
    h_urllc[2] = 1_000_000
    h_embb = [0] * 400
    h_embb[3], h_embb[20], h_embb[100] = 500, 300, 100      # 100 more packets are later than 100 ms
    return {"URLLC-1": {"p50_ms": 0.75, "p99999_ms": 9.0, "packets_delivered": 1_000_000, "packets_lost": 0,
                        "frac_within_pdb_incl_drops": 0.999995, "design_latency_ms": 0.5,
                        "frac_within_design_incl_drops": 0.4, "delay_hist_quarter_ms_first_400": h_urllc},
            "eMBB-1": {"packets_delivered": 1000, "packets_lost": 0, "frac_within_pdb_incl_drops": 0.9,
                       "design_latency_ms": 5.0, "frac_within_design_incl_drops": 0.8,
                       "delay_hist_quarter_ms_first_400": h_embb}}


def write_run(root, scenario, config, seed, bad_every=0, lifecycle=None, autonomy=None, ts28531=None,
              frames_ok=1.0, urllc=None):
    """A 120 s run with 1200 windows; every `bad_every`-th window of eMBB-1 misses its target."""
    d = os.path.join(root, scenario, config, f"seed{seed}")
    os.makedirs(d)
    with open(os.path.join(d, "windows.jsonl"), "w") as f:
        for i in range(1, 1201):
            t = i / 10
            w = {"t_s": t}
            for n in SLICES:
                ok = not (n == "eMBB-1" and bad_every and i % bad_every == 0)
                w[n] = {"active": True, "tput_ok": ok, "lat_ok": True, "rel_ok": True, "jitter_p99_p50_ms": 1.0}
            f.write(json.dumps(w) + "\n")
    with open(os.path.join(d, "frames.jsonl"), "w") as f:
        for i in range(20, 1201):
            f.write(json.dumps({"t_s": i / 10, "eMBB-1": {"jitter_ms": 1.0 if (i % 100) < 100 * frames_ok else 9.0}}) + "\n")
        f.write(json.dumps({"summary": {"eMBB-1": {"p50_ms": 10.0, "p99_ms": 150.0, "frames": 1000, "lost": 0}}}) + "\n")
    with open(os.path.join(d, "orchestrator.json"), "w") as f:
        json.dump({"lifecycle": lifecycle or [], "autonomy": autonomy, "ts28531": ts28531 or mns_record(),
                   "audit": {"control_periods_checked": 1200, "rule_violations": 0},
                   "decision_time_ms": {"p99": 1.5, "control_period_ms": 100.0}}, f)
    with open(os.path.join(d, "totals.json"), "w") as f:
        tot = default_totals()
        tot["URLLC-1"].update(urllc or {})
        json.dump(tot, f)
    with open(os.path.join(d, "run.json"), "w") as f:
        json.dump({"rc": 0}, f)


def alloc(accepted, static_ok, predictive_ok):
    return [{"operation": "allocateNsi", "slice": "eMBB-2", "t_s": 50.0,
             "result": "ACCEPTED" if accepted else "REJECTED (R6b)",
             "details": {"static_ok": static_ok, "predictive_ok": predictive_ok}}]


class Modes(unittest.TestCase):
    def test_default_and_full(self):
        self.assertIsNone(ns3_bridge.autonomy_mode(False))
        self.assertEqual(ns3_bridge.autonomy_mode(True), "full")

    def test_modes_switch_one_loop(self):
        a = AutonomyAgent(object(), **ns3_bridge.AUTONOMY_MODES["alarms"])
        self.assertFalse(a.teardown)
        self.assertTrue(a.anomaly_actions)
        b = AutonomyAgent(object(), **ns3_bridge.AUTONOMY_MODES["teardown"])
        self.assertTrue(b.teardown)
        self.assertFalse(b.anomaly_actions)

    def test_unknown_mode(self):
        with self.assertRaises(ValueError):
            ns3_bridge.autonomy_mode("everything")


class Standards(unittest.TestCase):
    def test_real_lifecycle_is_conformant(self):
        self.assertEqual(cr.ts_conformance(mns_record()), [])
        self.assertEqual(cr.ts_conformance(mns_record(teardown_at=103.2)), [])

    def test_reservation_paths_are_conformant(self):
        specs = catalogue()
        m = ProvisioningMnS(SliceOrchestrator(forecasters="holt"))
        m.reserve(specs["eMBB-1"], 0.0, hold_s=5.0)
        m.check_feasibility(specs["MIoT-1"], 6.0)          # expires the reservation
        m.reserve(specs["eMBB-1"], 10.0, hold_s=30.0)
        m.allocate_nsi(specs["eMBB-1"], 11.0)
        m.activate_nsi("eMBB-1", 11.0)
        self.assertEqual(cr.ts_conformance(json.loads(json.dumps(m.report()))), [])

    def test_broken_records_are_caught(self):
        r = mns_record(teardown_at=103.2)
        r["notifications"] = [n for n in r["notifications"]
                              if not (n["notificationType"] == "notifyMOIDeletion" and "Subnet" in n["objectInstance"])]
        self.assertTrue(any("notifyMOIDeletion" in e for e in cr.ts_conformance(r)))
        r = mns_record()
        r["operations"].append({"t_s": 90.0, "operation": "activateNsi", "slice": "eMBB-1", "result": "UNLOCKED/ENABLED"})
        self.assertTrue(any("activateNsi eMBB-1" in e for e in cr.ts_conformance(r)))
        r = mns_record()
        r["nrm_at_end"][0]["attributes"]["administrativeState"] = "LOCKED"
        self.assertTrue(cr.ts_conformance(r))

    def test_slow_decisions_fail_timing(self):
        root = tempfile.mkdtemp(prefix="prism_v22_slow_")
        try:
            write_run(root, "stress", "orch_lag", 1)
            p = os.path.join(root, "stress", "orch_lag", "seed1", "orchestrator.json")
            with open(p) as f:
                j = json.load(f)
            j["decision_time_ms"]["p99"] = 12.0
            with open(p, "w") as f:
                json.dump(j, f)
            s = cr.standards_mgmt(root)
            self.assertEqual(s["problems"], 0)
            self.assertFalse(s["timing_met"])
            self.assertFalse(s["met"])
        finally:
            shutil.rmtree(root)


class Plan(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(len(cc.plan_jobs("core")), 32)
        self.assertEqual(len(cc.plan_jobs("all")), 64)
        self.assertEqual(len(set(cc.plan_jobs("all"))), 64)   # shared configurations run once

    def test_full_storyline_and_v2_buffer(self):
        self.assertEqual(cc.SIM_TIME, 120.0)
        self.assertEqual(cc.EVENT_SCALE, 1.0)
        self.assertEqual(cc.BUFFER, "--bufferKb=384")
        self.assertEqual(cc.CONFIGS["orch_lag_alarms"]["autonomy"], "alarms")


class Report(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="prism_v22_test_")
        r = self.root
        for s in range(1, 9):
            # C1/C3: alarms on misses fewer windows in every seed (2 % vs 2.5 % of eMBB-1 windows)
            for sc in ("stress", "in_contract"):
                write_run(r, sc, "orch_lag_alarms", s, bad_every=50, autonomy={"counts": {"margin_boost": 3}})
                write_run(r, sc, "orch_lag", s, bad_every=40 + s % 2)
            write_run(r, "stress", "reactive_lag", s, bad_every=40 + s % 3)
            # C2: R6b rejects in seeds 1-7, accepts in seed 8; running slices the same either way
            rej = s <= 7
            write_run(r, "in_contract", "orch_flash", s, bad_every=60, lifecycle=alloc(not rej, True, not rej))
            write_run(r, "in_contract", "reactive_flash", s, bad_every=60, lifecycle=alloc(True, True, None))
        for s in range(1, 5):
            write_run(r, "stress", "orch_teardown", s, ts28531=mns_record(teardown_at=103.2))
        for sc in ("stress", "in_contract"):
            write_run(r, sc, "orch_nr2", 1)
            write_run(r, sc, "orch_nr3", 1, urllc={"p50_ms": 0.5, "p99999_ms": 6.0,
                                                    "frac_within_design_incl_drops": 0.7, "frac_within_pdb_incl_drops": 0.9995})

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_end_to_end(self):
        R = {"C1": cr.alarms_test(self.root, "stress"), "C2": cr.admission_test(self.root),
             "C3": cr.alarms_test(self.root, "in_contract"), "C4": cr.forecast_lag_test(self.root),
             "C5": cr.teardown_test(self.root), "C6": cr.jitter_test(self.root), "E1": cr.sixg_test(self.root),
             "audit": cr.audit(self.root)}
        self.assertTrue(R["C1"]["met"])
        self.assertEqual(R["C1"]["runs_with_alarm_action"], 8)
        self.assertEqual(R["C1"]["runs_with_teardown"], 0)
        self.assertEqual(R["C2"]["decisive_seeds"], 7)
        self.assertTrue(R["C2"]["decides_met"])
        self.assertFalse(R["C2"]["helps_met"])            # identical running-slice violations
        self.assertTrue(R["C5"]["met"])
        self.assertTrue(R["C6"]["met"])
        self.assertEqual(len(R["E1"]["rows"]), 4)
        self.assertEqual(R["audit"]["rule_violations"], 0)
        S1, S2 = cr.standards_mgmt(self.root), cr.standards_radio(self.root)
        self.assertEqual(S1["problems"], 0, S1["examples"])
        self.assertTrue(S1["met"])
        self.assertGreater(S1["notifications"], 0)
        j = S2["by_run_set"]["in_contract/orch_flash"]["acc"]
        self.assertAlmostEqual(j["5g_urllc"]["share"], 0.999995)   # exact: URLLC-1's contract budget is 1 ms
        self.assertAlmostEqual(j["6g_urllc"]["share"], 0.4)        # exact: its design target is 0.5 ms
        self.assertAlmostEqual(j["5g_embb"]["share"], 0.5)         # histogram: bins ending at or below 4 ms
        self.assertAlmostEqual(j["4g_urllc"]["share"], 1.0)
        self.assertAlmostEqual(j["4g_embb"]["share"], 0.9)         # exact: eMBB-1's contract budget is 10 ms
        self.assertTrue(S2["met_5g"])
        self.assertFalse(S2["met_6g"])
        R.update(S1=S1, S2=S2)
        md = cr.to_md(R)
        self.assertIn("| C1 |", md)
        self.assertNotIn("not run yet", md.split("## C1")[0])

    def test_too_few_seeds_is_incomplete(self):
        shutil.rmtree(os.path.join(self.root, "stress", "orch_lag", "seed8"))
        r = cr.alarms_test(self.root, "stress")
        self.assertIsNone(r["met"])
        self.assertIn("incomplete", cr.verdict(r))

    def test_missing_runs_are_not_run(self):
        empty = tempfile.mkdtemp(prefix="prism_v22_empty_")
        try:
            self.assertEqual(cr.alarms_test(empty, "stress"), {"status": "not run"})
            self.assertEqual(cr.admission_test(empty), {"status": "not run"})
            self.assertIn("not run yet", cr.to_md({"C1": {"status": "not run"}, "C2": {"status": "not run"},
                                                   "C3": {"status": "not run"}, "C4": {"status": "not run"},
                                                   "C5": {"status": "not run"}, "C6": {"status": "not run"},
                                                   "E1": {"status": "not run"}, "audit": cr.audit(empty)}))
        finally:
            shutil.rmtree(empty)


if __name__ == "__main__":
    unittest.main(verbosity=1)
