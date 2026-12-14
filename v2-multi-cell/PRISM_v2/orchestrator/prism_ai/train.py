"""Train the PRISM AI decision-maker (needs PyTorch; run on the Windows side, prism-env).

    python -m prism_ai.train --out models/ai                       # default data: v1 + v1.1 runs
    python -m prism_ai.train --roots <v2.2 run folders> ... --out models/ai

Steps
1. Examples from every orchestrated run under --roots (data.py).
2. Split by seed: --val-seeds are held out from all fitting (default 6,7,8 and 107,108).
3. Outcome model: an ensemble of K MLPs (bootstrap resamples, different initialisations) maps
   (slice state, action reaching the RAN next period) -> P(SLA violation next period), symbol share
   and served/offered next period. Validated on the held-out seeds (AUC, Brier score, calibration,
   predicted vs actual violations per run).
4. Data support: a URLLC back-off level is allowed only if the training data contain at least
   `min_backoff_support` URLLC periods with it; margins outside the recorded range are
   discouraged by the ensemble-disagreement penalty.
5. Policy: an MLP maps the slice state to a provisioning margin and back-off preferences. It is
   trained to maximise the model-predicted reward (one control period ahead)
       r = -P(violation) - lam * disagreement - beta_sym * symbol share (URLLC) - beta_quota * quota
   averaged over the ensemble, with the quota computed from the margin the way the orchestrator
   does (need = demand * margin + backlog term, clipped to floor/cap, rate limit R7).
6. Export: policy.json (plain-Python runnable, with a self-test vector), outcome_model.json,
   validation.json and MODEL_CARD.md.

Why one period ahead: the decision is re-taken every 100 ms, URLLC's budget is 1 ms and eMBB's
10-100 ms, so an action mainly shows in the next period; slower effects (backlog, forecasts) enter
through the state. This is a contextual-bandit form of model-based policy optimisation.
"""
import argparse
import datetime
import hashlib
import json
import math
import os
import sys
import time

import numpy as np
import torch
import torch.nn as nn

HERE = os.path.dirname(os.path.abspath(__file__))
ORCH = os.path.dirname(HERE)
if ORCH not in sys.path:
    sys.path.insert(0, ORCH)

from prism_ai import data as D           # noqa: E402
from prism_ai import features as F       # noqa: E402

REPO = os.path.abspath(os.path.join(ORCH, "..", "..", ".."))
DEFAULT_ROOTS = [os.path.join(REPO, "v1-single-cell", "reports", "ns3_reference", "runs"),
                 os.path.join(REPO, "v1.1-milestones", "runs")]
HYPER = dict(ensemble=5, hidden=128, epochs=60, batch=512, lr=1e-3, weight_decay=1e-4, patience=8,
             policy_hidden=48, policy_epochs=40, policy_lr=3e-3, lam_uncert=1.0, beta_sym=0.1,
             beta_quota=0.001, min_backoff_support=500, seed=7)
SLOT_S = 0.25e-3


# ---------------------------------------------------------------------------- arrays
def arrays(ex):
    X = np.array([e["state"] + e["action"] for e in ex], dtype=np.float32)
    Y = np.array([[e["y_viol"], e["y_sym"], e["y_served"]] for e in ex], dtype=np.float32)
    return X, Y


def standardiser(X):
    mu = X.mean(0)
    sd = X.std(0)
    sd[sd < 1e-3] = 1.0          # constant inputs (e.g. one back-off level only) pass unscaled
    return mu.astype(np.float32), sd.astype(np.float32)


# ---------------------------------------------------------------------------- outcome model
class Outcome(nn.Module):
    def __init__(self, d_in, h, mu, sd):
        super().__init__()
        self.register_buffer("mu", torch.tensor(mu))
        self.register_buffer("sd", torch.tensor(sd))
        self.net = nn.Sequential(nn.Linear(d_in, h), nn.ReLU(), nn.Linear(h, h), nn.ReLU(), nn.Linear(h, 3))

    def forward(self, x):
        return self.net((x - self.mu) / self.sd)


def outcome_loss(out, y):
    bce = nn.functional.binary_cross_entropy_with_logits(out[:, 0], y[:, 0])
    return bce + nn.functional.mse_loss(out[:, 1], y[:, 1]) + 0.5 * nn.functional.mse_loss(out[:, 2], y[:, 2]), bce


