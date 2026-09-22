#!/bin/bash
# Copy a finished campaign (small result files only, not the multi-MB trace files) into the Windows
# project as reports/ns3_reference/, replacing what is there.
#   bash collect_results.sh /home/oran/prism_final
SRC=${1:-/home/oran/prism_final}
LC=${SRC}_lifecycle
DST=/mnt/c/Users/risha/Downloads/PRISM/reports/ns3_reference
if pgrep -f 'prism-slice-5g-default --policy' > /dev/null; then echo "simulations still running - finish first"; exit 1; fi
STAGE=$(mktemp -d)
for d in "$SRC"/*/*/seed*; do
  rel=${d#$SRC/}
  mkdir -p "$STAGE/runs/$rel"
  for f in windows.jsonl totals.json meta.json orchestrator.json; do [ -f "$d/$f" ] && cp "$d/$f" "$STAGE/runs/$rel/"; done
done
for r in runA runB; do
  mkdir -p "$STAGE/lifecycle/$r"
  for f in windows.jsonl totals.json meta.json orchestrator.json; do [ -f "$LC/$r/$f" ] && cp "$LC/$r/$f" "$STAGE/lifecycle/$r/"; done
done
cp "$SRC/campaign.txt" "$STAGE/campaign.txt" 2>/dev/null
rm -rf "$DST"; mkdir -p "$DST"; cp -r "$STAGE"/* "$DST"/; rm -rf "$STAGE"
echo "runs: $(find "$DST/runs" -name windows.jsonl | wc -l)   lifecycle: $(find "$DST/lifecycle" -name windows.jsonl | wc -l)   size: $(du -sh "$DST" | cut -f1)"
