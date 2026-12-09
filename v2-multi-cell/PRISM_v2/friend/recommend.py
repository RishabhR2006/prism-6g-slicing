"""
recommend.py — after the self-test: how many simulations to run at once on this computer, and a
rough duration for each plan. Writes ~/prism_v2/recommended_workers (used by run.sh).

The estimate is rough: the self-test measures the first 3 simulated seconds only. The live
estimate from progress.sh during the campaign is the one to trust.
"""
import json
import math
import os
import subprocess

WORK = os.path.expanduser("~/prism_v2")
ST = os.path.join(WORK, "selftest")
# Memory one full-length 3-cell run may reach. The development PC measured ~450 MB over 10 s, but a
# real 120 s campaign killed the "priority" runs at ~85 s with 8 at once: starved slices queue far
# more traffic, so the late part of such a run needs much more. Sized for that case.
RUN_MB = 2000
RESERVE_MB = 2000   # left for Linux, the Python controllers and the terminal
PLANS = {"full": 22, "laptopA": 12, "laptopB": 10, "quick": 10, "core": 6}


def mem_total_mb():
    for line in open("/proc/meminfo"):
        if line.startswith("MemTotal"):
            return int(line.split()[1]) / 1024
    return 8000


def physical_cores():
    try:
        out = subprocess.run(["lscpu", "-p=core,socket"], capture_output=True, text=True).stdout
        return max(1, len({l for l in out.splitlines() if l and not l.startswith("#")}))
    except Exception:
        return max(1, (os.cpu_count() or 2) // 2)


def main():
    threads = os.cpu_count() or 1
    cores = physical_cores()
    mem = mem_total_mb()
    plan = json.load(open(os.path.join(ST, "plan.json")))
    rates = []
    for sc, cfg, seed in plan["jobs"]:
        try:
            st = json.load(open(os.path.join(ST, sc, cfg, f"seed{seed}", "run_status.json")))
            if st.get("rc") == 0 and cfg != "orch_6g":
                rates.append(st["wall_s"] / plan["sim_time"])
        except (OSError, ValueError, KeyError):
            pass
    by_mem = int((mem - RESERVE_MB) // RUN_MB)
    # more runs than physical cores only makes each one slower, and every extra run costs memory
    workers = max(1, min(cores, by_mem))
    with open(os.path.join(WORK, "recommended_workers"), "w") as f:
        f.write(str(workers))
    print(f"This computer: {threads} CPU threads, {cores} physical cores, {mem / 1024:.1f} GB memory for Linux.")
    print(f"Recommended: {workers} simulations at the same time "
          f"({'limited by memory' if by_mem < cores else 'one per physical core'}).")
    print("  If any run later fails with rc=-9 (killed: out of memory), start the campaign again with")
    print(f"  a smaller number, e.g.  WORKERS={max(1, workers - 2)} bash run.sh full")
    if by_mem < threads:
        print("  More memory for WSL would allow more at once (HOW_TO_RUN.txt, part B).")
    if not rates:
        print("No speed measurement available (self-test runs failed).")
        return
    rates.sort()
    r = rates[len(rates) // 2]            # wall seconds per simulated second, self-test parallelism
    k = len(plan["jobs"])                 # simulations that ran at once in the self-test
    # more simulations than physical cores share cores (hyper-threads), each one gets slower
    slow = max(1.0, workers / cores) / max(1.0, min(k, threads) / cores)
    run_h = 120 * r * slow / 3600
    print(f"Measured speed: {r:.0f} s of computer time per simulated second (with {k} running together).")
    print(f"One 120 s run with {workers} running together: roughly {run_h:.0f} hours.")
    for p, n in PLANS.items():
        rounds = math.ceil(n / workers)
        extra = " (the two 6G runs take longer)" if p in ("full", "laptopA") else ""
        print(f"  plan {p:<8} {n:2d} runs -> {rounds} round(s) -> roughly {rounds * run_h / 24:.1f} days{extra}")
    print("These are rough figures; progress.sh shows a live estimate once the campaign runs.")


if __name__ == "__main__":
    main()
