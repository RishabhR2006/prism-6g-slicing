# PRISM v2.2 AI decision-maker: design and pre-registered tests

Written on 14 December 2026, before any simulation with the AI. Nothing below may be changed after
the first `ai_collect` run starts. If something must change, the change and its reason are added
at the end of this file with a date, and the results are reported against both versions.

## In plain words

Up to v2.2, the orchestrator's decisions came from hand-written rules. AI only forecast demand,
and v1.1 showed that the forecasts did not reduce SLA misses. The review comment was right: the
orchestrator was rule-based.

In this version a learned policy makes the decisions every 100 ms:

- **How much radio each slice asks for** (its provisioning margin above measured demand). This
  replaces the hand-written "raise by 15 % after two bad periods, decay by 3 %" rule.
- **How strongly URLLC transmissions are protected** (the MCS back-off: a lower modulation and
  coding scheme for URLLC packets costs more radio symbols but makes decoding errors rarer). Until
  now this was fixed at 4 for every run. The simulator now accepts it from the orchestrator in
  every period.

The second decision targets the actual cause of the misses. In the 62 recorded v1/v1.1 runs, 96 %
of the orchestrator's SLA misses are URLLC latency misses. While URLLC is within its contract,
3 % of its windows miss, and those windows carry 2.6 times more HARQ retransmissions (radio
decoding errors) than the windows that pass. Demand forecasting cannot prevent such misses;
stronger link protection can, at a cost in radio capacity. Deciding when that cost is worth
paying is a trade-off a learned policy can make, and a fixed rule cannot.

The rules R1–R7 stay as a **safety shield**: they turn the AI's choices into quotas (floors,
guarantees in 5QI priority order, caps, gradual release), and they are audited in every period.
The AI cannot break a tenant's guarantee or another tenant's isolation, whatever it outputs. The
tests check this with deliberately extreme outputs.

## How the AI learns

1. **Data.** One example per slice per 100 ms period has three parts: what the orchestrator saw
   (the online KPI message), what reached the radio in the next period (quota and URLLC back-off),
   and what happened then (SLA violation, symbols used, served/offered). The simulator now also
   sends symbol use, HARQ retransmission share, unserved UE-slots, served rate and contract status
   online. The bridge logs every message (`kpi_log.jsonl`), so the training features are exactly
   what the controller sees.
2. **Outcome model.** An ensemble of 5 neural networks, each a 35-128-128-3 MLP trained on a
   different bootstrap resample. It predicts, from the state and a candidate action, the
   probability of an SLA violation in the next period, the symbol share and served/offered. The
   spread between the 5 networks measures how unsure the model is.
3. **Policy.** A 32-48-48-6 MLP maps the state to a margin and a preference over back-off levels.
   It is trained to maximise the model-predicted reward one period ahead:

   `r = −P(violation) − 1.0 × (ensemble spread of P) − 0.1 × URLLC symbol share − 0.001 × quota/12`

   The spread term keeps it where the data are (pessimism). The quota a margin leads to is
   computed as the orchestrator does (need = demand × margin + backlog term, clipped to floor/cap,
   rate limit R7). Interactions between slices are not modelled here; the real rules handle them
   at run time.
4. **Support.** A back-off level is allowed only if the training data have at least 500 URLLC
   periods with it. Margins are limited to 1.0–6.0; the rule's own values are 1.15–6.0.
