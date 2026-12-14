#!/bin/bash
# After the campaign: write the report and copy the small result files of every run into
# v2.2-combined/runs/ (the same files v1.1 keeps on GitHub, plus frames.jsonl and run.json),
# so every number can be rechecked from the repository.
set -euo pipefail
WORK="${WORK:-$HOME/prism_v22}"
HERE="$(cd "$(dirname "$0")" && pwd)"
python3 "$HERE/../v2-multi-cell/PRISM_v2/orchestrator/combined_report.py" "$WORK/runs" --out "$HERE/COMBINED_RESULTS"
n=0
for d in "$WORK"/runs/*/*/seed*/; do
  rel="${d#"$WORK/runs/"}"
  mkdir -p "$HERE/runs/$rel"
  for f in meta.json totals.json orchestrator.json windows.jsonl frames.jsonl run.json; do
    [ -f "$d$f" ] && cp "$d$f" "$HERE/runs/$rel"
  done
  n=$((n + 1))
done
cp "$WORK/runs/plan.json" "$WORK/runs/campaign.log" "$HERE/runs/" 2> /dev/null || true
echo "copied $n runs to $HERE/runs ($(du -sh "$HERE/runs" | cut -f1)); report: $HERE/COMBINED_RESULTS.md"
