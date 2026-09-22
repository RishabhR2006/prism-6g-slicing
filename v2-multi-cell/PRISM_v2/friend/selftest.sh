#!/bin/bash
# PRISM v2 - self-test (about 1-3 hours). Run after setup.sh:   bash selftest.sh
# Part 1: every configuration at full size (3 cells, 51 UEs) for 3 simulated seconds; checks every
#         output file and measures this computer's speed and memory.
# Part 2: "pre-flight" - the two heaviest configurations through the WHOLE storyline (flash crowd,
#         IoT storm, URLLC breach, tenant joining and leaving) compressed into 10 simulated
#         seconds. This is the safety check: if anything in the simulator breaks under those
#         events, it shows up here in about an hour instead of after days of campaign runs.
# Nothing here counts as a result; the real campaign is started by run.sh.
set -uo pipefail
WORK="$HOME/prism_v2"
CODE="$WORK/PRISM_v2"
fail() { echo; echo "SELF-TEST FAILED: $1"; echo "See HOW_TO_RUN.txt, part 'IF SOMETHING GOES WRONG'."; exit 1; }
[ -f "$WORK/fingerprint.txt" ] || fail "run setup.sh first (it did not finish)"
if pgrep -f "friend/campaign.py" > /dev/null; then fail "a campaign is running; stop it first (bash stop.sh)"; fi
THREADS=$(nproc)
W=6; [ "$THREADS" -lt 6 ] && W=$THREADS
echo "Self-test started $(date +%T): 6 short simulations at full size, $W at a time."
echo "This takes about 30-90 minutes. Keep this window open."
python3 "$CODE/friend/campaign.py" --plan selftest --workers "$W" 2>&1 | tee "$WORK/selftest.log" | grep -E "OK|FAILED|CAMPAIGN"
echo
echo "Checking every output file:"
python3 "$CODE/friend/check_runs.py" "$WORK/selftest" | tee -a "$WORK/selftest.log" || fail "some self-test runs are not correct (see the lines marked PROBLEM above)"
echo
echo "Pre-flight: the whole storyline compressed into 10 simulated seconds, 2 configurations."
echo "This is the longest part of the self-test (about 1-2 hours). Keep this window open."
python3 "$CODE/friend/campaign.py" --plan preflight --workers 2 2>&1 | tee -a "$WORK/selftest.log" \
  | grep -E "OK|FAILED|CAMPAIGN"
echo
python3 "$CODE/friend/check_runs.py" "$WORK/preflight" | tee -a "$WORK/selftest.log" \
  || fail "the pre-flight runs are not correct (see the lines marked PROBLEM above) - run bash pack.sh and send the zip"
echo
python3 "$CODE/friend/recommend.py" | tee -a "$WORK/selftest.log"
echo
echo "############################################################"
echo "SELF-TEST PASSED.  Start the campaign with:   bash run.sh full"
echo "(or: bash run.sh laptopA / laptopB to share it with a second computer - see HOW_TO_RUN.txt)"
echo "############################################################"
