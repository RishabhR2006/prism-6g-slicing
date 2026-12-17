"""Tests of the v2.2 AI decision-maker (prism_ai). Plain Python: they run under the simulator's
Python in WSL (no numpy, no torch) as well as on Windows.

    python3 test_ai.py
"""
import json
import math
import os
import random
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import combined_campaign as cc                     # noqa: E402
import ns3_bridge                                  # noqa: E402
from orchestrator import SliceOrchestrator         # noqa: E402
from prism_ai import data as D                     # noqa: E402
from prism_ai import features as F                 # noqa: E402
from prism_ai.controller import AIController, DEFAULT_POLICY   # noqa: E402
from prism_ai.mlp import MLP, load                 # noqa: E402
from slice_profiles import catalogue               # noqa: E402

# the grammar prism-slice-5g.cc ApplyControlLine accepts (ACTIVE list, QUOTA name=v ..., PARAM)
CTRL_RE = re.compile(r"^ACTIVE [A-Za-z0-9,\-]* QUOTA( [A-Za-z0-9\-]+=\d+\.\d{6})*( PARAM urllcMcsBackoff=(\d|1\d|20))?$")


def fake_kpis(rng, names, t):
    """One online KPI message as slice-registry.cc CloseWindow sends it (v2.2 fields included)."""
    out = {}
    for n in names:
        urllc = n.startswith("URLLC")
        d = rng.uniform(1e6, 15e6 if urllc else 60e6)
        k = {"demand_bps": d, "backlog_bits": rng.uniform(0, 2e4), "bits_per_prb": rng.uniform(2000, 9000),
             "achieved_bits_per_prb": rng.uniform(500, 9000), "delay_ok_frac": 1.0 - rng.choice([0, 0, 1e-6, 1e-3, 0.05]),
             "delay_ok_frac_design": 1.0, "design_latency_ms": 0.5 if urllc else 5.0, "tput_ok": rng.random() > 0.02,
             "loss_rate": rng.choice([0.0, 0.0, 1e-4]), "served_bps": d * rng.uniform(0.8, 1.05),
             "sym_share": rng.uniform(0.0, 0.6), "retx_sym_share": rng.uniform(0, 0.01),
             "unserved_ue_slots_per_slot": rng.choice([0.0, 0.0, 0.003]), "in_contract": rng.random() > 0.1}
        if urllc:
            k["mcs_backoff"] = 4
        out[n] = k
    return out


def setup_orch(ai=None):
    specs = catalogue()
    o = SliceOrchestrator(forecasters="holt", ai=ai)
    for n in ("URLLC-1", "eMBB-1", "MIoT-1", "eMBB-2"):
        if o.allocate_nsi(specs[n], 0.0):
            o.activate_nsi(n, 0.0)
    return o, specs


class FixedAI:
    """Stands in for the controller: returns given margins/back-off (adversarial tests)."""

    def __init__(self, fn):
        self.fn = fn
        self.last = None

    def decide(self, t, kpis, active):
        self.last = self.fn(t, active)
        return self.last


class Features(unittest.TestCase):
    def test_dimensions(self):
        hist = [fake_kpis(random.Random(1), ["URLLC-1"], 0)["URLLC-1"]]
        self.assertEqual(len(F.slice_state("URLLC", 20.0, hist, 5e6, 0.3, 3)), F.STATE_DIM)
        self.assertEqual(len(F.action_features("URLLC", 2.0, 6000, 5e6, 6)), F.ACTION_DIM)

    def test_online_and_window_records_give_the_same_state(self):
        online = {"demand_bps": 5e6, "served_bps": 4.9e6, "bits_per_prb": 6000.0, "sym_share": 0.17,
                  "retx_sym_share": 0.001, "unserved_ue_slots_per_slot": 0.0, "delay_ok_frac": 0.99999,
                  "tput_ok": True, "in_contract": True, "loss_rate": 0.0, "mcs_backoff": 6,
                  "backlog_bits": 1234.0, "achieved_bits_per_prb": 900.0}
        window = {"offered_mbps": 5.0, "served_mbps": 4.9, "bits_per_sym": 6000.0, "sym_share": 0.17,
                  "retx_sym_share": 0.001, "unserved_ue_slots_per_slot": 0.0, "within_pdb": 0.99999,
                  "tput_ok": True, "in_contract": True, "mcs_backoff": 6, "lat_ok": True, "rel_ok": True}
        a = F.slice_state("URLLC", 20.0, [online] * 3, 6e6, 0.4, 3)
        b = F.slice_state("URLLC", 20.0, [F.kpi_from_window(window)] * 3, 6e6, 0.4, 3)
        self.assertEqual(a, b)

    def test_nines(self):
        self.assertAlmostEqual(F.nines(0.999), 3.0)
        self.assertEqual(F.nines(1.0), 6.0)
        self.assertEqual(F.nines(float("nan")), 6.0)   # non-finite input = no evidence of a miss


