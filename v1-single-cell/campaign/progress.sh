#!/bin/bash
# Progress of every run under a campaign directory (and its _lifecycle sibling).
#   bash progress.sh /home/oran/prism_final
ROOT=${1:-/home/oran/prism_final}
date "+%F %T"
echo "ns-3 processes: $(pgrep -c -f 'prism-slice-5g-default --policy')   load: $(cut -d' ' -f1-3 /proc/loadavg)"
for f in $(find "$ROOT" "${ROOT}_lifecycle" -name ns3_stderr.txt 2>/dev/null | sort); do
  d=$(dirname "$f"); name=${d#/home/oran/}
  sim=$(grep -o 'sim_s=[0-9.]*' "$f" | tail -1 | cut -d= -f2)
  case "$name" in *lifecycle*) T=48;; *) T=120;; esac
  st=""; [ -f "$d/windows.jsonl" ] && st=DONE && sim=$T
  printf "  %-48s %7s / %-4s %s\n" "$name" "${sim:-0}" "$T" "$st"
done
tail -3 "$ROOT/campaign.txt" 2>/dev/null
