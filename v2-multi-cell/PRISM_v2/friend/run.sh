#!/bin/bash
# PRISM v2 - start (or continue) the campaign in the background.
#   bash run.sh full        all 22 runs on this computer
#   bash run.sh laptopA     seed 1 + 6G profile (12 runs)   } when two computers share the work
#   bash run.sh laptopB     seed 2 (10 runs)                }
#   bash run.sh quick       seed 1 only (10 runs)
#   bash run.sh core        only the most important comparison (6 runs) - when time is short
# Runs already finished are skipped, so the same command continues an interrupted campaign.
# Optional: WORKERS=8 bash run.sh full   (override the number of simulations at the same time)
set -uo pipefail
WORK="$HOME/prism_v2"
CODE="$WORK/PRISM_v2"
PLAN="${1:-}"
case "$PLAN" in full|laptopA|laptopB|quick|core) ;; *)
  echo "usage: bash run.sh full | laptopA | laptopB | quick | core"; exit 1 ;; esac
[ -f "$WORK/fingerprint.txt" ] || { echo "run setup.sh first"; exit 1; }
[ -f "$WORK/recommended_workers" ] || { echo "run selftest.sh first"; exit 1; }
if pgrep -f "friend/campaign.py" > /dev/null; then
  echo "A campaign is already running. Watch it with:  bash progress.sh"; exit 1
fi
W="${WORKERS:-$(cat "$WORK/recommended_workers")}"
mkdir -p "$WORK/results"
nohup python3 "$CODE/friend/campaign.py" --plan "$PLAN" --workers "$W" >> "$WORK/results/console.log" 2>&1 &
echo $! > "$WORK/campaign.pid"
sleep 5
if ! kill -0 "$(cat "$WORK/campaign.pid")" 2> /dev/null; then
  echo "The campaign did not start:"; tail -20 "$WORK/results/console.log"; exit 1
fi
echo "############################################################"
echo "CAMPAIGN STARTED: plan $PLAN, $W simulations at the same time ($(date '+%a %d %b %H:%M'))."
echo "  - Keep this Ubuntu window open (you can minimise it) and the laptop plugged in and awake."
echo "  - Check progress any time:        bash progress.sh"
echo "  - If the laptop restarts:          open Ubuntu, cd to this folder, run the same command again."
echo "  - When everything is finished:    bash pack.sh"
echo "############################################################"
