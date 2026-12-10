"""
ran_slice_sim.py — slot-level 5G NR test bench for multi-slice resource allocation.

This is NOT a replacement for ns-3: there is no propagation, mobility or HARQ
model. Each slice has a fading spectral efficiency (bits per resource element)
and a packet queue. What it models faithfully is what the orchestrator
controls: who gets which PRBs in each 0.5 ms slot, and the resulting queueing
delay, loss and throughput per slice.

Policies compared:
  shared       — no slicing: one FIFO across all traffic (the current twin's behaviour)
  static       — fixed PRB split, hard isolation, no lending
  priority     — strict 5QI priority, no guarantees, no orchestrator
  orch_reactive  — orchestrator using measured demand only
  orch_predictive— orchestrator + per-slice demand forecast
"""
from collections import deque

import numpy as np

from slice_profiles import CARRIER, nominal_bits_per_prb

SLOT_MS = CARRIER["slot_ms"]
N_PRB = CARRIER["n_prb"]
MAX_DELAY_BIN = 4000  # slots (2 s) — histogram cap


# ── Traffic scenario ──────────────────────────────────────────────────────
def build_traffic(duration_s, rng, active_windows, stress=False):
    """Returns {slice: bits per slot array}. active_windows[slice] = (start_s, end_s)."""
    n = int(duration_s * 1000 / SLOT_MS)
    t = np.arange(n) * SLOT_MS / 1000
    arr = {}

    def video(n_ues_fn, mbps, max_ues, fps=30):
        out = np.zeros(n)
        period = int(round(1000 / fps / SLOT_MS))
        for u in range(max_ues):
            phase = rng.integers(period)
            idx = np.arange(phase, n, period)
            frames = rng.lognormal(0, 0.35, len(idx))
            frames *= mbps * 1e6 / fps / np.exp(0.35 ** 2 / 2)
            active = n_ues_fn(t[idx]) > u
            out[idx[active]] += frames[active]
        return out

    # eMBB-1: 6 UEs @12 Mbps; flash crowd ramps to 22 UEs between 40 s and 55 s, back by 80 s
    def embb1_ues(tt):
        return np.where(tt < 40, 6, np.where(tt < 55, 6 + (tt - 40) / 15 * 16,
                        np.where(tt < 70, 22, np.where(tt < 80, 22 - (tt - 70) / 10 * 16, 6))))
    arr["eMBB-1"] = video(embb1_ues, 12.0, 22)

    # eMBB-2 (tenant C): 4 UEs @ 8 Mbps live video
    arr["eMBB-2"] = video(lambda tt: np.full_like(tt, 4), 8.0, 4)

    # URLLC-1: 40 controllers, 32-byte packets every 2 ms; alarm burst 90-92 s:
    # extra 50 devices, 32 bytes every 1 ms (peak ~11.5 Mbps, inside the 20 Mbps contract)
    # stress=True: 150 extra devices (peak ~24 Mbps, BREACHES the 20 Mbps contract)
    u = np.zeros(n)
    for d in range(40):
        u[rng.integers(4)::4] += 32 * 8
    burst = (t >= 90) & (t < 92)
    for d in range(150 if stress else 50):
        idx = np.arange(rng.integers(2), n, 2)
        u[idx[burst[idx]]] += 32 * 8
    arr["URLLC-1"] = u

    # MIoT-1: 5000 meters, 100-byte reports, mean every 5 s (Poisson);
    # reconnection storm 60-63 s: every meter sends a 100-byte report (~2.1 Mbps total, inside
    # the 3 Mbps contract); stress=True: 400-byte reports (~6 Mbps, BREACHES the contract)
    lam = 5000 / 5 * SLOT_MS / 1000
    m = rng.poisson(lam, n) * 100 * 8.0
    storm = (t >= 60) & (t < 63)
    m[storm] += rng.poisson(5000 / 3 * SLOT_MS / 1000, storm.sum()) * (400 if stress else 100) * 8
    arr["MIoT-1"] = m

    for name, (a, b) in active_windows.items():
        arr[name][(t < a) | (t >= b)] = 0.0
    return arr


def build_channel(names, se_mean, n, rng, rho=0.995, rel_std=0.25):
    """Gauss-Markov fading of spectral efficiency (bits/RE) per slice."""
    out = {}
    for name in names:
        x = np.empty(n)
        x[0] = 0
        noise = rng.normal(0, np.sqrt(1 - rho ** 2), n)
        for i in range(1, n):
            x[i] = rho * x[i - 1] + noise[i]
        se = se_mean[name] * np.clip(1 + rel_std * x, 0.3, 1.8)
        out[name] = nominal_bits_per_prb(1.0) * se
    return out


