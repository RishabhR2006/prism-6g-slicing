# -*- coding: utf-8 -*-
"""PRISM study guide — Part 2a: technical foundations (architecture → theory)."""
from guide_part1 import H1, H2, H3, P, B, N, T, NOTE, KEY, CODE

PART2A = [
    H1("Part 2 — The same material, technically"),
    P("Part 2 assumes you have read Part 1. It uses the standard vocabulary, gives the actual numbers, "
      "and names the specifications. Nothing here contradicts Part 1; it is the same story at "
      "engineering resolution."),

    # ──────────────────────────────────────────────── 14
    H2("14. Network architecture"),
    H3("14.1 The three domains"),
    T(["Domain", "Contents", "Notes"],
      ["UE", "User Equipment: modem, SIM/USIM, protocol stack", "Identified by IMSI (permanent) and "
       "C-RNTI (temporary, per cell). A UE holds one or more radio bearers."],
      ["RAN", "Radio Access Network: gNB (5G) or eNB (4G)", "Can be split into CU (central unit, upper "
       "layers), DU (distributed unit, MAC/PHY-high) and RU (radio unit). Interfaces: F1 (CU↔DU), "
       "Uu (UE↔gNB), Xn/X2 (gNB↔gNB)."],
      ["Core", "5GC: AMF, SMF, UPF, PCF, NSSF, UDM …", "AMF handles registration and mobility, SMF "
       "sessions, UPF forwards user traffic, PCF holds policy, NSSF selects the slice. In 4G the "
       "equivalent EPC has MME, SGW, PGW."]),
    P("**EN-DC (E-UTRAN New Radio Dual Connectivity)** is the arrangement our simulation uses and the "
      "one most real 5G deployments started with: the UE keeps an LTE anchor for control signalling and "
      "uses the 5G NR carrier for data. It matters here because when the NR link fails, traffic can "
      "fall back to LTE — and a bug in that fallback (a UE stranded on LTE forever) was one of the "
      "four defects we found."),
    H3("14.2 Where an AI controller is allowed to live (O-RAN)"),
    T(["Element", "Timescale", "What runs there"],
      ["Non-RT RIC", "> 1 second", "rApps: policy, training, long-term optimisation. Talks to the "
       "Near-RT RIC over the A1 interface."],
      ["Near-RT RIC", "10 ms – 1 s", "xApps: real-time control of the RAN over the E2 interface. "
       "**This is exactly where PRISM's 100 ms control loop belongs.**"],
      ["SMO / O1", "minutes", "Service management and orchestration, configuration, fault management."]),

    # ──────────────────────────────────────────────── 15
    H2("15. The radio layer in detail"),
    H3("15.1 OFDM, numerology and the resource grid"),
    P("5G NR transmits on many narrow subcarriers at once (OFDM). The spacing between subcarriers is "
      "set by the **numerology** μ: subcarrier spacing = 15 × 2^μ kHz, and slot length = 1 / 2^μ "
      "milliseconds. Every slot has 14 OFDM symbols regardless of μ."),
    T(["μ", "Subcarrier spacing", "Slot length", "Typical use"],
      ["0", "15 kHz", "1 ms", "Low bands, wide coverage (LTE-like)"],
      ["1", "30 kHz", "0.5 ms", "Mid-band 5G, most common"],
      ["2", "60 kHz", "0.25 ms", "**Our 5G configuration** (n78, 3.5 GHz, 100 MHz)"],
      ["3", "120 kHz", "0.125 ms", "mmWave today; **our 6G-style profile**"]),
    P("A **PRB (Physical Resource Block)** is 12 subcarriers for one slot — the smallest unit normally "
      "allocated. At 60 kHz spacing, a 100 MHz carrier holds about 139 PRBs."),
    NOTE("Important detail about our simulator: the ns-3 mmWave module schedules **TDMA** — one UE owns "
         "all subcarriers for a whole OFDM symbol. So in our code the unit of allocation is an **OFDM "
         "symbol per slot**, not a PRB: 14 symbols per slot, minus 2 for control, leaves 12 data symbols "
         "to divide between slices every 0.25 ms."),
    H3("15.2 From radio quality to bits"),
    N("The UE measures the channel and reports a **CQI (Channel Quality Indicator)**, 0–15.",
      "The scheduler maps CQI to an **MCS (Modulation and Coding Scheme)**: how many bits per symbol "
      "(QPSK → 256QAM) and how much error-correcting redundancy.",
      "MCS plus the number of allocated symbols gives the **TBS (Transport Block Size)** — the actual "
      "number of bits that can be sent in that allocation.",
      "If the block fails, **HARQ (Hybrid Automatic Repeat reQuest)** retransmits it and the receiver "
      "combines the attempts. Each UE runs several parallel HARQ processes; feedback is ACK or NACK."),
    P("Consequence that matters for slicing: **a slice's capacity is not a fixed number of Mbps.** The "
      "same symbol carries far fewer bits for a UE in poor coverage. A guarantee expressed in Mbps must "
      "therefore be converted into symbols using each slice's *measured* efficiency, and re-converted "
      "whenever conditions change. PRISM does this every 100 ms."),
    H3("15.3 Propagation, and why quality changes"),
    B("**Path loss** — signal weakens with distance (and faster at higher frequencies).",
      "**Shadowing** — buildings and bodies block the path; modelled statistically.",
      "**Multipath fading** — reflections arrive out of step and can cancel each other.",
      "**Blockage** — in the 3GPP channel model used here, links switch between line-of-sight and "
      "non-line-of-sight; our simulation redraws these conditions every 100 ms.",
      "**Beamforming** — the 64-element antenna array focuses energy toward a UE, which is what makes "
      "these bands usable at all.",
      "**SINR (Signal to Interference plus Noise Ratio)** summarises all of it into one number that "
      "determines CQI, and therefore capacity."),

    # ──────────────────────────────────────────────── 16
    H2("16. The protocol stack, layer by layer"),
    T(["Layer", "Job", "Why this project cares"],
      ["SDAP", "Maps QoS flows onto radio bearers (5G only)", "The point where a slice's traffic becomes "
       "identifiable at the radio."],
      ["PDCP", "Sequence numbering, ciphering, header compression, reordering, duplication", "In EN-DC "
       "it decides whether a packet goes over the LTE leg or the NR leg."],
      ["RLC", "Segmentation and, in AM, retransmission", "**AM (Acknowledged Mode)** guarantees delivery "
       "using status reports; **UM** does not. The August study had to disable AM because it crashed the "
       "simulator; we kept it and fixed the crash instead."],
      ["MAC", "Scheduling, HARQ, logical channel prioritisation, buffer status reports", "**This is "
       "where PRISM's decisions are executed.** The scheduler is the component we modified."],
      ["PHY", "Modulation, coding, antennas, the actual waveform", "Determines how many bits an "
       "allocation carries."]),
    P("Two mechanisms inside this stack caused real problems in our work, and both are worth "
      "understanding:"),
    B("**RLC AM needs the uplink even for downlink traffic.** The receiver must send status reports "
      "saying what arrived. If the scheduler is busy pushing downlink data and never grants the UE an "
      "uplink turn, those reports never arrive, the transmit window stalls, and the downlink "
      "**deadlocks** — throughput falls to zero and never recovers. We hit exactly this at the "
      "flash-crowd peak and fixed it by always granting a first uplink symbol to backlogged UEs.",
      "**HARQ feedback outlives a handover.** When a UE moves to another cell, the old cell deletes its "
      "state — but feedback already in flight still arrives. The stock ns-3 scheduler treats that as a "
      "fatal error and aborts the run (and its uplink path reads freed state). This is almost certainly "
      "the crash the August study saw every 5–33 seconds. PRISM discards such stale feedback and counts it."),

    # ──────────────────────────────────────────────── 17
    H2("17. QoS in 3GPP: 5QI, GBR and the contract"),
    P("Every QoS flow carries a **5QI (5G QoS Identifier)**, an index into a standardised table "
      "(TS 23.501, Table 5.7.4-1). The table fixes four things per class: resource type, priority level "
      "(lower = more important), **PDB (Packet Delay Budget)** and **PER (Packet Error Rate)**."),
    T(["5QI", "Resource type", "Priority", "PDB", "PER", "Example service"],
      ["1", "GBR", "20", "100 ms", "10⁻²", "Conversational voice"],
      ["2", "GBR", "40", "150 ms", "10⁻³", "Conversational video"],
      ["3", "GBR", "30", "50 ms", "10⁻³", "Real-time gaming, V2X"],
      ["7", "Non-GBR", "70", "100 ms", "10⁻³", "Live streaming"],
      ["9", "Non-GBR", "90", "300 ms", "10⁻⁶", "Default bearer, buffered video"],
      ["82", "Delay-critical GBR", "19", "10 ms", "10⁻⁴", "Discrete automation (robots)"],
      ["85", "Delay-critical GBR", "21", "5 ms", "10⁻⁵", "Electricity distribution"]),
    B("**GBR (Guaranteed Bit Rate)** flows have a rate the network commits to; **non-GBR** flows get "
      "what is available.",
      "**Delay-critical GBR** additionally means packets later than the PDB count as lost, not merely "
      "late — which is precisely the URLLC semantics.",
      "**ARP (Allocation and Retention Priority)** decides who gets dropped when admission control has "
      "to choose.",
      "Our four slices use 5QI-style priority levels 19 (URLLC), 68 (eMBB-1), 70 (eMBB-2) and 90 (MIoT) "
      "so that the ordering mirrors the standard table."),
    KEY("PRISM's per-window verdict implements this contract literally: a slice passes a 100 ms window "
        "only if its throughput guarantee, its delay budget and its loss target are **all** met at once. "
        "For URLLC the delay test is the strict one — 99.999 % of that window's packets within 1 ms, "
        "with losses counted as late."),

    # ──────────────────────────────────────────────── 18
    H2("18. Slicing in the standards"),
    H3("18.1 Identity and structure"),
    T(["Term", "Meaning"],
      ["S-NSSAI", "Single Network Slice Selection Assistance Information — the slice's identifier: an "
       "8-bit SST plus an optional 24-bit SD (Slice Differentiator) to separate tenants using the same "
       "type."],
      ["SST", "Slice/Service Type. Standardised values: 1 = eMBB, 2 = URLLC, 3 = MIoT, 4 = V2X, 5 = HMTC."],
      ["NSI", "Network Slice Instance — the end-to-end slice actually created for a tenant."],
      ["NSSI", "Network Slice Subnet Instance — the part of it in one domain, e.g. the RAN. PRISM manages "
       "a RAN NSSI."],
      ["NSSF", "The core function that picks which slice a UE's session belongs to."]),
    H3("18.2 The management specifications"),
    T(["Spec", "Title (short)", "What we take from it"],
      ["TS 28.530", "Management and orchestration concepts", "The vocabulary: what a slice is, who the "
       "actors are, what lifecycle means."],
      ["TS 28.531", "Provisioning of network slicing", "The five operations we implement literally: "
       "allocateNsi, activateNsi, modifyNsi, deactivateNsi, deallocateNsi."],
      ["TS 28.541", "Network Resource Model (NRM)", "The attributes of a ServiceProfile / SliceProfile: "
       "latency, dLThptPerSlice, uLThptPerSlice, reliability, maxNumberofUEs, resourceSharingLevel, "
       "jitter, survivalTime. Our slice catalogue mirrors these field names."],
      ["TS 23.501", "System architecture", "The 5QI table, GBR semantics, QoS flows."],
      ["RFC 9543 (IETF)", "Network slices in IETF-technology networks", "How the promise extends across "
       "the transport between sites, expressed as SLOs (one-way delay, delay variation, loss, "
       "guaranteed bandwidth) and SLEs. Our slice records carry an RFC 9543 view alongside the 3GPP one."]),
    H3("18.3 Isolation and resource sharing"),
    P("TS 28.541 lets a slice declare a **resourceSharingLevel**: *shared* (may borrow idle capacity) or "
      "*non-shared* (strictly reserved). This is the formal hook for the behaviour everyone assumes "
      "slicing provides — that one tenant cannot damage another. In practice isolation must be "
      "*enforced* by three mechanisms working together, all of which PRISM implements: a guaranteed "
      "floor per slice, a cap so no slice can take more than its maximum share, and a **policer** that "
      "stops a slice which is exceeding its contract from pre-empting anyone else."),

    # ──────────────────────────────────────────────── 19
    H2("19. The mathematics of an SLA"),
    H3("19.1 Percentiles and the tail"),
    P("For a delay budget D and reliability R, the requirement is: the fraction of packets with delay "
      "≤ D must be at least R. Equivalently, the (1−R) quantile of the delay distribution must be below "
      "D. For URLLC with R = 99.999 %, that is the 99.999th percentile — one packet in 100,000."),
    P("Measuring such a tail needs a lot of packets. In a 100 ms window with, say, 5,000 URLLC packets "
      "you cannot even observe 10⁻⁵ behaviour; you can only observe it over the whole run. This is why "
      "we report both a per-window verdict (did this window meet the contract?) and run-level "
      "percentiles (p50, p95, p99, p99.999) computed over millions of packets."),
    H3("19.2 Jitter, goodput, and other definitions we fixed in advance"),
    T(["Quantity", "Our definition", "Why it matters"],
      ["Jitter", "p99 − p50 of the delay distribution", "A single number that captures 'how much worse "
       "the bad packets are than the typical one'."],
      ["Lost packet", "Not delivered within 1 second of being sent", "Without a cut-off, a packet stuck "
       "in a queue forever would never be counted as lost, flattering the results."],
      ["Throughput", "Bits actually delivered to the receiving application per second", "Not bits "
       "transmitted — retransmissions must not count twice."],
      ["In contract", "Offered traffic within the slice's GBR over the window", "Latency and loss "
       "targets are only binding while the tenant keeps to their side."]),
    H3("19.3 Admission control"),
    P("Admission is an arithmetic test, not a judgement call. PRISM applies two, in this order:"),
    B("**R6 (static).** The sum of contracted guarantees of all committed and active slices, plus the "
      "newcomer's guarantee, must fit within 85 % of the carrier. The 15 % headroom absorbs fading and "
      "retransmissions.",
      "**R6b (predictive).** The same test is repeated with each running slice sized by "
      "max(its guarantee, its forecast demand), each capped at its maximum share. A slice is refused if "
      "the near future, not just the paperwork, leaves no room. R6b can only ever reject something R6 "
      "would have accepted — it never admits more."),

    # ──────────────────────────────────────────────── 20
    H2("20. Scheduling theory, and what PRISM actually does"),
    H3("20.1 The classical options"),
    T(["Discipline", "Rule", "Weakness"],
      ["Round robin", "Everyone in turn", "Ignores both contracts and channel quality."],
      ["Proportional fair", "Favour users whose current rate is good relative to their average", "Maximises "
       "cell throughput, but knows nothing about slices or deadlines."],
      ["Strict priority", "Always serve the top class first", "Starves lower classes — visible in our "
       "results as MIoT and eMBB-2 falling to ~70–82 % compliance."],
      ["Weighted fair queueing", "Shares in fixed proportions", "Cannot adapt when a slice's efficiency "
       "or demand changes."],
      ["Token bucket policing", "Meter traffic against a contracted rate", "Not a scheduler by itself, "
       "but the right tool for enforcing 'in contract'."]),
    H3("20.2 PRISM's allocation rules"),
    P("Every 100 ms the orchestrator computes a quota per slice, in this strict order. The rule numbers "
      "are the ones used throughout our code and reports."),
    T(["Rule", "What it does"],
      ["R1", "The sum of all quotas never exceeds the carrier."],
      ["R2a", "Connection-priority slices (mMTC) receive a minimum access floor first, so a slice with "
       "thousands of devices never goes completely silent."],
      ["R2", "Each active slice receives min(need, contracted guarantee), in 5QI priority order. The "
       "guarantee is converted from Mbps into symbols at the slice's **measured** efficiency, so it does "
       "not shrink when the channel degrades."],
      ["R3", "Delay-critical slices are served next, up to their maximum share."],
      ["R4", "Whatever remains goes to unmet demand in priority order; ties are split by SLA risk."],
      ["R5", "No slice exceeds its maximum share; unused capacity returns to a shared pool."],
      ["R6 / R6b", "Admission control, as above."],
      ["R7", "Quota reductions are rate-limited (fast up, slow down) so a slice is not yo-yoed, except "
       "where a reduction is needed to honour another slice's guarantee."]),
    P("Below the orchestrator, the MAC scheduler enforces four further behaviours we had to add, each "
      "found by measurement and each verified with an on/off comparison:"),
    B("**Delay-critical first within the slot** — URLLC's data is placed before other traffic in the "
      "slot, instead of behind retransmissions.",
      "**Guarantee credit is not paid ahead of a deadline** — a slice's banked guarantee cannot delay a "
      "packet that would otherwise miss its 1 ms budget, *provided that slice is within contract*.",
      "**Contract policer (token bucket in bits, refilled at the GBR, one window deep)** — a slice "
      "breaching its contract loses this privilege, which is what keeps isolation real.",
      "**Uplink-first for backlogged UEs** — the fix for the RLC AM deadlock described in §16."),

    # ──────────────────────────────────────────────── 21
    H2("21. Machine learning, used carefully"),
    H3("21.1 Forecasting demand"),
    P("The task: given the last few 100 ms measurements of a slice's demand, predict the **peak** demand "
      "over the next three windows (300 ms). Peak rather than mean, because provisioning for the average "
      "of a bursty signal guarantees you are late for the burst."),
    T(["Model", "How it works", "Verdict on our data"],
      ["Persistence", "Predict the last value", "Unbeatable for URLLC — its traffic is near-constant. "
       "A strong baseline that embarrasses complex models."],
      ["EWMA / Holt", "Exponentially weighted average, optionally with a trend term", "Smooth but lags "
       "at ramps."],
      ["Linear autoregression on log demand", "Weighted sum of recent values", "Competitive, cheap, "
       "fully explainable."],
      ["GRU / LSTM", "Recurrent neural networks with a learned memory", "Best for eMBB video, whose "
       "demand has structure: the GRU is our winner there. The LSTM, added in v1.1, won for no slice."],
      ["Transformer", "Self-attention over the history", "Needs long sequences to pay off; on 5-step "
       "histories it lost to the GRU — a finding, not a failure. In v1.1, with a 30-period history "
       "and pinball loss, it won for mMTC and now runs live (§24.5)."]),
    P("**Losses and metrics.** Mean squared error trains a *mean* predictor; **pinball (quantile) loss** "
      "trains a *conservative* predictor, which is what a latency-critical slice wants. We report "
      "**MAPE** (mean absolute percentage error), **RMSE**, and the **under-provision rate** — how often "
      "the forecast was below the truth — because under-forecasting and over-forecasting have completely "
      "different costs."),
    P("**Honest evaluation.** Models were trained on some random seeds and scored on a seed they had "
      "never seen (leave-one-seed-out cross-validation), the selection rule was written down before "
      "looking at results, and the pure-Python version that runs inside the control loop was checked "
      "against the PyTorch original to within 0.00005 %."),
    H3("21.2 Anomaly detection"),
    T(["Method", "Idea", "Where it fits"],
      ["Isolation Forest", "Random splits isolate rare points quickly", "Fast first-stage screen "
       "(used in the August study)."],
      ["Autoencoder", "Learns to reconstruct normal data; anomalies reconstruct badly", "Second-stage "
       "confirmation (August study)."],
      ["Robust statistics", "Compare a short-term level to a slow baseline, scaled by usual spread", "What "
       "PRISM v2 uses: two channels — one for sudden bursts, one for gradual ramps — plus confirmation "
       "and an alarm hold-off."]),
    P("Metrics are precision (what fraction of alarms were real), recall (what fraction of real events "
      "were caught), F1 (their harmonic mean) and false-alarm rate. On a held-out seed, PRISM v2's "
      "monitor caught 6 of 6 scripted events with 0 false alarms and about 1 second of delay."),
    NOTE("Deliberate design choice: the monitor **only reports**. It does not change any allocation. "
         "That keeps the comparison between configurations clean — any difference in results comes from "
         "the orchestrator, not from an unproven reflex."),
    H3("21.3 Why not reinforcement learning?"),
    P("RL is the obvious suggestion for resource allocation, and it was deliberately not used. Three "
      "reasons: a learned policy cannot be audited against a contract line by line; training needs "
      "millions of interactions, and one simulated second costs about 17 minutes of computer time; and "
      "an RL agent that violates an SLA in an unexplainable way is unusable in a system where the SLA "
      "is a commercial promise. The rules-plus-forecast design keeps every decision explainable, which "
      "is why the rule audit can report zero violations in 14,400 checks."),
]
