"""Analyse RESUME STEP 1. Decision rule printed at the end."""
import json, os
R = "/home/oran/prism_ultest2"
NAMES = ("URLLC-1", "eMBB-1", "MIoT-1", "eMBB-2")
ok = lambda x: x["tput_ok"] and x["lat_ok"] and x["rel_ok"]


def full_buffers(d, t):
    v = {}
    for line in open(os.path.join(d, "RlcAmBufferSize.txt")):
        p = line.split()
        tt = float(p[0])
        if tt < t:
            continue
        if tt >= t + 0.05:
            break
        if p[1] == p[2] and 3 <= int(p[2]) <= 10:
            v[p[2]] = int(p[4])
    return sum(1 for x in v.values() if x >= 4_000_000) if v else None


res = {}
print(f"{'run':<24}{'URLLC 1-45s':>12}{'U late% 1-45s':>14}{'eMBB1 all':>10}{'E1 Mbps 53-68':>14}  full eMBB-1 buffers t55/60/65/68")
for r in ("R1_stress_backlogged", "R2_in_backlogged", "R3_stress_allnonurllc", "R4_in_allnonurllc"):
    d = os.path.join(R, r)
    if not os.path.exists(os.path.join(d, "windows.jsonl")):
        print(f"{r:<24} not finished"); continue
    ws = [json.loads(l) for l in open(os.path.join(d, "windows.jsonl")) if l.strip()]
    early = [w for w in ws if 1.0 < w["t_s"] <= 45]
    a = [w["URLLC-1"] for w in early if w["URLLC-1"]["active"]]
    comp = 100 * sum(ok(x) for x in a) / len(a)
    off = sum(x["offered_mbps"] for x in a)
    late = 100 - 100 * sum(x["within_pdb"] * x["offered_mbps"] for x in a) / off
    e = [w["eMBB-1"] for w in ws if w["eMBB-1"]["active"] and 1.0 < w["t_s"] <= 68]
    ecomp = 100 * sum(ok(x) for x in e) / len(e)
    peak = [w["eMBB-1"]["served_mbps"] for w in ws if 53 < w["t_s"] <= 68]
    fb = [full_buffers(d, t) for t in (55, 60, 65, 68)]
    res[r] = (comp, late, ecomp, fb)
    print(f"{r:<24}{comp:12.1f}{late:14.4f}{ecomp:10.1f}{sum(peak)/len(peak):14.1f}  {fb}")

if len(res) == 4:
    no_deadlock = all(max(x or 0 for x in res[r][3][1:]) <= 2 for r in ("R1_stress_backlogged", "R2_in_backlogged"))
    better = res["R2_in_backlogged"][1] < res["R4_in_allnonurllc"][1] and res["R1_stress_backlogged"][1] < res["R3_stress_allnonurllc"][1]
    print()
    if no_deadlock and better:
        print("DECISION: adopt UplinkFirstOnlyBacklogged=true (no deadlock, fewer late URLLC packets).")
        print("  -> set its default to true in ns3/prism-slice/slice-aware-mac-scheduler.cc, rebuild (build_ns3.sh), then STEP 2.")
    elif not no_deadlock:
        print("DECISION: keep UplinkFirstOnlyBacklogged=false - the backlog-gated variant lets the eMBB deadlock back in.")
        print("  -> no code change; go straight to STEP 2 with the current build.")
    else:
        print("DECISION: keep UplinkFirstOnlyBacklogged=false - no URLLC benefit.  -> STEP 2 with the current build.")
