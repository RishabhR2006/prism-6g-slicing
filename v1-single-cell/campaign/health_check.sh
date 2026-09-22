#!/bin/bash
# Integrity checks for a running or finished campaign.
#   bash health_check.sh /home/oran/prism_final
# 1. every running ns-3 process executes the current binary
# 2. no ns-3 warnings/errors in any run
# 3. eMBB-1 RLC acknowledged-mode deadlock check: how many of the 8 eMBB-1 UEs (IMSI 3-10) have a
#    full 4 MB transmit buffer. Brief 1-2/8 at the flash-crowd peak (~70 s) that drain again is normal
#    queueing; staying at 6-8/8 after the peak is the deadlock (see reports/SCHEDULER_FIXES.md, defect 4).
ROOT=${1:-/home/oran/prism_final}
BIN=/home/oran/ns-3-mmwave-oran/build/scratch/prism-slice/ns3.38.rc1-prism-slice-5g-default
INO=$(stat -c %i "$BIN")
echo "== running processes on current binary (inode $INO)"
for p in $(pgrep -f 'prism-slice-5g-default --policy'); do
  o=$(tr '\0' ' ' < /proc/$p/cmdline | grep -o 'outDir=[^ ]*' | sed 's|outDir=/home/oran/||')
  i=$(stat -L -c %i /proc/$p/exe 2>/dev/null)
  printf "  %-48s %s\n" "$o" "$([ "$i" = "$INO" ] && echo OK || echo DIFFERENT-BINARY)"
done
echo "== ns-3 warnings/errors"
bad=0
for f in $(find "$ROOT" "${ROOT}_lifecycle" -name ns3_stderr.txt 2>/dev/null); do
  n=$(grep -v -e '^progress' -e '^PRISM slice scenario' "$f" | wc -l)
  if [ "$n" -gt 0 ]; then bad=1; echo "  ${f#/home/oran/}: $n line(s)"; grep -v -e '^progress' -e '^PRISM slice scenario' "$f" | head -3; fi
done
[ $bad = 0 ] && echo "  none"
echo "== eMBB-1 UEs with a full RLC buffer (of 8) at t = 52 60 70 80 90 100 110"
for d in $(find "$ROOT" -mindepth 3 -maxdepth 3 -type d -name 'seed*' | sort); do
  f=$d/RlcAmBufferSize.txt
  [ -f "$f" ] || continue
  printf "  %-36s" "${d#$ROOT/}"
  for t in 52 60 70 80 90 100 110; do
    awk -v t=$t 'BEGIN{n=-1} $1>=t && $1<t+0.05 && $2==$3 && $3+0>=3 && $3+0<=10 {v[$3]=$5; n=0}
      END{ if(n<0){printf " t%s:-", t; exit} c=0; for(k in v) if(v[k]>=4000000) c++; printf " t%s:%d", t, c }' "$f"
  done
  echo
done
