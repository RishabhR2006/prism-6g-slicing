# PRISM v2.2 (combined) work log

## Status (14 Dec 2026)

- **Prepared, pre-registered, NOT run.** No v2.2 result exists.
- Folder: `C:\Users\risha\Downloads\PRISM_v2.2_combined` = GitHub `main` (v1.1 + Ishaan's
  v2.1, history cleaned 14 Dec; now at de7b69b with GAPS_AND_FIXES.md) plus branch `v2.2`, pushed to GitHub 14 Dec with pull request #1 for review (main untouched).
- Simulator for v2.2: `~/prism_v22/ns-3-mmwave-oran` in WSL (copied from the Sep 2026 sources in
  `~/drytest/prism_v2`, built by `build.sh`). Older installs untouched.
  **BUILD OK 14 Dec 18:45** (binary sha256 953429d11a9174c3, program sources c6a3d885e39dacd3);
  `--PrintHelp` lists bufferKb/nCells/numerology/eventScale/radioProfile; the 7 prism-slice sources
  match the repository. No simulation has been run.
- **AI decision-maker built (14 Dec, night), NOT run** (see `AI_PREREG.md`, section below). Rebuilt
  with the run-time URLLC back-off + 5 online KPIs: **BUILD OK 14 Dec 19:59** (binary sha256
  c0b4600ade3548bb, program sources 5e82af1e1864e3d7; previous fingerprint kept in
  `~/prism_v22/build_fingerprint_before_ai.txt`). Default runs unchanged (no PARAM = old back-off).
- Next: friend's review; optionally `bash ai_smoke.sh` (~30 min); then `bash run.sh ai_collect`
  (~8-10 h) and/or `bash run.sh core` (~15-20 h). Nothing starts without the user's go-ahead.

## Timeline

- 14 Dec: Ishaan pushed v2.1 (128 runs, 31 s compressed, raw results not in the repo). Review found:
  H4's gain came from a comparison outside its pre-registration and mixed with an autonomous-teardown
  difference; H2 "met" means R6b decides, with no measured benefit; the density "pass" is a traffic
  calculation; the milestone runs used the 4 MB v1 RLC buffer, not v2's 384 kB.
- 14 Dec: v2.2 prepared:
  - `ns3_bridge.py`: `autonomy` modes `full` (= v2.1 `--autonomy`), `alarms`, `teardown`; CLI
    `--autonomyMode`. Default runs unchanged.
  - `combined_campaign.py` (C1–C5, E1; plans core 32 / all 64 runs; 120 s, 8 seeds, 384 kB buffer).
  - `combined_report.py` (rules of `COMBINED_PREREG.md`; "not run" / "incomplete" when runs are missing).
  - `test_combined.py`: 8 tests OK; v2.1's test_autonomy, test_ts28531, test_slice_priorities still OK.
  - `paper/verify_paper_numbers.py` in this copy: 86 of 86.
  - Wording fixed in README_v2.md (H2, H4, H5 buffer note, density) and top README (v2.2 line).
  - MANIFEST.sha256 updated (58 files).
  - Build finished OK (see status); runner checked: passes `--nCells=1 --bufferKb=384`, reactive runs = orch without forecast.

