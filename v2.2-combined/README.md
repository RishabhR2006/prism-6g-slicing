# PRISM v2.2: the v2.1 features, tested the v1.1 way

**Status (14 Dec 2026): prepared and pre-registered, not run.** No v2.2 result exists yet.

v1.1 and v2.1 each did something the other did not:

| | v1.1 | v2.1 | v2.2 (this folder) |
|---|---|---|---|
| Features | forecasting, R6/R6b admission, monitor-only alarms | + alarms that act, R6b that decides, autonomous teardown, actuation lag, 5G/6G radio profiles | all of v2.1 (same code) |
| Test length | full 120 s storyline | 31 s, storyline compressed 4× | full 120 s storyline |
| Seeds | 8 | 4–8 (2 per radio profile) | 8 (4 for C5, 1 for E1) |
| Raw results in the repository | yes (86 of 86 paper numbers recheck) | no | yes (`collect.sh` copies them to `runs/`) |
| Alarm benefit test | – | after the fact, mixed with a teardown difference | planned (C1, C3), alarms alone |
| Does admission *help*? | – | reported, not tested | tested (C2b) |
| RLC buffer | v1 (4 MB) | 4 MB in the milestone runs | v2's 384 kB |

## What is in v2.2

- `COMBINED_PREREG.md`: the tests and pass rules, written before any run.
- `../v2-multi-cell/PRISM_v2/orchestrator/combined_campaign.py`: the runner (plans `core`, `extended`, `all`).
- `../v2-multi-cell/PRISM_v2/orchestrator/combined_report.py`: applies the rules and writes `COMBINED_RESULTS.md`.
- `../v2-multi-cell/PRISM_v2/orchestrator/test_combined.py`: 12 checks without ns-3 (bridge modes, run plan,
  the report end to end on synthetic runs, "incomplete" when seeds are missing, the standards audit on
  real TS 28.531 records and on deliberately broken ones).
- `ns3_bridge.py --autonomyMode alarms|teardown`: switches on one closed loop of `autonomy.py` alone.
  `--autonomy` (both loops) and every default run are unchanged.
- `build.sh`, `run.sh`, `status.sh`, `stop.sh`, `collect.sh`: the WSL commands below.

| Test | Plan | Runs | Question |
|---|---|---|---|
| C1 | core | 16 | Do alarms that act lower SLA violations? (stress, 300 ms lag) |
| C2 | core | 16 | Does predictive admission decide inside the flash crowd, and does that protect the running slices? |
| C3 | extended | 16 | C1 in the in_contract scenario |
| C4 | extended | 8 (+8 shared with C1) | Does forecasting beat reactive under a 300 ms lag in the full storyline? |
| C5 | extended | 4 | Autonomous teardown in the full storyline |
| C6 | all runs | – | eMBB-1 frame jitter ≤ 5 ms with the 384 kB buffer |
| S1 | all runs | – | Does the orchestrator follow 3GPP slice management (TS 28.531/28.532/28.541), and are its decisions fast enough for the O-RAN near-RT loop? |
| S2 | all runs | – | URLLC/eMBB delay under load against the 4G, 5G and 6G targets (pass rules for 5G and 6G URLLC) |
| E1 | extended | 4 | 6G-style 0.125 ms slots, first look (seed 1, no pass rule) |

`core` = 32 runs, `all` = 64 runs (a configuration shared by two tests runs once).

## How to run (inside Ubuntu / WSL)

```
cd /mnt/c/Users/risha/Downloads/PRISM_v2.2_combined/v2.2-combined
bash build.sh          # once: builds the simulator in ~/prism_v22 (20-60 min); done on 14 Dec 2026
bash run.sh core       # starts the 32 core runs in the background
bash status.sh         # progress at any time
bash stop.sh           # stops this campaign only; run.sh continues it later
bash collect.sh        # afterwards: COMBINED_RESULTS.md + the small result files in runs/
```

Time on this laptop (4 cores, 7 GB for WSL), from the v1.1 campaign's speed: `core` about 15–20
hours, `all` about 1.5–2 days. Keep the laptop plugged in and awake and the Ubuntu window open.

Before starting, push `COMBINED_PREREG.md` to GitHub, so its date shows that the rules came first.

## Afterwards

1. `bash collect.sh`, then read `COMBINED_RESULTS.md`.
2. Commit `COMBINED_RESULTS.md`, `COMBINED_RESULTS.json` and `runs/` (about 3 MB per run).
3. Only then decide what to write in the paper or the presentation.
