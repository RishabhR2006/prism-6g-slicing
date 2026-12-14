# PRISM against the 5G and 6G standards

This note maps PRISM to the standards it claims to follow, and explains how to reproduce the
measurements. The measured values live in `IMT_COMPLIANCE.md`, which `orchestrator/imt_report.py`
generates from the KPI campaign. Treat that file as the record, and this note as the explanation.

## Where the standards stand (December 2026)

| Generation | Requirements | Specifications | What PRISM uses |
|---|---|---|---|
| 5G | ITU-R M.2410 (IMT-2020 minimum requirements), M.2412 (evaluation method) | 3GPP Rel-15 to Rel-19 (TS 38.xxx radio, TS 23.501 QoS and slicing, TS 28.531/28.541/28.532 slice management) | M.2410 values as pass/fail; NR numerologies, bands and MCS tables; TS 28.531 provisioning |
| 6G | ITU-R M.2160 (IMT-2030 framework, capability ranges). The 20 minimum requirements (ITU-R M.2576) were drafted in Feb 2026 and are due for approval in Dec 2026; their values are not public | 3GPP Rel-20 is a **study** (TR 38.914 radio, TR 22.870 use cases). Normative 6G specifications start in Rel-21 (Stage 3 planned for Dec 2028 to Mar 2029) | M.2160 ranges as targets; Rel-20 study assumptions for the 6G radio profile |

No 6G specification exists yet that PRISM could conform to. "Follows 6G" in this project means
two things. PRISM is measured against the published IMT-2030 capability ranges. And it runs a
radio profile that matches the Rel-20 study assumptions: a carrier around 7 GHz, up to 400 MHz per
downlink channel, and CP-OFDM. The 6G numerology is still open in 3GPP; the profile uses 120 kHz
subcarrier spacing and says so.

## Radio profiles (`--radioProfile`)

| Profile | Carrier | Numerology | MCS table | Layout | Basis |
|---|---|---|---|---|---|
| `v1` | n78 3.5 GHz, 100 MHz | 2 (60 kHz, 0.25 ms) | 64-QAM | as v1 / v2 | the original campaign carrier |
| `5g-fr1` | n78 3.5 GHz, 100 MHz | 2 | 256-QAM (TS 38.214 table 2) | 3 cells, ISD 200 m | 5G FR1 |
| `5g-fr2` | n257 28 GHz, 400 MHz | 3 (120 kHz, 0.125 ms) | 256-QAM | 3 cells, ISD 200 m, 40 dBm, gNB NF 7 dB, 16-element UE | 5G FR2, M.2412 dense-urban micro layer |
| `6g-fr3` | 7 GHz, 400 MHz | 3 (assumed) | 256-QAM | 3 cells, ISD 200 m, 47 dBm | 3GPP Rel-20 6G study |

Limits of the simulator (ns-3 mmWave / ns-O-RAN):

- **One spatial layer.** The module has no MIMO, so measured peak rates are single-layer rates.
  ITU evaluates peak data rate analytically (TS 38.306 formula), and the report includes that
  calculation with 4 and 8 layers.
- **Numerologies 2 and 3 only.** 15 and 30 kHz FR1 carriers cannot be simulated.
- **Ideal RRC.** There is no random access, so control-plane latency and per-device access for
  connection density are not simulated.
- **3 cells instead of 57 sectors.** The KPI layout is 3 cells, not the 19 sites × 3 sectors with
  wrap-around that M.2412 uses. Inter-cell interference is lower, so the spectral efficiencies are
  optimistic.
- **Grant-based uplink only.** Every uplink packet waits for a scheduling request and grant. 5G
  URLLC removes that wait with configured grants (TS 38.214 6.1.2.3), which the module does not
  model, so uplink URLLC latency is pessimistic.
- **Handovers.** ns-3's `Threshold` mode hands a UE over as soon as another cell is 3 dB better.
  `FixedTtt` adds a 110 ms time-to-trigger. Real networks use a time-to-trigger of 40–640 ms.

## KPI workloads (`--traffic`)

