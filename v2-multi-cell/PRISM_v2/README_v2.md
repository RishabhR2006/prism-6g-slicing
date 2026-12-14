# PRISM v2 — multi-cell (August-scale) edition

PRISM v2 extends the validated PRISM v1 (19 Sep 2026, 30 ns-3 runs, checklist 19/20, frozen in
`Downloads\PRISM_v1_final_19Sep`) from one 5G NR cell with 14 UEs to **3 NR cells with 51 UEs**
(the size of the August 2026 report), adds the v2 improvements listed below, and packages
everything so the campaign can run on another laptop without assistance (`HOW_TO_RUN.txt`).

No v2 result exists yet: the numbers come from the campaign on the other laptop. A first attempt
ran out of memory and was stopped (status in `docs/dev_notes/DEV_NOTES_v2.md`). This file
records what v2 contains and how each part was verified before hand-over.

## Feature checklist

Legend: ✅ included and verified · 🔬 included, its effect is measured by the campaign ·
❌ not included (reason given)

### A. Everything from v1, kept exactly

| # | Feature | Status | Verification |
|---|---|---|---|
| 1 | 4 slices, rules R1–R7, R2a, R6, R6b | ✅ | 16/16 unit tests, mutation check |
| 2 | TS 28.531 lifecycle (allocate, activate, modify, deactivate, deallocate) | ✅ | control-loop tests (1 and 3 cells) |
| 3 | The four scheduler fixes (URLLC first in slot, EN-DC switch-back, contract policer, uplink-first anti-deadlock) | ✅ | same code and defaults |
| 4 | Predictive admission control (R6b) | ✅ | network-wide in multi-cell (below) |
| 5 | Baselines: shared, priority, orchestrator without forecast | ✅ | `static` dropped from the v2 campaign (weakest in v1; saves 4 long runs) |
| 6 | Normal and stress scenarios | ✅ | same timeline per cell |
| 7 | Reproducible runs | ✅ | **v2 in 1-cell mode reproduces v1 byte for byte** (windows, totals, meta and every orchestrator decision; stress, seed 4, PRISM and priority) |
| 8 | Safety gate: nothing may get worse than v1 | 🔬 | `orch_v1` (the exact v1 controller) runs on the same 3-cell network in the campaign |

### B. Larger scale

| # | Feature | Status | Verification |
|---|---|---|---|
| 9 | 3 NR cells (ISD 200 m) + LTE anchor, 51 UEs (17 per cell), NR-to-NR handovers | ✅ | full-scale runs of every configuration |
| 10 | Scale by settings: `--nCells` (1–7), UEs per cell, `--isd`, `--hoSinrDiff` | ✅ | |
| 11 | One orchestrator engine per cell; network-wide lifecycle and admission | ✅ | 3-cell control-loop test: 3,600 cell-periods, 0 rule violations, hotspot cell gets more quota in 250/250 flash-crowd periods |
| 12 | Each cell's scheduler bound to its cell through the MAC it serves (checked at start) | ✅ | aborts with a message if the pairing is ever wrong |
| 12b | **Fix of an ns-3 crash that only occurs with several cells**: HARQ feedback arriving for a UE the cell has just released (handover) made ns-3's stock scheduler abort (`No HARQ status info found for UE`), and its uplink path read the missing entry (undefined behaviour). v2 drops such stale feedback, purges it on release and counts it (`meta.json` → `staleHarqFeedbackDropped`). | ✅ | the crash was reproduced (2 of 6 full-scale runs stopped at 1.6 s) and is gone after the fix; very likely the class of crash behind the August report's "crashes every 5-33 s" |
| 12c | Handover mode selectable (`--handoverMode`), handover count recorded per run | ✅ | measured at 3 cells: ns-3's `Threshold` (v1's setting) gave the best URLLC and lowest eMBB delay although it switches most often; `FixedTtt`/`DynamicTtt` switch less but a UE then clings to a fading cell. **v1's setting kept.** |
| 13 | Slice guarantee split over cells by where the slice's UEs are served; updated after handovers | ✅ | |
| 14 | NR outage statistics use each UE's best cell (multi-cell correct) | ✅ | |

### C. Lower eMBB delay (same traffic — the test is not made easier)

| # | Feature | Status | Notes |
|---|---|---|---|
| 15 | RLC transmit buffer 384 kB instead of 4 MB (bounds queueing at the video peak to ~0.2 s; holds three simultaneous large video frames) | 🔬 | measured by `orch` vs `orch_v1` |
| 16 | eMBB 95th/99th-percentile delay reported for every run | ✅ | `summary.py` |
| 16b | First evidence for the buffer cap (compressed robustness run, not a result): eMBB-1 95th-percentile delay **382 ms with the 384 kB cap vs 956 ms with v1's 4 MB** | 🔬 | the campaign measures it properly |
| 17 | Oldest-packet-first scheduling inside eMBB | ❌ | needs per-packet queue ages the MAC of this ns-3 version does not receive; the buffer bound addresses the same delay tail |
| 18 | Moving eMBB UEs to less busy cells | ❌ | ns-3-mmwave only hands over on radio quality; load-based handover would need changes inside ns-3's RRC that could not be verified safely |

