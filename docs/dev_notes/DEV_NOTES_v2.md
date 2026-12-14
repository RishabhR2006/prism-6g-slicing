# PRISM v2 — development notes (20 Sep 2026, package complete)

> **Status, December 2026.** The first campaign attempt on the friend's laptop ran 8 runs in
> parallel in 11 GB of WSL memory. The Linux out-of-memory killer stopped two runs and none of the
> 22 runs finished in two days, so the attempt was stopped. The tooling was then hardened: 2 GB
> budgeted per run, parallel runs capped at the physical core count, and a 6-run `core` plan of
> about 1.5 days. No v2 result exists yet.

The friend's folder is `Downloads\PRISM_OtherLaptop` (his instructions: `HOW_TO_RUN.txt`).
This file is for us: what v2 contains, what was verified, and what happens when the results return.

## Verified before hand-over (all on the development PC, i5-1145G7 / 4 cores / 7.6 GB WSL)

| Check | Result |
|---|---|
| v1 behaviour preserved | v2 binary + bridge, 1 cell, v1 layout, `orch_v1`: **byte-identical** to v1 (windows, totals, meta, every orchestrator decision) |
| Build | 0 compiler warnings, default profile (ns-3's internal checks on) |
| Python | 16 unit tests, mutation check, 1-cell and 3-cell control-loop tests |
| Crash safety | whole storyline compressed into 6 s, `orch` and `orch_v1`: 0 errors, 0 stranded UEs, 0 rule violations, full lifecycle, monitor working |
| Friend procedure | complete dry run in a separate home: setup (no password needed), self-test, pre-flight, start, progress, stop, resume, pack |
| Package | 45 files verified against `MANIFEST.sha256`; ns3_oran_sources.zip intact (9014 files); all scripts LF |

## Faults found and fixed during verification

1. **ns-3 stock-scheduler crash on handovers** (only possible with several cells): HARQ feedback for a
   UE the cell had just released aborted the run (`No HARQ status info found for UE`); the uplink path
   read the missing entry (undefined behaviour). Fixed: stale feedback dropped and purged on release,
   counted in `meta.json` → `staleHarqFeedbackDropped`. Reproduced before the fix (2 of 6 runs died at
   1.6 s), gone after. Very likely the class of crash behind the August report's "crashes every 5-33 s".
2. **Multi-cell outage accounting**: counted a UE as "in outage" from any cell's report; now uses the
   best cell, as ns-3's own RRC does.
3. **Forecaster file missing descriptive fields** → PRISM's own tests failed during setup. Fixed in
   `forecast_study_v2.py`; file regenerated (training is deterministic).
4. **setup.sh hung** on a password prompt when a package was missing; `unzip` was required needlessly.
   Now: no password needed when nothing is missing, and a clear message + exact command instead of a hang.
5. **Windows line endings** in generated JSON files would have failed the fingerprint check.
6. **check_runs.py** mis-handled runs shorter than 1 s (only reachable with the development override).

## Decisions taken from measurements (not assumptions)

- **Handover mode**: ns-3 `Threshold` (v1's setting) kept. `FixedTtt`/`DynamicTtt` switch far less
  (88 vs 231 changes in 3 s) but performed worse (URLLC within 1 ms 64.6 % vs 89.6 %; eMBB p95 315 vs
  115 ms): with a time-to-trigger a UE clings to a fading cell.
- **UE placement**: kept at 120 m. Placing UEs inside the cell boundary (100 m) changed neither churn
  (635 vs 655) nor outcome.
- **Build profile**: `default` kept. `release` is byte-identical and only ~10 % faster - not worth
  losing ns-3's internal assertions.
- **Forecasters**: eMBB GRU retrained on ns-3 traffic (CV MAPE 6.02 → 5.86 %); URLLC and MIoT keep the
  v1 models (nothing beat them without under-provisioning more). Overall 6.24 → 6.17 %.
- **Anomaly monitor**: monitor only (never changes allocations), so the campaign's comparison stays clean.

## Known characteristics to report honestly with the results

- Handover churn is high (hundreds of changes per minute over 51 UEs); handovers interrupt a UE
  briefly, so 3-cell URLLC figures may come out below v1's single-cell figures.
- Compressed pre-flight runs are pessimistic by construction - never use them as results.
- Speed: ~1000 s of computer time per simulated second with 6 runs in parallel on this PC;
  memory ~450 MB per run (measured). The friend's 8-core Ryzen should be ~3x faster.

## When the results zip comes back

1. Unpack it and run `PRISM_v2/friend/check_runs.py` and `summary.py` on the `results` folder.
2. Compare: `orch` vs `orch_v1` (v2 vs v1 controller on the same network), vs `orch_reactive`
   (forecasting on/off), vs `priority`/`shared` (baselines), and `orch_6g` for the 0.5 ms target.
3. Cross-check against v1's reference (`Downloads\PRISM\reports\ns3_reference`) and the August report,
   then rebuild the comparison page.
4. Points to check first: `staleHarqFeedbackDropped` and `servingCellChanges` per run, eMBB p95/p99
   (`orch` 384 kB vs `orch_v1` 4 MB), URLLC within 1 ms and within 0.5 ms (6G runs), rule violations.

## Development leftovers on this PC (safe to delete)

- `/home/oran/prism_v2` (dev ns-3 + tests), `/home/oran/prism_v2_rel` (release build),
  `/home/oran/drytest` (dry run of the friend procedure) - about 25 GB inside WSL.