class PlainInference(unittest.TestCase):
    def test_policy_reproduces_the_torch_outputs(self):
        spec = load(DEFAULT_POLICY)
        net = MLP(spec["policy"])
        for x, y in zip(spec["selftest"]["x"], spec["selftest"]["y"]):
            for a, b in zip(net(x), y):
                self.assertAlmostEqual(a, b, delta=1e-4)

    def test_policy_metadata(self):
        spec = load(DEFAULT_POLICY)
        self.assertEqual(spec["feature_version"], F.FEATURE_VERSION)
        self.assertTrue(set(spec["backoff_allowed"]) <= set(F.BACKOFF_LEVELS))
        self.assertFalse(set(spec["meta"]["all_seeds"]) & set(cc.SEEDS_EVAL), "evaluation seeds in training data")


class Controller(unittest.TestCase):
    def run_periods(self, ctrl, n=300, seed=3):
        rng = random.Random(seed)
        names = ["URLLC-1", "eMBB-1", "MIoT-1", "eMBB-2"]
        outs = []
        for i in range(n):
            active = names if i % 50 < 40 else names[:3]
            outs.append(ctrl.decide(0.1 * (i + 1), fake_kpis(rng, active, i), active))
        return outs

    def test_ai_decisions_stay_in_bounds_and_in_time(self):
        ctrl = AIController(catalogue(), "ai")
        for d in self.run_periods(ctrl):
            for m in d["margins"].values():
                self.assertTrue(F.MARGIN_MIN - 1e-9 <= m <= F.MARGIN_MAX + 1e-9)
            self.assertIn(d["urllc_mcs_backoff"], ctrl.allowed)
        desc = ctrl.describe()
        self.assertEqual(desc["faults"], 0)
        self.assertLess(desc["decide_ms_p99"], 10.0, "AI decision too slow for the 10 ms budget (S1)")

    def test_explore_is_reproducible_and_logs_probabilities(self):
        a = self.run_periods(AIController(catalogue(), "explore", seed=11), 2000)
        b = self.run_periods(AIController(catalogue(), "explore", seed=11), 2000)
        self.assertEqual([x["urllc_mcs_backoff"] for x in a], [x["urllc_mcs_backoff"] for x in b])
        counts = {lv: sum(1 for x in a if x["urllc_mcs_backoff"] == lv) for lv in F.BACKOFF_LEVELS}
        self.assertTrue(all(c > 100 for c in counts.values()), counts)
        self.assertGreater(counts[F.DEFAULT_BACKOFF], 2 * counts[2])   # 0.5 + 0.1 vs 0.1
        for x in a:
            p = x["backoff_propensity"]
            self.assertAlmostEqual(p, 0.6 if x["urllc_mcs_backoff"] == F.DEFAULT_BACKOFF else 0.1)
        margins = [m for x in a for m in x["margins"].values() if m is not None]
        self.assertTrue(all(F.MARGIN_MIN <= m <= F.MARGIN_MAX for m in margins))

    def test_fault_falls_back_to_the_rules_and_is_counted(self):
        ctrl = AIController(catalogue(), "ai")
        ctrl.policy = lambda x: [float("nan")] * (1 + len(F.BACKOFF_LEVELS))
        d = self.run_periods(ctrl, 5)[-1]
        self.assertEqual(ctrl.faults, 5)
        self.assertTrue(all(m is None for m in d["margins"].values()))
        self.assertIsNone(d["urllc_mcs_backoff"])
        self.assertEqual(ctrl.control_suffix(), "")

    def test_control_line_suffix(self):
        ctrl = AIController(catalogue(), "explore", seed=1)
        ctrl.last = {"urllc_mcs_backoff": 6}
        self.assertEqual(ctrl.control_suffix(), " PARAM urllcMcsBackoff=6")
        ctrl.last = {"urllc_mcs_backoff": 25}
        with self.assertRaises(ValueError):
            ctrl.control_suffix()


