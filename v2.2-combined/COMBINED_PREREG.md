# v2.2 combined campaign: pre-registration

Written on 14 December 2026, before any v2.2 run was started. The rules below are not changed after
results come in; every result is reported, including the ones that fail. Results go to
`COMBINED_RESULTS.md` (written by `combined_report.py`, which applies exactly these rules).

## Why

v1.1 tested forecasting in the full 120 s storyline with 8 seeds and kept every raw result, so all
86 numbers in the paper can be rechecked. v2.1 added real features (anomaly alarms that act,
predictive admission that decides, autonomous teardown, actuation lag), but tested them in 31 s runs
with the storyline compressed 4×, mostly without raw results in the repository, and its one
performance gain (anomaly alarms with the forecasting orchestrator, −0.15 pp, 8 of 8 seeds) came
from a comparison that was not in its pre-registration, between runs that also differed in how
tenant C's slice was torn down. v2.2 tests the v2.1 features the v1.1 way.

## Set-up (all tests)

- ns-3 `prism-slice-5g` (v2.1 sources), single-cell v1 layout (`--nCells=1`), driven by `ns3_bridge.py`.
- The full 120 s storyline, not compressed (`--eventScale=1`): tenant C 30–100 s, eMBB-1 flash crowd
  40–80 s (ramp 40–55 s), IoT storm 60–63 s, URLLC alarm burst 90–92 s.
- v2's 384 kB RLC transmit buffer in every run (`--bufferKb=384`, README_v2 item 15). v2.1's
  milestone runs used the 4 MB v1 default.
- Runner `orchestrator/combined_campaign.py`; report `orchestrator/combined_report.py`.
- **Metric (C1, C3, C4):** SLA violation rate per run, the function used by the v1.1 8-seed test
  (`compare_seeds.violation_rate`): the share of active slice-windows after the 1 s warm-up in which
  a slice missed throughput, latency or reliability.
- **Decision rule (C1–C4), the same as v1.1 and v2.1:** A "improves" on B only if the 95 % Student-t
  interval of the paired difference A − B over the seeds lies entirely below zero. The exact
  two-sided Wilcoxon p-value is reported but does not decide.
- Seeds 1–8 for C1–C4 (`RngRun`), 1–4 for C5, seed 1 for E1.
- New in v2.2: `--autonomyMode alarms` switches on only the anomaly → action loop (no autonomous
  teardown), and `--autonomyMode teardown` only the teardown loop. v2.1's `--autonomy` switched on both.

## Tests

**C1: anomaly alarms that act improve SLA compliance (core; stress, 300 ms actuation lag)**
`orch` with alarms acting (`orch_lag_alarms`) vs `orch` without (`orch_lag`); the same lifecycle,
tenant teardown by request in both. This repeats v2.1's after-the-fact comparison as a planned test,
at full length and without the teardown difference.
- Met if `orch_lag_alarms` improves on `orch_lag` by the rule above.
- Also reported: in how many runs an alarm raised a margin; that no run tore down a slice by itself.

**C2: predictive admission inside the flash crowd (core; in_contract, no lag)**
Tenant C requests eMBB-2 at 50 s, inside the flash crowd, instead of at 30 s (`flash_admission`).
`orch` (R6 + R6b) vs `orch_reactive` (R6 only).
- C2a (decides): met if in at least 6 of 8 seeds `orch` rejects the request with R6b (static fit true,
  forecast fit false) while `orch_reactive` admits it.
- C2b (helps): met if `orch` improves on `orch_reactive` by the rule above on the violation rate of
  the three slices already running (URLLC-1, eMBB-1, MIoT-1) between 50 and 80 s. v2.1 reported this
  window but did not test it.

**C3: as C1 in the in_contract scenario (extended)**
- Met if `orch_lag_alarms` improves on `orch_lag` by the rule above.

**C4: forecasting under actuation lag in the full storyline (extended; stress, 300 ms lag)**
`orch` vs `orch_reactive`, both with the lag. v2.1 found no difference in 31 s runs; v1.1 found none
without lag in 120 s runs.
- Met if `orch_lag` improves on `reactive_lag` by the rule above.

**C5: autonomous teardown in the full storyline (extended; stress, seeds 1–4)**
Tenant C sends no teardown request; its traffic stops at 100 s; teardown loop only.
- Met if in every run the orchestrator deactivates eMBB-2 between 103.0 and 103.5 s and deallocates
  it 2 s later (±0.15 s), with two TS 28.532 deletion notifications, and tears down no other slice.

**C6: eMBB-1 frame jitter with the 384 kB buffer (all runs)**
- Reported: the share of 100 ms windows in which eMBB-1 frame jitter (p99 − p50 of frame delays) is
  ≤ 5 ms, per run set.
- Met if ≥ 95 % in the `in_contract` / `orch_flash` runs (the run set v2.1 judged, with the 4 MB
  buffer, at 61 %).

**S1: the orchestrator follows the slice-management standards (all runs)**
The orchestrator should not only perform but also support the standards. Every run keeps PRISM's
management-plane record (`ts28531` in `orchestrator.json`); the report audits it independently.
- Met if in every run: (a) every TS 28.531 operation (allocateNsi, activateNsi, modifyNsi,
  deactivateNsi, deallocateNsi, reserve) is legal in the slice's state at that moment; (b) each is
  announced by exactly the TS 28.532 notifications it implies (creation, attribute-value change,
  deletion; one for the NetworkSlice and one for its RAN NetworkSliceSubnet), in order; (c) the
  TS 28.541 managed objects left at the end match the operations, each NetworkSlice with a
  standardized S-NSSAI (TS 23.501 SST 1–6) and a valid subnet reference; and (d) the control loop
  (100 ms) lies in the O-RAN near-RT RIC range (10 ms–1 s) and the slowest decision (p99 per run)
  takes ≤ 10 ms, so it would fit even the fastest near-RT loop.
- This checks PRISM's own record of what it did; it is not a 3GPP conformance certification, and the
  transport and core parts of a slice are outside PRISM.

**S2: 4G / 5G / 6G delay targets under load (all runs)**
Measured: the share of all packets sent that arrive within the limit (lost packets count as late),
pooled over the seeds of each run set. Judged on the `in_contract` / `orch_flash` runs (no lag,
8 seeds); every run set is reported.
- S2a (5G): met if ≥ 99.999 % of URLLC-1 packets arrive within 1 ms (ITU-R M.2410 URLLC reliability).
- S2b (6G): met if ≥ 99.99999 % of URLLC-1 packets arrive within 0.5 ms (PRISM's 6G design target;
  IMT-2030 gives ranges, not final values).
- Reported, no pass rule: eMBB-1 within 4 ms (5G eMBB user-plane latency); URLLC-1 and eMBB-1
  within 10 ms (4G, IMT-Advanced user-plane latency).
- The IMT latency figures are defined for unloaded test conditions; here every packet of the
  loaded 120 s storyline counts, which is stricter.

**E1: 6G-style 0.125 ms slots (extended; exploratory, seed 1, no pass rule)**
`orch` with numerology 3 vs numerology 2, both scenarios, no lag. Reported: URLLC-1 median and
p99.999 delay, the share within 0.5 ms (the 6G design target) and within its contract budget, and
the SLA violation rate. One seed is a first look, not a test.

## Not part of the rules

- The rule audit (control periods checked, rule violations, decision time) over all runs is reported
  as in v1/v1.1.
- If a run fails, it is reported and re-run once with the same seed; a test with fewer than 8 paired
  seeds is reported as incomplete, not judged.
