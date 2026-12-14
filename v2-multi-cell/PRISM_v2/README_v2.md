# PRISM v2 — multi-cell (August-scale) edition

PRISM v2 extends the validated PRISM v1 (19 Sep 2026, 30 ns-3 runs, checklist 19/20, frozen in
`Downloads\PRISM_v1_final_19Sep`) from one 5G NR cell with 14 UEs to **3 NR cells with 51 UEs**
(the size of the August 2026 report), adds the v2 improvements listed below, and packages
everything so the campaign can run on another laptop without assistance (`HOW_TO_RUN.txt`).

The full-scale v2 campaign has no result yet: a first attempt ran out of memory and was stopped
(status in `docs/dev_notes/DEV_NOTES_v2.md`). The December 2026 v2.1 campaigns did run; their
results are in sections H and I. This file records what v2 contains and how each part was
verified before hand-over.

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

### H. 5G / 6G standards (December 2026)

See `STANDARDS_5G_6G.md`; the measured values go to `IMT_COMPLIANCE.md`.

| # | Feature | Status |
|---|---|---|
| 32 | Radio profiles `--radioProfile` `5g-fr1` (n78, 256-QAM), `5g-fr2` (28 GHz, 400 MHz, numerology 3), `6g-fr3` (7 GHz, 400 MHz, the 3GPP Rel-20 study assumptions); `--mcsTable` | ✅ |
| 33 | KPI workloads `--traffic` `kpi-latency` / `kpi-load` / `kpi-peak`, uplink traffic, `--ueSpeedKmh`, per-UE `kpi.json` (10 µs delay bins, handover gaps) | ✅ |
| 34 | `imt_report.py`: KPIs against ITU-R M.2410 (5G) as pass/fail and the M.2160 ranges (6G) as targets, plus the TS 38.306 peak-rate calculation | ✅ |
| 35 | TS 28.531 provisioning layer (`ts28531.py`): feasibility check and reservation, tenant modifyNsi, TS 28.541 managed objects, TS 28.532 notifications; used by every orchestrated run; `test_ts28531.py` | ✅ |
| 36 | `kpi_campaign.py` (resumable; single-cell latency test; optional time-to-trigger handover tests) and `mobility_report.py` | ✅ |

With the default options the scenario output files are unchanged from v2 (checked: a 1.5 s default
run gives byte-identical `windows.jsonl`, `totals.json`, `meta.json` and `cells.jsonl`).

Results (`IMT_COMPLIANCE.md`, `MOBILITY.md`; summary in `STANDARDS_5G_6G.md`): eMBB user-plane
latency passes on all three profiles; URLLC downlink latency passes at 3.5 GHz (0.77 ms) and 7 GHz
(0.45 ms) on one cell; bandwidth passes; connection density passes as a traffic calculation
(report traffic of 10⁸ devices/km² carried by gateway UEs; devices and random access are not
simulated one by one). Peak rate, spectral efficiencies,
user rate, 99.999 % reliability, uplink URLLC latency and mobility fail, for the simulator limits
listed there (one spatial layer, grant-based uplink, 3 cells, hard handover). Moving UEs hand over
more than static ones at 120 km/h, but static UEs also hand over 1–3 times per second; a 110 ms
time-to-trigger reduces that 3–6× and costs URLLC delivery.

### I. v2.1: closing the open milestones (December 2026)

The rules were fixed in `MILESTONES_V2.1_PREREG.md` before any run. The results are in `MILESTONES_V2.1.md`.

| # | Feature | Status |
|---|---|---|
| 37 | Actuation lag `--actuationLagMs` (bridge): quota sets reach the RAN N control periods late (E2/O1 reconfiguration delay) | ✅ |
| 38 | Closed loop `--autonomy` (`autonomy.py`): idle slices are deactivated and then deallocated by the orchestrator (TS 28.531 operations and TS 28.532 notifications); anomaly alarms raise the slice margin at once and switch on admission guard R6c | ✅ |
| 39 | Lifecycles `--lifecycle autonomous` (no tenant teardown requests) and `flash_admission` (tenant C requests its slice inside the flash crowd, so R6b decides) | ✅ |
| 40 | Video frame delay and frame jitter per 100 ms window (`frames.jsonl`; a new file, other outputs unchanged) | ✅ |
| 41 | `milestone_campaign.py` / `milestone_report.py` (resumable; paired t-interval decision rule from v1.1) and `test_autonomy.py` (11 tests) | ✅ |

Results (56 runs, single cell, scenario compressed 4× to 31 s, seeds 1–8; 1–4 for H2):

| Hypothesis | Outcome |
|---|---|
| H1 forecast beats reactive under a 300 ms actuation lag | **Not met.** 1.67 % vs 1.69 % SLA violations, difference −0.01 pp, 95 % interval [−0.22, +0.20]; the no-lag control also shows no difference |
| H2 predictive admission decides inside the flash crowd | **Met (decides; no measured benefit).** R6b rejected tenant C in 4 of 4 seeds where the contracted guarantees would have fit; the reactive orchestrator accepted it. Running-slice violations 12.5–20 s: 0–2.2 % vs 0.4–1.8 % (no protection effect) |
| H3 autonomous teardown | **Met.** In all 16 runs eMBB-2 was deactivated at 28.2 s and deallocated at 30.2 s (traffic stopped at 25.0 s), with TS 28.532 notifications; no other slice was touched |
| H4 anomaly alarms change margin and admission | **Wiring met; pre-registered benefit not met.** Alarms raised a margin and switched on R6c in 8 of 8 runs. Benefit on the reactive orchestrator (the pre-registered test) not significant (−0.03 pp). Extra comparison, not pre-registered: on the forecasting orchestrator the closed loop improved all 8 seeds (−0.15 pp, [−0.23, −0.06], Wilcoxon p = 0.008), but those runs also tore tenant C's slice down autonomously while the comparison runs did not; v2.2 (`../../v2.2-combined/`) repeats it as a planned test |
| H5 eMBB-1 jitter ≤ 5 ms at frame level | **Not met.** 57–61 % of windows within 5 ms (packet-level metric: 52–57 %). These runs used the 4 MB v1 RLC buffer, not v2's 384 kB (item 15); v2.2 repeats the check with 384 kB |

## Known characteristics (recorded, not hidden)

- **Handover churn.** With three overlapping cells and a channel redrawn every 100 ms, UEs change
  serving cell often (hundreds of times per minute across 51 UEs). Placing UEs inside their own
  cell's coverage (100 m instead of 120 m) changed neither the churn (635 vs 655 in a 6 s test) nor
  the outcome, so v1's placement is kept. Every run records `servingCellChanges`, and handovers
  interrupt a UE briefly, so 3-cell URLLC figures may sit below the single-cell v1 figures. The
  KPI campaign measured it: unloaded, URLLC at 3.5 GHz averages 0.77 ms on one cell and 7.6 ms on
  three, with delays and losses also on UEs that never hand over (`IMT_COMPLIANCE.md`).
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
