#!/bin/bash
# PRISM v2 - one-time setup on this computer (about 30-60 minutes).
# Run it inside the Ubuntu (WSL) window, from this folder:   bash setup.sh
#
# What it does (everything goes into ~/prism_v2; your existing ns-3 / ns-O-RAN is never touched):
#   1 checks this computer (Linux, memory, disk, Python)
#   2 checks the build tools; installs missing ones with apt (asks for your Linux password ONLY if
#     something is actually missing - with ns-O-RAN installed, usually nothing is)
#   3 copies the PRISM v2 code to ~/prism_v2/PRISM_v2 and checks every file against MANIFEST.sha256
#   4 unpacks the exact ns-3 version PRISM was built with (ns3_oran_sources.zip)
#   5 e2sim (O-RAN library ns-3 needs): reuses yours if installed, otherwise builds it
#   6 builds ns-3 (the long step)
#   7 builds the PRISM v2 simulation program
#   8 runs the PRISM tests (orchestrator rules, control loop, 3-cell control loop)
#   9 writes a fingerprint of this installation (included in the results you send back)
# Safe to run again: finished steps are skipped.
set -uo pipefail
FRIEND="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PKG="$(cd "$FRIEND/../.." && pwd)"            # the PRISM_OtherLaptop folder
WORK="$HOME/prism_v2"
NS3="$WORK/ns-3-mmwave-oran"
CODE="$WORK/PRISM_v2"
mkdir -p "$WORK"
LOG="$WORK/setup.log"
exec > >(tee -a "$LOG") 2>&1

step() { echo; echo "==== STEP $1 of 9: $2   ($(date +%T))"; }
fail() {
  echo
  echo "############################################################"
  echo "SETUP STOPPED: $1"
  echo "Full log: $LOG"
  echo "See HOW_TO_RUN.txt, part 'IF SOMETHING GOES WRONG'."
  echo "############################################################"
  exit 1
}

echo "PRISM v2 setup started $(date)"
echo "package folder: $PKG"

# ---------------------------------------------------------------- 1
step 1 "checking this computer"
[ "$(uname -s)" = "Linux" ] || fail "this must run inside the Ubuntu (WSL) window, not in PowerShell/cmd"
[ -f "$PKG/ns3_oran_sources.zip" ] || fail "ns3_oran_sources.zip not found in $PKG (keep the PRISM_OtherLaptop folder complete)"
[ -f "$PKG/PRISM_v2/MANIFEST.sha256" ] || fail "PRISM_v2/MANIFEST.sha256 missing - the folder is incomplete"
. /etc/os-release 2>/dev/null
echo "system: ${PRETTY_NAME:-unknown}"
case "${VERSION_ID:-}" in 20.04|22.04|24.04) ;; *) echo "WARNING: tested on Ubuntu 22.04; ${PRETTY_NAME:-this system} may still work" ;; esac
THREADS=$(nproc)
MEM_GB=$(awk '/MemTotal/ {printf "%d", $2/1024/1024}' /proc/meminfo)
DISK_GB=$(df -Pk "$HOME" | awk 'NR==2 {printf "%d", $4/1024/1024}')
echo "CPU threads: $THREADS   memory visible to Linux: ${MEM_GB} GB   free disk: ${DISK_GB} GB"
[ "$DISK_GB" -ge 25 ] || fail "only ${DISK_GB} GB free disk space in Linux; at least 25 GB are needed"
if [ "$MEM_GB" -lt 10 ]; then
  echo "WARNING: Linux sees only ${MEM_GB} GB of memory. Give WSL more memory (HOW_TO_RUN.txt, part B) for a faster campaign."
fi
command -v python3 > /dev/null || fail "python3 is not installed (sudo apt-get install python3)"
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' || fail "Python 3.8 or newer is needed"

# ---------------------------------------------------------------- 2
step 2 "build tools"
# e2sim (and therefore libsctp-dev) is only needed when this computer does not have e2sim yet
HAVE_E2SIM=no
if dpkg -s e2sim-dev > /dev/null 2>&1 || [ -f /usr/local/include/e2sim/e2sim.hpp ]; then HAVE_E2SIM=yes; fi
MISSING=""
for c in g++ make cmake python3; do command -v "$c" > /dev/null || MISSING="$MISSING $c"; done
[ "$HAVE_E2SIM" = no ] && ! dpkg -s libsctp-dev > /dev/null 2>&1 && MISSING="$MISSING libsctp-dev"
if [ -z "$MISSING" ]; then
  echo "all build tools present (no installation needed)"