5. **Run time.** Plain-Python inference inside the bridge (the simulator's Python has no numpy).
   Measured on this laptop with 4 active slices: the AI adds 1.1 ms; the whole decision takes
   1.8 ms at the 99th percentile (S1 needs ≤ 10 ms). If the policy ever outputs a non-finite
   number, that period falls back to the rule-based margin and the default back-off. The event is
   counted (`orchestrator.json` → `ai.faults`) and fails test A5.

Why one period ahead: the decision is taken again every 100 ms. URLLC's budget is 1 ms and eMBB's
10–100 ms, so an action shows mainly in the next period. Slower effects (backlog, forecasts) enter
through the state. In the literature this is a contextual bandit learned with a model.

## The preliminary model (already trained, not for evaluation)

`orchestrator/models/ai/` (copy: `models/ai_v0_preliminary/`) was trained on the 44 orchestrated
v1/v1.1 runs (186,384 examples; seeds 6, 7, 8 held out). Held-out results:

| | value |
|---|---|
| URLLC: next-period violation AUC | 0.799 (repeating the current period: 0.713) |
| all slices: AUC / average precision / base rate | 0.938 / 0.508 / 0.0118 |
| Brier score (lower is better) | 0.00682 vs 0.01166 for the base rate |
| violations per held-out run, predicted vs actual | 641 vs 600 over 10 runs, correlation 0.96 |
| model-predicted violation rate, recorded rule actions vs policy | 1.26 % vs 1.28 % |

The old runs only ever used back-off 4, so this model **cannot** change the URLLC protection. With
the margin as its only lever, even the AI's own model predicts no gain. This agrees with v1.1's
finding that provisioning changes do not reduce URLLC misses. The preliminary model shows that
the whole AI works end to end. It is not the AI to evaluate: `ai_eval` refuses to start with it.
The v1/v1.1 runs also used the 4 MB RLC buffer, not v2.2's 384 kB.

## Steps and seeds

| step | where | what | seeds |
|---|---|---|---|
| 0 (optional) | WSL `bash ai_smoke.sh` | two 10 s runs: ns-3 applies the back-off the AI sends | 999 |
| 1 | WSL `bash run.sh ai_collect` | 16 runs (`explore_nr2`, both scenarios): each period, each decision is randomised with probability 0.5 (margin log-uniform in [1, 6]; back-off uniform over {2, 4, 6, 8, 10}); otherwise the rule-based choice. The probabilities are logged | 101–108 |
| 2 | WSL `bash collect.sh` | copies the runs (with `kpi_log.jsonl.gz`) to `v2.2-combined/runs` | |
| 3 | Windows `ai_train.cmd` | trains on every orchestrated single-cell v2.2 run in `v2.2-combined/runs` (exploration runs, plus the core/extended runs if they exist); held out for validation: seeds 6, 7, 8, 107, 108. v1/v1.1 runs are not used | never 21–28 |
| 4 | WSL `bash run.sh ai_eval` | 48 runs: `ai_nr2` (AI), `orch_nr2` (rules), `fixedbo_nr2` (rules with the best fixed back-off by the model, chosen in step 3) | 21–28 |
| 5 | WSL `bash collect.sh` | writes `AI_RESULTS.md` (`orchestrator/ai_report.py`) | |

All runs: one cell, the 120 s scenario storyline, no actuation lag, numerology 2, `--bufferKb=384`.
`ai_eval` refuses to start in three cases: the policy was not trained on `ai_collect` data, the
training data contain seeds 21–28, or the A0 gate fails.

Fixed settings (`prism_ai/train.py` HYPER): ensemble 5, hidden 128, up to 60 epochs, batch 512,
learning rate 1e-3, weight decay 1e-4, early stopping after 8 epochs without improvement on the
held-out seeds; policy hidden 48, 40 epochs, learning rate 3e-3; λ = 1.0, β_sym = 0.1, β_quota = 0.001;
minimum support 500; random seed 7. Exploration probability 0.5; controller seed 10007 + run seed.

## Tests and pass rules

Metric for A1 and A3: `compare_seeds.violation_rate`, the share of active slice-windows after the
1 s warm-up in which a slice missed throughput, latency or reliability (the v1.1 and v2.2 metric).

Decision rule for A1–A3, the same as v1.1 and v2.2: in each scenario, A "improves" on B only if
the 95 % Student-t interval of the paired difference A − B over the 8 seeds lies entirely below
zero. The exact Wilcoxon p-value is reported but does not decide.

| test | question | pass rule |
|---|---|---|
| A0 | Does the outcome model predict URLLC misses on held-out seeds? | URLLC AUC ≥ 0.70 on the held-out seeds (6, 7, 8, 107, 108); otherwise `ai_eval` is not run and the AI is reported as not ready |
| A1 (primary) | Does the AI have fewer SLA violations than the rule-based orchestrator? | `ai_nr2` improves on `orch_nr2` in both scenarios (one scenario only = "partly met") |
| A2 | Does the AI reduce in-contract URLLC misses? | same rule on the in-contract URLLC window miss rate |
| A3 | Does the gain come from adapting, not from a better constant setting? | `ai_nr2` improves on `fixedbo_nr2` on the A1 metric in both scenarios |
| A4 | Does it cost eMBB throughput? | in both scenarios, the lower end of the 95 % interval of the relative change in eMBB served throughput (eMBB-1 + eMBB-2) ≥ −2 % |
| A5 | Is it safe and fast? | every `ai_nr2` run: 0 rule violations, 0 AI faults, decision time p99 ≤ 10 ms |

**Claims.** "The AI improves on the rule-based orchestrator" only if A1, A4 and A5 are met. "Its
gain comes from adapting URLLC protection" only if A3 is met as well. Every other outcome is
reported as it is: a partial result, no difference, or worse. If the AI is worse, that is reported
too.

## Known limits, stated before the results

- The effect of the URLLC back-off in this simulator is unknown until `ai_collect`. If it is small,
  the AI has no lever that matters, and A1 will fail. The report will say so.
- URLLC misses while the tenant exceeds its contract (the 90–92 s alarm burst, 43 Mbit/s against
  a contract cap) cannot be removed without breaking isolation. The shield keeps it that way.
- One-period-ahead objective; the policy-training quota formula ignores coupling between slices.
- New C++ code (the run-time back-off and the extra KPIs) is compiled (BUILD OK, 14 Dec 2026), but
  no simulation with it has run yet. Step 0 checks it in about half an hour. Without the new
  `PARAM` the simulator behaves as before: a control line without it restores `--urllcMcsBackoff`.
- Single cell only. Multi-cell AI and an O-RAN E2/xApp deployment are later work.

## Changes after the start

- 15 December 2026, 10:40 (after training, before `ai_eval`): one check in `test_ai.py`
  (`test_ai_mode_runs_the_loop`) assumed that the AI always sends back-off 4, which was true only for
  the preliminary model (the only level in the v1/v1.1 data). It failed with the trained model and
  was replaced by a stricter check: every control line carries exactly the back-off the AI decided.
  No change to the design, the data, the model, the seeds or the pass rules.
- Validation seeds: of 6, 7, 8, 107, 108 only 107 and 108 exist among the v2.2 runs (the `core` plan
  with seeds 6-8 has not been run), so A0 was computed on seeds 107 and 108 (4 runs), as the
  training command specifies.
- Interim looks, at the owner's request, read only: 15 December 2026, 21:25 (10 of 48 runs done)
  and 16 December 2026, about 09:30 (32 of 48 done: every `ai_nr2` and `orch_nr2` run). `ai_report.py`
  was printed to the screen; no file was written. Nothing was changed or stopped because of them:
  not the design, the model, the seeds, the runs or the pass rules.
- 16 December 2026, during `ai_eval` (no run affected): `ai_report.py` corrected in two places.
  (1) The A5 section listed at most 3 failing runs; it now lists every AI run in a table.
  (2) The conclusion could add "its gain comes from adapting the URLLC protection" when A1 and A3
  were met even if A4 or A5 were not; it now does so only if A1, A4, A5 and A3 are all met, as the
  Claims paragraph above says. The tests and their pass rules are unchanged. Two checks added to
  `test_ai.py` (class `Report`).
- 16 December 2026, 19:00: `ai_eval` finished (48 of 48 runs, all exit code 0). `collect.sh` wrote
  `AI_RESULTS.md`; the same report recomputed from the copies in `runs/` is identical. A1 partly met,
  A2 partly met, A3 not met, A4 met, A5 not met; conclusion: no claim that the AI improves on the
  rules. `COMBINED_RESULTS.md` S1 is now "not met" for the same reason as A5 (slowest decision p99
  11.17 ms, in an AI run; 0 problems in the 3GPP checks).
- Added after the results: `orchestrator/ai_explain.py` and `AI_EXPLORATORY.md`, an exploratory look
  at why the results came out as they did (misses by slice and KPI, misses by URLLC back-off, the
  fixed back-off against the rules, URLLC packets within 1 ms per run, decision time). It is not part
  of the tests and supports no claim.
