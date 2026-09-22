#!/bin/bash
# STEP 1b - anti-starvation timer: uplink-first only after 8 slots (2 ms) without a new uplink grant.
# Compared with STEP 1 runs in /home/oran/prism_ultest2 (same seed, same 70 s).
export NS3_ROOT=/home/oran/ns-3-mmwave-oran
cd /home/oran/slice-ml-env/orchestrator
OUT=/home/oran/prism_ultest3
if pgrep -f 'prism-slice-5g-default --policy' > /dev/null; then echo "simulations already running - aborting"; exit 1; fi
rm -rf "$OUT"; mkdir -p "$OUT"
run() { # name scenario gapSlots onlyBacklogged
  nohup python3 ns3_bridge.py --policy orch --scenario "$2" --seed 1 --simTime 70 --out "$OUT/$1" -- \
    --ns3::SliceAwareMacScheduler::UplinkFirstMinGapSlots=$3 \
    --ns3::SliceAwareMacScheduler::UplinkFirstOnlyBacklogged=$4 > "$OUT/$1.log" 2>&1 &
}
run G1_in_gap8          in_contract 8 false
run G2_in_gap8_backlog  in_contract 8 true
run G3_st_gap8          stress      8 false
run G4_st_gap8_backlog  stress      8 true
sleep 8
echo "ns-3 processes: $(pgrep -c -f 'prism-slice-5g-default --policy')"
ps -o args= -C ns3.38.rc1-prism-slice-5g-default | grep -o "scenario=[a-z_]*\|MinGapSlots=[0-9]*\|OnlyBacklogged=[a-z]*" | paste - - -
