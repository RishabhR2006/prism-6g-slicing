# Which prediction model drives the orchestrator, and why

> **Update, December 2026 (v1.1).** This document describes v1 (September 2026). v1.1 added an LSTM
> and a causal Transformer to the live contest: the Transformer now drives mMTC, the GRU eMBB and
> persistence URLLC; the LSTM won for no slice. An 8-seed paired test then found **no significant
> difference** between forecast-driven and reactive control in either scenario, so the 3-seed
> in-contract gain quoted below (1.14 % → 0.93 %) was noise. See `../../v1.1-milestones/`.

This document answers two questions a reviewer will ask when comparing the code with the project
slide deck:

1. The deck says **"LSTM/Transformer-based traffic prediction model for proactive scaling"**.
   The live orchestrator uses a **GRU** for eMBB and mMTC and **persistence** for URLLC. Why?
2. The deck says **"predictive admission control"**. What exactly is predictive?

Both answers are below, with the measured numbers that drove the decision. Nothing here is
aspirational: every figure is reproducible with `python orchestrator/train_forecasters.py`.

---

## 1. Two different prediction problems

The project contains two predictors that are often confused. They solve different problems on
different data.

| | Offline LSTM/Transformer study | Live demand forecaster |
|---|---|---|
| Question | "what will delay/throughput be 300 ms ahead?" | "how many PRBs must this slice hold in the next 300 ms?" |
| Data | `features.parquet` (4,265 rows, ns-O-RAN E2 traces, 21 features) | per-slice demand sampled every 100 ms in the closed loop |
| Models | LSTM, Transformer (`lstm_train.py`, `transformer_*.py`) | persistence, EWMA, Holt, GRU-mean, GRU-quantile (`slice_forecasters.py`) |
| Runs where | offline, PyTorch | **inside the orchestrator**, pure Python, no torch at run time |
| Reported in | `reports/PREDICTOR_RESULTS.md`, README ablation | this document, `orchestrator/models/slice_forecasters.json` |

The deck's M3 line refers to the predictor that drives scaling. That is the **live demand
forecaster**, so that is where model choice matters for the result.

**Why the live loop cannot simply call the LSTM.** The LSTM was trained on aggregated,
cross-slice, cross-cell features and predicts *delay*, not *per-slice PRB demand*. Its honest
accuracy on its own task is a delay RMSE of 85.4 ms against a 96.3 ms "assume no change" baseline
(a skill of +0.11) - see `reports/PREDICTOR_RESULTS.md`. A predictor with that much residual
error cannot set per-slice quotas every 100 ms without either starving slices or wasting the
carrier. The live loop also runs inside ns-3's control step, where a torch forward pass per slice
per 100 ms is not affordable.

## 2. How the live model was chosen

`train_forecasters.py` trains **five candidates per slice type** on disjoint seed ranges
(train 1000-1039, val 2000-2009, test 3000-3009) and selects per slice type using that slice's
**own** cost function, not a single global metric:

- **URLLC** and **mMTC** are scored with a *pinball (quantile) loss* - under-provisioning is far
  more expensive than over-provisioning for them.
- **eMBB** is scored with *RMSE* - it wants accurate sizing for throughput.

Validation scores (lower is better; `under` = fraction of windows the forecast was too low):

| Slice type | persistence | EWMA | Holt | GRU-mean | GRU-quantile | **selected** |
|---|---|---|---|---|---|---|
| URLLC (pinball tau=0.95) | **0.0620** | 0.1119 | 0.0978 | 0.1215 | 0.4609 | **persistence** |
| eMBB (RMSE, Mbps) | 10.399 | 8.730 | 10.871 | **6.466** | 7.523 | **GRU-mean** |
| mMTC (pinball tau=0.9) | 0.0886 | 0.0845 | 0.0940 | 0.0424 | **0.0229** | **GRU-quantile** |

Held-out test results for the selected models:

| Slice type | model | test score | RMSE (Mbps) | under-provisioning |
|---|---|---|---|---|
| URLLC | persistence | 0.0620 | 1.65 | **0.3 %** |
| eMBB | GRU-mean | 6.43 | 6.43 | 50.0 % |
| mMTC | GRU-quantile tau=0.9 | 0.0230 | 0.28 | 10.1 % |

**So a neural model won two of the three slice types.** For mMTC the GRU-quantile cuts
under-provisioning from 73-82 % (all classical methods) to 10.1 % - an order-of-magnitude
improvement that no non-learned method came close to. For eMBB the GRU-mean cuts RMSE from
8.7-10.9 Mbps to 6.4 Mbps.

**Why URLLC ends up on persistence.** URLLC here is periodic industrial control traffic: a
near-constant packet rate with small jitter. The best possible forecast of "the next 300 ms" is
"the same as now", and the measurement confirms it - persistence under-provisions in only 0.3 %
of windows, while both GRUs do *worse* (2.6 % and 2.1 %) because they add model noise to an
essentially noiseless signal. Selecting a heavier model here would have been a worse engineering
decision, and the test harness would have caught it:
`test_slice_priorities.py::test_trained_forecasters_make_allocation_proactive` checks that the
selected forecasters lead a reactive allocator on a demand ramp.

This is a deliberate, measured choice, not an omission. It is the same methodology the deck asks
for - "survey ML approaches for traffic prediction" (M1) - carried through to a selection rule.

### Honest gap against the deck's wording

