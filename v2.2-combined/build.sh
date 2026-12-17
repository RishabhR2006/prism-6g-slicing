#!/bin/bash
# Build the simulator for the combined version (v2.2) inside WSL, in ~/prism_v22.
#
# Uses the ns-3-mmwave-oran sources already on this computer (the September 2026 v2 install), so
# nothing is downloaded. Older installs (~/ns-3-mmwave-oran for v1/v1.1, ~/prism_v2, ~/drytest)
# are only read, never changed.
#
# Usage inside WSL:   bash build.sh            (about 20-60 minutes the first time)
# Safe to run again: finished steps are skipped and only the PRISM program is rebuilt.
set -euo pipefail
SRC_NS3="${SRC_NS3:-$HOME/drytest/prism_v2/ns-3-mmwave-oran}"
WORK="${WORK:-$HOME/prism_v22}"
NS3="$WORK/ns-3-mmwave-oran"
CODE="$(cd "$(dirname "$0")/../v2-multi-cell/PRISM_v2" && pwd)"
JOBS="${JOBS:-4}"          # 4 parallel compilers fit in the 7 GB WSL memory of this laptop

mkdir -p "$WORK"
echo "[$(date '+%F %T')] build start (code: $CODE)"

if [ ! -f "$NS3/.prism_ns3_built" ]; then
  if [ ! -d "$NS3/src/mmwave" ]; then
    [ -d "$SRC_NS3/src/mmwave" ] || { echo "ns-3 sources not found at $SRC_NS3 (set SRC_NS3=...)"; exit 1; }
    echo "copying the ns-3 sources from $SRC_NS3 (without its build output)"
    mkdir -p "$NS3"
    tar -C "$SRC_NS3" -cf - --exclude=./build --exclude=./cmake-cache --exclude=./.prism_ns3_built \
        --exclude=./scratch/prism-slice . | tar -C "$NS3" -xf -
  fi
  cd "$NS3"
  echo "configuring ns-3"
  ./ns3 configure -G "Unix Makefiles" --build-profile=default --disable-examples --disable-tests \
      > "$WORK/configure.log" 2>&1 || { tail -30 "$WORK/configure.log"; echo "CONFIGURE FAILED"; exit 1; }
  echo "building ns-3 with $JOBS jobs (log: $WORK/build.log)"
  ./ns3 build -j "$JOBS" > "$WORK/build.log" 2>&1 || { tail -40 "$WORK/build.log"; echo "NS-3 BUILD FAILED"; exit 1; }
  touch "$NS3/.prism_ns3_built"
else
  echo "ns-3 already built in $NS3"
fi

echo "building the PRISM program from $CODE/ns3"
bash "$CODE/ns3/install.sh" "$NS3"
BIN=$(ls "$NS3"/build/scratch/prism-slice/*prism-slice-5g* | head -1)
{
  echo "PRISM v2.2 (combined) build"
  echo "date: $(date)"
  echo "ns-3 sources copied from: $SRC_NS3"
  echo "binary: $BIN"
  echo "binary sha256: $(sha256sum "$BIN" | cut -c1-16)"
  echo "ns-3 program sources sha256: $(cat "$CODE"/ns3/prism-slice/*.cc "$CODE"/ns3/prism-slice/*.h | sha256sum | cut -c1-16)"
} | tee "$WORK/build_fingerprint.txt"
echo "[$(date '+%F %T')] BUILD OK"
