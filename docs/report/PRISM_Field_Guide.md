# PRISM Field Guide: everything behind AI-driven network slicing in 6G

*Plain English first, then the engineering. Written 29 September 2026, Part 3 added 4 October 2026, v1.1 results added 14 December 2026. The same text is in `PRISM_Complete_Study_Guide.docx` and `.html`.*

## Contents

- **Part 1 — The whole field in plain English**
  - 1. What a mobile network is actually made of
  - 2. What actually happens when you send something
  - 3. Radio: the thing everybody has to share
  - 4. The generations, and why 6G is a different kind of problem
  - 5. Network slicing: the idea
  - 6. SLA — the promise, and how it is measured
  - 7. Who decides the rules: standards bodies
  - 8. The life of a slice
  - 9. Where AI actually fits (and where it does not)
  - 10. Why we simulate instead of using real equipment
  - 11. What this project (PRISM) actually does
  - 12. How we know whether it works
  - 13. What is genuinely hard, stated honestly
- **Part 2 — The same material, technically**
  - 14. Network architecture
  - 15. The radio layer in detail
  - 16. The protocol stack, layer by layer
  - 17. QoS in 3GPP: 5QI, GBR and the contract
  - 18. Slicing in the standards
  - 19. The mathematics of an SLA
  - 20. Scheduling theory, and what PRISM actually does
  - 21. Machine learning, used carefully
  - 22. Simulation methodology
  - 23. PRISM in technical detail
  - 24. Experimental design and what we found
  - 25. The large-scale campaign
  - 26. Limitations and threats to validity
  - 27. Glossary
  - 28. Questions you should be able to answer
  - 29. Where to read more
- **Part 3 — Why this project exists, and how every step is done**
  - 30. Why this project is being done
  - 31. What problems this actually solves
  - 32. What makes this hard
  - 33. Every step of the project, in plain English
  - 34. The same fourteen steps, technically
  - 35. The decisions, and what was rejected
  - 36. What would prove this project wrong
  - 37. From here to a real network

# Part 1 — The whole field in plain English

This part assumes nothing. No jargon is used before it is explained, and every technical word that appears later in Part 2 is introduced here in everyday language first. If you read only Part 1, you will still be able to follow a conversation about this project and defend it.

## 1. What a mobile network is actually made of

When you use your phone, four things are involved. Understanding these four is enough to understand almost everything else.

| Piece | Everyday name | What it really does |
|---|---|---|
| The device | Your phone | Turns your data into radio waves and back again. In the standards it is called a UE (User Equipment) — a phone, a car, a sensor, a robot. |
| The mast | The cell tower | The radio station your phone talks to. Called a base station; in 4G an eNB, in 5G a gNB. One mast covers an area called a cell. |
| The core | The invisible middle | A set of computers that know who you are, whether you have paid, where you are, and where to send your data next. |
| The internet | Everything else | YouTube, WhatsApp servers, your bank — the actual destination. |

So your video call goes: **phone → mast → core → internet → back again**, about fifty times a second, without you noticing.

## 2. What actually happens when you send something

Nothing travels as a single lump. Everything is chopped into small pieces called **packets** — each roughly the size of a text message or smaller. A one-second video clip may be thousands of packets. Each packet is labelled, sent, and reassembled at the other end.

1. Your app hands a packet to the phone's radio software.
2. The phone asks the mast for permission to transmit. It cannot just shout — everyone shares the same airwaves, so the mast decides who speaks when.
3. The mast grants a tiny slot of time. The packet goes over the air.
4. The mast passes it to the core, which passes it to the internet.
5. The reply comes back the same way.

Two numbers describe how well this went. **Delay** (also called latency): how long a packet took, measured in milliseconds — thousandths of a second. **Throughput**: how many packets per second you get, usually expressed as megabits per second (Mbps). A third matters just as much: **loss** — packets that never arrived at all.

> **Note.** A useful sense of scale: a blink is about 100 milliseconds. A factory robot's emergency command must arrive in 1 millisecond — a hundred times faster than a blink.

## 3. Radio: the thing everybody has to share

This is the heart of the whole problem, and it is worth being precise about.

Radio is not like a cable. A cable can be added. Radio is a fixed, finite natural resource: a band of frequencies, licensed by the government, that the mast is allowed to use. Our simulated network uses a 100 MHz band at 3.5 GHz — a typical 5G allocation in India and Europe.

That band is shared in **time**. The mast slices every second into thousands of tiny intervals and decides, interval by interval, which device gets to transmit. In our network one interval is a quarter of a millisecond, so the mast makes **4,000 decisions every second**. That decision — who gets the airwaves right now — is called **scheduling**, and it is the single most important mechanism in this project.

Two more facts about radio that explain most surprises:

- **Quality changes constantly.** Move behind a wall, turn your body, let a bus pass, and the signal weakens. When the signal is weaker the same slot of time carries fewer bits, so capacity is not a fixed number — it changes second by second, per device.
- **Capacity is shared, not personal.** If a mast can deliver 150 Mbps in total and ten people want 30 Mbps each, someone is not getting what they asked for. There is no extra capacity to conjure. The only question is who suffers — and that is a policy decision.

## 4. The generations, and why 6G is a different kind of problem

| Generation | Roughly when | The headline change |
|---|---|---|
| 1G | 1980s | Analogue voice calls. No data. |
| 2G (GSM) | 1990s | Digital voice, and SMS. First data, painfully slow. |
| 3G | 2000s | Real mobile internet, first video calls. |
| 4G (LTE) | 2010s | Everything becomes internet data, including voice. Streaming becomes normal. |
| 5G (NR) | 2020s | Three things at once: much faster data, very low delay for machines, and huge numbers of devices. Introduces slicing. |
| 6G | ~2030, in research | The network is expected to run itself: predict demand, reconfigure in milliseconds, and hold much harsher promises (0.5 ms, a million devices per square kilometre). |

The important point for this project: **5G already introduced slicing. 6G changes who operates it.** In 5G, slices are largely set up by engineers and left alone. In 6G the network is expected to create, resize and remove slices by itself, faster than any human could react, while proving that one customer's traffic never damages another's.

## 5. Network slicing: the idea

Imagine one motorway. On it you have ambulances, delivery lorries and a million postmen on bicycles. They need completely different things: the ambulance needs to never be blocked, the lorry needs a wide lane, the postmen just need to get through eventually.

A **network slice** is a lane painted on that motorway: a logical private network carved out of one physical network, with its own promise about speed, delay and reliability. The customers using a slice (a factory, a stadium operator, a utility company) are called **tenants**.

The standards group the promises into three families:

| Family | Full name | Who uses it | What it needs |
|---|---|---|---|
| URLLC | Ultra-Reliable Low-Latency Communication | Factory robots, self-driving cars, remote surgery | Tiny messages that must arrive within about 1 ms, essentially always. Late equals useless — and possibly dangerous. |
| eMBB | Enhanced Mobile Broadband | Video streaming, video calls, browsing | Large, steady bandwidth. A little delay is fine; running out of speed is not. |
| mMTC / mIoT | Massive Machine-Type Communication | Water meters, parking sensors, farm sensors | Each message is tiny and rare, but there can be a million devices. What matters is that everybody eventually gets through. |

> **Key point.** The whole difficulty is that these three share one radio. Serve the video perfectly and the robot's command waits behind it. Protect the robot at all costs and the sensors never get a turn. Somebody must arbitrate, continuously.

## 6. SLA — the promise, and how it is measured

An **SLA (Service Level Agreement)** is the contract between the network operator and the tenant. It is not marketing language; it is a set of numbers, and money usually depends on meeting them.

| Promise | In plain words | Typical example |
|---|---|---|
| Latency | How long a packet may take | URLLC: 1 ms. Video: 100 ms. |
| Throughput | How much data per second is guaranteed | 60 Mbps for a video slice. |
| Reliability | What fraction must arrive in time | 99.999 % — meaning at most 1 in 100,000 may be late. |
| Jitter | How much the delay is allowed to wobble | A steady 20 ms is better than 5 ms that sometimes becomes 200 ms. |
| Availability | How much of the time the service must exist at all | 99.99 % of the year. |

Two things about these numbers trip people up, and both matter for this project:

- **Averages hide the problem.** If 999 packets arrive in 1 ms and one takes 400 ms, the average looks excellent and the robot still crashed. That is why serious work quotes **percentiles**: the 99th percentile (p99) is the value that 99 % of packets stay under. The 99.999th percentile is what URLLC actually cares about.
- **A promise only binds if the customer keeps their side.** An SLA says 'you may send up to 20 Mbps and we will deliver it within 1 ms'. If the tenant sends 60 Mbps, the operator is not obliged to serve the excess — and must not let that excess damage other tenants. This is called staying **in contract**, and enforcing it is a real piece of engineering.

## 7. Who decides the rules: standards bodies

Networks from different vendors have to work together, so the rules are written down publicly by standards organisations. Four matter here.

| Body | What it is | What it gives us |
|---|---|---|
| 3GPP | The global partnership that writes the mobile standards themselves (GSM, LTE, 5G NR, and now 6G) | The definition of slices, the quality classes, and the management operations we implement. Documents are called TS (Technical Specification) plus a number. |
| O-RAN Alliance | An industry group pushing open, multi-vendor radio networks with built-in places for AI | The idea of a 'RIC' — a controller where software like ours legitimately belongs. |
| IETF | The internet's standards body | How slices extend across the transport network between sites (RFC 9543). |
| ITU-R | The UN agency for radio spectrum | The top-level targets each generation must meet — including the 6G numbers we are chasing. |

Three 3GPP documents are worth knowing by name, because our project implements them: **TS 28.530** (what slice management means), **TS 28.531** (the actual operations: create a slice, activate it, change it, deactivate it, delete it) and **TS 23.501** (the quality classes, the 5QI table). You do not need to read them to understand this work, but naming them correctly is the difference between sounding informed and sounding vague.

## 8. The life of a slice

A slice is not permanent furniture. It is created for a customer, lives for a while, changes size, and is eventually removed. 3GPP calls these steps by specific names, and our software performs each one:

| Step | Standard name | In plain words |
|---|---|---|
| Create | allocateNsi | A tenant asks for a slice. The network checks whether it can honour the promise without breaking existing ones, and accepts or refuses. Refusing is a feature, not a failure — over-promising is how everyone's service degrades. |
| Switch on | activateNsi | The slice starts carrying real traffic. |
| Resize | modifyNsi | Its share of the radio goes up or down. In our system this happens ten times a second, automatically. |
| Switch off | deactivateNsi | The slice stops carrying traffic; its resources return to the pool. |
| Delete | deallocateNsi | The slice is removed entirely. |

