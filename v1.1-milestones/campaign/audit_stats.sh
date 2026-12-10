#!/bin/bash
cd /mnt/c/Users/risha/Downloads/PRISM_v1.1/orchestrator
python3 -B compare_seeds.py /home/oran/prism_final
echo "== official ns3_evaluation.json values =="
python3 - <<'PY'
import json
e=json.load(open('/home/oran/prism_final/ns3_evaluation.json'))
for sc in ('in_contract','stress'):
    for p in ('orch','orch_reactive'):
        print(sc,p, round(e['results'][sc][p]['system']['sla_violation_rate_pct'],4))
for k,v in e['per_run'].items():
    if '/orch' in k: print(k, round(v['_system']['sla_violation_rate_pct'],4))
PY
