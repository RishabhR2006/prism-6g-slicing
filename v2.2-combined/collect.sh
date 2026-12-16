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
  # v2.2 AI: the online KPI log is the training data (compressed; every single-cell orchestrated run)
  [ -f "${d}kpi_log.jsonl" ] && gzip -c "${d}kpi_log.jsonl" > "$HERE/runs/${rel}kpi_log.jsonl.gz"
  n=$((n + 1))
done
cp "$WORK"/runs/plan*.json "$WORK/runs/campaign.log" "$HERE/runs/" 2> /dev/null || true
if ls "$WORK"/runs/*/ai_nr2/seed* > /dev/null 2>&1; then
  python3 "$HERE/../v2-multi-cell/PRISM_v2/orchestrator/ai_report.py" --root "$WORK/runs" --out "$HERE/AI_RESULTS.md" > /dev/null
  echo "AI report: $HERE/AI_RESULTS.md"
fi
if ls "$WORK"/runs/*/reactive_nr2/seed* > /dev/null 2>&1; then
  python3 "$HERE/../v2-multi-cell/PRISM_v2/orchestrator/ai_reactive_report.py" --root "$WORK/runs" \
    --out "$HERE/AI_REACTIVE_RESULTS.md" > /dev/null
  echo "AI vs reactive report: $HERE/AI_REACTIVE_RESULTS.md"
fi
if ls "$WORK"/runs/*/orch_um_nr2/seed* > /dev/null 2>&1 || ls "$WORK"/runs/*/orch_nr3/seed2* > /dev/null 2>&1; then
  python3 "$HERE/../v2-multi-cell/PRISM_v2/orchestrator/gap4_report.py" --root "$WORK/runs" \
    --out "$HERE/GAP4_RESULTS.md" > /dev/null
  echo "gap 4 report: $HERE/GAP4_RESULTS.md"
fi
echo "copied $n runs to $HERE/runs ($(du -sh "$HERE/runs" | cut -f1)); report: $HERE/COMBINED_RESULTS.md"