else
  PKGS="build-essential cmake python3"
  [ "$HAVE_E2SIM" = no ] && PKGS="$PKGS libsctp-dev"
  echo "missing:$MISSING - installing: $PKGS"
  if sudo -n true 2> /dev/null; then
    SUDO="sudo"
  elif [ -t 0 ]; then
    echo "Ubuntu will now ask for YOUR LINUX PASSWORD (typing shows nothing on screen)."
    SUDO="sudo"
  else
    fail "these packages are missing:$MISSING
       Open an Ubuntu window and run this once, then start setup.sh again:
           sudo apt-get update && sudo apt-get install -y $PKGS"
  fi
  $SUDO apt-get update && $SUDO apt-get install -y $PKGS \
    || fail "could not install the build tools with apt (check the internet connection and your password)"
fi
GXX=$(g++ -dumpversion | cut -d. -f1)
[ "$GXX" -ge 9 ] || fail "g++ $GXX is too old (9 or newer needed)"
CMV=$(cmake --version | head -1 | grep -oE '[0-9]+\.[0-9]+' | head -1)
python3 -c "import sys; a,b=map(int,'$CMV'.split('.')); sys.exit(0 if (a,b)>=(3,13) else 1)" || fail "cmake $CMV is too old (3.13 or newer needed)"
echo "g++ $(g++ -dumpversion), cmake $CMV, $(python3 --version)"

# ---------------------------------------------------------------- 3
step 3 "copying the PRISM v2 code to $CODE"
rm -rf "$CODE.new"
cp -r "$PKG/PRISM_v2" "$CODE.new" || fail "could not copy $PKG/PRISM_v2"
# undo Windows line endings in case a copy tool added them
find "$CODE.new" -type f \( -name '*.sh' -o -name '*.py' -o -name '*.cc' -o -name '*.h' -o -name '*.json' -o -name '*.sha256' \) -exec sed -i 's/\r$//' {} +
( cd "$CODE.new" && sha256sum --quiet -c MANIFEST.sha256 ) || fail "some PRISM v2 files differ from MANIFEST.sha256 (damaged or edited copy) - get a fresh copy of the folder"
rm -rf "$CODE" && mv "$CODE.new" "$CODE"
echo "$PKG" > "$WORK/package_path"
echo "code copied and verified ($(wc -l < "$CODE/MANIFEST.sha256") files)"

# ---------------------------------------------------------------- 4
step 4 "unpacking ns-3 (ns-3-mmwave-oran, the exact version PRISM uses)"
if [ -f "$NS3/.prism_sources_ok" ]; then
  echo "already unpacked"
else
  rm -rf "$NS3"
  python3 - "$PKG/ns3_oran_sources.zip" "$WORK" <<'PY' || fail "could not unpack ns3_oran_sources.zip"
import os, sys, zipfile
z = zipfile.ZipFile(sys.argv[1])
names = [n for n in z.namelist() if n.startswith("ns-3-mmwave-oran/")]
z.extractall(sys.argv[2], names)
for i in z.infolist():            # keep the executable bits recorded in the zip
    if i.filename in names and not i.is_dir():
        mode = (i.external_attr >> 16) & 0o777
        if mode:
            os.chmod(os.path.join(sys.argv[2], i.filename), mode)
print("unpacked", len(names), "files")
PY
  touch "$NS3/.prism_sources_ok"
fi

# ---------------------------------------------------------------- 5
step 5 "e2sim (O-RAN library needed to build ns-3-mmwave-oran)"
if dpkg -s e2sim-dev > /dev/null 2>&1 || [ -f /usr/local/include/e2sim/e2sim.hpp ]; then
  echo "e2sim is already installed on this computer (e.g. by your ns-O-RAN) - reusing it, not changing it"
else
  echo "e2sim not found - building it from the included sources (asks for your Linux password to install it)"
  [ -t 0 ] || sudo -n true 2> /dev/null || fail "e2sim has to be installed, which needs your password.
       Run setup.sh in a normal Ubuntu window (not through a script) and try again."
  rm -rf "$WORK/oran-e2sim"
  python3 - "$PKG/ns3_oran_sources.zip" "$WORK" <<'PY' || fail "could not unpack oran-e2sim"
import os, sys, zipfile
z = zipfile.ZipFile(sys.argv[1])
names = [n for n in z.namelist() if n.startswith("oran-e2sim/")]
z.extractall(sys.argv[2], names)
for i in z.infolist():
    if i.filename in names and not i.is_dir():
        mode = (i.external_attr >> 16) & 0o777
        if mode:
            os.chmod(os.path.join(sys.argv[2], i.filename), mode)
PY
  ( cd "$WORK/oran-e2sim/e2sim" && bash build_e2sim.sh 2 ) || fail "e2sim build failed"
  [ -f /usr/local/include/e2sim/e2sim.hpp ] || fail "e2sim did not install its headers"
fi

