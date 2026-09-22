# AI-Driven O-RAN Network Slice Management

> **Samsung Research × Amrita University Bangalore Collaboration — 2025–2026**
> **Students:** Rishabh R · Nakul DM · Ishaan Balakrishna Duddi · Yashwanth G | **Standards:** 3GPP TS 28.531 · IETF RFC 9543 · O-RAN Alliance

---

## 🏆 Key Results

| Metric | Result | Target | Status |
|--------|--------|--------|--------|
| LSTM MAPE | **20.9%** | < 20% | ⚠️ Just above target |
| RMSE Latency | **85.4 ms** | < 300ms | ✅ Met |
| AE F1 Score | **0.863** | > 0.85 | ✅ Met |
| Cascade F1 | **0.805** | — | — |
| Cascade FPR | **13.5%** | < 20% | ✅ Met |
| Avg E2E Latency | **2.66 ms** | < 500ms | ✅ **188× faster** |
| Max E2E Latency | **28.42 ms** | < 500ms | ✅ 17× faster |
| Avg Detection | **1.757 ms** | < 100ms | ✅ 57× faster |
| LSTM vs Transformer | **Close** (Transformer better MAPE, LSTM better RMSE) | — | ✅ Ablation done |
| Orchestrator rule audit | **0 violations** in 14,412 checks (test bench) + 14,400 control periods (ns-3, 3 seeds) | 0 | ✅ Met |
| Orchestrator SLA compliance | **~100%** on all 4 slices (test bench) | — | ✅ Test bench |
| ns-3 closed loop: URLLC within 1 ms | **99.91%** (in contract) / **99.83%** (stress), mean of 3 seeds | 99.999% | ⚠️ Simulator floor ≈1 ms |
| ns-3 closed loop: URLLC within 10 ms (5QI 82) | **99.96%** / **99.98%** (rare radio outages on one URLLC phone) | 99.999% | ⚠️ Near |
| ns-3: SLA violations, all slices | **0.93%** (in contract) / **1.47%** (stress); shared 25.8 / 27.2 %, static 6.8 / 13.4 %, priority 9.9 / 11.5 % | — | ✅ Far below every baseline |
| ns-3: forecasting vs no forecasting | in contract 0.93% vs 1.14% (better); stress 1.47% vs 1.18% (worse) | — | ⚠️ Mixed |
| Validation checklist | **19 / 20 PASS** (fails: forecasting does not beat no-forecast under stress) | — | ⚠️ [reports/VALIDATION_CHECKLIST.md](reports/VALIDATION_CHECKLIST.md) |

> **Important notes:**
> - LSTM numbers were corrected in September 2026. The earlier 9.06% MAPE / 60.6 ms came from the wrong target columns (see [reports/PREDICTOR_RESULTS.md](reports/PREDICTOR_RESULTS.md)).
> - The orchestrator now also runs in closed loop with ns-3 (5G NR n78, slice-aware MAC): [reports/NS3_REFERENCE_RESULTS.md](reports/NS3_REFERENCE_RESULTS.md).
> - 6G targets (IMT-2030 ranges) are defined per slice and drive provisioning, but a 5G NR simulator cannot reach 6G latency: URLLC never meets 0.5 ms because ns-3's own processing chain has a ≈0.75–1 ms floor.

---

## 📋 Table of Contents

