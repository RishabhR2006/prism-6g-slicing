# Results on the real data (features.parquet, 4,265 rows, seeds 42 / 999 / 777)

## Summary

The latency bug is real, confirmed and fixed. Two further fixes were needed along the way. With all of them, the predictor now forecasts delay and looks ahead instead of backwards. The deeper goal of warning before latency limits are broken cannot be demonstrated with this dataset, because the data cleaning removed the latency spikes the system is meant to warn about.

## 1. The bug is confirmed on real data

Running the original `lstm_best.pt` with the original code reproduces the README numbers exactly: RMSE 1.68 / 60.56 / 2.83 and MAPE 9.06%. Those numbers come from throughput columns. The model's "delay" output has a correlation of **−0.02** with actual delay, meaning it knew nothing about latency.

## 2. What the fixes achieved

| | Original | Column fix only | Column fix + gap-free windows (final) |
|---|---|---|---|
| Actually predicts delay? | No | Yes | Yes |
| Delay error (RMSE) | not measured | 95.9 ms | **85.4 ms** |
| Better than "delay won't change" | — | 12% | 11% |
| Looks ahead, not back (lag check) | — | FAIL (lag 3) | **PASS (lag 0)** |
| Overall MAPE | 9.06% (wrong columns) | 21.4% | 20.9% |

**Extra fix: gap-free windows.** The data cleaning deleted rows, leaving 523 time gaps of up to 6.9 s. Training windows jumped across those gaps, so "300 ms ahead" was often seconds ahead. Training and validation now use only unbroken 100 ms sequences, which leaves 2,104 of the possible windows.

## 3. Alarm system

The uploaded anomaly models were trained on a different version of the data. They expect a mean delay of about 2,972 ms, but this data has 292 ms. As a result they flagged **100% of samples** as emergencies, both before and after the timing fix. Retraining them with the collaborator's unchanged `anomaly_detector.py` on this data gives the following:

| | README | Retrained on this data |
|---|---|---|
| Cascade F1 | 0.894 | 0.805 |
| Cascade false-positive rate | 9.2% | 13.5% |
| Samples flagged | 75.7% | 55% |
| Actions issued (with timing fix) | 2 of 208 alarms | 648 (492 emergency, 156 re-predict) |

## 4. What the data cannot show (why the spike check fails)

- **Delay was filtered at 500 ms** (maximum in the data: 499.99 ms). The mIoT 500 ms limit can never be crossed, so there is nothing to warn about.
- **Delay is above the eMBB 100 ms limit 96% of the time.** The test set holds only 13 samples below 100 ms, so there are almost no "crossing" moments to test.
- **No network feature gives advance warning.** A simple 6-number formula using only past delay scores 84.5 ms, matching the LSTM's 85.4 ms. None of the 21 load, radio or buffer features predicts delay 300 ms ahead better than delay itself. The measurements are averaged across all slices and cells, which likely hides the per-slice cause.

## 5. README numbers that need correcting

LSTM MAPE 9.06% → 20.9%. "RMSE Latency 60.6 ms" → 85.4 ms. Remove the "LSTM wins all metrics" claim (`ablation_results.json` shows the Transformer winning on MAPE). Cascade F1 and FPR are as in the table above, if the retrained alarm models are adopted.

## Files

> **Note (16 Sep 2026):** this report describes the September 2026 predictor fix, delivered at the
> time as a separate `code/` + `retrained_models/` + `results/` bundle. Those folders no longer
> exist as such: the fixed scripts and retrained models were merged into the project. Their
> contents are now:
>
> - fixed scripts: project root (`lstm_train.py`, `data_loader.py`, `feature_engineering.py`,
>   `anomaly_detector.py`) and `validate_predictor.py`
> - retrained models: `models/`
> - metrics and plots: `models/` (`metrics.json`, `lstm_results.png`,
>   `validation_report.json`, `validation_plot.png` — the last two are written by
>   `python validate_predictor.py`)
>
> Reproduce with `python validate_predictor.py` (expected: checks 1-3 PASS, check 4 FAIL, delay
> RMSE ~85 ms - see section 4 for why check 4 cannot pass on this dataset).
>
> This report covers the **offline LSTM study on `features.parquet` only**. It is not the
> predictor used in the live orchestrator - see `reports/PREDICTOR_MODEL_CHOICE.md`.
