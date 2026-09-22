# Four defects found and fixed in the ns-3 data plane (September 2026)

Every figure in this document comes from ns-3 runs of the PRISM scenario (5G NR n78, 100 MHz,
14 UEs, seed 1) executed on 16 September 2026. Each fix was tested as an on/off A/B pair on the
**same binary** before being adopted, and each is a switchable ns-3 option so the comparison can
be repeated.

| Fix | Switch (default) | File |
|---|---|---|
| 1. Delay-critical transmissions take the earliest symbols of the slot | `ns3::SliceAwareMacScheduler::DelayCriticalFirst` (true) | `slice-aware-mac-scheduler.cc` |
| 2. EN-DC fast switching returns a UE to 5G NR after an outage | `--endcSwitchBack` (true) | `prism-slice-5g.cc` |
| 3. In-contract delay-critical traffic is served before other slices' banked guarantee credit | `ns3::SliceAwareMacScheduler::DelayCriticalBeforeGuarantees` (true) | `slice-aware-mac-scheduler.cc`, `slice-registry.cc` |
| 4. A UE's uplink is never starved by its own downlink backlog (RLC acknowledged-mode deadlock) | `ns3::SliceAwareMacScheduler::UplinkFirstSymbol` (true) | `slice-aware-mac-scheduler.cc` |

The final validated numbers for the complete system are in `NS3_REFERENCE_RESULTS.md`.

---

## The symptom

In the earlier validated build, URLLC-1 - whose top-priority parameter is latency - met its SLA in
only **7.6 %** of 100 ms windows under the orchestrator, while a fixed split reached 74.1 %. It never
failed on throughput or loss; it failed on latency in 1,090 of 1,180 windows.

The per-packet delay histogram showed why every policy was on a knife edge: **no** packet of any
policy arrives under 0.5 ms (the ns-3 mmWave processing pipeline takes three to four 0.25 ms slots),
about 40 % arrive in 0.50-0.75 ms and **about 59 % arrive in 0.75-1.00 ms**, just under the budget.
Anything that delays a URLLC transmission slightly pushes it over 1 ms.

The late fraction tracked eMBB activity, not URLLC's allocation:

| Policy (old build, in contract) | URLLC packets later than 1 ms | eMBB-1 delivered |
|---|---|---|
| static | 0.05 % | 43.5 Mbps |
| priority | 0.29 % | 104.7 Mbps |
| orch | 0.87 % | 117.1 Mbps |
| shared | 1.27 % | 117.1 Mbps |

URLLC's own radio share was the same under every slicing policy (about 15.7 %), so it was never
starved of spectrum. That ruled out allocation size and pointed at *when* URLLC was transmitted.

An earlier attempt (sizing URLLC on its achieved rather than MCS-implied efficiency, "R3b") was
tested on ns-3 and **reverted**: it inflated URLLC's reservation to its 60 % cap, cut eMBB-1 under
stress from 99.6 % to 68.0 % and total throughput by 35 %, and its apparent URLLC gain came only
from disturbing eMBB traffic.

---

## Defect 1 - HARQ retransmissions were placed ahead of URLLC in every slot

**Mechanism.** The scheduler lays out a slot's downlink transmissions in the order it creates
them: HARQ retransmissions first, then new data. New data was already ordered URLLC-first, but only
*after* every retransmission. Each eMBB retransmission therefore pushed URLLC later inside the slot
- about 18 microseconds per symbol - enough to move a packet from 0.98 ms to beyond 1 ms. The PHY
transmits each allocation at its start symbol, so position in the slot is delay.

**Fix.** Just before the slot is handed to the MAC/PHY, the downlink data allocations are re-laid
out with delay-critical UEs first, whether new data or retransmission, and start symbols are
recomputed contiguously. The total downlink length is unchanged, so uplink positions and the uplink
allocation map are untouched; the MAC tags every PDU (new and retransmitted) with the final start
symbol, so PHY packet lookup stays consistent.

**Evidence (20 s, in contract).**

| Policy | Fix | URLLC windows OK | URLLC packets later than 1 ms |
|---|---|---|---|
| priority | off | 26.7 % | 0.275 % |
| priority | **on** | **99.4 %** | **0.004 %** |

eMBB-1 was unchanged (100 %, 72.1 Mbps). Under the orchestrator the same fix alone did not help -
see defect 3.

## Defect 2 - a single 5G outage stranded a UE on LTE for the rest of the run

