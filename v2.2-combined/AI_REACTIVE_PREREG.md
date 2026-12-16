# PRISM v2.2: the AI against the reactive orchestrator (milestone 8), pre-registered

Written on 16 December 2026, after the `ai_eval` results and before any `reactive_nr2` run. This
file goes to GitHub before the first run, so its date shows that the rules came first. Nothing
below may be changed after that; any later change is listed at the end with its reason.

## Why this test

Milestone 8 asks whether SLA violations are lower than with the **reactive** orchestrator (the
rules without forecasting). `ai_eval` compared the AI with the full rule-based orchestrator
(`orch_nr2`, with forecasting), so milestone 8 is only "partly" answered. This test makes the
comparison the milestone names, with the same rules as `ai_eval`.

## What is already known (stated openly)

- The AI runs used here are the `ai_nr2` runs of `ai_eval` (seeds 21–28). Their results are known
  (`AI_RESULTS.md`), and so are those of `orch_nr2` on the same seeds.
- In v1.1 (8 seeds) the forecasting orchestrator and the reactive one did not differ
  significantly, so this test may well give the same answer as A1.
- The AI is not changed, retrained or re-run. Only the 16 reactive runs are new. Their results
  are unknown when this file is written, and the pass rules below cannot be fitted to them.

## Design

| | |
|---|---|
| New runs | `reactive_nr2`: policy `orch_reactive` (the rules without forecasting); everything else exactly as `orch_nr2`: single cell, full 120 s storyline, no actuation lag, scenario lifecycle, numerology 2, 384 kB RLC buffer |
| Seeds | 21–28, both scenarios (`in_contract`, `stress`): 16 runs |
| AI arm | the existing `ai_nr2` runs of `ai_eval`, same seeds, paired by seed |
| Command | `bash run.sh ai_reactive`, then `bash collect.sh` (writes `AI_REACTIVE_RESULTS.md`) |
| Report | `orchestrator/ai_reactive_report.py` (written and tested before the runs) |
| Time | about 11 hours with 8 simulations at once (2 rounds of about 5.3 hours) |

A reactive run that ends with an error is run again with the same seed (the simulator is
deterministic for a seed); the report says so. No run is dropped.

## Tests and pass rules

Decision rule, the same as v1.1 and `ai_eval`: in each scenario the AI "improves" only if the 95 %
Student-t interval of the paired difference (AI minus reactive) over the 8 seeds lies entirely
below zero. Fewer than 8 paired seeds = incomplete, not judged.

| Test | Metric | Met if |
|---|---|---|
| R1 (primary) | SLA violation rate (`compare_seeds.violation_rate`, the v1.1 metric) | the AI improves in both scenarios; "partly met" if in one |
| R2 | in-contract URLLC window miss rate (as A2) | the AI improves in both scenarios; "partly met" if in one |
| R3 | eMBB served throughput, relative change AI vs reactive | the lower end of the 95 % interval is at least −2 % in both scenarios |

**Milestone 8 ("SLA violations lower than reactive"):** met if R1 is met and R3 is met; partly met
if R1 is partly met and R3 is met; otherwise not met. R2 is reported, not part of the verdict.

## What this test does not change

- The `ai_eval` results and their conclusion stand as they are (`AI_RESULTS.md`): A3 and A5 not
  met, so no claim that the AI improves on the rules.
- The AI runs failed the speed rule A5 (decision p99 above 10 ms in 5 of 16 runs). They are the
  same runs here, so that result applies unchanged; this test does not judge speed again.

## Known limits

- The AI arm is reused, not run fresh. A fully fresh replication would need 32 runs on new seeds.
- One cell only, as in `ai_eval`.

## Changes after the start

None yet.
