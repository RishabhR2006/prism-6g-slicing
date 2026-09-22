# Orchestrator and dynamic slice allocation — addressing the senior teacher's feedback

## The teacher's points, and their status

| Teacher's point | Status |
|---|---|
| "We don't have dynamic allocation and orchestrator" | **Built and tested.** `orchestrator.py` manages slice lifecycles and re-allocates radio resources every 100 ms. |
| "Each slice has its own requirements, base model and priority of parameters" | **Built.** Each slice has its own standards-based profile and its own KPI priorities (`slice_profiles.py`). |
| "Dynamic allocation must follow the basic slice rules" | **Built and proven.** Seven written rules (R1–R7) are checked automatically: 0 violations in 14,412 checks, and the checker demonstrably catches broken allocators. |
| "Readings not up to 5G standards" | **Diagnosed; the test bench meets 5G targets.** The ns-3 simulator itself is **not changed yet**, which needs your machine (see the last section). |

## 1. Per-slice requirements and priorities (`slice_profiles.py`)

Each slice has three separate layers:

1. **What the tenant is promised:** ServiceProfile attribute names from TS 28.541, which TS 28.531 provisioning uses.
2. **The standard QoS class:** a 5QI from TS 23.501 Table 5.7.4-1.
3. **This project's allocation policy:** minimum and maximum share, safety margin and KPI weights. These are project choices, not standardized, and can be tuned.

| Slice | Tenant | Latency target | Reliability | Guaranteed rate | 5QI (priority level) | KPI priorities |
|---|---|---|---|---|---|---|
| URLLC-1 | A (factory control) | 1 ms (TR 38.913) | 99.999% | 20 Mbps | 82 (19) | latency 0.5, reliability 0.4, throughput 0.1 |
| eMBB-1 | A (AR/low-latency video) | 10 ms | 1 − 10⁻⁶ | 60 Mbps | 80 (68) | throughput 0.6, latency 0.3, reliability 0.1 |
| MIoT-1 | B (smart metering) | 300 ms | 1 − 10⁻⁶ | 3 Mbps | 9 (90) | reliability 0.6, latency 0.2, throughput 0.2 |
| eMBB-2 | C (live video) | 100 ms | 1 − 10⁻³ | 40 Mbps | 7 (70) | throughput 0.6, latency 0.3, reliability 0.1 |

Every slice is also exported as an IETF RFC 9543 Network Slice Service. The SLOs are guaranteed CIR, maximum one-way delay, maximum packet loss rate and availability; the SLE is isolation. See `results/lifecycle_log.json`.

## 2. The orchestrator (`orchestrator.py`)

**Lifecycle (TS 28.531 operations):** `allocateNsi` (with admission control: R6 contracted guarantees, plus R6b re-checking the fit against the forecast demand of running slices) → `activateNsi` → automatic `modifyNsi` every 100 ms → `deactivateNsi` → `deallocateNsi`.

**The rules, enforced and audited every control period:**

- **R1:** Never allocate more than the carrier has (273 PRB).
- **R2:** Every slice gets its guaranteed throughput when it needs it. Guarantees are converted to PRBs at the *current* channel quality, so they don't shrink when a channel degrades. If deep fading means the guarantees can't all fit, they are honoured in 5QI priority order.
- **R3:** Delay-critical slices (URLLC) are served next.
- **R4:** Extra capacity goes to the highest-priority unmet need first.
- **R5:** No slice exceeds its maximum share.
- **R6:** A new slice is admitted only if all guarantees still fit within 85% of the carrier.
- **R7:** Quotas go up immediately but come down gradually (at most −25% per 100 ms).

The MAC scheduler enforces the same order every 0.5 ms slot: guarantees in priority order, then URLLC, then quotas, then lending idle PRBs.

## 3. How it was tested (`ran_slice_sim.py`, `run_evaluation.py`)

**Test bench:** 5G NR band n78 (3.5 GHz), 100 MHz, 30 kHz subcarrier spacing, 273 PRBs, 0.5 ms slots. This is a slot-level queueing model, **not ns-3**: it has no propagation, mobility or HARQ. It models exactly what the orchestrator controls, namely who gets which PRBs and the resulting delay, loss and throughput per slice.

**120 s dynamic multi-tenant scenario:**

| Time | Event |
|---|---|
| 30 s | Tenant C joins |
| 40–80 s | eMBB flash crowd: 72 → 264 Mbps, about 4× its contract |
| 50 s | A URLLC-2 slice is requested and **rejected** (not enough guaranteed capacity) |
| 60 s | Smart-meter reconnection storm |
| 90 s | URLLC alarm burst |
| 100 s | Tenant C leaves |
| 110 s | Tenant C's slice is decommissioned |

**Approaches compared:**

