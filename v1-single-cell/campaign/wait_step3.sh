#!/bin/bash
until [ "$(grep -c 'policy runs finished' /home/oran/prism_final/campaign.txt 2>/dev/null)" -ge 2 ]; do sleep 900; done
bash /mnt/c/Users/risha/Downloads/PRISM/campaign/health_check.sh /home/oran/prism_final
python3 /mnt/c/Users/risha/Downloads/PRISM/campaign/summary.py /home/oran/prism_final
