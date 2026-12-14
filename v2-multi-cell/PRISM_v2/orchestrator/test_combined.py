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

SLICES = ["URLLC-1", "eMBB-1", "MIoT-1", "eMBB-2"]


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
        json.dump({"lifecycle": lifecycle or [], "autonomy": autonomy, "ts28531": ts28531 or {},
                   "audit": {"control_periods_checked": 1200, "rule_violations": 0},
                   "decision_time_ms": {"p99": 1.5}}, f)
    with open(os.path.join(d, "totals.json"), "w") as f:
        json.dump({"URLLC-1": urllc or {"p50_ms": 0.75, "p99999_ms": 9.0, "frac_within_design_incl_drops": 0.4,
                                        "frac_within_pdb_incl_drops": 0.999}}, f)
    with open(os.path.join(d, "run.json"), "w") as f:
        json.dump({"rc": 0}, f)


def alloc(accepted, static_ok, predictive_ok):
    return [{"operation": "allocateNsi", "slice": "eMBB-2", "t_s": 50.0,
             "result": "ACCEPTED" if accepted else "REJECTED (R6b)",
             "details": {"static_ok": static_ok, "predictive_ok": predictive_ok}}]


def teardown_ts(deact_t):
    ops = [{"operation": "deactivateNsi", "slice": "eMBB-2", "t_s": deact_t},
           {"operation": "deallocateNsi", "slice": "eMBB-2", "t_s": deact_t + 2.0}]
    notes = [{"notificationType": "notifyMOIDeletion", "objectInstance": f"NetworkSlice=eMBB-2,{k}"} for k in "ab"]
    return {"operations": ops, "notifications": notes}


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
            write_run(r, "stress", "orch_teardown", s, ts28531=teardown_ts(103.2))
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
