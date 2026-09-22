#!/bin/bash
# Copy the PRISM slicing scenario into ns-3's scratch folder and build only that program.
# Usage (inside WSL): bash install.sh [ns3-root]
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
NS3="${1:-${NS3_ROOT:-$HOME/ns-3-mmwave-oran}}"
DEST="$NS3/scratch/prism-slice"
[ -d "$NS3/src/mmwave" ] || { echo "ns-3-mmwave-oran not found at $NS3 (pass the path as argument)"; exit 1; }

# speed patch for the 3GPP channel model (idempotent, backs up the originals)
python3 "$HERE/patches/apply_static_gain_cache.py" "$NS3"

mkdir -p "$DEST"
cp "$HERE"/prism-slice/*.h "$HERE"/prism-slice/*.cc "$DEST"/
chown -R --reference="$NS3/scratch" "$DEST" 2>/dev/null || true

cd "$NS3/cmake-cache"
# re-run cmake only when the scratch target is not known yet (re-running it triggers a full rebuild)
if ! grep -q "scratch_prism-slice_prism-slice-5g" Makefile 2>/dev/null; then
  cmake . > /dev/null
fi
# A failed build must fail loudly: an old binary left in build/ would otherwise be reported as
# success and silently run the previous code.
BUILD_OK=1
cmake --build . -j"$(nproc)" --target scratch_prism-slice_prism-slice-5g > /tmp/prism_build.log 2>&1 || BUILD_OK=0
tail -3 /tmp/prism_build.log
if [ "$BUILD_OK" -ne 1 ]; then
  grep -E -A4 "error|Error" /tmp/prism_build.log | head -80 || true
  echo "BUILD FAILED (full log: /tmp/prism_build.log)"
  exit 1
fi
BIN=$(ls "$NS3"/build/scratch/prism-slice/*prism-slice-5g* 2>/dev/null | head -1)
if [ -z "$BIN" ] || [ "$BIN" -ot "$DEST/slice-aware-mac-scheduler.cc" ]; then
  echo "BUILD FAILED: binary missing or older than the sources"
  exit 1
fi
echo "BINARY $BIN"
