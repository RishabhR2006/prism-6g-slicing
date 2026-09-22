"""Compare the lifecycle run (same seed 7, same 48 s scenario) across builds."""
import json, os
NAMES = ("URLLC-1", "eMBB-1", "MIoT-1", "eMBB-2")
ok = lambda x: x["tput_ok"] and x["lat_ok"] and x["rel_ok"]
for label, d in (("16 Sep validated reference (pre-fix)", "/home/oran/slice-ml-env/reports/ns3_reference/lifecycle/runA"),
                 ("17 Sep build 97c252e4 (uplink fix incl. URLLC)", "/home/oran/prism_final_s1_ulall_lifecycle/runA"),
                 ("18 Sep FINAL build 7b90956e", "/home/oran/prism_final_lifecycle/runA")):
    ws = [json.loads(l) for l in open(os.path.join(d, "windows.jsonl")) if l.strip()]
    ws = [w for w in ws if w["t_s"] > 1.0]
    tot = json.load(open(os.path.join(d, "totals.json")))
    o = json.load(open(os.path.join(d, "orchestrator.json")))
    comp = {}
    for n in NAMES:
        a = [w[n] for w in ws if w[n]["active"]]
        comp[n] = 100 * sum(ok(x) for x in a) / len(a) if a else float("nan")
    u = tot["URLLC-1"]
    served = sum(sum(w[n]["served_mbps"] for n in NAMES) for w in ws) / len(ws)
    dt = o.get("decision_time_ms", {})
    print(f"{label}\n   windows OK  URLLC {comp['URLLC-1']:5.1f}  eMBB-1 {comp['eMBB-1']:5.1f}  MIoT {comp['MIoT-1']:5.1f}  eMBB-2 {comp['eMBB-2']:5.1f}"
          f" | URLLC <=1 ms {100*u['frac_within_pdb_incl_drops']:.4f}% | {served:.1f} Mbps | rule violations {o['audit']['rule_violations']}"
          f" | decision p99 {dt.get('p99', 0):.2f} ms")
a = "/home/oran/prism_final_lifecycle"
import hashlib
h = lambda f: hashlib.sha256(open(f, "rb").read()).hexdigest()[:12]
print(f"reproducibility (final build): windows {h(a+'/runA/windows.jsonl')} vs {h(a+'/runB/windows.jsonl')}, "
      f"totals {h(a+'/runA/totals.json')} vs {h(a+'/runB/totals.json')}")