The decision at the 'create' step is called **admission control**. It is exactly the same idea as a restaurant refusing a booking it cannot seat: unpleasant, but better than seating everyone and serving nobody.

## 9. Where AI actually fits (and where it does not)

'AI' here does not mean a chatbot. It means three specific, modest jobs:

| Job | What it does | Why a human cannot |
|---|---|---|
| Predict | Looks at the last few seconds of traffic and estimates the next few hundred milliseconds | So capacity is moved **before** the surge, not after the complaints. Humans cannot react in 300 ms. |
| Decide | Divides the radio between slices, according to rules, every 100 ms | Thousands of decisions per hour, each needing consistency with a contract. |
| Detect | Flags when a slice starts behaving abnormally | A person watching dashboards notices minutes later; by then the SLA is already broken. |

Equally important is what AI does **not** do here. It does not invent the rules — the contracts and priorities come from the SLAs. It does not get to break isolation because it 'thinks' one tenant matters more. Every decision our system makes is checked against written rules afterwards, and any violation is recorded. In a field where a wrong decision can cost a factory real money, an unexplainable AI is not acceptable.

## 10. Why we simulate instead of using real equipment

A real 5G test network with three masts, spectrum licences and 51 devices costs a fortune and cannot be rewound. A **simulator** recreates the whole thing in software: the radio waves, the packets, the queues, the protocols, the interference. We use **ns-3**, the standard open-source network simulator used in research, with an add-on that models 5G (and the O-RAN architecture).

- **Everything is measurable.** You can see every packet's fate, which no real network lets you do.
- **Everything is repeatable.** The same input gives exactly the same output, so a change can be proven to be the cause of an improvement.
- **Everything is free** except time — and time is the catch. Simulating the radio in this much detail costs roughly 17 minutes of computer time for one second of network time on a normal laptop.

> **Note.** This is why a two-minute experiment takes about 40 hours, and why the large-scale campaign is measured in days. Nothing is wrong when that happens; it is the price of modelling every packet.

## 11. What this project (PRISM) actually does

In one sentence: **PRISM is the referee that decides, ten times a second, how much of the radio each slice gets — and it does so using predictions, written rules, and enforced contracts.**

The loop it runs, every 100 milliseconds:

1. **Measure.** The simulated network reports, for each slice: how much traffic arrived, how much was delivered, the delays, the queue lengths, the losses.
2. **Predict.** A trained model estimates each slice's demand over the next 300 milliseconds, so the network can prepare rather than react.
3. **Decide.** Rules hand out the radio in a fixed order: first the minimum access that sensor slices are guaranteed, then each slice's contracted amount, then the deadline-critical traffic, then whatever is left over by priority.
4. **Enforce.** A slice sending more than its contract cannot take capacity from others. Its extra traffic waits for genuinely spare capacity.
5. **Check.** Every decision is re-examined against the rules and logged with the reason it was made. Any rule broken is counted and reported.

Underneath the orchestrator, we also had to change how the simulated mast itself hands out those quarter-millisecond slots, because the stock scheduler in the simulator served traffic in an order that quietly ruined the robots' deadlines. Four such faults were found and fixed.

Around the loop sit three more pieces: a **lifecycle manager** that performs the create/activate/modify/deactivate/delete operations by the book; an **admission controller** that refuses slices the network cannot honour; and an **anomaly monitor** that raises an alarm when a slice starts behaving strangely.

## 12. How we know whether it works

We do not ask 'is the network fast?'. We ask, for every 100 millisecond window of the experiment: **did each slice get everything its contract promised — speed, delay and reliability, all at once?** If any one of them failed, that window counts as a broken promise for that slice.

Then we run the same traffic under five different ways of managing the radio, and compare:

| Way of managing | What it represents |
|---|---|
| No slicing | What the simulator does out of the box — everyone shares equally. The 'no AI' baseline. |
| Fixed split | Each slice gets a permanent share, like painting permanent lane markings. |
| Strict priority | Always serve the most important slice first. Simple, and brutal to the others. |
| Orchestrator without forecasting | Our system, but reacting only to what has already happened. |
| PRISM (full) | Our system with predictions. |

Two more disciplines make the results trustworthy. We repeat each experiment with different random conditions (**seeds**) so that a lucky run cannot be mistaken for a real effect. And we check that running the identical experiment twice produces identical results, which proves the measurements come from the system and not from chance in the measuring.

## 13. What is genuinely hard, stated honestly

- **The tail, not the average.** Getting 99 % of packets fast is easy. The last 0.001 % is where all the engineering effort goes, and it is exactly what URLLC's promise is about.
- **Physics does not negotiate.** When the demand exceeds what the radio can carry, someone must wait. Good management decides *who* waits, in line with the contracts; it cannot abolish the shortage.
- **Prediction has limits.** A surge that starts abruptly cannot be predicted from the past; the forecast helps with ramps and patterns, not with genuine surprises.
- **Isolation must be enforced, not assumed.** Without an explicit mechanism, a tenant who exceeds their contract silently steals from the others.
- **Simulators have bugs too.** We found and fixed several in the simulator itself, including one that crashed runs whenever a phone moved between masts. Believing a tool blindly is how wrong results get published.

# Part 2 — The same material, technically

Part 2 assumes you have read Part 1. It uses the standard vocabulary, gives the actual numbers, and names the specifications. Nothing here contradicts Part 1; it is the same story at engineering resolution.

## 14. Network architecture

### 14.1 The three domains

| Domain | Contents | Notes |
|---|---|---|
| UE | User Equipment: modem, SIM/USIM, protocol stack | Identified by IMSI (permanent) and C-RNTI (temporary, per cell). A UE holds one or more radio bearers. |
| RAN | Radio Access Network: gNB (5G) or eNB (4G) | Can be split into CU (central unit, upper layers), DU (distributed unit, MAC/PHY-high) and RU (radio unit). Interfaces: F1 (CU↔DU), Uu (UE↔gNB), Xn/X2 (gNB↔gNB). |
| Core | 5GC: AMF, SMF, UPF, PCF, NSSF, UDM … | AMF handles registration and mobility, SMF sessions, UPF forwards user traffic, PCF holds policy, NSSF selects the slice. In 4G the equivalent EPC has MME, SGW, PGW. |

**EN-DC (E-UTRAN New Radio Dual Connectivity)** is the arrangement our simulation uses and the one most real 5G deployments started with: the UE keeps an LTE anchor for control signalling and uses the 5G NR carrier for data. It matters here because when the NR link fails, traffic can fall back to LTE — and a bug in that fallback (a UE stranded on LTE forever) was one of the four defects we found.

### 14.2 Where an AI controller is allowed to live (O-RAN)

| Element | Timescale | What runs there |
|---|---|---|
| Non-RT RIC | > 1 second | rApps: policy, training, long-term optimisation. Talks to the Near-RT RIC over the A1 interface. |
| Near-RT RIC | 10 ms – 1 s | xApps: real-time control of the RAN over the E2 interface. **This is exactly where PRISM's 100 ms control loop belongs.** |
| SMO / O1 | minutes | Service management and orchestration, configuration, fault management. |

## 15. The radio layer in detail

### 15.1 OFDM, numerology and the resource grid

5G NR transmits on many narrow subcarriers at once (OFDM). The spacing between subcarriers is set by the **numerology** μ: subcarrier spacing = 15 × 2^μ kHz, and slot length = 1 / 2^μ milliseconds. Every slot has 14 OFDM symbols regardless of μ.

| μ | Subcarrier spacing | Slot length | Typical use |
|---|---|---|---|
| 0 | 15 kHz | 1 ms | Low bands, wide coverage (LTE-like) |
| 1 | 30 kHz | 0.5 ms | Mid-band 5G, most common |
| 2 | 60 kHz | 0.25 ms | **Our 5G configuration** (n78, 3.5 GHz, 100 MHz) |
| 3 | 120 kHz | 0.125 ms | mmWave today; **our 6G-style profile** |

A **PRB (Physical Resource Block)** is 12 subcarriers for one slot — the smallest unit normally allocated. At 60 kHz spacing, a 100 MHz carrier holds about 139 PRBs.

> **Note.** Important detail about our simulator: the ns-3 mmWave module schedules **TDMA** — one UE owns all subcarriers for a whole OFDM symbol. So in our code the unit of allocation is an **OFDM symbol per slot**, not a PRB: 14 symbols per slot, minus 2 for control, leaves 12 data symbols to divide between slices every 0.25 ms.

### 15.2 From radio quality to bits

1. The UE measures the channel and reports a **CQI (Channel Quality Indicator)**, 0–15.
2. The scheduler maps CQI to an **MCS (Modulation and Coding Scheme)**: how many bits per symbol (QPSK → 256QAM) and how much error-correcting redundancy.
3. MCS plus the number of allocated symbols gives the **TBS (Transport Block Size)** — the actual number of bits that can be sent in that allocation.
4. If the block fails, **HARQ (Hybrid Automatic Repeat reQuest)** retransmits it and the receiver combines the attempts. Each UE runs several parallel HARQ processes; feedback is ACK or NACK.

Consequence that matters for slicing: **a slice's capacity is not a fixed number of Mbps.** The same symbol carries far fewer bits for a UE in poor coverage. A guarantee expressed in Mbps must therefore be converted into symbols using each slice's *measured* efficiency, and re-converted whenever conditions change. PRISM does this every 100 ms.

### 15.3 Propagation, and why quality changes

- **Path loss** — signal weakens with distance (and faster at higher frequencies).
- **Shadowing** — buildings and bodies block the path; modelled statistically.
- **Multipath fading** — reflections arrive out of step and can cancel each other.
- **Blockage** — in the 3GPP channel model used here, links switch between line-of-sight and non-line-of-sight; our simulation redraws these conditions every 100 ms.
- **Beamforming** — the 64-element antenna array focuses energy toward a UE, which is what makes these bands usable at all.
- **SINR (Signal to Interference plus Noise Ratio)** summarises all of it into one number that determines CQI, and therefore capacity.

## 16. The protocol stack, layer by layer

| Layer | Job | Why this project cares |
|---|---|---|
| SDAP | Maps QoS flows onto radio bearers (5G only) | The point where a slice's traffic becomes identifiable at the radio. |
| PDCP | Sequence numbering, ciphering, header compression, reordering, duplication | In EN-DC it decides whether a packet goes over the LTE leg or the NR leg. |
| RLC | Segmentation and, in AM, retransmission | **AM (Acknowledged Mode)** guarantees delivery using status reports; **UM** does not. The August study had to disable AM because it crashed the simulator; we kept it and fixed the crash instead. |
| MAC | Scheduling, HARQ, logical channel prioritisation, buffer status reports | **This is where PRISM's decisions are executed.** The scheduler is the component we modified. |
| PHY | Modulation, coding, antennas, the actual waveform | Determines how many bits an allocation carries. |

