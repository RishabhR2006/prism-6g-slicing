#!/bin/bash
# PRISM v1.1 campaign: same ns-3 build as v1 (7b90956e22c6931d), new orchestrator code only.
#   bash run_campaign_v11.sh "<policies>" "<seeds>" <workers>
# Results: /home/oran/prism_v11/runs/<scenario>/<policy>/seed<N>/ ; finished runs are skipped.
set -u
POLICIES=${1:?policies}; SEEDS=${2:?seeds}; WORKERS=${3:?workers}
export NS3_ROOT=/home/oran/ns-3-mmwave-oran
export PRISM_SCORE_AGAINST=design
BIN=$NS3_ROOT/build/scratch/prism-slice/ns3.38.rc1-prism-slice-5g-default
W=/home/oran/prism_v11
OUT=$W/runs
mkdir -p "$OUT"
# fresh copy of the v1.1 orchestrator from Windows
rm -rf $W/orchestrator && mkdir -p $W/orchestrator
cp -r /mnt/c/Users/risha/Downloads/PRISM_v1.1/orchestrator/. $W/orchestrator/
rm -rf $W/orchestrator/__pycache__
cd $W/orchestrator
{
  echo "=== campaign started $(date -Is)"
  echo "binary sha256 $(sha256sum "$BIN" | cut -c1-16)"
  echo "forecasters sha256 $(sha256sum models/slice_forecasters.json | cut -c1-16)"
  echo "policies=[$POLICIES] seeds=[$SEEDS] workers=$WORKERS score_against=$PRISM_SCORE_AGAINST"
} >> "$W/campaign.txt"
nohup bash -c "python3 ns3_run_all.py --out $OUT --seeds $SEEDS --workers $WORKERS --simTime 120 \
  --policies $POLICIES --scenarios in_contract stress >> $W/runs.log 2>&1; \
  echo \"policy runs finished \$(date -Is)\" >> $W/campaign.txt" > /dev/null 2>&1 &
sleep 10
echo "ns-3 processes running: $(pgrep -c -f 'prism-slice-5g-default --policy')"
