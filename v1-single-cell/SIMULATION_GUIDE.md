# PRISM — how to run the simulations

PRISM is an AI-driven network-slicing framework. It has three parts:

| Part | Where | Runs on |
|---|---|---|
| Traffic predictor + anomaly detection (LSTM, Isolation Forest, autoencoder) | project root, `models/` | Python (Windows or Linux) |
| Slice orchestrator (TS 28.531 lifecycle, per-slice profiles, rule-audited allocation) and its fast test bench | `orchestrator/` | Python |
| 5G NR ns-3 scenario with a slice-aware MAC scheduler, closed loop with the orchestrator | `ns3/` + `orchestrator/ns3_*.py` | ns-3 in Linux / WSL Ubuntu 22.04 |

This hand-over contains two zip files:

- `PRISM_project.zip` — this project (code, data, trained models, reports).
- `ns3_oran_sources.zip` — the exact ns-3 (`ns-3-mmwave-oran`, ns-3.38.rc1 fork for ns-O-RAN) and `oran-e2sim` sources used, without build output. The ns-3 copy already contains the channel-model speed patch (see below).

---

## 1. Python part (predictor and orchestrator test bench)

Python 3.10+.

```bash
python -m venv slice-ml-env
# Windows: slice-ml-env\Scripts\activate      Linux: source slice-ml-env/bin/activate
pip install -r requirements.txt
```

Check the predictor (uses the included retrained models, no training needed):

```bash
python validate_predictor.py
```

Expected: checks 1–3 PASS, check 4 "spike warnings" FAIL. The FAIL is expected and explained in `reports/PREDICTOR_RESULTS.md` §4 (the cleaned dataset has no latency spikes to warn about). Delay RMSE ≈ 85 ms.

Train the per-slice-type demand predictors (≈15 min on CPU; the trained file `orchestrator/models/slice_forecasters.json` is already included, so this is only needed to retrain):

```bash
cd orchestrator
python train_forecasters.py
```

For each slice type it trains a GRU (mean) and a GRU (quantile) and compares them with persistence, EWMA and Holt on held-out traffic (disjoint seeds), then keeps the best by that slice type's own metric (URLLC and mMTC: under-provisioning-weighted quantile loss; eMBB: RMSE). Inference runs in plain Python (no numpy/torch needed at run time).

Run the orchestrator tests (seconds):

```bash
python test_slice_priorities.py -v     # per-slice contention / priority / 6G-target / proactive tests
python test_mutation_check.py          # proves the tests fail on deliberately broken allocators
```

Run the orchestrator on the Python test bench (a few minutes):

```bash
cd orchestrator
python run_evaluation.py
```

Expected: rule audit 0 violations; orchestrator ≈100 % SLA-compliant windows on all four slices. Output in `orchestrator/eval_out/`. Details: `reports/ORCHESTRATOR_REPORT.md`.

**Project location:** unzip the project as `~/slice-ml-env` (on Windows `C:\Users\<you>\slice-ml-env`). The updated scripts read `SLICE_ML_DIR` (default `~/slice-ml-env`), but several older scripts (`anomaly_detector.py`, `transformer_*.py`, data-pipeline scripts) have that path built in. If you keep it elsewhere, set `SLICE_ML_DIR` and expect to edit those older scripts.

---

## 2. ns-3 part (5G NR simulation)

### 2.1 Requirements

- Ubuntu 22.04 (native or WSL2), 8 CPU cores and 8 GB RAM recommended, ~10 GB disk for the build.
- Packages:

```bash
sudo apt-get update
sudo apt-get install -y build-essential git cmake g++ python3 libsctp-dev lksctp-tools \
    autoconf automake libtool bison flex libboost-all-dev
```

### 2.2 Build e2sim (required by the ns-O-RAN interface module)

```bash
mkdir -p ~/work && cd ~/work
unzip ns3_oran_sources.zip          # gives ns-3-mmwave-oran/ and oran-e2sim/
cd oran-e2sim/e2sim
bash build_e2sim.sh                 # builds and installs the e2sim-dev package (asks for sudo)
```

