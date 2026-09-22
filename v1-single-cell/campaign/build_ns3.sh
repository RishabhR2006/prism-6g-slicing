#!/bin/bash
# Copy the project's ns-3 module and orchestrator into WSL, rebuild prism-slice-5g, and print the
# binary's timestamp, sha256 and the scheduler options it exposes.
# Run from Windows:  wsl -d Ubuntu-22.04 -- bash /mnt/c/Users/risha/Downloads/PRISM/campaign/build_ns3.sh
set -e
PROJECT=/mnt/c/Users/risha/Downloads/PRISM
WORK=/home/oran/slice-ml-env
NS3=/home/oran/ns-3-mmwave-oran
mkdir -p "$WORK"
cd "$PROJECT"
tar cf - --exclude=__pycache__ ns3 orchestrator | (cd "$WORK" && tar xf -)
cd "$WORK"
bash ns3/install.sh "$NS3"
B=$NS3/build/scratch/prism-slice/ns3.38.rc1-prism-slice-5g-default
echo "--- compiled: $(grep -c 'Building CXX' /tmp/prism_build.log) source file(s)"
ls -l --time-style=+'%F %T' "$B"
echo "sha256 $(sha256sum "$B" | cut -c1-16)"
"$B" --PrintAttributes=ns3::SliceAwareMacScheduler 2>&1 | grep -E "DelayCritical|UplinkFirst" | sed 's/^ *//' | grep -- "--ns3"