# ---------------------------------------------------------------- 6
step 6 "building ns-3 (20-60 minutes; the screen shows percentages)"
# parallel compile jobs limited by memory: some ns-3 files need ~1.5 GB each to compile
JOBS=$(( MEM_GB * 10 / 20 )); [ "$JOBS" -lt 1 ] && JOBS=1; [ "$JOBS" -gt "$THREADS" ] && JOBS=$THREADS
if [ -f "$NS3/.prism_ns3_built" ]; then
  echo "already built"
else
  cd "$NS3" || fail "ns-3 folder missing"
  ./ns3 configure -G "Unix Makefiles" --build-profile=default --disable-examples --disable-tests > "$WORK/configure.log" 2>&1 \
    || { tail -30 "$WORK/configure.log"; fail "ns-3 configure failed (log: $WORK/configure.log)"; }
  grep -q "oran-interface" "$WORK/configure.log" || echo "note: check $WORK/configure.log for the oran-interface module"
  echo "compiling with $JOBS parallel jobs..."
  ./ns3 build -j "$JOBS" 2>&1 | tee "$WORK/build.log" | grep -E '^\[ *[0-9]+%\]' | awk 'NR % 50 == 0' ; st=${PIPESTATUS[0]}
  [ "$st" -eq 0 ] || { tail -40 "$WORK/build.log"; fail "ns-3 build failed (log: $WORK/build.log)"; }
  touch "$NS3/.prism_ns3_built"
fi

# ---------------------------------------------------------------- 7
step 7 "building the PRISM v2 simulation program"
bash "$CODE/ns3/install.sh" "$NS3" || fail "PRISM v2 program did not build"
BIN=$(ls "$NS3"/build/scratch/prism-slice/*prism-slice-5g* 2>/dev/null | head -1)
[ -x "$BIN" ] || fail "PRISM v2 program not found after the build"
"$BIN" --PrintHelp > /dev/null 2>&1 || true
"$BIN" --PrintAttributes=ns3::SliceAwareMacScheduler 2>&1 | grep -q "UplinkFirstSymbol" || fail "PRISM v2 program does not start correctly"

# ---------------------------------------------------------------- 8
step 8 "PRISM tests"
cd "$CODE/orchestrator" || fail "code folder missing"
python3 -m unittest -q test_slice_priorities > "$WORK/test.log" 2>&1 || { cat "$WORK/test.log"; fail "orchestrator rule tests failed"; }
echo "orchestrator rule tests: $(grep -oE 'Ran [0-9]+ tests' "$WORK/test.log") - OK"
python3 test_mutation_check.py > "$WORK/test_mutation.log" 2>&1 && grep -q "^PASS" "$WORK/test_mutation.log" \
  || { cat "$WORK/test_mutation.log"; fail "mutation check failed"; }
echo "mutation check (tests catch broken allocators): OK"
python3 test_ns3_bridge.py > "$WORK/test_bridge.log" 2>&1 && tail -1 "$WORK/test_bridge.log" | grep -q PASS \
  || { tail -20 "$WORK/test_bridge.log"; fail "single-cell control-loop test failed"; }
echo "single-cell control loop, 120 s timeline: PASS"
python3 test_multicell_bridge.py > "$WORK/test_multicell.log" 2>&1 && tail -1 "$WORK/test_multicell.log" | grep -q PASS \
  || { tail -20 "$WORK/test_multicell.log"; fail "3-cell control-loop test failed"; }
echo "3-cell control loop, 120 s timeline: PASS"

# ---------------------------------------------------------------- 9
step 9 "fingerprint"
{
  echo "PRISM v2 installation fingerprint"
  echo "date: $(date)"
  echo "host: $(hostname)"
  echo "system: ${PRETTY_NAME:-unknown} / $(uname -r)"
  echo "cpu: $(lscpu | awk -F: '/Model name/ {gsub(/^ +/, "", $2); print $2; exit}')"
  echo "threads: $THREADS   cores: $(lscpu -p=core 2>/dev/null | grep -v '^#' | sort -u | wc -l)   memory GB: $MEM_GB"
  echo "g++: $(g++ -dumpversion)   cmake: $CMV   $(python3 --version)"
  echo "e2sim: $(dpkg -s e2sim-dev 2>/dev/null | awk '/Version/ {print $2}')"
  echo "binary: $BIN"
  echo "binary sha256: $(sha256sum "$BIN" | cut -c1-16)"
  echo "code manifest sha256: $(sha256sum "$CODE/MANIFEST.sha256" | cut -c1-16)"
} > "$WORK/fingerprint.txt"
cat "$WORK/fingerprint.txt"

echo
echo "############################################################"
echo "SETUP COMPLETE.  Next:   bash selftest.sh"
echo "############################################################"
