#!/bin/bash
# Run the final ns-3 campaign on the CURRENT build, unattended, in the background.
#
#   run_campaign.sh <out dir> "<policies>" "<seeds>" <workers> [lifecycle]
#
# Examples (run inside WSL, or prefix with: wsl -d Ubuntu-22.04 -- bash ...):
#   # seed-1 re-run of everything except shared, plus the two lifecycle runs
#   bash run_campaign.sh /home/oran/prism_final "static priority orch_reactive orch" "1" 10 lifecycle
#   # extra seeds for all five policies
#   bash run_campaign.sh /home/oran/prism_final "shared static priority orch_reactive orch" "2 3" 10
#
# Already-finished runs (a windows.jsonl exists) are skipped, so an interrupted campaign can simply be
# started again with the same command. A run that was killed half-way has no windows.jsonl and is redone.
set -u
OUT=${1:?out dir}; POLICIES=${2:?policies}; SEEDS=${3:?seeds}; WORKERS=${4:?workers}; LIFECYCLE=${5:-}
export NS3_ROOT=/home/oran/ns-3-mmwave-oran
export PRISM_SCORE_AGAINST=design
BIN=$NS3_ROOT/build/scratch/prism-slice/ns3.38.rc1-prism-slice-5g-default
mkdir -p "$OUT"
cd /home/oran/slice-ml-env/orchestrator
{
  echo "=== campaign started $(date -Is)"
  echo "binary $(ls -l --time-style=full-iso "$BIN")"
  echo "binary sha256 $(sha256sum "$BIN" | cut -c1-16)"
  echo "options: $("$BIN" --PrintAttributes=ns3::SliceAwareMacScheduler 2>&1 | grep -oE '(DelayCriticalFirst|DelayCriticalBeforeGuarantees|UplinkFirstSymbol|UplinkFirstDelayCritical|UplinkFirstOnlyBacklogged|UplinkFirstMinGapSlots|ProtectDelayCritical)=\[[a-z0-9]*\]' | tr '\n' ' ')"
  echo "policies=[$POLICIES] seeds=[$SEEDS] workers=$WORKERS score_against=$PRISM_SCORE_AGAINST lifecycle=${LIFECYCLE:-no}"
} >> "$OUT/campaign.txt"
nohup bash -c "python3 ns3_run_all.py --out $OUT --seeds $SEEDS --workers $WORKERS --simTime 120 \
  --policies $POLICIES --scenarios in_contract stress >> $OUT/runs.log 2>&1; \
  echo \"policy runs finished \$(date -Is)\" >> $OUT/campaign.txt" > /dev/null 2>&1 &
if [ "$LIFECYCLE" = "lifecycle" ]; then
  LC=${OUT}_lifecycle
  mkdir -p "$LC"
  for r in runA runB; do
    if [ ! -f "$LC/$r/windows.jsonl" ]; then
      nohup python3 ns3_bridge.py --policy orch --lifecycle full --seed 7 --simTime 48 --out "$LC/$r" > "$LC/$r.log" 2>&1 &
    fi
  done
fi
sleep 8
echo "ns-3 processes running: $(pgrep -c -f 'prism-slice-5g-default --policy')"
echo "progress: bash /mnt/c/Users/risha/Downloads/PRISM/campaign/progress.sh $OUT"
