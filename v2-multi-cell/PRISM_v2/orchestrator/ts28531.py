"""
ts28531.py - 3GPP TS 28.531 network slice provisioning on top of the PRISM allocation engine.

The allocation engine (orchestrator.py, multicell.py) decides admission and moves radio resources
every 100 ms. This module is the management-plane face of it: the provisioning procedures of
TS 28.531, the network slice information model of TS 28.541, and the generic provisioning
notifications of TS 28.532. It wraps a SliceOrchestrator or a MultiCellOrchestrator and can be
passed anywhere the bridge expects an orchestrator (unknown attributes are delegated).

TS 28.531 procedures covered (one RAN NSSI per NSI; the transport and core parts of a network
slice are outside PRISM):
  checkFeasibility    feasibility check of a ServiceProfile, no side effects
  reserve             feasibility check with reservation: the guarantee is held for `hold_s`
                      and counted by admission control until it is allocated or expires
  allocateNsi         create a NetworkSlice + NetworkSliceSubnet (admission rules R6/R6b)
  modifyNsi           tenant-requested ServiceProfile change, re-checked by admission control
                      (the engine's own 100 ms quota changes are logged as modifyNsi by
                      orchestrator.py; they change the SliceProfile realisation, not the SLA)
  activateNsi         administrativeState UNLOCKED, operationalState ENABLED
  deactivateNsi       administrativeState LOCKED, operationalState DISABLED, resources released
  deallocateNsi       managed objects deleted

Information model (TS 28.541): NetworkSlice with serviceProfileList, NetworkSliceSubnet with
sliceProfileList, S-NSSAI (SST from TS 23.501, SD assigned here), PLMN 001-01 (test network).
Attribute names follow the TS 28.541 ServiceProfile / SliceProfile; only attributes PRISM uses
are filled. Notifications (TS 28.532): notifyMOICreation, notifyMOIAttributeValueChanges,
notifyMOIDeletion.

6G: 3GPP has not specified 6G management yet (Rel-20 SA5 work is a study, e.g. intent-driven
management); this module follows the 5G specifications, which a 6G system is expected to keep for
network slicing.
"""
import dataclasses
from typing import Dict, List, Optional

from orchestrator import SliceInstance
from slice_profiles import SliceSpec

PLMN = {"mcc": "001", "mnc": "01"}
RAN_SUBNET_DN = "SubNetwork=PRISM,ManagedElement=gNB-cluster"