- **No slicing:** the current twin's behaviour.
- **Fixed split:** each slice has a fixed share.
- **Priority only:** strict priority, no orchestrator.
- **Orchestrator:** measured demand only.
- **Orchestrator + forecast:** adds the demand forecast.

Each ran over 3 random seeds and 2 scenarios.

### Results: % of 100 ms windows meeting all of the slice's SLOs (mean over 3 seeds)

**All tenants within their contracts:**

| Approach | URLLC-1 | eMBB-1 | MIoT-1 | eMBB-2 |
|---|---|---|---|---|
| No slicing (current twin) | **0** | 100 | 97 | 66 |
| Fixed split | 99 | 98 | 100 | 99 |
| Priority only | 100 | 100 | **73** | **63** |
| **Orchestrator** | **100** | **99.9** | **100** | **100** |

**URLLC packets delivered within 1 ms** (7.5 million packets across 3 seeds):

| Approach | Result |
|---|---|
| No slicing | 51% |
| Fixed split | 99.30–99.66% (**fails** 99.999%) |
| Priority only | 100% (0 late or lost) |
| **Orchestrator** | **100% (0 late or lost)** |

**Why not just use the fixed split?** It misses the URLLC reliability target, and it wastes capacity: eMBB-1 averaged 83.6 Mbps against 101 Mbps with the orchestrator.

**Why not just use priority?** It starves lower-priority tenants. Tenant C and the smart meters see delays of 2 s or more and 34% loss for Tenant C.

**Stress test: URLLC-1 and MIoT-1 break their contracts.** The orchestrator keeps the tenants that behave fully compliant (eMBB-1 99.9%, eMBB-2 100%). The tenants that exceed their contracts absorb the cost: URLLC-1 98.3%, MIoT-1 97.2%. That is the rule working as designed: one tenant's excess cannot take another tenant's guarantee. By contrast, priority-only protects the breaching URLLC slice by starving Tenant C down to 60%.

**Rule audit:** 0 violations in 14,412 checks. As a control, deliberately broken allocators were run through the same audit and caught every time:

| Broken allocator | Violations caught |
|---|---|
| Reverse priority | 1,515 |
| Ignore guarantees | 4,500 |
| Overbooking | 1,529 |

## 4. Honest limitations and changes made along the way

- **The forecast adds nothing measurable here.** Reactive and predictive results are identical, because a 100 ms control loop already reacts faster than this traffic changes. The benefit comes from the rules, not from prediction. That matches the earlier finding that the existing data holds no advance warning of delay.
- **Scenario inconsistencies found and fixed:**
  - Tenant C's traffic exceeded its own 30 Mbps contract, so the contract was raised to 40 Mbps.
  - The original URLLC burst (~31 Mbps against 20) and IoT storm (~6 Mbps against 3) broke their contracts. They were resized to fit, and the original sizes are kept as the stress test.
- **Measurement corrections, applied equally to every approach:**
  - Throughput is judged by "nothing queued past its delay budget, or at least 95% of the guaranteed rate delivered". The old test counted in-flight video frames as failures.
  - Latency and loss targets apply only to traffic within the contracted rate, as in 3GPP.
- **A design flaw found and fixed:** guarantees were first defined in PRBs, so they silently shrank when the channel faded. They are now throughput-based.
- **Control stability:** quotas originally jumped by up to 149 PRB between 100 ms windows. Smoothing and debouncing cut this to about 95; the remaining movement is genuine traffic variation.
- **Traffic above contract is not protected.** eMBB-1's flash crowd loses 13.6% of its excess traffic, with p99 delay around 380 ms. That is expected and allowed.
- **Parameters that need your teacher's agreement:** the KPI weights, safety margins, maximum shares, the 85% admission limit, and the choice of 5QI per slice.

## 5. Why the ns-3 readings are not up to 5G standard

The evidence is in `scenario-slice.cc` and `run-scenario-slice.sh`:

- **Wrong radio setup for the targets:** `--configuration=0` selects 850 MHz, 20 MHz bandwidth, 1 antenna and a 1 km site spacing. That is LTE-like capacity.
- **Deliberately overloaded:** `--trafficModel=3` gives every 4th UE full-buffer UDP at 20 Mbps, plus TCP flows on others. With 17 UEs per gNB, the offered load far exceeds a 20 MHz single-antenna cell.
- **Huge queues:** `--bufferSize=10` means 10 MB RLC buffers, so overload turns into seconds of queueing delay (the 3–5 s p95 delays in `slice_analysis.csv`).
- **No retransmission:** `--rlcAmEnabled=false` (to avoid crashes) means lost packets are never recovered, hence the 25–50% loss.
- **No slicing:** traffic is assigned by `u % 4`, the scheduler has no slice awareness, and "URLLC" UEs receive 20 Mbps video-like traffic.

None of these can be fixed in Python. They need changes to the ns-3 scenario and scheduler, rebuilt and run on your machine.
