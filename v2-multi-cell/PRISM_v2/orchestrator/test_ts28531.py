"""Tests for the TS 28.531 provisioning layer (ts28531.py) on the single- and multi-cell engines.

Run: python test_ts28531.py
"""
import dataclasses
import unittest

from multicell import MultiCellOrchestrator
from orchestrator import ADMISSION_LIMIT, SliceOrchestrator
from slice_profiles import catalogue
from ts28531 import ProvisioningMnS


def with_guarantee(spec, mbps, name=None):
    s = dataclasses.replace(spec, profile=dataclasses.replace(spec.profile, dLThptPerSlice_guaranteed_mbps=mbps))
    return dataclasses.replace(s, name=name) if name else s


def mbps_for_prb(spec, prb):
    """Guaranteed rate whose PRB need is `prb` (guarantees scale linearly with the rate)."""
    return spec.profile.dLThptPerSlice_guaranteed_mbps * prb / spec.guaranteed_prb()


class ProvisioningTests:
    """Mixed into one TestCase per engine; make() returns (mns, cells, free PRB per cell)."""

    def setUp(self):
        self.specs = catalogue()
        self.mns, self.cells = self.make()
        self.n_prb = self.cells[0].n_prb

    def free_prb(self):
        return ADMISSION_LIMIT * self.n_prb - sum(
            s.spec.guaranteed_prb() for s in self.cells[0].slices.values()
            if s.state in ("COMMISSIONED", "ACTIVE", "RESERVED"))

    def test_lifecycle_states_and_notifications(self):
        m, spec = self.mns, self.specs["eMBB-1"]
        self.assertTrue(m.allocate_nsi(spec, 0.0))
        ns = m.mois["NetworkSlice=eMBB-1"]["attributes"]
        self.assertEqual((ns["administrativeState"], ns["operationalState"]), ("LOCKED", "DISABLED"))
        self.assertEqual(ns["serviceProfileList"][0]["plmnInfoList"][0]["snssai"]["sst"], 1)
        self.assertIn(ns["networkSliceSubnetRef"], m.mois)
        self.assertEqual([n["notificationType"] for n in m.notifications], ["notifyMOICreation"] * 2)
        m.activate_nsi("eMBB-1", 1.0)
        self.assertEqual((ns["administrativeState"], ns["operationalState"]), ("UNLOCKED", "ENABLED"))
        self.assertIn("eMBB-1", m.active())
        m.deactivate_nsi("eMBB-1", 2.0)
        self.assertEqual(ns["administrativeState"], "LOCKED")
        self.assertNotIn("eMBB-1", m.active())
        m.deallocate_nsi("eMBB-1", 3.0)
        self.assertEqual(m.nrm(), [])
        kinds = [n["notificationType"] for n in m.notifications]
        self.assertEqual(kinds.count("notifyMOIDeletion"), 2)
        self.assertEqual(kinds.count("notifyMOIAttributeValueChanges"), 4)
        self.assertEqual([o["operation"] for o in m.operations],
                         ["allocateNsi", "activateNsi", "deactivateNsi", "deallocateNsi"])

    def test_feasibility_check_has_no_side_effects(self):
        m = self.mns
        m.allocate_nsi(self.specs["URLLC-1"], 0.0)
        before = (dict(self.cells[0].slices), len(self.cells[0].events), len(m.notifications))
        res = m.check_feasibility(self.specs["eMBB-1"], 1.0)
        self.assertEqual(res["feasibilityResult"], "FEASIBLE")
        self.assertEqual(before, (dict(self.cells[0].slices), len(self.cells[0].events), len(m.notifications)))
        big = with_guarantee(self.specs["eMBB-1"], mbps_for_prb(self.specs["eMBB-1"], 2 * self.n_prb))
        res = m.check_feasibility(big, 1.0)
        self.assertEqual(res["feasibilityResult"], "INFEASIBLE")
        self.assertLess(res["recommended_max_dLThpt_mbps"], big.profile.dLThptPerSlice_guaranteed_mbps)
        # the recommendation itself is feasible
        rec = with_guarantee(big, res["recommended_max_dLThpt_mbps"] * 0.999)
        self.assertEqual(m.check_feasibility(rec, 1.0)["feasibilityResult"], "FEASIBLE")

    def test_reservation_holds_capacity_until_expiry(self):
        m, base = self.mns, self.specs["eMBB-1"]
        half = self.free_prb() * 0.6
        a = with_guarantee(base, mbps_for_prb(base, half), "eMBB-A")
        b = with_guarantee(base, mbps_for_prb(base, half), "eMBB-B")
        self.assertIn("reserved_until_s", m.reserve(a, 0.0, hold_s=10.0))
        self.assertNotIn("eMBB-A", m.active())
        self.assertEqual(m.check_feasibility(b, 5.0)["feasibilityResult"], "INFEASIBLE")
        self.assertFalse(m.allocate_nsi(b, 5.0))
        # after expiry the capacity is free again and the reservation's MOIs are gone
        self.assertEqual(m.check_feasibility(b, 10.0)["feasibilityResult"], "FEASIBLE")
        self.assertNotIn("NetworkSlice=eMBB-A", m.mois)
        self.assertNotIn("eMBB-A", self.cells[0].slices)

    def test_reserved_slice_allocates_without_double_counting(self):
        m, base = self.mns, self.specs["eMBB-1"]
        a = with_guarantee(base, mbps_for_prb(base, self.free_prb() * 0.9), "eMBB-A")
        m.reserve(a, 0.0, hold_s=30.0)
        self.assertTrue(m.allocate_nsi(a, 1.0))
        self.assertNotIn("reservationExpiry", m.mois["NetworkSlice=eMBB-A"]["attributes"])
        self.assertEqual(self.cells[0].slices["eMBB-A"].state, "COMMISSIONED")
        m.activate_nsi("eMBB-A", 1.0)
        m.expire_reservations(100.0)  # must not touch an allocated slice
        self.assertIn("eMBB-A", m.active())

    def test_modify_nsi_rechecks_admission(self):
        m, spec = self.mns, self.specs["eMBB-1"]
        m.allocate_nsi(spec, 0.0)
        m.activate_nsi("eMBB-1", 0.0)
        old = spec.profile.dLThptPerSlice_guaranteed_mbps
        too_much = mbps_for_prb(spec, 2 * self.n_prb)
        self.assertFalse(m.modify_nsi("eMBB-1", 1.0, dLThptPerSlice_guaranteed_mbps=too_much))
        for c in self.cells:
            self.assertEqual(c.slices["eMBB-1"].spec.profile.dLThptPerSlice_guaranteed_mbps, old)
        self.assertTrue(m.modify_nsi("eMBB-1", 2.0, dLThptPerSlice_guaranteed_mbps=old * 1.5))
        for c in self.cells:
            self.assertEqual(c.slices["eMBB-1"].spec.profile.dLThptPerSlice_guaranteed_mbps, old * 1.5)
            self.assertEqual(c.slices["eMBB-1"].state, "ACTIVE")
        sp = m.mois["NetworkSlice=eMBB-1"]["attributes"]["serviceProfileList"][0]
        self.assertEqual(sp["dLThptPerSlice"]["guaThpt"], old * 1.5 * 1e3)

    def test_rejected_allocation_creates_no_objects(self):
        m, base = self.mns, self.specs["URLLC-1"]
        big = with_guarantee(base, mbps_for_prb(base, 2 * self.n_prb), "URLLC-big")
        self.assertFalse(m.allocate_nsi(big, 0.0))
        self.assertEqual(m.nrm(), [])
        self.assertEqual(m.notifications, [])
        self.assertEqual(m.operations[-1]["result"], "REJECTED")


class SingleCell(ProvisioningTests, unittest.TestCase):
    def make(self):
        o = SliceOrchestrator(forecasters="holt")
        return ProvisioningMnS(o), [o]


class MultiCell(ProvisioningTests, unittest.TestCase):
    def make(self):
        o = MultiCellOrchestrator(3, forecasters="holt")
        return ProvisioningMnS(o), o.cells


if __name__ == "__main__":
    unittest.main(verbosity=2)
