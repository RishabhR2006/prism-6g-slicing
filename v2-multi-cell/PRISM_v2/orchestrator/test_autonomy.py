"""Tests for the v2.1 closed loop (autonomy.py), the R6c admission guard, R6b during a flash crowd
and the actuation-lag path of the ns-3 bridge. Single-cell and 3-cell engines.

Run: python test_autonomy.py
"""
import json
import os
import tempfile
import unittest

import ns3_bridge
from autonomy import AutonomyAgent
from multicell import MultiCellOrchestrator
from orchestrator import SliceOrchestrator
from slice_profiles import catalogue
from ts28531 import ProvisioningMnS

BPP = 400.0   # bits per PRB per slot used by the synthetic KPIs


def kpi(demand_mbps, backlog_bits=0.0):
    return {"demand_bps": demand_mbps * 1e6, "backlog_bits": backlog_bits, "bits_per_prb": BPP,
            "delay_ok_frac": 1.0, "tput_ok": True, "loss_rate": 0.0}


class Loop:
    """Drives an engine + MnS + agent the way the bridge does."""

    def __init__(self, test, predictive):
        self.t = test
        self.mns = ProvisioningMnS(test.engine(predictive))
        self.agent = AutonomyAgent(self.mns)
        self.n = len(getattr(self.mns, "_cells"))

    def step(self, t, demand):
        k = {n: kpi(d) for n, d in demand.items()}
        if self.n > 1:
            cells = [{n: kpi(d / self.n) for n, d in demand.items()} for _ in range(self.n)]
            self.mns.control_step(t, k, cells)
        else:
            cells = None
            self.mns.control_step(t, k)
        self.agent.observe(t, k, cells)

    def start(self, names, t=0.0):
        specs = catalogue()
        for n in names:
            self.t.assertTrue(self.mns.allocate_nsi(specs[n], t))
            self.mns.activate_nsi(n, t)


