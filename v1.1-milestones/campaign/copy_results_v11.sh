#!/bin/bash
# Copy the small result files of the v1.1 campaign to Windows (no 88 MB X2Stats / 22 MB RLC traces).
set -e
SRC=/home/oran/prism_v11/runs/
DST=/mnt/c/Users/risha/Downloads/PRISM_v1.1/runs/
mkdir -p $DST
rsync -a --include='*/' --include='*.json' --include='*.jsonl' --include='UeFailures.txt' --include='ns3_stderr.txt' --exclude='*' $SRC $DST
cp /home/oran/prism_v11/campaign.txt /home/oran/prism_v11/runs.log $DST 2>/dev/null || true
cp /home/oran/prism_v11/REUSED.txt $DST 2>/dev/null || true
echo "runs with windows.jsonl: $(find $DST -name windows.jsonl | wc -l)"
echo "runs with totals.json:   $(find $DST -name totals.json | wc -l)"
du -sh $DST
# integrity: sha256 of every windows.jsonl / totals.json, source vs copy
bad=0
for f in $(cd $SRC && find . -name windows.jsonl -o -name totals.json); do
  [ "$(sha256sum < $SRC/$f)" = "$(sha256sum < $DST/$f)" ] || { echo "MISMATCH $f"; bad=1; }
done
echo "integrity: $([ $bad = 0 ] && echo all copies match || echo MISMATCHES)"