**Mechanism.** The scenario redraws each UE's line-of-sight condition every 100 ms (dynamic
street-canyon blockage). When a UE's best NR SINR fell below the -5 dB outage threshold, ns-3's
LTE anchor fast-switched it to the LTE leg. The switch *back* lives only inside
`LteEnbRrc::ThresholdBasedSecondaryCellHandover`, which the scenario's
`SecondaryCellHandoverMode = NoAuto` never calls. One outage therefore moved a UE to LTE permanently.

**How it showed up.** In one run URLLC was perfect for 5.7 s, then `within_pdb` fell to exactly
0.500, its radio share halved and p99 became 4 ms - one of the two URLLC UEs had gone to LTE. The
X2 trace confirmed it: URLLC packets forwarded from the LTE anchor to the NR gNB dropped from 9,986
to exactly 4,996 per half-second. The same signature is present in the old validated reference
(`in_contract/orch_reactive`, 107.7 s to the end), so the earlier campaign was partly affected
by chance.

**Fix.** `SecondaryCellHandoverMode = Threshold`. With a single NR cell it performs no inter-cell
handovers; it only returns a UE to NR once its SINR is back above -3 dB (ns-3's 2 dB hysteresis).
Outage episodes are now counted from the anchor's SINR reports and written to each run's
`meta.json` (`nrOutage`), so they are visible rather than silent.

**Evidence (20 s, orchestrator, same seed).**

| Switch-back | URLLC outage episodes | URLLC packets later than 1 ms |
|---|---|---|
| off (old behaviour) | 1 | **37.868 %** |
| **on** | 1 | **0.800 %** |

The "off" run reproduces the stalled run to the last digit, so the result is deterministic and the
switch-back is the cause of the difference.

## Defect 3 - banked eMBB guarantee credit was paid out ahead of URLLC

**Mechanism.** Under the orchestrated policy each slot served (A) every slice's guarantee credit
in priority order *before* (B) the delay-critical step. URLLC's guarantee credit is about 0.74
symbols per slot, but under TDMA each URLLC UE with data needs a whole symbol, so its real need is
about two. eMBB-1's credit accumulates up to 8.5 symbols and is paid out in one slot when a video
frame arrives, so eMBB's banked guarantee could claim the symbols URLLC needed. Strict priority has
no such step, which is why it reached 99.4 % while the orchestrator stayed near 15 %.

**Fix.** Delay-critical slices are served first within the slot. Guarantee credit carries over
between slots, so every other slice still receives its guaranteed rate over the control period; it
simply cannot cut in front of a packet with a 1 ms deadline. To preserve isolation this applies only
while the slice's offered traffic **conforms to its contract**: a token bucket in bits, refilled at
the slice's guaranteed rate with a depth of one 100 ms window, is charged with every packet the
slice's users generate. A slice that breaches its contract loses the privilege and its excess waits
behind other tenants' guarantees. The share of slots in which each delay-critical slice was out of
contract is written to `meta.json` (`contractPolicer`).

**Evidence (60 s, orchestrator, fixes 1 and 2 on).**

| Scenario | Fix 3 | URLLC windows OK | URLLC packets later than 1 ms | URLLC p99.999 | eMBB-1 windows OK |
|---|---|---|---|---|---|
| in contract | off | 21.9 % | 0.577 % | 4.50 ms | 94.3 % |
| in contract | **on** | **99.3 %** | **0.001 %** | **1.25 ms** | 95.9 % |
| stress* | off | 15.2 % | 0.773 % | 1.75 ms | 93.3 % |
| stress* | **on** | **99.1 %** | **0.002 %** | **1.25 ms** | 89.5 % |

\*The stress scenario's contract breaches happen at 60-63 s and 90-92 s, outside these 60 s runs,
so in 0-60 s the two scenarios differ only in random video frame sizes; the eMBB-1 differences
(+1.6 and -3.8 points) are of the same size as the run-to-run variation between the two controls.
Isolation during an actual breach is verified in the full-length runs reported in
`NS3_REFERENCE_RESULTS.md`.

## Defect 4 - at the flash-crowd peak, eMBB's acknowledged-mode link deadlocked

**Symptom.** In a 95 s stress run with fixes 1-3, eMBB-1 delivered traffic normally up to t = 52 s,
including 212 Mbps during the flash-crowd ramp. At t = 53 s, with 228 Mbps offered and the radio
99.5 % used, delivery collapsed to about 25 Mbps while eMBB-1 kept 73 % of all symbols, and from
t = 80 s it delivered **0 Mbps**, still holding 73 % of the radio, even after offered load fell back to
70 Mbps. The RLC trace showed the transmit buffers of all eight eMBB-1 UEs filling to the 4 MB
maximum within one second and staying full.

**Mechanism.** The per-UE step of the allocator gave each UE's symbols to its downlink first and to
its uplink only once the downlink need was fully met. When a UE's downlink backlog exceeds a slot's
worth, its uplink is never granted, so the RLC STATUS reports of its acknowledged-mode bearer never
reach the gNB. The RLC transmit window stalls, the downlink buffer fills, which keeps the downlink
need maximal and the uplink starved: a deadlock that does not clear when load falls.

**Why earlier runs looked fine.** This is the most important finding of the investigation. A 60 s
diagnostic in the stress scenario isolated the trigger:

| Run | EN-DC handling | eMBB-1 buffers full at 58 s | eMBB-1 delivered, 53-60 s |
|---|---|---|---|
| X1 | switch-back (fix 2) | 7 of 8 | 99 Mbps |
| X5 | never switch to LTE | 6 of 8 | 99 Mbps |
| X2, X3, X4 | NoAuto (defect 2 present) | 0 of 8 | 215-261 Mbps |

The deadlock appears whenever eMBB traffic *stays on 5G NR*. It was absent only in runs where
defect 2 had stranded some eMBB UEs on LTE, which took their traffic off the NR carrier so that it
never saturated. **The earlier validated reference campaign was protected from this deadlock by
the stranding bug**, which also explains why it carried the flash crowd with the radio only 78 % used.

**Fix.** Before the per-UE loop hands out downlink symbols, every UE with pending uplink (RLC
status, buffer status report) receives one uplink symbol. Status reports are tiny, so this costs
almost nothing, and it removes the deadlock at its source rather than relying on traffic leaving
the carrier. Fix 2 (switch-back) is kept: an EN-DC UE should return to NR after an outage.

### Refinement of fix 4 (18-19 Sep 2026)

Applied to every UE, the uplink-first symbol also delayed URLLC (URLLC windows 99.3 % → 84.2 % in a
45 s A/B test). It was narrowed in two steps, each tested on ns-3 with the same seed:

1. delay-critical (URLLC) UEs are excluded - URLLC windows back to 98.4 %, no deadlock;
2. the symbol is given only to UEs whose downlink backlog exceeds one slot (the only UEs that can
   deadlock). Over 1-70 s, URLLC late packets 0.0019 % (in contract) / 0.0037 % (stress), no deadlock.
   A minimum-gap timer variant did not beat it in both scenarios and stays in the code, off by default.

Attributes of the final build (`7b90956e22c6931d`): `DelayCriticalFirst=true`,
`DelayCriticalBeforeGuarantees=true`, `UplinkFirstSymbol=true`, `UplinkFirstDelayCritical=false`,
`UplinkFirstOnlyBacklogged=true`, `UplinkFirstMinGapSlots=0`, `ProtectDelayCritical=true`.

## Final results (19 Sep 2026, 30 runs: 5 policies × 2 scenarios × 3 seeds, 120 s)

SLA violations over all slice-windows, mean of 3 seeds (full tables: `NS3_REFERENCE_RESULTS.md`):

| Policy | In contract | Stress |
|---|---|---|
| shared (no slicing) | 25.76 % | 27.20 % |
| static | 6.78 % | 13.36 % |
| priority | 9.91 % | 11.53 % |
| orchestrator, no forecast | 1.14 % | **1.18 %** |
| **orchestrator (PRISM)** | **0.93 %** | 1.47 % |

Before the fixes the same orchestrator had 25.71 % / 23.68 % and lost to priority. No run showed an
ns-3 error, a UE stranded on LTE or an eMBB deadlock. The `shared` seed-1 runs come from the
16 Sep 21:31 build; no code on the shared path changed after it.

Open issue: rare bursts in which one of the two URLLC phones stalls for 0.1-0.5 s (half the
window's URLLC packets late, up to 288 ms). 4 of the 5 worst coincide with an NR radio outage on a
URLLC phone; the fifth (in contract, seed 2, 83.3 s) is not explained by the recorded traces.

---

## What did not change

- The orchestrator's allocation rules R1-R7, R2a, admission rules R6/R6b and their audit.
- The trained per-slice predictors.
- The `shared` baseline, which remains unmodified ns-3 round robin (fixes 1, 3 and 4 are inactive
  for it; fix 2 is a scenario setting and applies to every policy).
- The radio configuration, traffic model and scenario timeline.
