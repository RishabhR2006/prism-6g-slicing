#!/bin/bash
# Confirm the paused state before resuming.
B=/home/oran/ns-3-mmwave-oran/build/scratch/prism-slice/ns3.38.rc1-prism-slice-5g-default
date "+%F %T"
echo "ns-3 simulations running: $(ps -eo args | grep -c '^/home/oran/ns-3-mmwave-oran/build.*--policy')"
echo "binary: $(ls -l --time-style=+'%F %T' $B | awk '{print $6, $7}')  sha256 $(sha256sum $B | cut -c1-16)"
"$B" --PrintAttributes=ns3::SliceAwareMacScheduler 2>&1 | grep -oE '(DelayCriticalFirst|DelayCriticalBeforeGuarantees|UplinkFirstSymbol|UplinkFirstDelayCritical|UplinkFirstOnlyBacklogged)=\[[a-z]*\]' | tr '\n' ' '; echo
echo "saved seed-1 runs: $(ls /home/oran/prism_final_s1_ulall/*/*/seed1/windows.jsonl 2>/dev/null | wc -l)/10   lifecycle: $(ls /home/oran/prism_final_s1_ulall_lifecycle/*/windows.jsonl 2>/dev/null | wc -l)/2"
echo "WSL source matches project source:"
for f in slice-aware-mac-scheduler.cc slice-aware-mac-scheduler.h slice-registry.cc prism-slice-5g.cc; do
  a=$(sha256sum /mnt/c/Users/risha/Downloads/PRISM/ns3/prism-slice/$f | cut -c1-12)
  b=$(sha256sum /home/oran/ns-3-mmwave-oran/scratch/prism-slice/$f | cut -c1-12)
  echo "  $f  $([ "$a" = "$b" ] && echo same || echo DIFFERENT)"
done
free -m | sed -n 2p; nproc