# ── Per-slice queue ───────────────────────────────────────────────────────
class SliceQueue:
    def __init__(self, pdb_ms, drop_late, buffer_bits):
        self.q = deque()
        self.backlog = 0.0
        self.pdb_slots = pdb_ms / SLOT_MS
        self.drop_late = drop_late
        self.buffer = buffer_bits
        self.reset_window()
        self.hist_total = np.zeros(MAX_DELAY_BIN + 1)
        self.offered_total = self.served_total = self.dropped_total = 0.0

    def reset_window(self):
        self.hist = np.zeros(MAX_DELAY_BIN + 1)
        self.offered = self.served = self.dropped = 0.0
        self.backlog_sum = 0.0
        self.backlog_start = getattr(self, "backlog", 0.0)

    def arrive(self, slot, bits):
        if bits <= 0:
            return
        self.offered += bits
        self.offered_total += bits
        space = self.buffer - self.backlog
        if bits > space:
            self.dropped += bits - space
            self.dropped_total += bits - space
            bits = max(0.0, space)
        if bits > 0:
            self.q.append([slot, bits])
            self.backlog += bits

    def expire(self, slot):
        # a packet served in slot s has delay (s - a + 0.5) slots; drop if it can no longer meet PDB
        if not self.drop_late:
            return
        while self.q and (slot - self.q[0][0] + 0.5) > self.pdb_slots:
            a, b = self.q.popleft()
            self.backlog -= b
            self.dropped += b
            self.dropped_total += b

    def bits_older_than_pdb(self, slot):
        """Bits still queued whose age already exceeds the delay budget."""
        tot = 0.0
        for a, b in self.q:
            if (slot - a + 0.5) > self.pdb_slots:
                tot += b
            else:
                break
        return tot

    def serve(self, slot, cap_bits):
        used = 0.0
        while self.q and cap_bits - used > 1e-9:
            a, b = self.q[0]
            take = min(b, cap_bits - used)
            d = min(int(slot - a + 0.5 + 0.5), MAX_DELAY_BIN)  # delay in slots, rounded up
            self.hist[d] += take
            self.hist_total[d] += take
            used += take
            if take >= b - 1e-9:
                self.q.popleft()
            else:
                self.q[0][1] = b - take
        self.backlog -= used
        self.served += used
        self.served_total += used
        return used


def frac_within(hist, pdb_slots):
    tot = hist.sum()
    if tot <= 0:
        return 1.0
    return hist[: int(np.floor(pdb_slots)) + 1].sum() / tot


def percentile_ms(hist, p):
    tot = hist.sum()
    if tot <= 0:
        return 0.0
    c = np.cumsum(hist) / tot
    return float(np.searchsorted(c, p / 100.0)) * SLOT_MS


