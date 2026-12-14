# v1.1: worklet milestone push (Dec 2026)

v1.1 is the single-cell v1 (`../v1-single-cell/`) plus the work needed to close the worklet
milestones that v1 had only partly met. It uses the same ns-3 build, scenarios and rules as v1.
Only the forecasters and the statistics are new.

| Milestone item | What v1.1 adds | Result |
|---|---|---|
| M1: survey ML for admission control | `reports/ADMISSION_CONTROL_SURVEY.md`: static, forecast-based, DeepCog, overbooking, MDP and RL admission, and where PRISM's R6/R6b sit (9 references) | ✅ |
| M3: LSTM/Transformer traffic prediction | LSTM and a small causal Transformer join the forecaster contest on the live task (peak demand over the next 300 ms). Both run in pure Python inside the 100 ms loop. The Transformer wins mMTC and is used live. `reports/FORECASTER_STUDY_v1.1.md` | ✅ *(no effect on the network in these scenarios: mMTC stays at its minimum share)* |
| M3: SLA violations vs reactive | 8 seeds instead of 3, paired 95 % interval and exact Wilcoxon test, with the pass rule fixed before the results were opened. `reports/V1.1_RESULTS.md` | ⚠️ **no significant difference** |

## Main result (32 ns-3 runs of 120 s)

| Scenario | Forecast-driven `orch` | Reactive `orch_reactive` | Difference, 95 % interval | Wilcoxon p |
|---|---|---|---|---|
| Normal traffic | 1.16 % | 1.06 % | +0.10 pp [−0.20, +0.39] | 0.58 |
| Stress | 1.47 % | 1.34 % | +0.12 pp [−0.13, +0.37] | 0.37 |

Share of 100 ms slice-windows that missed the contract; lower is better.

**Forecasting does not reduce SLA violations here.** The reasons, from the orchestrator logs:
- 94–99 % of violations are URLLC radio misses.
- URLLC's best forecaster is "same as now", so the forecast never changes a URLLC quota.
- Forecasting acts on eMBB, which already meets its contract in about 100 % of windows.
- Predictive admission (R6b) never decided differently from the static rule R6: the only refusal
  in all 32 runs was URLLC-2, refused by R6.

v1's earlier in-contract advantage (0.93 % vs 1.14 % on 3 seeds) disappears with 8 seeds.

Unchanged and still true:
- the orchestrator beats every rule-based baseline by a wide margin (static split 6.8–13.4 %,
  priority 9.9–11.5 %, no slicing 25.8–27.2 %);
- 0 rule violations in 38,400 control periods;
- v1.1 reproduces v1's runs byte for byte.

**Worklet milestones (12 items): v1 had 9 ✅ and 3 ⚠️; v1.1 has 11 ✅ and 1 ⚠️.** The ⚠️ is the
SLA gain over the reactive baseline, tested on 8 seeds and negative. Two of the ✅ items, the
LSTM/Transformer forecasters and predictive admission, are built and measured but change nothing in
these scenarios. The full table is in `reports/V1.1_RESULTS.md` §6. The paper that reports all of
this is in [`../paper/`](../paper/).

## Layout

```
orchestrator/   v1 orchestrator + LstmForecaster / TransformerForecaster (slice_forecasters.py),
                train_forecasters.py (PyTorch training + parity check), compare_seeds.py (statistics),
                models/slice_forecasters.json (v1.1) and slice_forecasters_v1.json (v1, for comparison)
reports/        V1.1_RESULTS.md, V1.1_SEED_STATS.md/.json, FORECASTER_STUDY_v1.1.md, ADMISSION_CONTROL_SURVEY.md
runs/           all 32 runs (windows.jsonl, totals.json, meta.json, orchestrator.json per run),
                ns3_evaluation.json + figures from ns3_report.py, campaign.txt, runs.log
campaign/       launch, progress, copy and audit scripts (WSL paths of the development laptop)
train_forecasters.log   output of the forecaster training
```

## Reproducing

- Statistics: `python -X utf8 orchestrator/compare_seeds.py runs`
- Per-slice report and figures: `cd orchestrator && python ns3_report.py ../runs`
- Forecaster training (PyTorch, about 48 min on a laptop CPU): `python orchestrator/train_forecasters.py`
- Tests: `cd orchestrator && python -m unittest test_slice_priorities && python test_mutation_check.py`
- Campaign (WSL/Linux with the v1 ns-3 build): `bash campaign/run_campaign_v11.sh "orch orch_reactive" "1 2 3 4 5 6 7 8" 10`.
  Seeds 1–3 of `orch_reactive` were reused from v1 (`campaign/check_reactive_identical.sh` and
  `campaign/seed_reuse.sh` show why that is valid).