- 14 Dec (evening): standards added before upload ("orchestrator performance and even should support the
  standards"): S1 = independent audit of every run's TS 28.531/28.532/28.541 record + O-RAN near-RT loop
  timing; S2 = URLLC/eMBB delay under load vs 4G (10 ms), 5G (1 ms at 99.999 %, eMBB 4 ms), 6G (0.5 ms at
  99.99999 %). Same runs, no extra time. test_combined 12 OK on Windows and in WSL (Python 3.10, no numpy).

## Next steps

1. Done 14 Dec: pre-registration on GitHub (branch v2.2, pull request #1). Wait for the review.
2. `bash run.sh core` in Ubuntu; `bash status.sh` to watch.
3. `bash collect.sh`; commit the results and `runs/`.
4. If C1 holds: the first measured gain from an AI feature; then consider `run.sh all`.

## AI decision-maker (started 14 Dec, night) - PLAN, nothing run

User: "make it genuinely AI driven, don't compromise, don't fake anything"; "build the AI and keep it
ready, don't run the simulation yet"; also address Ishaan's docs/GAPS_AND_FIXES.md.

Facts from the 62 recorded runs (v1 + v1.1): orchestrator misses 1.2-1.3 % of slice-windows; 96 % of
its misses are URLLC-1 latency misses. URLLC miss rate: orch 4.1 %, priority 4.6 %, static 14 %, no
slicing 95 %. 45 % of URLLC windows miss during the alarm burst (90-92 s, demand x2.6), 3.7 % at
other times. Recorded runs never tried large standing URLLC reserves, so their effect is not in data.

Design:
1. AI provisioner: deep-RL policy (PPO, torch) decides every active slice's provisioning margin every
   100 ms (replaces the hand-written headroom rule); rules R1-R7 stay as the safety shield (audited).
   Plain-Python inference in the bridge (no numpy in WSL).
2. Digital twin: learned outcome model (ensemble) from ns-3 windows; exogenous traffic/channel traces
   replayed with randomisation; validated on held-out runs (per-window accuracy + rule-based replay
   vs real ns-3 violation rates). Ensemble disagreement penalised in training (stay in data support).
3. Online KPI message extended (symbol use, HARQ retx share, unserved UE slots) so the AI sees the
   URLLC radio signals live; bridge logs the online KPIs for exact training data.
4. Pipeline: ai_collect (exploration runs, seeds 101-108) -> retrain on v2.2 data -> ai_eval
   (orch_ai vs orch, NEW seeds 21-28, pre-registered). Training seeds never used for evaluation.

### AI decision-maker: what was built (14 Dec, night; nothing run)

- Ishaan pushed `docs/GAPS_AND_FIXES.md` to main (de7b69b, based on the cleaned history, noreply
  email); merged into v2.2; a "Response in v2.2" table appended at its end.
- ns-3 (C++): `PARAM urllcMcsBackoff=v` in the control line sets URLLC's MCS back-off for the next
  period (line without it = `--urllcMcsBackoff`, so old runs behave the same); online KPI message +
  `served_bps`, `sym_share`, `retx_sym_share`, `unserved_ue_slots_per_slot`, `in_contract`,
  `mcs_backoff`; windows.jsonl + `mcs_backoff` for URLLC. Compiled, no warnings.
- Python `orchestrator/prism_ai/`: features (fs1, 32 state + 3 action), plain-Python MLP, controller
  (modes ai / explore with logged probabilities, fail-safe counted as a fault), data loader
  (kpi_log or windows.jsonl), train.py (5-net outcome ensemble + policy, pessimism, support mask),
  smoke_check.py. orchestrator.py: AI margin replaces the headroom heuristic when given; rules and
  audit unchanged. ns3_bridge.py: `--ai ai|explore`, PARAM with the quotas (same lag), kpi_log.jsonl
  for every single-cell orch run, `ai` block in orchestrator.json.
- Campaign: plans `ai_collect` (16 runs, seeds 101-108) and `ai_eval` (48 runs, seeds 21-28: ai_nr2,
  orch_nr2, fixedbo_nr2); ai_eval refuses the preliminary model, eval seeds in training, or a failed
  A0 gate. `ai_report.py` (A0-A5), scripts ai_smoke.sh, ai_train.cmd, gap1_memory.sh; gap 2
  diagnosis runs in kpi_campaign.py + diag_report.py.
- Preliminary model (v1/v1.1 data, 44 runs, 186,384 examples, held-out seeds 6-8): URLLC AUC 0.799
  (persistence 0.713); per-run violations predicted 641 vs actual 600 (corr 0.96); policy predicts
  no gain (1.28 % vs 1.26 %) because the old data only have back-off 4. Copy in models/ai_v0_preliminary.
- Checks: test_ai 16/16, test_combined 12/12, test_autonomy 11, test_slice_priorities 16,
  test_ts28531 12, bridge FIFO tests PASS (WSL), mutation check PASS - on Windows and WSL (no numpy);
  paper numbers 86/86; decision time with AI p99 1.79 ms (WSL, synthetic KPIs); MANIFEST 72 files OK.

### Runs (user's go-ahead 14 Dec, night: "go ahead start the run")

- 23:32: pre-checks OK (AC power 98 %, sleep on AC = never, no restart pending; WSL 7.0 of 7.8 GB free,
  921 GB disk, 8 CPUs; no other campaign). Started `bash ai_smoke.sh` (2 x 10 s, seed 999).
  Plan: if it passes, `bash run.sh ai_collect` (16 runs, seeds 101-108).
- 23:49: **smoke test PASSED** (23:32-23:49): back-off applied as decided in 89/89 periods in both
  runs; 0 rule violations; decision p99 0.64 ms (explore) / 2.54 ms (ai). URLLC bits per symbol by
  back-off: 2 -> 7164, 4 -> 6378, 6 -> 5468, 8 -> 4340, 10 -> 3909 (the lever works).
  One 10 s run alone took about 7.5 min.
- 23:50: **ai_collect STARTED** (campaign pid 655 in WSL, 8 at a time, 16 runs, seeds 101-108).
  Each simulation about 95 MB at start; WSL 0.8 of 7.8 GB used. Hidden Windows helper
  `wsl.exe ... bash ~/prism_v22/keepalive.sh` (Windows pid 6024) keeps Ubuntu open until the
  campaign ends, then exits (log ~/prism_v22/keepalive.log). keep_awake.ps1 could not start in a
  background window (Windows blocks scripts there; not worked around) - not needed: sleep and
  hibernate on AC = never, lid on AC = do nothing. Laptop must stay plugged in.
- Next: when it ends -> `bash collect.sh`, then `ai_train.cmd` (Windows), check A0, then ask the user
  before `bash run.sh ai_eval`.
- User (15 Dec, just after midnight): 'yes start it straight away' = if A0 passes after ai_collect + training, start `bash run.sh ai_eval` without asking again. If A0 fails or a run fails: stop and report.
- 15 Dec 08:25 check: batch 1 done 04:56-05:26, **8/16 finished, all rc=0** (5.1-5.6 h each, slower
  than the 4 h guess); batch 2 at 65-73 s of 120. Finished runs: 1200 periods each, back-off used
  2/4/6/8/10 = 914/5684/902/1090/1010 periods (matches the 0.1/0.6/0.1/0.1/0.1 design), AI faults 0,
  rule violations 0 of 1200 periods, AI decision p99 <= 0.14 ms. Same seed gives the same random
  decision sequence in both scenarios (controller seed = 10007 + run seed; randomisation does not
  depend on the state, so this is valid). WSL 1.4 of 7.8 GB, largest sim 214 MB, on mains 98 %.
  Revised: ai_collect ends about 10:30-11:30; ai_eval (6 batches x ~5.5 h) ends about Wed 16 Dec
  night, possibly early Thu 17 Dec.
- 15 Dec 10:36: **ai_collect FINISHED, 16/16 rc=0** (5.1-5.6 h per run, campaign 10.8 h).
  `collect.sh`: 16 runs copied to `v2.2-combined/runs` (55 MB, with kpi_log.jsonl.gz).
- 10:38-10:40: `ai_train.cmd`: 67,792 examples (50,844 train / 16,948 held out = seeds 107, 108;
  6-8 do not exist yet). Back-off support 2/4/6/8/10 = 1352/8406/1374/1524/1492 -> all allowed.
  Held-out: all-slice AUC 0.926 (persistence 0.680); **URLLC AUC 0.737 (persistence 0.654) ->
  A0 PASSED** (>= 0.70); eMBB 0.978; MIoT 0.494 (only 2 violations, meaningless); per run predicted
  360 vs actual 358, correlation 0.58 (4 runs). Model-predicted violation rate: recorded actions
  2.13 % vs policy 1.59 % (URLLC 7.4 % -> 5.5 %). Policy on held-out URLLC periods: back-off 10 in
  82 %, 8 in 7 %, 6 in 6 %, 2 in 4 %, never 4; URLLC margin mean 2.2, eMBB 1.45. Best fixed back-off
  by the model: 10 (-> fixedbo_nr2 uses 10). Policy sha256 71bded810098fa54. Training 101 s.
- test_ai: 1 check failed (assumed back-off 4 = preliminary model only); replaced by a stricter exact
  check, recorded in AI_PREREG.md "Changes after the start". Then test_ai 16/16 (Windows + WSL),
  test_combined OK, ai_eval dry-run: no problems.
- 10:41: **ai_eval STARTED** (user approved in advance: "yes start it straight away"): 48 runs, 8 at
  a time, seeds 21-28, ai_nr2 / orch_nr2 / fixedbo_nr2 (back-off 10). Campaign pid 646; hidden
  keepalive wsl.exe Windows pid 10096. Expected end about Wed 16 Dec night / early Thu 17 Dec.
