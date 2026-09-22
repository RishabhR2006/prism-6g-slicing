"""
test_slice_priorities.py — contention tests for per-slice requirements and parameter priorities.

    python3 test_slice_priorities.py -v      (standard library only)

Each test builds a situation where slices compete and checks that the rule / parameter that
should win for that slice type actually wins in orchestrator.SliceOrchestrator.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from orchestrator import ADMISSION_LIMIT, SliceOrchestrator  # noqa: E402
from slice_profiles import CARRIER, catalogue, nominal_bits_per_prb  # noqa: E402

N_PRB = CARRIER["n_prb"]
SLOT_S = CARRIER["slot_ms"] / 1e3


def kpi(spec, demand_mbps, se=None, delay_ok=1.0, tput_ok=True, loss=0.0, backlog_bits=0.0):
    se = spec.policy.nominal_se_bits_per_re if se is None else se
    return {"demand_bps": demand_mbps * 1e6, "backlog_bits": backlog_bits,
            "bits_per_prb": nominal_bits_per_prb(se), "delay_ok_frac": delay_ok,
            "tput_ok": tput_ok, "loss_rate": loss}


def prb_for(spec, mbps, se=None):
    se = spec.policy.nominal_se_bits_per_re if se is None else se
    return mbps * 1e6 * SLOT_S / nominal_bits_per_prb(se)


class SlicePriorityTests(unittest.TestCase):
    def setUp(self):
        self.specs = catalogue()
        self.o = SliceOrchestrator(predictive=False)
        for n in ["URLLC-1", "eMBB-1", "MIoT-1", "eMBB-2"]:
            self.assertTrue(self.o.allocate_nsi(self.specs[n], 0.0))
            self.o.activate_nsi(n, 0.0)

    def run_steady(self, kpis, periods=40):
        q = {}
        for i in range(periods):
            q = self.o.control_step(0.1 * (i + 1), kpis)
        return q

    def test_profiles_are_differentiated(self):
        s = self.specs
        self.assertLess(s["URLLC-1"].profile.latency_ms, s["eMBB-1"].profile.latency_ms)
        self.assertLess(s["eMBB-1"].profile.latency_ms, s["MIoT-1"].profile.latency_ms)
        self.assertGreaterEqual(s["URLLC-1"].profile.reliability, 0.99999)
        self.assertGreater(s["eMBB-1"].profile.dLThptPerSlice_guaranteed_mbps,
                           s["URLLC-1"].profile.dLThptPerSlice_guaranteed_mbps)
        self.assertGreater(s["MIoT-1"].profile.maxNumberofUEs, s["eMBB-1"].profile.maxNumberofUEs)
        self.assertTrue(s["URLLC-1"].policy.delay_critical)
        # parameter priorities: URLLC latency first, eMBB throughput first, MIoT reliability first
        self.assertEqual(s["URLLC-1"].priority_order()[:2], ["latency", "reliability"])
        self.assertEqual(s["URLLC-1"].priority_order()[-1], "throughput")
        self.assertEqual(s["eMBB-1"].priority_order()[0], "throughput")
        self.assertEqual(s["MIoT-1"].priority_order()[0], "connections")
        w = s["MIoT-1"].policy.kpi_weights
        self.assertGreater(w["connections"], w["throughput"])
        # 6G-oriented targets are stricter than the 5G contract, per slice type
        self.assertLess(s["URLLC-1"].sixg.latency_ms, s["URLLC-1"].profile.latency_ms)
        self.assertGreater(s["URLLC-1"].sixg.reliability, s["URLLC-1"].profile.reliability)
        self.assertGreaterEqual(s["MIoT-1"].sixg.connection_density_per_km2, 1e6)
        self.assertLess(s["MIoT-1"].sixg.max_device_duty_cycle, 1.0)
        self.assertGreater(s["eMBB-1"].sixg.user_rate_mbps, 0)
        for n in ["URLLC-1", "eMBB-1", "MIoT-1", "eMBB-2"]:
            self.assertGreater(s[n].profile.jitter_ms, 0)
            self.assertGreater(s[n].sixg.jitter_ms, 0)

    def test_urllc_latency_need_wins_over_embb_throughput(self):
        s = self.specs
        # everyone overloaded: eMBB asks for 5x its guarantee
        kp = {"URLLC-1": kpi(s["URLLC-1"], 15), "eMBB-1": kpi(s["eMBB-1"], 300),
              "MIoT-1": kpi(s["MIoT-1"], 2), "eMBB-2": kpi(s["eMBB-2"], 200)}
        q = self.run_steady(kp)
        urllc_need = min(prb_for(s["URLLC-1"], 15) * s["URLLC-1"].policy.headroom,
                         s["URLLC-1"].policy.max_share * N_PRB)
        self.assertGreaterEqual(q["URLLC-1"] + 1e-6, urllc_need, "URLLC need not fully served under contention")
        self.assertLessEqual(sum(q.values()), N_PRB + 1e-6)
        self.assertEqual(self.o.audit_violations, [])

    def test_embb_guarantee_protected_from_miot_storm(self):
        s = self.specs
        # MIoT breaches its 3 Mbps contract (20 Mbps storm) while eMBB-1 is within contract
        kp = {"URLLC-1": kpi(s["URLLC-1"], 5), "eMBB-1": kpi(s["eMBB-1"], 60),
              "MIoT-1": kpi(s["MIoT-1"], 40), "eMBB-2": kpi(s["eMBB-2"], 150)}
        q = self.run_steady(kp)
        self.assertGreaterEqual(q["eMBB-1"] + 1e-6, prb_for(s["eMBB-1"], 60),
                                "eMBB-1 guaranteed throughput was taken")
        self.assertLessEqual(q["MIoT-1"], s["MIoT-1"].policy.max_share * N_PRB + 1e-6)
        self.assertEqual(self.o.audit_violations, [])

    def test_guarantees_in_5qi_priority_order_under_deep_fading(self):
        s = self.specs
        # link efficiency collapses to 5 % of nominal: guarantees cannot all fit
        kp = {n: kpi(s[n], s[n].profile.dLThptPerSlice_guaranteed_mbps, se=0.05 * s[n].policy.nominal_se_bits_per_re)
              for n in ["URLLC-1", "eMBB-1", "MIoT-1", "eMBB-2"]}
        q = self.run_steady(kp, periods=60)
        order = sorted(q, key=lambda n: s[n].qos.priority_level)
        self.assertEqual(order, ["URLLC-1", "eMBB-1", "eMBB-2", "MIoT-1"])
        floors = {n: s[n].policy.min_share * N_PRB for n in order}
        remaining = N_PRB - sum(floors.values())
        short = []
        for n in order:
            g = min(prb_for(s[n], s[n].profile.dLThptPerSlice_guaranteed_mbps, 0.05 * s[n].policy.nominal_se_bits_per_re),
                    s[n].policy.max_share * N_PRB)
            owed = floors[n] + min(max(0.0, g - floors[n]), remaining)
            self.assertGreaterEqual(q[n] + 1e-6, owed, f"{n} got {q[n]:.1f} PRB, owed {owed:.1f} in priority order")
            if q[n] + 1e-6 < g:
                short.append(n)
            remaining = max(0.0, remaining - max(0.0, g - floors[n]))
        # the fading must really be binding, and only the lowest-priority slices may miss their guarantee
        self.assertIn("MIoT-1", short)
        self.assertNotIn("URLLC-1", short)
        self.assertEqual(short, order[len(order) - len(short):])
        self.assertLessEqual(sum(q.values()), N_PRB + 1e-6)
        self.assertEqual(self.o.audit_violations, [])

    def test_mmtc_connections_keep_access_floor_under_contention(self):
        s = self.specs
        # deep fading: higher-priority guarantees alone exceed the carrier
        kp = {n: kpi(s[n], s[n].profile.dLThptPerSlice_guaranteed_mbps * 3,
                     se=0.03 * s[n].policy.nominal_se_bits_per_re)
              for n in ["URLLC-1", "eMBB-1", "MIoT-1", "eMBB-2"]}
        q = self.run_steady(kp, periods=60)
        floor = s["MIoT-1"].policy.min_share * N_PRB
        higher = sum(min(prb_for(s[n], s[n].profile.dLThptPerSlice_guaranteed_mbps, 0.03 * s[n].policy.nominal_se_bits_per_re),
                         s[n].policy.max_share * N_PRB) for n in ["URLLC-1", "eMBB-1", "eMBB-2"])
        self.assertGreater(higher, N_PRB, "scenario must be contended")
        self.assertGreaterEqual(q["MIoT-1"] + 1e-6, floor, "mMTC devices lost access under contention")
        self.assertEqual(self.o.audit_violations, [])
        # connections outrank per-device throughput in the slice's own score
        m = self.o.slices["MIoT-1"]
        conn_fail = self.o._sla_score(m, kpi(s["MIoT-1"], 2, delay_ok=0.5))
        tput_fail = self.o._sla_score(m, kpi(s["MIoT-1"], 2, tput_ok=False))
        self.assertLess(conn_fail, tput_fail)

    def test_provisions_for_design_targets(self):
        o = self.o
        self.assertEqual(o.targets, "design")
        self.assertAlmostEqual(o._latency_target(o.slices["URLLC-1"]), 0.5)
        self.assertAlmostEqual(o._latency_target(o.slices["eMBB-1"]), 5.0)
        contract = SliceOrchestrator(predictive=False, targets="contract")
        contract.allocate_nsi(self.specs["URLLC-1"], 0.0)
        self.assertAlmostEqual(contract._latency_target(contract.slices["URLLC-1"]), 1.0)
        # a design-target miss (0.5 ms) is scored even when the 1 ms contract is met
        u = o.slices["URLLC-1"]
        k = kpi(self.specs["URLLC-1"], 5)
        k["delay_ok_frac_design"] = 0.9
        self.assertLess(o._sla_score(u, k), 1.0)
        self.assertEqual(contract._sla_score(contract.slices["URLLC-1"], k), 1.0)

    def test_trained_forecasters_make_allocation_proactive(self):
        from slice_forecasters import ForecasterBank
        bank = ForecasterBank()
        kinds = {t: bank.spec["per_type"][t]["model"] for t in ("URLLC", "eMBB", "MIoT")}
        for n, t in [("URLLC-1", "URLLC"), ("eMBB-1", "eMBB"), ("MIoT-1", "MIoT")]:
            self.assertEqual(type(self.o.slices[n].forecaster).kind, bank.spec["per_type"][t]["kind"], kinds)
        s = self.specs
        pred = SliceOrchestrator(predictive=True)
        reac = SliceOrchestrator(predictive=False)
        for o in (pred, reac):
            for n in ["URLLC-1", "eMBB-1", "MIoT-1"]:
                o.allocate_nsi(s[n], 0.0)
                o.activate_nsi(n, 0.0)
        ahead = 0
        for i in range(60):
            mbps = 60.0 if i < 20 else min(250.0, 60.0 + (i - 20) * 12.0)  # flash-crowd ramp
            kp = {"URLLC-1": kpi(s["URLLC-1"], 1), "eMBB-1": kpi(s["eMBB-1"], mbps), "MIoT-1": kpi(s["MIoT-1"], 1)}
            qp = pred.control_step(0.1 * (i + 1), kp)
            qr = reac.control_step(0.1 * (i + 1), kp)
            if 20 <= i < 36 and qp["eMBB-1"] > qr["eMBB-1"] + 1e-6:
                ahead += 1
        self.assertGreaterEqual(ahead, 5, "predictive allocation did not lead the reactive one during the ramp")
        self.assertTrue(any("forecast" in e.get("trigger", "") for e in pred.events if e["slice"] == "eMBB-1"))
        self.assertEqual(pred.audit_violations, [])

    # ── SLA score target ─────────────────────────────────────────────────
    def test_contract_scoring_keeps_a_live_signal_for_urllc(self):
        """URLLC's 0.5 ms design target is below the data plane's latency floor, so a score judged
        against it is frozen. Judged against the 1 ms contract the score must track the SLA."""
        spec = self.specs["URLLC-1"]
        o_design = SliceOrchestrator(predictive=False, forecasters="holt", score_against="design")
        o_contract = SliceOrchestrator(predictive=False, forecasters="holt", score_against="contract")
        for o in (o_design, o_contract):
            o.allocate_nsi(spec, 0.0)
            o.activate_nsi("URLLC-1", 0.0)
        good = dict(kpi(spec, 5.0), delay_ok_frac=1.0, delay_ok_frac_design=0.0)
        bad = dict(kpi(spec, 5.0), delay_ok_frac=0.90, delay_ok_frac_design=0.0)
        s = lambda o, k: o._sla_score(o.slices["URLLC-1"], k)
        self.assertEqual(s(o_design, good), s(o_design, bad), "design scoring should be frozen here")
        self.assertGreater(s(o_contract, good), s(o_contract, bad))
        self.assertEqual(s(o_contract, good), 1.0)

    def test_score_against_is_validated(self):
        with self.assertRaises(ValueError):
            SliceOrchestrator(score_against="bogus")

    def test_admission_rejects_when_guarantees_exceed_limit(self):
        ok = self.o.allocate_nsi(self.specs["URLLC-2"], 50.0)
        committed = sum(x.spec.guaranteed_prb() for x in self.o.slices.values())
        self.assertFalse(ok)
        self.assertGreater(committed + self.specs["URLLC-2"].guaranteed_prb(), ADMISSION_LIMIT * N_PRB)
        self.assertIn("REJECTED", self.o.events[-1]["result"])
        self.assertIn("trigger", self.o.events[-1])

    # ── R6b: predictive admission control ────────────────────────────────
    def _fresh(self, predictive):
        """Orchestrator holding only URLLC-1 + MIoT-1, leaving room for one more slice."""
        o = SliceOrchestrator(predictive=predictive, forecasters="holt")
        for n in ("URLLC-1", "MIoT-1"):
            self.assertTrue(o.allocate_nsi(self.specs[n], 0.0))
            o.activate_nsi(n, 0.0)
        return o

    def _drive(self, o, mbps, periods=12):
        """Feed a steady per-slice demand so the forecasters learn it."""
        t = 0.0
        for _ in range(periods):
            t += 0.1
            o.control_step(t, {n: kpi(s.spec, mbps.get(n, 0.0)) for n, s in o.active().items()})
        return t

    def test_predictive_admission_rejects_what_static_admission_would_accept(self):
        """eMBB-2 fits the contracted guarantees, but not the forecast demand of the
        slices already running -> R6 accepts, R6b rejects."""
        surge = {"URLLC-1": 55.0, "MIoT-1": 40.0}   # both forecast far above contract

        static = self._fresh(predictive=False)
        t = self._drive(static, surge)
        self.assertTrue(static.allocate_nsi(self.specs["eMBB-2"], t),
                        "static admission (R6) should accept: contracted guarantees still fit")

        pred = self._fresh(predictive=True)
        t = self._drive(pred, surge)
        self.assertFalse(pred.allocate_nsi(self.specs["eMBB-2"], t),
                         "predictive admission (R6b) should reject under a forecast surge")
        ev = pred.events[-1]
        self.assertIn("REJECTED", ev["result"])
        self.assertIn("R6b", ev["trigger"])
        d = ev["details"]
        self.assertTrue(d["static_ok"])          # the contract check passed
        self.assertFalse(d["predictive_ok"])     # the forecast check is what rejected it
        self.assertGreater(d["projected_forecast_prb"], d["committed_guaranteed_prb"])

    def test_predictive_admission_accepts_when_forecast_leaves_room(self):
        """With the running slices quiet, R6b must not block a slice R6 would accept."""
        quiet = {"URLLC-1": 1.0, "MIoT-1": 0.2}
        pred = self._fresh(predictive=True)
        t = self._drive(pred, quiet)
        self.assertTrue(pred.allocate_nsi(self.specs["eMBB-2"], t))
        d = pred.events[-1]["details"]
        self.assertTrue(d["static_ok"] and d["predictive_ok"])
        self.assertIn("ACCEPTED", pred.events[-1]["result"])

    def test_predictive_admission_never_accepts_more_than_static(self):
        """R6b can only tighten R6: anything it accepts, the static rule accepts too."""
        for mbps in ({"URLLC-1": 1.0, "MIoT-1": 0.2},
                     {"URLLC-1": 30.0, "MIoT-1": 10.0},
                     {"URLLC-1": 55.0, "MIoT-1": 40.0}):
            with self.subTest(mbps=mbps):
                st = self._fresh(predictive=False); t1 = self._drive(st, mbps)
                pr = self._fresh(predictive=True);  t2 = self._drive(pr, mbps)
                got_static = st.allocate_nsi(self.specs["eMBB-2"], t1)
                got_pred = pr.allocate_nsi(self.specs["eMBB-2"], t2)
                if got_pred:
                    self.assertTrue(got_static,
                                    "predictive admission accepted something static rejected")

    def test_predictive_admission_reduces_to_static_with_no_history(self):
        """Before any control period has run there is no forecast, so R6b == R6."""
        pred = self._fresh(predictive=True)
        self.assertTrue(pred.allocate_nsi(self.specs["eMBB-2"], 0.0))
        d = pred.events[-1]["details"]
        self.assertAlmostEqual(d["projected_forecast_prb"], d["committed_guaranteed_prb"], places=6)

    def test_kpi_weights_drive_margin_per_slice(self):
        s = self.specs
        o = self.o
        u, e = o.slices["URLLC-1"], o.slices["eMBB-1"]
        # same failure (latency violated) costs URLLC more than eMBB -> weights are applied
        lat_fail_u = o._sla_score(u, kpi(s["URLLC-1"], 5, delay_ok=0.9))
        lat_fail_e = o._sla_score(e, kpi(s["eMBB-1"], 50, delay_ok=0.5))
        self.assertAlmostEqual(lat_fail_u, 1 - s["URLLC-1"].policy.kpi_weights["latency"])
        self.assertAlmostEqual(lat_fail_e, 1 - s["eMBB-1"].policy.kpi_weights["latency"])
        self.assertLess(lat_fail_u, lat_fail_e)
        # throughput failure costs eMBB more than URLLC
        tp_fail_u = o._sla_score(u, kpi(s["URLLC-1"], 5, tput_ok=False))
        tp_fail_e = o._sla_score(e, kpi(s["eMBB-1"], 50, tput_ok=False))
        self.assertLess(tp_fail_e, tp_fail_u)
        # a failing score raises that slice's provisioning margin (enforced, not just logged)
        base = e.headroom
        bad = {"URLLC-1": kpi(s["URLLC-1"], 5), "eMBB-1": kpi(s["eMBB-1"], 50, tput_ok=False),
               "MIoT-1": kpi(s["MIoT-1"], 1), "eMBB-2": kpi(s["eMBB-2"], 20)}
        for i in range(3):
            o.control_step(0.1 * (i + 1), bad)
        self.assertGreater(e.headroom, base)
        mods = [ev for ev in o.events if ev["operation"] == "modifyNsi" and ev["slice"] == "eMBB-1"]
        self.assertTrue(any("SLA risk" in ev.get("trigger", "") for ev in mods), mods[-3:])

    def test_decisions_are_logged_with_reason_and_are_fast(self):
        s = self.specs
        low = {n: kpi(s[n], 1) for n in ["URLLC-1", "eMBB-1", "MIoT-1", "eMBB-2"]}
        high = dict(low, **{"eMBB-1": kpi(s["eMBB-1"], 250)})
        self.run_steady(low, 10)
        self.run_steady(high, 10)
        mods = [ev for ev in self.o.events if ev["operation"] == "modifyNsi"]
        self.assertTrue(mods)
        for ev in mods:
            for key in ("t_s", "slice", "result", "trigger", "details"):
                self.assertIn(key, ev)
        self.assertLess(max(self.o.step_ms), 100.0, "decision slower than one 100 ms control period")


if __name__ == "__main__":
    unittest.main()