class Shield(unittest.TestCase):
    """Rules R1-R7 hold whatever the AI asks for."""

    def test_rules_hold_under_adversarial_margins(self):
        rng = random.Random(5)
        bad = [1e-9, 1e9, 0.5, 50.0, F.MARGIN_MIN, F.MARGIN_MAX]
        ai = FixedAI(lambda t, act: {"margins": {n: rng.choice(bad) for n in act}, "urllc_mcs_backoff": 10})
        o, specs = setup_orch(ai)
        krng = random.Random(9)
        for i in range(600):
            q = o.control_step(0.1 * (i + 1), fake_kpis(krng, list(o.active()), i))
            self.assertLessEqual(sum(q.values()), o.n_prb + 1e-6)
            for n, v in q.items():
                self.assertLessEqual(v, specs[n].policy.max_share * o.n_prb + 1e-6)
                self.assertGreaterEqual(v, 0.0)
        self.assertGreater(o.audit_checks, 0)
        self.assertEqual(o.audit_violations, [], o.audit_violations[:2])

    def test_no_ai_decision_means_the_rule_based_orchestrator(self):
        none = FixedAI(lambda t, act: {"margins": {n: None for n in act}, "urllc_mcs_backoff": None})
        a, _ = setup_orch(None)
        b, _ = setup_orch(none)
        ra, rb = random.Random(4), random.Random(4)
        for i in range(400):
            qa = a.control_step(0.1 * (i + 1), fake_kpis(ra, list(a.active()), i))
            qb = b.control_step(0.1 * (i + 1), fake_kpis(rb, list(b.active()), i))
            self.assertEqual(qa, qb)


class BridgeLoop(unittest.TestCase):
    """control_loop end to end with a synthetic KPI stream (no ns-3): control lines, the PARAM
    suffix under actuation lag, and the KPI log."""

    def run_loop(self, mode, lag):
        tmp = tempfile.mkdtemp()
        try:
            rng = random.Random(2)
            kpi_path, ctrl_path = os.path.join(tmp, "kpi"), os.path.join(tmp, "ctrl")
            with open(kpi_path, "w") as f:
                for i in range(400):
                    t = round(0.1 * (i + 1), 1)
                    f.write(json.dumps({"t": t, "kpis": fake_kpis(rng, list(catalogue()), i)}) + "\n")
                f.write(json.dumps({"done": True}) + "\n")
            specs = catalogue()
            ai = AIController(specs, mode, seed=7)
            orch = SliceOrchestrator(forecasters="holt", ai=ai)
            log, decided = [], []
            orig = ai.decide

            def spy(*a):
                r = orig(*a)
                decided.append(r["urllc_mcs_backoff"])
                return r
            ai.decide = spy
            with open(os.path.join(tmp, "kpi_log.jsonl"), "w") as kl:
                ns3_bridge.control_loop(kpi_path, ctrl_path, orch, specs, log, "scenario", lag_periods=lag,
                                        ai_ctrl=ai, kpi_log=kl)
            with open(ctrl_path) as f:
                lines = f.read().splitlines()
            with open(os.path.join(tmp, "kpi_log.jsonl")) as f:
                klog = [json.loads(l) for l in f]
            return lines, decided, klog, log
        finally:
            shutil.rmtree(tmp)

    def test_lines_parse_and_backoff_follows_the_lag(self):
        for lag in (0, 3):
            lines, decided, klog, log = self.run_loop("explore", lag)
            self.assertEqual(len(lines), 400)
            for ln in lines:
                self.assertRegex(ln, CTRL_RE)
            sent = [int(m.group(1)) if (m := re.search(r"urllcMcsBackoff=(\d+)", ln)) else None for ln in lines]
            for i in range(lag, 400):
                self.assertEqual(sent[i], decided[i - lag], f"lag {lag}, period {i}")
            self.assertEqual(len(klog), 400)
            self.assertIn("sym_share", klog[-1]["kpis"]["URLLC-1"])
            self.assertIn("ai", log[-1])

    def test_ai_mode_runs_the_loop(self):
        lines, decided, klog, log = self.run_loop("ai", 0)
        self.assertTrue(all(b in (None, *F.BACKOFF_LEVELS) for b in decided))
        # every period's control line carries exactly the back-off the AI decided (any trained model)
        sent = [int(m.group(1)) if (m := re.search(r"PARAM urllcMcsBackoff=(\d+)$", ln)) else None for ln in lines]
        self.assertEqual(sent, decided)
        self.assertTrue(any(s is not None for s in sent))


