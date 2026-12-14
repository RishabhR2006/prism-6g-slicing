#!/bin/bash
# Stop the v2.2 combined campaign started by run.sh (only that campaign and its simulations).
# Finished runs are kept; run.sh with the same plan continues later.
WORK="${WORK:-$HOME/prism_v22}"
PID=$(cat "$WORK/campaign.pid" 2> /dev/null)
if [ -z "$PID" ] || ! kill -0 "$PID" 2> /dev/null; then echo "no campaign running"; exit 0; fi
pkill -TERM -P "$PID" 2> /dev/null      # the worker processes
kill -TERM "$PID"
sleep 3
pkill -TERM -f "$WORK/ns-3-mmwave-oran/build/scratch/prism-slice/" 2> /dev/null   # their simulations
echo "stopped (unfinished runs will start again from the beginning next time)"
