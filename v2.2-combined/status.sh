#!/bin/bash
# Progress of the v2.2 combined campaign.
WORK="${WORK:-$HOME/prism_v22}"
R="$WORK/runs"
if [ -f "$WORK/campaign.pid" ] && kill -0 "$(cat "$WORK/campaign.pid")" 2> /dev/null; then
  echo "RUNNING (pid $(cat "$WORK/campaign.pid")), simulations active: $(pgrep -fc 'prism-slice-5g')"
else
  echo "not running"
fi
for pf in "$R"/plan*.json; do
  [ -f "$pf" ] && python3 -c "import json;p=json.load(open('$pf'));print('plan', p['plan'], '-', len(p['jobs']), 'runs, started', p['started'])"
done
echo "finished runs: $(ls "$R"/*/*/seed*/run.json 2> /dev/null | wc -l)"
tail -5 "$R/campaign.log" 2> /dev/null
free -m | awk 'NR==2 {printf "memory: %d MB used of %d MB\n", $3, $2}'
