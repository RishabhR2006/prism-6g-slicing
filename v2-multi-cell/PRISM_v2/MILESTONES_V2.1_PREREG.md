# v2.1 milestone experiments: pre-registration

Written on 14 Dec 2026, before any of the runs below were started. The decision rules were not
changed after the results came in. Results are in `MILESTONES_V2.1.md`.

## Why

The December report left one negative milestone (M3: the forecast-driven orchestrator did not beat
the reactive one, 8 seeds) and five open gaps (proactive scaling, predictive admission R6b never
decisive in ns-3, no autonomous lifecycle, anomaly detection monitor-only, eMBB jitter target
unreachable with the packet-level metric). Each experiment below targets one of them. The 6G
PHY and mobility gaps are covered by the standards KPI campaign (`STANDARDS_5G_6G.md`).

## Set-up (shared)

- ns-3 `prism-slice-5g` (v2 module, single-cell v1 layout `--nCells=1`) driven by `ns3_bridge.py`.
- The 120 s scenario compressed 4× (`--eventScale=0.25`): tenant C 7.5–25 s, eMBB-1 flash crowd
  10–20 s (ramp 10–13.75 s), IoT storm 15–15.75 s, URLLC alarm burst 22.5–23 s. Runs last 31 s.
- Compression is itself the "faster ramps" fix the December report suggested for proactive
  scaling: the flash crowd ramps up in 3.75 s instead of 15 s.
- Runner: `orchestrator/milestone_campaign.py`. Report: `orchestrator/milestone_report.py`.
- **Metric for H1 and H4:** SLA violation rate per run, the same function as the v1.1 8-seed test
  (`compare_seeds.violation_rate`). It is the share of active slice-windows after the 1 s warm-up in
  which a slice missed throughput, latency or reliability.
- **Decision rule for H1 and H4 (same as v1.1):** policy A "improves" on policy B only if the 95 %
  Student-t interval of the paired difference A − B over the seeds lies entirely below zero.
  The exact two-sided Wilcoxon p-value is reported alongside but does not decide.

## Hypotheses and rules

**H1: M3 / proactive scaling under actuation lag** (experiment `lag`, stress, seeds 1–8)
Quota changes reach the RAN 300 ms (3 control periods) after they are computed. This models
E2/O1 reconfiguration delay; v2 applied them instantly. The forecast horizon is 300 ms, so the
forecast-driven orchestrator should provision ahead of the ramp while the reactive one lags it.
- Met if `orch` improves on `orch_reactive` by the rule above.
- Control (experiment `nolag`, the same runs without the delay): the expectation is no significant
  difference, as in v1.1. If the control also shows an improvement, the effect is attributed to
  the compressed timeline, not to the lag.

**H2: predictive admission (R6b) decisive** (experiment `flash`, in_contract, seeds 1–4)
Tenant C requests eMBB-2 at 12.5 s, inside the flash crowd, instead of at 7.5 s. Its guarantee fits
under R6 (167 + 53 ≤ 232 PRB). With the running slices sized by forecast demand, it should not.
- Met if, in at least 3 of 4 seeds, `orch` rejects the request with R6b (static_ok true,
  predictive_ok false) and `orch_reactive` admits it.
- Reported but not decisive: the violation rate of the three slices already running, 12.5–20 s,
  for each policy.

**H3: autonomous lifecycle** (experiment `autonomy`, both policies, seeds 1–8)
Tenant C sends no teardown requests. Its traffic stops at 25 s.
- Met if, in every run, the orchestrator itself deactivates eMBB-2 between 28.0 and 28.5 s (3 s
  idle threshold plus at most the reporting delay) and deallocates it 2 s later, with
  TS 28.531 operations and TS 28.532 deletion notifications, and no other slice is torn down.

**H4: anomaly alarms act on the network** (experiments `autonomy` vs `lag`, `orch_reactive`, seeds 1–8)
With the closed loop on, a confirmed demand_surge alarm raises the slice's margin at once and
switches on the admission guard R6c for 5 s; a service_drop alarm raises the margin.
- Met (detection wired to action) if alarms lead to logged margin_boost actions in every run.
- Benefit: `orch_reactive` with the loop improves on `orch_reactive` without it, by the rule
  above. Reported as met or not met.

**H5: eMBB jitter measured at frame level** (all runs, eMBB-1)
The 5 ms jitter target is a video target. A video decoder sees frame delay (frame generated →
last fragment received), not per-packet delay. The packet-level p99−p50 includes the queueing of
fragments of the same frame.
- Reported: the share of 100 ms windows in which eMBB-1 frame jitter (p99 − p50 of frame delays)
  is ≤ 5 ms, per policy and experiment.
- Met if ≥ 95 % of eMBB-1 windows are within 5 ms in the in_contract runs (`flash`, `orch`).

Whatever the outcome, every result is reported, including the ones that do not meet the rule.
