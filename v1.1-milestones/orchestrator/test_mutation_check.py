"""
test_mutation_check.py — proves the contention tests can fail: runs test_slice_priorities.py
against deliberately broken allocators (in memory only) and expects failures.

    python3 test_mutation_check.py
"""
import io
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import orchestrator  # noqa: E402
import test_slice_priorities  # noqa: E402

ORIGINAL = orchestrator.SliceOrchestrator._allocate


def reverse_priority(self, act, need, guar, cap):
    N, left = self.n_prb, self.n_prb
    q = {n: 0.0 for n in act}
    for n in sorted(act, key=lambda x: -act[x].spec.qos.priority_level):
        q[n] = min(need[n], left)
        left -= q[n]
    return q


def ignore_guarantees(self, act, need, guar, cap):
    left = self.n_prb
    q = {n: 0.0 for n in act}
    share = left / max(1, len(act))
    for n in act:
        q[n] = min(need[n], share, cap[n])
    return q


def run_suite():
    suite = unittest.defaultTestLoader.loadTestsFromModule(test_slice_priorities)
    res = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
    return res.testsRun, len(res.failures) + len(res.errors), [t.id().split(".")[-1] for t, _ in res.failures + res.errors]


def main():
    ok = True
    for name, fn in [("original", ORIGINAL), ("reverse_priority", reverse_priority), ("ignore_guarantees", ignore_guarantees)]:
        orchestrator.SliceOrchestrator._allocate = fn
        n, bad, which = run_suite()
        print(f"{name:<18} tests={n} failed={bad} {which}")
        if name == "original" and bad:
            ok = False
        if name != "original" and not bad:
            ok = False
    orchestrator.SliceOrchestrator._allocate = ORIGINAL
    print("PASS (tests detect broken allocators)" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
