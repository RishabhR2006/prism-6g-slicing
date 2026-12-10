#!/bin/bash
# One-line progress of the v1.1 campaign (used by the monitor). 32 runs in total
# (16 per scenario: orch + orch_reactive x 8 seeds; 6 of them reused from v1).
R=/home/oran/prism_v11
run=$(pgrep -f 'prism-slice-5g-default --policy' | wc -l)
ok=$(grep -c 'rc=0' $R/runs.log)
bad=$(grep -c 'rc=[^0]' $R/runs.log)
drv=$(pgrep -f 'ns3_run_all.py --out /home/oran/prism_v11/runs' | wc -l)
parts=""
for d in $R/runs/*/*/seed*; do
  [ -f $d/totals.json ] && continue
  [ -f $d/ns3_stderr.txt ] || continue
  s=$(grep -a 'progress sim_s=' $d/ns3_stderr.txt | tail -1 | sed 's/.*sim_s=\([0-9.]*\).*/\1/')
  n=$(echo $d | awk -F/ '{print $(NF-1)"-"$NF}' | sed 's/orch_reactive/react/;s/seed/s/')
  parts="$parts $n:${s:-0}s"
done
echo "finished=$ok/32 running=$run failed=$bad driver=$drv |$parts"