class ProvisioningMnS:
    def __init__(self, orch, plmn: Optional[dict] = None):
        self._orch = orch
        self._cells = getattr(orch, "cells", [orch])
        self.plmn = dict(plmn or PLMN)
        self.mois: Dict[str, dict] = {}            # dn -> managed object instance
        self.notifications: List[dict] = []
        self.operations: List[dict] = []           # TS 28.531 operation log (requests + results)
        self.reservations: Dict[str, float] = {}   # slice name -> expiry time (s)
        self._sd: Dict[str, str] = {}
        self._notif_id = 0

    # anything else (control_step, active, slices, events, step_ms, ...) is the engine's
    def __getattr__(self, item):
        return getattr(self._orch, item)

    # ── helpers ──────────────────────────────────────────────────────────
    def _snssai(self, spec: SliceSpec) -> dict:
        sd = self._sd.setdefault(spec.name, f"{len(self._sd) + 1:06X}")
        return {"sst": spec.profile.sST, "sd": sd}

    @staticmethod
    def _dn_ns(name):
        return f"NetworkSlice={name}"

    @staticmethod
    def _dn_nss(name):
        return f"{RAN_SUBNET_DN},NetworkSliceSubnet={name}-RAN"

    def _notify(self, t_s, kind, dn, **extra):
        self._notif_id += 1
        n = {"notificationId": self._notif_id, "eventTime": round(t_s, 3), "notificationType": kind,
             "objectInstance": dn}
        n.update(extra)
        self.notifications.append(n)

    def _op(self, t_s, op, name, result, **extra):
        e = {"t_s": round(t_s, 3), "operation": op, "slice": name, "result": result}
        e.update(extra)
        self.operations.append(e)
        return e

    def service_profile(self, spec: SliceSpec) -> dict:
        p = spec.profile
        return {
            "serviceProfileId": f"SP-{spec.name}",
            "plmnInfoList": [{"plmnId": self.plmn, "snssai": self._snssai(spec)}],
            "sST": p.sST,
            "latency": p.latency_ms,
            "reliability": p.reliability,
            "availability": p.availability,
            "jitter": p.jitter_ms,
            "maxNumberofUEs": p.maxNumberofUEs,
            "dLThptPerSlice": {"guaThpt": p.dLThptPerSlice_guaranteed_mbps * 1e3},  # kbit/s
            "resourceSharingLevel": p.resourceSharingLevel,
        }

    def slice_profile(self, spec: SliceSpec) -> dict:
        """RAN SliceProfile: the part of the ServiceProfile this RAN NSSI realises, plus the 5QI."""
        sp = self.service_profile(spec)
        return {"sliceProfileId": f"SLP-{spec.name}-RAN", "plmnInfoList": sp["plmnInfoList"],
                "RANSliceSubnetProfile": {"latency": sp["latency"], "reliability": sp["reliability"],
                                          "dLThptPerSliceSubnet": sp["dLThptPerSlice"],
                                          "maxNumberofUEs": sp["maxNumberofUEs"],
                                          "resourceSharingLevel": sp["resourceSharingLevel"],
                                          "5QI": spec.qos.five_qi}}

    def _create_mois(self, spec, t_s, admin="LOCKED", oper="DISABLED", **extra_ns):
        ns, nss = self._dn_ns(spec.name), self._dn_nss(spec.name)
        self.mois[nss] = {"class": "NetworkSliceSubnet", "dn": nss,
                          "attributes": {"sliceProfileList": [self.slice_profile(spec)],
                                         "administrativeState": admin, "operationalState": oper,
                                         "managedFunctionRef": [RAN_SUBNET_DN]}}
        attrs = {"serviceProfileList": [self.service_profile(spec)], "networkSliceSubnetRef": nss,
                 "administrativeState": admin, "operationalState": oper}
        attrs.update(extra_ns)
        self.mois[ns] = {"class": "NetworkSlice", "dn": ns, "attributes": attrs}
        for dn in (nss, ns):
            self._notify(t_s, "notifyMOICreation", dn, attributeList=self.mois[dn]["attributes"])

    def _set_state(self, name, t_s, admin, oper):
        for dn in (self._dn_nss(name), self._dn_ns(name)):
            if dn not in self.mois:
                continue
            a = self.mois[dn]["attributes"]
            old = {"administrativeState": a["administrativeState"], "operationalState": a["operationalState"]}
            a["administrativeState"], a["operationalState"] = admin, oper
            self._notify(t_s, "notifyMOIAttributeValueChanges", dn,
                         attributeListValueChanges=[{"administrativeState": admin, "operationalState": oper}],
                         oldAttributeValues=old)

    def _delete_mois(self, name, t_s):
        for dn in (self._dn_ns(name), self._dn_nss(name)):
            if self.mois.pop(dn, None) is not None:
                self._notify(t_s, "notifyMOIDeletion", dn)

    def _drop_reservation(self, name):
        self.reservations.pop(name, None)
        for c in self._cells:
            if name in c.slices and c.slices[name].state == "RESERVED":
                del c.slices[name]

    def expire_reservations(self, t_s):
        for name, until in list(self.reservations.items()):
            if t_s >= until:
                self._drop_reservation(name)
                self._delete_mois(name, t_s)
                self._op(t_s, "reservationExpiry", name, "reservation released (not allocated in time)")

    # ── TS 28.531 procedures ─────────────────────────────────────────────
    def check_feasibility(self, spec: SliceSpec, t_s: float) -> dict:
        """Feasibility check without reservation: would allocateNsi accept this ServiceProfile now?"""
        self.expire_reservations(t_s)
        d = self._orch.admission_decision(spec)
        feasible = bool(d["ok"])
        reason = ("FEASIBLE" if feasible else
                  "INFEASIBLE: contracted guarantees do not fit (R6)" if not d["static_ok"] else
                  "INFEASIBLE: forecast demand of running slices leaves no room (R6b)")
        free = max(0.0, d["limit"] - d["committed"])
        out = {"feasibilityResult": "FEASIBLE" if feasible else "INFEASIBLE", "reason": reason,
               "requested_prb": round(d["need"], 3), "free_guaranteed_prb": round(free, 3),
               # largest guarantee that would still fit (R6), as a recommendation to the tenant
               "recommended_max_dLThpt_mbps": round(spec.profile.dLThptPerSlice_guaranteed_mbps *
                                                    min(1.0, free / d["need"]) if d["need"] > 0 else 0.0, 3)}
        self._op(t_s, "checkFeasibility", spec.name, out["feasibilityResult"], details=out)
        return out

    def reserve(self, spec: SliceSpec, t_s: float, hold_s: float = 60.0) -> dict:
        """Feasibility check and reservation: hold the slice's guarantee for hold_s seconds."""
        res = self.check_feasibility(spec, t_s)
        if res["feasibilityResult"] == "FEASIBLE" and spec.name not in self._cells[0].slices:
            for c in self._cells:
                c.slices[spec.name] = SliceInstance(spec, state="RESERVED", headroom=spec.policy.headroom)
            self.reservations[spec.name] = t_s + hold_s
            self._create_mois(spec, t_s, reservationExpiry=round(t_s + hold_s, 3))
            res["reserved_until_s"] = round(t_s + hold_s, 3)
            self._op(t_s, "reserve", spec.name, "RESERVED", details={"until_s": res["reserved_until_s"]})
        return res

    def allocate_nsi(self, spec: SliceSpec, t_s: float) -> bool:
        self.expire_reservations(t_s)
        was_reserved = spec.name in self.reservations
        if was_reserved:  # the reservation is consumed by the allocation it was made for
            self._drop_reservation(spec.name)
        ok = self._orch.allocate_nsi(spec, t_s)
        if ok:
            if was_reserved:
                self.mois[self._dn_ns(spec.name)]["attributes"].pop("reservationExpiry", None)
            else:
                self._create_mois(spec, t_s)
        elif was_reserved:
            self._delete_mois(spec.name, t_s)
        self._op(t_s, "allocateNsi", spec.name, "ACCEPTED" if ok else "REJECTED",
                 details={"from_reservation": was_reserved, "nsiId": self._dn_ns(spec.name) if ok else None})
        return ok

    def modify_nsi(self, name: str, t_s: float, **profile_changes) -> bool:
        """Tenant-requested change of the ServiceProfile (e.g. dLThptPerSlice_guaranteed_mbps).
        Admission control re-checks the slice as if it were requested anew with the new profile."""
        cur = self._cells[0].slices[name]
        new_spec = dataclasses.replace(cur.spec, profile=dataclasses.replace(cur.spec.profile, **profile_changes))
        held = [(c, c.slices.pop(name)) for c in self._cells]
        try:
            d = self._orch.admission_decision(new_spec)
        finally:
            for c, inst in held:
                c.slices[name] = inst
        ok = bool(d["ok"])
        if ok:
            for c in self._cells:
                c.slices[name].spec = new_spec
            ns, nss = self._dn_ns(name), self._dn_nss(name)
            self.mois[ns]["attributes"]["serviceProfileList"] = [self.service_profile(new_spec)]
            self.mois[nss]["attributes"]["sliceProfileList"] = [self.slice_profile(new_spec)]
            for dn, key in ((ns, "serviceProfileList"), (nss, "sliceProfileList")):
                self._notify(t_s, "notifyMOIAttributeValueChanges", dn,
                             attributeListValueChanges=[{key: self.mois[dn]["attributes"][key]}])
        self._op(t_s, "modifyNsi", name, "ACCEPTED" if ok else "REJECTED",
                 details={"requested": profile_changes, "requested_prb": round(d["need"], 3),
                          "committed_without_slice_prb": round(d["committed"], 3),
                          "limit_prb": round(d["limit"], 3)})
        return ok

    def activate_nsi(self, name: str, t_s: float):
        self._orch.activate_nsi(name, t_s)
        self._set_state(name, t_s, "UNLOCKED", "ENABLED")
        self._op(t_s, "activateNsi", name, "UNLOCKED/ENABLED")

    def deactivate_nsi(self, name: str, t_s: float, trigger: Optional[str] = None):
        if trigger is None:
            self._orch.deactivate_nsi(name, t_s)
        else:
            self._orch.deactivate_nsi(name, t_s, trigger=trigger)
        self._set_state(name, t_s, "LOCKED", "DISABLED")
        self._op(t_s, "deactivateNsi", name, "LOCKED/DISABLED, resources released",
                 **({"trigger": trigger} if trigger else {}))

    def deallocate_nsi(self, name: str, t_s: float, trigger: Optional[str] = None):
        if trigger is None:
            self._orch.deallocate_nsi(name, t_s)
        else:
            self._orch.deallocate_nsi(name, t_s, trigger=trigger)
        self._delete_mois(name, t_s)
        self._op(t_s, "deallocateNsi", name, "managed objects deleted",
                 **({"trigger": trigger} if trigger else {}))

    def control_step(self, t_s, *args):
        self.expire_reservations(t_s)
        return self._orch.control_step(t_s, *args)

    # ── reporting ────────────────────────────────────────────────────────
    def nrm(self) -> List[dict]:
        """Current NetworkSlice / NetworkSliceSubnet managed object instances (TS 28.541)."""
        return [self.mois[dn] for dn in sorted(self.mois)]

    def report(self) -> dict:
        return {"spec": "3GPP TS 28.531 provisioning / TS 28.541 NRM / TS 28.532 notifications",
                "plmn": self.plmn, "operations": self.operations, "notifications": self.notifications,
                "nrm_at_end": self.nrm()}