- [Project Overview](#-project-overview)
- [Architecture](#-architecture)
- [Standards](#-standards)
- [Components](#-components)
  - [Component 1: Digital Twin](#component-1-digital-twin-ns-o-ran)
  - [Component 2: LSTM Predictor](#component-2-lstm-traffic-predictor)
  - [Component 3: Anomaly Detection](#component-3-anomaly-detection-system)
  - [Ablation Study: LSTM vs Transformer](#ablation-study-lstm-vs-transformer)
  - [Bottleneck Analysis](#bottleneck-analysis)
  - [Component 4: Slice Orchestrator](#component-4-slice-orchestrator-and-dynamic-allocation)
- [Results](#-results)
- [File Structure](#-file-structure)
- [How to Run](#-how-to-run)
- [Dataset](#-dataset)
- [Tech Stack](#-tech-stack)

---

## 🌐 Project Overview

5G networks divide a single physical infrastructure into multiple logically isolated virtual networks called **network slices**. Three slice types are defined:

| Slice | Use Case | Latency Target | Throughput |
|-------|----------|---------------|------------|
| **eMBB** | Video streaming, smartphones | 100ms | 50 Mbps |
| **URLLC** | Industrial robots, autonomous vehicles | **1ms** | 1 Mbps |
| **mIoT** | IoT sensors, smart city | 500ms | 0.1 Mbps |

**Without AI management**, slices compete for the same radio resources — a burst of eMBB traffic can starve URLLC of PRBs, causing latency to spike from 1ms to 1329ms (**1329× violation**).

**Our AI system** detects anomalies in **2.66ms** and predicts traffic demand with **MAPE=20.9%** — enabling proactive SLA management.

### Measured Violations Without AI

```
eMBB:  actual=1205ms vs target=100ms  → 12× violated
URLLC: actual=1329ms vs target=1ms    → 1329× violated
mIoT:  actual=1631ms vs target=500ms  → 3× violated
```

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    CLOSED-LOOP AI PIPELINE                  │
│                                                             │
│  ns-O-RAN Digital Twin                                      │
│  (3 gNBs + 51 UEs)                                         │
│        │                                                    │
│        │ KPI stream every 20ms (E2 interface)              │
│        │ 7 KPI files · 130 features extracted              │
│        ▼                                                    │
│  Feature Engineering (130 features)                         │
│        │                                                    │
│        ├──────────────────────────────────────────┐        │
│        ▼                                          ▼        │
│  [Anomaly Detection]                    (Normal flow)      │
│  ISO Forest (1.5ms)                    LSTM prediction     │
│      └─► AE confirmation (5ms)         5-30 min ahead     │
│          │                                    │            │
│          └──────────── Action ────────────────┘            │
│                  Alert / PRB reallocation                   │
│          Total E2E: 2.66ms avg (target: <500ms)            │
└─────────────────────────────────────────────────────────────┘
```

### Network Topology

```
    📡 gNB-1 (mmWave 850MHz)     📡 gNB-2 (mmWave 850MHz)
         17 UEs                       17 UEs
              \      ★ LTE eNB       /
               \     (anchor)       /
                \                  /
                 \   📡 gNB-3     /
                  \   17 UEs     /
                   \            /
               [AMF + UPF (auto-provisioned)]

Per gNB slice assignment (RNTI-based):
  RNTIs 1-7:   eMBB  (7 UEs/gNB)  → 21 total
  RNTIs 8-12:  URLLC (5 UEs/gNB)  → 15 total
  RNTIs 13-17: mIoT  (5 UEs/gNB)  → 15 total
```

---

## 📜 Standards

### 3GPP TS 28.531 — Network Slice Provisioning

Defines the complete lifecycle management of network slices:

| Layer | Function |
|-------|----------|
| **CSMF** | Customer-facing · translates SLA requirements to NSI requests |
| **NSMF** | End-to-end NSI management · allocateNsi · activateNsi |
| **NSSMF × 3** | Per-domain (RAN/Transport/Core) · calls NFVO via SOL005 |

**4 Lifecycle Phases:** Preparation → Commissioning → Operation → Decommissioning

### IETF RFC 9543 — Transport Network Slice Framework

Maps 3GPP slice parameters to transport-level SLO/SLE attributes:

| 3GPP Parameter | IETF RFC 9543 Mapping |
|----------------|----------------------|
| `dLThptPerSlice` | `bandwidth.guaranteed` |
| `latency` | `latency.one-way-delay-max` |
| `reliability` | `packet-loss-max + availability` |
| `resourceSharingLevel` | `isolation (hard/soft)` |

---

## 🔧 Components

### Component 1: Digital Twin (ns-O-RAN)

**Setup:** ns-3-mmwave-oran + Docker O-RAN stack (e2term, e2mgr, e2rtmansim, Redis)

**Critical Bug Fixed:**
> `--rlcAmEnabled=true` caused simulation crashes every 5–33 seconds due to RLC AM buffer overflow during UE handovers. Fixed by setting `--rlcAmEnabled=false` permanently.

**Data Collected:**

| Seed | Sim Time | E2 Lines | Feature Rows | Status |
|------|----------|----------|--------------|--------|
| seed_42  | 299.96s | 116,114 | 2,999 | ✅ Used |
| seed_999 | 299.92s | 118,437 | 2,999 | ✅ Used |
| seed_123 | 123.62s | 132,787 | 1,236 | ✅ Used |
| seed_777 | 111.50s | 43,309  | 965   | ✅ Used |
| seed_101 | 8.70s   | 3,366   | —     | ❌ Too short |
| seed_202 | 0s      | 1       | —     | ❌ Failed |
| **Combined** | **835s** | **410K+** | **4,379 clean** | ✅ |

**130 Features extracted from 7 KPI files:**

| Feature Group | Count | Source File |
|---------------|-------|-------------|
| Throughput (mean/total/std/max/p95) | 5 | DlE2PdcpStats.txt |
| Latency (mean/max/std/p95) | 4 | DlE2PdcpStats.txt |
| Packet Loss | 3 | DlE2PdcpStats.txt |
| PRB Allocation | 6 | EnbSchedAllocTraces.txt |
| PHY/SINR/CQI | 5 | RxPacketTrace.txt + MmWaveSinrTime.txt |
| RSRP/RSRQ | 3 | LteDlRsrpSinrStats.txt |
| Buffer Occupancy | 4 | RlcAmBufferSize.txt |
| Per-Slice KPIs (eMBB/URLLC/mIoT) | 12 | DlE2PdcpStats.txt |
| Sliding Windows (60s + 300s) | 40 | Computed |
| Inter-Slice Correlations | 8 | Computed |
| Rate-of-Change Derivatives | 14 | Computed |
| SLA Labels | 7 | Computed |
| **TOTAL** | **130** | **7 KPI source files** |

**Data Cleaning Pipeline:**
1. Skip first 15 seconds (network warmup — 55% loss, 3000ms latency)
2. Cap latency at 99th percentile per seed
3. Remove rows where loss_rate ≥ 0.95
4. Remove spike rows where throughput > mean + 2σ

---

### Component 2: LSTM Traffic Predictor

**Architecture:**
```
Input: [batch=16, seq_len=5, features=21]
    ↓
LSTM Layer 1 (hidden=32, dropout=0.1)
    ↓
LSTM Layer 2 (hidden=32)
    ↓
LayerNorm(32)
    ↓
Linear(32→16) + ReLU + Dropout(0.1)
    ↓
Linear(16→3)
    ↓
Output: [dl_tput_mean_mbps, delay_mean_ms, loss_rate_mean]
        (predicts 3 timesteps = 300ms ahead)

Parameters: 16,131
Optimizer:  Adam (lr=5e-4, weight_decay=1e-4)
Scheduler:  ReduceLROnPlateau (patience=15, factor=0.5)
Loss:       MSE · Early stopping patience=40
```

**Training Journey:**

| Iteration | Rows | MAPE | RMSE (Tput) | Key Change |
|-----------|------|------|-------------|------------|
| Seed 500 only | 334 | 277% | 36.77 Mbps | Baseline |
| 2 seeds combined | 1,800 | 198% | 27.79 Mbps | More data |
| Warmup removed | 7,362 | 12.77% | 2.56 Mbps | **KEY: skip first 15s** |
| Outliers filtered | 4,379 | 10.26% | 2.28 Mbps | Remove lat>500ms |
| Spike rows removed | **4,265** | 9.06%† | 1.68 Mbps | Earlier result (wrong target columns) |
| Column fix + gap-free windows | **4,265** | **20.9%** | **1.71 Mbps** | **CURRENT** |

† The 9.06% came from a bug: the "delay" output was really a throughput column. Fixed in September 2026.

**Results (corrected):**

| Metric | Result | Target | Status |
|--------|--------|--------|--------|
| MAPE | 20.9% | < 20% | ⚠️ Just above target |
| RMSE Throughput | 1.71 Mbps | < 0.30* | ⚠️ High variance |
| RMSE Latency | 85.4 ms | < 300ms | ✅ Met (11% better than "no change" baseline) |
| RMSE Loss Rate | 0.048 | < 5.0 | ✅ Met |

> *RMSE 0.30 Mbps target assumes single-slice, low-variance data. Our mixed-slice (eMBB+URLLC+mIoT) data has inherently high variance.
>
> **Known limitation:** the spike-warning check fails. The cleaned data has no delay above 500 ms and very few crossings of the 100 ms eMBB limit, so early warning cannot be demonstrated on this dataset. See [reports/PREDICTOR_RESULTS.md](reports/PREDICTOR_RESULTS.md) §4.

---

### Component 3: Anomaly Detection System

**Two-Stage Cascade Architecture:**
```
KPI Sample (every 100ms)
      ↓
STAGE 1: Isolation Forest (~1.5ms)
  Normal (score > 0)   → pass through
  Suspicious (score < 0) → Stage 2
      ↓
STAGE 2: Autoencoder (~5ms extra)
  Error < 0.0977 → false alarm, ignore
  Error > 0.0977 → ANOMALY CONFIRMED
      ↓
SEVERITY:
  confidence > 2.0 → HIGH   → Emergency
  confidence > 1.5 → MEDIUM → LSTM trigger
  confidence > 1.0 → LOW    → LSTM trigger
      ↓
ALERT THROTTLING: 3 consecutive → 2s backoff
```

**Isolation Forest:** 200 trees · contamination=0.3 · unsupervised

**Autoencoder:** 21→32→16→8→16→32→21 · trained on normal traffic only · threshold=0.0977 · 150 epochs · final loss=0.069

**Results:**

| Detector | F1 | Recall | FPR | TP | FP | TN | FN |
|----------|-----|--------|-----|----|----|----|----|
| Isolation Forest | 0.818 | 76.9% | 30.0% | 2,395 | 346 | 806 | 718 |
| Autoencoder | 0.863 | 82.9% | 25.0% | 2,580 | 288 | 864 | 533 |
| **Cascade (Final)** | **0.805** | 70.7% | **13.5%** | 2,201 | **155** | 997 | 912 |

> Retrained in September 2026 on the current `features.parquet`. The previous models were trained on a different data version and flagged 100% of samples on this data.

**E2E Pipeline:**

| Metric | Result | Target | Status |
|--------|--------|--------|--------|
| Avg E2E Latency | 2.66ms | < 500ms | ✅ **188× faster** |
| Max E2E Latency | 28.42ms | < 500ms | ✅ 17× faster |
| Avg Detection | 1.757ms | < 100ms | ✅ 57× faster |
| Total samples | 577 | — | — |
| Anomalies detected | 437 (75.7%) | Automatic | ✅ |

---

### Ablation Study: LSTM vs Transformer

| Metric | LSTM | Transformer | Winner |
|--------|------|-------------|--------|
Numbers from `ablation_results.json`:

| Metric | LSTM | Transformer | Winner |
|--------|------|-------------|--------|
| MAPE (%) | 22.88% | **22.62%** | Transformer |
| RMSE Throughput (Mbps) | **2.25** | 2.27 | LSTM |
| RMSE Latency (ms) | **93.8** | 96.6 | LSTM |
| Parameters | **16,131** | 103,683 | LSTM |
| Training Time (s) | **31.9** | 71.4 | LSTM |

**Transformer Architecture:** Linear(21→32) → Positional Encoding → TransformerEncoder × 2 (N_HEADS=4, D_MODEL=32) → LayerNorm → Linear(32→3)

> **Key Finding:** The two models are close in accuracy. The Transformer is slightly better on MAPE, while the LSTM is slightly better on RMSE and is much smaller and faster to train. With a 5-step window (500 ms history), the Transformer's extra capacity gives no clear advantage.

---

### Bottleneck Analysis

**Single gNB Capacity:**

| UE Count | Config | Latency | Loss | Status |
|----------|--------|---------|------|--------|
| 17 UEs | 3 gNBs (seed_42) | 477ms | 31.6% | ⚠️ Manageable |
| 17 UEs | 3 gNBs (seed_999) | 466ms | 31.5% | ⚠️ Manageable |
| 51 UEs | Fewer gNBs (seed_123) | 4,084ms | 48.3% | ❌ Overloaded |

> **Bottleneck confirmed at ~20–25 UEs per gNB.** Latency increases 8.6× (477ms → 4084ms) when overloaded.

**Inter-Slice Interference (Without AI):**

| Slice | Avg Latency | SLA Target | Violation |
|-------|-------------|------------|-----------|
| eMBB  | 1205ms | 100ms | 12× |
| URLLC | 1329ms | 1ms   | **1329×** |
| mIoT  | 1631ms | 500ms | 3× |

---

### Component 4: Slice Orchestrator and Dynamic Allocation

Full details: [reports/ORCHESTRATOR_REPORT.md](reports/ORCHESTRATOR_REPORT.md)

Which model actually drives the orchestrator (and why it is not the LSTM/Transformer named in the project deck): [reports/PREDICTOR_MODEL_CHOICE.md](reports/PREDICTOR_MODEL_CHOICE.md).

Validation against the project checklist: [reports/VALIDATION_CHECKLIST.md](reports/VALIDATION_CHECKLIST.md) (generated from simulation outputs by `orchestrator/validate_checklist.py`).

**Per-slice requirements and priorities** (`orchestrator/slice_profiles.py`): each slice has a TS 28.541 ServiceProfile (the 5G contract used for SLA compliance), a TS 23.501 5QI, 6G-oriented design targets (IMT-2030 ranges; the orchestrator provisions for these) and its own KPI priority order.

| Slice | Contract latency / reliability / rate / jitter | Design (6G) target | 5QI (priority) | KPI priority order |
|---|---|---|---|---|
| URLLC-1 | 1 ms / 99.999% / 20 Mbps / 0.5 ms | 0.5 ms, 1 − 10⁻⁷, jitter 0.1 ms | 82 (19) | latency > reliability > throughput |
| eMBB-1 | 10 ms / 1 − 10⁻⁶ / 60 Mbps / 5 ms | 5 ms, 100 Mbps per user, jitter 2 ms | 80 (68) | throughput > latency > reliability |
| MIoT-1 (mMTC) | 300 ms / 1 − 10⁻⁶ / 3 Mbps / 100 ms | 100 ms, 10⁶ devices/km², ≤1% device duty cycle | 9 (90) | connections > reliability > latency = throughput |
| eMBB-2 | 100 ms / 1 − 10⁻³ / 40 Mbps / 30 ms | 20 ms, 50 Mbps per user, jitter 10 ms | 7 (70) | throughput > latency > reliability |

The KPI weights, design targets, safety margins, maximum shares and the 85% admission limit are project choices; 3GPP has not standardized 6G KPIs yet.

**Trained demand predictors per slice type** (`orchestrator/train_forecasters.py`): GRU (mean and quantile), Holt, EWMA and persistence are trained/evaluated on held-out traffic and the best is selected with the slice type's own metric — URLLC: persistence (periodic control traffic; both GRUs were worse), eMBB: GRU-mean (RMSE 6.4 Mbps vs 8.7–10.9 for the simple methods), mMTC: GRU-quantile τ=0.9 (under-provisioning 10% vs 73–82%). Inference is pure Python inside the orchestrator.

**Lifecycle** (`orchestrator/orchestrator.py`, TS 28.531): `allocateNsi` (admission control: R6 static + R6b predictive) → `activateNsi` → `modifyNsi` every 100 ms → `deactivateNsi` → `deallocateNsi`. Every decision is logged with timestamp, slice, action and trigger reason.

**Allocation rules, checked automatically every 100 ms:**
- R1: Never allocate more than the carrier (273 PRB)
- R2a: Access floor for connection-priority (mMTC) slices before other guarantees
- R2: Guaranteed throughput first, in 5QI priority order
- R3: Delay-critical (URLLC) slices next
- R4: Spare capacity to the highest-priority unmet need
- R5: No slice above its maximum share
- R6: Admit a new slice only if all guarantees fit within 85% of the carrier
- R7: Quotas rise immediately, fall gradually (max −25% per 100 ms)

**Results (120 s multi-tenant scenario, 3 seeds, 5G NR n78 100 MHz test bench):**

| Approach | URLLC-1 | eMBB-1 | MIoT-1 | eMBB-2 |
|---|---|---|---|---|
| No slicing | 0% | 100% | 97% | 66% |
| Fixed split | 99% | 98% | 100% | 99% |
| Priority only | 100% | 100% | 73% | 63% |
| **Orchestrator** | **100%** | **99.9%** | **100%** | **100%** |

URLLC-1 packets within 1 ms: 100% with the orchestrator (fixed split: 99.30–99.66%, which fails the 99.999% target). Rule audit: 0 violations in 14,412 checks.

> The table above is the slot-level test bench (no propagation, mobility or HARQ). The same orchestrator also runs in closed loop with ns-3 (5G NR n78, 100 MHz, slice-aware MAC): see [reports/VALIDATION_CHECKLIST.md](reports/VALIDATION_CHECKLIST.md) and `SIMULATION_GUIDE.md`. The old 850 MHz / 20 MHz ns-3 scenario is kept in `legacy/`.

---

## 📊 Results

### Training Plots

![LSTM Results](lstm_results.png)
*LSTM Training Curves · Throughput Prediction · Latency Prediction*

![Anomaly Results](anomaly_results.png)
*AE Training Loss · Reconstruction Errors · ISO Forest Scores*

![LSTM vs Transformer](lstm_vs_transformer.png)
*Ablation Study: LSTM vs Transformer*

![Orchestrator compliance](orchestrator/results/compliance.png)
*Orchestrator vs no slicing / fixed split / priority-only: % of 100 ms windows meeting each slice's SLOs*

![Bottleneck](bottleneck_from_existing_data.png)
*gNB Capacity Analysis · Inter-Slice Interference*

---

## 📁 File Structure

```
oran-slice-management/
│
├── 📡 5G NR SLICING SIMULATION (ns-3, current)
│   ├── ns3/prism-slice/prism-slice-5g.cc          # n78 3.5 GHz 100 MHz scenario, slices, lifecycle, closed loop
│   ├── ns3/prism-slice/slice-aware-mac-scheduler.* # slice-aware MAC (floor, guarantees, URLLC first, quotas, lending)
│   ├── ns3/prism-slice/slice-registry.*           # per-slice KPIs: delay, jitter, loss, design/contract targets
│   ├── ns3/prism-slice/slice-traffic.*            # URLLC periodic, eMBB video, MIoT Poisson traffic
│   ├── ns3/install.sh                             # copy into ns-3 scratch + build (+ channel-model speed patch)
│   └── ns3/patches/apply_static_gain_cache.py     # 3GPP channel gain cache for static links (identical results)
│
├── 🗄️ LEGACY (old 850 MHz / 20 MHz scenario, kept for reference only)
│   └── legacy/  scenario-slice.cc · run-scenario-slice.sh · sim_config.py · apply_config.py ·
│                slice_mapper.py · bottleneck_analysis.py · generate_dataset.py · auto_commit.sh
│
├── 📊 DATA PIPELINE
│   ├── data_loader.py             # 26-feature extraction + SLA labels
│   ├── feature_engineering.py     # Full 130-feature extraction
│   ├── features.parquet           # Final dataset (4,379 rows × 27 cols)
│   ├── features_full.parquet      # 130-feature version
│   ├── train.parquet              # 70% training split
│   ├── val.parquet                # 15% validation split
│   └── test.parquet               # 15% test split
│
├── 🧠 LSTM (Component 2)
│   ├── lstm_train.py              # Training pipeline (Tasks 2.1-2.3)
│   ├── lstm_best.pt               # Best model weights (MAPE=20.9%)
│   ├── scaler_mean.npy            # Feature scaler mean
│   ├── scaler_std.npy             # Feature scaler std
│   ├── validate_predictor.py      # Predictor validation checks
│   ├── metrics.json               # Results: MAPE=20.9%, RMSE latency=85.4ms
│   └── lstm_results.png           # Training curves + prediction plots
│
├── 🔄 TRANSFORMER (Ablation)
│   ├── transformer_v2.py          # Transformer training (Task 2.4)
│   ├── transformer_train.py       # LSTM vs Transformer comparison (Task 2.5)
│   ├── transformer_best.pt        # Transformer weights (MAPE=22.01%)
│   ├── transformer_metrics.json   # Transformer results
│   ├── ablation_results.json      # LSTM vs Transformer comparison
│   ├── lstm_vs_transformer.png    # Comparison plots (6 subplots)
│   └── transformer_results.png    # Transformer training plots
│
├── 🚨 ANOMALY DETECTION (Component 3)
│   ├── anomaly_detector.py        # ISO Forest + AE training (Task 3.1)
│   ├── anomaly_trigger.py         # Real-time trigger system (Task 3.2)
│   ├── end_to_end_test.py         # Full E2E pipeline test (Task 3.3)
│   ├── autoencoder.pt             # Trained AE weights
│   ├── isolation_forest.pkl       # Trained ISO Forest (200 trees)
│   ├── ae_threshold.npy           # AE threshold = 0.0977
│   ├── anomaly_results.json       # Cascade F1=0.805, FPR=13.5%
│   ├── e2e_results.json           # E2E=2.66ms, 577 samples
│   ├── trigger_results.json       # 437 triggers, 1.757ms avg
│   └── anomaly_results.png        # AE loss + reconstruction plots
│
├── 🔬 BOTTLENECK ANALYSIS (legacy scenario results)
│   ├── slice_analysis.json              # Per-slice KPI summary
│   ├── slice_analysis.csv               # Same in CSV
│   ├── slice_analysis.png               # Visualization
│   ├── bottleneck_existing_data.json    # Full per-seed + per-slice detail
│   └── bottleneck_from_existing_data.png # Capacity curve
│
├── 🎛️ ORCHESTRATOR (Component 4)
│   ├── orchestrator/slice_profiles.py      # 5G contract, 5QI, 6G design targets, jitter, KPI priorities
│   ├── orchestrator/orchestrator.py        # TS 28.531 lifecycle + rules R1–R7, R2a, audit, decision log
│   ├── orchestrator/slice_forecasters.py   # per-slice-type predictors (pure-Python GRU, Holt, EWMA, persistence)
│   ├── orchestrator/train_forecasters.py   # trains + selects the predictor per slice type
│   ├── orchestrator/models/slice_forecasters.json  # trained weights + selection/test metrics
│   ├── orchestrator/ran_slice_sim.py       # Slot-level 5G NR test bench
│   ├── orchestrator/run_evaluation.py      # Test-bench comparison + rule audit
│   ├── orchestrator/ns3_bridge.py          # ns-3 ⇄ orchestrator closed loop (100 ms), lifecycle modes
│   ├── orchestrator/ns3_run_all.py         # batch: policies × scenarios × seeds
│   ├── orchestrator/ns3_report.py          # tables/figures, 6G + jitter + efficiency metrics
│   ├── orchestrator/validate_checklist.py  # evidence-based PASS/FAIL checklist
│   ├── orchestrator/test_*.py              # contention, mutation and closed-loop tests
│   └── reports/                            # VALIDATION_CHECKLIST.md, ORCHESTRATOR_REPORT.md, PREDICTOR_RESULTS.md
│
├── 🔢 MULTI-SEED TRAINING
│   └── combine_and_train.py       # Combines seeds + retrains LSTM
│
└── 🌐 DEMO & DEPLOYMENT
    ├── live_server.py             # Live dashboard (localhost:8765)
    ├── SIMULATION_GUIDE.md        # How to install and run everything
    └── README.md                  # This file
```

---

## 🚀 How to Run

> ### ⚠️ Read this first
>
> **This section documents the ORIGINAL data-collection workflow (Component 1), which produced
> `features.parquet` for the LSTM study. It is kept for provenance.**
>
> **It is NOT how you run the PRISM slicing framework.** The `rlcAmEnabled=false` note and the
> `run-scenario-slice.sh` scenario below belong to that older setup; the validated PRISM runs use
> `rlcAm=true` and the `prism-slice-5g` scenario.
>
> To reproduce the validated results (20/20 checklist, all ns-3 numbers), follow
> **[SIMULATION_GUIDE.md](SIMULATION_GUIDE.md)** instead. Quick path:
>
> ```bash
> # after building ns-3 per SIMULATION_GUIDE.md section 2
> cd orchestrator
> python validate_checklist.py --ns3 ../reports/ns3_reference/runs >                              --lifecycle ../reports/ns3_reference/lifecycle
> ```


### 1. Setup Environment

```bash
# Clone repo
git clone https://github.com/ishaanduddi/oran-slice-management.git
cd oran-slice-management

# Create Python venv
python3 -m venv slice-ml-env
source slice-ml-env/bin/activate
pip install torch pandas numpy scikit-learn matplotlib pyarrow
```

### 2. Run Simulation (ns-O-RAN)

```bash
# ⚠️ CRITICAL: Always use rlcAmEnabled=false
cd ~/ns-3-mmwave-oran
./delete_traces.sh
./run-scenario-slice.sh   # runs with seed=42, simTime=300s, 3 gNBs, 17 UEs

# Change topology
nano ~/slice-ml-env/sim_config.py   # edit NUM_GNB, UES_PER_GNB, SEED
python3 ~/slice-ml-env/apply_config.py
```

### 3. Train LSTM

```bash
python3 lstm_train.py
# Output: models/lstm_best.pt · models/metrics.json · models/lstm_results.png
```

### 4. Train Transformer (Ablation)

```bash
python3 transformer_v2.py
# Output: models/transformer_best.pt · models/transformer_metrics.json
```

### 5. Train Anomaly Detection

```bash
python3 anomaly_detector.py
# Output: autoencoder.pt · isolation_forest.pkl · anomaly_results.json
```

### 6. Run E2E Pipeline

```bash
python3 end_to_end_test.py
# Output: e2e_results.json · trigger_results.json
```

### 7. Live Dashboard

```bash
python3 live_server.py
# Open: http://localhost:8765
# Auto-refreshes every 5 seconds from real JSON files
```

### 8. Push to GitHub

```bash
./auto_commit.sh "your message here"
```

---

## 📦 Dataset

| Property | Value |
|----------|-------|
| Total rows (clean) | 4,379 |
| Features per row | 27 (data_loader) / 130 (feature_engineering) |
| Seeds | 4 (seed_42, seed_123, seed_777, seed_999) |
| Total sim time | 835 seconds |
| SLA violation rate | 73% |
| Avg throughput | 12.55 Mbps |
| Avg latency | 292ms |
| Train/Val/Test split | 70% / 15% / 15% |

**Data Cleaning Applied:**
- Remove first 15s warmup (55% packet loss during init)
- Cap latency at 99th percentile
- Remove loss_rate ≥ 0.95
- Remove throughput spikes > mean + 2σ

---

## 🛠️ Tech Stack

```
Python 3.8.10          PyTorch 2.4.1+cpu      NumPy · Pandas
Scikit-learn           Matplotlib             PyArrow (Parquet)
ns-3 (mmWave-oran)     Docker                 Git / GitHub
3GPP TS 28.531         IETF RFC 9543          O-RAN Alliance specs
WSL2 (Ubuntu 24.04)
```

---

## 📚 Key References

- 3GPP TS 28.531 — Management and Orchestration; Provisioning
- IETF RFC 9543 — A Framework for Network Slices in Networks Built from IETF Technologies
- O-RAN Alliance — O-RAN Architecture Description
- Polese et al. (2022) — ns-O-RAN: Simulating O-RAN with ns-3
- Liu et al. (2008) — Isolation Forest (anomaly detection)

---

## 🔮 Next Steps

- [ ] Run more simulation seeds (20+ seeds → RMSE < 1.0 Mbps)
- [ ] Implement RL Agent (SAC/PPO) for PRB allocation decisions
- [ ] Submit IEEE paper (JSAC 5G/6G Special Issue or IEEE TNSM)
- [ ] Per-slice LSTM models (eMBB / URLLC / mIoT separate)
- [ ] Real E2 interface xApp integration
- [ ] Bring ns-3 scenario up to 5G NR settings (e.g. n78 100 MHz, realistic load, slice-aware scheduler) and run the orchestrator inside ns-3

---

## 📄 License

Academic research project — Samsung Research × Amrita University Bangalore · 2025–2026

---

*Ishaan Duddi · Amrita University Bangalore · Samsung Research Collaboration · August 2026*
