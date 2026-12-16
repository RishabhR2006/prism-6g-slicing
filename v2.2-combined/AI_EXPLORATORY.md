# PRISM v2.2 AI - exploratory analysis (NOT pre-registered)

The results of the AI evaluation are the pre-registered tests in `AI_RESULTS.md` (rules in `AI_PREREG.md`). This file was written after those results were known. It looks for reasons and makes no claim; anything it suggests needs a new, separately pre-registered test.

Runs: the 48 evaluation runs (seeds 21-28, both scenarios; AI = `ai_nr2`, rules = `orch_nr2`, rules with the URLLC back-off fixed at the best value from the training data = `fixedbo_nr2`).

## E1 Is a fixed, more cautious URLLC setting enough?

Same paired 95 % interval as the tests (negative = the first configuration has fewer misses).

| metric | comparison | scenario | mean first | mean second | mean diff | 95 % interval | better/worse |
|---|---|---|---|---|---|---|---|
| SLA violation rate (A1 metric) | rules, fixed back-off vs rules | in_contract | 0.958 | 1.061 | -0.103 | [-0.353, +0.147] | 6/2 |
| SLA violation rate (A1 metric) | rules, fixed back-off vs rules | stress | 1.536 | 1.728 | -0.192 | [-0.431, +0.048] | 6/2 |
| SLA violation rate (A1 metric) | AI vs rules, fixed back-off | in_contract | 1.070 | 0.958 | +0.112 | [-0.310, +0.534] | 2/6 |
| SLA violation rate (A1 metric) | AI vs rules, fixed back-off | stress | 1.489 | 1.536 | -0.047 | [-0.239, +0.145] | 5/2 |
| in-contract URLLC miss rate (A2 metric) | rules, fixed back-off vs rules | in_contract | 3.199 | 3.475 | -0.275 | [-0.985, +0.434] | 5/2 |
| in-contract URLLC miss rate (A2 metric) | rules, fixed back-off vs rules | stress | 3.028 | 4.192 | -1.164 | [-1.672, -0.656] | 8/0 |
| in-contract URLLC miss rate (A2 metric) | AI vs rules, fixed back-off | in_contract | 3.432 | 3.199 | +0.233 | [-0.712, +1.178] | 3/5 |
| in-contract URLLC miss rate (A2 metric) | AI vs rules, fixed back-off | stress | 3.373 | 3.028 | +0.345 | [-0.244, +0.934] | 3/5 |

## E2 Where the misses are

Violating slice-windows summed over the 8 seeds; in brackets the windows that missed throughput / latency / reliability (a window can miss more than one).

| scenario | slice | AI | rules | rules, fixed back-off |
|---|---|---|---|---|
| in_contract | all slices | 363 | 360 | 325 |
| in_contract | URLLC-1 | 354 (58 / 324 / 5) | 328 (1 / 328 / 0) | 321 (36 / 302 / 2) |
| in_contract | eMBB-1 | 6 (5 / 1 / 0) | 11 (10 / 1 / 0) | 2 (1 / 1 / 0) |
| in_contract | MIoT-1 | 0 (0 / 0 / 0) | 18 (16 / 0 / 2) | 0 (0 / 0 / 0) |
| in_contract | eMBB-2 | 3 (1 / 2 / 1) | 3 (2 / 2 / 0) | 2 (1 / 2 / 0) |
| in_contract | URLLC-1 misses in contract | 354 | 328 | 321 |
| in_contract | URLLC-1 misses over contract | 0 | 0 | 0 |
| stress | all slices | 505 | 586 | 521 |
| stress | URLLC-1 | 493 (29 / 473 / 2) | 559 (20 / 549 / 1) | 495 (91 / 441 / 30) |
| stress | eMBB-1 | 6 (4 / 2 / 0) | 3 (3 / 1 / 0) | 4 (2 / 2 / 0) |
| stress | MIoT-1 | 4 (0 / 4 / 0) | 20 (16 / 2 / 2) | 18 (16 / 0 / 2) |
| stress | eMBB-2 | 2 (0 / 0 / 2) | 4 (0 / 0 / 4) | 4 (0 / 0 / 4) |
| stress | URLLC-1 misses in contract | 333 | 399 | 335 |
| stress | URLLC-1 misses over contract | 160 | 160 | 160 |

## E3 URLLC throughput misses by the URLLC MCS back-off in force

A URLLC window misses throughput when data is still waiting at its end and less than 95 % of the guaranteed rate was served (`slice-registry.cc`).

| scenario | configuration | back-off | windows | throughput misses | share |
|---|---|---|---|---|---|
| in_contract | AI | 2 | 1106 | 51 | 4.61 % |
| in_contract | AI | 6 | 2516 | 2 | 0.08 % |
| in_contract | AI | 8 | 1431 | 0 | 0.00 % |
| in_contract | AI | 10 | 4387 | 5 | 0.11 % |
| in_contract | rules | 4 | 9440 | 1 | 0.01 % |
| in_contract | rules, fixed back-off | 10 | 9440 | 36 | 0.38 % |
| stress | AI | 2 | 1180 | 25 | 2.12 % |
| stress | AI | 6 | 2424 | 0 | 0.00 % |
| stress | AI | 8 | 1399 | 2 | 0.14 % |
| stress | AI | 10 | 4437 | 2 | 0.05 % |
| stress | rules | 4 | 9440 | 20 | 0.21 % |
| stress | rules, fixed back-off | 10 | 9440 | 91 | 0.96 % |

## E4 URLLC packets delivered within 1 ms, per run

Share of all URLLC packets sent (lost packets count as late), seeds 21-28 in order.

| scenario | configuration | per run (%) | worst run |
|---|---|---|---|
| in_contract | AI | 99.994, 99.998, 99.830, 99.940, 99.631, 99.968, 99.995, 99.994 | 99.631 % |
| in_contract | rules | 99.994, 99.967, 99.962, 99.996, 99.996, 99.993, 99.996, 99.995 | 99.962 % |
| in_contract | rules, fixed back-off | 99.865, 99.998, 99.958, 99.999, 99.945, 99.823, 99.997, 99.971 | 99.823 % |
| stress | AI | 99.912, 99.811, 99.917, 99.882, 99.894, 99.748, 99.922, 99.866 | 99.748 % |
| stress | rules | 99.917, 99.784, 99.889, 99.828, 99.879, 99.728, 99.865, 99.727 | 99.727 % |
| stress | rules, fixed back-off | 99.298, 99.327, 99.729, 99.560, 99.773, 92.725, 99.695, 99.427 | 92.725 % |

## E5 Decision time per control period (ms; range over the runs)

The A5 rule is on the whole period's p99. In the AI runs the whole period includes the rules and the bridge as well as the AI.

| scenario | configuration | mean, whole period | p99, whole period | mean, AI part | p99, AI part |
|---|---|---|---|---|---|
| in_contract | AI | 4.35-4.70 | 7.51-11.17 | 3.39-3.63 | 6.05-8.37 |
| in_contract | rules | 0.98-1.13 | 1.27-2.72 | - | - |
| in_contract | rules, fixed back-off | 1.00-1.07 | 1.83-3.16 | - | - |
| stress | AI | 4.31-4.73 | 7.17-10.21 | 3.35-3.66 | 5.83-8.03 |
| stress | rules | 0.98-1.09 | 1.45-3.04 | - | - |
| stress | rules, fixed back-off | 0.96-1.08 | 2.17-3.24 | - | - |
