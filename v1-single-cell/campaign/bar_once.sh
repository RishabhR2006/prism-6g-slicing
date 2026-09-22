#!/bin/bash
# one-shot version of progress_bar.sh (no screen clearing, no loop)
sed 's/^  sleep 10$/  break/; s/^  clear$//' /mnt/c/Users/risha/Downloads/PRISM/campaign/progress_bar.sh > /tmp/bar_once.sh
bash /tmp/bar_once.sh "$@"