def fit_member(k, Xtr, Ytr, Xva, Yva, mu, sd, H, log):
    g = torch.Generator().manual_seed(H["seed"] * 100 + k)
    torch.manual_seed(H["seed"] * 100 + k)
    n = len(Xtr)
    boot = torch.randint(0, n, (n,), generator=g)
    xt, yt = torch.tensor(Xtr)[boot], torch.tensor(Ytr)[boot]
    xv, yv = torch.tensor(Xva), torch.tensor(Yva)
    m = Outcome(Xtr.shape[1], H["hidden"], mu, sd)
    opt = torch.optim.Adam(m.parameters(), lr=H["lr"], weight_decay=H["weight_decay"])
    best, best_state, bad = float("inf"), None, 0
    for ep in range(H["epochs"]):
        m.train()
        perm = torch.randperm(n, generator=g)
        for i in range(0, n, H["batch"]):
            idx = perm[i:i + H["batch"]]
            loss, _ = outcome_loss(m(xt[idx]), yt[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()
        m.eval()
        with torch.no_grad():
            vl, vbce = outcome_loss(m(xv), yv)
        if vl.item() < best - 1e-5:
            best, bad = vl.item(), 0
            best_state = {kk: v.clone() for kk, v in m.state_dict().items()}
        else:
            bad += 1
            if bad >= H["patience"]:
                break
    m.load_state_dict(best_state)
    log(f"  member {k}: {ep + 1} epochs, best validation loss {best:.4f}")
    return m


def ens_predict(models, X):
    with torch.no_grad():
        outs = torch.stack([m(X) for m in models])          # K x N x 3
    p = torch.sigmoid(outs[:, :, 0])
    return p, outs[:, :, 1], outs[:, :, 2]


# ---------------------------------------------------------------------------- metrics (numpy)
def auc(y, s):
    y = np.asarray(y)
    s = np.asarray(s)
    pos, neg = y.sum(), len(y) - y.sum()
    if pos == 0 or neg == 0:
        return None
    order = np.argsort(s, kind="mergesort")
    ranks = np.empty(len(s))
    sorted_s = s[order]
    i = 0
    while i < len(s):                     # average ranks for ties
        j = i
        while j + 1 < len(s) and sorted_s[j + 1] == sorted_s[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0 + 1
        i = j + 1
    return float((ranks[y == 1].sum() - pos * (pos + 1) / 2) / (pos * neg))


def avg_precision(y, s):
    y = np.asarray(y)
    order = np.argsort(-np.asarray(s), kind="mergesort")
    y = y[order]
    tp = np.cumsum(y)
    prec = tp / np.arange(1, len(y) + 1)
    return float((prec * y).sum() / max(1, y.sum()))


def validation_report(models, ex_va, Xva, Yva):
    p, sym, srv = ens_predict(models, torch.tensor(Xva))
    pm = p.mean(0).numpy()
    y = Yva[:, 0]
    rep = {"examples": int(len(y)), "violations": int(y.sum()), "by_type": {}, "calibration": [], "per_run": []}
    base = y.mean()
    rep["overall"] = {"auc": auc(y, pm), "avg_precision": avg_precision(y, pm), "base_rate": float(base),
                      "brier": float(((pm - y) ** 2).mean()), "brier_base_rate": float(base * (1 - base)),
                      "persistence_auc": auc(y, np.array([e["viol_now"] for e in ex_va])),
                      "sym_share_mae": float(np.abs(sym.mean(0).numpy() - Yva[:, 1]).mean()),
                      "served_ratio_mae": float(np.abs(srv.mean(0).numpy() - Yva[:, 2]).mean())}
    for t in F.TYPES:
        idx = np.array([e["type"] == t for e in ex_va])
        if idx.sum() == 0:
            continue
        yt, pt = y[idx], pm[idx]
        rep["by_type"][t] = {"examples": int(idx.sum()), "violations": int(yt.sum()), "auc": auc(yt, pt),
                             "avg_precision": avg_precision(yt, pt) if yt.sum() else None,
                             "base_rate": float(yt.mean()), "brier": float(((pt - yt) ** 2).mean()),
                             "brier_base_rate": float(yt.mean() * (1 - yt.mean())),
                             "persistence_auc": auc(yt, np.array([e["viol_now"] for e, k in zip(ex_va, idx) if k]))}
    edges = [0, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0001]
    for a, b in zip(edges[:-1], edges[1:]):
        idx = (pm >= a) & (pm < b)
        if idx.sum():
            rep["calibration"].append({"bin": [a, min(b, 1.0)], "n": int(idx.sum()),
                                       "predicted": float(pm[idx].mean()), "observed": float(y[idx].mean())})
    runs = sorted(set(e["run"] for e in ex_va))
    for r in runs:
        idx = np.array([e["run"] == r for e in ex_va])
        rep["per_run"].append({"run": os.path.relpath(r, REPO).replace("\\", "/"), "examples": int(idx.sum()),
                               "violations_actual": int(y[idx].sum()),
                               "violations_predicted": float(pm[idx].sum())})
    act = np.array([x["violations_actual"] for x in rep["per_run"]], dtype=float)
    pred = np.array([x["violations_predicted"] for x in rep["per_run"]])
    rep["per_run_summary"] = {"runs": len(runs), "mean_abs_error": float(np.abs(act - pred).mean()),
                              "actual_total": float(act.sum()), "predicted_total": float(pred.sum()),
                              "correlation": float(np.corrcoef(act, pred)[0, 1]) if len(runs) > 2 and act.std() > 0 else None}
    return rep


# ---------------------------------------------------------------------------- policy
class Policy(nn.Module):
    def __init__(self, d_in, h, n_levels, mu, sd):
        super().__init__()
        self.register_buffer("mu", torch.tensor(mu))
        self.register_buffer("sd", torch.tensor(sd))
        self.net = nn.Sequential(nn.Linear(d_in, h), nn.Tanh(), nn.Linear(h, h), nn.Tanh(), nn.Linear(h, 1 + n_levels))

    def forward(self, x):
        return self.net((x - self.mu) / self.sd)


def slice_constants():
    from slice_profiles import catalogue
    c = {}
    for n, s in catalogue().items():
        lat = min(s.sixg.latency_ms, s.profile.latency_ms) if s.sixg is not None else s.profile.latency_ms
        c[n] = {"floor": s.policy.min_share * F.SYM_PER_SLOT, "cap": s.policy.max_share * F.SYM_PER_SLOT,
                "drain": max(1.0, lat / (SLOT_S * 1e3)), "headroom": s.policy.headroom}
    return c


def policy_tensors(ex):
    C = slice_constants()
    cols = {k: torch.tensor([e[k] for e in ex], dtype=torch.float32)
            for k in ("demand_est_bps", "demand_bps", "bits_per_prb", "backlog_bits", "quota_now")}
    cols["floor"] = torch.tensor([C[e["slice"]]["floor"] for e in ex])
    cols["cap"] = torch.tensor([C[e["slice"]]["cap"] for e in ex])
    cols["drain"] = torch.tensor([C[e["slice"]]["drain"] for e in ex])
    cols["urllc"] = torch.tensor([1.0 if e["type"] == "URLLC" else 0.0 for e in ex])
    cols["state"] = torch.tensor([e["state"] for e in ex], dtype=torch.float32)
    return cols


def quota_of(margin, c):
    bps = c["bits_per_prb"].clamp(min=1.0)
    need = c["demand_est_bps"] * SLOT_S / bps * margin + c["backlog_bits"] / bps / c["drain"]
    q = torch.minimum(torch.maximum(need, c["floor"]), c["cap"])
    return torch.maximum(q, (1 - 0.25) * c["quota_now"])          # rate limit R7


def action_tensor(q, c, backoff):
    cap_bps = q * c["bits_per_prb"].clamp(min=1.0) * F.SLOTS_PER_S
    ratio = (cap_bps / c["demand_bps"].clamp(min=1e3)).clamp(0.05, 50.0)
    return torch.stack([q / F.SYM_PER_SLOT, torch.log(ratio) / 4.0, backoff * c["urllc"] / 10.0], 1)


def reward(models, c, q, backoff, H):
    x = torch.cat([c["state"], action_tensor(q, c, backoff)], 1)
    outs = torch.stack([m(x) for m in models])
    p = torch.sigmoid(outs[:, :, 0])
    sym = outs[:, :, 1]
    return -(p.mean(0) + H["lam_uncert"] * p.std(0) + H["beta_sym"] * sym.mean(0) * c["urllc"]
             + H["beta_quota"] * q / F.SYM_PER_SLOT)


def expected_reward(pol, models, c, allowed_mask, H):
    out = pol(c["state"])
    margin = F.MARGIN_MIN + (F.MARGIN_MAX - F.MARGIN_MIN) * torch.sigmoid(out[:, 0])
    q = quota_of(margin, c)
    logits = out[:, 1:].masked_fill(~allowed_mask, -1e9)
    pi = torch.softmax(logits, 1)
    levels = torch.tensor(F.BACKOFF_LEVELS, dtype=torch.float32)
    r = torch.zeros(len(q))
    for j, b in enumerate(levels):
        if not allowed_mask[j]:
            continue
        rb = reward(models, c, q, b.expand(len(q)), H)
        r = r + torch.where(c["urllc"] > 0, pi[:, j] * rb, rb / allowed_mask.sum())
    return r, margin, pi


def train_policy(models, ex_tr, ex_va, allowed, mu_s, sd_s, H, log):
    for m in models:
        for p in m.parameters():
            p.requires_grad_(False)
    torch.manual_seed(H["seed"])
    ctr, cva = policy_tensors(ex_tr), policy_tensors(ex_va)
    mask = torch.tensor([b in allowed for b in F.BACKOFF_LEVELS])
    pol = Policy(F.STATE_DIM, H["policy_hidden"], len(F.BACKOFF_LEVELS), mu_s, sd_s)
    opt = torch.optim.Adam(pol.parameters(), lr=H["policy_lr"])
    n = len(ex_tr)
    for ep in range(H["policy_epochs"]):
        perm = torch.randperm(n)
        for i in range(0, n, 2048):
            idx = perm[i:i + 2048]
            cb = {k: v[idx] for k, v in ctr.items()}
            r, _, _ = expected_reward(pol, models, cb, mask, H)
            loss = -r.mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
        if ep % 10 == 9 or ep == H["policy_epochs"] - 1:
            with torch.no_grad():
                rv, _, _ = expected_reward(pol, models, cva, mask, H)
            log(f"  policy epoch {ep + 1}: predicted reward on held-out seeds {rv.mean().item():.5f}")
    return pol, cva, mask


def compare_with_recorded(pol, models, ex_va, cva, mask, H):
    """Model-predicted objective of the recorded (rule-based) actions vs the learned policy on the
    held-out seeds. Model-based estimate: it shows what the policy expects, not a measured gain."""
    q_rec = torch.tensor([e["quota_next"] for e in ex_va])
    b_rec = torch.tensor([float(e["backoff"]) for e in ex_va])
    with torch.no_grad():
        x = torch.cat([cva["state"], torch.tensor([e["action"] for e in ex_va])], 1)
        p_rec = torch.stack([torch.sigmoid(m(x)[:, 0]) for m in models]).mean(0)
        r_rec = reward(models, cva, q_rec, b_rec, H)
        out = pol(cva["state"])
        margin = F.MARGIN_MIN + (F.MARGIN_MAX - F.MARGIN_MIN) * torch.sigmoid(out[:, 0])
        q = quota_of(margin, cva)
        logits = out[:, 1:].masked_fill(~mask, -1e9)
        b_pol = torch.tensor(F.BACKOFF_LEVELS, dtype=torch.float32)[logits.argmax(1)] * cva["urllc"]
        r_pol = reward(models, cva, q, b_pol, H)
        xp = torch.cat([cva["state"], action_tensor(q, cva, b_pol)], 1)
        p_pol = torch.stack([torch.sigmoid(m(xp)[:, 0]) for m in models]).mean(0)
    res = {"recorded_reward": r_rec.mean().item(), "policy_reward": r_pol.mean().item(),
           "recorded_pred_violation_rate": p_rec.mean().item(), "policy_pred_violation_rate": p_pol.mean().item(),
           "actual_violation_rate": float(np.mean([e["y_viol"] for e in ex_va])), "by_type": {}}
    for t in F.TYPES:
        idx = torch.tensor([e["type"] == t for e in ex_va])
        if idx.sum() == 0:
            continue
        res["by_type"][t] = {"recorded_quota_mean": q_rec[idx].mean().item(), "policy_quota_mean": q[idx].mean().item(),
                             "policy_margin_mean": margin[idx].mean().item(),
                             "recorded_pred_violation": p_rec[idx].mean().item(),
                             "policy_pred_violation": p_pol[idx].mean().item()}
        if t == "URLLC":
            res["by_type"][t]["policy_backoff_counts"] = {
                str(int(b)): int((b_pol[idx] == b).sum()) for b in F.BACKOFF_LEVELS}
    return res


def best_fixed_backoff(models, ex_va, cva, allowed, H):
    idx = [i for i, e in enumerate(ex_va) if e["type"] == "URLLC"]
    if not idx:
        return F.DEFAULT_BACKOFF, {}
    c = {k: v[idx] for k, v in cva.items()}
    q = torch.tensor([ex_va[i]["quota_next"] for i in idx])
    scores = {}
    with torch.no_grad():
        for b in sorted(allowed):
            scores[b] = reward(models, c, q, torch.full((len(idx),), float(b)), H).mean().item()
    return max(scores, key=scores.get), {str(k): v for k, v in scores.items()}


# ---------------------------------------------------------------------------- export
def export_mlp(model, acts):
    lin = [m for m in model.net if isinstance(m, nn.Linear)]
    return {"in_mean": model.mu.tolist(), "in_std": model.sd.tolist(),
            "layers": [{"w": L.weight.detach().tolist(), "b": L.bias.detach().tolist(), "act": a}
                       for L, a in zip(lin, acts)]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--roots", nargs="+", default=DEFAULT_ROOTS)
    ap.add_argument("--out", default=os.path.join(ORCH, "models", "ai"))
    ap.add_argument("--val-seeds", default="6,7,8,107,108")
    ap.add_argument("--processes", type=int, default=8)
    ap.add_argument("--exclude-seeds", default="21-28",
                    help="seeds never used for training (the AI evaluation seeds, AI_PREREG.md)")
    a = ap.parse_args(argv)
    H = dict(HYPER)
    torch.set_num_threads(max(1, os.cpu_count() or 1))
    np.random.seed(H["seed"])
    os.makedirs(a.out, exist_ok=True)
    lines = []

    def log(s):
        print(s, flush=True)
        lines.append(s)

    t0 = time.time()
    runs, ex = D.load_examples(a.roots, processes=a.processes)
    lo, _, hi = a.exclude_seeds.partition("-")
    banned = set(range(int(lo), int(hi or lo) + 1)) if lo else set()
    n0 = len(ex)
    ex = [e for e in ex if e["seed"] not in banned]
    runs = [r for r in runs if r["seed"] not in banned]
    if n0 != len(ex):
        log(f"excluded {n0 - len(ex)} examples from evaluation seeds {sorted(banned)}")
    if not ex:
        raise SystemExit("no training examples found under " + ", ".join(a.roots))
    val = {int(s) for s in a.val_seeds.split(",") if s}
    ex_tr = [e for e in ex if e["seed"] not in val]
    ex_va = [e for e in ex if e["seed"] in val]
    log(f"{len(runs)} runs, {len(ex)} examples ({len(ex_tr)} training, {len(ex_va)} held out: seeds {sorted(val)}),"
        f" loaded in {time.time() - t0:.0f} s")
    explored = sum(1 for e in ex if e["backoff_explored"] is not None)
    support = {b: sum(1 for e in ex_tr if e["type"] == "URLLC" and e["backoff"] == b) for b in F.BACKOFF_LEVELS}
    allowed = sorted(b for b, n in support.items() if n >= H["min_backoff_support"])
    if not allowed:
        allowed = [F.DEFAULT_BACKOFF]
    log(f"URLLC back-off levels in the training data: {support} -> allowed {allowed}")

    Xtr, Ytr = arrays(ex_tr)
    Xva, Yva = arrays(ex_va)
    mu, sd = standardiser(Xtr)
    log(f"outcome ensemble: {H['ensemble']} x MLP {Xtr.shape[1]}-{H['hidden']}-{H['hidden']}-3")
    models = [fit_member(k, Xtr, Ytr, Xva, Yva, mu, sd, H, log) for k in range(H["ensemble"])]
    rep = validation_report(models, ex_va, Xva, Yva)
    o = rep["overall"]
    log(f"held-out: AUC {o['auc']:.3f} (persistence {o['persistence_auc']:.3f}), avg precision "
        f"{o['avg_precision']:.3f} vs base rate {o['base_rate']:.4f}, Brier {o['brier']:.5f} vs {o['brier_base_rate']:.5f}")
    for t, r in rep["by_type"].items():
        log(f"  {t}: AUC {r['auc'] if r['auc'] is None else round(r['auc'], 3)} "
            f"(persistence {r['persistence_auc'] if r['persistence_auc'] is None else round(r['persistence_auc'], 3)}), "
            f"{r['violations']} violations in {r['examples']}")
    s = rep["per_run_summary"]
    log(f"  per run: actual {s['actual_total']:.0f} vs predicted {s['predicted_total']:.1f} violations, "
        f"mean abs error {s['mean_abs_error']:.1f}, correlation {s['correlation']}")

    mu_s, sd_s = mu[:F.STATE_DIM], sd[:F.STATE_DIM]
    log(f"policy: MLP {F.STATE_DIM}-{H['policy_hidden']}-{H['policy_hidden']}-{1 + len(F.BACKOFF_LEVELS)}, "
        f"lam {H['lam_uncert']}, beta_sym {H['beta_sym']}, beta_quota {H['beta_quota']}")
    pol, cva, mask = train_policy(models, ex_tr, ex_va, set(allowed), mu_s, sd_s, H, log)
    cmp = compare_with_recorded(pol, models, ex_va, cva, mask, H)
    log(f"held-out, model-predicted violation rate: recorded actions {cmp['recorded_pred_violation_rate']:.4f}, "
        f"policy {cmp['policy_pred_violation_rate']:.4f} (actual {cmp['actual_violation_rate']:.4f})")
    bstar, bscores = best_fixed_backoff(models, ex_va, cva, set(allowed), H)
    log(f"best fixed URLLC back-off by the model: {bstar} {bscores}")

    # self-test vector: plain-Python inference must reproduce these outputs
    rng = np.random.default_rng(H["seed"])
    xs = Xva[rng.choice(len(Xva), 8, replace=False), :F.STATE_DIM]
    with torch.no_grad():
        ys = pol(torch.tensor(xs)).numpy()
    run_list = sorted(os.path.relpath(r["dir"], REPO).replace("\\", "/") for r in runs)
    meta = {"created": datetime.datetime.now().isoformat(timespec="seconds"),
            "feature_version": F.FEATURE_VERSION, "runs": len(runs), "examples": len(ex),
            "training_examples": len(ex_tr), "heldout_seeds": sorted(val),
            "data_sha256": hashlib.sha256("\n".join(run_list).encode()).hexdigest()[:16],
            "trained_on_v22_collect": explored > 0, "explored_examples": explored,
            "all_seeds": sorted({e["seed"] for e in ex}), "excluded_seeds": sorted(banned),
            "backoff_support": {str(k): v for k, v in support.items()},
            "best_fixed_backoff": int(bstar), "hyper": H, "torch": torch.__version__}
    policy = {"feature_version": F.FEATURE_VERSION, "policy": export_mlp(pol, ["tanh", "tanh", "linear"]),
              "backoff_levels": list(F.BACKOFF_LEVELS), "backoff_allowed": allowed,
              "margin_range": [F.MARGIN_MIN, F.MARGIN_MAX], "meta": meta,
              "selftest": {"x": xs.tolist(), "y": ys.tolist()}}
    with open(os.path.join(a.out, "policy.json"), "w", newline="\n") as f:
        json.dump(policy, f)
    with open(os.path.join(a.out, "outcome_model.json"), "w", newline="\n") as f:
        json.dump({"feature_version": F.FEATURE_VERSION, "outputs": ["violation_logit", "sym_share", "served_ratio"],
                   "members": [export_mlp(m, ["relu", "relu", "linear"]) for m in models]}, f)
    with open(os.path.join(a.out, "validation.json"), "w", newline="\n") as f:
        json.dump({"meta": meta, "outcome_validation": rep, "policy_vs_recorded": cmp,
                   "fixed_backoff_scores": bscores, "runs": run_list}, f, indent=1)
    with open(os.path.join(a.out, "train_log.txt"), "w", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    log(f"saved to {a.out} in {time.time() - t0:.0f} s")
    return policy, rep, cmp


if __name__ == "__main__":
    main()