| Workload | What it measures | Traffic per cell |
|---|---|---|
| `kpi-latency` | user-plane latency (DL, UL), URLLC reliability, mobility interruption (`--ueSpeedKmh`) | 40 URLLC controllers (32 B / 2 ms DL), 32 B / 1 ms UL per URLLC UE, one eMBB probe 32 B / 1 ms in each direction; otherwise unloaded |
| `kpi-load` | 5th-percentile user data rate and spectral efficiency, average spectral efficiency, area traffic capacity, connection density, URLLC reliability under load | 10 full-buffer eMBB UEs (`--direction dl` or `ul`), the URLLC traffic above, mMTC reports at `--mmtcDensityPerKm2` (default 10^8 /km², the top of the 6G range) |
| `kpi-peak` | peak data rate and peak spectral efficiency (single layer) | one full-buffer UE 20 m from the gNB |

Each run writes `kpi.json` with, per UE and direction: packets sent and delivered in the KPI
window, received bits, the delay histogram in 10 µs bins, reception gaps longer than 2 ms, and
the NR handovers.

The campaign runs `kpi-latency` on 3 cells (at 0, 30 and 120 km/h) and also unloaded on one cell
(`latency-1cell`). User-plane latency is defined for one unloaded user without handovers, so the
report takes it from the single-cell runs and shows the 3-cell values beside them.

## Results (December 2026)

From `IMT_COMPLIANCE.md` (48 + 6 runs, 2 seeds per test) and `MOBILITY.md` (36 runs).

| Requirement (M.2410) | 5g-fr1 | 5g-fr2 | 6g-fr3 | Why it fails |
|---|---|---|---|---|
| eMBB user-plane latency ≤ 4 ms, DL / UL | 0.97 / 2.0 ms **PASS** | 2.95 / 3.98 ms **PASS** | 0.66 / 1.44 ms **PASS** | |
| URLLC user-plane latency ≤ 1 ms, DL | 0.77 ms **PASS** | 2.18 ms FAIL | 0.45 ms **PASS** (inside the 6G range) | FR2: blockage at 28 GHz |
| URLLC user-plane latency ≤ 1 ms, UL | 1.39 ms FAIL | 3.42 ms FAIL | 1.41 ms FAIL | grant-based uplink only |
| Reliability 1−10⁻⁵ within 1 ms | 98.1 % DL FAIL | FAIL | 99.3 % DL FAIL | single link, no repetition or multi-connectivity |
| Connection density ≥ 10⁶ /km² | 10⁸ **PASS** | 10⁸ **PASS** | 10⁸ **PASS** | traffic volume only, no random access |
| Bandwidth ≥ 100 MHz | **PASS** | **PASS** | **PASS** | |
| Peak rate, peak / average / 5th-percentile spectral efficiency, user rate, area capacity | FAIL | FAIL | FAIL | one spatial layer, 3 cells |
| Mobility interruption 0 ms; speed 500 km/h | FAIL | FAIL | FAIL | ns-3 hard handover; speed tested up to 120 km/h |

- Peak data rate by the TS 38.306 formula: 2.3 Gbit/s (FR1, 4 layers) and 17.2 Gbit/s (FR2/FR3, 8
  layers) per carrier; 20 Gbit/s needs carrier aggregation, as in real 5G devices.
- On 3 cells the unloaded URLLC latency is much worse than on one cell at 3.5 and 7 GHz (FR1
  7.6 ms vs 0.77 ms). UEs change serving cell about twice per second even when static, but delays
  and losses also hit UEs that never hand over, so the cause lies in the multi-cell radio set-up.
  The probes are the only traffic, so slicing plays no part.
- Under full eMBB load on 3 cells, almost no URLLC packet arrives within 1 ms at 28 GHz and 7 GHz,
  with the slicing policy and without it. The cause has not been established.
- Mobility (`MOBILITY.md`): with `Threshold` handovers, eMBB-1 UEs moving at 120 km/h hand over
  1.7–4.3 times per second more than the same UEs when static (6 of 6 pairs), and 99.5 % or more
  of their packets arrive. But static UEs also hand over 1.4–3 times per second, and 55–70 % of
  handovers return within 1 s. A 110 ms time-to-trigger cuts handovers 3–6× (static UEs
  0.1–1.2 per second), but ping-pong stays at 33–66 % and URLLC delivery drops (88.5–99.96 % vs
  94.2–100 %). Mobility is exercised; realistic handover behaviour is not reached in this simulator.
