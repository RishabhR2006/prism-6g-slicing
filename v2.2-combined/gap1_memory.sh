#!/bin/bash
# docs/GAPS_AND_FIXES.md gap 1: peak memory of the 3-cell scenario with v1's 4 MB and v2's 384 kB RLC
# transmit buffers (stress, 51 UEs, shared scheduler, seed 1). Inside WSL; needs GNU time.
#   bash gap1_memory.sh        short runs (10 s of simulated time), one at a time, in ~/prism_v22/gap1_memory.
#                              Run on 16 Dec 2026 (GAPS_1_2_RESULTS.md): they end before the flash crowd
#                              (40 s), so they cover the quiet phase only. About 3 hours.
#   bash gap1_memory.sh full   the whole 120 s storyline, both buffers at the same time, in
#                              ~/prism_v22/gap1_full; memory recorded every 5 minutes (rss.txt). If memory
#                              runs short, Linux stops these two runs first (oom_score_adj 1000), not other
#                              simulations. Tried 17-18 Dec 2026 and stopped after 4 hours at the owner's
#                              request (reached 5.5 of 120 s, ~310 MB): alone on this laptop it needs about
#                              20-30 hours; next to 8 other simulations it runs about 4-5 times slower.
set -euo pipefail
MODE="${1:-short}"
WORK="${WORK:-$HOME/prism_v22}"
NS3="$WORK/ns-3-mmwave-oran"
BIN=$(ls "$NS3"/build/scratch/prism-slice/*prism-slice-5g* | head -1)
case "$MODE" in
  short) SIM=10;  OUT="$WORK/gap1_memory" ;;
  full)  SIM=120; OUT="$WORK/gap1_full" ;;
  *) echo "usage: bash gap1_memory.sh [short|full]"; exit 1 ;;
esac
[ -x /usr/bin/time ] || { echo "GNU time is missing: sudo apt install time"; exit 1; }
mkdir -p "$OUT"

LAST=""
start() {  # $1 = buffer size in kB: starts one simulation in the background; its time pid goes to LAST
  local kb=$1 d="$OUT/buffer$1"
  rm -rf "$d" && mkdir -p "$d"
  echo "[$(date '+%F %T')] 3 cells, $SIM s, RLC buffer $kb kB"
  /usr/bin/time -f "%M %e" -o "$d/time.txt" "$BIN" --policy=shared --scenario=stress --simTime=$SIM \
    --nCells=3 --bufferKb=$kb --outDir="$d" > "$d/stdout.txt" 2> "$d/stderr.txt" &
  LAST=$!
}

report() {  # $1 = buffer size in kB, $2 = exit code
  local d="$OUT/buffer$1" peak="" secs="" note
  # GNU time puts "Command exited with non-zero status N" / "Command terminated by signal N" (e.g. 9
  # when the kernel stops it for lack of memory) before the numbers: read the last line only
  read -r peak secs < <(tail -n 1 "$d/time.txt" 2> /dev/null) || true
  note=$(grep -m1 "^Command" "$d/time.txt" 2> /dev/null || true)
  echo "[$(date '+%F %T')] buffer $1 kB: exit $2${note:+ ($note)}; peak memory $(( ${peak:-0} / 1024 )) MB," \
    "$(printf '%.0f' "${secs:-0}") s wall, output files $(du -sh "$d" | cut -f1)"
  ls -S "$d" | head -5 | sed 's/^/    largest: /'
}

if [ "$MODE" = short ]; then
  for kb in 4096 384; do
    start $kb; rc=0; wait "$LAST" || rc=$?; report $kb $rc
  done
  exit 0
fi

# full: both at once; these processes (and their children) are the first the kernel stops if memory runs out
echo 1000 > /proc/self/oom_score_adj || echo "note: could not raise oom_score_adj"
echo "oom_score_adj $(cat /proc/self/oom_score_adj)"
declare -A TP
for kb in 4096 384; do start $kb; TP[$kb]=$LAST; done
sleep 30
while :; do
  alive=0
  for kb in 4096 384; do
    d="$OUT/buffer$kb"; tp=${TP[$kb]}
    kill -0 "$tp" 2> /dev/null || continue
    alive=1
    sp=$(pgrep -P "$tp" 2> /dev/null | head -1 || true)
    [ -n "$sp" ] || continue
    rss=$(awk '/^VmRSS/{print $2}' "/proc/$sp/status" 2> /dev/null || true)
    hwm=$(awk '/^VmHWM/{print $2}' "/proc/$sp/status" 2> /dev/null || true)
    sim=$(grep -o 'sim_s=[0-9.]*' "$d/stderr.txt" 2> /dev/null | tail -1 | cut -d= -f2 || true)
    echo "$(date '+%F %T') sim_s=${sim:-0} rss_kb=${rss:-?} peak_kb=${hwm:-?}" >> "$d/rss.txt"
  done
  [ "$alive" = 1 ] || break
  sleep "${SAMPLE:-300}"
done
for kb in 4096 384; do rc=0; wait "${TP[$kb]}" || rc=$?; report $kb $rc; done
