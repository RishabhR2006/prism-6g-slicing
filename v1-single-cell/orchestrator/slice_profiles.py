"""
slice_profiles.py — per-slice requirements, rules and KPI priorities.

Three layers per slice, kept deliberately separate:
  1. ServiceProfile  — what the tenant is promised. Attribute names follow the
     3GPP TS 28.541 ServiceProfile used by TS 28.531 provisioning
     (sST, latency, reliability, dLThptPerSlice, maxNumberofUEs,
     resourceSharingLevel).
  2. QoS mapping     — standardized 5QI characteristics from 3GPP TS 23.501
     Table 5.7.4-1 (priority level, packet delay budget, packet error rate),
     plus TR 38.913 URLLC radio targets (0.5 ms UL/DL user-plane latency,
     1-10^-5 reliability for 32 bytes within 1 ms).
  3. OrchestratorPolicy — this project's own RAN resource rules and KPI weights
     (NOT standardized; tunable).

RFC 9543 export maps each profile to Network Slice Service SLOs/SLEs.
"""
from dataclasses import dataclass, field
from typing import Dict

# ── 5G NR carrier used by the test bench (FR1 n78) ─────────────────────────
CARRIER = {
    "band": "n78 (3.5 GHz)",
    "bandwidth_mhz": 100,
    "scs_khz": 30,          # numerology mu = 1
    "n_prb": 273,           # TS 38.101-1: 100 MHz @ 30 kHz SCS
    "slot_ms": 0.5,
    "re_per_prb_slot": 12 * 14,
    "overhead": 0.25,       # DMRS / PDCCH / reference signals (assumption)
}

SST = {"eMBB": 1, "URLLC": 2, "MIoT": 3}  # TS 23.501 standardized SST values


@dataclass
class ServiceProfile:                       # TS 28.541 attribute names
    sST: int
    latency_ms: float                       # 'latency' (radio budget used here)
    reliability: float                      # 'reliability' (success probability)
    dLThptPerSlice_guaranteed_mbps: float   # 'dLThptPerSlice' guaranteed part
    maxNumberofUEs: int
    resourceSharingLevel: str               # "SHARED" | "NON-SHARED"
    availability: float = 99.99
    jitter_ms: float = 0.0                  # 'jitter' (here: p99 - p50 packet delay within a window)


@dataclass
class SixGTargets:
    """6G-oriented targets per slice. Latency, reliability and connection-density values are taken
    from the IMT-2030 (ITU-R M.2160) capability ranges (latency 0.1-10 ms, reliability 1-1e-5 to
    1-1e-7, connection density 1e6-1e8 devices/km2); jitter, per-user rate and device duty cycle are
    project choices. 3GPP has not yet standardized 6G KPIs, so these are research targets."""
    latency_ms: float
    reliability: float
    jitter_ms: float
    user_rate_mbps: float = 0.0                 # per-user experienced downlink rate (eMBB)
    connection_density_per_km2: float = 0.0     # mMTC
    max_device_duty_cycle: float = 1.0          # mMTC low power: share of time a device radio is active


@dataclass
class QosMapping:                           # TS 23.501 Table 5.7.4-1
    five_qi: int
    resource_type: str                      # GBR | Non-GBR | Delay-critical GBR
    priority_level: int                     # lower value = higher priority
    pdb_ms: float
    per: float


@dataclass
class OrchestratorPolicy:                   # project-specific, not standardized
    min_share: float                        # never allocate below this fraction (if needed)
    max_share: float                        # never allocate above this fraction
    headroom: float                         # over-provision factor on forecast demand
    nominal_se_bits_per_re: float           # link efficiency assumption for this slice type
    kpi_weights: Dict[str, float] = field(default_factory=dict)  # per-slice KPI priorities
    delay_critical: bool = False            # may pre-empt PRBs above others' guarantees


@dataclass
class SliceSpec:
    name: str
    slice_type: str                         # eMBB | URLLC | MIoT
    tenant: str
    profile: ServiceProfile
    qos: QosMapping
    policy: OrchestratorPolicy
    sixg: SixGTargets = None

    def priority_order(self):
        """KPIs from most to least important for this slice (from kpi_weights)."""
        w = self.policy.kpi_weights
        return sorted(w, key=lambda k: -w[k])

    # PRBs per slot needed to carry the guaranteed rate at nominal efficiency
    def guaranteed_prb(self) -> float:
        bits_per_slot = self.profile.dLThptPerSlice_guaranteed_mbps * 1e6 * CARRIER["slot_ms"] / 1e3
        return bits_per_slot / nominal_bits_per_prb(self.policy.nominal_se_bits_per_re)

    def guaranteed_bits_per_slot(self) -> float:
        return self.profile.dLThptPerSlice_guaranteed_mbps * 1e6 * CARRIER["slot_ms"] / 1e3

    def guaranteed_prb_at(self, bits_per_prb: float) -> float:
        """Guarantee is a THROUGHPUT promise: PRBs needed at the CURRENT link efficiency."""
        return self.guaranteed_bits_per_slot() / bits_per_prb

    def to_rfc9543(self) -> dict:
        """Network Slice Service description per IETF RFC 9543 (SLOs + SLEs)."""
        return {
            "network-slice-service": self.name,
            "customer": self.tenant,
            "slos": {
                "guaranteed-cir-mbps": self.profile.dLThptPerSlice_guaranteed_mbps,
                "maximum-one-way-delay-ms": self.profile.latency_ms,
                "one-way-delay-variation-ms": self.profile.jitter_ms,
                "maximum-permissible-packet-loss-rate": 1 - self.profile.reliability,
                "availability-pct": self.profile.availability,
            },
            "sles": {
                "isolation": "hard" if self.profile.resourceSharingLevel == "NON-SHARED" else "soft",
            },
            "3gpp-mapping": {"sST": self.profile.sST, "5QI": self.qos.five_qi},
        }