### 2.3 Configure and build ns-3 (first time: 20–60 min)

```bash
cd ~/work/ns-3-mmwave-oran
./ns3 configure --enable-examples --enable-tests
./ns3 build
```

### 2.4 Install the PRISM slicing scenario

```bash
unzip PRISM_project.zip -d ~/slice-ml-env
bash ~/slice-ml-env/ns3/install.sh ~/work/ns-3-mmwave-oran
```

`install.sh`:
1. applies `ns3/patches/apply_static_gain_cache.py` to ns-3's 3GPP channel model (skipped if already applied; originals are backed up to `../ns3_backups/`),
2. copies `ns3/prism-slice/` into `ns-3-mmwave-oran/scratch/prism-slice/`,
3. builds only the `prism-slice-5g` program and prints the binary path.

### 2.5 Quick test (≈2–5 min)

```bash
export NS3_ROOT=~/work/ns-3-mmwave-oran
BIN=$(ls $NS3_ROOT/build/scratch/prism-slice/*prism-slice-5g*)
mkdir -p /tmp/prism_test && cd /tmp/prism_test
$BIN --policy=priority --simTime=3 --outDir=.
cat totals.json
```

Check the orchestrator control loop over the whole 120 s timeline without ns-3 (a few seconds; must print PASS):

```bash
cd ~/slice-ml-env/orchestrator
python3 test_ns3_bridge.py
```

Closed loop with the orchestrator (the Python side runs with the system `python3`, standard library only):

```bash
cd ~/slice-ml-env/orchestrator
python3 ns3_bridge.py --policy orch --scenario in_contract --seed 1 --simTime 3 --out /tmp/prism_orch
```

### 2.6 Full comparison

5 policies (`shared` = unmodified ns-3 round robin, `static`, `priority`, `orch_reactive`, `orch`) × 2 scenarios (`in_contract`, `stress`) × seeds, 120 s each:

```bash
export NS3_ROOT=~/work/ns-3-mmwave-oran     # needed in every new terminal
cd ~/slice-ml-env/orchestrator
python3 ns3_run_all.py --out ~/prism_ns3_out --seeds 1 2 3 --workers 4
python3 -m pip install numpy matplotlib   # if not installed
python3 ns3_report.py ~/prism_ns3_out
```

Policies: `shared` (unmodified ns-3), `static`, `priority`, `orch_reactive` (orchestrator without forecasts — the old reactive design), `orch` (orchestrator + trained predictors, provisioning for the 6G design targets).

Full lifecycle demo (create → automatic scaling → teardown of every slice type, ≈48 s simulated), run twice for the reproducibility check:

```bash
python3 ns3_bridge.py --policy orch --lifecycle full --seed 7 --simTime 48 --out ~/prism_lifecycle/runA
python3 ns3_bridge.py --policy orch --lifecycle full --seed 7 --simTime 48 --out ~/prism_lifecycle/runB
```

Evidence-based checklist (reads the results above, runs the tests, writes `reports/VALIDATION_CHECKLIST.md`):

```bash
python validate_checklist.py --ns3 ~/prism_ns3_out --lifecycle ~/prism_lifecycle
```

Outputs: `ns3_evaluation.json`, `ns3_compliance.png` (% of 100 ms windows meeting all SLOs), `ns3_urllc_latency.png` (% of URLLC packets within 1 ms and within the 10 ms 5QI-82 budget), `ns3_timeline.png` (orchestrator run over time). Per run: `windows.jsonl` (per-slice KPIs every 100 ms), `totals.json`, `meta.json`, and for `orch` also `orchestrator.json` (lifecycle log, quotas, rule audit).

**Long runs on WSL — avoid losing hours of work:**
- ns-3 writes results only at the end of each run. If the run is interrupted, that run starts from scratch (finished runs are kept and skipped on restart).
- WSL shuts Ubuntu down shortly after the last Ubuntu terminal closes, which kills running simulations. Keep an Ubuntu terminal open for the whole batch, or run the batch as a service and keep WSL awake from a hidden Windows process (PowerShell):

