#!/bin/bash
# PRISM v2 - show campaign progress.   bash progress.sh        (once)
#                                      bash progress.sh watch  (refresh every minute; Ctrl+C to stop watching)
python3 "$HOME/prism_v2/PRISM_v2/friend/progress.py" "$@"
