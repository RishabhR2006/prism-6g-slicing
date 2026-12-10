#!/bin/bash
# Any v2 (multi-cell) run longer than 10 simulated seconds?
find /home/oran -maxdepth 8 -name meta.json 2>/dev/null | xargs grep -l "servingCellChanges" 2>/dev/null > /tmp/v2meta.txt
echo "v2 meta.json files found: $(wc -l < /tmp/v2meta.txt)"
python3 - <<'PY'
import json
long=[]
for p in open('/tmp/v2meta.txt').read().split():
    try: m=json.load(open(p))
    except Exception: continue
    st=m.get('simTime') or m.get('sim_time') or 0
    if float(st)>10: long.append((p,st))
print('v2 runs longer than 10 s:',len(long))
for p,st in long[:20]: print(' ',st,p)
PY
