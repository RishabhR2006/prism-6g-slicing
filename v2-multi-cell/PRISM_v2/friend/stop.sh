#!/bin/bash
# PRISM v2 - stop the campaign (for example before shutting the laptop down on purpose).
# Finished runs are kept; runs that were in progress start again from 0 s when you run run.sh again.
NS3BIN="$HOME/prism_v2/ns-3-mmwave-oran/build/scratch/prism-slice"
if ! pgrep -f "friend/campaign.py" > /dev/null && ! pgrep -f "$NS3BIN" > /dev/null; then
  echo "No PRISM v2 campaign is running."; exit 0
fi
pkill -f "friend/campaign.py"
sleep 2
pkill -f "$NS3BIN"
sleep 2
pgrep -f "$NS3BIN" > /dev/null && pkill -9 -f "$NS3BIN"
echo "Campaign stopped. Continue later with the same command you started it with (e.g. bash run.sh full)."
