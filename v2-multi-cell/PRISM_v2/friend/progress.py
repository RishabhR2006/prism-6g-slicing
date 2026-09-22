"""
progress.py — progress of the PRISM v2 campaign (standard library only). Used by progress.sh.
"""
import json
import os
import re
import subprocess
import sys
import time

WORK = os.path.expanduser("~/prism_v2")
OUT = os.path.join(WORK, "results")


def last_progress(path):
    """(simulated s, wall s) from the last 'progress sim_s=.. wall_s=..' line of an ns-3 log."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 4000))
            tail = f.read().decode(errors="replace")
        m = re.findall(r"sim_s=([0-9.]+) wall_s=([0-9.]+)", tail)
        return (float(m[-1][0]), float(m[-1][1])) if m else (0.0, 0.0)
    except OSError:
        return None


def running():
    try:
        return subprocess.run(["pgrep", "-f", "friend/campaign.py"], capture_output=True).returncode == 0
    except Exception:
        return False


def main():
    try:
        plan = json.load(open(os.path.join(OUT, "plan.json")))
    except OSError:
        print("No campaign has been started yet (bash run.sh full).")
        return
    T = plan["sim_time"]
    done = failed = 0
    sim_left = 0.0
    rates = []
    lines = []
    for sc, cfg, seed in plan["jobs"]:
        d = os.path.join(OUT, sc, cfg, f"seed{seed}")
        name = f"{sc}/{cfg}/seed{seed}"
        st = None
        try:
            st = json.load(open(os.path.join(d, "run_status.json")))
        except (OSError, ValueError):
            pass
        if st is not None:
            if st.get("rc") == 0:
                done += 1
                lines.append(f"  done     {name:<32} ({st.get('wall_s', 0) / 3600:.1f} h)")
            else:
                failed += 1
                lines.append(f"  FAILED   {name:<32} rc={st.get('rc')} {st.get('error', '')[:60]}")
            continue
        p = last_progress(os.path.join(d, "ns3_stderr.txt"))
        if p is None:
            sim_left += T
            lines.append(f"  waiting  {name}")
            continue
        sim, wall = p
        pct = 100 * sim / T
        bar = "#" * int(pct / 5) + "." * (20 - int(pct / 5))
        eta = ""
        if sim > 0.5:
            rate = wall / sim
            rates.append(rate)
            eta = f"about {(T - sim) * rate / 3600:.1f} h left"
        sim_left += T - sim
        lines.append(f"  running  {name:<32} [{bar}] {pct:5.1f}%  {eta}")
    total = len(plan["jobs"])
    frac = 1 - sim_left / (total * T)
    print(f"PRISM v2 campaign, plan {plan['plan']}, started {plan['started']} - {time.strftime('%a %d %b %H:%M')}")
    print(f"campaign process: {'RUNNING' if running() else 'NOT RUNNING'}")
    print("\n".join(lines))
    print(f"\nOVERALL: {100 * frac:.1f}% of all simulated time done; {done}/{total} runs finished"
          + (f", {failed} FAILED" if failed else ""))
    if rates and running():
        rate = sorted(rates)[len(rates) // 2]
        parallel = max(1, min(plan["workers"], total - done - failed))
        print(f"estimated time left: about {sim_left * rate / parallel / 3600:.0f} hours "
              f"(at the current speed, {parallel} simulations at once)")
    if done + failed == total:
        print("ALL RUNS FINISHED -> next step:  bash pack.sh")
    elif not running():
        print("The campaign is not running. Continue it with:  bash run.sh " + plan["plan"])


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "watch":
        while True:
            os.system("clear")
            main()
            print("\n(refreshes every 60 s; press Ctrl+C to stop watching - the campaign keeps running)")
            time.sleep(60)
    else:
        main()
