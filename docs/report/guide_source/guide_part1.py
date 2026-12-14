# -*- coding: utf-8 -*-
"""PRISM study guide — Part 1: plain English. Blocks are simple tuples so both the Word
renderer and the web renderer read the same content. Inline **bold** is supported."""

H1 = lambda t: ("h1", t)
H2 = lambda t: ("h2", t)
H3 = lambda t: ("h3", t)
P = lambda t: ("p", t)
B = lambda *i: ("bullets", list(i))
N = lambda *i: ("numbers", list(i))
T = lambda head, *rows: ("table", [head] + list(rows))
NOTE = lambda t: ("note", t)
KEY = lambda t: ("key", t)
CODE = lambda t: ("code", t)

PART1 = [
    H1("Part 1 — The whole field in plain English"),
    P("This part assumes nothing. No jargon is used before it is explained, and every technical word "
      "that appears later in Part 2 is introduced here in everyday language first. If you read only "
      "Part 1, you will still be able to follow a conversation about this project and defend it."),

    # ──────────────────────────────────────────────── 1
    H2("1. What a mobile network is actually made of"),
    P("When you use your phone, four things are involved. Understanding these four is enough to "
      "understand almost everything else."),
    T(["Piece", "Everyday name", "What it really does"],
      ["The device", "Your phone", "Turns your data into radio waves and back again. In the standards "
       "it is called a UE (User Equipment) — a phone, a car, a sensor, a robot."],
      ["The mast", "The cell tower", "The radio station your phone talks to. Called a base station; in "
       "4G an eNB, in 5G a gNB. One mast covers an area called a cell."],
      ["The core", "The invisible middle", "A set of computers that know who you are, whether you have "
       "paid, where you are, and where to send your data next."],
      ["The internet", "Everything else", "YouTube, WhatsApp servers, your bank — the actual destination."]),
    P("So your video call goes: **phone → mast → core → internet → back again**, about fifty times a "
      "second, without you noticing."),

    # ──────────────────────────────────────────────── 2
    H2("2. What actually happens when you send something"),
    P("Nothing travels as a single lump. Everything is chopped into small pieces called **packets** "
      "— each roughly the size of a text message or smaller. A one-second video clip may be thousands "
      "of packets. Each packet is labelled, sent, and reassembled at the other end."),
    N("Your app hands a packet to the phone's radio software.",
      "The phone asks the mast for permission to transmit. It cannot just shout — everyone shares the "
      "same airwaves, so the mast decides who speaks when.",
      "The mast grants a tiny slot of time. The packet goes over the air.",
      "The mast passes it to the core, which passes it to the internet.",
      "The reply comes back the same way."),
    P("Two numbers describe how well this went. **Delay** (also called latency): how long a packet took, "
      "measured in milliseconds — thousandths of a second. **Throughput**: how many packets per second "
      "you get, usually expressed as megabits per second (Mbps). A third matters just as much: **loss** "
      "— packets that never arrived at all."),
    NOTE("A useful sense of scale: a blink is about 100 milliseconds. A factory robot's emergency "
         "command must arrive in 1 millisecond — a hundred times faster than a blink."),

    # ──────────────────────────────────────────────── 3
    H2("3. Radio: the thing everybody has to share"),
    P("This is the heart of the whole problem, and it is worth being precise about."),
    P("Radio is not like a cable. A cable can be added. Radio is a fixed, finite natural resource: a "
      "band of frequencies, licensed by the government, that the mast is allowed to use. Our simulated "
      "network uses a 100 MHz band at 3.5 GHz — a typical 5G allocation in India and Europe."),
    P("That band is shared in **time**. The mast slices every second into thousands of tiny intervals "
      "and decides, interval by interval, which device gets to transmit. In our network one interval "
      "is a quarter of a millisecond, so the mast makes **4,000 decisions every second**. That decision "
      "— who gets the airwaves right now — is called **scheduling**, and it is the single most "
      "important mechanism in this project."),
    P("Two more facts about radio that explain most surprises:"),
    B("**Quality changes constantly.** Move behind a wall, turn your body, let a bus pass, and the signal "
      "weakens. When the signal is weaker the same slot of time carries fewer bits, so capacity is not a "
      "fixed number — it changes second by second, per device.",
      "**Capacity is shared, not personal.** If a mast can deliver 150 Mbps in total and ten people "
      "want 30 Mbps each, someone is not getting what they asked for. There is no extra capacity to "
      "conjure. The only question is who suffers — and that is a policy decision.") ,

    # ──────────────────────────────────────────────── 4
    H2("4. The generations, and why 6G is a different kind of problem"),
    T(["Generation", "Roughly when", "The headline change"],
      ["1G", "1980s", "Analogue voice calls. No data."],
      ["2G (GSM)", "1990s", "Digital voice, and SMS. First data, painfully slow."],
      ["3G", "2000s", "Real mobile internet, first video calls."],
      ["4G (LTE)", "2010s", "Everything becomes internet data, including voice. Streaming becomes normal."],
      ["5G (NR)", "2020s", "Three things at once: much faster data, very low delay for machines, and "
       "huge numbers of devices. Introduces slicing."],
      ["6G", "~2030, in research", "The network is expected to run itself: predict demand, reconfigure "
       "in milliseconds, and hold much harsher promises (0.5 ms, a million devices per square kilometre)."]),
    P("The important point for this project: **5G already introduced slicing. 6G changes who operates "
      "it.** In 5G, slices are largely set up by engineers and left alone. In 6G the network is expected "
      "to create, resize and remove slices by itself, faster than any human could react, while proving "
      "that one customer's traffic never damages another's."),

    # ──────────────────────────────────────────────── 5
    H2("5. Network slicing: the idea"),
    P("Imagine one motorway. On it you have ambulances, delivery lorries and a million postmen on "
      "bicycles. They need completely different things: the ambulance needs to never be blocked, the "
      "lorry needs a wide lane, the postmen just need to get through eventually."),
    P("A **network slice** is a lane painted on that motorway: a logical private network carved out of "
      "one physical network, with its own promise about speed, delay and reliability. The customers "
      "using a slice (a factory, a stadium operator, a utility company) are called **tenants**."),
    P("The standards group the promises into three families:"),
    T(["Family", "Full name", "Who uses it", "What it needs"],
      ["URLLC", "Ultra-Reliable Low-Latency Communication", "Factory robots, self-driving cars, remote "
       "surgery", "Tiny messages that must arrive within about 1 ms, essentially always. Late equals "
       "useless — and possibly dangerous."],
      ["eMBB", "Enhanced Mobile Broadband", "Video streaming, video calls, browsing", "Large, steady "
       "bandwidth. A little delay is fine; running out of speed is not."],
      ["mMTC / mIoT", "Massive Machine-Type Communication", "Water meters, parking sensors, farm sensors",
       "Each message is tiny and rare, but there can be a million devices. What matters is that "
       "everybody eventually gets through."]),
    KEY("The whole difficulty is that these three share one radio. Serve the video perfectly and the "
        "robot's command waits behind it. Protect the robot at all costs and the sensors never get a "
        "turn. Somebody must arbitrate, continuously."),

    # ──────────────────────────────────────────────── 6
    H2("6. SLA — the promise, and how it is measured"),
    P("An **SLA (Service Level Agreement)** is the contract between the network operator and the tenant. "
      "It is not marketing language; it is a set of numbers, and money usually depends on meeting them."),
    T(["Promise", "In plain words", "Typical example"],
      ["Latency", "How long a packet may take", "URLLC: 1 ms. Video: 100 ms."],
      ["Throughput", "How much data per second is guaranteed", "60 Mbps for a video slice."],
      ["Reliability", "What fraction must arrive in time", "99.999 % — meaning at most 1 in 100,000 may be late."],
      ["Jitter", "How much the delay is allowed to wobble", "A steady 20 ms is better than 5 ms that "
       "sometimes becomes 200 ms."],
      ["Availability", "How much of the time the service must exist at all", "99.99 % of the year."]),
    P("Two things about these numbers trip people up, and both matter for this project:"),
    B("**Averages hide the problem.** If 999 packets arrive in 1 ms and one takes 400 ms, the average "
      "looks excellent and the robot still crashed. That is why serious work quotes **percentiles**: "
      "the 99th percentile (p99) is the value that 99 % of packets stay under. The 99.999th percentile "
      "is what URLLC actually cares about.",
      "**A promise only binds if the customer keeps their side.** An SLA says 'you may send up to "
      "20 Mbps and we will deliver it within 1 ms'. If the tenant sends 60 Mbps, the operator is not "
      "obliged to serve the excess — and must not let that excess damage other tenants. This is called "
      "staying **in contract**, and enforcing it is a real piece of engineering."),

    # ──────────────────────────────────────────────── 7
    H2("7. Who decides the rules: standards bodies"),
    P("Networks from different vendors have to work together, so the rules are written down publicly by "
      "standards organisations. Four matter here."),
    T(["Body", "What it is", "What it gives us"],
      ["3GPP", "The global partnership that writes the mobile standards themselves (GSM, LTE, 5G NR, "
       "and now 6G)", "The definition of slices, the quality classes, and the management operations we "
       "implement. Documents are called TS (Technical Specification) plus a number."],
      ["O-RAN Alliance", "An industry group pushing open, multi-vendor radio networks with built-in "
       "places for AI", "The idea of a 'RIC' — a controller where software like ours legitimately "
       "belongs."],
      ["IETF", "The internet's standards body", "How slices extend across the transport network between "
       "sites (RFC 9543)."],
      ["ITU-R", "The UN agency for radio spectrum", "The top-level targets each generation must meet — "
       "including the 6G numbers we are chasing."]),
    P("Three 3GPP documents are worth knowing by name, because our project implements them: "
      "**TS 28.530** (what slice management means), **TS 28.531** (the actual operations: create a slice, "
      "activate it, change it, deactivate it, delete it) and **TS 23.501** (the quality classes, the 5QI "
      "table). You do not need to read them to understand this work, but naming them correctly is the "
      "difference between sounding informed and sounding vague."),

    # ──────────────────────────────────────────────── 8
    H2("8. The life of a slice"),
    P("A slice is not permanent furniture. It is created for a customer, lives for a while, changes "
      "size, and is eventually removed. 3GPP calls these steps by specific names, and our software "
      "performs each one:"),
    T(["Step", "Standard name", "In plain words"],
      ["Create", "allocateNsi", "A tenant asks for a slice. The network checks whether it can honour the "
       "promise without breaking existing ones, and accepts or refuses. Refusing is a feature, not a "
       "failure — over-promising is how everyone's service degrades."],
      ["Switch on", "activateNsi", "The slice starts carrying real traffic."],
      ["Resize", "modifyNsi", "Its share of the radio goes up or down. In our system this happens ten "
       "times a second, automatically."],
      ["Switch off", "deactivateNsi", "The slice stops carrying traffic; its resources return to the pool."],
      ["Delete", "deallocateNsi", "The slice is removed entirely."]),
    P("The decision at the 'create' step is called **admission control**. It is exactly the same idea as "
      "a restaurant refusing a booking it cannot seat: unpleasant, but better than seating everyone and "
      "serving nobody."),

    # ──────────────────────────────────────────────── 9
    H2("9. Where AI actually fits (and where it does not)"),
    P("'AI' here does not mean a chatbot. It means three specific, modest jobs:"),
    T(["Job", "What it does", "Why a human cannot"],
      ["Predict", "Looks at the last few seconds of traffic and estimates the next few hundred "
       "milliseconds", "So capacity is moved **before** the surge, not after the complaints. Humans "
       "cannot react in 300 ms."],
      ["Decide", "Divides the radio between slices, according to rules, every 100 ms", "Thousands of "
       "decisions per hour, each needing consistency with a contract."],
      ["Detect", "Flags when a slice starts behaving abnormally", "A person watching dashboards notices "
       "minutes later; by then the SLA is already broken."]),
    P("Equally important is what AI does **not** do here. It does not invent the rules — the contracts "
      "and priorities come from the SLAs. It does not get to break isolation because it 'thinks' one "
      "tenant matters more. Every decision our system makes is checked against written rules "
      "afterwards, and any violation is recorded. In a field where a wrong decision can cost a factory "
      "real money, an unexplainable AI is not acceptable."),

    # ──────────────────────────────────────────────── 10
    H2("10. Why we simulate instead of using real equipment"),
    P("A real 5G test network with three masts, spectrum licences and 51 devices costs a fortune and "
      "cannot be rewound. A **simulator** recreates the whole thing in software: the radio waves, the "
      "packets, the queues, the protocols, the interference. We use **ns-3**, the standard open-source "
      "network simulator used in research, with an add-on that models 5G (and the O-RAN architecture)."),
    B("**Everything is measurable.** You can see every packet's fate, which no real network lets you do.",
      "**Everything is repeatable.** The same input gives exactly the same output, so a change can be "
      "proven to be the cause of an improvement.",
      "**Everything is free** except time — and time is the catch. Simulating the radio in this much "
      "detail costs roughly 17 minutes of computer time for one second of network time on a normal "
      "laptop."),
    NOTE("This is why a two-minute experiment takes about 40 hours, and why the large-scale campaign is "
         "measured in days. Nothing is wrong when that happens; it is the price of modelling every packet."),

    # ──────────────────────────────────────────────── 11
    H2("11. What this project (PRISM) actually does"),
    P("In one sentence: **PRISM is the referee that decides, ten times a second, how much of the radio "
      "each slice gets — and it does so using predictions, written rules, and enforced contracts.**"),
    P("The loop it runs, every 100 milliseconds:"),
    N("**Measure.** The simulated network reports, for each slice: how much traffic arrived, how much "
      "was delivered, the delays, the queue lengths, the losses.",
      "**Predict.** A trained model estimates each slice's demand over the next 300 milliseconds, so "
      "the network can prepare rather than react.",
      "**Decide.** Rules hand out the radio in a fixed order: first the minimum access that sensor "
      "slices are guaranteed, then each slice's contracted amount, then the deadline-critical traffic, "
      "then whatever is left over by priority.",
      "**Enforce.** A slice sending more than its contract cannot take capacity from others. Its extra "
      "traffic waits for genuinely spare capacity.",
      "**Check.** Every decision is re-examined against the rules and logged with the reason it was "
      "made. Any rule broken is counted and reported."),
    P("Underneath the orchestrator, we also had to change how the simulated mast itself hands out those "
      "quarter-millisecond slots, because the stock scheduler in the simulator served traffic in an "
      "order that quietly ruined the robots' deadlines. Four such faults were found and fixed."),
    P("Around the loop sit three more pieces: a **lifecycle manager** that performs the create/activate/"
      "modify/deactivate/delete operations by the book; an **admission controller** that refuses slices "
      "the network cannot honour; and an **anomaly monitor** that raises an alarm when a slice starts "
      "behaving strangely."),

    # ──────────────────────────────────────────────── 12
    H2("12. How we know whether it works"),
    P("We do not ask 'is the network fast?'. We ask, for every 100 millisecond window of the experiment: "
      "**did each slice get everything its contract promised — speed, delay and reliability, all at once?** "
      "If any one of them failed, that window counts as a broken promise for that slice."),
    P("Then we run the same traffic under five different ways of managing the radio, and compare:"),
    T(["Way of managing", "What it represents"],
      ["No slicing", "What the simulator does out of the box — everyone shares equally. The 'no AI' baseline."],
      ["Fixed split", "Each slice gets a permanent share, like painting permanent lane markings."],
      ["Strict priority", "Always serve the most important slice first. Simple, and brutal to the others."],
      ["Orchestrator without forecasting", "Our system, but reacting only to what has already happened."],
      ["PRISM (full)", "Our system with predictions."]),
    P("Two more disciplines make the results trustworthy. We repeat each experiment with different "
      "random conditions (**seeds**) so that a lucky run cannot be mistaken for a real effect. And we "
      "check that running the identical experiment twice produces identical results, which proves the "
      "measurements come from the system and not from chance in the measuring."),

    # ──────────────────────────────────────────────── 13
    H2("13. What is genuinely hard, stated honestly"),
    B("**The tail, not the average.** Getting 99 % of packets fast is easy. The last 0.001 % is where "
      "all the engineering effort goes, and it is exactly what URLLC's promise is about.",
      "**Physics does not negotiate.** When the demand exceeds what the radio can carry, someone must "
      "wait. Good management decides *who* waits, in line with the contracts; it cannot abolish the "
      "shortage.",
      "**Prediction has limits.** A surge that starts abruptly cannot be predicted from the past; the "
      "forecast helps with ramps and patterns, not with genuine surprises.",
      "**Isolation must be enforced, not assumed.** Without an explicit mechanism, a tenant who exceeds "
      "their contract silently steals from the others.",
      "**Simulators have bugs too.** We found and fixed several in the simulator itself, including one "
      "that crashed runs whenever a phone moved between masts. Believing a tool blindly is how wrong "
      "results get published."),
]
