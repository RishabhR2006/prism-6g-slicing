# -*- coding: utf-8 -*-
"""PRISM study guide — Part 3: purpose, problems, challenges, and every step layman + technical."""
from guide_part1 import H1, H2, H3, P, B, N, T, NOTE, KEY, CODE

PART3 = [
    H1("Part 3 — Why this project exists, and how every step is done"),
    P("Parts 1 and 2 explained the field and the system. This part answers the question a professor, "
      "an interviewer or a future you will actually ask: **why bother, what is hard about it, and what "
      "exactly did you do, step by step, and why that way and not another way.** Sections 30–33 are in "
      "plain English. Sections 34–37 repeat the same ground technically. Nothing here is new work — it "
      "is the reasoning behind the work already described."),

    # ──────────────────────────────────────────────── 30
    H2("30. Why this project is being done"),
    H3("30.1 The one-paragraph answer"),
    P("Operators are starting to sell **promises**, not just connectivity: a factory buys 1 ms response "
      "time, a broadcaster buys 60 Mbps, a utility buys a million meters that must always get through. "
      "Those promises are written into contracts with penalties. But the radio is shared and its "
      "capacity changes second by second, so a network that only reacts **after** a promise is broken "
      "will keep breaking promises. This project asks a narrow, answerable question: **if the network "
      "predicts the next few hundred milliseconds of demand and rearranges itself in advance, do fewer "
      "promises break — and can we prove it with measurements rather than claims?**"),
    KEY("The purpose is not to invent a new radio. It is to show that an ordinary 5G/6G radio, driven "
        "by a predictive controller with explicit rules, keeps its promises far better than the same "
        "radio driven the ordinary ways — and to produce the evidence in a form somebody else can "
        "re-run and check."),
    H3("30.2 Why anyone should care"),
    T(["Who", "What they get out of it"],
      ["The operator", "Fewer SLA penalties for the same spectrum. Our measurements show broken-promise "
       "windows falling from 25.76 % (no slicing) to 0.93 % — with throughput unchanged at 143 Mbps, so "
       "the protection is not paid for with capacity."],
      ["The tenant (factory, hospital, broadcaster)", "A promise that actually holds during the bad "
       "minute, not just on average across the good ones."],
      ["The standards world", "Evidence about where prediction helps and where it does not. Our own "
       "result says it helps when the controller is imperfect and adds little once the reactive "
       "controller is already near-perfect — that is a useful finding, not a failure."],
      ["The research community", "A reproducible testbed: same seed, byte-identical output, and five "
       "real defects found and fixed in the simulator itself."],
      ["You", "A complete, honest piece of work you can defend line by line."]),
    H3("30.3 What happens if nobody does this"),
    B("Slices get sold with promises that the scheduler underneath was never built to keep, and the "
      "penalties are absorbed as a cost of doing business.",
      "Operators over-provision instead — buy more spectrum and more cells to be safe — which is the "
      "expensive way to solve a scheduling problem.",
      "'AI-driven' stays a slogan. Papers report gains without saying which faults in their own "
      "simulator were producing those gains, and nobody can reproduce the numbers."),

    # ──────────────────────────────────────────────── 31
    H2("31. What problems this actually solves"),
    P("Six concrete problems, in the order they bite. Each one is a thing that goes wrong in a real "
      "network, followed by what this project does about it and how we know it worked."),
    T(["Problem", "What goes wrong in plain terms", "What PRISM does", "Evidence"],
      ["1. Everyone shares one pot", "With no slicing, a video flash crowd takes the airtime the "
       "factory needed. The factory's 1 ms promise breaks even though nothing is broken.",
       "Airtime is divided per slice every tenth of a second, with a floor each slice cannot be pushed "
       "below.", "25.76 % → 0.93 % broken-promise windows"],
      ["2. Fixed shares waste capacity", "Give each slice a permanent slice of the pie and it is either "
       "starved at its peak or idle at its trough. Idle airtime is money burnt.",
       "Shares move with demand; unused airtime is lent out and taken back within one period.",
       "Fixed split = 6.78 % broken windows vs PRISM 0.93 %; throughput unchanged"],
      ["3. Priority starves the weak", "'Always serve URLLC first' protects the factory and destroys "
       "the meters, whose promise is also a contract.",
       "Every slice has a guaranteed floor, including a 2 % access floor for the sensor slice, "
       "enforced by rule before any spare capacity is handed out.",
       "Strict priority = 9.91 % broken windows vs PRISM 0.93 %; 0 floor violations in 14,400 periods"],
      ["4. Reacting is too late", "By the time the 1 ms budget is missed, the packet is already late. "
       "You cannot un-miss it.",
       "The controller forecasts the next period's demand per slice and moves the airtime **before** "
       "the surge, and refuses new tenants it predicts it cannot carry.",
       "Not shown. Over eight seeds (v1.1), forecast-driven 1.16 % vs reactive 1.06 % in contract and "
       "1.47 % vs 1.34 % under stress: no significant difference (§24.5)"],
      ["5. A tenant that cheats hurts the others", "One tenant sends far more than it bought. If the "
       "system keeps honouring its guarantee, the well-behaved tenants pay for it.",
       "A token bucket tracks whether each slice is inside the traffic it bought; a slice outside its "
       "contract keeps best-effort service but loses its priority claim.",
       "Stress scenario (URLLC and MIoT both over-sending) still 1.47 % vs 27.20 % unmanaged"],
      ["6. Nobody notices slow drift", "A slice degrades by a few percent a minute. No alarm fires "
       "until a promise breaks.",
       "A two-channel monitor watches for sudden bursts and for gradual shift, confirms before it "
       "speaks, and reports one alarm per event instead of a storm.",
       "Monitor is wired in and reported on; it does not yet act on what it sees (stated as a "
       "limitation, §24.4)"]),
    NOTE("Problem 4 is the one the project is named after, and it is the one where we report a result "
         "against ourselves. Prediction clearly helps while the controller is imperfect; once the "
         "scheduler faults were fixed, the reactive controller was already close to perfect and the "
         "forecast had little left to win. The eight-seed test in v1.1 (§24.5) confirmed it: forecasting "
         "gives no significant gain in these scenarios. That is the honest shape of the finding."),

    # ──────────────────────────────────────────────── 32
    H2("32. What makes this hard"),
    P("The challenges, in plain English, and what each one forced us to do."),
    T(["Challenge", "Why it is hard", "How we dealt with it"],
      ["The thing you are measuring is broken", "A network simulator is software, and software has "
       "bugs. Five faults in the radio scheduling were silently distorting every number — one of them "
       "crashed the run outright.",
       "Measure first, believe later. Each fault was found by looking at per-packet traces, fixed, and "
       "written up with before/after evidence (§24.3)."],
      ["Averages lie", "A slice can average 2 Mbps and still break its promise every few seconds. "
       "Reporting means would have made this project look better and mean nothing.",
       "We score **windows**: each 100 ms either kept the promise or did not, and we report the "
       "percentage that did not, plus the 99th-percentile delay."],
      ["The future is only knowable a little", "Radio demand is bursty. Forecasting it over minutes is "
       "hopeless; over the next 300 ms it is often possible.",
       "Forecast exactly one control period ahead, per slice, and pick the model per slice by "
       "cross-validation rather than picking one favourite model everywhere."],
      ["Under-predicting and over-predicting are not equally bad", "Predicting too little breaks a "
       "promise; predicting too much wastes airtime. A normal error measure treats these as the same.",
       "For the latency-critical slices we select on **quantile (pinball) criteria**, which charge more for under-prediction, and a candidate is only adopted if it does not under-provide more often than the model it replaces; we also report "
       "the under-provision rate separately."],
      ["An AI you cannot explain cannot be deployed", "No operator will let an opaque model decide who "
       "gets airtime on a live network.",
       "The AI only **forecasts**. Every actual allocation is made by seven written rules (R1–R7) that "
       "are checked in every control period, so the decision is always explainable and auditable."],
      ["Proving it is not luck", "One good run proves nothing. Different random conditions can flip a "
       "result.", "Multiple seeds, both an in-contract and a stress scenario, five policies compared on "
       "the identical network, and reruns that are byte-identical."],
      ["It is enormously slow", "The radio model computes every packet, every retransmission, every "
       "scheduling decision. A 120 s experiment takes hours; the multi-cell one takes tens of hours per "
       "run.", "A small experiment first to find the faults cheaply, then the large one on a second "
       "machine, with a short 'core' plan that answers the main question in about 1.5 days."],
      ["Memory, not just time", "Running many big simulations side by side ran the second machine out "
       "of memory and Linux killed two runs.",
       "Never more parallel runs than physical cores, 2 GB budgeted per run, and a recommender that "
       "sizes the campaign to the machine it is on."],
      ["The temptation to move the goalposts", "When one of twenty checks fails, the easy fix is to "
       "soften the check.", "The checklist is generated from the raw results, not typed by hand, and it "
       "reports **19/20** with the failing check named."]),

    # ──────────────────────────────────────────────── 33
    H2("33. Every step of the project, in plain English"),
    P("Fourteen steps, in the order they were done. For each one: what happens, why it is done that "
      "way, and how you would know it worked. Section 34 repeats all fourteen technically."),

    H3("Step 1 — Write down the promises"),
    B("**What happens.** Four tenants are defined with a written contract each: a factory slice "
      "(URLLC, 20 Mbps, answers within 1 ms, 99.999 % reliable), a video slice (eMBB, 60 Mbps, 10 ms), "
      "a meter slice (MIoT, 3 Mbps, 300 ms, never less than 2 % of the airtime) and a second video "
      "tenant that joins partway through and leaves again.",
      "**Why this way.** You cannot measure whether a promise was kept until the promise is written as "
      "numbers. These four cover the three service families the standards define, plus one arriving and "
      "departing tenant so the lifecycle is exercised rather than assumed.",
      "**How you know it worked.** Every later result is expressed against these numbers; nothing in "
      "the system is allowed to define success for itself."),

    H3("Step 2 — Build a small world that behaves like a real one"),
    B("**What happens.** A 5G cell at 3.5 GHz with 100 MHz of spectrum, an LTE anchor, and fourteen "
      "devices spread around it, moving. Traffic follows a 120-second storyline: the new tenant joins "
      "at 30 s, a video crowd builds from 40 to 80 s, a sensor storm hits at 60 s, an alarm burst at "
      "90 s, the tenant leaves at 100 s and is deleted at 110 s.",
      "**Why this way.** Random traffic proves nothing in particular. A scripted storyline means every "
      "policy faces exactly the same bad minute, so differences between them are the policy and not "
      "the luck of the draw.",
      "**Why so small.** Fourteen devices is deliberately cheap. The small world is where you find your "
      "own mistakes; the large one is where you confirm the answer."),

    H3("Step 3 — Teach the radio who each packet belongs to"),
    B("**What happens.** A registry is added that knows which slice every device belongs to, counts "
      "every byte sent, and hands the scheduler a target share of airtime per slice.",
      "**Why this way.** A stock scheduler is slice-blind: it sees users, not contracts. Without this "
      "layer there is nothing to steer and nothing to measure.",
      "**How you know it worked.** The bytes counted per slice match the bytes the traffic generators "
      "sent, and the airtime actually given matches the airtime asked for."),

    H3("Step 4 — Measure in windows, not in averages"),
    B("**What happens.** Time is cut into 100 ms windows. In each window, for each slice, we "
      "record throughput, delay percentiles, losses, whether the guarantee was met and whether the "
      "promise was kept — one line of data per slice per window.",
      "**Why this way.** A promise is kept or broken moment by moment, so that is the unit of scoring. "
      "This single decision is what stops the project from flattering itself.",
      "**How you know it worked.** The windows add up to the run totals, and two identical runs produce "
      "identical files byte for byte."),

    H3("Step 5 — Build the baselines before the clever thing"),
    B("**What happens.** Three ordinary ways of running the network are implemented and measured: "
      "everyone shares one pot; each slice gets a fixed permanent share; the urgent slice always goes "
      "first.",
      "**Why this way.** 'Our system is good' is meaningless. 'Our system breaks 0.93 % of promises "
      "where the fixed split breaks 6.78 % and priority breaks 9.91 % on the identical network, same "
      "seeds, same storyline' is a result.",
      "**Why these three.** They are what real networks actually do today, not strawmen."),

    H3("Step 6 — Close the loop: a controller that reacts"),
    B("**What happens.** Ten times a second, a controller reads the last window, decides each slice's "
      "share for the next window using seven written rules, and sends it to the scheduler.",
      "**Why rules and not a neural network.** Because the decision has to be explainable and "
      "auditable. The rules cover, in order: protect the deadline slice, keep every floor, honour "
      "guarantees while the tenant is inside its contract, lend out spare capacity, take it back "
      "quickly, admit or refuse new tenants, and never exceed 100 % of the airtime.",
      "**How you know it worked.** An audit runs inside every simulation and confirmed 0 rule "
      "violations in 14,400 control periods."),

    H3("Step 7 — Learn to see 300 ms into the future"),
    B("**What happens.** Five forecasting methods — from 'assume it stays the same' up to a small "
      "neural network — are trained on the recorded windows and scored. Each slice gets the method "
      "that wins for that slice.",
      "**Why per slice.** Sensor traffic, video traffic and alarm traffic behave nothing alike. Forcing "
      "one model on all three is worse than letting each have the one that fits it.",
      "**Why the scoring is unusual.** Predicting too little breaks a promise; predicting too much only "
      "wastes a little airtime. So the scoring charges more for under-prediction than over-prediction.",
      "**Why the training is split by seed.** A model is tested on radio conditions it never trained "
      "on. Otherwise you are grading it on the answers it was shown.",
      "**v1.1 addition.** An LSTM and a small Transformer joined the contest. The Transformer won for "
      "sensor traffic and runs live; the LSTM won for no slice."),

    H3("Step 8 — Act before the surge, not after it"),
    B("**What happens.** The controller now allocates for the demand it expects next, not the demand it "
      "just saw, and it refuses a new tenant whose arrival it predicts would break the existing "
      "promises.",
      "**Why this is the whole point.** A missed 1 ms deadline cannot be repaired afterwards. The only "
      "place to win is before the packet arrives.",
      "**What the measurements say.** On three seeds, in-contract broken windows fell from 1.14 % "
      "(reacting) to 0.93 % (predicting), while under stress the reactive version won (1.18 % vs "
      "1.47 %). The eight-seed test in v1.1 showed both differences are noise: forecasting gives no "
      "significant gain here. The predictive admission test never made a different decision from the "
      "simple one, because no tenant asked for a slice during a surge."),

    H3("Step 9 — Stop one tenant's greed from becoming another's loss"),
    B("**What happens.** Each slice has a token bucket: it earns tokens at the rate it paid for and "
      "spends them as it sends. While it has tokens it is 'in contract' and its guarantee is honoured "
      "ahead of others; when it runs dry it still gets served, but only from the spare.",
      "**Why this way.** Without it, the fair thing and the contractual thing diverge: a tenant sending "
      "triple what it bought would pull priority away from a tenant that behaved.",
      "**How you know it worked.** The stress scenario — where two tenants deliberately over-send — "
      "still finishes at 1.47 % broken windows against 27.20 % with no management at all."),

    H3("Step 10 — Watch for trouble that has not broken anything yet"),
    B("**What happens.** A monitor watches each slice on two channels: a sudden jump, and a slow drift "
      "away from normal. It waits for confirmation before speaking and stays quiet for a cooldown "
      "afterwards, so one problem produces one alarm.",
      "**Why this way.** An alarm per window would be noise. The value of a monitor is in being "
      "believed.",
      "**Stated honestly.** It reports; it does not yet act. Closing that loop is named as future work, "
      "not claimed as done."),

    H3("Step 11 — Test the system, not just run it"),
    B("**What happens.** Unit tests on the rules; a deliberate sabotage of the allocator to check the "
      "tests actually catch a break; a full control-loop test over the whole 120-second storyline; an "
      "audit inside every run; and reruns compared byte for byte.",
      "**Why the sabotage test.** A test suite that passes on broken code is worse than no test suite. "
      "Breaking the code on purpose is the only way to know the tests are awake.",
      "**Why byte-identical reruns matter.** They prove a result can be reproduced exactly, which means "
      "any difference between two runs is caused by the change you made and nothing else."),

    H3("Step 12 — Judge it against a checklist you cannot argue with"),
    B("**What happens.** Twenty checks — every claim the project makes — are computed directly from the "
      "raw result files by a script, across all seeds, with no numbers typed in by hand.",
      "**Why generated and not written.** Hand-written conclusions drift away from the data. Generated "
      "ones cannot.",
      "**The result.** 19 of 20 pass. The one that fails is 'forecasting beats no-forecasting under "
      "stress', and it is printed as a failure with its numbers. v1.1 repeated the comparison on "
      "eight seeds with the pass rule fixed in advance; the answer stayed no (§24.5)."),

    H3("Step 13 — Make it bigger and more 6G-like"),
    B("**What happens.** Three cells 200 m apart, 51 devices, handovers between cells, a per-cell "
      "allocation engine with one network-wide admission decision on top, a cap on the video buffer to "
      "cut its worst delays, and an optional '6G profile' with slots twice as short.",
      "**Why bigger.** A single cell cannot show handovers, cell-edge interference or the effect of a "
      "decision made network-wide. The August study was at this size, so matching it makes the "
      "comparison fair.",
      "**Why shorter slots.** Half the slot length is half the waiting time before your turn — the "
      "cheapest available step towards a sub-millisecond target. Early evidence: URLLC median 1 ms → "
      "0.5 ms, labelled provisional until the full run finishes."),

    H3("Step 14 — Run it at scale, hand it over, analyse the result"),
    B("**What happens.** The whole v2 package — code, setup script, self-test, campaign runner, "
      "progress and packing tools, and a written procedure — is handed to a second machine so the long "
      "campaign runs there. It packs its own results into one zip to bring back for analysis.",
      "**Why hand it over.** Each run takes tens of hours and several gigabytes; the development "
      "machine cannot host it.",
      "**Why the self-test first.** Fifteen minutes of checking beats two days of running the wrong "
      "thing.",
      "**What comes back.** Per-window data for every run, the run metadata, and the summary tables — "
      "enough to recompute every claim from scratch.",
      "**Status (Dec 2026).** The first attempt on the second machine lost two runs to memory "
      "exhaustion and finished none of the 22 runs in two days, so it was stopped. The tooling was "
      "corrected (§34.8). No v2 result exists yet."),

    # ──────────────────────────────────────────────── 34
    H2("34. The same fourteen steps, technically"),
    P("Same order, same numbering. For each step: what is actually built, the mechanism, the parameters "
      "that matter, what was rejected, and the evidence."),

    H3("34.1 Steps 1–4: contracts, scenario, instrumentation"),
    T(["Step", "Mechanism", "Why this and not the alternative"],
      ["1. Contracts", "`SliceSpec` per slice: `gbrMbps`, delay budget, reliability target, `minShare` "
       "floor, `maxShare` ceiling, plus token-bucket rate and burst. Attribute names mirror the "
       "TS 28.541 resource model so the mapping to the standard is one-to-one.",
       "Rejected: inventing our own QoS vocabulary. Mirroring 28.541 means an examiner can check each "
       "field against the specification instead of taking our word for it."],
      ["2. Scenario", "ns-3.38 / ns-3-mmwave-oran. NR n78, 3.5 GHz, 100 MHz, numerology 2 (0.25 ms "
       "slots), 12 data symbols per slot, 64-element array, 3GPP UMi (TR 38.901), EN-DC with an LTE "
       "anchor. Traffic is a scripted 120 s storyline driven by per-slice generators.",
       "Rejected: stochastic-only traffic. A scripted storyline makes the five policies face an "
       "identical event sequence, so the between-policy difference is attributable."],
      ["3. Slice-aware RAN", "`slice-registry` (UE→slice map, byte and airtime accounting, target "
       "shares) plus `slice-aware-mac-scheduler`, which replaces the stock TDMA scheduler and allocates "
       "symbols per slice per slot: deadline traffic first, then guarantees while in contract, then "
       "floors, then spare by weight.",
       "Rejected: steering with RLC queue thresholds only. Symbol-level allocation is where airtime "
       "actually is; anything above it is advisory."],
      ["4. Measurement", "One `windows.jsonl` line per slice per 100 ms window: bytes, throughput, "
       "delay p50/p95/p99, loss, guarantee met, SLA window kept; `meta.json` per run with configuration, "
       "versions, seed, wall time and diagnostic counters (including stale-HARQ events).",
       "Rejected: run-level means. Window scoring is the only unit under which an SLA percentile claim "
       "means anything."]),

    H3("34.2 Steps 5–6: baselines and the rule-based control loop"),
    P("The five policies compared on the identical network are `shared` (no slice awareness), `static` "
      "(fixed shares), `priority` (strict precedence), `orch_reactive` (the control loop on measured "
      "demand) and `orch` (the same loop on forecast demand). v2 adds `orch_v1` — the previous release's "
      "controller on the new network, so a version comparison is apples to apples — and `orch_6g` for "
      "the short-slot profile."),
    P("The loop runs every **100 ms**: 1,200 control periods per 120 s run, 14,400 audited across the twelve orchestrated v1 runs. "
      "campaign. Each period the orchestrator reads the previous window, produces a share vector, and "
      "writes it to the scheduler over a line protocol handled by `ns3_bridge.py`."),
    T(["Rule", "What it enforces"],
      ["R1", "Delay-critical demand is served first within the slot."],
      ["R2 / R2a", "Guaranteed bit rate is honoured while the slice is inside its token bucket; R2a "
       "handles the banked-credit case so accumulated entitlement cannot jump a live deadline."],
      ["R3", "Every slice keeps its `minShare` floor (MIoT's access floor is 2 %)."],
      ["R4", "Capacity above the floors and guarantees is lent out by weight."],
      ["R5", "Lent capacity is reclaimed within one control period when the owner needs it."],
      ["R6 / R6b", "Admission control: R6 refuses a tenant whose static demand does not fit; R6b "
       "refuses one whose **forecast** demand would not fit."],
      ["R7", "The allocation sums to at most 100 % of available symbols."]),
    NOTE("The machine learning never allocates. It produces a number — expected demand for the next "
         "period — that R2, R4 and R6b consume. Every allocation is therefore reconstructable from the "
         "rules and the inputs, which is what makes the audit possible at all."),

    H3("34.3 Steps 7–8: the forecasting layer"),
    T(["Element", "Choice", "Reason"],
      ["Horizon", "Three windows (300 ms) ahead, per slice, per metric — and the **peak** over those windows, not the mean",
       "Long enough to act before a ramp arrives, short enough to stay accurate. Provisioning for the "
       "mean of a bursty signal guarantees being late for the burst, hence the peak."],
      ["Candidate models", "persistence · EWMA · Holt (trend) · `ar_log` (autoregressive on log demand) "
       "· a small GRU; v1.1 adds an LSTM and a causal Transformer (one pre-LayerNorm layer, 30-period "
       "history, ALiBi recency bias)",
       "A spread from trivial to neural, so the reported gain is measured against a real baseline. "
       "Persistence is not a strawman — for bursty slices it is hard to beat."],
      ["Selection", "Leave-one-seed-out cross-validation, per slice",
       "Tests the model on radio conditions it never saw. Selecting on the same seeds it trained on "
       "would inflate every reported gain."],
      ["Loss", "Per slice: quantile (pinball) criteria for URLLC and MIoT with an under-provision guard; MAPE/RMSE for eMBB",
       "Under-prediction costs an SLA violation; over-prediction costs a little airtime. A symmetric "
       "loss would optimise for the wrong thing."],
      ["Reported metrics", "MAPE, RMSE and **under-provision rate** separately",
       "Accuracy alone hides the direction of the error, which is the part that breaks promises."],
      ["Deployment", "Selected models frozen into `models/slice_forecasters.json`, read at run time; "
       "v1's selection kept as `slice_forecasters_v1.json`",
       "Runs stay deterministic and the old controller stays reproducible for the version comparison."],
      ["v1.1 selection", "URLLC: persistence · eMBB: GRU · mMTC: Transformer, all in pure Python "
       "inside the loop (Transformer 0.28 ms per step)",
       "Chosen on separate validation seeds; the pure-Python outputs match PyTorch to a relative "
       "error below 8.7 × 10⁻⁷."]),

    H3("34.4 Step 9: the contract policer"),
    P("A token bucket per slice, filling at the contracted rate with a bounded burst. A slice with "
      "tokens is **in contract** and R2 honours its GBR ahead of spare-capacity claims; a slice out of "
      "tokens drops to best-effort weight but is never cut off — the floors in R3 still apply. This is "
      "what separates the 'in contract' scenario from the 'stress' scenario: in stress, URLLC and MIoT "
      "deliberately send beyond their buckets, and the question is whether the well-behaved slices "
      "still hold. They do: 1.47 % broken windows against 27.20 % unmanaged."),

    H3("34.5 Step 10: the anomaly monitor"),
    B("**Channel A — burst:** a robust z-score on the short window against a rolling baseline, for step "
      "changes.",
      "**Channel B — drift:** a slower statistic over a longer baseline, for degradation that never "
      "produces a single dramatic sample.",
      "**Confirmation and cooldown:** a candidate must persist for a confirmation count before it is "
      "declared, and a cooldown suppresses repeats, so one physical event yields one alarm.",
      "**Scored as:** precision and recall against the known storyline events, not by eye.",
      "**Status:** monitor only — the detection output is not wired into allocation. Named as future "
      "work in §24.4 and §26."),

    H3("34.6 Steps 11–12: verification and honest validation"),
    T(["Layer", "What it checks"],
      ["Unit tests", "Each rule in isolation, including boundary cases (empty slice, over-subscription, "
       "tenant arriving mid-run)."],
      ["Mutation check", "The allocator is deliberately broken; the suite must fail. Proves the tests "
       "are load-bearing."],
      ["Control-loop test", "The whole 120 s storyline through the orchestrator with synthetic inputs, "
       "checking every period's output against the rules."],
      ["In-run audit", "Inside every simulation, each allocation is re-checked against R1–R7. Result: "
       "0 violations in 14,400 periods (v1) and in 38,400 periods (v1.1)."],
      ["Determinism", "Two runs at the same seed compared byte for byte, including the JSONL output."],
      ["Checklist", "`validate_checklist.py` recomputes all 20 claims from the raw runs, averaged over "
       "all seeds, and writes the caveat text from the data. Score: **19/20**."]),
    KEY("The failing check is stated in full: under stress, forecasting (1.47 %) did not beat "
        "no-forecasting (1.18 %). After the scheduler defects were repaired the reactive controller was "
        "already near the ceiling, so there was little headroom left for prediction to win. The "
        "criterion was not softened to make it pass. v1.1 repeated the comparison on eight seeds with "
        "the pass rule fixed in advance: no significant difference in either scenario."),

    H3("34.7 Step 13: the multi-cell and 6G extensions"),
    T(["Extension", "Implementation", "Why"],
      ["Multi-cell", "`nCells` gNBs on a ring at 200 m ISD; per-cell allocation engines in "
       "`multicell.py`; per-cell quotas pushed as `CQ <cell>` tokens; UE→cell mapping in the registry "
       "with per-cell slice shares.",
       "Airtime is a per-cell resource; one global share vector would be physically meaningless."],
      ["Network-wide admission", "R6/R6b evaluated on the **sum** of per-cell figures, with each "
       "slice's guarantee split across cells by its UE share there.",
       "A tenant is admitted to the network, not to a cell, so the admission test has to be "
       "network-wide while enforcement stays per cell."],
      ["Handovers", "Threshold / FixedTtt / DynamicTtt modes, selected by measurement: Threshold gave "
       "89.6 % URLLC-within-budget against 64.6 % for FixedTtt, despite switching most often.",
       "Chosen on evidence rather than on the usual assumption that fewer handovers is better."],
      ["Stale HARQ fix", "Feedback arriving for a released UE is discarded and counted "
       "(`m_staleHarqFeedback` in `meta.json`) instead of aborting; release purges the HARQ lists.",
       "This is a defect in ns-3 itself, exposed by multi-cell handovers. Counting rather than "
       "silently ignoring keeps the fix auditable."],
      ["eMBB buffer cap", "Downlink buffer reduced from 4 MB to 384 kB.",
       "Most of eMBB's tail delay was standing queue, not shortage of airtime. Early evidence: p95 "
       "382 ms vs 956 ms — provisional until the full campaign."],
      ["6G profile", "Numerology 3: 0.125 ms slots, same 100 MHz carrier.",
       "Halves scheduling latency, the dominant term in the URLLC budget at this scale. Early "
       "evidence: URLLC median 1 ms → 0.5 ms, 71 % within 0.5 ms in a 2 s test — provisional."]),

    H3("34.8 Step 14: campaign, packaging and analysis"),
    B("**Plan.** 22 runs: five configurations × two scenarios × two seeds, plus two 6G-profile runs; "
      "`orch_v1` included so v2-vs-v1 is measured on the identical network. A 6-run `core` plan (about "
      "1.5 days) answers the central question if the full plan is too long.",
      "**Sizing.** `recommend.py` budgets 2 GB per run and caps parallelism at the physical core count "
      "— the correction after Linux OOM-killed two runs of the first attempt at 8-way parallelism in "
      "11 GB.",
      "**Procedure.** `setup.sh` (builds and verifies) → `selftest.sh` (about 15 minutes) → `run.sh` → "
      "`progress.sh` → `pack.sh`, with a `MANIFEST.sha256` over 45 files checked at unpack time.",
      "**What returns.** `windows.jsonl` and `meta.json` per run, plus generated summaries: enough to "
      "recompute every figure independently.",
      "**Analysis on return.** `check_runs.py` for completeness, `summary.py` for the tables, then "
      "orch vs orch_v1 vs orch_reactive vs the three baselines in both scenarios, the 6G runs against "
      "numerology 2, and the whole thing cross-checked against v1 and against the August study."),

    # ──────────────────────────────────────────────── 35
    H2("35. The decisions, and what was rejected"),
    T(["Decision", "Alternative rejected", "Why"],
      ["Rules allocate, AI only forecasts", "End-to-end learned allocation (e.g. deep RL)",
       "Auditability. An operator must be able to ask why a slice got 12 % of the airtime, and get an "
       "answer, and an audit must be able to verify it."],
      ["Window-level SLA scoring", "Run-level means",
       "A mean hides exactly the seconds an SLA exists to protect."],
      ["Pinball loss", "MSE", "Under- and over-prediction have different costs in this system."],
      ["Per-slice model selection", "One model for all slices",
       "The three traffic families have nothing in common statistically."],
      ["Leave-one-seed-out CV", "Random train/test split",
       "A random split leaks the same radio realisation into both halves."],
      ["Fix the simulator, publish the fixes", "Work around the faults quietly",
       "Every reported number depended on them, and two of the five would have flattered our results."],
      ["Default build, not the release build", "Optimised release build",
       "Measured byte-identical output but only ~10 % faster — not worth the divergence risk."],
      ["Threshold handover mode", "FixedTtt (fewer handovers)",
       "Measured 89.6 % vs 64.6 % URLLC within budget. Evidence beat intuition."],
      ["Small experiment first, large second", "Go straight to the large campaign",
       "All five defects were found on the cheap configuration. Finding them at 40 hours per run would "
       "have cost weeks."],
      ["Generated checklist reporting 19/20", "A hand-written conclusions section",
       "The one failure is the most interesting result in the project."]),

    # ──────────────────────────────────────────────── 36
    H2("36. What would prove this project wrong"),
    P("A claim that cannot fail is not a result. These are the specific outcomes that would falsify "
      "what we say, and they are all things the large campaign can produce."),
    B("**`orch` is no better than `orch_reactive` in the in-contract scenario too.** This one has "
      "already happened on one cell: the v1.1 eight-seed test found no significant difference in "
      "either scenario. On this evidence prediction adds nothing once the scheduler is correct, and the "
      "honest conclusion is 'fix your scheduler before adding AI'. A scenario where allocation lag "
      "causes the misses could still show a benefit.",
      "**The baselines close the gap at scale.** If a fixed split performs near 1 % across three cells, "
      "the gain measured at one cell was an artefact of the small configuration.",
      "**The eMBB buffer cap does not hold up at full length.** The 382 ms figure comes from a "
      "compressed test; a full run could show the tail returning.",
      "**The 6G profile's latency gain disappears under real load.** 0.5 ms median was measured in a "
      "2 s test with light traffic; overheads may eat it at 51 UEs.",
      "**`orch_v1` matches `orch` on the new network.** Then v2's changes are neutral and should be "
      "reported as such.",
      "**The URLLC stall recurs and is not explained by radio outages.** One of the five worst cases is "
      "already unexplained; if the pattern persists, the reliability claim needs weakening."),
    NOTE("This is why v1 was frozen before v2 began, and why `orch_v1` runs inside the v2 campaign: so "
         "that any of these outcomes can be demonstrated on identical ground rather than argued about."),

    # ──────────────────────────────────────────────── 37
    H2("37. From here to a real network"),
    T(["Stage", "What it involves", "What it would prove"],
      ["Now — simulation", "ns-3 with a correct slice-aware scheduler, measured over seeds and "
       "scenarios: v1 (3 seeds) and v1.1 (8 seeds), written up as an IEEE-format paper.", "The control logic is sound and the gains are real inside the model."],
      ["Next — software RAN", "The same orchestrator driving OpenAirInterface or srsRAN over real "
       "radios in a lab.", "The gains survive real hardware timing, real channels and real protocol "
       "stacks."],
      ["Then — RIC integration", "Package the controller as a Near-RT RIC xApp with E2 as the "
       "interface, so it plugs into an O-RAN deployment rather than into our scenario file.",
       "It fits the architecture operators are actually building."],
      ["Then — closed-loop anomaly response", "Let the monitor's output feed admission and allocation, "
       "with a safe fallback.", "The remaining open loop in the design is closed."],
      ["Then — field trial", "A private campus network with genuine tenants and genuine penalties.",
       "The only test that matters commercially."]),
    P("Each stage keeps the same discipline: write the promise as numbers, measure in windows, compare "
      "against the ordinary way of doing it, generate the verdict from the raw data, and report the "
      "checks that fail alongside the ones that pass."),
    KEY("If you remember one sentence from this guide: **the contribution is not the neural network — "
        "it is a controller whose every decision can be explained and audited, measured honestly enough "
        "that it reports the one test it loses.**"),
]
