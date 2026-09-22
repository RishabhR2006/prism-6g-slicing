"""Per-slice summary of a finished campaign directory (runs WSL-side with plain python3).
    python3 summary.py /home/oran/prism_final
"""
import glob, json, os, sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else "/home/oran/prism_final"
NAMES = ("URLLC-1", "eMBB-1", "MIoT-1", "eMBB-2")
POL = ("shared", "static", "priority", "orch_reactive", "orch")
ok = lambda x: x["tput_ok"] and x["lat_ok"] and x["rel_ok"]


def comp(ws, n, t0=0.0, t1=1e9):
    a = [w[n] for w in ws if w[n]["active"] and t0 < w["t_s"] <= t1]
    return 100 * sum(ok(x) for x in a) / len(a) if a else float("nan")


print(f"{'scenario/policy/seed':<34}{'URLLC':>7}{'eMBB1':>7}{'MIoT':>7}{'eMBB2':>7}{'U<=1ms%':>10}{'Mbps':>7}"
      f"{'viol%':>7}{'exURLLC%':>9} | breach 90-93 s: {'U':>5}{'E1':>6}{'E2':>6} | stranded")
for sc in ("in_contract", "stress"):
    for p in POL:
        for d in sorted(glob.glob(os.path.join(ROOT, sc, p, "seed*"))):
            if not os.path.exists(os.path.join(d, "windows.jsonl")):
                continue
            ws = [json.loads(l) for l in open(os.path.join(d, "windows.jsonl")) if l.strip()]
            ws = [w for w in ws if w["t_s"] > 1.0]
            u = json.load(open(os.path.join(d, "totals.json")))["URLLC-1"]
            act = [(w, n) for w in ws for n in NAMES if w[n]["active"]]
            ex = [(w, n) for w, n in act if n != "URLLC-1"]
            viol = 100 * sum(not ok(w[n]) for w, n in act) / len(act)
            vex = 100 * sum(not ok(w[n]) for w, n in ex) / len(ex)
            served = sum(sum(w[n]["served_mbps"] for n in NAMES) for w in ws) / len(ws)
            m = json.load(open(os.path.join(d, "meta.json")))
            stranded = sum(v["uesInOutageAtEnd"] for v in m.get("nrOutage", {}).values())
            print(f"{sc + '/' + p + '/' + os.path.basename(d):<34}" + "".join(f"{comp(ws, n):7.1f}" for n in NAMES)
                  + f"{100*u['frac_within_pdb_incl_drops']:10.4f}{served:7.1f}{viol:7.2f}{vex:9.2f} | "
                  f"{'':16}{comp(ws, 'URLLC-1', 90, 93):5.1f}{comp(ws, 'eMBB-1', 90, 93):6.1f}{comp(ws, 'eMBB-2', 90, 93):6.1f} | {stranded}")
    print()
