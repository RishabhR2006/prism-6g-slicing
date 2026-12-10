#!/bin/bash
set -u
R=/home/oran/prism_v11/runs; REF=/mnt/c/Users/risha/Downloads/PRISM_Handover/v1-single-cell/reports/ns3_reference/runs
echo "campaign code vs Windows v1 code:"; for f in orchestrator.py ns3_bridge.py slice_profiles.py; do cmp -s /home/oran/slice-ml-env/orchestrator/$f /mnt/c/Users/risha/Downloads/PRISM/orchestrator/$f && echo "  $f same" || echo "  $f DIFFERS"; done
for sc in in_contract stress; do for sd in 1 2 3; do
  src=/home/oran/prism_final/$sc/orch_reactive/seed$sd; dst=$R/$sc/orch_reactive/seed$sd
  mkdir -p $dst && cp $src/* $dst/
  a=$(sha256sum < $dst/windows.jsonl | cut -c1-12); b=$(sha256sum < $REF/$sc/orch_reactive/seed$sd/windows.jsonl | cut -c1-12)
  echo "  reused $sc/orch_reactive/seed$sd  $a  reference $b  $([ $a = $b ] && echo OK || echo MISMATCH)"
done; done
echo "reused orch_reactive seeds 1-3 from /home/oran/prism_final (v1 campaign, same binary); reactive path proven identical by check_reactive_identical.sh" > /home/oran/prism_v11/REUSED.txt
