#!/bin/bash
until grep -q "policy runs finished" /home/oran/prism_final/campaign.txt 2>/dev/null \
   && [ -f /home/oran/prism_final_lifecycle/runA/windows.jsonl ] && [ -f /home/oran/prism_final_lifecycle/runB/windows.jsonl ]; do
  sleep 600
done
bash /mnt/c/Users/risha/Downloads/PRISM/campaign/health_check.sh /home/oran/prism_final
python3 /mnt/c/Users/risha/Downloads/PRISM/campaign/summary.py /home/oran/prism_final
sha256sum /home/oran/prism_final_lifecycle/run{A,B}/windows.jsonl | cut -c1-16