### D. Forecast error

| # | Feature | Status | Result (cross-validated on real ns-3 traffic, never-seen seed) |
|---|---|---|---|
| 19 | Forecasters evaluated on real ns-3 demand (6 traffic histories), leave-one-seed-out | ✅ | `forecast_study_v2.py` |
| 20 | 45+ candidates incl. GRUs retrained on ns-3 traffic; selection rule fixed in advance | ✅ | eMBB: **GRU retrained on ns-3, MAPE 6.02 % → 5.86 %, RMSE −8.5 %**; URLLC (0.88 %) and MIoT (11.97 %) keep the v1 models — no candidate beat them without under-provisioning more |
| 21 | Overall forecast error | ✅ | **6.24 % → 6.17 %** (the "20.9 %" in the August comparison belonged to the August LSTM on August data, not to PRISM's live forecasters) |

### E. Anomaly detection in the loop

| # | Feature | Status | Result |
|---|---|---|---|
| 22 | Two-stage per-slice anomaly monitor inside the control loop (burst + gradual-shift channels, confirmation, alarm hold-off); monitor only, never changes allocations; cannot stop a simulation | ✅ | tuned on seeds 1–2, **held-out seed 3: 6/6 known events detected, 0 false alarms, mean delay 1.0 s**; alarms written to `orchestrator.json` (`anomalies`) |

### F. 6G targets

| # | Target | Status | Notes |
|---|---|---|---|
| 23 | URLLC 0.5 ms | 🔬 | `orch_6g` runs with 0.125 ms slots (numerology 3; 120 kHz spacing is not allowed at 3.5 GHz in today's 5G — a 6G-style profile, same bandwidth and capacity) |
| 24 | eMBB jitter 5 ms | 🔬 | reported; not expected at the video peak |
| 25 | 10⁶ devices/km² | ❌ | cannot be simulated device by device on any laptop; would only be a calculation |

### G. Package for the other laptop

| # | Feature | Status |
|---|---|---|
| 26 | `HOW_TO_RUN.txt` step-by-step manual with troubleshooting | ✅ |
| 27 | `setup.sh`: checks, build tools, verified copy (MANIFEST.sha256), exact ns-3 sources, e2sim reuse, build, tests, fingerprint | ✅ |
| 28 | `selftest.sh`: every configuration at full size, output checks, speed/memory, recommended parallelism | ✅ |
| 29 | `run.sh` (resumable, background), `progress.sh`, `stop.sh`; plans `full`, `laptopA`/`laptopB` (two laptops), `quick` | ✅ |
| 30 | `pack.sh`: one zip with all results, logs, machine description and fingerprint | ✅ |
| 31 | **Pre-flight crash test in `selftest.sh`**: the whole 120 s storyline (flash crowd, IoT storm, URLLC breach, tenant joining and leaving) compressed into 10 simulated seconds on the two heaviest configurations, before the multi-day campaign starts (`--eventScale`; compressed runs are never results) | ✅ | ran on the development PC at 6 s: 0 errors, 0 stranded UEs, 0 rule violations, full lifecycle, monitor working |

## Known characteristics (recorded, not hidden)

- **Handover churn.** With three overlapping cells and a channel redrawn every 100 ms, UEs change
  serving cell often (hundreds of times per minute across 51 UEs). Placing UEs inside their own
  cell's coverage (100 m instead of 120 m) changed neither the churn (635 vs 655 in a 6 s test) nor
  the outcome, so v1's placement is kept. Every run records `servingCellChanges`, and handovers
  interrupt a UE briefly, so 3-cell URLLC figures may sit below the single-cell v1 figures. The
  campaign will show by how much.
- **Short runs are pessimistic.** In the compressed pre-flight every hard event happens inside a few
  seconds and UE attachment takes a noticeable share of the run, so its per-slice numbers are much
  worse than a 120 s run. Only the 120 s campaign runs are results.

## Campaign

120 simulated seconds per run, 3 cells, 51 UEs, scenarios `in_contract` and `stress`, seeds 1–2:
`orch`, `orch_v1`, `orch_reactive`, `priority`, `shared` (20 runs) + `orch_6g` (2 runs, seed 1).

## Files

- `ns3/prism-slice/` — ns-3 scenario, slice-aware scheduler, slice registry (multi-cell), traffic
- `orchestrator/` — orchestrator (`orchestrator.py`), multi-cell wrapper (`multicell.py`), bridge
  (`ns3_bridge.py`), forecasters (`slice_forecasters.py`, `models/`), anomaly monitor, studies, tests
- `friend/` — the scripts used by `HOW_TO_RUN.txt`
- `MANIFEST.sha256` — checksums verified by `setup.sh`
