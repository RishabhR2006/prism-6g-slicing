# PRISM — AI-driven dynamic network slicing for 5G/6G, measured on ns-3

## At a glance

- **What it is:** a network-slice orchestrator for 5G NR that re-divides the radio between URLLC, eMBB and mMTC slices every 100 ms, measured inside the ns-3 (ns-O-RAN) simulator.
- **Key result (v1, one cell):** windows where a slice missed its contract drop from 25.8 % with no slicing to 0.93 % (1.47 % under stress); 99.9 % of URLLC packets arrive within 1 ms.
- **Status (Dec 2026):** v1 validated (19/20 checklist items). v1.1: forecasting gave **no significant SLA gain** over the reactive orchestrator. v2.1: predictive admission and autonomous slice teardown work; alarms and forecasting under a delay gave no significant gain. v2.2: a learned AI decision-maker had fewer SLA violations than the rules under stress, but by the rules fixed in advance it cannot be called better, and its gain over the reactive orchestrator was not significant. The results are written up as an IEEE-format paper ([paper/](paper/)) with a 17-slide final presentation ([docs/report/](docs/report/)). See [Versions](#versions) below.
- **Start here:** the paper in [paper/](paper/), then [Reproducing](#reproducing) below, or `v2-multi-cell/HOW_TO_RUN.txt` for v2.
- **Built with:** ns-3 / C++, Python. Samsung Research × Amrita University Bangalore collaboration.

PRISM is a slice orchestrator for a 5G NR radio access network: it creates, scales and tears down
network slices (TS 28.531 lifecycle), and every 100 ms it re-divides the radio between them so that
each slice keeps its own contract — URLLC latency, eMBB throughput, mMTC device access — while the
network stays efficient.

Everything in this repository is **measured inside ns-3** (`ns-3-mmwave-oran`, the ns-O-RAN
simulator) with the orchestrator in the loop. No result here is calculated, extrapolated or
predicted.

## Versions

| Folder | Version | What it is | Runs | Main result |
|---|---|---|---|---|
| `v1-single-cell/` | v1 (Sep 2026) | 1 NR cell (n78, 100 MHz) + LTE anchor, 14 representative UEs; PRISM against four baselines | **validated**: 30 runs of 120 s (5 policies × 2 scenarios × 3 seeds) + 2 lifecycle runs | SLA-violating windows 25.76 % → 0.93 % (normal traffic) and 27.20 % → 1.47 % (stress) against no slicing |
| `v1.1-milestones/` | v1.1 (Dec 2026) | v1 + LSTM/Transformer forecasters, admission-control survey, 8-seed paired test | 32 runs (2 policies × 2 scenarios × 8 seeds) | forecasting gave no significant SLA gain |
| `v2-multi-cell/` | v2 (Sep 2026), v2.1 (Dec 2026) | 3 NR cells (200 m apart) + LTE anchor, 51 UEs; v2.1 adds the autonomous lifecycle, predictive admission that decides, alarms that act and 5G/6G KPI tests | v2: built and verified, full 3-cell campaign stopped (out of memory); v2.1: 56 milestone runs (one cell, storyline 4× faster) plus KPI and mobility runs, 128 in all | admission and teardown work; forecasting under a 300 ms lag, the alarms' benefit and the 5 ms jitter target: not met |
| `v2.2-combined/` | v2.2 (Dec 2026) | a learned AI decision-maker, tested the v1.1 way (one cell, 120 s, 8 seeds, rules published first, raw runs kept) | 80 runs | under stress the AI beat the rules (1.49 % vs 1.73 %), but by the rules fixed in advance it cannot be called better; SLA gain over the reactive baseline: not met |

### v1 results (mean over 3 seeds, 120 s runs)

Share of 100 ms windows in which at least one slice missed its contract (lower is better):

| Policy | Normal traffic | Stress |
|---|---|---|
| shared (no slicing) | 25.76 % | 27.20 % |
| static split | 6.78 % | 13.36 % |
| strict 5QI priority | 9.91 % | 11.53 % |
| orchestrator without forecasting | 1.14 % | **1.18 %** |
| **PRISM orchestrator** | **0.93 %** | 1.47 % |

URLLC packets within 1 ms: 99.91 % / 99.83 %. Delivered ≈143 Mbps. 0 rule violations in 14,400
control periods. Two identical runs produce byte-identical output.

**Reported honestly:** under stress the orchestrator *without* forecasting is slightly better, so the
20-item validation checklist scores **19/20** (`v1-single-cell/reports/VALIDATION_CHECKLIST.md`).
Once four scheduler defects were fixed, the reactive orchestrator already keeps every slice near
100 %, leaving little for the forecast to add.

### v1.1: milestone push (Dec 2026)

Same ns-3 build and scenarios as v1. Details in [`v1.1-milestones/`](v1.1-milestones/).

- **LSTM and Transformer forecasters** were trained on the live task and run inside the 100 ms
  loop. The Transformer wins for mMTC (pinball loss 0.0203 vs the GRU's 0.0229) and is used live.
  It does not change the network in these scenarios, because mMTC stays at its minimum share.
- **Admission-control survey** (M1): `v1.1-milestones/reports/ADMISSION_CONTROL_SURVEY.md`.
- **8-seed test, forecast-driven vs reactive orchestrator** (pass rule fixed in advance):

| Scenario | Forecast-driven | Reactive | Difference, 95 % interval |
|---|---|---|---|
| Normal traffic | 1.16 % | 1.06 % | +0.10 pp [−0.20, +0.39] |
| Stress | 1.47 % | 1.34 % | +0.12 pp [−0.13, +0.37] |

**No significant difference.** v1's 3-seed in-contract advantage was noise. 94–99 % of the
remaining misses are URLLC radio misses, which forecasting does not touch. Predictive admission
(rule R6b) never decided differently from the static rule R6 in the 32 runs. The orchestrator's
large gain over the rule-based baselines in the v1 table comes from its closed loop and rules,
not from forecasting.

**Worklet milestones (12 items):** 11 done; the twelfth, an SLA gain over the reactive baseline,
was tested on 8 seeds and is negative. Two of the 11 are built and measured but have no effect in
these scenarios: the forecasters and predictive admission. Table: `v1.1-milestones/reports/V1.1_RESULTS.md` §6.

### Paper and presentation (Dec 2026)

- [`paper/`](paper/): the IEEE-format paper *AI-Driven Dynamic Network Slicing in 6G* (LaTeX, five
  figures, an Overleaf zip), plus `verify_paper_numbers.py`, which recomputes all 100 simulation
  numbers in the paper from the raw runs in this repository, and `make_figures.py`.
- [`docs/report/PRISM_Final_Presentation.pptx`](docs/report/): the 17-slide final presentation:
  the paper's results, two slides on v2.1 (milestone tests, 5G/6G requirements) and one on the
  v2.2 learned AI.
- [`docs/report/PRISM_v1.1_vs_v2.1_vs_v2.2.pdf`](docs/report/): the three later versions side by
  side (milestones, results, weak points); `PRISM_Final_Report_Dec2026.docx`: the December report
  (v1, v1.1, v2.1).

### What v2 adds

- 3 cells, 51 UEs, handovers between cells; one allocation engine per cell, network-wide admission
  and lifecycle
- **Fix of an ns-3 crash that only appears with several cells** (HARQ feedback for a UE the cell has
  just released aborted the run; the uplink path read a missing entry). Very likely the class of
  crash behind earlier "crashes every 5-33 s" reports on this simulator.
- Demand forecasters retrained on real ns-3 traffic (cross-validated MAPE 6.24 % → 6.17 %; eMBB
  6.02 % → 5.86 %)
- Anomaly monitor in the control loop (monitor only, never changes allocations): on a held-out seed
  it flagged 6 of 6 scenario events with 0 false alarms
- 6G short-slot profile (numerology 3, 0.125 ms slots): in a short test URLLC's median delay drops
  from 1 ms to 0.5 ms
- Bounded RLC buffers to cut the eMBB delay tail (382 ms vs 956 ms in a compressed test)
- A self-contained package (`v2-multi-cell/HOW_TO_RUN.txt`) so the campaign can run on another
  computer without assistance, ending in one results zip

v2 in single-cell mode reproduces v1 **byte for byte** (results, totals, metadata and every
orchestrator decision), which is how "nothing already working was broken" is checked.

### v2.1: the open milestones, rules fixed in advance (Dec 2026)

Details: [`v2-multi-cell/PRISM_v2/README_v2.md`](v2-multi-cell/PRISM_v2/README_v2.md) section I;
results in `MILESTONES_V2.1.md` (rules in `MILESTONES_V2.1_PREREG.md`), 5G/6G check in
`IMT_COMPLIANCE.md`. 56 milestone runs on one cell, the storyline compressed 4× (31 s), seeds 1–8:

- Predictive admission (R6b) rejected tenant C inside the flash crowd in 4 of 4 seeds, where the
  reactive orchestrator accepted it; no measured protection benefit.
- Autonomous teardown: in all 16 runs the orchestrator deactivated and deallocated the idle eMBB-2
  slice by itself, with TS 28.532 notifications.
- Anomaly alarms raised the margin and switched on admission guard R6c in 8 of 8 runs; the
  benefit was not significant.
- Forecasting under a 300 ms actuation lag: 1.67 % vs 1.69 % SLA violations, no significant
  difference.
- eMBB-1 frame jitter within 5 ms in 57–61 % of windows (target 95 %): not met.
- 5G/6G targets: URLLC downlink latency meets 1 ms on one unloaded cell (0.77 ms at 3.5 GHz,
  0.45 ms at 7 GHz); 99.999 % reliability, peak data rate and 500 km/h mobility are not met.

### v2.2: a learned AI decision-maker (Dec 2026)

Details and every pass rule: [`v2.2-combined/README.md`](v2.2-combined/README.md). 80 runs of 120 s
on one cell, 8 seeds per configuration, rules published before the first run, raw runs in
`v2.2-combined/runs/`.

| SLA-violating windows | Normal traffic | Stress | Verdict |
|---|---|---|---|
| AI vs rule-based orchestrator | 1.07 % vs 1.06 % | 1.49 % vs 1.73 % (better in 7 of 8 seeds) | better under stress only |
| AI vs the rules with the best fixed setting | 1.07 % vs 0.96 % | 1.49 % vs 1.54 % | no significant difference |
| AI vs reactive orchestrator (milestone 8) | 1.07 % vs 1.13 % | 1.49 % vs 1.70 %, 95 % interval [−0.45, +0.04] | not met |

Against the reactive orchestrator the AI cut URLLC misses under stress from 4.00 % to 3.37 %
(significant), with no loss of eMBB throughput. 0 rule violations and 0 AI faults, but the decision
time p99 was above 10 ms in 5 of 16 AI runs. By the rules fixed in advance there is no claim that
the AI beats the rules. Open gaps and what was measured about them:
[`docs/GAPS_AND_FIXES.md`](docs/GAPS_AND_FIXES.md).

## Layout

```
v1-single-cell/    orchestrator/ the PRISM controller: lifecycle, rules R1-R7, forecasters, ns-3 bridge, tests
                   ns3/          the ns-3 scenario, slice-aware MAC scheduler, slice registry
                   reports/      results, all 30 reference runs, validation checklist, write-ups
                   campaign/     scripts used to run and check the campaign
                   ml_study/     the early offline LSTM / Transformer / anomaly-detection study
                   legacy/       the original 850 MHz scenario, kept for reference
v1.1-milestones/   v1 + LSTM/Transformer forecasters, admission-control survey, 8-seed statistics
                   (32 runs) and the final worklet milestone table
paper/             the IEEE-format paper, its figures and the scripts that rebuild and check them
v2-multi-cell/     HOW_TO_RUN.txt + PRISM_v2/ (code, friend-facing scripts, models; v2.1 results)
v2.2-combined/     the learned AI tested the v1.1 way: pre-registrations, run scripts, results
                   (80 runs, 14-17 Dec 2026), raw runs (runs/) and the gap diagnostics
docs/report/       final report (Dec 2026: v1, v1.1 and v2.1), final presentation (17 slides, Dec 2026),
                   v1.1 / v2.1 / v2.2 comparison (PDF), study guide (.docx/.html) and the same text
                   as a field guide (.md); guide_source/ regenerates the guide
docs/dev_notes/    development notes for v1 and v2: faults found, decisions and their measurements
docs/GAPS_AND_FIXES.md  what works, the open gaps, and what v2.2 measured about them
final_submission/  the final submission zip (18 Dec 2026): paper, code, data, slides, figures,
                   worklet and reports in one file; see its README.md
```

Team: Rishabh R, Nakul DM, Ishaan Balakrishna Duddi, Yashwanth G.

## Reproducing

1. Linux (tested on Ubuntu 22.04, also inside WSL2), g++ ≥ 9, cmake ≥ 3.13, Python ≥ 3.8.
2. ns-3: `ns-3-mmwave-oran` at commit `8c42089d0859396589f0dbb5a4dca29327ba756c`, plus the channel
   speed patch in `v1-single-cell/ns3/patches/`. The ready-made source archive used for the runs is
   **not in this repository** (141 MB, above GitHub's file limit); the same two hand-over archives
   (`PRISM_final.zip`, `ns3_oran_sources.zip`) are kept outside Git.
3. Build the scenario: `bash v1-single-cell/ns3/install.sh <ns-3 root>`.
4. One run: `python3 orchestrator/ns3_bridge.py --policy orch --scenario stress --seed 1 --out <dir>`.
5. For the v2 campaign follow `v2-multi-cell/HOW_TO_RUN.txt`; for v2.2, "How to run" in
   `v2.2-combined/README.md`.

Tests (no ns-3 needed): `python3 -m unittest test_slice_priorities`, `python3 test_mutation_check.py`,
`python3 test_ns3_bridge.py`, and for v2 `python3 test_multicell_bridge.py`, `test_autonomy.py`,
`test_ts28531.py`, `test_ai.py`, `test_combined.py` (in `v2-multi-cell/PRISM_v2/orchestrator/`).

## Limits worth stating

- The mmWave module schedules one user per OFDM symbol (TDMA) and its protocol timing puts a floor
  of about 1 ms on URLLC delay at numerology 2; the 6G profile addresses this with shorter slots.
- 10⁶ devices/km² cannot be simulated device by device; PRISM aggregates many devices onto
  representative UEs and does not claim that target.
- Packets later than 1 s are counted as lost.
- The two scenarios use independent random draws, so they are compared as sets of runs, not pairwise.
- The milestone tests of v1.1, v2.1 and v2.2 ran on one cell. On 3 cells the unloaded URLLC delay
  is about 10 times longer; LTE fallback, handovers and the channel redraw were each ruled out as
  the main cause, and the cause is not yet found (`v2.2-combined/GAPS_1_2_RESULTS.md`).

## Credits

Samsung Research × Amrita University Bangalore collaboration.
