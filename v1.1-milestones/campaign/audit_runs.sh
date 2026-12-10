#!/bin/bash
python3 - <<'PY'
import json,os,hashlib
R='/home/oran/prism_v11/runs'; V1='/home/oran/prism_final'
def h(p):
    return hashlib.sha256(open(p,'rb').read()).hexdigest()[:12] if os.path.exists(p) else '-'
print('scen        policy        seed  done  MIoT-kind     predictive  audit_viol  decision_p99  same_as_v1(windows)')
for sc in ('in_contract','stress'):
  for pol in ('orch','orch_reactive'):
    for s in range(1,9):
      d=f'{R}/{sc}/{pol}/seed{s}'
      if not os.path.exists(d+'/totals.json'):
        print(f'{sc:11s} {pol:13s} {s}     no'); continue
      o=json.load(open(d+'/orchestrator.json'))
      fk=(o.get('forecasters') or {}).get('MIoT',{}).get('kind','-') if isinstance(o.get('forecasters'),dict) else '-'
      pred=o.get('predictive')
      au=o.get('audit',{})
      av=au.get('violations', au.get('violation_count', au)) if isinstance(au,dict) else au
      dt=o.get('decision_time_ms',{})
      p99=dt.get('p99') if isinstance(dt,dict) else dt
      v1=f'{V1}/{sc}/{pol}/seed{s}/windows.jsonl'
      same = ('YES' if h(v1)==h(d+'/windows.jsonl') else 'no') if os.path.exists(v1) else 'n/a'
      print(f'{sc:11s} {pol:13s} {s}     yes   {str(fk):12s}  {str(pred)[:10]:10s}  {str(av)[:30]:10s}  {str(p99)[:8]:12s}  {same}')
PY
