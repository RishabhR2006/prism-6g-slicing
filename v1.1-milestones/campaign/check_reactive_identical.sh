#!/bin/bash
# Proves the reactive (no-forecast) path of v1.1 is identical to v1: same seed, same ns-3 binary.
set -u
export NS3_ROOT=/home/oran/ns-3-mmwave-oran PRISM_SCORE_AGAINST=design
C=/home/oran/prism_v11_check; rm -rf $C; mkdir -p $C/v1 $C/v11
cp -r /mnt/c/Users/risha/Downloads/PRISM/orchestrator/. $C/v1/
cp -r /mnt/c/Users/risha/Downloads/PRISM_v1.1/orchestrator/. $C/v11/
for v in v1 v11; do (cd $C/$v && python3 ns3_bridge.py --policy orch_reactive --scenario stress --seed 1 --simTime 3 --out $C/out_$v > $C/$v.log 2>&1; echo "$v rc=$?") & done; wait
for f in windows.jsonl totals.json; do echo "$f: v1 $(sha256sum < $C/out_v1/$f | cut -c1-12)  v1.1 $(sha256sum < $C/out_v11/$f | cut -c1-12)"; done
cmp -s $C/out_v1/windows.jsonl $C/out_v11/windows.jsonl && cmp -s $C/out_v1/totals.json $C/out_v11/totals.json && echo "IDENTICAL" || echo "DIFFERENT"
