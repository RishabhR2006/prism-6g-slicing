# ml_study — the early, offline machine-learning study

This folder holds the project's first ML work (August–September 2026): an LSTM and a Transformer
that predict **network delay 300 ms ahead** from logged ns-O-RAN traces, plus an anomaly detector
(autoencoder + isolation forest) and an end-to-end alarm pipeline.

**It is not the controller that runs the network.** The live orchestrator and its demand
forecasters are in `../orchestrator/`; why the live loop uses different models is explained in
`../reports/PREDICTOR_MODEL_CHOICE.md`. The study's honest results are in
`../reports/PREDICTOR_RESULTS.md`.

| Folder / file | What it is |
|---|---|
| `*.py` | the study's scripts (training, anomaly detection, alarm pipeline, dashboard) |
| `data/` | `features.parquet` (4,265 rows, 21 features) and the train/val/test split |
| `models/` | the models **retrained on this data** and their outputs — what the scripts use |
| `models/original_upload_other_data/` | the first uploaded models, trained on a different version of the data (they flag 100 % of samples here); kept for the record only |
| `analysis/` | early capacity and bottleneck analyses (made by the scripts in `../legacy/`) |

Paths: scripts look for their files in this folder; set `SLICE_ML_DIR` to use another one.
`data_loader.py` and `feature_engineering.py` additionally read ns-3 traces from
`~/ns-3-mmwave-oran`.

Check that it runs (needs `torch`, `pandas`, `pyarrow`, `scikit-learn`):

    python -X utf8 anomaly_trigger.py     # expect 648 actions: 492 emergency, 156 re-predict
    python -X utf8 end_to_end_test.py     # expect 2,352 of 4,260 samples flagged (55 %)

(Timings in milliseconds depend on the computer. The figures in the old top-level README —
2.66 ms, 577 samples — came from the collaborator's original data, which is not in this repo.)
