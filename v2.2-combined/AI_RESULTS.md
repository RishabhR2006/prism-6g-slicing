# PRISM v2.2 AI - results of the pre-registered tests

Tests and rules: `v2.2-combined/AI_PREREG.md` (fixed before any AI run).

**A0 model gate:** met (held-out URLLC AUC 0.737)

## A1 SLA violation rate (%), AI vs rules

| scenario | seeds | mean AI | mean other | mean diff | 95 % interval | better/worse | verdict |
|---|---|---|---|---|---|---|---|
| in_contract | 8 | 1.070 | 1.061 | 0.009 | [-0.274, 0.292] | 3/5 | no significant difference |
| stress | 8 | 1.489 | 1.728 | -0.239 | [-0.365, -0.113] | 7/1 | improves |

**A1: partly met**

## A2 in-contract URLLC miss rate (%), AI vs rules

| scenario | seeds | mean AI | mean other | mean diff | 95 % interval | better/worse | verdict |
|---|---|---|---|---|---|---|---|
| in_contract | 8 | 3.432 | 3.475 | -0.042 | [-0.641, 0.556] | 5/3 | no significant difference |
| stress | 8 | 3.373 | 4.192 | -0.819 | [-1.270, -0.368] | 7/1 | improves |

**A2: partly met**

## A3 SLA violation rate (%), AI vs best fixed back-off

| scenario | seeds | mean AI | mean other | mean diff | 95 % interval | better/worse | verdict |
|---|---|---|---|---|---|---|---|
| in_contract | 8 | 1.070 | 0.958 | 0.112 | [-0.310, 0.534] | 2/6 | no significant difference |
| stress | 8 | 1.489 | 1.536 | -0.047 | [-0.239, 0.145] | 5/2 | no significant difference |

**A3: not met**

## A4 eMBB served throughput, relative change AI vs rules (%)

- in_contract: mean 0.07 %, 95 % interval [-0.16, 0.29] (8 seeds)
- stress: mean 0.02 %, 95 % interval [-0.11, 0.14] (8 seeds)

**A4: met** (lower end of the 95 % interval of the relative change >= -2 %)

## A5 safety

16 AI runs, 5 failing the rule (every run: 0 rule violations, 0 AI faults, decision time p99 <= 10 ms)

| run | rule violations | AI faults | decision p99 (ms) | ok |
|---|---|---|---|---|
| in_contract/seed21 | 0 | 0 | 10.29 | NO |
| in_contract/seed22 | 0 | 0 | 10.01 | NO |
| in_contract/seed23 | 0 | 0 | 11.17 | NO |
| in_contract/seed24 | 0 | 0 | 10.18 | NO |
| in_contract/seed25 | 0 | 0 | 8.27 | yes |
| in_contract/seed26 | 0 | 0 | 8.67 | yes |
| in_contract/seed27 | 0 | 0 | 7.51 | yes |
| in_contract/seed28 | 0 | 0 | 8.09 | yes |
| stress/seed21 | 0 | 0 | 9.14 | yes |
| stress/seed22 | 0 | 0 | 8.90 | yes |
| stress/seed23 | 0 | 0 | 9.77 | yes |
| stress/seed24 | 0 | 0 | 10.21 | NO |
| stress/seed25 | 0 | 0 | 7.37 | yes |
| stress/seed26 | 0 | 0 | 8.59 | yes |
| stress/seed27 | 0 | 0 | 8.03 | yes |
| stress/seed28 | 0 | 0 | 7.17 | yes |

**A5: not met**

## Conclusion

No claim that the AI improves on the rules (A1, A4 and A5 are all needed).
