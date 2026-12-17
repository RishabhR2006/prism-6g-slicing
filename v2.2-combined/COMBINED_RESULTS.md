# v2.2 combined campaign: results

Rules: `COMBINED_PREREG.md`, fixed before the runs. Single cell, full 120 s storyline, 8 seeds, 384 kB RLC buffer. SLA violation rate = share of active slice-windows after the 1 s warm-up that missed throughput, latency or reliability (lower is better).

## Summary

| Test | Question | Result |
|---|---|---|
| C1 | Alarms that act lower SLA violations (stress, 300 ms lag) | not run yet |
| C2a | Predictive admission decides inside the flash crowd | not run yet |
| C2b | ... and that protects the running slices | not run yet |
| C3 | Alarms that act lower SLA violations (in contract, 300 ms lag) | not run yet |
| C4 | Forecasting beats reactive under a 300 ms lag (full storyline) | not run yet |
| C5 | Autonomous teardown in the full storyline | not run yet |
| C6 | eMBB-1 frame jitter ≤ 5 ms in ≥ 95 % of windows (384 kB buffer) | **not met** |
| S1 | Slices managed as 3GPP TS 28.531/28.532/28.541 describe; decisions fit the O-RAN near-RT loop | **not met** |
| S2a | 5G URLLC under load: 99.999 % of packets within 1 ms | incomplete (too few seeds; not judged) |
| S2b | 6G URLLC under load: 99.99999 % within 0.5 ms | incomplete (too few seeds; not judged) |
| E1 | 6G-style 0.125 ms slots (exploratory) | not run yet |

## C1: alarms, stress

Not run yet.

## C3: alarms, in contract

Not run yet.

## C2: predictive admission inside the flash crowd

Not run yet.

## C4: forecast vs reactive under a 300 ms lag

Not run yet.

## C5: autonomous teardown (tenant C's traffic stops at 100 s)

Not run yet.

## C6: eMBB-1 frame jitter

| run set | runs | windows | frame jitter ≤ 5 ms | frame delay p99 per run (ms) |
|---|---|---|---|---|
| in_contract/ai_nr2 | 8 | 9440 | 58.0 % | 106.3, 119.6, 111.2, 115.1, 113.5, 105.8, 110.6, 107.2 |
| in_contract/explore_nr2 | 8 | 9440 | 57.6 % | 106.8, 108.6, 118.6, 105.8, 116.9, 108.9, 116.6, 111.5 |
| in_contract/fixedbo_nr2 | 8 | 9440 | 58.5 % | 106.7, 119.6, 108.9, 115.9, 116.1, 106.8, 112.5, 104.2 |
| in_contract/orch_nr2 | 8 | 9440 | 58.5 % | 105.6, 120.5, 107.7, 114.2, 115.7, 108.1, 111.5, 105.7 |
| in_contract/reactive_nr2 | 8 | 9440 | 58.8 % | 104.3, 120.5, 109.8, 117.0, 115.2, 105.5, 110.6, 104.5 |
| stress/ai_nr2 | 8 | 9440 | 59.9 % | 104.2, 117.9, 111.2, 120.3, 114.5, 105.6, 112.6, 110.7 |
| stress/explore_nr2 | 8 | 9440 | 58.7 % | 106.5, 114.6, 118.8, 106.1, 117.7, 107.3, 114.4, 109.3 |
| stress/fixedbo_nr2 | 8 | 9440 | 59.7 % | 105.4, 118.8, 112.7, 115.4, 115.4, 105.2, 112.2, 104.6 |
| stress/orch_nr2 | 8 | 9440 | 59.9 % | 106.3, 118.1, 111.6, 118.0, 112.5, 105.4, 113.0, 107.3 |
| stress/reactive_nr2 | 8 | 9440 | 60.2 % | 106.3, 118.7, 113.1, 117.1, 113.5, 105.4, 112.6, 107.3 |

## E1: 6G-style 0.125 ms slots (exploratory, seed 1)

Not run yet.