# ── Simulation ────────────────────────────────────────────────────────────
def run(policy, specs, traffic, channel, duration_s, orchestrator=None, lifecycle=None):
    n = int(duration_s * 1000 / SLOT_MS)
    names = list(traffic.keys())
    Q = {nm: SliceQueue(specs[nm].profile.latency_ms,
                        drop_late=(specs[nm].slice_type == "URLLC"),
                        buffer_bits=(2e6 if specs[nm].slice_type == "URLLC" else 50e6))
         for nm in names}
    prio_order = sorted(names, key=lambda x: specs[x].qos.priority_level)
    static_q = {"URLLC-1": 0.25, "eMBB-1": 0.45, "MIoT-1": 0.10, "eMBB-2": 0.20}
    quotas = {nm: 0.0 for nm in names}
    active = {nm: True for nm in names}
    windows = []
    life = sorted(lifecycle or [], key=lambda e: e[0])
    li = 0
    ctrl = 200  # slots per control/measurement window (100 ms)

    for s in range(n):
        t_s = s * SLOT_MS / 1000
        while li < len(life) and life[li][0] <= t_s:
            _, fn = life[li]
            fn(orchestrator, active, t_s)
            li += 1

        for nm in names:
            Q[nm].expire(s)
            Q[nm].arrive(s, traffic[nm][s])

        bpp = {nm: channel[nm][s] for nm in names}
        need = {nm: int(np.ceil(Q[nm].backlog / bpp[nm])) if Q[nm].backlog > 0 else 0 for nm in names}
        alloc = {nm: 0 for nm in names}
        left = N_PRB

        if policy == "shared":
            # single FIFO: oldest data first regardless of slice
            heads = {nm: Q[nm].q[0][0] for nm in names if Q[nm].q}
            order = sorted(heads, key=heads.get)
            for nm in order:
                a = min(need[nm], left)
                alloc[nm] = a
                left -= a
        elif policy == "static":
            for nm in names:
                a = min(need[nm], int(static_q[nm] * N_PRB))
                alloc[nm] = a
        elif policy == "priority":
            for nm in prio_order:
                a = min(need[nm], left)
                alloc[nm] = a
                left -= a
        else:  # orchestrated MAC — enforces the slice rules every slot
            act = [nm for nm in prio_order if active[nm]]
            guar = {nm: specs[nm].guaranteed_prb_at(bpp[nm]) for nm in act}  # throughput-based
            # A: guaranteed throughput, in 5QI priority order (who wins if guarantees can't all fit)
            for nm in act:
                a = min(need[nm], int(np.ceil(guar[nm])), left)
                alloc[nm] = a
                left -= a
            # B: delay-critical slices (URLLC) take extra need next, up to max share
            for nm in act:
                if specs[nm].policy.delay_critical:
                    cap = int(specs[nm].policy.max_share * N_PRB)
                    a = max(0, min(need[nm] - alloc[nm], cap - alloc[nm], left))
                    alloc[nm] += a
                    left -= a
            # C: others up to their orchestrator quota, priority order
            for nm in act:
                if not specs[nm].policy.delay_critical:
                    a = max(0, min(need[nm], int(round(quotas.get(nm, 0)))) - alloc[nm])
                    a = min(a, left)
                    alloc[nm] += a
                    left -= a
            # D: lend idle PRBs to backlogged SHARED slices, priority order, within max share
            for nm in act:
                if specs[nm].profile.resourceSharingLevel == "SHARED" and left > 0:
                    cap = int(specs[nm].policy.max_share * N_PRB)
                    a = max(0, min(need[nm] - alloc[nm], left, cap - alloc[nm]))
                    alloc[nm] += a
                    left -= a

        for nm in names:
            if alloc[nm] > 0:
                Q[nm].serve(s, alloc[nm] * bpp[nm])
            Q[nm].backlog_sum += Q[nm].backlog

        if (s + 1) % ctrl == 0:
            win_s = ctrl * SLOT_MS / 1000
            rec = {"t_s": round((s + 1) * SLOT_MS / 1000, 3)}
            kpis = {}
            for nm in names:
                q = Q[nm]
                sp = specs[nm]
                gbr_bits = sp.profile.dLThptPerSlice_guaranteed_mbps * 1e6 * win_s
                # Throughput guarantee met if the slice is keeping up (nothing queued past its
                # delay budget) or it is receiving at least 95% of its guaranteed rate.
                stale = q.bits_older_than_pdb(s + 1)
                tput_ok = (stale <= 0.0) or (q.served >= 0.95 * gbr_bits)
                within = frac_within(q.hist, q.pdb_slots)
                loss = q.dropped / q.offered if q.offered > 0 else 0.0
                in_contract = q.offered <= gbr_bits * 1.0
                if sp.slice_type == "URLLC":
                    tot = q.served + q.dropped
                    delay_ok = ((q.hist[: int(q.pdb_slots) + 1].sum()) / tot) if tot > 0 else 1.0
                    lat_ok = delay_ok >= sp.profile.reliability
                else:
                    delay_ok = within
                    lat_ok = (percentile_ms(q.hist, 95) <= sp.profile.latency_ms) or not in_contract
                # 3GPP QoS targets apply to traffic within the contracted rate
                rel_ok = (loss <= (1 - sp.profile.reliability)) or \
                         (sp.slice_type != "URLLC" and not in_contract)
                rec[nm] = {
                    "active": bool(active[nm]) and (q.offered > 0 or q.backlog > 0),
                    "offered_mbps": q.offered / win_s / 1e6,
                    "served_mbps": q.served / win_s / 1e6,
                    "p95_ms": percentile_ms(q.hist, 95),
                    "p99_ms": percentile_ms(q.hist, 99),
                    "within_pdb": delay_ok, "loss": loss,
                    "tput_ok": bool(tput_ok), "lat_ok": bool(lat_ok), "rel_ok": bool(rel_ok),
                    "in_contract": bool(in_contract),
                    "quota": quotas.get(nm, 0.0),
                }
                kpis[nm] = {"demand_bps": q.offered / win_s, "backlog_bits": q.backlog_sum / ctrl,
                            "bits_per_prb": float(np.mean(channel[nm][s - ctrl + 1: s + 1])),
                            "delay_ok_frac": delay_ok, "tput_ok": tput_ok, "loss_rate": loss}
                q.reset_window()
            if orchestrator is not None:
                quotas = orchestrator.control_step(rec["t_s"], kpis)
            windows.append(rec)

    totals = {}
    for nm in names:
        q = Q[nm]
        sp = specs[nm]
        tot = q.served_total + q.dropped_total
        totals[nm] = {
            "offered_mbps": q.offered_total / duration_s / 1e6,
            "served_mbps": q.served_total / duration_s / 1e6,
            "p50_ms": percentile_ms(q.hist_total, 50),
            "p95_ms": percentile_ms(q.hist_total, 95),
            "p99_ms": percentile_ms(q.hist_total, 99),
            "p99999_ms": percentile_ms(q.hist_total, 99.999),
            "frac_within_pdb_incl_drops": float(q.hist_total[: int(q.pdb_slots) + 1].sum() / tot) if tot else 1.0,
            "loss_rate": q.dropped_total / q.offered_total if q.offered_total else 0.0,
        }
    return windows, totals
