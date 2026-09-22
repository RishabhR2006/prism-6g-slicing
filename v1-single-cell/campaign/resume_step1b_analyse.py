"""Compare STEP 1b (anti-starvation timer) with STEP 1 (same seed, 70 s)."""
import json, os
NAMES = ("URLLC-1", "eMBB-1", "MIoT-1", "eMBB-2")
ok = lambda x: x["tput_ok"] and x["lat_ok"] and x["rel_ok"]
RUNS = [("in  | all non-URLLC (STEP1 R4)", "/home/oran/prism_ultest2/R4_in_allnonurllc"),
        ("in  | backlogged     (STEP1 R2)", "/home/oran/prism_ultest2/R2_in_backlogged"),
        ("in  | gap8           (G1)", "/home/oran/prism_ultest3/G1_in_gap8"),
        ("in  | gap8+backlog   (G2)", "/home/oran/prism_ultest3/G2_in_gap8_backlog"),
        ("st  | all non-URLLC (STEP1 R3)", "/home/oran/prism_ultest2/R3_stress_allnonurllc"),
        ("st  | backlogged     (STEP1 R1)", "/home/oran/prism_ultest2/R1_stress_backlogged"),
        ("st  | gap8           (G3)", "/home/oran/prism_ultest3/G3_st_gap8"),
        ("st  | gap8+backlog   (G4)", "/home/oran/prism_ultest3/G4_st_gap8_backlog")]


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
print(f"{'variant':<32}{'URLLC 1-45s':>12}{'late% 1-45s':>12}{'URLLC 1-70s':>12}{'late% 1-70s':>12}{'eMBB1':>7}{'E1 Mbps pk':>11}  full buf t55/60/65/68")
for label, d in RUNS:
    if not os.path.exists(os.path.join(d, "windows.jsonl")):
        print(f"{label:<32} not finished"); continue
    ws = [json.loads(l) for l in open(os.path.join(d, "windows.jsonl")) if l.strip()]

    def urllc(t1):
        a = [w["URLLC-1"] for w in ws if w["URLLC-1"]["active"] and 1.0 < w["t_s"] <= t1]
        off = sum(x["offered_mbps"] for x in a)
        return 100 * sum(ok(x) for x in a) / len(a), 100 - 100 * sum(x["within_pdb"] * x["offered_mbps"] for x in a) / off
    c45, l45 = urllc(45); c70, l70 = urllc(68)
    e = [w["eMBB-1"] for w in ws if w["eMBB-1"]["active"] and 1.0 < w["t_s"] <= 68]
    ec = 100 * sum(ok(x) for x in e) / len(e)
    pk = [w["eMBB-1"]["served_mbps"] for w in ws if 53 < w["t_s"] <= 68]
    fb = [full_buffers(d, t) for t in (55, 60, 65, 68)]
    res[label] = (l70, fb)
    print(f"{label:<32}{c45:12.1f}{l45:12.4f}{c70:12.1f}{l70:12.4f}{ec:7.1f}{sum(pk)/len(pk):11.1f}  {fb}")
