#!/bin/bash
python3 - <<'PY'
import json,glob
for root in ('/home/oran/prism_final','/home/oran/prism_v11/runs'):
    for pol in ('orch','orch_reactive'):
        d=[json.load(open(p))['decision_time_ms'] for p in glob.glob(f'{root}/*/{pol}/seed*/orchestrator.json')]
        if d: print(root.split('/')[-1] if 'final' in root else 'v1.1',pol,len(d),'runs | mean of means %.2f | worst p99 %.2f | worst max %.2f ms'%(sum(x['mean'] for x in d)/len(d),max(x['p99'] for x in d),max(x['max'] for x in d)))
PY
