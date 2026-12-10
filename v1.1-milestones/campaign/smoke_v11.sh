#!/bin/bash
set -u
export NS3_ROOT=/home/oran/ns-3-mmwave-oran PRISM_SCORE_AGAINST=design
W=/home/oran/prism_v11_smoke
rm -rf $W && mkdir -p $W/orchestrator && cp -r /mnt/c/Users/risha/Downloads/PRISM_v1.1/orchestrator/. $W/orchestrator/
cd $W/orchestrator && rm -rf __pycache__
echo "== bridge unit test"; python3 test_ns3_bridge.py 2>&1 | tail -1
echo "== 3 s real ns-3 run (orch, stress, seed 1)"
start=$(date +%s)
python3 ns3_bridge.py --policy orch --scenario stress --seed 1 --simTime 3 --out $W/run > $W/run.log 2>&1; echo "rc=$? wall=$(( $(date +%s) - start ))s"
python3 - <<'PY'
import json
o = json.load(open("/home/oran/prism_v11_smoke/run/orchestrator.json"))
ev = [e for e in o.get("events", o.get("decision_log", [])) if e.get("operation") == "allocateNsi"]
print("forecasters:", {e["slice"]: e.get("details", {}).get("forecaster") for e in ev})
print("keys:", list(o)[:12])
for k in ("decision_ms", "step_ms", "audit"):
    if k in o: print(k, o[k] if not isinstance(o[k], list) else o[k][:3])
PY
