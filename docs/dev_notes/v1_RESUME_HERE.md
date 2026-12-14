# PRISM — resume here

> **Status, December 2026.** This file is the v1 development log from September 2026, kept as
> history. v1 has been complete and frozen since 19 Sep 2026; everything in
> `v1-single-cell/reports/` is the final, post-fix v1 result. v1.1 was completed on 10 Dec 2026
> (`v1.1-milestones/`) and the paper is in `paper/`. The warnings below that results are "not
> updated yet" refer to September 2026 and no longer apply.

*19 Sep 16:30 - **v1 COMPLETE.** All 30 runs + 2 lifecycle runs done (build `7b90956e22c6931d`), reports regenerated,
checklist 19/20 (fail = forecasting does not beat no-forecast under stress), `PRISM_final.zip` rebuilt (old one in
`Downloads\PRISM_backups`). Frozen copy: `Downloads\PRISM_v1_final_19Sep`. Next: PRISM v2 in `Downloads\PRISM_OtherLaptop`
(multi-cell, August scale, for a friend's laptop). STEPS 1-4 below are history.*

To continue, run the steps below; every command is copy-paste.

---

## 1. Where things stand, in one paragraph

Four real defects were found in the ns-3 data plane and fixed, each proven with on/off runs on ns-3
(details: `reports/SCHEDULER_FIXES.md`). A full seed-1 campaign on the fixed build made the PRISM
orchestrator the **best of all five policies in both scenarios** for the first time. One side effect
remained: the fix for the eMBB deadlock cost URLLC some timing. A refinement has recovered most of it
(URLLC windows 84% → 98.4%), and one more candidate refinement is built and ready to test. After that
test, the campaign is re-run and extra random seeds are added.

**Nothing in `PRISM_final.zip` or `reports/` is updated yet** — they still hold the old, pre-fix
results. Do not hand them to anyone until STEP 4 below is done.

## 2. Results so far (real ns-3 measurements)

### Seed 1, 120 s, build `97c252e437257245` (uplink fix applied to all UEs)

| Scenario / policy | URLLC | eMBB-1 | MIoT | eMBB-2 | URLLC ≤ 1 ms | Mbps | All-slice violations |
|---|---|---|---|---|---|---|---|
| in contract / shared | 0.0 | 100 | 100 | 100 | 97.52 % | 142.5 | 27.83 % |
| in contract / static | 93.6 | 77.5 | 100 | 100 | 99.99 % | 90.2 | 8.04 % |
| in contract / priority | 77.9 | 100 | 80.8 | 71.0 | 99.95 % | 139.9 | 16.27 % |
| in contract / orch_reactive | 85.1 | 100 | 100 | 100 | 99.97 % | 142.9 | 4.15 % |
| **in contract / orch** | **87.0** | **100** | **100** | **100** | **99.98 %** | **142.9** | **3.61 %** |
| stress / shared | 0.0 | 99.9 | 100 | 100 | 97.04 % | 143.7 | 27.85 % |
| stress / static | 84.7 | 78.1 | 100 | 100 | 87.16 % | 89.6 | 10.33 % |
| stress / priority | 72.1 | 99.8 | 79.8 | 68.1 | 99.94 % | 138.7 | 18.68 % |
| stress / orch_reactive | 77.0 | 99.8 | 100 | 100 | 99.86 % | 143.9 | 6.44 % |
| **stress / orch** | **77.7** | **100** | **100** | **100** | **99.85 %** | **143.9** | **6.20 %** |

Columns URLLC … eMBB-2 = % of 100 ms windows meeting every SLO of that slice.
Old pre-fix reference for comparison: orch 25.71 % / 23.68 % violations, URLLC 7.6 % / 15.3 %.

- Isolation held during URLLC's contract breach (90-93 s, stress): eMBB-1 and eMBB-2 at 100 %.
- No UE stranded on LTE; no eMBB deadlock in any run; two lifecycle runs byte-identical.
- These runs are kept in WSL at `/home/oran/prism_final_s1_ulall` (+ `_lifecycle`).

### Uplink A/B test, same seed, first 45 s (why a re-run is needed)

| Variant | URLLC windows | URLLC late packets |
|---|---|---|
| uplink-first incl. URLLC (seed-1 build above) | 84.2 % | 0.0377 % |
| **uplink-first excl. URLLC (current default)** | **98.4 %** | **0.0048 %** |
| uplink-first off (would deadlock eMBB at the flash crowd) | 99.3 % | 0.0007 % |
| stress, excl. URLLC | 96.7 % | 0.0048 % |

eMBB-1, MIoT and eMBB-2 were 100 % in every variant.

### STEP 1 / 1b results (18 Sep, same seed, 70 s runs) — decision: backlog-gated uplink

| Uplink-first variant | URLLC late, 1-70 s (in / stress) | eMBB deadlock at flash-crowd peak |
|---|---|---|
| all non-URLLC UEs | 0.0040 % / 0.0031 % | none |
| **only UEs with more backlog than one slot (adopted)** | **0.0019 % / 0.0037 %** | **none** |
| only after 2 ms without an uplink grant | 0.0029 % / 0.0037 % | none |
| both conditions | 0.0023 % / 0.0025 % (eMBB-1 99.6 %) | none |

Rule fixed before the results: adopt only if better than the backlog-gated variant in *both* scenarios.
No variant met it, so backlog-gated was adopted; the timer stays in the code, off by default.

### STEP 2 — FINAL build, seed 1, 120 s (19 Sep 02:16)

| Scenario / policy | URLLC | eMBB-1 | MIoT | eMBB-2 | URLLC ≤ 1 ms | Mbps | All-slice violations |
|---|---|---|---|---|---|---|---|
| in contract / shared | 0.0 | 100 | 100 | 100 | 97.52 % | 142.5 | 27.83 % |
| in contract / static | 99.1 | 76.4 | 100 | 100 | 99.997 % | 89.3 | 6.82 % |
| in contract / priority | 97.3 | 99.9 | 82.3 | 72.3 | 99.952 % | 139.2 | 10.28 % |
| in contract / orch_reactive | 98.6 | 100 | 100 | 100 | 99.998 % | 142.0 | 0.40 % |
| **in contract / orch** | **99.0** | **100** | **100** | **100** | **99.998 %** | **143.0** | **0.28 %** |
| stress / shared | 0.0 | 99.9 | 100 | 100 | 97.04 % | 143.7 | 27.85 % |
| stress / static | 74.6 | 77.4 | 100 | 98.4 | 67.07 % | 88.1 | 13.63 % |
| stress / priority | 96.3 | 99.8 | 80.7 | 69.0 | 99.996 % | 138.7 | 11.58 % |
| stress / orch_reactive | 96.4 | 100 | 100 | 100 | 99.894 % | 143.9 | **0.99 %** |
| stress / orch | 96.1 | 99.9 | 100 | 100 | 99.919 % | 143.9 | 1.11 % |

Health: no ns-3 errors, no eMBB deadlock, no UE stranded, lifecycle runs byte-identical (`940d6b07`).
Note for the report: under stress, `orch_reactive` is marginally ahead of `orch` on seed 1 (0.99 % vs 1.11 %);
seeds 2-3 decide whether that is noise. During the 90-93 s URLLC breach, eMBB-1 had one failed window
(96.7 %) under `orch`.

## 3. Current build

`/home/oran/ns-3-mmwave-oran/build/scratch/prism-slice/ns3.38.rc1-prism-slice-5g-default`
built **18 Sep 21:48:03, sha256 `7b90956e22c6931d`** — the FINAL build for STEP 2 and STEP 3. Do not rebuild
between them. Scheduler options and defaults:

| Option | Default | Meaning |
|---|---|---|
| `DelayCriticalFirst` | true | URLLC takes the earliest symbols of each slot (fix 1) |
| `--endcSwitchBack` | true | UE returns to 5G after an outage (fix 2) |
| `DelayCriticalBeforeGuarantees` | true | in-contract URLLC served before banked guarantee credit (fix 3) |
| `UplinkFirstSymbol` | true | uplink not starved by downlink backlog — prevents eMBB deadlock (fix 4) |
| `UplinkFirstDelayCritical` | **false** | fix 4 not applied to URLLC (the refinement that gave 98.4 %) |
| `UplinkFirstOnlyBacklogged` | **true** | fix 4 only for UEs with more backlog than one slot (adopted in STEP 1) |
| `UplinkFirstMinGapSlots` | 0 (off) | anti-starvation timer variant, tested in STEP 1b, not adopted |

The source for all of this is in `ns3/prism-slice/` in this project folder.

---

## 4. How to continue

All commands are typed in Windows Terminal / PowerShell. Keep the PC awake while runs are going
(simulations stop if the PC sleeps). Close heavy apps (browsers, games) — the runs are CPU-bound.

**Watch any step live:**
```
wsl -d Ubuntu-22.04 -- bash /mnt/c/Users/risha/Downloads/PRISM/campaign/progress_bar.sh <run folder> <seconds per run>
```

### STEP 1 — decide the uplink setting (≈ 1.5 h)
```
wsl -d Ubuntu-22.04 -- bash /mnt/c/Users/risha/Downloads/PRISM/campaign/resume_step1_uplink_test.sh
```
Live progress: `... progress_bar.sh /home/oran/prism_ultest2 70`. When all four are at 100 %:
```
wsl -d Ubuntu-22.04 -- python3 /mnt/c/Users/risha/Downloads/PRISM/campaign/resume_step1_analyse.py
```
It prints a **DECISION** line. If it says *adopt*, change `BooleanValue(false)` to `BooleanValue(true)` under
`"UplinkFirstOnlyBacklogged"` in `ns3/prism-slice/slice-aware-mac-scheduler.cc`, then rebuild:
```
wsl -d Ubuntu-22.04 -- bash /mnt/c/Users/risha/Downloads/PRISM/campaign/build_ns3.sh
```
Check the printed options show the new default, and note the new sha256.

### STEP 2 — seed-1 re-run on the final build (≈ 5-6 h)

`shared` does not use the changed code, so its two seed-1 runs are reused:
```
wsl -d Ubuntu-22.04 -- bash -c "mkdir -p /home/oran/prism_final/in_contract /home/oran/prism_final/stress && cp -r /home/oran/prism_final_s1_ulall/in_contract/shared /home/oran/prism_final/in_contract/ && cp -r /home/oran/prism_final_s1_ulall/stress/shared /home/oran/prism_final/stress/"
wsl -d Ubuntu-22.04 -- bash /mnt/c/Users/risha/Downloads/PRISM/campaign/run_campaign.sh /home/oran/prism_final "static priority orch_reactive orch" "1" 10 lifecycle
```
Live progress: `... progress_bar.sh /home/oran/prism_final 120`. About 1.5 h in, and again when finished:
```
wsl -d Ubuntu-22.04 -- bash /mnt/c/Users/risha/Downloads/PRISM/campaign/health_check.sh /home/oran/prism_final
```
Expect **no** ns-3 errors, and eMBB-1 full-buffer counts of at most 1-2 at t70 that return to 0 by t80
(static may show 7-8 during 60-70 and recover). A count that stays at 6-8 after t80 means the deadlock
is back — stop and investigate.

When finished:
```
wsl -d Ubuntu-22.04 -- python3 /mnt/c/Users/risha/Downloads/PRISM/campaign/summary.py /home/oran/prism_final
```
If the runs were interrupted (PC slept, restart), re-run the same `run_campaign.sh` command: finished
runs are skipped automatically.

### STEP 3 — extra seeds (≈ 10-12 h for seeds 2 and 3; can be split over days)
```
wsl -d Ubuntu-22.04 -- bash /mnt/c/Users/risha/Downloads/PRISM/campaign/run_campaign.sh /home/oran/prism_final "shared static priority orch_reactive orch" "2 3" 10
```
Seed 2 alone: use `"2"`. Do not rebuild ns-3 between STEP 2 and STEP 3 — all seeds must come from the same
binary (`run_campaign.sh` records the sha256 in `/home/oran/prism_final/campaign.txt`; check it matches).

### STEP 4 — regenerate every report from the raw results (≈ 30 min)

1. Copy results into the project (replaces the old pre-fix data in `reports/ns3_reference/`):
   ```
   wsl -d Ubuntu-22.04 -- bash /mnt/c/Users/risha/Downloads/PRISM/campaign/collect_results.sh /home/oran/prism_final
   ```
2. One-time: create a Python environment with numpy and matplotlib:
   ```
   C:\Users\risha\AppData\Local\Programs\Python\Python314\python.exe -m venv C:\Users\risha\Downloads\PRISM\.venv
   C:\Users\risha\Downloads\PRISM\.venv\Scripts\pip install numpy matplotlib
   ```
3. Generate figures, tables and the checklist:
   ```
   cd C:\Users\risha\Downloads\PRISM\orchestrator
   ..\.venv\Scripts\python ns3_report.py ..\reports\ns3_reference\runs
   ..\.venv\Scripts\python ns3_results_md.py ..\reports\ns3_reference\runs --lifecycle ..\reports\ns3_reference\lifecycle
   ..\.venv\Scripts\python validate_checklist.py --ns3 ..\reports\ns3_reference\runs --lifecycle ..\reports\ns3_reference\lifecycle
   ```
   `ns3_results_md.py` writes `reports/NS3_REFERENCE_RESULTS.md`; every number in it is computed, none typed.
   `validate_checklist.py` writes `reports/VALIDATION_CHECKLIST.md` (or `.partial.md` if runs are missing).
4. Update `README.md`, `SIMULATION_GUIDE.md` and `reports/PREDICTOR_MODEL_CHOICE.md` where they quote old numbers,
   rebuild `PRISM_final.zip`, and refresh the August comparison artifact.

---

## 5. Things a reviewer should be told (keep these in the final report)

- `shared` seed-1 runs came from the 16 Sep 21:31 build. No code executed under `policy=shared` changed afterwards.
- A packet delivered more than 1 s after sending counts as lost; this understates raw throughput for overloaded slices.
- `in_contract` and `stress` use different random streams, so they are not paired comparisons.
- The old validated reference (before these fixes) was affected by the LTE-stranding bug, which also hid the eMBB deadlock.
  Compare policies within the new campaign, not against the old numbers.
- Unreachable on this simulator regardless of scheduler: URLLC 0.5 ms (ns-3 pipeline takes 3-4 slots),
  mMTC 10⁶ devices/km², eMBB-1 5 ms jitter for 12 Mbps frame-based video.
- The orchestrator still sizes URLLC on its MCS-implied efficiency (9.5x optimistic) and URLLC's SLA score is
  frozen against the 0.5 ms target; both are harmless because the MAC serves in-contract URLLC first, and a
  `score_against="contract"` option exists but was not validated.

## 6. Where everything is

| What | Where |
|---|---|
| This project (source of truth) | `C:\Users\risha\Downloads\PRISM` |
| Campaign scripts | `PRISM\campaign\` |
| Defect write-up with ns-3 evidence | `PRISM\reports\SCHEDULER_FIXES.md` |
| ns-3 tree (WSL) | `/home/oran/ns-3-mmwave-oran` |
| Project copy that ns-3 runs from (WSL) | `/home/oran/slice-ml-env` — `build_ns3.sh` refreshes it |
| Seed-1 results, build 97c252e4 | `/home/oran/prism_final_s1_ulall` (+ `_lifecycle`) |
| Uplink A/B test | `/home/oran/prism_ultest` |
| Earlier diagnostic rounds | `/home/oran/prism_round1`, `_round1b`, `_round2`, `_round3`, `/home/oran/prism_stall` |
| Pre-session deliverable (untouched backup) | `C:\Users\risha\Downloads\PRISM_final_backup_before_fixes.zip` |
| Browse WSL files from Windows Explorer | `\\wsl$\Ubuntu-22.04\home\oran` |
