#!/bin/bash
# PRISM v2 - pack all results (and all logs) into one zip in the RESULTS folder next to HOW_TO_RUN.txt.
#   bash pack.sh
# Works at any stage: after the campaign, part-way through it, or after a failed setup/self-test
# (then the zip contains the logs needed to see what went wrong).
python3 "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/pack.py"
