# Gaps 1 and 2: results (17 December 2026)

Both come from `docs/GAPS_AND_FIXES.md`. They are diagnosis runs with 1–2 seeds, so the numbers are
descriptive: no significance test, no pass rule. The small result files are in `diagnostics/`.

## Gap 2: why unloaded URLLC is about 10× slower on 3 cells

**Answer so far: none of the three suspects tested is the main cause.** 3.5 GHz, downlink, 6.1 s,
2 seeds per test, 12 runs, all completed. Each test switches one suspect off.

| Test | What is switched off | Mean delay | Within 1 ms | Not delivered |
|---|---|---|---|---|
| `latency-1cell` | (one cell, for comparison) | 0.77 ms | 98.14 % | 0 % |
| `latency` | nothing (3 cells) | 7.59 ms | 62.69 % | 4.73 % |
| `diag-noho` | handovers | 18.84 ms | 44.47 % | 8.46 % |
| `diag-staticchan` | channel redraw every 100 ms | 7.38 ms | 67.72 % | 5.42 % |
| `diag-lowoutage` | fallback to LTE (threshold −5 → −15 dB) | 7.59 ms | 62.69 % | 4.73 % |
| `diag-all` | all three | 7.38 ms | 67.72 % | 5.42 % |

- **Fallback to LTE: ruled out.** There was no outage in any run (0 episodes), so the threshold was
  never used. That is why `diag-lowoutage` gives exactly the same output as `latency`.
- **Handovers: not the cause.** Without them the delay is 2.5 times longer. They help.
- **Channel redraw: not the main cause.** A frozen channel changes the mean very little and leaves
  only 3–4 cell changes per run, all that `NoAuto` also leaves. So `diag-all` gives exactly the same
  output as `diag-staticchan`.

Delays above 50 ms are counted as 50 ms, so the 3-cell means are lower bounds. "Within 1 ms" counts
undelivered packets as late.

### User by user (exploratory, not planned before the runs)

With the channel frozen, the delay sits in a few users. 13 of 18 are close to the one-cell users
(mean 0.83 ms, 92.79 % within 1 ms). The other 5 have 83.8 % of all late or undelivered packets: four
have mean delays of 19–33 ms for the whole run, and one receives nothing. With the channel redrawn,
only 1 of 18 stays fast, which would fit users taking turns in bad conditions (not checked).

URLLC spends 2.6–6.4 % of its airtime on retransmissions on 3 cells and 0.2 % on one cell.

Both point to poor radio links for some users, which fits interference between cells, the one
candidate in the gaps file that these runs did not test. **This is a hypothesis, not a finding.**
The test for it is the last one in the gaps file: the same 3 cells with the neighbours idle. It needs a
small simulator change, and so does logging the signal quality (SINR) of each user.

Recheck: `python3 diag_report.py --root ../../../v2.2-combined/diagnostics/gap2` and `diag_users.py`
with the same option, both in `v2-multi-cell/PRISM_v2/orchestrator/`.

## Gap 1: memory of the 3-cell run

**Only partly answered.** Two 10 s runs (3 cells, stress, 51 UEs, shared scheduler, seed 1):

| RLC buffer | Peak memory | Time on one core |
|---|---|---|
| 4096 kB | 333,004 kB (325 MB) | 5,916 s |
| 384 kB | 333,984 kB (326 MB) | 5,572 s |

- Neither run ran out of memory.
- **The test is too short to settle the gap.** The flash crowd starts at 40 s, so these runs cover the
  quiet phase only. The buffers never filled: both runs give identical traffic results, so this is no
  evidence that the smaller buffer saves nothing under load. Memory growth over 120 s was not measured.
- At this speed a full 120 s run takes at least 18–20 hours on one core (the flash crowd adds load).
- Next: the same measurement with the storyline compressed (`--eventScale`), so a short run includes
  the flash crowd.
