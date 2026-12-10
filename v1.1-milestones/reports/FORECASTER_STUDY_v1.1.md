# v1.1 forecaster study: LSTM and Transformer on the live prediction task

*Worklet milestone M3: "Develop LSTM/Transformer-based traffic prediction model for proactive
scaling." Reproduce with `python orchestrator/train_forecasters.py` (PyTorch, about 48 min on
this laptop). Output: `orchestrator/models/slice_forecasters.json` and `train_forecasters.log`.*

## Why this was redone

v1's LSTM and Transformer (`ml_study/`) predicted **network delay** from logged traces. That is a
different task from the one the orchestrator needs solved, and on it they barely beat "assume
nothing changes" (`PREDICTOR_RESULTS.md`). The live controller's question is: **what is this
slice's peak demand over the next 300 ms?** In v1 that question was put to persistence, EWMA,
Holt and a GRU. LSTM and Transformer were never tried on it.

v1.1 adds both to the same contest. The data, splits, targets and selection rule are unchanged:

- **Data:** per-slice demand every 100 ms from the scenario traffic generator. Train seeds
  1000–1039, validation 2000–2009, test 3000–3009. In-contract and stress traffic.
- **Target:** peak demand over the next 3 control periods (300 ms).
- **Selection (decided in v1, not changed):** lowest validation score using each slice type's own
  metric. URLLC uses pinball loss τ = 0.95 (under-provisioning is costly), mMTC pinball τ = 0.90,
  eMBB RMSE.
- **Each neural model is trained twice:** for the mean (MSE) and for a quantile (pinball; τ =
  0.95 for URLLC, 0.75 for eMBB, 0.90 for mMTC).

| Model | Architecture | Parameters | Runs in the loop as |
|---|---|---|---|
| GRU (v1) | 1 layer, 16 hidden, linear head | 929 | pure Python |
| **LSTM** (new) | 1 layer, 16 hidden, linear head; same training as the GRU | 1,233 | pure Python |
| **Transformer** (new) | 1 causal encoder layer, pre-LayerNorm, d = 16, 2 heads, FF 32; attention over the last 30 periods (3 s) with an ALiBi recency bias; inputs: log-demand and its change | 2,323 | pure Python with a key/value cache: **0.28 ms per step** |

The pure-Python versions match PyTorch to a relative error of at most **8.7 × 10⁻⁷** on held-out
traffic (parity check in `train_forecasters.py`).

## Results (validation score, lower is better; test in brackets)

| Candidate | URLLC (pinball 0.95) | eMBB (RMSE, Mbps) | mMTC (pinball 0.90) |
|---|---|---|---|
| persistence | **0.0620** (0.0620) ✔ | 10.40 (10.41) | 0.0886 (0.0884) |
| EWMA | 0.1119 | 8.73 | 0.0845 |
| Holt | 0.0978 | 10.87 | 0.0940 |
| GRU, mean | 0.1215 | **6.466** (6.432) ✔ | 0.0424 |
| GRU, quantile | 0.4609 | 7.568 | 0.0229 (0.0230) |
| LSTM, mean | 0.3148 | 6.749 (6.738) | 0.0454 |
| LSTM, quantile | 0.4611 | 8.742 | 0.0267 |
| Transformer, mean | 0.1057 | 6.699 (6.672) | 0.0369 |
| Transformer, quantile | 0.0649 (0.0649) | 8.187 | **0.0203** (0.0204) ✔ |

✔ = selected.

- **mMTC: the Transformer wins.** Its pinball loss is 11 % lower than the GRU's (0.0203 vs
  0.0229 on validation, 0.0204 vs 0.0230 on test), and under-provisioning on test falls from
  10.1 % to 9.7 %. **v1.1's live orchestrator therefore uses a Transformer for mMTC.** (See
  below: it has no effect on these ns-3 scenarios.)
- **eMBB: the GRU still wins.** The Transformer is second (+3.6 % RMSE) and the LSTM third (+4.4 %).
  The eMBB model is unchanged from v1. Retraining reproduced v1's selection and scores exactly,
  with weights within 3.2 × 10⁻⁶ (PyTorch version noise), so v1's exact weights are kept.
- **URLLC: persistence still wins**, with the Transformer a close second (0.0649 vs 0.0620).
  URLLC traffic is near-constant, so "same as now" is hard to beat.
- **The LSTM wins nowhere.** It is always slightly behind the GRU, which has the same size and
  training. That matches the usual finding that a GRU and an LSTM are close on short univariate
  series.

**Limits of this comparison.**
- **The Transformer may be under-trained.** It stopped at its 150-epoch cap for eMBB and mMTC,
  not by early stopping. The GRU and LSTM had a 250-epoch cap.
- **URLLC validation and test scores are identical** for every candidate, in v1 as well. The
  scenario's URLLC traffic is the same for every seed, so the URLLC ranking rests on one traffic
  pattern.

## What changes in the controller, and what it does in the simulator

Only the mMTC forecaster differs from v1. Everything else is byte-identical: rules, profiles,
URLLC and eMBB models, the ns-3 build `7b90956e22c6931d`. In every v1.1 run the orchestrator log
records `MIoT: transformer`, and it is called every 100 ms control period.

**It has no measurable effect on the network.** The v1.1 `orch` runs for seeds 1–3 produced
**byte-identical** per-window results to v1's, in both scenarios, with the same sequence of quota
changes. The reason is in the logs of all 38 distinct orchestrator runs (12 from v1 and 26 new
in v1.1; predictive and reactive):
- **Quota:** the mMTC slice gets exactly one quota change per run, from 0 to its minimum share,
  and then stays there. Its demand is so far below that floor that no forecast, good or bad, can
  change its allocation.
- **Admission:** decisions were identical too. In every run, URLLC-2 is rejected by the static
  check (R6), and the forecast-based check (R6b) never changed a decision.

So the better mMTC forecast is real on the forecasting task, but these scenarios cannot turn it
into a better network. It would only matter in a scenario where mMTC demand reaches its floor.

**Decision time over full 120 s runs**, with up to 10 simulations in parallel on this laptop:

| | v1.1 `orch` (16 runs) | v1 `orch` (6 runs) |
|---|---|---|
| Mean | 1.65 ms | 0.87 ms |
| Worst p99 | 5.86 ms | 1.98 ms |
| Worst single decision | 25.0 ms | 13.1 ms |

The cost of the Transformer, plus CPU sharing, roughly doubles the time. It still passes the
checklist limit (p99 < 100 ms, max < 1 s) by a wide margin. A single 3 s run with no other load
measured 0.47 ms mean and p99 0.65 ms. The rule audit found 0 violations in every v1 and v1.1
orchestrator run (1,200 control periods each).

The SLA comparison of the forecast-driven orchestrator (`orch`) against the reactive one ran
over **8 seeds** in both scenarios (`V1.1_RESULTS.md`). It found **no significant difference**:
in_contract +0.10 pp [−0.20, +0.39], stress +0.12 pp [−0.13, +0.37]. Given the above, this
measures the forecasting approach as a whole, mainly the eMBB GRU, not the mMTC Transformer.
