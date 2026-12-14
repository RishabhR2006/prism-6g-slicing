# v2.1 milestone results

Decision rules: `MILESTONES_V2.1_PREREG.md`, fixed before the runs. SLA violation rate = share of active slice-windows after the 1 s warm-up that missed throughput, latency or reliability (lower is better). Single-cell ns-3 layout, scenario compressed 4× (31 s runs).

## H1: forecast vs reactive under a 300 ms actuation lag (M3, proactive scaling)

| Comparison | seeds | A mean | B mean | A − B | 95 % interval | Wilcoxon p | A better / worse | verdict |
|---|---|---|---|---|---|---|---|---|
| lag 300 ms: orch (A) vs orch_reactive (B) | 8 | 1.67 % | 1.69 % | -0.01 pp | [-0.22, +0.20] | 0.625 | 2 / 4 | **no significant difference** |
| control, no lag: orch (A) vs orch_reactive (B) | 8 | 1.78 % | 1.93 % | -0.14 pp | [-0.99, +0.70] | 0.406 | 5 / 2 | **no significant difference** |

**H1 not met.**

## H2: predictive admission (R6b) inside the flash crowd

| seed | orch decision | static / forecast fit | guarantees / forecast + request vs limit (ns-3 cell PRB) | orch_reactive decision | running-slice violations 12.5–20 s: orch / reactive |
|---|---|---|---|---|---|
| 1 | REJECTED | True / False | 6.89 / 10.23 + 2.18 vs 10.20 | ACCEPTED | 0.89 % / 0.44 % |
| 2 | REJECTED | True / False | 6.89 / 9.94 + 2.18 vs 10.20 | ACCEPTED | 0.00 % / 0.44 % |
| 3 | REJECTED | True / False | 6.89 / 10.40 + 2.18 vs 10.20 | ACCEPTED | 2.22 % / 1.78 % |
| 4 | REJECTED | True / False | 6.89 / 10.20 + 2.18 vs 10.20 | ACCEPTED | 0.44 % / 0.44 % |

R6b decided the request in 4 of 4 seeds. **H2 met.**

## H3: autonomous teardown

| policy | seed | eMBB-2 deactivated (s) | deallocated (s) | other slices torn down | deletion notifications | ok |
|---|---|---|---|---|---|---|
| orch_reactive | 1 | [28.2] | [30.2] | – | 2 | yes |
| orch_reactive | 2 | [28.2] | [30.2] | – | 2 | yes |
| orch_reactive | 3 | [28.2] | [30.2] | – | 2 | yes |
| orch_reactive | 4 | [28.2] | [30.2] | – | 2 | yes |
| orch_reactive | 5 | [28.2] | [30.2] | – | 2 | yes |
| orch_reactive | 6 | [28.2] | [30.2] | – | 2 | yes |
| orch_reactive | 7 | [28.2] | [30.2] | – | 2 | yes |
| orch_reactive | 8 | [28.2] | [30.2] | – | 2 | yes |
| orch | 1 | [28.2] | [30.2] | – | 2 | yes |
| orch | 2 | [28.2] | [30.2] | – | 2 | yes |
| orch | 3 | [28.2] | [30.2] | – | 2 | yes |
| orch | 4 | [28.2] | [30.2] | – | 2 | yes |
| orch | 5 | [28.2] | [30.2] | – | 2 | yes |
| orch | 6 | [28.2] | [30.2] | – | 2 | yes |
| orch | 7 | [28.2] | [30.2] | – | 2 | yes |
| orch | 8 | [28.2] | [30.2] | – | 2 | yes |

Tenant C's traffic stops at 25.0 s; the threshold is 3 s idle, then 2 s to deallocation. **H3 met.**

## H4: anomaly alarms acting on margin and admission

Runs where an alarm raised a margin: 8 of 8 (orch_reactive); runs where a surge switched on the admission guard R6c: 8 of 8. **Detection wired to action: met.**

| Comparison | seeds | A mean | B mean | A − B | 95 % interval | Wilcoxon p | A better / worse | verdict |
|---|---|---|---|---|---|---|---|---|
| orch_reactive + closed loop (A) vs orch_reactive (B), 300 ms lag | 8 | 1.66 % | 1.69 % | -0.03 pp | [-0.17, +0.11] | 0.383 | 5 / 3 | **no significant difference** |
| orch + closed loop (A) vs orch (B), 300 ms lag | 8 | 1.53 % | 1.67 % | -0.15 pp | [-0.23, -0.06] | 0.008 | 8 / 0 | **improves** |

**Benefit (reactive) not met.**

## H5: eMBB-1 jitter at frame level (target 5 ms)

| runs | policy | windows | frame jitter ≤ 5 ms | packet jitter ≤ 5 ms (v2 metric) | frame delay p99 per run (ms) |
|---|---|---|---|---|---|
| flash | orch | 1160 | 61.0 % | 56.6 % | 66.7, 37.7, 87.6, 53.1 |
| flash | orch_reactive | 1160 | 58.4 % | 53.4 % | 1004.3, 978.7, 896.1, 979.7 |
| nolag | orch | 2320 | 57.8 % | 52.3 % | 1008.1, 927.3, 836.1, 551.6, 1002.4, 1016.7, 1002.6, 830.5 |
| nolag | orch_reactive | 2320 | 57.3 % | 52.2 % | 1006.1, 927.3, 893.1, 714.2, 1002.4, 1016.7, 1002.6, 928.1 |
| lag | orch | 2320 | 57.8 % | 52.8 % | 992.7, 927.3, 997.3, 709.5, 1002.4, 1016.7, 1002.6, 827.2 |
| lag | orch_reactive | 2320 | 57.5 % | 52.4 % | 1008.4, 927.3, 936.1, 774.9, 1002.4, 1016.7, 1002.6, 863.9 |
| autonomy | orch | 2320 | 58.0 % | 52.8 % | 992.7, 927.3, 997.3, 638.6, 1002.4, 1016.7, 1002.6, 827.2 |
| autonomy | orch_reactive | 2320 | 57.5 % | 52.4 % | 1008.4, 927.3, 936.1, 774.9, 1002.4, 1016.7, 1002.6, 863.9 |

**H5 not met** (rule: ≥ 95 % of eMBB-1 windows within 5 ms in the in_contract runs, orch).
