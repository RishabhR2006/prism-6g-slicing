# -*- coding: utf-8 -*-
"""PRISM study guide — Part 2b: methodology, the system itself, results, glossary, viva."""
from guide_part1 import H1, H2, H3, P, B, N, T, NOTE, KEY, CODE

PART2B = [
    # ──────────────────────────────────────────────── 22
    H2("22. Simulation methodology"),
    H3("22.1 What ns-3 is"),
    P("**ns-3** is a discrete-event network simulator: instead of advancing time smoothly, it keeps a "
      "queue of future events (this packet arrives, that timer fires) and jumps from one to the next. "
      "Nothing is approximated away — every packet, every retransmission and every scheduling decision "
      "is executed as code."),
    P("We use **ns-3-mmwave-oran** (ns-3.38 with the NYU/Padova mmWave module and the O-RAN extensions "
      "used by the ns-O-RAN community), which adds 5G NR PHY/MAC, EN-DC and the 3GPP TR 38.901 channel "
      "model. Our own code sits in three places: a scenario that builds the network and traffic, a "
      "slice-aware MAC scheduler that replaces the stock one, and a registry that measures everything."),
    H3("22.2 Reproducibility discipline"),
    B("**Seeds and streams.** Every random element draws from a seeded generator; a run is identified "
      "by its seed. Different seeds = different radio conditions and traffic realisations, which is why "
      "results are reported over several seeds rather than one lucky run.",
      "**Byte-identical reruns.** Running the same configuration twice produces identical output files. "
      "We verify this by hashing the results; it proves the measurement chain has no hidden randomness.",
      "**Version fingerprints.** Each run records the binary's SHA-256, the scenario settings and the "
      "machine, so a number can always be traced to the exact code that produced it.",
      "**A/B discipline.** Every change to the scheduler was tested with the change on and off, same "
      "seed, and kept only if it improved the measured outcome without harming another slice."),
    H3("22.3 Why it is so slow — the cost model"),
    T(["Work item", "Per simulated second (3 cells, 51 UEs)"],
      ["Scheduling decisions", "4,000 slots × 3 cells = 12,000"],
      ["Packets carried", "≈ 180,000 (URLLC alone is 20,000 per cell)"],
      ["Radio links re-evaluated", "51 UEs × 3 cells = 153, refreshed every 100 ms"],
      ["Receptions computed", "every transmission is evaluated at every UE for interference"],
      ["AI control steps", "10 per second × 3 cells"]),
    P("Measured cost on the test laptops: roughly **1,000 seconds of computer time per simulated "
      "second** with several runs in parallel — about 40 hours for one 120-second experiment. "
      "22 experiments therefore take days, not hours. This is inherent to packet-level radio "
      "simulation, not a defect."),

    # ──────────────────────────────────────────────── 23
    H2("23. PRISM in technical detail"),
    H3("23.1 Components"),
    T(["Component", "Where it runs", "Responsibility"],
      ["Scenario", "ns-3 (C++)", "Builds cells, UEs, traffic, mobility; collects KPIs every 100 ms; "
       "writes the result files."],
      ["Slice registry", "ns-3 (C++)", "Slice catalogue, UE→slice map, per-window accounting, the "
       "contract policer, per-cell bookkeeping."],
      ["Slice-aware MAC scheduler", "ns-3 (C++)", "Turns quotas into actual symbol allocations every "
       "0.25 ms; implements the delay-critical and uplink-first behaviours."],
      ["Bridge", "Python", "Carries KPIs out and quotas back over two FIFOs, once per 100 ms."],
      ["Orchestrator", "Python", "Lifecycle (TS 28.531), admission control, rules R1–R7, forecasting, "
       "rule audit, decision logging."],
      ["Anomaly monitor", "Python", "Two-channel per-slice detector; reports only."]),
    H3("23.2 The control loop, precisely"),
    N("ns-3 closes a 100 ms window and emits, per slice: offered demand (bit/s), backlog (bits), "
      "achieved bits per symbol, delay-compliance fraction, throughput verdict, loss rate. In the "
      "multi-cell build it also emits the same per cell.",
      "The orchestrator updates each slice's forecaster and computes demand = max(measured, forecast).",
      "It computes a need in symbols: demand converted at the measured efficiency, multiplied by an "
      "SLA-risk-driven headroom, plus a term to drain any backlog within the latency budget.",
      "It applies R2a → R2 → R3 → R4 → R5, then the R7 rate limit, producing a quota per slice "
      "(per cell, in the multi-cell build).",
      "It audits the result against the rules, logs each change with its trigger, and replies.",
      "ns-3 applies the quotas from the next 0.25 ms slot onward; the MAC spends each slice's credit "
      "and lends genuinely idle symbols to slices allowed to borrow."),
    P("Decision time is measured and recorded: mean 0.83–0.90 ms, 99th percentile 1.3–2.0 ms — "
      "comfortably inside the 100 ms budget, which is what makes this a Near-RT RIC-grade loop."),
    H3("23.3 The multi-cell extension (v2)"),
    B("**One allocation engine per cell.** Each cell has its own radio pool, so each gets its own rules, "
      "forecasters, headroom and audit, fed by that cell's own demand and efficiency.",
      "**Network-wide lifecycle and admission.** A slice exists network-wide; admission sums the "
      "per-cell figures, so a temporary hotspot in one cell cannot veto a tenant whose traffic is "
      "spread over the network.",
      "**Guarantees split by where the users are.** A slice's network GBR is divided between cells in "
      "proportion to how many of its UEs each cell currently serves, and follows them across handovers.",
      "**Correct multi-cell outage accounting.** A UE counts as in outage only when its *best* cell is "
      "below threshold, matching the RRC's own rule.",
      "**Safety.** With one cell, every one of these paths reduces to the v1 arithmetic — verified by "
      "byte-identical output."),
    H3("23.4 The 6G profile"),
    P("The 0.5 ms target cannot be met at numerology 2: the protocol timing alone (scheduling in "
      "advance, processing, HARQ) costs three to four 0.25 ms slots. The 6G profile therefore switches "
      "to numerology 3 — 0.125 ms slots, same bandwidth — which halves every timing constant. In a "
      "short test this moved URLLC's median delay from 1 ms to 0.5 ms and put 71 % of packets inside "
      "the 0.5 ms target, against 0 % before. The full-length runs will give the real figure."),
    H3("23.5 What each output file contains"),
    T(["File", "Contents"],
      ["windows.jsonl", "One line per 100 ms window per run: per slice, offered and served Mbps, p50/p95/p99 "
       "delay, within-budget fraction, loss, the three verdicts, quota, symbol share, backlog."],
      ["cells.jsonl", "The same per cell: offered traffic, symbol share, quota, UEs served."],
      ["totals.json", "Run totals per slice: delay percentiles including p99.999, fraction within the "
       "budget, fraction within the 6G target, packets delivered and lost, a delay histogram."],
      ["orchestrator.json", "Every lifecycle operation and quota change with its trigger and reasoning, "
       "the rule audit, decision times, admission decisions, anomaly alarms."],
      ["meta.json", "Run configuration and health: cells, numerology, buffer size, handover count, "
       "radio outages, stale HARQ feedback dropped, UEs per cell at the end."],
      ["ns3_stderr.txt", "The simulator's own log, including the progress line used by the progress tool."]),

    # ──────────────────────────────────────────────── 24
    H2("24. Experimental design and what we found"),
    H3("24.1 The scenario"),
    T(["Element", "Setting"],
      ["Radio", "5G NR band n78, 3.5 GHz, 100 MHz, numerology 2, 64-element array, 3GPP UMi channel"],
      ["Network", "v1: 1 NR cell + LTE anchor, 14 representative UEs. v2: 3 NR cells 200 m apart, 51 UEs"],
      ["Slices", "URLLC-1 (20 Mbps, 1 ms, 99.999 %), eMBB-1 (60 Mbps, 10 ms), MIoT-1 (3 Mbps, 300 ms, "
       "access floor 2 %), eMBB-2 (40 Mbps, 100 ms, a tenant that joins at 30 s and leaves at 100 s)"],
      ["Storyline (120 s)", "tenant C joins at 30 s · video flash crowd 40–80 s (6 → 22 users) · sensor "
       "storm 60–63 s · URLLC alarm burst 90–92 s · tenant C leaves at 100 s and is deleted at 110 s"],
      ["Scenarios", "'in contract' (tenants respect their SLAs) and 'stress' (URLLC and MIoT exceed theirs)"],
      ["Policies", "shared · static · priority · orchestrator without forecast · PRISM"],
      ["Repeats", "3 seeds (v1) — 30 runs of 120 s in total, plus 2 lifecycle runs. v1.1 (Dec 2026) "
       "ran both orchestrator variants on 8 seeds: 32 runs."]),
    H3("24.2 Headline results (v1, mean of 3 seeds)"),
    T(["Policy", "Broken-promise windows, normal", "Broken-promise windows, stress"],
      ["No slicing", "25.76 %", "27.20 %"],
      ["Fixed split", "6.78 %", "13.36 %"],
      ["Strict priority", "9.91 %", "11.53 %"],
      ["Orchestrator, no forecast", "1.14 %", "1.18 %"],
      ["PRISM", "0.93 %", "1.47 %"]),
    P("Supporting figures: URLLC packets within 1 ms 99.91 % / 99.83 %; delivered throughput 143 Mbps "
      "(the same as no slicing at all, so the protection costs nothing in capacity); 0 rule violations "
      "in 14,400 control periods; two identical runs byte-identical."),
    H3("24.3 The five faults we found by measuring"),
    T(["#", "Fault", "Effect", "Fix"],
      ["1", "HARQ retransmissions placed before URLLC data in the slot", "URLLC packets missed 1 ms "
       "budgets under load", "Delay-critical traffic placed first in the slot"],
      ["2", "EN-DC never switched a UE back from LTE to NR after an outage", "UEs stranded on the slow "
       "leg for the rest of the run — and it masked fault 4", "Threshold switch-back enabled, outages "
       "traced"],
      ["3", "Banked guarantee credit paid out ahead of a deadline", "URLLC delayed by another slice's "
       "accumulated entitlement", "Deadline served first, but only while that slice is in contract "
       "(token-bucket policer)"],
      ["4", "RLC AM deadlock at the flash-crowd peak", "eMBB throughput collapsed to zero and never "
       "recovered", "One uplink symbol first for backlogged UEs, so status reports get through"],
      ["5", "Stale HARQ feedback after a handover (in ns-3 itself)", "Simulation aborted; uplink path "
       "read freed memory", "Feedback for released UEs discarded and counted"]),
    H3("24.4 What we report against ourselves"),
    B("Under stress, the orchestrator **without** forecasting scored slightly better than PRISM "
      "(1.18 % vs 1.47 %). Once the four scheduler faults were fixed, the reactive controller already "
      "kept every slice near 100 %, leaving little for the forecast to add. We did not adjust the "
      "criterion to hide this: the 20-point validation checklist scores **19/20**. In December 2026 "
      "v1.1 settled the question with eight seeds: forecasting gives no significant gain in either "
      "scenario (§24.5).",
      "A rare failure mode remains: occasionally one of the two URLLC phones stalls for 0.1–0.5 s. Four "
      "of the five worst cases coincide with a radio outage on that phone; the fifth is unexplained.",
      "eMBB's slowest 5 % of packets are still slow at the video peak (51–680 ms). The v2 buffer cap "
      "addresses this; the early evidence is 382 ms versus 956 ms, to be confirmed at full length.",
      "The anomaly detector is connected as a monitor only — it does not yet act on what it sees.",
      "The 6G device-density target (10⁶ per km²) is not simulated device by device and is not claimed."),

    # ──────────────────────────────────────────────── 25
    H3("24.5 v1.1: the forecasting question, answered with eight seeds (Dec 2026)"),
    P("v1 left one question open: does forecasting itself reduce broken promises? Three seeds could "
      "not answer it, because with three seeds the smallest possible exact p-value is 0.25. v1.1 kept "
      "the v1 network, simulator build and rules, added LSTM and Transformer forecasters, and ran both "
      "orchestrator variants on eight seeds. The pass rule was written down before any result was "
      "opened: forecasting counts as an improvement only if the 95 % confidence interval of the paired "
      "per-seed difference lies entirely below zero in both scenarios."),
    T(["Scenario", "Forecast-driven", "Reactive", "Difference, 95 % interval", "Wilcoxon p"],
      ["Normal traffic", "1.16 %", "1.06 %", "+0.10 pp [−0.20, +0.39]", "0.58"],
      ["Stress", "1.47 %", "1.34 %", "+0.12 pp [−0.13, +0.37]", "0.37"]),
    B("**No significant difference.** Both intervals contain zero, so v1's three-seed in-contract "
      "advantage (0.93 % vs 1.14 %) was noise.",
      "**Why.** 94–99 % of the remaining broken windows are URLLC radio misses. URLLC's best "
      "forecaster is 'same as now', so no URLLC quota change was ever triggered by a forecast. "
      "Forecasts do move eMBB's share, but eMBB already meets its contract in about 100 % of windows.",
      "**The new models.** An LSTM and a small causal Transformer joined the contest. The Transformer "
      "won for mMTC (pinball loss 0.0203 against the GRU's 0.0229) and runs live, but mMTC stays at "
      "its access floor, so it changes nothing. The LSTM won for no slice. eMBB keeps the GRU and "
      "URLLC keeps persistence.",
      "**Predictive admission (R6b)** works in unit tests but never made a different decision from "
      "the static rule R6 in the 32 runs: the only refusal was URLLC-2, refused by R6.",
      "**What still holds.** The orchestrator beats every rule-based baseline by a wide margin, the "
      "audit found 0 rule violations in 38,400 control periods, and v1.1 reproduces v1's runs byte "
      "for byte."),
    KEY("The gain comes from the closed-loop rules acting every 100 ms, not from forecasting. "
        "Forecasting can only help where misses come from allocation lag, for example a tenant asking "
        "for a slice in the middle of a surge, and no such scenario has been tested yet."),
    P("The full results are written up as an IEEE-format paper, 'AI-Driven Dynamic Network Slicing "
      "in 6G', and a 14-slide final presentation."),

    H2("25. The large-scale campaign"),
    P("v2 repeats the whole experiment at the size of the August study — 3 cells, 51 UEs — with the AI "
      "in charge, on a second laptop (AMD Ryzen 7 8845HS, 8 cores, 16 GB). The plan is 22 runs: five "
      "configurations × two scenarios × two seeds, plus two 6G-profile runs. One of the five is "
      "`orch_v1`, the previous controller running on the identical network, so the comparison between "
      "versions is fair."),
    T(["Observation from the first attempt", "Meaning"],
      ["~40 hours per run, 8 in parallel", "The pace is set by the radio model, not by inefficiency."],
      ["rc=-9 on two runs", "Linux killed them: out of memory. One process had grown to 2.7 GB and "
       "Ubuntu had 11 GB in total."],
      ["The 'priority' runs died first", "Starved slices queue more traffic, so those runs grow the most."],
      ["0 of 22 finished after 2 days", "Nothing was corrupted; finished runs are kept and the campaign "
       "resumes, but none had completed when it was stopped."]),
    P("Corrections applied for the restart: never more simultaneous runs than the machine has physical "
      "cores; 2 GB assumed per run when advising; more memory given to the Linux environment; and a "
      "short 'core' plan (6 runs, about 1.5 days) that still answers the main question — v2 versus v1 "
      "versus no-forecast, in both scenarios."),

    # ──────────────────────────────────────────────── 26
    H2("26. Limitations and threats to validity"),
    B("**Simulation, not hardware.** Results transfer only as far as the models do. The next step for "
      "real credibility is a software RAN (OpenAirInterface or srsRAN) with real radios.",
      "**TDMA scheduling.** The mmWave module gives one UE all subcarriers for a symbol; real NR is "
      "OFDMA with mini-slots, which is more efficient for small URLLC packets. Our absolute latency "
      "figures are therefore conservative.",
      "**Representative UEs.** 40 robots are aggregated onto 2–3 simulated devices. This preserves the "
      "traffic pattern but not per-device radio diversity.",
      "**Two scenarios, few seeds.** Three seeds for v1, eight for the v1.1 forecasting test and two "
      "planned for v2. The v1.1 test shows why this matters: a 0.21-point difference seen on three "
      "seeds disappeared on eight.",
      "**Forecast horizon.** 300 ms ahead helps with ramps, not with genuinely abrupt events.",
      "**The anomaly monitor is not in the control path**, so its value is demonstrated but not exploited."),

    # ──────────────────────────────────────────────── 27
    H2("27. Glossary"),
    T(["Term", "Meaning"],
      ["3GPP", "The body that writes mobile standards (TS documents)."],
      ["5GC / EPC", "The 5G core network / its 4G predecessor."],
      ["5QI", "5G QoS Identifier — index into the standard table of delay, loss and priority."],
      ["AM / UM", "RLC Acknowledged Mode (retransmits) / Unacknowledged Mode (does not)."],
      ["ARP", "Allocation and Retention Priority — who survives when admission must choose."],
      ["Admission control", "Deciding whether a new slice can be accepted without breaking existing promises."],
      ["BSR", "Buffer Status Report — the UE telling the mast how much it has to send."],
      ["CQI", "Channel Quality Indicator — the UE's report of radio quality."],
      ["CU / DU / RU", "The three parts a modern base station can be split into."],
      ["eMBB", "Enhanced Mobile Broadband — the high-throughput slice family."],
      ["EN-DC", "Dual connectivity: an LTE anchor plus a 5G NR carrier."],
      ["gNB / eNB", "5G base station / 4G base station."],
      ["GBR", "Guaranteed Bit Rate."],
      ["HARQ", "Hybrid ARQ — fast retransmission with soft combining at the physical layer."],
      ["IMSI / RNTI", "Permanent subscriber identity / temporary identity within a cell."],
      ["Jitter", "Variation in delay; here p99 − p50."],
      ["MAC", "Medium Access Control — the layer that schedules who transmits."],
      ["MAPE", "Mean Absolute Percentage Error — a forecasting accuracy measure."],
      ["mMTC / mIoT", "Massive machine-type communication — the many-small-devices slice family."],
      ["MCS", "Modulation and Coding Scheme — how many bits a symbol carries."],
      ["Numerology (μ)", "The subcarrier spacing / slot-length family: 15 × 2^μ kHz, 1/2^μ ms."],
      ["NSI / NSSI", "Network Slice Instance / Network Slice Subnet Instance."],
      ["ns-3", "The open-source discrete-event network simulator used for every result here."],
      ["O-RAN / RIC", "Open RAN architecture / its RAN Intelligent Controller, where AI belongs."],
      ["OFDM / PRB", "The transmission scheme / its smallest allocation unit (12 subcarriers × 1 slot)."],
      ["PDB / PER", "Packet Delay Budget / Packet Error Rate — the delay and loss halves of a 5QI."],
      ["PDCP / RLC / SDAP", "Radio protocol layers above MAC."],
      ["Percentile (p99, p99.999)", "The value below which that fraction of packets stays."],
      ["Policer / token bucket", "Mechanism that meters a slice against its contracted rate."],
      ["S-NSSAI / SST / SD", "Slice identifier / its type / its differentiator."],
      ["Scheduling", "Deciding which device transmits in each tiny time interval."],
      ["Seed", "The number that fixes all random draws in a run, making it repeatable."],
      ["SINR", "Signal-to-Interference-plus-Noise Ratio — the quality number that sets capacity."],
      ["SLA / SLO", "The commercial promise / one measurable objective within it."],
      ["Slice", "A logical network with its own promise, carved out of shared infrastructure."],
      ["TBS", "Transport Block Size — bits carried by one allocation."],
      ["TS 28.531", "The 3GPP specification for slice provisioning operations."],
      ["UE", "User Equipment — any device on the network."],
      ["URLLC", "Ultra-Reliable Low-Latency Communication — the deadline-critical slice family."],
      ["WSL", "Windows Subsystem for Linux — where the simulator runs on these laptops."]),

    # ──────────────────────────────────────────────── 28
    H2("28. Questions you should be able to answer"),
    H3("Concepts"),
    B("**What is a network slice, in one sentence?** A logical network with its own service promise, "
      "carved out of one shared physical network.",
      "**Why can't 5G slicing already do what 6G needs?** 5G creates slices but manages them slowly and "
      "by hand — configuration changes in minutes, reaction after the fact. 6G expects autonomous "
      "lifecycle management in well under a second, predictive scaling, and enforced isolation at much "
      "tighter targets.",
      "**What exactly is an SLA here?** A set of numeric objectives — throughput, delay budget, "
      "reliability, jitter — that binds while the tenant stays within their contracted rate.",
      "**Why percentiles and not averages?** Because one packet in 100,000 arriving 400 ms late can "
      "stop a production line, and an average will never show it.",
      "**What is the difference between 5QI and S-NSSAI?** 5QI describes the quality class of a flow; "
      "S-NSSAI identifies which slice it belongs to."),
    H3("The project"),
    B("**What does PRISM actually control?** The share of radio symbols each slice may use, recomputed "
      "every 100 ms and enforced by a modified MAC scheduler every 0.25 ms.",
      "**Where does the AI sit?** Two places: forecasting each slice's demand 300 ms ahead, and an "
      "anomaly monitor that reports abnormal behaviour. Allocation itself is rule-based and auditable.",
      "**Why is that not 'just a scheduler'?** Because it also performs the 3GPP lifecycle, refuses "
      "slices it cannot honour (admission control, including a predictive test), enforces contracts, "
      "and proves compliance with an audit.",
      "**What is the strongest evidence it works?** 30 runs on real ns-3: broken-promise windows fall "
      "from 25.8 % (no slicing) to 0.93 %, with no loss of throughput, zero rule violations in 14,400 "
      "checks, and byte-identical repeat runs.",
      "**What is the weakest part?** Forecasting did not reduce broken promises: an eight-seed test "
      "(v1.1) found no significant difference from the reactive version, and we report it as "
      "measured. The large-scale three-cell (v2) confirmation has not been completed.",
      "**What would you do next with more time?** Close the loop on the anomaly monitor, add "
      "load-aware handovers, and repeat the experiment on a software RAN with real radios."),
    H3("Method"),
    B("**How do you know a result isn't luck?** Multiple seeds, and identical reruns produce identical "
      "files.",
      "**How do you know the code does what you claim?** Unit tests on the rules, a mutation check that "
      "deliberately breaks the allocator to prove the tests catch it, a full control-loop test over the "
      "120 s timeline, and an audit inside every run.",
      "**Why did you fix the simulator?** Because measurement found faults in it that were silently "
      "distorting every result — including a crash that had previously forced reliable delivery mode to "
      "be switched off."),

    # ──────────────────────────────────────────────── 29
    H2("29. Where to read more"),
    T(["Source", "Why"],
      ["3GPP TS 23.501", "System architecture; the 5QI table in §5.7."],
      ["3GPP TS 28.530 / 28.531 / 28.541", "Slice management concepts, provisioning operations, and the "
       "resource model whose attribute names we mirror."],
      ["3GPP TS 38.211 / 38.214", "NR physical layer: numerology, slots, resource grid, modulation."],
      ["IETF RFC 9543", "Network slices in IETF-technology transport networks."],
      ["O-RAN Alliance architecture", "Where a Near-RT RIC xApp like this belongs."],
      ["ns-3 tutorial and the mmWave module papers", "How the simulator and its 5G model work."],
      ["This project's own files", "reports/SCHEDULER_FIXES.md (the four defects with evidence), "
       "reports/NS3_REFERENCE_RESULTS.md (every measured number), "
       "reports/VALIDATION_CHECKLIST.md (the 20-point check, generated from the raw results)."]),
    NOTE("Everything in this guide that concerns PRISM's results came from measured ns-3 runs, not from "
         "estimates. Where a number is provisional — the compressed-test figures and the 6G profile — "
         "it is labelled as such."),
]