## S1: 3GPP slice management and O-RAN loop timing (all runs)

80 runs: 880 TS 28.531 operations checked against 1600 TS 28.532 notifications and the TS 28.541 managed objects left at the end. Problems found: **0**.

Control loop 100 ms (O-RAN near-RT RIC range 10 ms–1 s): yes. Slowest decision (p99 per run, max): 11.17 ms (rule ≤ 10 ms).

## S2: 4G / 5G / 6G delay targets under load

Share of all packets sent (lost packets count as late), pooled over the seeds of each run set; worst single run in brackets.

| run set | runs | 5G URLLC ≤ 1 ms (need 99.999 %) | 6G URLLC ≤ 0.5 ms (need 99.99999 %) | 5G eMBB-1 ≤ 4 ms | 4G URLLC-1 ≤ 10 ms | 4G eMBB-1 ≤ 10 ms |
|---|---|---|---|---|---|---|
| in_contract/ai_nr2 | 8 | 99.91864 % (99.63092 %) | 0.00000 % (0.00000 %) | 50.47630 % (43.68118 %) | 99.99981 % (99.99916 %) | 67.09114 % (63.53215 %) |
| in_contract/explore_nr2 | 8 | 99.93192 % (99.87803 %) | 0.00000 % (0.00000 %) | 50.52871 % (46.79178 %) | 99.99551 % (99.96442 %) | 66.85495 % (63.43244 %) |
| in_contract/fixedbo_nr2 | 8 | 99.94447 % (99.82309 %) | 0.00000 % (0.00000 %) | 50.41447 % (43.22673 %) | 99.99509 % (99.96072 %) | 66.77473 % (62.10592 %) |
| in_contract/orch_nr2 | 8 | 99.98741 % (99.96237 %) | 0.00000 % (0.00000 %) | 50.47950 % (42.97260 %) | 100.00000 % (100.00000 %) | 66.89913 % (61.89442 %) |
| in_contract/reactive_nr2 | 8 | 99.97047 % (99.90743 %) | 0.00000 % (0.00000 %) | 50.45002 % (42.97260 %) | 100.00000 % (100.00000 %) | 66.87133 % (61.89442 %) |
| stress/ai_nr2 | 8 | 99.86888 % (99.74836 %) | 0.00000 % (0.00000 %) | 49.95391 % (43.03289 %) | 99.99608 % (99.96877 %) | 67.50783 % (65.00324 %) |
| stress/explore_nr2 | 8 | 99.78252 % (99.61513 %) | 0.00000 % (0.00000 %) | 50.02884 % (46.60643 %) | 99.98456 % (99.87654 %) | 66.99731 % (65.07215 %) |
| stress/fixedbo_nr2 | 8 | 98.69173 % (92.72528 %) | 0.00000 % (0.00000 %) | 49.63062 % (42.78505 %) | 99.10413 % (93.13138 %) | 67.33601 % (64.16099 %) |
| stress/orch_nr2 | 8 | 99.82717 % (99.72743 %) | 0.00000 % (0.00000 %) | 49.91493 % (42.90817 %) | 99.99998 % (99.99981 %) | 67.50269 % (64.73851 %) |
| stress/reactive_nr2 | 8 | 99.81690 % (99.73297 %) | 0.00000 % (0.00000 %) | 50.06579 % (42.79806 %) | 99.99997 % (99.99981 %) | 67.74190 % (64.97883 %) |

5G: ITU-R M.2410 (IMT-2020) URLLC reliability 1 − 10⁻⁵ within 1 ms; eMBB user-plane latency 4 ms. 4G: IMT-Advanced user-plane latency 10 ms. 6G: PRISM's 6G design target (IMT-2030 gives ranges, not final values). The IMT latency figures are defined for unloaded test conditions; here every packet of the loaded 120 s storyline counts, which is stricter. Only the two URLLC columns have pass rules.

## Rule audit (all runs)

80 runs, 96000 control periods checked, 0 rule violations; slowest decision (p99 per run, max): 11.168271004862618 ms.

