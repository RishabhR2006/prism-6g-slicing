#!/bin/bash
# docs/GAPS_AND_FIXES.md gap 1: peak memory of the 3-cell scenario, measured on short runs
# (10 s of simulated time) with v1's 4 MB and v2's 384 kB RLC transmit buffers, one at a time.
# Run on 16 Dec 2026 (GAPS_1_2_RESULTS.md). Inside WSL:  bash gap1_memory.sh      (about 1-2 hours; needs GNU time)
set -euo pipefail
WORK="${WORK:-$HOME/prism_v22}"
NS3="$WORK/ns-3-mmwave-oran"
BIN=$(ls "$NS3"/build/scratch/prism-slice/*prism-slice-5g* | head -1)
OUT="$WORK/gap1_memory"
[ -x /usr/bin/time ] || { echo "GNU time is missing: sudo apt install time"; exit 1; }
mkdir -p "$OUT"
for kb in 4096 384; do
  d="$OUT/buffer$kb"
  rm -rf "$d" && mkdir -p "$d"
  echo "[$(date '+%T')] 3 cells, 10 s, RLC buffer $kb kB"
  rc=0
  /usr/bin/time -f "%M %e" -o "$d/time.txt" "$BIN" --policy=shared --scenario=stress --simTime=10 \
    --nCells=3 --bufferKb=$kb --outDir="$d" > "$d/stdout.txt" 2> "$d/stderr.txt" || rc=$?
  # GNU time puts "Command exited with non-zero status N" / "Command terminated by signal N" (e.g. 9
  # when the kernel stops it for lack of memory) before the numbers: read the last line only
  read -r peak secs < <(tail -n 1 "$d/time.txt")
  note=$(grep -m1 "^Command" "$d/time.txt" || true)
  echo "  exit $rc${note:+ ($note)}; peak memory $((peak / 1024)) MB, $(printf '%.0f' "$secs") s wall, output files $(du -sh "$d" | cut -f1)"
  ls -S "$d" | head -5 | sed 's/^/    largest: /'
done