def nominal_bits_per_prb(se: float) -> float:
    return CARRIER["re_per_prb_slot"] * (1 - CARRIER["overhead"]) * se


# ── Slice catalogue ───────────────────────────────────────────────────────
# KPI weights = "priority of parameters" per slice type (sum to 1), enforced in
# SliceOrchestrator._sla_score (provisioning margin) and tie-breaking (R4):
#   URLLC: latency > reliability > throughput
#   eMBB:  throughput > latency > reliability
#   MIoT (mMTC, SST 3): connections > reliability > latency = throughput
W_URLLC = {"latency": 0.5, "reliability": 0.4, "throughput": 0.1}
W_EMBB = {"throughput": 0.6, "latency": 0.3, "reliability": 0.1}
W_MIOT = {"connections": 0.5, "reliability": 0.3, "latency": 0.1, "throughput": 0.1}

# mMTC access floor (R2a) keeps devices connected under contention
MIOT_ACCESS_FLOOR = 0.02


def catalogue() -> Dict[str, SliceSpec]:
    return {
        "URLLC-1": SliceSpec(
            "URLLC-1", "URLLC", "Tenant-A (factory control)",
            # TR 38.913: 1-10^-5 within 1 ms; 5QI 82 is the closest standardized row
            ServiceProfile(SST["URLLC"], 1.0, 0.99999, 20.0, 200, "SHARED", jitter_ms=0.5),
            QosMapping(82, "Delay-critical GBR", 19, 10.0, 1e-4),
            OrchestratorPolicy(0.0, 0.60, 2.0, 1.0, W_URLLC, delay_critical=True),
            SixGTargets(latency_ms=0.5, reliability=1 - 1e-7, jitter_ms=0.1)),
        "eMBB-1": SliceSpec(
            "eMBB-1", "eMBB", "Tenant-A (AR / low-latency video)",
            ServiceProfile(SST["eMBB"], 10.0, 0.999999, 60.0, 50, "SHARED", jitter_ms=5.0),
            QosMapping(80, "Non-GBR", 68, 10.0, 1e-6),
            OrchestratorPolicy(0.0, 0.90, 1.15, 3.5, W_EMBB),
            SixGTargets(latency_ms=5.0, reliability=1 - 1e-5, jitter_ms=2.0, user_rate_mbps=100.0)),
        "MIoT-1": SliceSpec(
            "MIoT-1", "MIoT", "Tenant-B (smart metering)",
            ServiceProfile(SST["MIoT"], 300.0, 0.999999, 3.0, 5000, "SHARED", jitter_ms=100.0),
            QosMapping(9, "Non-GBR", 90, 300.0, 1e-6),
            OrchestratorPolicy(MIOT_ACCESS_FLOOR, 0.30, 1.3, 0.6, W_MIOT),
            SixGTargets(latency_ms=100.0, reliability=1 - 1e-5, jitter_ms=50.0,
                        connection_density_per_km2=1e6, max_device_duty_cycle=0.01)),
        "eMBB-2": SliceSpec(
            "eMBB-2", "eMBB", "Tenant-C (live video streaming)",
            ServiceProfile(SST["eMBB"], 100.0, 0.999, 40.0, 20, "SHARED", jitter_ms=30.0),
            QosMapping(7, "Non-GBR", 70, 100.0, 1e-3),
            OrchestratorPolicy(0.0, 0.60, 1.15, 3.0, W_EMBB),
            SixGTargets(latency_ms=20.0, reliability=1 - 1e-4, jitter_ms=10.0, user_rate_mbps=50.0)),
        # Requested mid-run; should be REJECTED by admission control (not enough
        # guaranteed capacity left). Its traffic is never generated.
        "URLLC-2": SliceSpec(
            "URLLC-2", "URLLC", "Tenant-D (remote surgery)",
            ServiceProfile(SST["URLLC"], 1.0, 0.99999, 25.0, 50, "SHARED", jitter_ms=0.5),
            QosMapping(82, "Delay-critical GBR", 19, 10.0, 1e-4),
            OrchestratorPolicy(0.0, 0.60, 2.0, 1.0, W_URLLC, delay_critical=True),
            SixGTargets(latency_ms=0.5, reliability=1 - 1e-7, jitter_ms=0.1)),
    }
