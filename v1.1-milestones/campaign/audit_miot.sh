#!/bin/bash
python3 - <<'PY'
import json,collections
for sc in ('in_contract','stress'):
  for s in (1,2,3):
    a=json.load(open(f'/home/oran/prism_final/{sc}/orch/seed{s}/orchestrator.json'))
    b=json.load(open(f'/home/oran/prism_v11/runs/{sc}/orch/seed{s}/orchestrator.json'))
    ma,mb=a['modifications'],b['modifications']
    same_q = [x['result'] for x in ma]==[x['result'] for x in mb]
    miot_a=[x for x in ma if x['slice'].startswith('MIoT')]; miot_b=[x for x in mb if x['slice'].startswith('MIoT')]
    fd=[(x['details']['forecast_demand_mbps'],y['details']['forecast_demand_mbps']) for x,y in zip(miot_a,miot_b)]
    ndiff=sum(1 for u,v in fd if abs(u-v)>1e-9)
    trig=collections.Counter(x['trigger'].split(':')[0] for x in miot_b)
    print(sc,s,'quota sequence identical:',same_q,'| MIoT modifyNsi events',len(miot_a),len(miot_b),'| forecast values differ in',ndiff,'| MIoT triggers v1.1',dict(trig))
    adm=[e for e in b['lifecycle'] if e.get('operation')=='allocateNsi']
    print('   admissions:',[(e['slice'],e['details'].get('static_ok'),e['details'].get('predictive_ok')) for e in adm])
PY
