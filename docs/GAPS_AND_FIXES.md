# PRISM: what works, the open gaps, and how to fix them

Status on 14 December 2026, after v1, v1.1 and v2.1 (v2.2 was then prepared but not run). The v2.2
results for these gaps are in the section "Update, 17 December 2026" at the end.
Every statement below comes from a measured run or a unit test; open causes are marked as such.

## Short answer

The orchestrator works as a rule-based closed-loop slice manager **on one cell**. It re-divides the
radio every 100 ms, keeps tenants isolated, controls admission and runs the slice lifecycle, and it
clearly beats no slicing, a static split and strict priority. Not yet shown:

- that its AI parts (forecasting, alarms that act) improve on the rules;
- that it works across several cells (the full 3-cell, 51-UE scenario never finished);
- that it meets the strict 5G URLLC targets.

Most 5G/6G failures in `v2-multi-cell/PRISM_v2/IMT_COMPLIANCE.md` (peak rate, uplink URLLC latency,
500 km/h) come from simulator limits, not from the orchestrator. The 3-cell URLLC problem and the
missing multi-cell run are the biggest gaps for the orchestrator itself.

## What works (measured)

| What | Evidence |
|---|---|
| Closed loop every 100 ms, quotas enforced in every slot | 0 rule violations in 38,400 control periods; decisions take 1.65 ms on average |
| Dynamic reallocation | URLLC goes from about 11 % to 35 % of the carrier within one 100 ms period during the alarm burst; eMBB-1 takes the spare capacity |
| SLA protection (one cell, 120 s storyline) | SLA-violating windows 25.8 % with no slicing vs 0.93 % with PRISM; under stress 27.2 % vs 1.47 %. Throughput 143 Mbit/s, the same as an unsliced cell |
| Isolation | while two tenants broke their contracts, the others stayed at 99.9–100 % of windows within SLA |
| Admission control | R6 refuses requests that do not fit; R6b (predictive) refused tenant C inside the flash crowd in 4 of 4 seeds |
| Autonomous lifecycle (TS 28.531) | 16 of 16 runs tore an idle slice down at the right time with the TS 28.532 notifications; 12 unit tests pass |
| Under load at 3.5 GHz, 3 cells | URLLC within 1 ms: 66 % with PRISM vs 37 % without slicing |

## Built, but no proven benefit

| What | Result |
|---|---|
| AI forecasting (LSTM, Transformer, GRU) | no significant SLA gain over the reactive orchestrator: 8 seeds in v1.1, and again under a 300 ms actuation lag in v2.1 |
| Anomaly alarms that act | fire and act in 8 of 8 runs; the pre-registered benefit test was not significant (the −0.15 pp result came from an extra comparison that also differed in slice teardown). v2.2 tests C1/C3 repeat it properly |
| Predictive admission (R6b) | decides differently from R6, but the running slices were not measurably better protected (v2.2 test C2b) |

## Gaps and recommended fixes (in recommended order)

### 1. The full 3-cell, 51-UE scenario never finished (out of memory)

- **Status:** the attempt ran on another laptop, ran out of memory and was stopped. No v2 scenario result exists.
- **Likely cause (not measured yet):** the 3GPP channel matrices (64-element gNB arrays × 51 UEs × 4
  base stations), the 4 MB RLC buffers and large trace files such as `X2Stats.txt`.
- **Fix:**
  1. Measure peak memory (`/usr/bin/time -f %M`) on a short run, about 10 s of simulated time.
  2. Turn off trace files the analysis does not use, and use v2's 384 kB RLC buffer.
  3. Run on a machine with more memory (the development PC gives WSL about 11 GB and 16 cores),
     with only as many simulations at once as memory allows, possibly 1–2.
- **Effort:** about 1 h to measure and set up. The campaign is long: a single-cell 120 s run took
  3.3–5.3 h, and 3 cells will be slower.