- 6G (M.2160 ranges): only URLLC downlink latency at 3.5 and 7 GHz (0.77 and 0.45 ms) and connection density
  (10⁸ /km²) fall inside the ranges. The 6G values need a 6G radio (wider carriers, more layers,
  new waveforms) that ns-3 does not have.

## TS 28.531 network slice provisioning (`orchestrator/ts28531.py`)

The bridge wraps the allocation engine in `ProvisioningMnS`, so every orchestrated run goes through
it. `orchestrator.json` → `ts28531` records the operations, the notifications and the managed
objects at the end of the run.

| TS 28.531 procedure | PRISM | Effect |
|---|---|---|
| Feasibility check | `check_feasibility` | Runs the admission rules (R6, and R6b when predictive) with no side effects. Returns FEASIBLE or INFEASIBLE, the reason, and the largest guarantee that would still fit |
| Feasibility check and reservation | `reserve(hold_s)` | Holds the slice's guarantee (state RESERVED); admission counts it until allocation or expiry |
| allocateNsi | `allocate_nsi` | Admission control, then a NetworkSlice and NetworkSliceSubnet are created (LOCKED / DISABLED). A reserved slice uses its own reservation |
| modifyNsi (tenant) | `modify_nsi(**ServiceProfile changes)` | Re-runs admission without the slice's old guarantee, then updates the service and slice profiles |
| modifyNsi (automatic) | engine, every 100 ms | Quota changes, logged as modifyNsi records with their trigger |
| activateNsi / deactivateNsi | `activate_nsi` / `deactivate_nsi` | administrativeState UNLOCKED / LOCKED, operationalState ENABLED / DISABLED; resources released on deactivation |
| deallocateNsi | `deallocate_nsi` | The managed objects are deleted |
| Closed loop (`--autonomy`, `autonomy.py`) | `deactivate_nsi` / `deallocate_nsi` with trigger "autonomous: …" | The orchestrator itself deactivates a slice idle for 3 s and deallocates it 2 s later; anomaly alarms raise the slice margin and switch on admission guard R6c |

- Information model (TS 28.541): a NetworkSlice holds the `serviceProfileList` and the
  `networkSliceSubnetRef`; a NetworkSliceSubnet holds the RAN `sliceProfileList` and the 5QI.
  The S-NSSAI uses the TS 23.501 SST values (1 eMBB, 2 URLLC, 3 mIoT) plus an assigned SD, and the
  PLMN is the 001-01 test network.
- Notifications (TS 28.532): notifyMOICreation, notifyMOIAttributeValueChanges and
  notifyMOIDeletion.
- Scope: PRISM manages one RAN network slice subnet per network slice. The transport and core
  subnets of an end-to-end slice are outside the simulator. The attribute names follow
  TS 28.541; only the attributes PRISM uses are filled in.
- Tests: `test_ts28531.py` (12 tests, single-cell and 3-cell engines). `test_ns3_bridge.py` and
  `test_multicell_bridge.py` check the managed objects after the full 120 s lifecycle.
- 6G management: 3GPP SA5's 6G work (for example intent-driven management) is still at the study
  stage. PRISM follows the 5G management specifications, which carry over to 6G network slicing.

## Reproducing

Inside WSL, with the ns-3 tree that `friend/setup.sh` built:

```
export NS3_ROOT=~/prism_v2/ns-3-mmwave-oran
bash ns3/install.sh $NS3_ROOT
cd orchestrator
python3 kpi_campaign.py --out ~/prism_kpi/campaign --workers 4
python3 imt_report.py ~/prism_kpi/campaign --out ../IMT_COMPLIANCE
# handovers with a time-to-trigger (optional), then the mobility comparison
python3 kpi_campaign.py --out ~/prism_kpi/campaign_ttt --workers 8 --tests latency-ttt latency-mob30-ttt latency-mob120-ttt
python3 mobility_report.py ~/prism_kpi/campaign ~/prism_kpi/campaign_ttt --out ../MOBILITY
```

The December 2026 results were produced in three folders (`campaign`, `campaign_diag` for the
single-cell latency runs, `campaign_ttt`). `imt_report.py` accepts several folders, and a single
campaign folder now holds all default tests.

Runs that have finished are skipped, so the campaign command can be repeated after an
interruption. With all options at their defaults (`--radioProfile=v1 --traffic=scenario`), the
scenario produces the same output files as before.
