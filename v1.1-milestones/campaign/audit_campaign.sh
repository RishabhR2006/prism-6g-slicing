#!/bin/bash
# Audit: are the v1.1 runs configured like v1 except for the forecaster file?
R=/home/oran/prism_v11
echo "== orchestrator copy vs Windows v1.1 =="
for f in slice_forecasters.py slice_orchestrator.py models/slice_forecasters.json ns3_run_all.py; do
  a=$(sha256sum $R/orchestrator/$f 2>/dev/null | cut -c1-16); b=$(sha256sum /mnt/c/Users/risha/Downloads/PRISM_v1.1/orchestrator/$f 2>/dev/null | cut -c1-16)
  echo "$f wsl=$a win=$b $([ "$a" = "$b" ] && echo SAME || echo DIFF)"
done
echo "== diff of v1.1 orchestrator vs v1 (WSL v1 copy), names only =="
diff -rq /home/oran/slice-ml-env/orchestrator $R/orchestrator | grep -v __pycache__
echo "== launch line =="
head -5 $R/campaign.txt
echo "== meta.json keys/values of one v1.1 run vs v1 run (same scenario/policy/seed) =="
python3 - <<'PY'
import json
a=json.load(open('/home/oran/prism_final/in_contract/orch/seed1/meta.json'))
b=json.load(open('/home/oran/prism_v11/runs/in_contract/orch/seed1/meta.json'))
def flat(d,p=''):
    o={}
    for k,v in d.items():
        if isinstance(v,dict): o.update(flat(v,p+k+'.'))
        else: o[p+k]=v
    return o
fa,fb=flat(a),flat(b)
for k in sorted(set(fa)|set(fb)):
    if fa.get(k)!=fb.get(k): print('DIFF',k,'| v1:',str(fa.get(k))[:90],'| v1.1:',str(fb.get(k))[:90])
print('keys',len(fa),len(fb))
PY
