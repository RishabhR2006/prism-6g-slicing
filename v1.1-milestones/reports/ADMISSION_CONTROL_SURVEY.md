# Slice admission control: a survey of ML approaches, and where PRISM sits

*Worklet milestone M1: "Survey ML approaches for traffic prediction and slice admission control".
The traffic-prediction half is covered by `PREDICTOR_MODEL_CHOICE.md` and the v1.1 forecaster
study (`FORECASTER_STUDY_v1.1.md`). This document covers admission control.*

## 1. The problem

When a tenant asks for a new slice, the orchestrator must answer **yes or no before the slice
exists**: will the network still meet every running slice's contract, and the new one's, if this
slice is let in? Accepting too much breaks SLAs for everyone; accepting too little wastes capacity
and revenue. In the 3GPP management model this decision sits inside the `allocateNsi` step of
slice provisioning (TS 28.531): the feasibility check that precedes allocation. In the 5G core,
Release 17 added the **Network Slice Admission Control Function (NSACF)**, which caps the number
of UEs and PDU sessions per slice (TS 23.501 §5.15.11). That cap counts users, not radio
resources, so the resource question remains the orchestrator's job.

## 2. The families of approaches

| Family | Idea | Representative work | What it needs | Main risk |
|---|---|---|---|---|
| **Static reservation** | Admit only if the sum of contracted guarantees fits in the capacity (often with a safety margin) | The baseline in most papers; NSACF-style quotas (TS 23.501) | Contracts only | Wastes capacity: guarantees are rarely all used at once |
| **Forecast-based (predictive) admission** | Size each running slice by its *forecast* demand, not just its contract, and admit if the forecast leaves room | Sciancalepore et al., *Mobile traffic forecasting for maximizing 5G network slicing resource utilization*, IEEE INFOCOM 2017 — a slicing broker whose forecasting module feeds admission decisions | A demand forecaster per slice | Forecast errors become SLA violations if the forecast is used to admit *more* |
| **Capacity forecasting with deep learning** | Learn how much capacity each slice must be given, trading over-provisioning against violations | Bega et al., *DeepCog*, IEEE INFOCOM 2019 | Large traffic datasets | Model error; needs real traces to train |
| **Overbooking / yield management** | Deliberately accept more than the guarantees allow, as airlines do, betting that not all tenants peak together | Salvat et al., *Overbooking network slices through yield-driven end-to-end orchestration*, ACM CoNEXT 2018 (up to 3× revenue with small SLA impact) | Revenue model, demand statistics | SLA breaches when tenants do peak together |
| **Optimisation / MDP** | Treat requests as arrivals in a Semi-Markov Decision Process and find the revenue-optimal accept/reject policy | Bega et al., *Optimising 5G infrastructure markets: the business of network slicing*, IEEE INFOCOM 2017 (admissibility region + Q-learning) | Arrival statistics, prices | Optimal only for the assumed model |
| **Reinforcement learning** | An agent learns which requests to accept from experience, typically maximising revenue minus penalties | Raza et al., ECOC 2018 / J. Lightwave Technol. 2019 (RL beat fixed heuristics by ≥ 55 %); Bega et al., IEEE Trans. Mobile Comput. 2020 (learning-based extension of the INFOCOM 2017 work) | Many training episodes, a reward (revenue) model | No hard guarantee: a learned policy can accept a request that breaks a contract |

For a wider review, Ojijo & Falowo, *A survey on slice admission control strategies and
optimization schemes in 5G network*, IEEE Access 8 (2020) 14977–14990, classify the objectives
(revenue, QoS, congestion control, fairness) and the algorithms used for each.

## 3. What PRISM does, and why

PRISM uses the first two families together, in a fixed order (`orchestrator/orchestrator.py`,
`allocate_nsi`):

- **R6 — static reservation.** The contracted guarantees of all committed and active slices plus
  the newcomer's must fit within 85 % of the carrier.
- **R6b — predictive admission.** The same test is repeated with each running slice sized by
  `max(guarantee, forecast demand)`, each capped at its maximum share. A slice is admitted only if
  **both** pass.