### 2. URLLC on 3 cells is about 10× slower than on one cell

- **Status:** unloaded URLLC downlink mean 7.6 ms on 3 cells vs 0.77 ms on one cell at 3.5 GHz
  (4.1 vs 0.45 ms at 7 GHz). Static UEs change serving cell 1–3 times per second, but delays above
  10 ms and losses also hit UEs that never hand over, so handovers alone do not explain it.
  **Cause not found.**
- **Candidate causes:** the channel is redrawn every 100 ms and pushes UEs into outage and onto the
  slower LTE leg (EN-DC fast switching); X2 forwarding during cell changes; inter-cell interference.
- **Fix, step 1 (diagnosis):** short runs that switch off one cause at a time:
  - no NR handovers (`--handoverMode=NoAuto`);
  - no channel redraw (longer `ns3::ThreeGppChannelModel::UpdatePeriod`);
  - a lower outage threshold (`--outageDb`), so UEs do not fall back to LTE;
  - neighbour cells present but idle.

  Also log which path (NR or LTE leg) each late packet took.
- **Fix, step 2 (depends on the cause):** handover settings (time-to-trigger, hysteresis), keeping
  URLLC off the LTE fallback, or reserving URLLC resources in every cell.
- **Effort:** about half a day for the diagnosis (short runs).

### 3. URLLC under full eMBB load at 28 GHz and 7 GHz

- **Status:** almost no URLLC packets within 1 ms on 3 cells, with or without PRISM. Cause not established.
- **Fix:** split each late packet's delay into queueing, HARQ retransmissions and RLC. Then change
  the slice-aware scheduler so URLLC is served first in every slot with reserved symbols
  (mini-slot style), and test a larger URLLC MCS back-off.
- **Effort:** 1–2 days including runs.

### 4. URLLC 99.999 % within 1 ms, and rare stalls up to 288 ms

- **Status:** 96.8 % of URLLC windows meet the SLA on one cell; the worst delay seen was 288 ms.
- **Fix:**
  - find where the stalls come from (RLC acknowledged-mode retransmission is a likely source); if
    so, carry URLLC on unacknowledged-mode RLC;
  - send URLLC copies over both legs (LTE and NR) if the module supports PDCP duplication;
  - use 0.125 ms slots (numerology 3): at 7 GHz on one cell this already gives 99.3 % within 1 ms.
- **Simulator limit:** the ns-3 mmWave module has no configured-grant uplink (TS 38.214 6.1.2.3),
  so uplink URLLC cannot reach 1 ms in this simulator whatever the orchestrator does.

### 5. AI forecasting and alarms show no benefit

- **Why:** 94–99 % of SLA misses are URLLC radio misses, which demand forecasting cannot prevent.
- **Fix, either or both:**
  - aim the AI at the actual cause: predict URLLC signal drops and blockage, and raise the URLLC
    margin before they happen;
  - test it where forecasting can matter: longer actuation lag (about 1 s, like slower O-RAN
    reconfiguration), tighter capacity, misses driven by eMBB demand.
- Pre-register the test before running it, as v1.1 and v2.2 do.

### 6. eMBB-1 frame jitter ≤ 5 ms

- **Status:** 57–61 % of windows within 5 ms against 95 % required. The v2.1 runs used the 4 MB
  v1 RLC buffer, which probably explains the ~1 s frame delays.
- **Fix:** v2.2 test C6 re-checks it with v2's 384 kB buffer. If it still fails, add deadline-aware
  scheduling for video frames (serve the oldest frame first).

### 7. O-RAN integration

- **Status:** PRISM talks to the simulator over two FIFOs, not over the O-RAN E2 interface.
- **Fix:** ns-O-RAN supports E2. Run PRISM's decision logic as an xApp on a near-RT RIC
  (O-RAN Software Community), with the rules unchanged.
- **Effort:** about 1–2 weeks.