class DataLoader(unittest.TestCase):
    def test_examples_pair_the_state_with_the_next_period(self):
        tmp = tempfile.mkdtemp()
        try:
            d = os.path.join(tmp, "in_contract", "explore_nr2", "seed101")
            os.makedirs(d)
            rng = random.Random(8)
            names = ["URLLC-1", "eMBB-1", "MIoT-1"]
            with open(os.path.join(d, "windows.jsonl"), "w") as w, open(os.path.join(d, "kpi_log.jsonl"), "w") as k:
                for i in range(40):
                    t = round(0.1 * (i + 1), 1)
                    rec = {"t_s": t}
                    for j, n in enumerate(names):
                        rec[n] = {"active": True, "offered_mbps": 5.0, "served_mbps": 5.0, "bits_per_sym": 6000.0,
                                  "sym_share": 0.1, "retx_sym_share": 0.0, "unserved_ue_slots_per_slot": 0.0,
                                  "within_pdb": 1.0, "tput_ok": True, "lat_ok": i % 7 != 3 or j, "rel_ok": True,
                                  "in_contract": True, "quota": float(i) + j / 10, "loss": 0.0}
                        if n.startswith("URLLC"):
                            rec[n]["mcs_backoff"] = [2, 4, 6, 8, 10][i % 5]
                    w.write(json.dumps(rec) + "\n")
                    kp = fake_kpis(rng, names, i)
                    k.write(json.dumps({"t": t, "active": names, "kpis": kp, "quotas": {},
                                        "ai": {"explored": {"backoff": True}, "backoff_propensity": 0.1}}) + "\n")
            runs = D.discover([tmp])
            self.assertEqual(len(runs), 1)
            ex = D.examples_from_run(runs[0], catalogue(), __import__("slice_forecasters").ForecasterBank())
            u = [e for e in ex if e["slice"] == "URLLC-1"]
            self.assertEqual(len(u), 29)                        # states at t 1.1 .. 3.9 have a next window
            for e in u:
                i = int(round(e["t"] / 0.1)) - 1               # window index of the state
                self.assertAlmostEqual(e["quota_next"], float(i + 1))
                self.assertEqual(e["backoff"], [2, 4, 6, 8, 10][(i + 1) % 5])
                self.assertEqual(e["y_viol"], 1 if (i + 1) % 7 == 3 else 0)
                self.assertTrue(e["backoff_explored"])
        finally:
            shutil.rmtree(tmp)