Two mechanisms inside this stack caused real problems in our work, and both are worth understanding:

- **RLC AM needs the uplink even for downlink traffic.** The receiver must send status reports saying what arrived. If the scheduler is busy pushing downlink data and never grants the UE an uplink turn, those reports never arrive, the transmit window stalls, and the downlink **deadlocks** — throughput falls to zero and never recovers. We hit exactly this at the flash-crowd peak and fixed it by always granting a first uplink symbol to backlogged UEs.
- **HARQ feedback outlives a handover.** When a UE moves to another cell, the old cell deletes its state — but feedback already in flight still arrives. The stock ns-3 scheduler treats that as a fatal error and aborts the run (and its uplink path reads freed state). This is almost certainly the crash the August study saw every 5–33 seconds. PRISM discards such stale feedback and counts it.

## 17. QoS in 3GPP: 5QI, GBR and the contract

Every QoS flow carries a **5QI (5G QoS Identifier)**, an index into a standardised table (TS 23.501, Table 5.7.4-1). The table fixes four things per class: resource type, priority level (lower = more important), **PDB (Packet Delay Budget)** and **PER (Packet Error Rate)**.

| 5QI | Resource type | Priority | PDB | PER | Example service |
|---|---|---|---|---|---|
| 1 | GBR | 20 | 100 ms | 10⁻² | Conversational voice |
| 2 | GBR | 40 | 150 ms | 10⁻³ | Conversational video |
| 3 | GBR | 30 | 50 ms | 10⁻³ | Real-time gaming, V2X |
| 7 | Non-GBR | 70 | 100 ms | 10⁻³ | Live streaming |
| 9 | Non-GBR | 90 | 300 ms | 10⁻⁶ | Default bearer, buffered video |
| 82 | Delay-critical GBR | 19 | 10 ms | 10⁻⁴ | Discrete automation (robots) |
| 85 | Delay-critical GBR | 21 | 5 ms | 10⁻⁵ | Electricity distribution |

- **GBR (Guaranteed Bit Rate)** flows have a rate the network commits to; **non-GBR** flows get what is available.
- **Delay-critical GBR** additionally means packets later than the PDB count as lost, not merely late — which is precisely the URLLC semantics.
- **ARP (Allocation and Retention Priority)** decides who gets dropped when admission control has to choose.
- Our four slices use 5QI-style priority levels 19 (URLLC), 68 (eMBB-1), 70 (eMBB-2) and 90 (MIoT) so that the ordering mirrors the standard table.

> **Key point.** PRISM's per-window verdict implements this contract literally: a slice passes a 100 ms window only if its throughput guarantee, its delay budget and its loss target are **all** met at once. For URLLC the delay test is the strict one — 99.999 % of that window's packets within 1 ms, with losses counted as late.

## 18. Slicing in the standards

### 18.1 Identity and structure

| Term | Meaning |
|---|---|
| S-NSSAI | Single Network Slice Selection Assistance Information — the slice's identifier: an 8-bit SST plus an optional 24-bit SD (Slice Differentiator) to separate tenants using the same type. |
| SST | Slice/Service Type. Standardised values: 1 = eMBB, 2 = URLLC, 3 = MIoT, 4 = V2X, 5 = HMTC. |
| NSI | Network Slice Instance — the end-to-end slice actually created for a tenant. |
| NSSI | Network Slice Subnet Instance — the part of it in one domain, e.g. the RAN. PRISM manages a RAN NSSI. |
| NSSF | The core function that picks which slice a UE's session belongs to. |

### 18.2 The management specifications

| Spec | Title (short) | What we take from it |
|---|---|---|
| TS 28.530 | Management and orchestration concepts | The vocabulary: what a slice is, who the actors are, what lifecycle means. |
| TS 28.531 | Provisioning of network slicing | The five operations we implement literally: allocateNsi, activateNsi, modifyNsi, deactivateNsi, deallocateNsi. |
| TS 28.541 | Network Resource Model (NRM) | The attributes of a ServiceProfile / SliceProfile: latency, dLThptPerSlice, uLThptPerSlice, reliability, maxNumberofUEs, resourceSharingLevel, jitter, survivalTime. Our slice catalogue mirrors these field names. |
| TS 23.501 | System architecture | The 5QI table, GBR semantics, QoS flows. |
| RFC 9543 (IETF) | Network slices in IETF-technology networks | How the promise extends across the transport between sites, expressed as SLOs (one-way delay, delay variation, loss, guaranteed bandwidth) and SLEs. Our slice records carry an RFC 9543 view alongside the 3GPP one. |

### 18.3 Isolation and resource sharing

TS 28.541 lets a slice declare a **resourceSharingLevel**: *shared* (may borrow idle capacity) or *non-shared* (strictly reserved). This is the formal hook for the behaviour everyone assumes slicing provides — that one tenant cannot damage another. In practice isolation must be *enforced* by three mechanisms working together, all of which PRISM implements: a guaranteed floor per slice, a cap so no slice can take more than its maximum share, and a **policer** that stops a slice which is exceeding its contract from pre-empting anyone else.

## 19. The mathematics of an SLA

### 19.1 Percentiles and the tail

For a delay budget D and reliability R, the requirement is: the fraction of packets with delay ≤ D must be at least R. Equivalently, the (1−R) quantile of the delay distribution must be below D. For URLLC with R = 99.999 %, that is the 99.999th percentile — one packet in 100,000.

Measuring such a tail needs a lot of packets. In a 100 ms window with, say, 5,000 URLLC packets you cannot even observe 10⁻⁵ behaviour; you can only observe it over the whole run. This is why we report both a per-window verdict (did this window meet the contract?) and run-level percentiles (p50, p95, p99, p99.999) computed over millions of packets.

### 19.2 Jitter, goodput, and other definitions we fixed in advance

| Quantity | Our definition | Why it matters |
|---|---|---|
| Jitter | p99 − p50 of the delay distribution | A single number that captures 'how much worse the bad packets are than the typical one'. |
| Lost packet | Not delivered within 1 second of being sent | Without a cut-off, a packet stuck in a queue forever would never be counted as lost, flattering the results. |
| Throughput | Bits actually delivered to the receiving application per second | Not bits transmitted — retransmissions must not count twice. |
| In contract | Offered traffic within the slice's GBR over the window | Latency and loss targets are only binding while the tenant keeps to their side. |

### 19.3 Admission control

Admission is an arithmetic test, not a judgement call. PRISM applies two, in this order:

- **R6 (static).** The sum of contracted guarantees of all committed and active slices, plus the newcomer's guarantee, must fit within 85 % of the carrier. The 15 % headroom absorbs fading and retransmissions.
- **R6b (predictive).** The same test is repeated with each running slice sized by max(its guarantee, its forecast demand), each capped at its maximum share. A slice is refused if the near future, not just the paperwork, leaves no room. R6b can only ever reject something R6 would have accepted — it never admits more.

## 20. Scheduling theory, and what PRISM actually does

### 20.1 The classical options

| Discipline | Rule | Weakness |
|---|---|---|
| Round robin | Everyone in turn | Ignores both contracts and channel quality. |
| Proportional fair | Favour users whose current rate is good relative to their average | Maximises cell throughput, but knows nothing about slices or deadlines. |
| Strict priority | Always serve the top class first | Starves lower classes — visible in our results as MIoT and eMBB-2 falling to ~70–82 % compliance. |
| Weighted fair queueing | Shares in fixed proportions | Cannot adapt when a slice's efficiency or demand changes. |
| Token bucket policing | Meter traffic against a contracted rate | Not a scheduler by itself, but the right tool for enforcing 'in contract'. |

### 20.2 PRISM's allocation rules

Every 100 ms the orchestrator computes a quota per slice, in this strict order. The rule numbers are the ones used throughout our code and reports.

| Rule | What it does |
|---|---|
| R1 | The sum of all quotas never exceeds the carrier. |
| R2a | Connection-priority slices (mMTC) receive a minimum access floor first, so a slice with thousands of devices never goes completely silent. |
| R2 | Each active slice receives min(need, contracted guarantee), in 5QI priority order. The guarantee is converted from Mbps into symbols at the slice's **measured** efficiency, so it does not shrink when the channel degrades. |
| R3 | Delay-critical slices are served next, up to their maximum share. |
| R4 | Whatever remains goes to unmet demand in priority order; ties are split by SLA risk. |
| R5 | No slice exceeds its maximum share; unused capacity returns to a shared pool. |
| R6 / R6b | Admission control, as above. |
| R7 | Quota reductions are rate-limited (fast up, slow down) so a slice is not yo-yoed, except where a reduction is needed to honour another slice's guarantee. |

Below the orchestrator, the MAC scheduler enforces four further behaviours we had to add, each found by measurement and each verified with an on/off comparison:

- **Delay-critical first within the slot** — URLLC's data is placed before other traffic in the slot, instead of behind retransmissions.
- **Guarantee credit is not paid ahead of a deadline** — a slice's banked guarantee cannot delay a packet that would otherwise miss its 1 ms budget, *provided that slice is within contract*.
- **Contract policer (token bucket in bits, refilled at the GBR, one window deep)** — a slice breaching its contract loses this privilege, which is what keeps isolation real.
- **Uplink-first for backlogged UEs** — the fix for the RLC AM deadlock described in §16.

## 21. Machine learning, used carefully

### 21.1 Forecasting demand

The task: given the last few 100 ms measurements of a slice's demand, predict the **peak** demand over the next three windows (300 ms). Peak rather than mean, because provisioning for the average of a bursty signal guarantees you are late for the burst.

| Model | How it works | Verdict on our data |
|---|---|---|
| Persistence | Predict the last value | Unbeatable for URLLC — its traffic is near-constant. A strong baseline that embarrasses complex models. |
| EWMA / Holt | Exponentially weighted average, optionally with a trend term | Smooth but lags at ramps. |
| Linear autoregression on log demand | Weighted sum of recent values | Competitive, cheap, fully explainable. |
| GRU / LSTM | Recurrent neural networks with a learned memory | Best for eMBB video, whose demand has structure: the GRU is our winner there. The LSTM, added in v1.1, won for no slice. |
| Transformer | Self-attention over the history | Needs long sequences to pay off; on 5-step histories it lost to the GRU — a finding, not a failure. In v1.1, with a 30-period history and pinball loss, it won for mMTC and now runs live (§24.5). |

**Losses and metrics.** Mean squared error trains a *mean* predictor; **pinball (quantile) loss** trains a *conservative* predictor, which is what a latency-critical slice wants. We report **MAPE** (mean absolute percentage error), **RMSE**, and the **under-provision rate** — how often the forecast was below the truth — because under-forecasting and over-forecasting have completely different costs.

