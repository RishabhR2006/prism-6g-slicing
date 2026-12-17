# PRISM v2.2 - the AI vs the reactive orchestrator (milestone 8)

Rules: `AI_REACTIVE_PREREG.md`, fixed and uploaded before any `reactive_nr2` run. AI = `ai_nr2` (the ai_eval runs, reused); reactive = `reactive_nr2` (the rules without forecasting, otherwise identical to `orch_nr2`). Seeds 21-28, paired by seed.

## R1 SLA violation rate (%), AI vs reactive

| scenario | seeds | mean AI | mean reactive | mean diff | 95 % interval | better/worse | verdict |
|---|---|---|---|---|---|---|---|
| in_contract | 8 | 1.070 | 1.132 | -0.062 | [-0.359, 0.235] | 5/3 | no significant difference |
| stress | 8 | 1.489 | 1.695 | -0.206 | [-0.448, 0.036] | 7/1 | no significant difference |

**R1: not met**

## R2 in-contract URLLC miss rate (%), AI vs reactive

| scenario | seeds | mean AI | mean reactive | mean diff | 95 % interval | better/worse | verdict |
|---|---|---|---|---|---|---|---|
| in_contract | 8 | 3.432 | 3.739 | -0.307 | [-1.111, 0.496] | 4/4 | no significant difference |
| stress | 8 | 3.373 | 3.998 | -0.625 | [-1.233, -0.017] | 7/1 | improves |

**R2: partly met**

## R3 eMBB served throughput, relative change AI vs reactive (%)

- in_contract: mean 0.07 %, 95 % interval [-0.16, 0.30] (8 seeds)
- stress: mean 0.01 %, 95 % interval [-0.12, 0.13] (8 seeds)

**R3: met** (lower end of the 95 % interval of the relative change >= -2 %)

## Milestone 8: SLA violations lower than reactive

**not met** (met = R1 met in both scenarios and R3 met; partly met = R1 in one scenario and R3 met).

The AI runs are the ai_eval runs, so the safety result A5 in `AI_RESULTS.md` (decision p99 above 10 ms in 5 of 16 runs) applies to them unchanged; this test does not judge it again.