class CampaignPlans(unittest.TestCase):
    def test_ai_plans_use_separate_seeds(self):
        collect = cc.plan_jobs("ai_collect")
        ev = cc.plan_jobs("ai_eval")
        self.assertEqual(len(collect), 16)
        self.assertEqual(len(ev), 48)
        self.assertEqual({s for _, _, s in collect}, set(range(101, 109)))
        self.assertEqual({s for _, _, s in ev}, set(range(21, 29)))
        self.assertEqual({c for _, c, _ in ev}, {"ai_nr2", "orch_nr2", "fixedbo_nr2"})
        for plan, n in (("core", 32), ("extended", 40), ("all", 64)):
            self.assertEqual(len(cc.plan_jobs(plan)), n)

    def test_reactive_plan_adds_only_the_reactive_runs(self):
        jobs = cc.plan_jobs("ai_reactive")
        self.assertEqual(len(jobs), 32)
        self.assertEqual({c for _, c, _ in jobs}, {"ai_nr2", "reactive_nr2"})
        self.assertEqual({s for _, _, s in jobs}, set(range(21, 29)))
        self.assertTrue(set((sc, s) for sc, c, s in jobs if c == "ai_nr2")
                        <= set((sc, s) for sc, c, s in cc.plan_jobs("ai_eval") if c == "ai_nr2"))
        r, o = dict(cc.CONFIGS["reactive_nr2"]), dict(cc.CONFIGS["orch_nr2"])
        self.assertEqual(r.pop("policy"), "orch_reactive")
        self.assertEqual(o.pop("policy"), "orch")
        self.assertEqual(r, o)

    def test_gap4_plan_reuses_the_rule_runs_and_adds_um_and_short_slots(self):
        jobs = cc.plan_jobs("gap4")
        self.assertEqual(len(jobs), 48)
        self.assertEqual({c for _, c, _ in jobs}, {"orch_nr2", "orch_um_nr2", "orch_nr3"})
        self.assertEqual({s for _, _, s in jobs}, set(range(21, 29)))
        um, o = dict(cc.CONFIGS["orch_um_nr2"]), dict(cc.CONFIGS["orch_nr2"])
        self.assertIs(um.pop("rlc_am"), False)
        self.assertEqual(um, o)
        n3 = dict(cc.CONFIGS["orch_nr3"])
        self.assertEqual(n3.pop("numerology"), 3)
        o.pop("numerology")
        self.assertEqual(n3, o)

    def test_eval_refuses_the_preliminary_model(self):
        info = cc.ai_policy_info()
        if not info["trained_on_v22_collect"]:
            self.assertTrue(any("not trained on ai_collect" in p for p in info["problems"]))


class Report(unittest.TestCase):
    """ai_report.to_md states only the claims AI_PREREG.md allows and lists every AI run under A5."""

    @staticmethod
    def results(a1, a3, a4, a5):
        sc = {"seeds": [21, 22], "ai_nr2": [1.0, 1.0], "orch_nr2": [2.0, 2.0], "mean_diff": -1.0,
              "ci95": [-1.5, -0.5], "better": 2, "worse": 0, "verdict": "improves"}
        test = lambda met: {"per_scenario": {"in_contract": sc, "stress": sc}, "met": met, "partly": True}  # noqa: E731
        runs = [{"run": f"stress/seed{s}", "rule_violations": 0, "ai_faults": 0,
                 "decision_p99_ms": 12.0 if (s == 28 and not a5) else 5.0, "ok": not (s == 28 and not a5)}
                for s in range(21, 29)]
        return {"A0": {"met": True, "urllc_auc": 0.74}, "A1": test(a1), "A2": test(a1), "A3": test(a3),
                "A4": {"per_scenario": {"in_contract": sc, "stress": sc}, "met": a4, "rule": "r"},
                "A5": {"runs": runs, "met": a5}}

    def test_claims_follow_the_preregistered_rules(self):
        import ai_report
        md = ai_report.to_md(self.results(True, True, True, True))
        self.assertIn("improves on the rule-based orchestrator; and its gain comes from adapting", md)
        for a1, a3, a4, a5 in ((True, True, True, False), (True, True, False, True), (False, True, True, True)):
            md = ai_report.to_md(self.results(a1, a3, a4, a5))
            self.assertIn("No claim that the AI improves", md)
            self.assertNotIn("comes from adapting", md)
        md = ai_report.to_md(self.results(True, False, True, True))
        self.assertIn("improves on the rule-based orchestrator.", md)
        self.assertNotIn("comes from adapting", md)

    def test_a5_lists_every_run(self):
        import ai_report
        md = ai_report.to_md(self.results(True, True, True, False))
        self.assertEqual(sum(f"| stress/seed{s} |" in md for s in range(21, 29)), 8)
        self.assertIn("8 AI runs, 1 failing", md)
        self.assertIn("| stress/seed28 | 0 | 0 | 12.00 | NO |", md)



