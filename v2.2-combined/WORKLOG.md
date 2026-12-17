# PRISM v2.2 (combined) work log

## Status (18 Dec 2026, 01:16): read this first after any loss of context

- **Owner's request 18 Dec ~00:53, in order:** (1) push what was done before gap 1 / gap 4 - DONE, 40f6b33
  pushed; (2) verify Ishaan's deck - DONE, 3 errors corrected locally (72ddef0); (3) zip with everything the
  guide asked for - DONE, Desktop `PRISM - AI-Driven Dynamic Network Slicing in 6G (final, 18 Dec 2026)`
  folder + .zip (71.2 MB, 1,265 files, tested); (4) organize the repo - DONE 01:24: v2.2 pushed (5ac82f4),
  PR #1 title/description corrected, deck-fix comment tagging @ishaanduddi (#issuecomment-7818845685, owner
  asked for it at ~01:23), PR #1 MERGED into main (merge commit a12bbe8, main = v2.2 files). Branches v2.2
  and docs/dec-2026-final-report kept and the About text left as is (owner said no).
- **01:32: owner asked for a repo folder with the final zip.** Owner chose: upload the zip with the worklet
  (contacts removed; worklet and Sep slides become public for the first time) and rebuild the zip first with
  the last README fixes. Done: Desktop folder + zip rebuilt (71.3 MB, sha256 c41b7f3d...; old 01:14 build in
  the Recycle Bin), `final_submission/` (zip + README.md) committed on main. Local repo now on branch main.

- **Nothing is running.** Gap 4 and the full-length gap 1 were started 17 Dec 20:58 and both STOPPED on
  18 Dec at the owner's request (gap 4 00:44: "dont do the gap 4"; gap 1 00:51: owner chose "Stop gap 1
  too" because it could not end by Friday morning). Neither produced a result.
  - Gap 4: no run finished. 8 partial orch_nr3 folders in `~/prism_v22/runs/*/orch_nr3/seed21-24` (kept;
    `run.sh gap4` restarts them from the beginning). Recorded in GAP4_PREREG.md "Changes after the start".
  - Gap 1 full: reached 5.5 of 120 s, ~310 MB (same as the 10 s runs). Partial output kept in
    `~/prism_v22/gap1_full/`. Alone it needs ~20-30 h; next to 8 gap 4 runs it ran ~4.5x slower (laptop:
    i5-1145G7, 4 cores x 2 threads, so 10 simulations on 8 threads hurt far more than 25 %).
  - Never use `stop.sh` while gap 1 runs: its last line kills every prism-slice simulator.
- Done before: ai_smoke, ai_collect 16, ai_eval 48, ai_reactive 16, gap 2 diagnosis 12, gap 1 two 10 s
  runs, all clean.