## Standards limits that are not orchestrator gaps

From `v2-multi-cell/PRISM_v2/IMT_COMPLIANCE.md` and `STANDARDS_5G_6G.md`:

| KPI | Why it fails in the simulator | Fix |
|---|---|---|
| Peak rate, peak spectral efficiency | one spatial layer (the ns-3 mmWave module has no MIMO) | report by the TS 38.306 formula, as ITU evaluates peak rate (8 layers: 17.2 Gbit/s per 400 MHz carrier); simulated MIMO needs a port to 5G-LENA (ns-3 NR module) |
| 5th-percentile and average spectral efficiency, user rate | single layer, no multi-user MIMO | only a simulator with MU-MIMO (5G-LENA) can approach 7.8 bit/s/Hz; a cleaner load test (no slicing, time-to-trigger handover) may improve the numbers 2–4× (estimate) |
| Area traffic capacity | measured on the 200 m outdoor layout, but it is an indoor-hotspot requirement | run an indoor layout (20 m between sites, indoor channel) |
| Mobility: 500 km/h | only 120 km/h was tested; ITU asks for an uplink rate of 0.45 bit/s/Hz at 500 km/h on a rural layout | rural layout (about 1.7 km between sites), straight-line driving at 120/250/500 km/h, faster channel updates |
| Mobility interruption 0 ms | hard handovers (41–64 ms gaps) | needs make-before-break handover (DAPS, 3GPP Rel-16), not in the module |

## Recommended order

1. Gaps 1 and 2: the orchestrator's real gaps, and the cheapest in compute.
2. Gaps 3 and 4.
3. Gap 5, pre-registered.
4. Gap 6 is waiting for the v2.2 results (`v2.2-combined/`).
5. Gap 7 and the 5G-LENA port are larger projects.

## Response in v2.2 (14 December 2026): prepared, nothing run yet

| Gap | What v2.2 now has | Still needed |
|---|---|---|
| 1. 3-cell run out of memory | `v2.2-combined/gap1_memory.sh`: peak memory (GNU time) of a 10 s 3-cell run with the 4 MB and the 384 kB RLC buffer, one at a time, and the largest output files | running it (about 1–2 h); switching off unused trace files needs a check of which files the mmWave module writes |
| 2. URLLC about 10× slower on 3 cells | four opt-in diagnosis runs in `kpi_campaign.py`, each switching one suspected cause off: `diag-noho` (`--handoverMode=NoAuto`), `diag-staticchan` (channel and LOS state never redrawn), `diag-lowoutage` (`--outageDb=-15`), `diag-all`; `diag_report.py` puts them next to `latency` and `latency-1cell` | running them (`--profiles 5g-fr1 --tests latency latency-1cell diag-noho diag-staticchan diag-lowoutage diag-all`); logging the NR/LTE path of late packets needs C++ work |
| 3. URLLC under full eMBB load | the URLLC MCS back-off can now be set in every 100 ms period (`PARAM urllcMcsBackoff=v` in the control line), and `ai_collect` tries 2, 4, 6, 8 and 10 | splitting late packets' delay into queueing / HARQ / RLC (C++); mini-slot reservation |
| 4. 99.999 % within 1 ms, stalls | unchanged; `--rlcAm=false` (UM RLC, all bearers) and `--numerology=3` already exist | runs |
| 5. AI shows no benefit | the AI now makes the decisions and aims at the cause: every 100 ms a learned policy picks each slice's margin and URLLC's link protection, trained against a model that predicts next-period SLA misses (held-out URLLC AUC 0.80 on the v1/v1.1 runs, 0.71 for "same as now"); rules R1–R7 stay as an audited shield; tests A0–A5 pre-registered on new seeds (`v2.2-combined/AI_PREREG.md`) | `ai_collect` (16 runs), training, `ai_eval` (48 runs) |
| 6. eMBB-1 frame jitter | unchanged: waits for C6 | |
| 7. O-RAN E2 | the AI controller is a self-contained plain-Python module (`prism_ai/controller.py`, one call per control period) that an xApp could host | the xApp |