```powershell
Start-Process wsl.exe -ArgumentList "-d","Ubuntu-22.04","--","sleep","infinity" -WindowStyle Hidden
wsl -d Ubuntu-22.04 -- systemd-run --unit=prism-batch --setenv=NS3_ROOT=/home/<user>/work/ns-3-mmwave-oran `
    --working-directory=/home/<user>/slice-ml-env/orchestrator `
    bash -c "python3 ns3_run_all.py --out /home/<user>/prism_ns3_out --seeds 1 --workers 4 > /home/<user>/prism_ns3_out.log 2>&1"
```
  (needs systemd enabled in WSL; check with `systemctl is-system-running`).
- Memory: each simulation uses ~150–300 MB, but WSL's memory also counts against Windows. On a 16 GB PC close other heavy programs; on 8 GB use `--workers 2`.

**Runtime (8-core PC):** a single 120 s run takes roughly 1–1.5 h on its own; running 8 in parallel takes about 100 s of real time per simulated second each, i.e. several hours for the batch. The full set (3 seeds = 24 runs) needs 12 h or more. Start with `--seeds 1` (8 runs) or `--scenarios in_contract`. Runs that already finished are skipped when you restart the command, so it can be stopped and resumed.

### 2.7 Main scenario options

```
--policy=shared|static|priority|orch   --scenario=in_contract|stress   --simTime=120   --RngRun=<seed>
--centerFreq=3.5e9  --bandwidth=100e6  --gnbTxPower=41  --gnbAntennas=64  --ueAntennas=4
--cellRadius=120  --rlcAm=true  --urllcMcsBackoff=4  --perPckToLte=0
--nUrllc=2 --nEmbb1=8 --nMiot=2 --nEmbb2=2       (representative UEs per slice)
--ns3::Class::Attribute=value                     (any ns-3 attribute)
--ns3::SliceAwareMacScheduler::ProtectDelayCritical=false   (switch off URLLC protection, for comparison)
```

With `ns3_bridge.py` / `ns3_run_all.py`, put ns-3 options after `--`, e.g.
`python3 ns3_bridge.py --policy orch --seed 1 --out /tmp/x -- --cellRadius=150`.

---

## 3. What the ns-3 scenario models

