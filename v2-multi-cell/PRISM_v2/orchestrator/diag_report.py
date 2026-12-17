"""diag_report.py - v2.2, gap 2 of docs/GAPS_AND_FIXES.md: unloaded URLLC downlink latency of the
diagnosis runs (kpi_campaign.py --tests latency latency-1cell diag-noho diag-staticchan
diag-lowoutage diag-all), one row per test, seeds merged.

    python3 diag_report.py --root ~/prism_v22/diag
"""
import argparse
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from imt_report import hist_stats, load_runs, merge_hist, recs, within   # noqa: E402

ORDER = ["latency-1cell", "latency", "diag-noho", "diag-staticchan", "diag-lowoutage", "diag-all"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.expanduser("~/prism_v22/diag"))
    a = ap.parse_args()
    groups = collections.defaultdict(list)
    for r in load_runs(a.root):
        parts = os.path.normpath(r["dir"]).split(os.sep)
        groups[(parts[-4], parts[-3])].append(r)        # (radio profile, test)
    print("| profile | test | seeds | URLLC DL mean (ms) | p99 (ms) | within 1 ms |")
    print("|---|---|---|---|---|---|")
    for (prof, test), runs in sorted(groups.items(), key=lambda kv: (kv[0][0], ORDER.index(kv[0][1])
                                                                       if kv[0][1] in ORDER else 99)):
        rs = [u for r in runs for u in recs(r, "URLLC-1", "dl")]
        if not rs:
            continue
        h = merge_hist(rs)
        st = hist_stats(h, runs[0]["kpi"]["binMs"])
        sent = sum(u["sent"] for u in rs)
        ok = within(h, runs[0]["kpi"]["binMs"], 1.0)
        print(f"| {prof} | {test} | {len(runs)} | {st['mean_ms']:.2f} | {st['p99_ms']} | {100.0 * ok / max(1, sent):.2f} % |")


if __name__ == "__main__":
    main()
