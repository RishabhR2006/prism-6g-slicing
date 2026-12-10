#!/bin/bash
# Quick status of the v1.1 campaign.
echo "ns-3 simulations running: $(pgrep -f 'prism-slice-5g-default --policy' | wc -l)"
echo "finished (incl. 6 reused): $(grep -c 'rc=0' /home/oran/prism_v11/runs.log)   failed: $(grep -c 'rc=[^0]' /home/oran/prism_v11/runs.log)"
ps -eo rss,etimes,args | grep 'prism-slice-5g-default --policy' | grep -v grep | awk '{printf "  %4.0f MB  %5.1f min  %s %s %s\n", $1/1024, $2/60, $3=="", $5, $7}' | head -12
for d in /home/oran/prism_v11/runs/*/*/seed*; do [ -f $d/windows.jsonl ] || continue; done
free -m | awk 'NR==2{print "WSL memory used: "$3" MB of "$2" MB"}'