- **GitHub:** branch `v2.2` at 40f6b33 (pushed 18 Dec 00:56 on the owner's request: this WORKLOG,
  `gap1_memory.sh` full mode, GAP4_PREREG stop note). PR #1 open; results comment tagging @ishaanduddi
  (#issuecomment-7797746352). main at b210ec2 (Ishaan, 17 Dec: 17-slide deck).
- **Results so far:**
  - AI vs rules (`ai_eval`): no claim that the AI beats the rules (A3, A5 not met).
  - Milestone 8, AI vs reactive (`ai_reactive`): NOT met. Stress 1.49 % vs 1.70 %, 7 of 8 seeds, CI
    [-0.448, +0.036]; in contract no difference; URLLC misses under stress 3.37 % vs 4.00 % (significant);
    no eMBB cost.
  - Gap 2: cause of the 3-cell delay not found. LTE fallback, handovers and channel redraw are each not
    the main cause; interference untested (the simulator has no idle-neighbour option).
  - Gap 1: partly answered. 3 cells, 10 s: peak ~326 MB with either RLC buffer, but the runs end before
    the flash crowd (40 s), so the buffers never filled.
  - Comparison PDF (Desktop + docs/report): verdict v2.2 best of the three; AI not a proven win.
- **Gap 4 and gap 1 (both stopped 18 Dec, see above; can be run later only with the owner's go):**
  - Gap 4: `bash run.sh gap4` (32 runs: orch_um_nr2 and orch_nr3, seeds 21-28, both scenarios), then
    `bash collect.sh` -> GAP4_RESULTS.md. Rules already on GitHub (GAP4_PREREG.md, gap4_report.py).
  - Gap 1: `bash gap1_memory.sh full` (120 s, both buffers at once; tested on a fake simulator first),
    or a squeezed form (`--eventScale=0.25 --simTime=31`, not scripted). Run it ALONE: ~20-30 h full.
    Local change, not pushed; check MANIFEST before the next push.
- **Time estimates (given to the owner 17 Dec 20:51; the "together" line proved wrong, see 18 Dec 00:44)**,
  from measured wall times with 8 simulations at once
  (orch_nr2 4.9-5.7 h per run, reactive_nr2 5.1-6.5 h) and the gap 1 quiet-phase speed (3 cells, 10 s in
  5,572-5,916 s on one core):
  - Gap 4 alone: about 1-1.5 days. UM runs ~5.3-5.9 h each; the 0.125 ms runs were never timed at full
    length (twice as many slots), assumed 1-2x slower: (16 x 5.6 h + 16 x 6-12 h) / 8 = ~23-35 h.
  - Gap 1 alone: squeezed ~6-8 h (both buffers at once); full 120 s ~20-24 h (at least 18-20 h each).
  - Both together (10 simulations on 8 CPUs, ~25 % slower each): about 1.5-2 days; gap 1 ends inside that
    window. If run together: mark the gap 1 processes to be stopped first if memory runs out
    (oom_score_adj, no sudo needed), so gap 4 is not disturbed. WSL: 8 CPUs, 7 GB.
- **How to run in WSL:** `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu-22.04 -u oran -- bash /mnt/c/.../script.sh`
  with the script in a file (inline `bash -c` quoting breaks). NS3_ROOT must be `~/prism_v22/ns-3-mmwave-oran`
  (`~/ns-3-mmwave-oran` is the old September build). Progress/stop: `bash status.sh`, `bash stop.sh`.
- **Owner's rules:** plain language; push only when asked; no AI attribution anywhere in PRISM (commits,
  PRs, files); never put mentor phone numbers or emails anywhere (never upload Worklet_original.pptx or the
  backup bundle); ask before deleting, moving or replacing; start nothing unasked; stop only own processes;
  no sudo, no `-ExecutionPolicy Bypass`; keep this log and `Downloads\PRISM_v1.1\WORKLOG.md` updated,
  times from `date`.
- **Push approval of 17 Dec 21:10** (gap 1 + gap 4 results, tag @ishaanduddi) is void: both runs were stopped
  with no results. Any push needs a new go.
- **Open owner decisions:** skip gaps 3/6/7, the full 3-cell run and C1-C5 as
  future work?; GitHub setting "Keep my email addresses private" (unanswered); Yaswanth and Nakul must
  re-clone (history rewritten 14 Dec).

## Earlier status (16 Dec 2026, 19:15)

- **AI evaluation FINISHED** 16 Dec 19:00: `ai_eval` 48/48 runs rc=0 (campaign 32.3 h). `collect.sh`
  wrote `AI_RESULTS.md`, `COMBINED_RESULTS.md/.json` and copied 64 runs to `runs/` (201 MB).
  **A0 met (0.737), A1 partly, A2 partly, A3 NOT met, A4 met, A5 NOT met -> no claim that the AI
  improves on the rules.** S1 now "not met" (decision p99 11.17 ms in an AI run; 3GPP checks 0
  problems). C6 not met (57.6-59.9 %). Exploratory (not pre-registered): `AI_EXPLORATORY.md` from
  `orchestrator/ai_explain.py`.
- All unit tests pass in WSL without load (test_ai 18/18, autonomy 11, combined 12, slice_priorities
  16, ts28531 12, ns3_bridge / multicell_bridge / mutation_check PASS). MANIFEST-OK.
- PDF rebuilt with final results: Desktop `PRISM_v1.1_vs_v2.1_vs_v2.2.pdf/.docx` (5 pages; generator
  scratchpad `make_comparison3_final.js`).
- **Gap chain running** (`~/prism_v22/after_eval.sh`, pid 6653): gap 1 started 19:01; gap 2 follows.
  At the owner's request (video calls on the laptop) the chain and all its children are pinned to
  CPUs 0-1 (taskset; children inherit). Results do not depend on wall-clock speed (lockstep).
- Committed locally, NOT pushed (owner: push only when asked).
- Open decisions for the owner: skip gaps 3/4/6/7 + C1-C5 as future work? pre-register an AI vs
  reactive test (milestone 8)? push v2.2 to GitHub?

## Earlier status (14 Dec 2026)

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
- 18:27 (15 Dec): ai_eval check: 8/48 done, all rc=0 (5.5-5.6 h each, round 1 ended 16:19); round 2
  (seeds 23-24) at 54-62 of 120 s. Projected end about 8-10 pm Wed 16 Dec.
  User decision: do NOT push commit 1c51e71 (16 training runs + trained AI) yet; push only after the
  final ai_eval results are in (and then still only when the user says so).
- 21:25 (15 Dec): interim look at the user's request ("any failures? better than before?"). Read
  only (ai_report.py printed to screen, no file written); NOTHING changed (model, code, seeds, rules).
  10/48 runs done, all rc=0, no errors in logs; AI faults 0, rule violations 0.
  Interim A1 (violation rate %, AI vs rules): in_contract 1.211 vs 1.093 (3 seeds, AI better 1/3);
  stress 1.014 vs 1.309 (2 seeds, better 2/2). A2 URLLC in-contract miss %: 3.87 vs 3.81; 1.94 vs
  3.02. A4 eMBB +0.05 % / +0.14 %. All far too few seeds to decide.
  **A5 problem:** whole-decision p99 of the AI runs = 10.29, 10.01, 11.17 ms (in_contract 21-23) and
  9.14, 8.90 (stress 21-22); rule is "every ai_nr2 run p99 <= 10 ms", so A5 is already NOT met and
  cannot be recovered. AI part alone: mean ~3.5 ms, p99 7.1-8.4 ms (plain-Python networks with 8
  sims on 8 cores, load 8.0); rules p99 2.1-3.0 ms. Earlier checks missed this: ai_collect timed the
  explore mode (dice only, 0.06 ms) and the smoke test had only 2 sims running. Consequence under the
  pre-registered claims: "the AI improves on the rules" cannot be claimed in this campaign even if
  A1 passes. Campaign continues unchanged; the report will state this. A speed fix would need a new,
  separately pre-registered run (user's decision, after the results).
- 09:07 (16 Dec): 32/48 done, all rc=0 (all ai_nr2 + orch_nr2 runs complete; 16 fixedbo_nr2 left,
  round 5 running). Second interim look at the user's request, read only, nothing changed.
  A1 (8 seeds): in_contract 1.070 vs 1.061, diff +0.009 [-0.274, 0.292], 3/5 -> no significant
  difference; stress 1.489 vs 1.728, diff -0.239 [-0.365, -0.113], 7/1 -> improves (-14 % relative).
  A1 = partly met. A2: in_contract 3.432 vs 3.475 [-0.641, 0.556] n.s.; stress 3.373 vs 4.192,
  -0.819 [-1.270, -0.368], 7/1 -> improves (-20 % relative). A2 = partly met. A4 met (+0.07 %
  [-0.16, 0.29]; +0.02 % [-0.11, 0.14]). A5 NOT met: 0 rule violations and 0 faults in all 16 AI
  runs, but whole-decision p99 > 10 ms in 5/16 (in_contract 21-24: 10.29, 10.01, 11.17, 10.18;
  stress 24: 10.21). All 5 are in rounds 1-2 (daytime, laptop in use, rounds took 5.6 h); rounds 3-4
  (overnight, 5.25 h) all 7.2-8.7 ms. A3 pending (fixedbo runs end ~19:00).
- 09:40 (16 Dec): user: "dont make any compromises". Checks while round 5 runs (read only, nice 19):
  integrity of all 32 ai_nr2/orch_nr2 runs: rc 0, 1200 periods, 1190 windows each; AI back-off
  reached ns-3 exactly as decided in 1189/1189 periods in all 16 AI runs (AI used 2/6/8/10, never 4);
  every rules run used the default back-off 4 only; offered traffic identical between AI and rules
  for every seed (pairing valid). ns-3 waits for every control line (Exchange() blocks on getline),
  so CPU load cannot change any SLA number, only the measured decision time (A5).
  ai_report.py fixed (A5 table of every run; adaptation claim only if A1+A4+A5+A3, as the prereg
  says); 2 tests added (test_ai 18/18 on Windows); MANIFEST updated (sha256sum -c OK in WSL);
  disclosed in AI_PREREG "Changes after the start" with both interim looks. In WSL, test_ai gave
  17/18: the in-test speed check (p99 < 10 ms) failed at 282 ms because I ran it at nice 19 with all
  8 cores busy; rerun without load after the campaign.
- 10:02 (16 Dec): user approved: start gap 1 + gap 2 straight after ai_eval. gap1_memory.sh hardened
  (reads the last line of GNU time's file, so an out-of-memory stop of the 4 MB run no longer aborts
  the 384 kB run; records exit/signal). Chain ~/prism_v22/after_eval.sh started hidden (Windows pid
  5064, WSL bash pid 6653; it is also the keep-alive): waits for campaign pid 646, then gap 1 (two 10 s
  3-cell runs, one at a time), then gap 2 (kpi_campaign.py --out ~/prism_v22/diag --profiles 5g-fr1,
  tests latency latency-1cell diag-noho diag-staticchan diag-lowoutage diag-all, seeds 1 2 = 12 runs;
  workers = 70 % of free memory / gap-1 peak, 1-6), then diag_report.py -> ~/prism_v22/diag/DIAG_RESULTS.md.
  Log ~/prism_v22/after_eval.log.
  Comparison PDF for the user: OneDrive Desktop PRISM_v1.1_vs_v2.1_vs_v2.2.pdf/.docx (3 tables,
  5 pages; generator scratchpad make_comparison3_docx.js, Word export). Interim: A3 pending, to be
  rebuilt with the final results tonight. Note: the rules baseline orch_nr2 = orchestrator WITH
  forecasting (not the reactive one); milestone 8 worded accordingly.
- 10:18 (16 Dec): health check: 32/48 OK, 8 fixedbo runs at 47-59 s, no errors, no zombie/stopped
  processes, chain + keepalive + watcher alive, WSL 6.4 GB available, on mains 100 %.
  EXPLORATORY (not pre-registered; read only; scratchpad explain.py / explain2.py, to be added to the
  repo with the report): violating slice-windows summed over seeds 21-28, AI / rules:
  stress 505 / 586: URLLC 493/559 (lat 473/549, tput 29/20), MIoT 4/20; URLLC over-contract misses
  160/160 (untouched, as the shield intends); in-contract URLLC 333/399. Gain spread over 0-30 s,
  40-50 s and 100-120 s; worse in 10-20 s and 80-90 s.
  in_contract 363 / 360: URLLC 354/328 (tput 58/1, lat 324/328), MIoT 0/18, eMBB-1 6/11.
  The AI's URLLC throughput misses sit at back-off 2: in_contract 51 of 58 (4.61 % of back-off-2
  windows vs 0.00-0.11 % at 6/8/10; rules 1 in 9440); stress 25 of 29 (2.12 %). tput_ok = no stale
  bits left at window end or served >= 95 % GBR (slice-registry.cc), so at the least cautious MCS
  URLLC data is left waiting (likely more HARQ retransmissions). Candidate fix for a later,
  separately pre-registered version: model/penalise this miss type or bar back-off 2 for URLLC.
- 14:39 (16 Dec): progress check: 40/48 done, all rc=0, no failure lines. Last round running:
  fixedbo_nr2 seeds 25-28 (both scenarios) at 19-48 s of 120 s, 0 error lines, no zombie/stopped
  processes; chain (6653) + keepalive (675) alive; WSL 6.5 GB available. Expected end ~19:00-19:45.
- 15:52 (16 Dec): progress check: 40/48 done, all rc=0; last 8 fixedbo runs at 50-65 s of 120 s,
  0 error lines, no zombie/stopped processes; WSL 6.2 GB available. Expected end ~18:30-19:30.
- 16:05 (16 Dec): user asked about the other gaps. Status given: gap 1 + 2 run automatically tonight
  (approved); gap 3 partly (per-period URLLC back-off used by the AI, 1 cell only; delay split and
  mini-slot reservation need C++); gap 4 not run (UM RLC / numerology 3 switches exist); gap 5 tested
  (final tonight); gap 6 first check from the 16 ai_collect runs (COMBINED_RESULTS.md, 15 Dec):
  C6 not met, 57.6 % / 58.7 % within 5 ms (p99 frame delay now ~105-119 ms instead of ~1 s), to be
  re-judged on all runs tonight; fix = oldest-frame-first scheduling (C++); gap 7 not started.
  v2.2 combined tests C1-C5 + E1 (64 runs, ~2 days at 8 workers) never run. No C++/ns-3 source edits in
  WSL until the gap chain ends (a source change could trigger a rebuild mid-chain).
- 16:15 (16 Dec): user asked which leftover gaps are valid / skippable. Advice: all 7 are real
  measurements, but no unticked milestone depends on gaps 3, 4, 6, 7 or C1-C5 (milestones: 10 done,
  8 partly, 11 tonight). Keep 1 + 2 (queued tonight, cheap; 2 may hide a setup bug). Gap 4 optional
  (no code). Skip 3, 6, 7, the full 3-cell campaign and C1-C5 as stated limitations / future work.
  Jitter is not in the SLA metric (throughput, latency, reliability only). Suggested instead: a
  pre-registered AI vs reactive (orch_reactive) test on seeds 21-28 (16 runs, ~11 h) for milestone 8.
  Awaiting the user's decision.
- 17:09 (16 Dec): health check: 40/48 done, no failure lines; last 8 fixedbo runs at 67-88 s of 120 s,
  0 error lines, no zombie/stopped processes; chain + keepalive alive; WSL 6.1 GB available; battery
  100 % on AC. Middle of the storyline is the slow part; expected end revised to ~19:00-20:00.
- 19:00 (16 Dec): **ai_eval finished**, 48/48 rc=0 (watcher besg2r30b exit 0). Last round 4.97-5.37 h
  per run. `collect.sh` (WSL): AI_RESULTS.md, COMBINED_RESULTS.md/.json, 64 runs copied (201 MB).
  FINAL: A1 partly (in_contract 1.070 vs 1.061 [-0.274, 0.292]; stress 1.489 vs 1.728
  [-0.365, -0.113], 7/1); A2 partly (stress 3.373 vs 4.192 [-1.270, -0.368]); **A3 not met**
  (AI vs fixedbo: in_contract 1.070 vs 0.958 [-0.310, 0.534] 2/6; stress 1.489 vs 1.536
  [-0.239, 0.145] 5/2); A4 met (+0.07 %, +0.02 %); A5 not met (5/16 runs p99 > 10 ms, max 11.17;
  0 rule violations, 0 AI faults). Conclusion: no claim. S1 not met (decision p99 11.17 ms > 10;
  704 TS 28.531 ops, 1280 notifications, 0 problems). C6 not met. Rule audit 64 runs, 76,800
  periods, 0 violations. AI_RESULTS.md recomputed from the repo copies: identical.
- 19:05: `orchestrator/ai_explain.py` (new, exploratory) -> `AI_EXPLORATORY.md` (identical from the
  repo copies). E1 fixedbo vs rules: violation rate in_contract -0.103 [-0.353, +0.147] 6/2, stress
  -0.192 [-0.431, +0.048] 6/2; in-contract URLLC miss rate stress -1.164 [-1.672, -0.656] 8/0.
  E2: fixedbo stress URLLC 495 (tput 91, lat 441, rel 30); E3: fixedbo tput misses 0.38 % / 0.96 %
  at back-off 10; E4: fixedbo stress seed26 only 92.725 % URLLC packets within 1 ms (AI same seed
  99.748 %); E5: AI part p99 5.83-8.37 ms, whole period 7.17-11.17 ms; rules 1.27-3.24 ms.
  MANIFEST updated (ai_explain.py) -> MANIFEST-OK. AI_PREREG "Changes after the start" + README
  status updated; docs/GAPS_AND_FIXES.md: "Update, 16 December 2026" table appended.
- 19:05: unit tests in WSL without load: all pass (see status).
- 19:06: owner asked to keep the laptop usable for Google Meet + YouTube: chain pid 6653 and its
  children (gap1 bash 9890, time 9902, ns-3 9903) pinned to CPUs 0-1 with `taskset -a -p -c 0,1`
  (mask 3); later children inherit.
- 19:08: final PDF/DOCX on the Desktop (replaced the 10:02 interim copies, both mine), 5 pages,
  producer Microsoft Word, no interim/pending wording left.
- 19:12 (16 Dec): owner asked to push everything and tag Ishaan: privacy scan of the 2 local commits
  (no emails, phone numbers or private files; largest file 2.3 MB), `git push origin v2.2`
  (e3abd88..c6060a8), verified on GitHub; results comment on PR #1 tagging @ishaanduddi
  (issuecomment-7772740702).
- 19:16: comparison PDF colour-coded at the owner's request (v1.1 blue 2F5597, v2.1 purple 7030A0,
  v2.2 teal 00695C; version names coloured throughout; final verdict box in v2.2 teal: "v2.2 is the
  best of the three versions", with its limits). Upload rows updated (v2.2 raw results now on GitHub).
  Pages rendered with the Windows PDF API and checked by eye. Desktop copy says "v1.1 (yours)";
  repository copy `docs/report/PRISM_v1.1_vs_v2.1_vs_v2.2.pdf` uses neutral wording ("v1.1
  (submitted)", "at the owner's request"). Generator: scratchpad make_comparison3_colour.js
  (built from make_comparison3_final.js by colourize.py).
- 19:17: PR #1 comment edited to link the comparison PDF; PDF opened for the owner in Chrome.
  (Times of the two entries above corrected to 19:12 / 19:16.)
- 19:19: owner: no green/red cells; mark only the last column where the latest version is best. Done
  (scratchpad bestcol.py -> make_comparison3_best.js): no cell fills except the last column, light
  teal where v2.2 is best or joint best (results: 8 rows; flaws: 6 rows); last columns renamed
  "Best" / "Best on this point" and the flaws table now names the best version per point. Desktop
  and docs/report copies replaced (5 pages each, checked by eye).
- 19:20: PR #1 title and description updated (owner: "do whatever you can until 10 pm"): status,
  AI results table, links to AI_RESULTS / AI_EXPLORATORY / COMBINED_RESULTS / comparison PDF; the
  combined C1-C5 / E1 part marked as prepared, not run. Owner then asked to push: pushed.
- 19:23 (16 Dec): milestone-8 test PREPARED, not run (owner: "do whatever you can until 10 pm"):
  `AI_REACTIVE_PREREG.md` (R1 SLA violation rate, R2 in-contract URLLC misses, R3 eMBB no harm;
  AI arm = the ai_eval ai_nr2 runs, reused and disclosed); config `reactive_nr2` (= orch_nr2 with
  policy orch_reactive), plan `ai_reactive` (32 jobs, 16 done, 16 to run), `ai_reactive_report.py`,
  run.sh / collect.sh support, 3 new checks in test_ai.py (21/21 OK on Windows and in WSL),
  test_combined OK, dry run lists 16 reactive runs to do, report says "incomplete" now.
  MANIFEST-OK. Not started: CPU kept free for the owner's video calls; needs ~11 h on 8 workers.
- 19:28: (times of the three entries above corrected to the commit times 19:19 / 19:20 / 19:23.)
  Gap 4 test PREPARED, not run: `GAP4_PREREG.md` (G1 URLLC late-or-lost vs the rules, G2 the 99.999 %
  target, G3 stalls >= 100 ms reported, G4 no harm to SLA rate / eMBB); configs `orch_um_nr2`
  (= orch_nr2 + --rlcAm=false) and `orch_nr3` on seeds 21-28, baseline = the ai_eval orch_nr2 runs
  (reused, disclosed); plan `gap4` (48 jobs, 16 done, 32 to run); `gap4_report.py`; run.sh /
  collect.sh support; test_ai 25/25 OK on Windows and in WSL (a mocked run checks that only the UM
  runs get --rlcAm=false). PDCP duplication checked in the ns-3 source: McEnbPdcp sends each packet
  over one leg only, so that fix cannot be tried. Not started (CPU kept free; roughly 1-1.5 days).
- 21:20: owner: start the AI-vs-reactive runs (`bash run.sh ai_reactive`) only when they say they are
  done for the night; start nothing until then. Gap 1 run 1 (4096 kB) finished 20:40: 5916 s, peak
  333,004 kB (no out-of-memory); run 2 (384 kB) running. Gap 2 would have started by itself after
  gap 1, so the chain (pid 6653) is PAUSED (SIGSTOP; resume with `kill -CONT 6653`); the gap 1 run
  itself continues. Plan when the owner says go: start ai_reactive, then resume the chain.
- 21:23: owner confirmed: when fully done with video calls, run gap 2 together with ai_reactive.
  Steps on "go": `bash run.sh ai_reactive` (8 workers), then lift the 2-CPU limit on the chain
  (`taskset -a -p -c 0-7 6653`) and resume it (`kill -CONT 6653`) so gap 2 starts on all cores.
- 22:17: gap 1 DONE (both runs clean, no errors): 3 cells, 10 s, stress: 4096 kB buffer peak
  333,004 kB in 5916 s; 384 kB buffer peak 333,984 kB in 5572 s (results ~/prism_v22/gap1_memory).
  The buffer makes no difference to peak memory at 10 s; growth over a full 120 s run not measured.
  FOUND before gap 2 started: the chain does not set NS3_ROOT, so its gap 2 step would have used the
  OLD September build in ~/ns-3-mmwave-oran (sources differ from the repo in 7 files), not the v2.2
  build in ~/prism_v22/ns-3-mmwave-oran. Gap 2 never ran. Owner asked to restart the laptop: the
  paused chain will end with it, which is fine. Gap 2 on "go", run by hand with the right build:
  cd <repo>/v2-multi-cell/PRISM_v2/orchestrator && NS3_ROOT=~/prism_v22/ns-3-mmwave-oran python3
  kpi_campaign.py --out ~/prism_v22/diag --profiles 5g-fr1 --tests latency latency-1cell diag-noho
  diag-staticchan diag-lowoutage diag-all --workers W ; then diag_report.py --root ~/prism_v22/diag.

## 17 December 2026
- 00:23: owner said go after restarting the laptop. STARTED together, in one hidden wsl.exe that also
  keeps WSL alive (script ~/prism_v22/night_run.sh, log ~/prism_v22/night_run.log):
  (1) `run.sh ai_reactive`, 16 reactive_nr2 runs, 8 at a time, pid 676; the rules were on GitHub
  first (30a9827, 16 Dec 19:23); (2) gap 2 diagnosis, 12 runs, 6 at a time, from the code copy with
  NS3_ROOT = the v2.2 build (results ~/prism_v22/diag, report DIAG_RESULTS.md).
- 00:25: start verified: 14 simulations, all on the v2.2 build and all 8 CPUs, 0 error lines, 6.7 GB
  free. reactive_nr2 compared with orch_nr2 at t = 0.1, 0.2 and 0.5 s (seeds 21 and 23, both
  scenarios): 1 of 63 fields differs, the eMBB-1 quota that the forecast reserves (0 without
  forecasting); traffic and radio values identical. Runs share the CPU with gap 2, so decision
  times of these 16 runs are not comparable with ai_eval (R1-R3 do not use them; the simulator
  waits for each decision, so results do not depend on CPU load).
- Next: gap 2 report, then `bash collect.sh` -> AI_REACTIVE_RESULTS.md; update GAPS_AND_FIXES and
  README; then push (see next entry).
- 00:52: owner: when both jobs are done, push everything to GitHub and tag Ishaan (comment on PR #1).
  Before the push: results recomputed from the repo copies, tests, privacy scan, MANIFEST.
- 02:21: gap 2 DONE, 12 of 12 runs rc=0. Checked by 02:25: the settings reached the simulator (meta.json), 0
  error lines; `diag-lowoutage` = `latency` and `diag-all` = `diag-staticchan` byte for byte, explained
  by 0 outages and 3-4 cell changes. An independent recomputation from kpi.json gives the same table.
  Result: LTE fallback, handovers and channel redraw are each not the main cause; interference not tested.
  Gap 1 caveat found while writing up: the 10 s runs end before the flash crowd (40 s), so the buffers
  never filled and gap 1 is only partly answered.
  New: GAPS_1_2_RESULTS.md, diagnostics/ (small files), orchestrator/diag_users.py (exploratory),
  GAPS_AND_FIXES.md "Update, 17 December". Local, not committed: goes out with the ai_reactive results.
  ai_reactive still running, now with the CPU to itself.
- 12:09: ai_reactive DONE, 16 of 16 runs rc=0, all reached 120 s, 0 error lines; nothing re-run, so
  "Changes after the start" in AI_REACTIVE_PREREG.md stays "None". `collect.sh` wrote
  AI_REACTIVE_RESULTS.md and copied the runs (AI_RESULTS.md regenerated byte for byte unchanged;
  COMBINED_RESULTS now counts 80 runs: 0 standards problems, 0 rule violations, max decision p99
  still 11.17 ms). Rechecked: the report regenerated from the repository copies is identical, and an
  independent recomputation (own parsing, own t-interval) gives the same per-seed values exactly.
  RESULT: R1 not met (stress 1.49 % vs 1.70 %, 7 of 8 seeds, CI [-0.448, +0.036]; in contract no
  difference), R2 partly met (stress URLLC misses 3.37 % vs 4.00 %, significant), R3 met.
  MILESTONE 8: NOT MET. Exploratory, not pre-registered: orch_nr2 vs reactive_nr2 no significant
  difference either (same as v1.1).
- 12:15: comparison PDF updated (milestone 8 "Not met", AI vs reactive row, gaps 1/2, 80 runs; verdict
  unchanged: v2.2 best of the three, AI not a proven win), 5 pages checked visually; GitHub copy in
  docs/report, owner's copy on the Desktop. READMEs and GAPS_AND_FIXES updated.
- 12:17: PUSHED v2.2 at b8c4810 (owner's pre-approval of 00:52), verified on GitHub. Before the push: 25 + 12
  unit tests OK (Windows and WSL), MANIFEST-OK, privacy scan clean (no emails, phone numbers or AI
  mentions; commit without attribution). PR #1 description updated (milestone 8 section) and a
  results comment tagging Ishaan posted (#issuecomment-7797746352). All simulations finished; the
  keep-alive WSL process exited by itself. This entry is local (goes out with the next push, which
  needs the owner's go). Open: gap 4 runs (32, ~1-1.5 days) need the owner's go; gap 2 interference
  test needs a simulator option; gap 1 re-run with --eventScale.
- 20:51: owner asked how long gaps 1 and 4 would take, and asked to keep this log current so it can be
  used for context. Estimates in the Status block (top), from the measured run times. No full-length
  0.125 ms timing exists anywhere: the only one is a 2 s, 3-cell test from September
  (`~/prism_v2/tests/t2/orch_num3`, 3,147 s) whose normal-slot partner crashed (rc -6), so there is no
  clean speed ratio. Status block rewritten as the single starting point. Nothing started.
- ~20:53: owner: "Go ahead do gap1 and gap 4 together". Pre-checks: no campaign alive, 912 GB disk free,
  6.8 GB memory free, on the charger, sleep and hibernate on AC = never; gap 4 dry run = 32 to run, 16
  orch_nr2 baselines present; orch_um_nr2 passes --rlcAm=false. gap1_memory.sh: new `full` mode (120 s,
  both buffers at once, rss.txt every 5 min, oom_score_adj 1000), first draft had a bug (pid taken inside
  a sub-shell, so no exit code), fixed before any use; tested in WSL on a fake simulator (exit codes,
  failed run, sampling, short mode) before starting.
- 20:58: STARTED via hidden `wsl.exe ... bash ~/prism_v22/gap14_run.sh` (Windows pid 16760). Gap 4 campaign
  pid 660; gap 1 started 20:58:51. 21:00 verified: 10 simulators on the v2.2 build (8 x orch_nr3 numerology 3,
  2 x 3-cell gap 1 with oom 1000), selftest 25 OK, 0 error lines, 6.1 GB free.
- 21:01: watcher started (ends on gap 1 end, ALL DONE, a failed run or the campaign vanishing). Status block updated.
- 21:10: owner: "push to github when done and tag ishaan". Pre-approval for ONE push of the gap 1 + gap 4
  results once both are finished and checked (collect.sh, independent recompute, tests, MANIFEST, privacy
  scan, no attribution), plus a PR #1 comment tagging @ishaanduddi. If a run fails or a result looks
  wrong: hold the push and tell the owner first. Later pushes need a new go.
- 18 Dec ~00:42: owner: "do only the runs tht will finish by tomorrow morning, dont do the gap 4".
  00:44: GAP 4 STOPPED (campaign pid 660 and its 16 worker/simulator processes, by pid; stop.sh NOT used
  because its last line kills every prism-slice simulator, gap 1 included). No gap 4 run had finished
  (8 orch_nr3 runs at ~3.8 h of ~10+ h); 8 partial folders left in ~/prism_v22/runs/*/orch_nr3/seed21-24
  (not deleted; run.sh would restart them from the beginning). Gap 4 = not run; no result seen.
  Gap 1 full kept running (sims 701, 706 alive). Lesson: sharing 8 logical CPUs (4 cores x 2 threads,
  i5-1145G7) with 8 gap 4 runs made gap 1 ~4.5x slower (5.1 sim-s in 3.4 h). Alone now ~650-800 s per
  sim-s (16 Dec: ~550): remaining 114 sim-s -> about 20-30 h, i.e. Fri ~21:00 to Sat ~07:00.
- 00:50: asked the owner whether "tomorrow morning" allows that, or to switch to the squeezed version
  (--eventScale=0.25, 31 s, ~6-8 h) or stop gap 1 too. Watcher stopped (it would have fired on the gap 4 stop).
- 00:51: owner chose "Stop gap 1 too". Stopped by pid: launcher 629, gap 1 script 690, its time/sleep
  processes 699 704 2683, simulators 701 706. Last memory samples: 309,496 kB (4096 kB buffer, 5.4 s) and
  309,920 kB (384 kB buffer, 5.5 s). No PRISM process left; hidden wsl.exe 16760 exited; no wsl.exe running.
  Partial output kept in ~/prism_v22/gap1_full. gap14_run.log has no end lines (killed).
- 00:52: GAP4_PREREG.md "Changes after the start" now records the start and stop (no run finished, no
  result seen). gap1_memory.sh header corrected (stopped after 4 h; ~20-30 h alone). Status block
  rewritten. No push: the 21:10 approval was for results that do not exist.
- ~00:53: owner: push what was done before gap 1 / gap 4, verify Ishaan's deck, make the zip with everything
  the guide asked for, then organize the repo completely.
- 00:56: pushed 40f6b33 (WORKLOG, gap1_memory.sh, GAP4_PREREG.md); privacy/AI scan clean, MANIFEST-OK,
  test_ai and test_combined OK. Local = origin = API.
- Deck check (Ishaan's 17-slide deck on main b210ec2; slides 12-17 changed, 1-11 as checked 14 Dec): slides
  12, 13, 14, 16, 17 match MILESTONES_V2.1 / AI_RESULTS / IMT_COMPLIANCE. Three errors corrected: slide 13
  "rules: about 1 ms" -> "1.3-3.2 ms" (orchestrator.json p99 of orch_nr2/fixedbo_nr2); slide 13 notes and
  slide 15 said milestone 8 "partly" -> "not met" with the AI_REACTIVE numbers. Rendered slides 12-17 in
  PowerPoint, no overflow. 01:00: merged main into v2.2 locally (d23a989, README conflict: kept v2.2 status with
  "17-slide"), deck fix 72ddef0.
- Repo wording: README layout line (v2.2 "not run yet") and GAPS_AND_FIXES header fixed (cb44c2a); README
  status said v2.2 "tests the v2.1 features ... run on 16-17 Dec": the 80 runs were the AI evaluation on
  14-17 Dec and C1-C5 were never run - corrected (5d48230). Paper scripts also find runs in a submission
  folder's 3_Data (5abe591); repo check still 86 of 86.
- 01:14: submission folder + zip on the Desktop (new name; the 12 Dec folder and zips untouched): 1 paper
  (unchanged), 2 code (266 files, no run data), 3 data (v1, v1.1, v2.2 80 runs, gap diagnostics; v2.1 raw
  runs never in the repo), 4 deck .pptx + PDF (PowerPoint export, 17 pages), 5 figures, 6 sanitized worklet
  + Milestone_Status.md (v2.1/v2.2 evidence; milestone 8 tested three times, not met), 7 reports (v1, v1.1,
  v2.1, v2.2, Dec report, comparison PDF, GAPS_AND_FIXES). Checks: scan inside every file/zip/pptx/docx: 0 AI
  mentions, 0 phone numbers, no mentor e-mail (only team college e-mails in the paper and ns-3 authors in
  code headers; old Sep deck has Ishaan's e-mail mistyped u4sce, left as is), no Worklet_original;
  verify_paper_numbers 86/86 and make_figures byte-identical from inside the folder; MANIFEST-OK; test_ai,
  test_combined OK. Zip 71.2 MB, 1,265 files, testzip OK, every file byte-identical to the folder.
- 01:19: repo organization, local only: README rewritten around one table for v1 / v1.1 / v2 + v2.1 / v2.2
  (v2.1 and v2.2 sections, numbers from MILESTONES_V2.1, IMT_COMPLIANCE, AI_RESULTS, AI_REACTIVE_RESULTS;
  layout, tests, limits), v2.2 README "64 runs" -> 80 (e27d30e). Tests without ns-3 OK (test_autonomy,
  test_ts28531, test_ai, test_combined; test_multicell_bridge needs Linux mkfifo). Scan of everything
  unpushed clean ("OpenAi" hit = OpenAirInterface in the study guide). Found: v1-single-cell/.cat is an early
  LSTM chart PNG with a broken name (not a duplicate); v1-single-cell/.gitignore is empty. Asking the owner
  about: push, PR #1 text, merge into main, deleting v2.2 + docs/dec-2026-final-report, About text, the two
  stray files, a PR comment tagging Ishaan.
- 01:23: owner's answers: YES push + fix PR #1 text, YES merge PR #1 into main, YES rename .cat / delete the
  empty .gitignore; NO branch deletion, NO About-text change, NO comment tagging Ishaan. Done locally:
  cccbe01 (.cat -> v1-single-cell/ml_study/models/lstm_results_earlier_run.png, empty .gitignore removed; no
  file referred to either). Next: push v2.2, update PR #1 title/description, merge (merge commit, branches kept).
- 01:24: pushed v2.2 (40f6b33..5ac82f4; local = origin = API). PR #1 title -> "v2.2: learned AI decision-maker
  (80 runs), milestone 8 test, gaps 1-2, final deck and README"; description: status 18 Dec, new "18 Dec" section,
  "What v2.2 is" no longer claims the v2.1 re-test ran. Owner then asked to comment the deck fixes and tag
  Ishaan: posted the draft the owner saw + file/commit pointer (#issuecomment-7818845685). PR MERGEABLE/CLEAN,
  main not protected, main fully inside v2.2 -> merged with a merge commit at 01:24 (a12bbe8); main and v2.2
  have identical files; README links on main all resolve. 01:24: worklogs and notes updated.
- 18 Dec, after 01:24: owner: "Add a new folder in the repo which contains the final version zip file". Asked
  (repo is public): worklet inside the zip OK -> yes, as is; rebuild the zip with the final README fixes first
  -> yes. Local repo moved to main (old local main was a stale pointer, fast-forwarded to origin/main a12bbe8;
  c624208 cherry-picked as 0ee93fb). README layout: final_submission/ added, the v2.2 line corrected (it said
  "v2.1 features ... run 15-17 Dec"); .gitignore allows final_submission/*.zip; .gitattributes marks zip, pdf,
  pptx, docx binary (55238c0, no file showed as changed). Build script now writes the 2_Code README note
  itself. Rebuilt folder vs the 01:14 build: only 2_Code/README.md, both v2.2 READMEs, the PDF (re-export, text
  identical), the empty .gitignore gone and the LSTM png added; 1,260 files identical. Scan: 0 AI, 0 phone,
  same e-mails (team in the paper, ns-3 authors), no Worklet_original; 86/86 inside the folder; MANIFEST-OK;
  4 test files OK. Zip 71,346,782 bytes, 1,265 files, testzip OK, all files identical. 01:32: old build to
  Recycle Bin; zip copied to final_submission/ (same sha256) with a README.md.
