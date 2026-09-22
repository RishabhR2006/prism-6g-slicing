"""
pack.py — packs the PRISM v2 results into ONE zip to send back (standard library only).
Used by pack.sh. Works for a finished or a partly finished campaign (the zip says which).

The zip goes into the RESULTS folder next to HOW_TO_RUN.txt and contains, for every run, the small
result files (windows.jsonl, cells.jsonl, totals.json, meta.json, orchestrator.json,
run_status.json, ns3_stderr.txt), plus the campaign log, self-test, installation fingerprint,
machine description and the check / summary reports. The large ns-3 trace files are left out.
"""
import io
import json
import os
import platform
import socket
import subprocess
import sys
import time
import zipfile

WORK = os.path.expanduser("~/prism_v2")
HERE = os.path.dirname(os.path.abspath(__file__))          # .../PRISM_v2/friend (this copy)
PKG = os.path.dirname(os.path.dirname(HERE))                # .../PRISM_OtherLaptop
KEEP = ("windows.jsonl", "cells.jsonl", "totals.json", "meta.json", "orchestrator.json", "run_status.json",
        "ns3_stderr.txt", "plan.json", "campaign.log", "campaign_summary.json", "console.log")
TOP = ("fingerprint.txt", "setup.log", "selftest.log", "test.log", "test_bridge.log", "test_multicell.log",
       "test_mutation.log", "recommended_workers", "configure.log", "build.log")


def sh(cmd):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=120).stdout
    except Exception as e:
        return f"({cmd}: {e})"


def main():
    pkg = PKG
    dest = os.path.join(pkg, "RESULTS")
    os.makedirs(dest, exist_ok=True)
    host = socket.gethostname()
    name = f"PRISM_v2_results_{host}_{time.strftime('%Y%m%d_%H%M')}.zip"
    path = os.path.join(dest, name)
    check = sh(f"python3 '{HERE}/check_runs.py' '{WORK}/results'")
    summary = sh(f"python3 '{HERE}/summary.py' '{WORK}/results'")
    machine = "\n".join([
        f"packed: {time.strftime('%F %T')}", f"host: {host}", f"python: {sys.version.split()[0]}",
        f"platform: {platform.platform()}", "", sh("lscpu"), sh("free -m"), sh("df -h ~"),
        sh("cat /etc/os-release"), sh("uname -a"), sh("g++ --version | head -1"),
        sh("cat /proc/sys/kernel/osrelease"), sh("powershell.exe -NoProfile -Command \"(Get-CimInstance "
                                                  "Win32_OperatingSystem).Caption; (Get-CimInstance Win32_Processor).Name\" 2>/dev/null")])
    n = 0
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for sub in ("results", "selftest", "preflight"):
            root = os.path.join(WORK, sub)
            for d, _, files in os.walk(root):
                for f in files:
                    if f in KEEP:
                        full = os.path.join(d, f)
                        z.write(full, os.path.join(sub, os.path.relpath(full, root)))
                        n += 1
        for f in TOP:
            full = os.path.join(WORK, f)
            if os.path.exists(full):
                if f == "build.log" and os.path.getsize(full) > 2_000_000:
                    z.writestr("install/build.log.tail", open(full, errors="replace").read()[-200_000:])
                else:
                    z.write(full, os.path.join("install", f))
        z.writestr("reports/check_runs.txt", check)
        z.writestr("reports/summary.txt", summary)
        z.writestr("reports/machine.txt", machine)
        z.writestr("README.txt", "PRISM v2 results packed by pack.sh. Give this zip, unchanged, to the person "
                                 "who asked you to run the campaign.\n")
    size = os.path.getsize(path) / 1e6
    print(check)
    print(summary)
    print("############################################################")
    print(f"RESULTS PACKED: {n} result files, {size:.1f} MB")
    print(f"  Windows folder: {pkg}\\RESULTS  (file {name})".replace("/mnt/c/", "C:\\").replace("/", "\\"))
    print("  Send this ONE zip file back. Do not unzip or edit it.")
    if "ALL RUNS OK" not in check:
        print("  NOTE: not every run finished or passed the check - that is fine to send; it is recorded in the zip.")
    print("############################################################")


if __name__ == "__main__":
    main()
