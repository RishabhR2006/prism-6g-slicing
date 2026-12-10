#!/bin/bash
# Keeps a WSL session attached and returns when the v1.1 campaign has finished.
while pgrep -f "ns3_run_all.py --out /home/oran/prism_v11/runs" > /dev/null; do sleep 300; done
tail -4 /home/oran/prism_v11/campaign.txt; grep -c "rc=0" /home/oran/prism_v11/runs.log; grep -v "rc=0" /home/oran/prism_v11/runs.log | tail -5
