#!/bin/bash
date "+checked at %T"
echo "== every running simulation: PID, real executable, CPU time, policy/scenario, ns-3 progress =="
for p in $(pgrep -f "prism-slice-5g-default --policy"); do
  exe=$(readlink /proc/$p/exe)
  args=$(tr '\0' ' ' < /proc/$p/cmdline)
  pol=$(echo "$args" | grep -o 'policy=[a-z]*' | cut -d= -f2)
  sc=$(echo "$args" | grep -o 'scenario=[a-z_]*' | cut -d= -f2)
  st=$(echo "$args" | grep -o 'simTime=[0-9.]*' | cut -d= -f2)
  out=$(echo "$args" | grep -o 'outDir=[^ ]*' | cut -d= -f2)
  prog=$(grep -o 'sim_s=[0-9.]*' "$out/ns3_stderr.txt" 2>/dev/null | tail -1)
  printf "PID %-5s cpu %-8s %-8s %-11s %s/%-5s  exe=%s\n" "$p" "$(ps -o time= -p $p | tr -d ' ')" \
    "$pol" "$sc" "${prog#sim_s=}" "$st" "$(basename $exe)"
done
echo
echo "== trace output from ALL of them growing over 10 s =="
declare -A s1
for p in $(pgrep -f "prism-slice-5g-default --policy"); do
  out=$(tr '\0' ' ' < /proc/$p/cmdline | grep -o 'outDir=[^ ]*' | cut -d= -f2)
  s1[$p]=$(stat -c %s "$out/X2Stats.txt")
done
sleep 10
for p in $(pgrep -f "prism-slice-5g-default --policy"); do
  out=$(tr '\0' ' ' < /proc/$p/cmdline | grep -o 'outDir=[^ ]*' | cut -d= -f2)
  s2=$(stat -c %s "$out/X2Stats.txt")
  printf "  %-55s X2Stats +%s bytes\n" "${out#/home/oran/}" "$((s2 - ${s1[$p]}))"
done
echo
echo "binary: $(ls -l --time-style=+'%F %T' /home/oran/ns-3-mmwave-oran/build/scratch/prism-slice/ns3.38.rc1-prism-slice-5g-default | awk '{print $6, $7, $5" bytes"}'), ns-3 libraries linked: $(ldd /home/oran/ns-3-mmwave-oran/build/scratch/prism-slice/ns3.38.rc1-prism-slice-5g-default | grep -c libns3)"