## Update, 16 December 2026: the AI evaluation is finished

| Gap | Status on 16 December 2026 |
|---|---|
| 1. 3-cell run out of memory | `gap1_memory.sh` started automatically when `ai_eval` ended (19:01); results follow in `v2.2-combined/` |
| 2. URLLC about 10× slower on 3 cells | the six diagnosis tests (12 runs) start automatically after gap 1; `diag_report.py` writes `DIAG_RESULTS.md` |
| 3. URLLC under full eMBB load | partly: the AI sets URLLC's MCS back-off every 100 ms (single cell only); the delay split and mini-slot reservation are not done |
| 4. 99.999 % within 1 ms, stalls | prepared, not run: pre-registered in `v2.2-combined/GAP4_PREREG.md` (UM RLC and 0.125 ms slots, each against the rules, seeds 21–28, 32 new runs); PDCP duplication cannot be tried, the module sends each packet over one leg only |
| 5. AI shows no benefit | the AI against the reactive orchestrator (milestone 8) is pre-registered in `v2.2-combined/AI_REACTIVE_PREREG.md`, not run. Tested on new seeds 21–28 by the pre-registered rules (`v2.2-combined/AI_RESULTS.md`): fewer SLA violations than the rules under stress (1.49 % vs 1.73 %, 7 of 8 seeds), no significant difference in contract (A1, A2 partly met); eMBB not harmed (A4 met); 0 rule violations and 0 AI faults, but decision p99 above 10 ms in 5 of 16 AI runs (A5 not met); not significantly better than the rules with the best fixed URLLC back-off (A3 not met). So no claim that the AI improves on the rules. Exploratory reasons (not pre-registered): `v2.2-combined/AI_EXPLORATORY.md` |
| 6. eMBB-1 frame jitter | C6 judged on all 64 v2.2 runs with the 384 kB buffer: not met, 57.6–59.9 % of windows within 5 ms per run set (95 % needed). Frame delay p99 is now about 104–121 ms per run instead of about 1 s, so the buffer explains the long delays but not the jitter. Deadline-aware video scheduling is not done |
| 7. O-RAN E2 | not started |

## Update, 17 December 2026: gaps 1 and 2 measured, milestone 8 tested

Details: `v2.2-combined/GAPS_1_2_RESULTS.md` (small result files in `v2.2-combined/diagnostics/`) and
`v2.2-combined/AI_REACTIVE_RESULTS.md`.

| Gap | Status on 17 December 2026 |
|---|---|
| 1. 3-cell run out of memory | partly answered: 10 s of the 3-cell, 51-UE run peaks at about 325 MB with either RLC buffer. The flash crowd starts at 40 s, so this covers the quiet phase only; memory over a full 120 s run is still not measured |
| 2. URLLC about 10× slower on 3 cells | diagnosis done (12 runs): fallback to LTE is ruled out (0 outages), handovers are not the cause (without them the mean rises from 7.6 to 18.8 ms), and freezing the channel barely changes the mean (7.4 ms). Most of the delay then sits in 5 of 18 users. **Cause still not proven**; inter-cell interference is the candidate left, and testing it needs a simulator option for idle neighbour cells |
| 5. AI shows no benefit | the AI against the reactive orchestrator (milestone 8), by the pre-registered rules (`v2.2-combined/AI_REACTIVE_RESULTS.md`, 16 new runs): fewer SLA violations under stress in 7 of 8 seeds (1.49 % vs 1.70 %) but not significant, no difference in contract (R1 not met); fewer URLLC misses under stress (R2 partly met); eMBB not harmed (R3 met). **Milestone 8 not met.** Together with `ai_eval`: no claim that the AI improves on either rule-based orchestrator |
