#!/bin/bash
python3 - <<'PY'
import json,glob,collections
for root in ('/home/oran/prism_final','/home/oran/prism_v11/runs'):
    n=0; viol=0; r6b=0; rej=collections.Counter(); miot_mods=collections.Counter(); dt=[]
    for p in sorted(glob.glob(root+'/*/*/seed*/orchestrator.json')):
        if '/orch' not in p: continue
        o=json.load(open(p)); n+=1
        viol+=o['audit']['rule_violations']
        for e in o['lifecycle']:
            if e.get('operation')=='allocateNsi':
                d=e['details']
                if d['static_ok']!=d['predictive_ok']: r6b+=1
                if not (d['static_ok'] and (d['predictive_ok'] or not d['predictive_admission'])): rej[e['slice']]+=1
        miot_mods[sum(1 for m in o['modifications'] if m['slice'].startswith('MIoT'))]+=1
        if '/orch/' in p: dt.append(o['decision_time_ms']['max'])
    print(root,'orch*/runs',n,'rule_violations',viol,'| admissions where R6b disagreed with R6:',r6b,'| rejected:',dict(rej),'| MIoT modifyNsi per run:',dict(miot_mods),'| orch max decision ms:',round(max(dt),2) if dt else '-')
PY