class ReactiveReport(unittest.TestCase):
    """ai_reactive_report gives the milestone-8 verdict that AI_REACTIVE_PREREG.md defines."""

    def test_milestone_mapping(self):
        import ai_reactive_report as rr
        t = lambda met, partly: {"met": met, "partly": partly}  # noqa: E731
        self.assertEqual(rr.milestone({"R1": t(True, True), "R3": t(True, False)}), "met")
        self.assertEqual(rr.milestone({"R1": t(False, True), "R3": t(True, False)}), "partly met")
        self.assertEqual(rr.milestone({"R1": t(False, False), "R3": t(True, False)}), "not met")
        self.assertEqual(rr.milestone({"R1": t(True, True), "R3": t(False, False)}), "not met")
        self.assertEqual(rr.milestone({"R1": t(None, False), "R3": t(True, False)}), "incomplete")

    def test_no_runs_is_incomplete(self):
        import tempfile
        import ai_reactive_report as rr
        from compare_seeds import violation_rate
        with tempfile.TemporaryDirectory() as d:
            R = {"R1": rr.improvement(d, violation_rate), "R2": rr.improvement(d, violation_rate),
                 "R3": rr.no_harm(d)}
            self.assertEqual(rr.milestone(R), "incomplete")
            self.assertIn("**incomplete**", rr.to_md(R))



class Gap4Report(unittest.TestCase):
    """gap4_report gives the verdicts that GAP4_PREREG.md defines."""

    def test_verdicts(self):
        import gap4_report as g
        v = lambda g1, partly, g2, g4: {"G1": {"met": g1, "partly": partly}, "G2": {"met": g2},  # noqa: E731
                                         "G4": {"met": g4}}
        self.assertEqual(g.verdict(v(None, False, None, None)), "incomplete")
        self.assertTrue(g.verdict(v(True, True, True, False)).startswith("harms"))
        self.assertTrue(g.verdict(v(False, False, True, True)).startswith("reaches the 5G target"))
        self.assertTrue(g.verdict(v(True, True, False, True)).startswith("improves URLLC within 1 ms in both"))
        self.assertTrue(g.verdict(v(False, True, False, True)).startswith("improves URLLC within 1 ms in one"))
        self.assertEqual(g.verdict(v(False, False, False, True)), "no improvement")

    def test_no_runs_is_incomplete(self):
        import tempfile
        import gap4_report as g
        with tempfile.TemporaryDirectory() as d:
            R = g.judge(d)
            self.assertEqual({R["variants"][k]["verdict"] for k in g.VARIANTS}, {"incomplete"})
            self.assertIn("**Verdict: incomplete**", g.to_md(R))

    def test_only_the_um_runs_get_the_rlc_switch(self):
        import tempfile
        from unittest import mock
        seen = {}

        def fake_run(policy, scenario, seed, out_dir, *args, **kw):
            os.makedirs(out_dir, exist_ok=True)
            seen[os.path.basename(os.path.dirname(out_dir))] = (kw["extra"], kw["numerology"])
            return {"rc": 0, "wall_s": 0.0}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(cc.ns3_bridge, "run", fake_run):
            for cfg in ("orch_nr2", "orch_um_nr2", "orch_nr3"):
                cc.one((d, "stress", cfg, 21))
        self.assertIn("--rlcAm=false", seen["orch_um_nr2"][0])
        self.assertNotIn("--rlcAm=false", seen["orch_nr2"][0])
        self.assertNotIn("--rlcAm=false", seen["orch_nr3"][0])
        self.assertEqual([seen[c][1] for c in ("orch_nr2", "orch_um_nr2", "orch_nr3")], [2, 2, 3])


if __name__ == "__main__":
    unittest.main(verbosity=2)