class AutonomyTests:
    def test_idle_slice_is_torn_down_autonomously(self):
        L = Loop(self, predictive=True)
        L.start(["URLLC-1", "eMBB-1", "MIoT-1", "eMBB-2"])
        t = 0.1
        while t < 2.0:   # every slice carries traffic
            L.step(t, {"URLLC-1": 5, "eMBB-1": 50, "MIoT-1": 1, "eMBB-2": 30})
            t = round(t + 0.1, 3)
        stop = t
        while t < stop + 6.0:   # tenant C's traffic ends
            L.step(t, {"URLLC-1": 5, "eMBB-1": 50, "MIoT-1": 1, "eMBB-2": 0})
            t = round(t + 0.1, 3)
        ops = [(o["operation"], o["slice"], o["t_s"]) for o in L.mns.operations if o["slice"] == "eMBB-2"]
        deact = [o for o in ops if o[0] == "deactivateNsi"]
        dealloc = [o for o in ops if o[0] == "deallocateNsi"]
        self.assertEqual(len(deact), 1)
        self.assertEqual(len(dealloc), 1)
        self.assertAlmostEqual(deact[0][2] - stop, 3.0, delta=0.11)
        self.assertAlmostEqual(dealloc[0][2] - deact[0][2], 2.0, delta=0.11)
        self.assertNotIn("NetworkSlice=eMBB-2", L.mns.mois)
        self.assertTrue(any(n["notificationType"] == "notifyMOIDeletion"
                            and n["objectInstance"] == "NetworkSlice=eMBB-2" for n in L.mns.notifications))
        op = [o for o in L.mns.operations if o["operation"] == "deactivateNsi"][0]
        self.assertTrue(op["trigger"].startswith("autonomous"))
        # the busy slices are untouched
        self.assertEqual(sorted(L.mns.active()), ["MIoT-1", "URLLC-1", "eMBB-1"])

    def test_slice_without_traffic_yet_is_kept(self):
        L = Loop(self, predictive=True)
        L.start(["URLLC-1", "eMBB-1", "eMBB-2"])
        t = 0.1
        while t < 8.0:
            L.step(t, {"URLLC-1": 5, "eMBB-1": 50, "eMBB-2": 0})
            t = round(t + 0.1, 3)
        self.assertIn("eMBB-2", L.mns.active())

    def test_surge_alarm_boosts_margin_and_guards_admission(self):
        L = Loop(self, predictive=False)          # reactive: no R6b of its own
        L.start(["URLLC-1", "eMBB-1", "MIoT-1"])
        specs = catalogue()
        t = 0.1
        for _ in range(30):                     # eMBB-1 at a flash-crowd level
            L.step(t, {"URLLC-1": 5, "eMBB-1": 400, "MIoT-1": 1})
            t = round(t + 0.1, 3)
        eng = self.engines_of(L)[0]
        before = eng.slices["eMBB-1"].headroom
        L.agent.on_alarms(t, [{"t_s": t, "slice": "eMBB-1", "kind": "demand_surge", "score": 9.0}])
        self.assertGreater(eng.slices["eMBB-1"].headroom, before)
        self.assertTrue(all(e.admission_guard for e in self.engines_of(L)))
        d = L.mns.admission_decision(specs["eMBB-2"])
        self.assertTrue(d["static_ok"])          # R6 alone would admit
        self.assertFalse(L.mns.allocate_nsi(specs["eMBB-2"], t))
        e = [x for x in L.mns.events if x["operation"] == "allocateNsi"][-1]
        self.assertIn("R6c", e.get("trigger", "") + e.get("result", ""))
        # the guard expires; the reactive orchestrator then follows R6 again
        L.step(round(t + 5.1, 3), {"URLLC-1": 5, "eMBB-1": 400, "MIoT-1": 1})
        self.assertFalse(any(e.admission_guard for e in self.engines_of(L)))
        self.assertTrue(L.mns.allocate_nsi(specs["eMBB-2"], t + 5.2))

    def test_demand_drop_alarm_does_nothing(self):
        L = Loop(self, predictive=True)
        L.start(["eMBB-1"])
        L.step(0.1, {"eMBB-1": 50})
        h = self.engines_of(L)[0].slices["eMBB-1"].headroom
        L.agent.on_alarms(0.2, [{"slice": "eMBB-1", "kind": "demand_drop", "score": 5.0}])
        self.assertEqual(self.engines_of(L)[0].slices["eMBB-1"].headroom, h)
        self.assertIsNone(self.engines_of(L)[0].admission_guard)

    def test_r6b_decides_request_inside_flash_crowd(self):
        specs = catalogue()
        for predictive, admitted in ((True, False), (False, True)):
            L = Loop(self, predictive=predictive)
            L.agent.anomaly_actions = False
            L.start(["URLLC-1", "eMBB-1", "MIoT-1"])
            t = 0.1
            for i in range(40):                 # flash crowd ramps eMBB-1 from 72 to 264 Mbit/s
                L.step(t, {"URLLC-1": 5, "eMBB-1": 72 + 192 * min(1.0, i / 30), "MIoT-1": 1})
                t = round(t + 0.1, 3)
            d = L.mns.admission_decision(specs["eMBB-2"])
            self.assertTrue(d["static_ok"])
            self.assertFalse(d["predictive_ok"])
            self.assertEqual(L.mns.allocate_nsi(specs["eMBB-2"], t), admitted)


class SingleCell(AutonomyTests, unittest.TestCase):
    @staticmethod
    def engine(predictive):
        return SliceOrchestrator(predictive=predictive)

    @staticmethod
    def engines_of(L):
        return [L.mns._orch]


class MultiCell(AutonomyTests, unittest.TestCase):
    @staticmethod
    def engine(predictive):
        return MultiCellOrchestrator(3, predictive=predictive)

    @staticmethod
    def engines_of(L):
        return L.mns._orch.cells


class ActuationLag(unittest.TestCase):
    def run_loop(self, lag):
        specs = catalogue()
        orch = ProvisioningMnS(SliceOrchestrator(predictive=False))
        d = tempfile.mkdtemp()
        kin, cout = os.path.join(d, "kpi"), os.path.join(d, "ctrl")
        with open(kin, "w") as f:
            for i in range(10):
                f.write(json.dumps({"t": round(0.1 * (i + 1), 3),
                                    "kpis": {n: kpi(10 + 30 * i) for n in ("URLLC-1", "eMBB-1", "MIoT-1")}}) + "\n")
            f.write(json.dumps({"done": True}) + "\n")
        log = []
        ns3_bridge.control_loop(kin, cout, orch, specs, log, lag_periods=lag)
        with open(cout) as f:
            sent = [line.split(" QUOTA ")[1].strip() for line in f]
        computed = [" ".join(f"{n}={q:.6f}" for n, q in e["quotas"].items()) for e in log]
        return sent, computed

    def test_quotas_arrive_lag_periods_late(self):
        sent, computed = self.run_loop(3)
        self.assertEqual(sent[3:], computed[:-3])
        self.assertEqual(sent[:3], [computed[0]] * 3)
        sent0, computed0 = self.run_loop(0)
        self.assertEqual(sent0, computed0)


if __name__ == "__main__":
    unittest.main()
