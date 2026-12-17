# PRISM v2.2: Ishaan's gap 4 (URLLC 99.999 % within 1 ms, rare long stalls), pre-registered

Written on 16 December 2026, before any `orch_um_nr2` or `orch_nr3` run on seeds 21–28. This file
goes to GitHub before the first run, so its date shows that the rules came first. Nothing below
may be changed after that; any later change is listed at the end with its reason.

## Why this test

`docs/GAPS_AND_FIXES.md`, gap 4: URLLC does not reach the 5G target of 99.999 % of packets within
1 ms, and v2.1 saw rare stalls of up to 288 ms. Ishaan proposed three fixes. This test tries the two
that the simulator already supports, each on its own, against the rule-based orchestrator:

| Variant | Switch | Ishaan's reasoning |
|---|---|---|
| `orch_um_nr2` | `--rlcAm=false`: unacknowledged-mode RLC | acknowledged-mode RLC retransmissions are a likely source of the stalls |
| `orch_nr3` | `--numerology=3`: 0.125 ms slots | halves the slot-based delays; gave 99.3 % within 1 ms in a short test |

The third fix, sending URLLC copies over both legs (PDCP duplication), is not tried: the module's
dual-connectivity PDCP (`McEnbPdcp`, `src/lte/model/mc-enb-pdcp.cc`) sends each packet over one leg
only (`perPckToLTE` steers a share of packets to LTE); it has no option to send copies over both. Uplink URLLC cannot reach 1 ms in this simulator either
way (no configured-grant uplink); this test measures the downlink URLLC slice, as all PRISM results do.

## What is already known (stated openly)

- The baseline is the `orch_nr2` runs of `ai_eval` (seeds 21–28), reused, not re-run. Their URLLC
  share within 1 ms is known: 99.98741 % (in_contract) and 99.82717 % (stress), with no packet
  delivered 100 ms or more late and 5 lost (stress). The 288 ms stall of v2.1 did not recur in them.
- The two variants have never been run at full length on these seeds; their results are unknown
  when this file is written.

## Design

| | |
|---|---|
| New runs | `orch_um_nr2` and `orch_nr3` on seeds 21–28, both scenarios: 32 runs. Everything else exactly as `orch_nr2`: the rules with forecasting, single cell, full 120 s storyline, no actuation lag, scenario lifecycle, 384 kB RLC buffer |
| Baseline | `orch_nr2`, the existing `ai_eval` runs, paired by seed |
| Command | `bash run.sh gap4`, then `bash collect.sh` (writes `GAP4_RESULTS.md`) |
| Report | `orchestrator/gap4_report.py` (written and tested before the runs) |
| Time | roughly 1–1.5 days with 8 simulations at once: the UM runs take about 5.3 hours each, like `orch_nr2`; the 0.125 ms runs have twice as many slots and have not been timed at full length |

A run that ends with an error is run again with the same seed; the report says so. No run is dropped.

## Tests and pass rules (each variant against the baseline)

"Late" = not delivered within 1 ms; lost packets count as late. Decision rule, as in v1.1 and
`ai_eval`: a variant "improves" in a scenario only if the 95 % Student-t interval of the paired
difference (variant minus baseline) over the 8 seeds lies entirely below zero. Fewer than 8 paired
seeds = incomplete, not judged.

| Test | Metric | Met if |
|---|---|---|
| G1 | URLLC packets late or lost, % per run | the variant improves in both scenarios ("partly" if in one) |
| G2 | the 5G target: share of all URLLC packets of the 8 runs delivered within 1 ms | at least 99.999 % in both scenarios |
| G3 | URLLC packets delivered 100 ms or more late, and packets lost | reported, no pass rule |
| G4 (no harm) | SLA violation rate (the v1.1 metric) and eMBB served throughput | violation rate not significantly worse (interval not entirely above zero) and the lower end of the eMBB throughput interval at least −2 %, in both scenarios |

**Verdict per variant**, in this order: incomplete if G1 is not judged; "harms the other services or
the SLA" if G4 is not met; "reaches the 5G target without harm" if G2 is met; "improves URLLC within
1 ms in both scenarios, but below the 5G target" if G1 is met; "in one scenario only" if G1 is partly
met; otherwise "no improvement". Gap 4 counts as fixed only by a "reaches the 5G target" verdict.

## Known limits

- `--rlcAm=false` switches every bearer to unacknowledged mode, not only URLLC. That is why G4
  checks eMBB and the SLA violation rate.
- 0.125 ms slots at 3.5 GHz are not allowed in today's 5G (a 6G-style profile, as in v2.1).
- One cell only. The 3-cell result (gap 3) is not addressed here.
- The two fixes are tested one at a time, not together.

## Changes after the start

- 17-18 December 2026: `bash run.sh gap4` was started on 17 December at 20:58 and stopped on
  18 December at 00:44 at the owner's request (only runs that would end by the next morning). No run had finished, so no
  gap 4 result was produced or looked at. The rules above are unchanged; if gap 4 is run later, all
  32 runs start again from the beginning.
