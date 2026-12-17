#!/bin/bash
# Optional first check of the AI in the real simulator, before ai_collect (inside WSL):
# two 10 s simulations (about 20-40 minutes), one with randomised decisions and one with the trained
# policy. Passes if ns-3 applies exactly the URLLC back-off the AI sent, every period, and the rules
# and the AI ran without violations or faults.
#   bash ai_smoke.sh
set -euo pipefail
WORK="${WORK:-$HOME/prism_v22}"
NS3="$WORK/ns-3-mmwave-oran"
SRC="$(cd "$(dirname "$0")/../v2-multi-cell/PRISM_v2" && pwd)"
for f in "$SRC"/ns3/prism-slice/*; do
  cmp -s "$f" "$NS3/scratch/prism-slice/$(basename "$f")" \
    || { echo "The simulator sources changed since the build ($(basename "$f")): run  bash build.sh  again."; exit 1; }
done
OUT="$WORK/smoke"
rm -rf "$OUT" && mkdir -p "$OUT"
cd "$SRC/orchestrator"
for mode in explore ai; do
  echo "[$(date '+%T')] 10 s run, AI mode $mode"
  NS3_ROOT="$NS3" python3 -B ns3_bridge.py --policy orch --cells 1 --scenario in_contract --seed 999 \
    --simTime 10 --ai "$mode" --out "$OUT/$mode" -- --bufferKb=384 > "$OUT/$mode.log" 2>&1 \
    || { tail -20 "$OUT/$mode.log"; echo "run failed"; exit 1; }
done
python3 -B -m prism_ai.smoke_check "$OUT/explore" "$OUT/ai"