**Honest evaluation.** Models were trained on some random seeds and scored on a seed they had never seen (leave-one-seed-out cross-validation), the selection rule was written down before looking at results, and the pure-Python version that runs inside the control loop was checked against the PyTorch original to within 0.00005 %.

### 21.2 Anomaly detection

| Method | Idea | Where it fits |
|---|---|---|
| Isolation Forest | Random splits isolate rare points quickly | Fast first-stage screen (used in the August study). |
| Autoencoder | Learns to reconstruct normal data; anomalies reconstruct badly | Second-stage confirmation (August study). |
| Robust statistics | Compare a short-term level to a slow baseline, scaled by usual spread | What PRISM v2 uses: two channels — one for sudden bursts, one for gradual ramps — plus confirmation and an alarm hold-off. |

Metrics are precision (what fraction of alarms were real), recall (what fraction of real events were caught), F1 (their harmonic mean) and false-alarm rate. On a held-out seed, PRISM v2's monitor caught 6 of 6 scripted events with 0 false alarms and about 1 second of delay.

> **Note.** Deliberate design choice: the monitor **only reports**. It does not change any allocation. That keeps the comparison between configurations clean — any difference in results comes from the orchestrator, not from an unproven reflex.

### 21.3 Why not reinforcement learning?

RL is the obvious suggestion for resource allocation, and it was deliberately not used. Three reasons: a learned policy cannot be audited against a contract line by line; training needs millions of interactions, and one simulated second costs about 17 minutes of computer time; and an RL agent that violates an SLA in an unexplainable way is unusable in a system where the SLA is a commercial promise. The rules-plus-forecast design keeps every decision explainable, which is why the rule audit can report zero violations in 14,400 checks.

## 22. Simulation methodology

### 22.1 What ns-3 is

**ns-3** is a discrete-event network simulator: instead of advancing time smoothly, it keeps a queue of future events (this packet arrives, that timer fires) and jumps from one to the next. Nothing is approximated away — every packet, every retransmission and every scheduling decision is executed as code.

We use **ns-3-mmwave-oran** (ns-3.38 with the NYU/Padova mmWave module and the O-RAN extensions used by the ns-O-RAN community), which adds 5G NR PHY/MAC, EN-DC and the 3GPP TR 38.901 channel model. Our own code sits in three places: a scenario that builds the network and traffic, a slice-aware MAC scheduler that replaces the stock one, and a registry that measures everything.

### 22.2 Reproducibility discipline

- **Seeds and streams.** Every random element draws from a seeded generator; a run is identified by its seed. Different seeds = different radio conditions and traffic realisations, which is why results are reported over several seeds rather than one lucky run.
- **Byte-identical reruns.** Running the same configuration twice produces identical output files. We verify this by hashing the results; it proves the measurement chain has no hidden randomness.
- **Version fingerprints.** Each run records the binary's SHA-256, the scenario settings and the machine, so a number can always be traced to the exact code that produced it.
- **A/B discipline.** Every change to the scheduler was tested with the change on and off, same seed, and kept only if it improved the measured outcome without harming another slice.

### 22.3 Why it is so slow — the cost model

| Work item | Per simulated second (3 cells, 51 UEs) |
|---|---|
| Scheduling decisions | 4,000 slots × 3 cells = 12,000 |
| Packets carried | ≈ 180,000 (URLLC alone is 20,000 per cell) |
| Radio links re-evaluated | 51 UEs × 3 cells = 153, refreshed every 100 ms |
| Receptions computed | every transmission is evaluated at every UE for interference |
| AI control steps | 10 per second × 3 cells |

Measured cost on the test laptops: roughly **1,000 seconds of computer time per simulated second** with several runs in parallel — about 40 hours for one 120-second experiment. 22 experiments therefore take days, not hours. This is inherent to packet-level radio simulation, not a defect.

## 23. PRISM in technical detail

### 23.1 Components

| Component | Where it runs | Responsibility |
|---|---|---|
| Scenario | ns-3 (C++) | Builds cells, UEs, traffic, mobility; collects KPIs every 100 ms; writes the result files. |
| Slice registry | ns-3 (C++) | Slice catalogue, UE→slice map, per-window accounting, the contract policer, per-cell bookkeeping. |
| Slice-aware MAC scheduler | ns-3 (C++) | Turns quotas into actual symbol allocations every 0.25 ms; implements the delay-critical and uplink-first behaviours. |
| Bridge | Python | Carries KPIs out and quotas back over two FIFOs, once per 100 ms. |
| Orchestrator | Python | Lifecycle (TS 28.531), admission control, rules R1–R7, forecasting, rule audit, decision logging. |
| Anomaly monitor | Python | Two-channel per-slice detector; reports only. |

### 23.2 The control loop, precisely

1. ns-3 closes a 100 ms window and emits, per slice: offered demand (bit/s), backlog (bits), achieved bits per symbol, delay-compliance fraction, throughput verdict, loss rate. In the multi-cell build it also emits the same per cell.
2. The orchestrator updates each slice's forecaster and computes demand = max(measured, forecast).
3. It computes a need in symbols: demand converted at the measured efficiency, multiplied by an SLA-risk-driven headroom, plus a term to drain any backlog within the latency budget.
4. It applies R2a → R2 → R3 → R4 → R5, then the R7 rate limit, producing a quota per slice (per cell, in the multi-cell build).
5. It audits the result against the rules, logs each change with its trigger, and replies.
6. ns-3 applies the quotas from the next 0.25 ms slot onward; the MAC spends each slice's credit and lends genuinely idle symbols to slices allowed to borrow.

Decision time is measured and recorded: mean 0.83–0.90 ms, 99th percentile 1.3–2.0 ms — comfortably inside the 100 ms budget, which is what makes this a Near-RT RIC-grade loop.

### 23.3 The multi-cell extension (v2)

- **One allocation engine per cell.** Each cell has its own radio pool, so each gets its own rules, forecasters, headroom and audit, fed by that cell's own demand and efficiency.
- **Network-wide lifecycle and admission.** A slice exists network-wide; admission sums the per-cell figures, so a temporary hotspot in one cell cannot veto a tenant whose traffic is spread over the network.
- **Guarantees split by where the users are.** A slice's network GBR is divided between cells in proportion to how many of its UEs each cell currently serves, and follows them across handovers.
- **Correct multi-cell outage accounting.** A UE counts as in outage only when its *best* cell is below threshold, matching the RRC's own rule.
- **Safety.** With one cell, every one of these paths reduces to the v1 arithmetic — verified by byte-identical output.

### 23.4 The 6G profile

The 0.5 ms target cannot be met at numerology 2: the protocol timing alone (scheduling in advance, processing, HARQ) costs three to four 0.25 ms slots. The 6G profile therefore switches to numerology 3 — 0.125 ms slots, same bandwidth — which halves every timing constant. In a short test this moved URLLC's median delay from 1 ms to 0.5 ms and put 71 % of packets inside the 0.5 ms target, against 0 % before. The full-length runs will give the real figure.

### 23.5 What each output file contains

| File | Contents |
|---|---|
| windows.jsonl | One line per 100 ms window per run: per slice, offered and served Mbps, p50/p95/p99 delay, within-budget fraction, loss, the three verdicts, quota, symbol share, backlog. |
| cells.jsonl | The same per cell: offered traffic, symbol share, quota, UEs served. |
| totals.json | Run totals per slice: delay percentiles including p99.999, fraction within the budget, fraction within the 6G target, packets delivered and lost, a delay histogram. |
| orchestrator.json | Every lifecycle operation and quota change with its trigger and reasoning, the rule audit, decision times, admission decisions, anomaly alarms. |
| meta.json | Run configuration and health: cells, numerology, buffer size, handover count, radio outages, stale HARQ feedback dropped, UEs per cell at the end. |
| ns3_stderr.txt | The simulator's own log, including the progress line used by the progress tool. |

## 24. Experimental design and what we found

### 24.1 The scenario

| Element | Setting |
|---|---|
| Radio | 5G NR band n78, 3.5 GHz, 100 MHz, numerology 2, 64-element array, 3GPP UMi channel |
| Network | v1: 1 NR cell + LTE anchor, 14 representative UEs. v2: 3 NR cells 200 m apart, 51 UEs |
| Slices | URLLC-1 (20 Mbps, 1 ms, 99.999 %), eMBB-1 (60 Mbps, 10 ms), MIoT-1 (3 Mbps, 300 ms, access floor 2 %), eMBB-2 (40 Mbps, 100 ms, a tenant that joins at 30 s and leaves at 100 s) |
| Storyline (120 s) | tenant C joins at 30 s · video flash crowd 40–80 s (6 → 22 users) · sensor storm 60–63 s · URLLC alarm burst 90–92 s · tenant C leaves at 100 s and is deleted at 110 s |
| Scenarios | 'in contract' (tenants respect their SLAs) and 'stress' (URLLC and MIoT exceed theirs) |
| Policies | shared · static · priority · orchestrator without forecast · PRISM |
| Repeats | 3 seeds (v1) — 30 runs of 120 s in total, plus 2 lifecycle runs. v1.1 (Dec 2026) ran both orchestrator variants on 8 seeds: 32 runs. |

### 24.2 Headline results (v1, mean of 3 seeds)

| Policy | Broken-promise windows, normal | Broken-promise windows, stress |
|---|---|---|
| No slicing | 25.76 % | 27.20 % |
| Fixed split | 6.78 % | 13.36 % |
| Strict priority | 9.91 % | 11.53 % |
| Orchestrator, no forecast | 1.14 % | 1.18 % |
| PRISM | 0.93 % | 1.47 % |

Supporting figures: URLLC packets within 1 ms 99.91 % / 99.83 %; delivered throughput 143 Mbps (the same as no slicing at all, so the protection costs nothing in capacity); 0 rule violations in 14,400 control periods; two identical runs byte-identical.

### 24.3 The five faults we found by measuring

| # | Fault | Effect | Fix |
|---|---|---|---|
| 1 | HARQ retransmissions placed before URLLC data in the slot | URLLC packets missed 1 ms budgets under load | Delay-critical traffic placed first in the slot |
| 2 | EN-DC never switched a UE back from LTE to NR after an outage | UEs stranded on the slow leg for the rest of the run — and it masked fault 4 | Threshold switch-back enabled, outages traced |
| 3 | Banked guarantee credit paid out ahead of a deadline | URLLC delayed by another slice's accumulated entitlement | Deadline served first, but only while that slice is in contract (token-bucket policer) |
| 4 | RLC AM deadlock at the flash-crowd peak | eMBB throughput collapsed to zero and never recovered | One uplink symbol first for backlogged UEs, so status reports get through |
| 5 | Stale HARQ feedback after a handover (in ns-3 itself) | Simulation aborted; uplink path read freed memory | Feedback for released UEs discarded and counted |

