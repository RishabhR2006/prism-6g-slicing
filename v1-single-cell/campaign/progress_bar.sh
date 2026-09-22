#!/bin/bash
# Live progress bars for the runs in a directory, refreshed every 10 s (Ctrl+C to stop).
#   bash progress_bar.sh /home/oran/prism_ultest 45
ROOT=${1:-/home/oran/prism_ultest}; T=${2:-45}; W=40
while true; do
  clear
  echo "PRISM ns-3 runs in $ROOT   $(date +%T)   (refreshes every 10 s, Ctrl+C to stop)"
  echo
  total=0; n=0; rate_sum=0
  for f in $(find "$ROOT" -name ns3_stderr.txt | sort); do
    d=$(dirname "$f"); name=${d#$ROOT/}; name=${name%/seed1}; [ "$name" = "$d" ] && name=$(basename "$d")
    line=$(grep 'sim_s=' "$f" | tail -1)
    sim=$(echo "$line" | grep -o 'sim_s=[0-9.]*' | cut -d= -f2); sim=${sim:-0}
    wall=$(echo "$line" | grep -o 'wall_s=[0-9.]*' | cut -d= -f2); wall=${wall:-0}
    [ -f "$d/windows.jsonl" ] && sim=$T
    pct=$(awk -v s="$sim" -v t="$T" 'BEGIN{p=100*s/t; if(p>100)p=100; printf "%d", p}')
    fill=$((pct * W / 100))
    bar=$(printf "%${fill}s" | tr ' ' '#')$(printf "%$((W - fill))s" | tr ' ' '.')
    eta=$(awk -v s="$sim" -v w="$wall" -v t="$T" 'BEGIN{ if(s>0 && s<t) printf "%3.0f min left", (t-s)*(w/s)/60; else if (s>=t) print "done"; else print "starting" }')
    printf "  %-32s [%s] %3d%%  %s\n" "$name" "$bar" "$pct" "$eta"
    total=$((total + pct)); n=$((n + 1))
  done
  [ $n -gt 0 ] && echo && echo "  overall: $((total / n))%"
  sleep 10
done
