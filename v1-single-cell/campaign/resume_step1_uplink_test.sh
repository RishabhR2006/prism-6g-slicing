#!/bin/bash
# RESUME STEP 1 - decide the final uplink setting (about 1.5 h, 4 runs in parallel, 70 s each).
# 70 s covers the normal-load period (URLLC timing) AND the eMBB flash-crowd peak (~53-70 s), where the
# RLC deadlock appears if the uplink fix is too weak.
#   R1/R2: uplink-first only for backlogged UEs (candidate)      R3/R4: uplink-first for all non-URLLC UEs (current default)
# Analyse with:  python3 /mnt/c/Users/risha/Downloads/PRISM/campaign/resume_step1_analyse.py
export NS3_ROOT=/home/oran/ns-3-mmwave-oran
cd /home/oran/slice-ml-env/orchestrator
OUT=/home/oran/prism_ultest2
if pgrep -f 'prism-slice-5g-default --policy' > /dev/null; then echo "simulations already running - aborting"; exit 1; fi
rm -rf "$OUT"; mkdir -p "$OUT"
run() { # name scenario onlyBacklogged
  nohup python3 ns3_bridge.py --policy orch --scenario "$2" --seed 1 --simTime 70 --out "$OUT/$1" -- \
    --ns3::SliceAwareMacScheduler::UplinkFirstOnlyBacklogged=$3 > "$OUT/$1.log" 2>&1 &
}
run R1_stress_backlogged    stress      true
run R2_in_backlogged        in_contract true
run R3_stress_allnonurllc   stress      false
run R4_in_allnonurllc       in_contract false
sleep 8
echo "ns-3 processes: $(pgrep -c -f 'prism-slice-5g-default --policy')"
echo "live progress: bash /mnt/c/Users/risha/Downloads/PRISM/campaign/progress_bar.sh $OUT 70"