### 24.4 What we report against ourselves

- Under stress, the orchestrator **without** forecasting scored slightly better than PRISM (1.18 % vs 1.47 %). Once the four scheduler faults were fixed, the reactive controller already kept every slice near 100 %, leaving little for the forecast to add. We did not adjust the criterion to hide this: the 20-point validation checklist scores **19/20**. In December 2026 v1.1 settled the question with eight seeds: forecasting gives no significant gain in either scenario (§24.5).
- A rare failure mode remains: occasionally one of the two URLLC phones stalls for 0.1–0.5 s. Four of the five worst cases coincide with a radio outage on that phone; the fifth is unexplained.
- eMBB's slowest 5 % of packets are still slow at the video peak (51–680 ms). The v2 buffer cap addresses this; the early evidence is 382 ms versus 956 ms, to be confirmed at full length.
- The anomaly detector is connected as a monitor only — it does not yet act on what it sees.
- The 6G device-density target (10⁶ per km²) is not simulated device by device and is not claimed.

### 24.5 v1.1: the forecasting question, answered with eight seeds (Dec 2026)

v1 left one question open: does forecasting itself reduce broken promises? Three seeds could not answer it, because with three seeds the smallest possible exact p-value is 0.25. v1.1 kept the v1 network, simulator build and rules, added LSTM and Transformer forecasters, and ran both orchestrator variants on eight seeds. The pass rule was written down before any result was opened: forecasting counts as an improvement only if the 95 % confidence interval of the paired per-seed difference lies entirely below zero in both scenarios.

| Scenario | Forecast-driven | Reactive | Difference, 95 % interval | Wilcoxon p |
|---|---|---|---|---|
| Normal traffic | 1.16 % | 1.06 % | +0.10 pp [−0.20, +0.39] | 0.58 |
| Stress | 1.47 % | 1.34 % | +0.12 pp [−0.13, +0.37] | 0.37 |

