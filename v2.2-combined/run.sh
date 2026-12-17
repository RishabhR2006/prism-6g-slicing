#!/bin/bash
# Start (or continue) the v2.2 combined campaign in the background, inside WSL.
#   bash run.sh core        C1 alarms + C2 admission, 32 runs (about 15-20 hours on this laptop)
#   bash run.sh extended    the other tests, 32 more runs
#   bash run.sh all         everything, 64 runs (about 1.5-2 days)
#   bash run.sh ai_collect  AI training data: 16 runs with randomised decisions (about 8-10 hours)
#   bash run.sh ai_eval     AI vs rules vs best fixed back-off, 48 runs on new seeds (about 1-1.5 days);
#                           only after ai_collect, collect.sh and ai_train.cmd (see AI_PREREG.md)
#   bash run.sh ai_reactive AI vs the reactive orchestrator (milestone 8): 16 new runs on the ai_eval
#                           seeds, about 11 hours (see AI_REACTIVE_PREREG.md)
#   bash run.sh gap4        Ishaan's gap 4: the rules with UM RLC and with 0.125 ms slots, 32 new runs,
#                           roughly 1-1.5 days (see GAP4_PREREG.md)
# Optional: WORKERS=6 bash run.sh core   (simulations at the same time; default 8)
# Finished runs are skipped, so the same command continues an interrupted campaign.
set -uo pipefail
PLAN="${1:-}"
case "$PLAN" in core|extended|all|ai_collect|ai_eval|ai_reactive|gap4) ;;
  *) echo "usage: bash run.sh core | extended | all | ai_collect | ai_eval | ai_reactive | gap4"; exit 1 ;; esac
W="${WORKERS:-8}"
WORK="${WORK:-$HOME/prism_v22}"
NS3="$WORK/ns-3-mmwave-oran"
SRC="$(cd "$(dirname "$0")/../v2-multi-cell/PRISM_v2" && pwd)"
CODE="$WORK/code"
if [ -f "$WORK/campaign.pid" ] && kill -0 "$(cat "$WORK/campaign.pid")" 2> /dev/null; then
  echo "A campaign is already running (pid $(cat "$WORK/campaign.pid")). Watch it with: bash status.sh"; exit 1
fi
BIN=$(ls "$NS3"/build/scratch/prism-slice/*prism-slice-5g* 2> /dev/null | head -1)
[ -x "$BIN" ] || { echo "The simulator is not built yet: run  bash build.sh  first."; exit 1; }
for f in "$SRC"/ns3/prism-slice/*; do
  cmp -s "$f" "$NS3/scratch/prism-slice/$(basename "$f")" \
    || { echo "The simulator sources changed since the build ($(basename "$f")): run  bash build.sh  again."; exit 1; }
done
# run from a copy, so editing the Windows folder during the campaign cannot change running code
rm -rf "$CODE.new" && cp -r "$SRC" "$CODE.new" && rm -rf "$CODE" && mv "$CODE.new" "$CODE"
mkdir -p "$WORK/runs"
( cd "$CODE/orchestrator" && python3 -B test_combined.py > "$WORK/runs/selftest.log" 2>&1 \
    && python3 -B test_ai.py >> "$WORK/runs/selftest.log" 2>&1 ) \
  || { tail -20 "$WORK/runs/selftest.log"; echo "Self-test failed: not starting."; exit 1; }
if [ "$PLAN" = "ai_eval" ] || [ "$PLAN" = "ai_reactive" ]; then
  ( cd "$CODE/orchestrator" && python3 -B combined_campaign.py --plan "$PLAN" --dry-run --out "$WORK/runs" ) \
    | grep -q "$PLAN refused" && { ( cd "$CODE/orchestrator" && python3 -B combined_campaign.py --plan "$PLAN" \
    --dry-run --out "$WORK/runs" | sed -n '1,6p' ); echo "Not starting (see AI_PREREG.md)."; exit 1; }
fi
cd "$CODE/orchestrator"
NS3_ROOT="$NS3" nohup python3 combined_campaign.py --plan "$PLAN" --workers "$W" --out "$WORK/runs" \
  >> "$WORK/runs/console.log" 2>&1 &
echo $! > "$WORK/campaign.pid"
sleep 5
kill -0 "$(cat "$WORK/campaign.pid")" 2> /dev/null || { echo "The campaign did not start:"; tail -20 "$WORK/runs/console.log"; exit 1; }
echo "CAMPAIGN STARTED: plan $PLAN, $W simulations at the same time ($(date '+%a %d %b %H:%M'))."
echo "  - Keep the Ubuntu window open and the laptop plugged in and awake."
echo "  - Progress:  bash status.sh        Stop:  bash stop.sh"
echo "  - When it is finished:  bash collect.sh   (report + small result files for GitHub)"