The deck names **LSTM/Transformer** specifically. The live loop uses **GRU** (a recurrent neural
network of the same family, chosen because it trains and infers faster at equal accuracy here)
and, for URLLC only, **persistence**. If the requirement is read literally as "an LSTM or a
Transformer must be the thing that scales the slices", that is **not** what ships. If it is read
as "a learned time-series model drives proactive scaling", that is satisfied for eMBB and mMTC
and deliberately declined for URLLC on measured evidence.

The LSTM and Transformer were both built, trained and compared (README ablation: LSTM MAPE
22.88 % vs Transformer 22.62 %; LSTM RMSE 2.25 vs 2.27 Mbps; 16k vs 104k parameters), so the
deck's *deliverable* exists - it simply is not the component in the control loop.

## 3. What "predictive" means in the orchestrator

**Predictive allocation - yes.** Every control period the orchestrator provisions for the worse
of measured and forecast demand (`orchestrator.py`, `demand = max(demand, forecast)`). In the
final ns-3 campaign (19 Sep 2026, 3 seeds × 120 s) the forecast is used continuously:

- the forecast exceeded measured demand in **3,924 of 5,829** quota changes (in-contract) and
  **3,965 of 5,833** (stress);
- **1,915** quota changes (in-contract) and **1,890** (stress) were logged with the trigger
  *"forecast: demand expected to rise within 300 ms"*;
- against the same orchestrator with forecasting switched off (`orch_reactive`), SLA violations
  (mean of 3 seeds) fall from 1.14 % to 0.93 % in-contract but **rise from 1.18 % to 1.47 % under
  stress**. Once the four scheduler defects were fixed (`SCHEDULER_FIXES.md`), the reactive
  orchestrator already keeps every slice near 100 %, so forecasting adds little and is not a net
  gain under stress. (Before those fixes it appeared to be a large gain: 29.29 % → 25.71 % and
  33.77 % → 23.68 %; those runs were distorted by the defects.)

**Predictive admission control - yes (rule R6b).** Admission now applies two tests:

- **R6 (static, unchanged):** the sum of *contracted guarantees* of committed and active slices,
  plus the newcomer's guarantee, must fit within 85 % of the carrier.
- **R6b (predictive, active whenever `predictive=True`):** the same fit is re-checked with every
  **running** slice sized by `max(guarantee, forecast demand)` instead of its contract, each
  capped at that slice's `max_share` so a runaway forecast cannot block admission by itself.

A slice is admitted only if both pass, so **R6b can only tighten R6** - it never admits something
the contract check would have refused, and when every forecast sits at or below its contract it
reduces exactly to R6. Before any control period has run there is no forecast, so the first
admissions behave identically to before. The decision, both PRB figures and which test bound it
are logged on the `allocateNsi` event (`static_ok`, `predictive_ok`,
`committed_guaranteed_prb`, `projected_forecast_prb`).

Four tests in `test_slice_priorities.py` cover it, including the one that matters:
`test_predictive_admission_rejects_what_static_admission_would_accept` drives URLLC-1 and MIoT-1
into a forecast surge and shows eMBB-2 being **accepted by R6 and rejected by R6b**, so the new
rule demonstrably changes outcomes rather than being decorative.

### Effect on the validated ns-3 results: none

The 120 s scenario has exactly one admission that could have flipped - eMBB-2 at t = 30 s
(URLLC-2 at t = 50 s is already refused by the static check, and R6b can only tighten). Replaying
the recorded per-window demand through the trained forecasters gives, on the ns-3 carrier
(12 symbols/slot, limit 10.20):

| Slice | guarantee (PRB) | forecast (PRB) | binding |
|---|---|---|---|
| URLLC-1 | 3.270 | 0.187 | guarantee |
| eMBB-1 | 2.803 | 2.366 | guarantee |
| MIoT-1 | 0.818 | 0.027 | guarantee |

Every forecast sits below its contracted guarantee, so projected occupancy equals committed
guarantees (6.89 PRB) and eMBB-2 is admitted exactly as before: 6.89 + 2.18 = 9.07 vs a limit of
10.20. The same holds in the stress scenario. **The stored ns-3 results and the 19/20 checklist
therefore remain valid for the current code.** (This is a reconstruction from `windows.jsonl`
rather than a bit-exact replay of the live KPI stream, but the margin is 1.13 PRB and the closest
slice, eMBB-1, is 0.44 PRB clear.)

## 4. Summary

| Deck wording | Status |
|---|---|
| Survey ML approaches for traffic prediction (M1) | Done - 5 candidates per slice type, plus the LSTM/Transformer ablation; this document is the write-up |
| LSTM/Transformer traffic prediction model (M3) | Built and benchmarked, but the live loop uses GRU (eMBB, mMTC) and persistence (URLLC), on measured evidence. *(v1.1: the Transformer now drives mMTC; it changes nothing there because mMTC stays at its access floor.)* |
| Predictive resource allocation / proactive scaling (M3, Expectations) | Done and measured - the forecast triggers 1,915 (in-contract) and 1,890 (stress) quota increases; against the reactive variant it lowers violations in-contract (1.14 % -> 0.93 %) but not under stress (1.18 % -> 1.47 %) - see section 3. *(v1.1, 8 seeds: neither difference is significant.)* |
| Predictive **admission control** (M3) | Done - rule R6b re-checks the fit against the forecast demand of running slices; proven to change outcomes by test, and shown not to alter the validated 120 s run. *(v1.1: it never decided differently from R6 in any of the 32 runs.)* |