- **No significant difference.** Both intervals contain zero, so v1's three-seed in-contract advantage (0.93 % vs 1.14 %) was noise.
- **Why.** 94–99 % of the remaining broken windows are URLLC radio misses. URLLC's best forecaster is 'same as now', so no URLLC quota change was ever triggered by a forecast. Forecasts do move eMBB's share, but eMBB already meets its contract in about 100 % of windows.
- **The new models.** An LSTM and a small causal Transformer joined the contest. The Transformer won for mMTC (pinball loss 0.0203 against the GRU's 0.0229) and runs live, but mMTC stays at its access floor, so it changes nothing. The LSTM won for no slice. eMBB keeps the GRU and URLLC keeps persistence.
- **Predictive admission (R6b)** works in unit tests but never made a different decision from the static rule R6 in the 32 runs: the only refusal was URLLC-2, refused by R6.
- **What still holds.** The orchestrator beats every rule-based baseline by a wide margin, the audit found 0 rule violations in 38,400 control periods, and v1.1 reproduces v1's runs byte for byte.

> **Key point.** The gain comes from the closed-loop rules acting every 100 ms, not from forecasting. Forecasting can only help where misses come from allocation lag, for example a tenant asking for a slice in the middle of a surge, and no such scenario has been tested yet.

The full results are written up as an IEEE-format paper, 'AI-Driven Dynamic Network Slicing in 6G', and a 14-slide final presentation.

## 25. The large-scale campaign

v2 repeats the whole experiment at the size of the August study — 3 cells, 51 UEs — with the AI in charge, on a second laptop (AMD Ryzen 7 8845HS, 8 cores, 16 GB). The plan is 22 runs: five configurations × two scenarios × two seeds, plus two 6G-profile runs. One of the five is `orch_v1`, the previous controller running on the identical network, so the comparison between versions is fair.

| Observation from the first attempt | Meaning |
|---|---|
| ~40 hours per run, 8 in parallel | The pace is set by the radio model, not by inefficiency. |
| rc=-9 on two runs | Linux killed them: out of memory. One process had grown to 2.7 GB and Ubuntu had 11 GB in total. |
| The 'priority' runs died first | Starved slices queue more traffic, so those runs grow the most. |
| 0 of 22 finished after 2 days | Nothing was corrupted; finished runs are kept and the campaign resumes, but none had completed when it was stopped. |

Corrections applied for the restart: never more simultaneous runs than the machine has physical cores; 2 GB assumed per run when advising; more memory given to the Linux environment; and a short 'core' plan (6 runs, about 1.5 days) that still answers the main question — v2 versus v1 versus no-forecast, in both scenarios.

## 26. Limitations and threats to validity

- **Simulation, not hardware.** Results transfer only as far as the models do. The next step for real credibility is a software RAN (OpenAirInterface or srsRAN) with real radios.
- **TDMA scheduling.** The mmWave module gives one UE all subcarriers for a symbol; real NR is OFDMA with mini-slots, which is more efficient for small URLLC packets. Our absolute latency figures are therefore conservative.
- **Representative UEs.** 40 robots are aggregated onto 2–3 simulated devices. This preserves the traffic pattern but not per-device radio diversity.
- **Two scenarios, few seeds.** Three seeds for v1, eight for the v1.1 forecasting test and two planned for v2. The v1.1 test shows why this matters: a 0.21-point difference seen on three seeds disappeared on eight.
- **Forecast horizon.** 300 ms ahead helps with ramps, not with genuinely abrupt events.
- **The anomaly monitor is not in the control path**, so its value is demonstrated but not exploited.

## 27. Glossary

| Term | Meaning |
|---|---|
| 3GPP | The body that writes mobile standards (TS documents). |
| 5GC / EPC | The 5G core network / its 4G predecessor. |
| 5QI | 5G QoS Identifier — index into the standard table of delay, loss and priority. |
| AM / UM | RLC Acknowledged Mode (retransmits) / Unacknowledged Mode (does not). |
| ARP | Allocation and Retention Priority — who survives when admission must choose. |
| Admission control | Deciding whether a new slice can be accepted without breaking existing promises. |
| BSR | Buffer Status Report — the UE telling the mast how much it has to send. |
| CQI | Channel Quality Indicator — the UE's report of radio quality. |
| CU / DU / RU | The three parts a modern base station can be split into. |
| eMBB | Enhanced Mobile Broadband — the high-throughput slice family. |
| EN-DC | Dual connectivity: an LTE anchor plus a 5G NR carrier. |
| gNB / eNB | 5G base station / 4G base station. |
| GBR | Guaranteed Bit Rate. |
| HARQ | Hybrid ARQ — fast retransmission with soft combining at the physical layer. |
| IMSI / RNTI | Permanent subscriber identity / temporary identity within a cell. |
| Jitter | Variation in delay; here p99 − p50. |
| MAC | Medium Access Control — the layer that schedules who transmits. |
| MAPE | Mean Absolute Percentage Error — a forecasting accuracy measure. |
| mMTC / mIoT | Massive machine-type communication — the many-small-devices slice family. |
| MCS | Modulation and Coding Scheme — how many bits a symbol carries. |
| Numerology (μ) | The subcarrier spacing / slot-length family: 15 × 2^μ kHz, 1/2^μ ms. |
| NSI / NSSI | Network Slice Instance / Network Slice Subnet Instance. |
| ns-3 | The open-source discrete-event network simulator used for every result here. |
| O-RAN / RIC | Open RAN architecture / its RAN Intelligent Controller, where AI belongs. |
| OFDM / PRB | The transmission scheme / its smallest allocation unit (12 subcarriers × 1 slot). |
| PDB / PER | Packet Delay Budget / Packet Error Rate — the delay and loss halves of a 5QI. |
| PDCP / RLC / SDAP | Radio protocol layers above MAC. |
| Percentile (p99, p99.999) | The value below which that fraction of packets stays. |
| Policer / token bucket | Mechanism that meters a slice against its contracted rate. |
| S-NSSAI / SST / SD | Slice identifier / its type / its differentiator. |
| Scheduling | Deciding which device transmits in each tiny time interval. |
| Seed | The number that fixes all random draws in a run, making it repeatable. |
| SINR | Signal-to-Interference-plus-Noise Ratio — the quality number that sets capacity. |
| SLA / SLO | The commercial promise / one measurable objective within it. |
| Slice | A logical network with its own promise, carved out of shared infrastructure. |
| TBS | Transport Block Size — bits carried by one allocation. |
| TS 28.531 | The 3GPP specification for slice provisioning operations. |
| UE | User Equipment — any device on the network. |
| URLLC | Ultra-Reliable Low-Latency Communication — the deadline-critical slice family. |
| WSL | Windows Subsystem for Linux — where the simulator runs on these laptops. |

## 28. Questions you should be able to answer

### Concepts

- **What is a network slice, in one sentence?** A logical network with its own service promise, carved out of one shared physical network.
- **Why can't 5G slicing already do what 6G needs?** 5G creates slices but manages them slowly and by hand — configuration changes in minutes, reaction after the fact. 6G expects autonomous lifecycle management in well under a second, predictive scaling, and enforced isolation at much tighter targets.
- **What exactly is an SLA here?** A set of numeric objectives — throughput, delay budget, reliability, jitter — that binds while the tenant stays within their contracted rate.
- **Why percentiles and not averages?** Because one packet in 100,000 arriving 400 ms late can stop a production line, and an average will never show it.
- **What is the difference between 5QI and S-NSSAI?** 5QI describes the quality class of a flow; S-NSSAI identifies which slice it belongs to.

### The project

- **What does PRISM actually control?** The share of radio symbols each slice may use, recomputed every 100 ms and enforced by a modified MAC scheduler every 0.25 ms.
- **Where does the AI sit?** Two places: forecasting each slice's demand 300 ms ahead, and an anomaly monitor that reports abnormal behaviour. Allocation itself is rule-based and auditable.
- **Why is that not 'just a scheduler'?** Because it also performs the 3GPP lifecycle, refuses slices it cannot honour (admission control, including a predictive test), enforces contracts, and proves compliance with an audit.
- **What is the strongest evidence it works?** 30 runs on real ns-3: broken-promise windows fall from 25.8 % (no slicing) to 0.93 %, with no loss of throughput, zero rule violations in 14,400 checks, and byte-identical repeat runs.
- **What is the weakest part?** Forecasting did not reduce broken promises: an eight-seed test (v1.1) found no significant difference from the reactive version, and we report it as measured. The large-scale three-cell (v2) confirmation has not been completed.
- **What would you do next with more time?** Close the loop on the anomaly monitor, add load-aware handovers, and repeat the experiment on a software RAN with real radios.

### Method

- **How do you know a result isn't luck?** Multiple seeds, and identical reruns produce identical files.
- **How do you know the code does what you claim?** Unit tests on the rules, a mutation check that deliberately breaks the allocator to prove the tests catch it, a full control-loop test over the 120 s timeline, and an audit inside every run.
- **Why did you fix the simulator?** Because measurement found faults in it that were silently distorting every result — including a crash that had previously forced reliable delivery mode to be switched off.

## 29. Where to read more

| Source | Why |
|---|---|
| 3GPP TS 23.501 | System architecture; the 5QI table in §5.7. |
| 3GPP TS 28.530 / 28.531 / 28.541 | Slice management concepts, provisioning operations, and the resource model whose attribute names we mirror. |
| 3GPP TS 38.211 / 38.214 | NR physical layer: numerology, slots, resource grid, modulation. |
| IETF RFC 9543 | Network slices in IETF-technology transport networks. |
| O-RAN Alliance architecture | Where a Near-RT RIC xApp like this belongs. |
| ns-3 tutorial and the mmWave module papers | How the simulator and its 5G model work. |
| This project's own files | reports/SCHEDULER_FIXES.md (the four defects with evidence), reports/NS3_REFERENCE_RESULTS.md (every measured number), reports/VALIDATION_CHECKLIST.md (the 20-point check, generated from the raw results). |

> **Note.** Everything in this guide that concerns PRISM's results came from measured ns-3 runs, not from estimates. Where a number is provisional — the compressed-test figures and the 6G profile — it is labelled as such.

# Part 3 — Why this project exists, and how every step is done

Parts 1 and 2 explained the field and the system. This part answers the question a professor, an interviewer or a future you will actually ask: **why bother, what is hard about it, and what exactly did you do, step by step, and why that way and not another way.** Sections 30–33 are in plain English. Sections 34–37 repeat the same ground technically. Nothing here is new work — it is the reasoning behind the work already described.

## 30. Why this project is being done

### 30.1 The one-paragraph answer

Operators are starting to sell **promises**, not just connectivity: a factory buys 1 ms response time, a broadcaster buys 60 Mbps, a utility buys a million meters that must always get through. Those promises are written into contracts with penalties. But the radio is shared and its capacity changes second by second, so a network that only reacts **after** a promise is broken will keep breaking promises. This project asks a narrow, answerable question: **if the network predicts the next few hundred milliseconds of demand and rearranges itself in advance, do fewer promises break — and can we prove it with measurements rather than claims?**

> **Key point.** The purpose is not to invent a new radio. It is to show that an ordinary 5G/6G radio, driven by a predictive controller with explicit rules, keeps its promises far better than the same radio driven the ordinary ways — and to produce the evidence in a form somebody else can re-run and check.

### 30.2 Why anyone should care

| Who | What they get out of it |
|---|---|
| The operator | Fewer SLA penalties for the same spectrum. Our measurements show broken-promise windows falling from 25.76 % (no slicing) to 0.93 % — with throughput unchanged at 143 Mbps, so the protection is not paid for with capacity. |
| The tenant (factory, hospital, broadcaster) | A promise that actually holds during the bad minute, not just on average across the good ones. |
| The standards world | Evidence about where prediction helps and where it does not. Our own result says it helps when the controller is imperfect and adds little once the reactive controller is already near-perfect — that is a useful finding, not a failure. |
| The research community | A reproducible testbed: same seed, byte-identical output, and five real defects found and fixed in the simulator itself. |
| You | A complete, honest piece of work you can defend line by line. |

### 30.3 What happens if nobody does this

- Slices get sold with promises that the scheduler underneath was never built to keep, and the penalties are absorbed as a cost of doing business.
- Operators over-provision instead — buy more spectrum and more cells to be safe — which is the expensive way to solve a scheduling problem.
- 'AI-driven' stays a slogan. Papers report gains without saying which faults in their own simulator were producing those gains, and nobody can reproduce the numbers.

## 31. What problems this actually solves

Six concrete problems, in the order they bite. Each one is a thing that goes wrong in a real network, followed by what this project does about it and how we know it worked.

| Problem | What goes wrong in plain terms | What PRISM does | Evidence |
|---|---|---|---|
| 1. Everyone shares one pot | With no slicing, a video flash crowd takes the airtime the factory needed. The factory's 1 ms promise breaks even though nothing is broken. | Airtime is divided per slice every tenth of a second, with a floor each slice cannot be pushed below. | 25.76 % → 0.93 % broken-promise windows |
| 2. Fixed shares waste capacity | Give each slice a permanent slice of the pie and it is either starved at its peak or idle at its trough. Idle airtime is money burnt. | Shares move with demand; unused airtime is lent out and taken back within one period. | Fixed split = 6.78 % broken windows vs PRISM 0.93 %; throughput unchanged |
| 3. Priority starves the weak | 'Always serve URLLC first' protects the factory and destroys the meters, whose promise is also a contract. | Every slice has a guaranteed floor, including a 2 % access floor for the sensor slice, enforced by rule before any spare capacity is handed out. | Strict priority = 9.91 % broken windows vs PRISM 0.93 %; 0 floor violations in 14,400 periods |
| 4. Reacting is too late | By the time the 1 ms budget is missed, the packet is already late. You cannot un-miss it. | The controller forecasts the next period's demand per slice and moves the airtime **before** the surge, and refuses new tenants it predicts it cannot carry. | Not shown. Over eight seeds (v1.1), forecast-driven 1.16 % vs reactive 1.06 % in contract and 1.47 % vs 1.34 % under stress: no significant difference (§24.5) |
| 5. A tenant that cheats hurts the others | One tenant sends far more than it bought. If the system keeps honouring its guarantee, the well-behaved tenants pay for it. | A token bucket tracks whether each slice is inside the traffic it bought; a slice outside its contract keeps best-effort service but loses its priority claim. | Stress scenario (URLLC and MIoT both over-sending) still 1.47 % vs 27.20 % unmanaged |
| 6. Nobody notices slow drift | A slice degrades by a few percent a minute. No alarm fires until a promise breaks. | A two-channel monitor watches for sudden bursts and for gradual shift, confirms before it speaks, and reports one alarm per event instead of a storm. | Monitor is wired in and reported on; it does not yet act on what it sees (stated as a limitation, §24.4) |

> **Note.** Problem 4 is the one the project is named after, and it is the one where we report a result against ourselves. Prediction clearly helps while the controller is imperfect; once the scheduler faults were fixed, the reactive controller was already close to perfect and the forecast had little left to win. The eight-seed test in v1.1 (§24.5) confirmed it: forecasting gives no significant gain in these scenarios. That is the honest shape of the finding.

## 32. What makes this hard

The challenges, in plain English, and what each one forced us to do.

| Challenge | Why it is hard | How we dealt with it |
|---|---|---|
| The thing you are measuring is broken | A network simulator is software, and software has bugs. Five faults in the radio scheduling were silently distorting every number — one of them crashed the run outright. | Measure first, believe later. Each fault was found by looking at per-packet traces, fixed, and written up with before/after evidence (§24.3). |
| Averages lie | A slice can average 2 Mbps and still break its promise every few seconds. Reporting means would have made this project look better and mean nothing. | We score **windows**: each 100 ms either kept the promise or did not, and we report the percentage that did not, plus the 99th-percentile delay. |
| The future is only knowable a little | Radio demand is bursty. Forecasting it over minutes is hopeless; over the next 300 ms it is often possible. | Forecast exactly one control period ahead, per slice, and pick the model per slice by cross-validation rather than picking one favourite model everywhere. |
| Under-predicting and over-predicting are not equally bad | Predicting too little breaks a promise; predicting too much wastes airtime. A normal error measure treats these as the same. | For the latency-critical slices we select on **quantile (pinball) criteria**, which charge more for under-prediction, and a candidate is only adopted if it does not under-provide more often than the model it replaces; we also report the under-provision rate separately. |
| An AI you cannot explain cannot be deployed | No operator will let an opaque model decide who gets airtime on a live network. | The AI only **forecasts**. Every actual allocation is made by seven written rules (R1–R7) that are checked in every control period, so the decision is always explainable and auditable. |
| Proving it is not luck | One good run proves nothing. Different random conditions can flip a result. | Multiple seeds, both an in-contract and a stress scenario, five policies compared on the identical network, and reruns that are byte-identical. |
| It is enormously slow | The radio model computes every packet, every retransmission, every scheduling decision. A 120 s experiment takes hours; the multi-cell one takes tens of hours per run. | A small experiment first to find the faults cheaply, then the large one on a second machine, with a short 'core' plan that answers the main question in about 1.5 days. |
| Memory, not just time | Running many big simulations side by side ran the second machine out of memory and Linux killed two runs. | Never more parallel runs than physical cores, 2 GB budgeted per run, and a recommender that sizes the campaign to the machine it is on. |
| The temptation to move the goalposts | When one of twenty checks fails, the easy fix is to soften the check. | The checklist is generated from the raw results, not typed by hand, and it reports **19/20** with the failing check named. |

## 33. Every step of the project, in plain English

Fourteen steps, in the order they were done. For each one: what happens, why it is done that way, and how you would know it worked. Section 34 repeats all fourteen technically.

### Step 1 — Write down the promises

- **What happens.** Four tenants are defined with a written contract each: a factory slice (URLLC, 20 Mbps, answers within 1 ms, 99.999 % reliable), a video slice (eMBB, 60 Mbps, 10 ms), a meter slice (MIoT, 3 Mbps, 300 ms, never less than 2 % of the airtime) and a second video tenant that joins partway through and leaves again.
- **Why this way.** You cannot measure whether a promise was kept until the promise is written as numbers. These four cover the three service families the standards define, plus one arriving and departing tenant so the lifecycle is exercised rather than assumed.
- **How you know it worked.** Every later result is expressed against these numbers; nothing in the system is allowed to define success for itself.

### Step 2 — Build a small world that behaves like a real one

- **What happens.** A 5G cell at 3.5 GHz with 100 MHz of spectrum, an LTE anchor, and fourteen devices spread around it, moving. Traffic follows a 120-second storyline: the new tenant joins at 30 s, a video crowd builds from 40 to 80 s, a sensor storm hits at 60 s, an alarm burst at 90 s, the tenant leaves at 100 s and is deleted at 110 s.
- **Why this way.** Random traffic proves nothing in particular. A scripted storyline means every policy faces exactly the same bad minute, so differences between them are the policy and not the luck of the draw.
- **Why so small.** Fourteen devices is deliberately cheap. The small world is where you find your own mistakes; the large one is where you confirm the answer.

### Step 3 — Teach the radio who each packet belongs to

- **What happens.** A registry is added that knows which slice every device belongs to, counts every byte sent, and hands the scheduler a target share of airtime per slice.
- **Why this way.** A stock scheduler is slice-blind: it sees users, not contracts. Without this layer there is nothing to steer and nothing to measure.
- **How you know it worked.** The bytes counted per slice match the bytes the traffic generators sent, and the airtime actually given matches the airtime asked for.

### Step 4 — Measure in windows, not in averages

- **What happens.** Time is cut into 100 ms windows. In each window, for each slice, we record throughput, delay percentiles, losses, whether the guarantee was met and whether the promise was kept — one line of data per slice per window.
- **Why this way.** A promise is kept or broken moment by moment, so that is the unit of scoring. This single decision is what stops the project from flattering itself.
- **How you know it worked.** The windows add up to the run totals, and two identical runs produce identical files byte for byte.

### Step 5 — Build the baselines before the clever thing

- **What happens.** Three ordinary ways of running the network are implemented and measured: everyone shares one pot; each slice gets a fixed permanent share; the urgent slice always goes first.
- **Why this way.** 'Our system is good' is meaningless. 'Our system breaks 0.93 % of promises where the fixed split breaks 6.78 % and priority breaks 9.91 % on the identical network, same seeds, same storyline' is a result.
- **Why these three.** They are what real networks actually do today, not strawmen.

### Step 6 — Close the loop: a controller that reacts

- **What happens.** Ten times a second, a controller reads the last window, decides each slice's share for the next window using seven written rules, and sends it to the scheduler.
- **Why rules and not a neural network.** Because the decision has to be explainable and auditable. The rules cover, in order: protect the deadline slice, keep every floor, honour guarantees while the tenant is inside its contract, lend out spare capacity, take it back quickly, admit or refuse new tenants, and never exceed 100 % of the airtime.
- **How you know it worked.** An audit runs inside every simulation and confirmed 0 rule violations in 14,400 control periods.

### Step 7 — Learn to see 300 ms into the future

- **What happens.** Five forecasting methods — from 'assume it stays the same' up to a small neural network — are trained on the recorded windows and scored. Each slice gets the method that wins for that slice.
- **Why per slice.** Sensor traffic, video traffic and alarm traffic behave nothing alike. Forcing one model on all three is worse than letting each have the one that fits it.
- **Why the scoring is unusual.** Predicting too little breaks a promise; predicting too much only wastes a little airtime. So the scoring charges more for under-prediction than over-prediction.
- **Why the training is split by seed.** A model is tested on radio conditions it never trained on. Otherwise you are grading it on the answers it was shown.
- **v1.1 addition.** An LSTM and a small Transformer joined the contest. The Transformer won for sensor traffic and runs live; the LSTM won for no slice.

### Step 8 — Act before the surge, not after it

- **What happens.** The controller now allocates for the demand it expects next, not the demand it just saw, and it refuses a new tenant whose arrival it predicts would break the existing promises.
- **Why this is the whole point.** A missed 1 ms deadline cannot be repaired afterwards. The only place to win is before the packet arrives.
- **What the measurements say.** On three seeds, in-contract broken windows fell from 1.14 % (reacting) to 0.93 % (predicting), while under stress the reactive version won (1.18 % vs 1.47 %). The eight-seed test in v1.1 showed both differences are noise: forecasting gives no significant gain here. The predictive admission test never made a different decision from the simple one, because no tenant asked for a slice during a surge.

### Step 9 — Stop one tenant's greed from becoming another's loss

- **What happens.** Each slice has a token bucket: it earns tokens at the rate it paid for and spends them as it sends. While it has tokens it is 'in contract' and its guarantee is honoured ahead of others; when it runs dry it still gets served, but only from the spare.
- **Why this way.** Without it, the fair thing and the contractual thing diverge: a tenant sending triple what it bought would pull priority away from a tenant that behaved.
- **How you know it worked.** The stress scenario — where two tenants deliberately over-send — still finishes at 1.47 % broken windows against 27.20 % with no management at all.

### Step 10 — Watch for trouble that has not broken anything yet

- **What happens.** A monitor watches each slice on two channels: a sudden jump, and a slow drift away from normal. It waits for confirmation before speaking and stays quiet for a cooldown afterwards, so one problem produces one alarm.
- **Why this way.** An alarm per window would be noise. The value of a monitor is in being believed.
- **Stated honestly.** It reports; it does not yet act. Closing that loop is named as future work, not claimed as done.

### Step 11 — Test the system, not just run it

- **What happens.** Unit tests on the rules; a deliberate sabotage of the allocator to check the tests actually catch a break; a full control-loop test over the whole 120-second storyline; an audit inside every run; and reruns compared byte for byte.
- **Why the sabotage test.** A test suite that passes on broken code is worse than no test suite. Breaking the code on purpose is the only way to know the tests are awake.
- **Why byte-identical reruns matter.** They prove a result can be reproduced exactly, which means any difference between two runs is caused by the change you made and nothing else.

### Step 12 — Judge it against a checklist you cannot argue with

- **What happens.** Twenty checks — every claim the project makes — are computed directly from the raw result files by a script, across all seeds, with no numbers typed in by hand.
- **Why generated and not written.** Hand-written conclusions drift away from the data. Generated ones cannot.
- **The result.** 19 of 20 pass. The one that fails is 'forecasting beats no-forecasting under stress', and it is printed as a failure with its numbers. v1.1 repeated the comparison on eight seeds with the pass rule fixed in advance; the answer stayed no (§24.5).

### Step 13 — Make it bigger and more 6G-like

- **What happens.** Three cells 200 m apart, 51 devices, handovers between cells, a per-cell allocation engine with one network-wide admission decision on top, a cap on the video buffer to cut its worst delays, and an optional '6G profile' with slots twice as short.
- **Why bigger.** A single cell cannot show handovers, cell-edge interference or the effect of a decision made network-wide. The August study was at this size, so matching it makes the comparison fair.
- **Why shorter slots.** Half the slot length is half the waiting time before your turn — the cheapest available step towards a sub-millisecond target. Early evidence: URLLC median 1 ms → 0.5 ms, labelled provisional until the full run finishes.

### Step 14 — Run it at scale, hand it over, analyse the result

- **What happens.** The whole v2 package — code, setup script, self-test, campaign runner, progress and packing tools, and a written procedure — is handed to a second machine so the long campaign runs there. It packs its own results into one zip to bring back for analysis.
- **Why hand it over.** Each run takes tens of hours and several gigabytes; the development machine cannot host it.
- **Why the self-test first.** Fifteen minutes of checking beats two days of running the wrong thing.
- **What comes back.** Per-window data for every run, the run metadata, and the summary tables — enough to recompute every claim from scratch.
- **Status (Dec 2026).** The first attempt on the second machine lost two runs to memory exhaustion and finished none of the 22 runs in two days, so it was stopped. The tooling was corrected (§34.8). No v2 result exists yet.

## 34. The same fourteen steps, technically

Same order, same numbering. For each step: what is actually built, the mechanism, the parameters that matter, what was rejected, and the evidence.

### 34.1 Steps 1–4: contracts, scenario, instrumentation

| Step | Mechanism | Why this and not the alternative |
|---|---|---|
| 1. Contracts | `SliceSpec` per slice: `gbrMbps`, delay budget, reliability target, `minShare` floor, `maxShare` ceiling, plus token-bucket rate and burst. Attribute names mirror the TS 28.541 resource model so the mapping to the standard is one-to-one. | Rejected: inventing our own QoS vocabulary. Mirroring 28.541 means an examiner can check each field against the specification instead of taking our word for it. |
| 2. Scenario | ns-3.38 / ns-3-mmwave-oran. NR n78, 3.5 GHz, 100 MHz, numerology 2 (0.25 ms slots), 12 data symbols per slot, 64-element array, 3GPP UMi (TR 38.901), EN-DC with an LTE anchor. Traffic is a scripted 120 s storyline driven by per-slice generators. | Rejected: stochastic-only traffic. A scripted storyline makes the five policies face an identical event sequence, so the between-policy difference is attributable. |
| 3. Slice-aware RAN | `slice-registry` (UE→slice map, byte and airtime accounting, target shares) plus `slice-aware-mac-scheduler`, which replaces the stock TDMA scheduler and allocates symbols per slice per slot: deadline traffic first, then guarantees while in contract, then floors, then spare by weight. | Rejected: steering with RLC queue thresholds only. Symbol-level allocation is where airtime actually is; anything above it is advisory. |
| 4. Measurement | One `windows.jsonl` line per slice per 100 ms window: bytes, throughput, delay p50/p95/p99, loss, guarantee met, SLA window kept; `meta.json` per run with configuration, versions, seed, wall time and diagnostic counters (including stale-HARQ events). | Rejected: run-level means. Window scoring is the only unit under which an SLA percentile claim means anything. |

### 34.2 Steps 5–6: baselines and the rule-based control loop

The five policies compared on the identical network are `shared` (no slice awareness), `static` (fixed shares), `priority` (strict precedence), `orch_reactive` (the control loop on measured demand) and `orch` (the same loop on forecast demand). v2 adds `orch_v1` — the previous release's controller on the new network, so a version comparison is apples to apples — and `orch_6g` for the short-slot profile.

The loop runs every **100 ms**: 1,200 control periods per 120 s run, 14,400 audited across the twelve orchestrated v1 runs. campaign. Each period the orchestrator reads the previous window, produces a share vector, and writes it to the scheduler over a line protocol handled by `ns3_bridge.py`.

| Rule | What it enforces |
|---|---|
| R1 | Delay-critical demand is served first within the slot. |
| R2 / R2a | Guaranteed bit rate is honoured while the slice is inside its token bucket; R2a handles the banked-credit case so accumulated entitlement cannot jump a live deadline. |
| R3 | Every slice keeps its `minShare` floor (MIoT's access floor is 2 %). |
| R4 | Capacity above the floors and guarantees is lent out by weight. |
| R5 | Lent capacity is reclaimed within one control period when the owner needs it. |
| R6 / R6b | Admission control: R6 refuses a tenant whose static demand does not fit; R6b refuses one whose **forecast** demand would not fit. |
| R7 | The allocation sums to at most 100 % of available symbols. |

> **Note.** The machine learning never allocates. It produces a number — expected demand for the next period — that R2, R4 and R6b consume. Every allocation is therefore reconstructable from the rules and the inputs, which is what makes the audit possible at all.

### 34.3 Steps 7–8: the forecasting layer

| Element | Choice | Reason |
|---|---|---|
| Horizon | Three windows (300 ms) ahead, per slice, per metric — and the **peak** over those windows, not the mean | Long enough to act before a ramp arrives, short enough to stay accurate. Provisioning for the mean of a bursty signal guarantees being late for the burst, hence the peak. |
| Candidate models | persistence · EWMA · Holt (trend) · `ar_log` (autoregressive on log demand) · a small GRU; v1.1 adds an LSTM and a causal Transformer (one pre-LayerNorm layer, 30-period history, ALiBi recency bias) | A spread from trivial to neural, so the reported gain is measured against a real baseline. Persistence is not a strawman — for bursty slices it is hard to beat. |
| Selection | Leave-one-seed-out cross-validation, per slice | Tests the model on radio conditions it never saw. Selecting on the same seeds it trained on would inflate every reported gain. |
| Loss | Per slice: quantile (pinball) criteria for URLLC and MIoT with an under-provision guard; MAPE/RMSE for eMBB | Under-prediction costs an SLA violation; over-prediction costs a little airtime. A symmetric loss would optimise for the wrong thing. |
| Reported metrics | MAPE, RMSE and **under-provision rate** separately | Accuracy alone hides the direction of the error, which is the part that breaks promises. |
| Deployment | Selected models frozen into `models/slice_forecasters.json`, read at run time; v1's selection kept as `slice_forecasters_v1.json` | Runs stay deterministic and the old controller stays reproducible for the version comparison. |
| v1.1 selection | URLLC: persistence · eMBB: GRU · mMTC: Transformer, all in pure Python inside the loop (Transformer 0.28 ms per step) | Chosen on separate validation seeds; the pure-Python outputs match PyTorch to a relative error below 8.7 × 10⁻⁷. |

### 34.4 Step 9: the contract policer

A token bucket per slice, filling at the contracted rate with a bounded burst. A slice with tokens is **in contract** and R2 honours its GBR ahead of spare-capacity claims; a slice out of tokens drops to best-effort weight but is never cut off — the floors in R3 still apply. This is what separates the 'in contract' scenario from the 'stress' scenario: in stress, URLLC and MIoT deliberately send beyond their buckets, and the question is whether the well-behaved slices still hold. They do: 1.47 % broken windows against 27.20 % unmanaged.

### 34.5 Step 10: the anomaly monitor

- **Channel A — burst:** a robust z-score on the short window against a rolling baseline, for step changes.
- **Channel B — drift:** a slower statistic over a longer baseline, for degradation that never produces a single dramatic sample.
- **Confirmation and cooldown:** a candidate must persist for a confirmation count before it is declared, and a cooldown suppresses repeats, so one physical event yields one alarm.
- **Scored as:** precision and recall against the known storyline events, not by eye.
- **Status:** monitor only — the detection output is not wired into allocation. Named as future work in §24.4 and §26.

### 34.6 Steps 11–12: verification and honest validation

| Layer | What it checks |
|---|---|
| Unit tests | Each rule in isolation, including boundary cases (empty slice, over-subscription, tenant arriving mid-run). |
| Mutation check | The allocator is deliberately broken; the suite must fail. Proves the tests are load-bearing. |
| Control-loop test | The whole 120 s storyline through the orchestrator with synthetic inputs, checking every period's output against the rules. |
| In-run audit | Inside every simulation, each allocation is re-checked against R1–R7. Result: 0 violations in 14,400 periods (v1) and in 38,400 periods (v1.1). |
| Determinism | Two runs at the same seed compared byte for byte, including the JSONL output. |
| Checklist | `validate_checklist.py` recomputes all 20 claims from the raw runs, averaged over all seeds, and writes the caveat text from the data. Score: **19/20**. |

> **Key point.** The failing check is stated in full: under stress, forecasting (1.47 %) did not beat no-forecasting (1.18 %). After the scheduler defects were repaired the reactive controller was already near the ceiling, so there was little headroom left for prediction to win. The criterion was not softened to make it pass. v1.1 repeated the comparison on eight seeds with the pass rule fixed in advance: no significant difference in either scenario.

### 34.7 Step 13: the multi-cell and 6G extensions

| Extension | Implementation | Why |
|---|---|---|
| Multi-cell | `nCells` gNBs on a ring at 200 m ISD; per-cell allocation engines in `multicell.py`; per-cell quotas pushed as `CQ <cell>` tokens; UE→cell mapping in the registry with per-cell slice shares. | Airtime is a per-cell resource; one global share vector would be physically meaningless. |
| Network-wide admission | R6/R6b evaluated on the **sum** of per-cell figures, with each slice's guarantee split across cells by its UE share there. | A tenant is admitted to the network, not to a cell, so the admission test has to be network-wide while enforcement stays per cell. |
| Handovers | Threshold / FixedTtt / DynamicTtt modes, selected by measurement: Threshold gave 89.6 % URLLC-within-budget against 64.6 % for FixedTtt, despite switching most often. | Chosen on evidence rather than on the usual assumption that fewer handovers is better. |
| Stale HARQ fix | Feedback arriving for a released UE is discarded and counted (`m_staleHarqFeedback` in `meta.json`) instead of aborting; release purges the HARQ lists. | This is a defect in ns-3 itself, exposed by multi-cell handovers. Counting rather than silently ignoring keeps the fix auditable. |
| eMBB buffer cap | Downlink buffer reduced from 4 MB to 384 kB. | Most of eMBB's tail delay was standing queue, not shortage of airtime. Early evidence: p95 382 ms vs 956 ms — provisional until the full campaign. |
| 6G profile | Numerology 3: 0.125 ms slots, same 100 MHz carrier. | Halves scheduling latency, the dominant term in the URLLC budget at this scale. Early evidence: URLLC median 1 ms → 0.5 ms, 71 % within 0.5 ms in a 2 s test — provisional. |

### 34.8 Step 14: campaign, packaging and analysis

- **Plan.** 22 runs: five configurations × two scenarios × two seeds, plus two 6G-profile runs; `orch_v1` included so v2-vs-v1 is measured on the identical network. A 6-run `core` plan (about 1.5 days) answers the central question if the full plan is too long.
- **Sizing.** `recommend.py` budgets 2 GB per run and caps parallelism at the physical core count — the correction after Linux OOM-killed two runs of the first attempt at 8-way parallelism in 11 GB.
- **Procedure.** `setup.sh` (builds and verifies) → `selftest.sh` (about 15 minutes) → `run.sh` → `progress.sh` → `pack.sh`, with a `MANIFEST.sha256` over 45 files checked at unpack time.
- **What returns.** `windows.jsonl` and `meta.json` per run, plus generated summaries: enough to recompute every figure independently.
- **Analysis on return.** `check_runs.py` for completeness, `summary.py` for the tables, then orch vs orch_v1 vs orch_reactive vs the three baselines in both scenarios, the 6G runs against numerology 2, and the whole thing cross-checked against v1 and against the August study.

## 35. The decisions, and what was rejected

| Decision | Alternative rejected | Why |
|---|---|---|
| Rules allocate, AI only forecasts | End-to-end learned allocation (e.g. deep RL) | Auditability. An operator must be able to ask why a slice got 12 % of the airtime, and get an answer, and an audit must be able to verify it. |
| Window-level SLA scoring | Run-level means | A mean hides exactly the seconds an SLA exists to protect. |
| Pinball loss | MSE | Under- and over-prediction have different costs in this system. |
| Per-slice model selection | One model for all slices | The three traffic families have nothing in common statistically. |
| Leave-one-seed-out CV | Random train/test split | A random split leaks the same radio realisation into both halves. |
| Fix the simulator, publish the fixes | Work around the faults quietly | Every reported number depended on them, and two of the five would have flattered our results. |
| Default build, not the release build | Optimised release build | Measured byte-identical output but only ~10 % faster — not worth the divergence risk. |
| Threshold handover mode | FixedTtt (fewer handovers) | Measured 89.6 % vs 64.6 % URLLC within budget. Evidence beat intuition. |
| Small experiment first, large second | Go straight to the large campaign | All five defects were found on the cheap configuration. Finding them at 40 hours per run would have cost weeks. |
| Generated checklist reporting 19/20 | A hand-written conclusions section | The one failure is the most interesting result in the project. |

## 36. What would prove this project wrong

A claim that cannot fail is not a result. These are the specific outcomes that would falsify what we say, and they are all things the large campaign can produce.

- **`orch` is no better than `orch_reactive` in the in-contract scenario too.** This one has already happened on one cell: the v1.1 eight-seed test found no significant difference in either scenario. On this evidence prediction adds nothing once the scheduler is correct, and the honest conclusion is 'fix your scheduler before adding AI'. A scenario where allocation lag causes the misses could still show a benefit.
- **The baselines close the gap at scale.** If a fixed split performs near 1 % across three cells, the gain measured at one cell was an artefact of the small configuration.
- **The eMBB buffer cap does not hold up at full length.** The 382 ms figure comes from a compressed test; a full run could show the tail returning.
- **The 6G profile's latency gain disappears under real load.** 0.5 ms median was measured in a 2 s test with light traffic; overheads may eat it at 51 UEs.
- **`orch_v1` matches `orch` on the new network.** Then v2's changes are neutral and should be reported as such.
- **The URLLC stall recurs and is not explained by radio outages.** One of the five worst cases is already unexplained; if the pattern persists, the reliability claim needs weakening.

> **Note.** This is why v1 was frozen before v2 began, and why `orch_v1` runs inside the v2 campaign: so that any of these outcomes can be demonstrated on identical ground rather than argued about.

## 37. From here to a real network

| Stage | What it involves | What it would prove |
|---|---|---|
| Now — simulation | ns-3 with a correct slice-aware scheduler, measured over seeds and scenarios: v1 (3 seeds) and v1.1 (8 seeds), written up as an IEEE-format paper. | The control logic is sound and the gains are real inside the model. |
| Next — software RAN | The same orchestrator driving OpenAirInterface or srsRAN over real radios in a lab. | The gains survive real hardware timing, real channels and real protocol stacks. |
| Then — RIC integration | Package the controller as a Near-RT RIC xApp with E2 as the interface, so it plugs into an O-RAN deployment rather than into our scenario file. | It fits the architecture operators are actually building. |
| Then — closed-loop anomaly response | Let the monitor's output feed admission and allocation, with a safe fallback. | The remaining open loop in the design is closed. |
| Then — field trial | A private campus network with genuine tenants and genuine penalties. | The only test that matters commercially. |

Each stage keeps the same discipline: write the promise as numbers, measure in windows, compare against the ordinary way of doing it, generate the verdict from the raw data, and report the checks that fail alongside the ones that pass.

> **Key point.** If you remember one sentence from this guide: **the contribution is not the neural network — it is a controller whose every decision can be explained and audited, measured honestly enough that it reports the one test it loses.**
