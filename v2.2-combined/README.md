# PRISM v2.2: the v2.1 features, tested the v1.1 way, and an AI decision-maker

**Status (16–17 Dec 2026): the AI evaluation is finished** (`ai_collect` 16 runs + `ai_eval` 48 runs,
all completed). Results by the pre-registered rules: `AI_RESULTS.md`. In short: under stress the AI
had fewer SLA violations than the rules (1.49 % vs 1.73 %, 7 of 8 seeds), in the in-contract
scenario no significant difference (A1 and A2 partly met); eMBB not harmed (A4 met); 0 rule
violations and 0 AI faults, but the decision time p99 was above 10 ms in 5 of 16 AI runs (A5 not
met); not significantly better than the rules with the best fixed URLLC back-off (A3 not met). So,
by the rules fixed in advance, **no claim that the AI improves on the rules**. Why the results came
out this way (exploratory, not pre-registered): `AI_EXPLORATORY.md`. The `core` and `extended`
plans (C1–C5, E1) have not been run; C6 and S1/S2 are judged on all runs that exist (80 since
17 Dec, `COMBINED_RESULTS.md`).
Side-by-side comparison of v1.1, v2.1 and v2.2 (milestones, results, flaws, final verdict):
`docs/report/PRISM_v1.1_vs_v2.1_vs_v2.2.pdf`.

**17 Dec 2026: the AI against the *reactive* orchestrator (milestone 8) is finished** (16 new
runs, all completed; rules in `AI_REACTIVE_PREREG.md`, uploaded before the first run). Results:
`AI_REACTIVE_RESULTS.md`. Under stress the AI had fewer SLA violations in 7 of 8 seeds (1.49 % vs
1.70 %), but the 95 % interval [−0.45, +0.04] includes zero; in the in-contract scenario no
difference (R1 not met). Fewer in-contract URLLC misses under stress (3.37 % vs 4.00 %, significant;
R2 partly met); eMBB not harmed (R3 met). **Milestone 8: not met.** Extra comparison on the same
seeds, not pre-registered: the rules with forecasting (`orch_nr2`) against the reactive ones again
show no significant difference (1.06 % vs 1.13 % in contract, 1.73 % vs 1.70 % under stress). The
first 8 reactive runs shared the processor with the gap 2 runs; the simulator waits for every
decision, so this changes run times only, not results.

**17 Dec 2026: Ishaan's gaps 1 and 2 measured** (`GAPS_1_2_RESULTS.md`, small result files in
`diagnostics/`). Gap 2: falling back to LTE, handovers and the channel redraw are each not the main
cause of the slow URLLC on 3 cells; the cause is still not proven. Gap 1: only partly answered (the
10 s memory test ends before the flash crowd).

**Prepared, not run:** Ishaan's gap 4, URLLC 99.999 % within 1 ms with UM RLC or 0.125 ms slots
(`GAP4_PREREG.md`; plan `gap4`, 32 new runs, roughly 1–1.5 days).

**New: an AI decides.** A learned policy now chooses every slice's provisioning margin and
URLLC's link protection every 100 ms. The rules R1–R7 stay as a safety shield and are audited in
every period. Design, evidence and the pre-registered tests A0–A5 are in `AI_PREREG.md`; the
summary is below.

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
- AI (`AI_PREREG.md`): `../v2-multi-cell/PRISM_v2/orchestrator/prism_ai/` (features, plain-Python
  inference, the controller, data loader, training), `models/ai/` (preliminary model, trained on
  v1/v1.1), `ai_report.py` (tests A0–A5), `test_ai.py` (16 checks without ns-3), and the scripts
  `ai_smoke.sh`, `ai_train.cmd` (Windows), `gap1_memory.sh`. The simulator accepts the URLLC MCS
  back-off in every control period (`PARAM urllcMcsBackoff=v`) and sends five more KPIs online.
  Every single-cell orchestrated run now logs its online KPIs (`kpi_log.jsonl`).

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
| A0 | after ai_collect | – | Does the outcome model predict URLLC misses on held-out seeds (AUC ≥ 0.70)? |
| A1 | ai_eval | 32 | Does the AI have fewer SLA violations than the rule-based orchestrator? (primary) |
| A2 | ai_eval | (same) | Fewer in-contract URLLC misses? |
| A3 | ai_eval | 16 more | Does the gain come from adapting, not from the best fixed setting? |
| A4 | ai_eval | (same) | eMBB throughput not more than 2 % lower |
| A5 | ai_eval | (same) | 0 rule violations, 0 AI faults, decision p99 ≤ 10 ms |
| R1–R3 | ai_reactive | 16 new | AI vs the reactive orchestrator (milestone 8); the ai_eval AI runs are reused |
| G1–G4 | gap4 | 32 new | UM RLC and 0.125 ms slots vs the rules: URLLC within 1 ms, the 99.999 % target, stalls, no harm |

`core` = 32 runs, `all` = 64 runs (a configuration shared by two tests runs once); `ai_collect` = 16,
`ai_eval` = 48 (new seeds 21–28, never used in training).

## How to run (inside Ubuntu / WSL)

```
cd /mnt/c/Users/risha/Downloads/PRISM_v2.2_combined/v2.2-combined
bash build.sh          # once: builds the simulator in ~/prism_v22 (20-60 min); done on 14 Dec 2026
bash run.sh core       # starts the 32 core runs in the background
bash status.sh         # progress at any time
bash stop.sh           # stops this campaign only; run.sh continues it later
bash collect.sh        # afterwards: COMBINED_RESULTS.md + the small result files in runs/
```

The AI, in this order (the evaluation refuses to start before step 4):

```
bash ai_smoke.sh       # optional, ~30 min: two 10 s runs check that ns-3 applies the AI's decisions
bash run.sh ai_collect # 16 runs with randomised decisions: the AI's training data (~8-10 h)
bash collect.sh        # copies them into runs/
ai_train.cmd           # on Windows (double-click or from cmd): trains and tests the AI (~5-15 min)
bash run.sh ai_eval    # 48 runs on new seeds: AI vs rules vs best fixed setting (~1-1.5 days)
bash collect.sh        # also writes AI_RESULTS.md
```

Time on this laptop (4 cores, 7 GB for WSL), from the v1.1 campaign's speed: `core` about 15–20
hours, `all` about 1.5–2 days. Keep the laptop plugged in and awake and the Ubuntu window open.

Before starting, push `COMBINED_PREREG.md` and `AI_PREREG.md` to GitHub, so their dates show that
the rules came first.

## Afterwards

1. `bash collect.sh`, then read `COMBINED_RESULTS.md`.
2. Commit `COMBINED_RESULTS.md`, `COMBINED_RESULTS.json` and `runs/` (about 3 MB per run).
3. Only then decide what to write in the paper or the presentation.