- **Radio:** 5G NR band n78 (3.5 GHz), 100 MHz, 60 kHz subcarrier spacing (numerology 2: the lowest the mmWave module supports; valid for n78), 64-element gNB array, 3GPP UMi street canyon, EN-DC (NR gNB with LTE anchor), UEs within 120 m.
- **Slices** (same catalogue as `orchestrator/slice_profiles.py`): URLLC-1 (1 ms, 99.999 %, 20 Mbps, 5QI 82), eMBB-1 (10 ms, 60 Mbps, 5QI 80), MIoT-1 (300 ms, 3 Mbps, 5QI 9), eMBB-2 tenant C (100 ms, 40 Mbps, 5QI 7).
- **120 s dynamic scenario** (same as the test bench): tenant C joins at 30 s, eMBB flash crowd 40–80 s, URLLC-2 slice requested at 50 s (rejected by admission control), IoT storm 60–63 s, URLLC alarm burst 90–92 s, tenant C leaves at 100 s. Traffic of many devices is aggregated onto representative UEs.
- **Slice-aware MAC** (`ns3/prism-slice/slice-aware-mac-scheduler.cc`, a copy of ns-3's flexible-TTI scheduler): per slot it serves (A) guaranteed bit rates converted to symbols at each slice's current link quality, in 5QI priority order, (B) delay-critical slices, (C) orchestrator quotas, (D) lends idle symbols. URLLC UEs use a lower MCS (low-BLER link adaptation). With slicing enabled, URLLC data is placed at the start of each slot, other slices' HARQ retransmissions must leave room for queued URLLC data, and their transport blocks are sized so that later retransmissions still fit (`ProtectDelayCritical`, on by default). The `shared` policy uses the unmodified ns-3 round-robin behaviour.
- **Closed loop:** every 100 ms ns-3 sends per-slice demand, backlog, link efficiency, delay and loss to `ns3_bridge.py`, which runs the orchestrator and returns active slices and quotas.

## 4. Status and known limitations (read before quoting results)

- **Final validation (19 Sep 2026): 19 / 20 checklist items PASS** on 30 ns-3 runs (5 policies × 2 scenarios × 3 seeds) after four scheduler defects were fixed (`reports/SCHEDULER_FIXES.md`). The one FAIL is honest: under stress the orchestrator with forecasting (1.47 % violations) does not beat the one without (1.18 %) — `reports/VALIDATION_CHECKLIST.md`, generated from the runs by `orchestrator/validate_checklist.py`. Full ns-3 results: `reports/NS3_REFERENCE_RESULTS.md`, raw outputs in `reports/ns3_reference/`.
- **R3b (URLLC sizing on achieved efficiency) was tested on ns-3 and reverted** - it cut throughput by about 35 %. The URLLC latency problem was instead traced to four scheduler defects; see `reports/SCHEDULER_FIXES.md` (`reports/URLLC_LATENCY_FIX.md` is kept only as history).
- The Python test bench results (`reports/ORCHESTRATOR_REPORT.md`) are complete.
- **Model choice vs the project deck:** the live loop uses a GRU for eMBB/mMTC and persistence for URLLC, not the LSTM/Transformer named on the slide; the measured reason is written up in `reports/PREDICTOR_MODEL_CHOICE.md`, together with predictive admission control (rule R6b).
- **Verified (19 Sep 2026):** ns-3 build `7b90956e22c6931d`; all tests pass (`test_slice_priorities.py` 16/16, `test_mutation_check.py`, `test_ns3_bridge.py`); thirty 120 s ns-3 runs (5 policies × 2 scenarios × 3 seeds) plus two 48 s lifecycle runs completed unattended with no ns-3 errors; `ns3_report.py` and `validate_checklist.py` produce all tables, figures and verdicts.
- **Reference numbers (mean of 3 seeds, 120 s):** SLA violations over all slices — orchestrator 0.93 % (in contract) / 1.47 % (stress) vs shared 25.76 / 27.20 %, static 6.78 / 13.36 %, priority 9.91 / 11.53 %, orchestrator without forecasting 1.14 / 1.18 %. URLLC packets within 1 ms 99.91 % / 99.83 %; eMBB-1, MIoT and eMBB-2 met their SLOs in 99.7-100 % of windows; delivered 143.2 / 143.7 Mbps; 0 rule violations in 14,400 control periods. Rare URLLC late-packet bursts (one of the two URLLC phones stalling for 0.1-0.5 s) coincide with NR radio outages in 4 of 5 cases; see `reports/NS3_REFERENCE_RESULTS.md`.
- **Reproducibility:** two identical lifecycle runs produced byte-identical results and identical orchestrator decisions.
- Findings from the test runs:
  - ns-3's EN-DC default sends **50 % of downlink packets over the LTE leg** (`ns3::McEnbPdcp::perPckToLTE = 0.5`). This produced a two-peaked delay (half < 2 ms, half 3–10 ms) independent of slicing, and was likely part of why the earlier readings (`scenario-slice.cc`) were far from 5G targets. The PRISM scenario now defaults to 0.
  - The mmWave module is **TDMA only** (one user per OFDM symbol across the whole carrier). Small URLLC packets therefore occupy whole symbols; real NR (OFDMA, mini-slots) is more efficient. ns-3 5G-LENA would model this better.
  - The module's protocol timing sets a latency floor of roughly 1 ms, so the URLLC "99.999 % within 1 ms" target is very hard to reach in this simulator regardless of the scheduler. Report the measured values honestly, also against the 5QI 82 packet delay budget.
- **Channel-model speed patch:** for stationary links the per-sub-band beamforming gain is cached until the channel or beams change (results identical; moving UEs use the original code). It made runs about 10× faster. It changes ns-3's `src/spectrum/model/three-gpp-spectrum-propagation-loss-model.{h,cc}` for all scenarios in that ns-3 tree.
- ns-3 files outside `scratch/prism-slice/` and the patch above are unchanged. The original `scenario-slice.cc` / `run-scenario-slice.sh` are kept in the project root for reference.