This places PRISM in the Sciancalepore et al. family, with one deliberate difference: those
systems use the forecast to admit **more** (higher utilisation), while PRISM uses it only to
admit **less**. R6b can refuse a slice the contracts alone would allow, when the forecast says the
next 300 ms will not leave room, but it can never accept a slice R6 refuses. The test
`test_predictive_admission_rejects_what_static_admission_would_accept` shows the rule changes
outcomes: eMBB-2 is accepted by R6 and refused by R6b during a forecast surge.

**What happened in the simulator.** In every ns-3 run so far (v1 and v1.1, both scenarios, every
seed), the only refusal was URLLC-2, and R6 alone refused it. R6b never changed a decision: the
two checks agreed on every request. The scenarios never put a request on a forecast surge, so
R6b is verified by the unit tests above but its benefit is not shown on ns-3. A scenario where a
tenant asks for a slice during a surge would be needed to measure it.

**Why not RL or overbooking (for now).**

1. *Contracts are hard constraints here.* PRISM's checklist requires zero rule violations, and
   the audit found 0 in 14,400 control periods in v1 (and 0 in every v1.1 run). A learned or overbooking policy trades
   violations for revenue by design, and would need a safety layer, which means R6 again.
2. *There is no revenue model.* RL and yield management optimise money. The worklet asks for SLA
   compliance and efficiency, which R6/R6b serve directly.
3. *Training cost.* RL needs thousands of episodes. One 120 s ns-3 episode takes about 3.5–5 hours
   on this hardware, so an RL policy could only be trained on the Python test bench, not on ns-3.
4. *Explainability.* Every admission decision is logged with both PRB totals and the binding
   rule (`static_ok`, `predictive_ok`, `committed_guaranteed_prb`, `projected_forecast_prb`).

**Where ML does enter admission.** R6b's input is the trained per-slice forecaster (GRU, LSTM,
Transformer and classical candidates, selected per slice type on held-out data). So the
admission decision is ML-informed, and the rule around it stays verifiable.

## 4. Natural next steps

- **Safe RL admission.** Train an RL admission agent on the Python test bench (`ran_slice_sim.py`)
  with R6 as a shield: the agent may refuse, but may only accept what R6 allows. Then measure it
  on ns-3 against R6b.
- **Controlled overbooking.** Admit above the guarantees only when the forecast's high quantile
  still fits, and report the SLA cost explicitly. This is the Salvat et al. idea with PRISM's
  audit kept in place.
- **NSACF-style UE caps** for mMTC, which PRISM currently aggregates onto representative UEs.

## References

1. 3GPP TS 28.531, *Management and orchestration; Provisioning*.
2. 3GPP TS 23.501, *System architecture for the 5G System*, §5.15.11 Network Slice Admission Control.
3. V. Sciancalepore, K. Samdanis, X. Costa-Pérez, D. Bega, M. Gramaglia, A. Banchs, "Mobile traffic forecasting for maximizing 5G network slicing resource utilization," IEEE INFOCOM 2017. doi:10.1109/INFOCOM.2017.8057230
4. D. Bega, M. Gramaglia, A. Banchs, V. Sciancalepore, K. Samdanis, X. Costa-Pérez, "Optimising 5G infrastructure markets: the business of network slicing," IEEE INFOCOM 2017.
5. D. Bega et al., "A machine learning approach to 5G infrastructure market optimization," IEEE Transactions on Mobile Computing 19(3), 2020. doi:10.1109/TMC.2019.2896950
6. D. Bega, M. Gramaglia, M. Fiore, A. Banchs, X. Costa-Pérez, "DeepCog: cognitive network management in sliced 5G networks with deep learning," IEEE INFOCOM 2019. doi:10.1109/INFOCOM.2019.8737488
7. J. X. Salvat, L. Zanzi, A. Garcia-Saavedra, V. Sciancalepore, X. Costa-Pérez, "Overbooking network slices through yield-driven end-to-end orchestration," ACM CoNEXT 2018. doi:10.1145/3281411.3281435
8. M. R. Raza, C. Natalino, P. Öhlen, L. Wosinska, P. Monti, "A slice admission policy based on reinforcement learning for a 5G flexible RAN," ECOC 2018; extended as "Reinforcement learning for slicing in a 5G flexible RAN," J. Lightwave Technol. 37(20), 2019.
9. M. O. Ojijo, O. E. Falowo, "A survey on slice admission control strategies and optimization schemes in 5G network," IEEE Access 8, 14977–14990, 2020. doi:10.1109/ACCESS.2020.2967626
