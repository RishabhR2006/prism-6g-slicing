"""
orchestrator.py — slice lifecycle + dynamic RAN resource allocation that obeys slice rules.

Lifecycle (3GPP TS 28.531 provisioning operations, applied to one RAN NSSI):
    allocateNsi  -> admission control, state COMMISSIONED (created, inactive)
    activateNsi  -> state ACTIVE (operation: supervision + modification)
    modifyNsi    -> automatic quota changes each control period (logged)
    deactivateNsi-> state INACTIVE (resources released, instance kept)
    deallocateNsi-> state DECOMMISSIONED

Allocation rules enforced every control period (and audited):
  R1  Sum of quotas never exceeds the carrier (273 PRB).
  R2a Connection-priority slices (min_share > 0, e.g. MIoT) first receive min(need, floor) so
      that their many devices keep access even under contention (connections > throughput).
  R2  Every active slice receives min(need, guaranteed), in 5QI priority order
      if guarantees cannot all fit (e.g. deep fading) — guarantees are never
      taken away to serve another slice's extra demand. The guarantee is the
      contracted throughput (dLThptPerSlice) converted to PRBs at the measured
      link efficiency, so it does not shrink when a slice's channel degrades.
  R3  Delay-critical slices (URLLC) are served next, up to their max share.
  R4  Remaining capacity goes to unmet need in 5QI priority order
      (lower priority level first); ties shared by KPI-weighted SLA risk.
  R5  No slice exceeds its max share; no slice receives PRBs it doesn't need
      beyond its min share (idle PRBs stay in a shared pool the MAC can lend).
  R6  Admission (static): a new slice is accepted only if all contracted guarantees
      still fit within ADMISSION_LIMIT of the carrier.
  R6b Admission (predictive, when predictive=True): the new slice must ALSO fit when the
      slices already running are sized by their forecast demand over the next horizon
      instead of their contract, i.e. sum over active slices of
      max(guarantee, forecast) (capped at each slice's max_share) plus the guarantees of
      committed-but-inactive slices plus the newcomer's guarantee must stay within the
      same limit. R6b can only ever reject what R6 would have accepted; when every
      forecast is at or below its contract it reduces exactly to R6.
  R7  Quota decreases are rate-limited (fast up / slow down) except where a
      decrease is needed to honour R2 for another slice.
  R6c Admission guard (v2.1, set by the closed-loop assurance agent in autonomy.py while a demand
      anomaly is confirmed): the forecast test R6b applies even to a reactive orchestrator, so
      no tenant is admitted into capacity that a surge is already using.
"""
import time
from dataclasses import dataclass, field
from typing import Dict, List


from slice_forecasters import ForecasterBank, HoltForecaster
from slice_profiles import CARRIER, SliceSpec, nominal_bits_per_prb

ADMISSION_LIMIT = 0.85
CONTROL_PERIOD_SLOTS = 200          # 100 ms at 0.5 ms slots (Near-RT RIC timescale)
MAX_DECREASE_PER_PERIOD = 0.25      # R7
SMOOTH = 0.3                        # EWMA weight for new measurements (control stability)
CONNECTIONS_TARGET = 0.99           # share of device reports delivered in time for "connections met"


@dataclass
class SliceInstance:
    spec: SliceSpec
    state: str = "COMMISSIONED"
    quota: float = 0.0
    headroom: float = 1.0
    forecaster: object = field(default_factory=HoltForecaster)
    last_score: float = 1.0
    demand_ewma: float = -1.0
    backlog_ewma: float = 0.0
    bad_periods: int = 0
    last_bpp: float = 0.0   # last observed bits per PRB (for predictive admission, R6b)


class SliceOrchestrator:
    def __init__(self, predictive=True, log=None, forecasters="trained", targets="design",
                 score_against="design", forecaster_file=None, ai=None):
        """predictive=False gives the reactive baseline (measured demand only).
        forecasters="trained" loads the per-slice-type models (models/slice_forecasters.json);
        "holt" uses double exponential smoothing for every slice.
        targets="design" provisions against the stricter 6G-oriented latency targets
        (SliceSpec.sixg, e.g. URLLC 0.5 ms); "contract" uses the 5G ServiceProfile values.
        score_against selects the latency target of the SLA score that drives each slice's
        provisioning margin: "design" (the 6G-oriented target) or "contract" (the SLA itself).
        SLA compliance is always reported against the contract.
        ai: optional prism_ai.controller.AIController (v2.2). When given, its per-slice provisioning
        margin replaces the headroom heuristic; rules R1-R7 still turn needs into quotas and the
        audit still checks every period."""
        self.n_prb = CARRIER["n_prb"]
        self.slices: Dict[str, SliceInstance] = {}
        self.predictive = predictive
        self.targets = targets
        if score_against not in ("design", "contract"):
            raise ValueError("score_against must be 'design' or 'contract'")
        self.score_against = score_against
        self.forecaster_mode = forecasters
        if forecasters == "trained":
            self.bank = ForecasterBank(forecaster_file) if forecaster_file else ForecasterBank()
        else:
            self.bank = None
        self.events: List[dict] = [] if log is None else log
        self.audit_violations: List[dict] = []
        self.audit_checks = 0
        self.step_ms: List[float] = []  # wall-clock decision time per control period
        self.admission_guard = None     # R6c: {"until": t, "reason": ...} while an anomaly is confirmed
        self.ai = ai                    # v2.2 AI decision-maker (None = rule-based margins)
        self.ai_last = None             # its decision for the current period

    # ── Lifecycle (TS 28.531) ─────────────────────────────────────────────
    def _expected_prb(self, s: "SliceInstance") -> float:
        """PRBs this running slice is expected to hold over the next horizon (R6b).

        max(contracted guarantee, forecast demand), capped by the slice's max share so a
        runaway forecast cannot block admission on its own. Falls back to the guarantee
        when no forecast exists yet (no control period has run).
        """
        guar = s.spec.guaranteed_prb()
        fc = getattr(s.forecaster, "forecast", None)
        if fc is None:
            return guar
        try:
            forecast_bps = fc(h=3)
        except Exception:
            return guar
        if not forecast_bps or forecast_bps <= 0:
            return guar
        bpp = s.last_bpp or nominal_bits_per_prb(s.spec.policy.nominal_se_bits_per_re)
        forecast_prb = (forecast_bps * CARRIER["slot_ms"] / 1e3) / bpp
        forecast_prb = min(forecast_prb, s.spec.policy.max_share * self.n_prb)
        return max(guar, forecast_prb)

    def admission_decision(self, spec: SliceSpec) -> dict:
        """R6 / R6b admission test for `spec` against this orchestrator's resources (no side effects)."""
        # RESERVED: capacity held by a TS 28.531 feasibility-check reservation (ts28531.py)
        committed = sum(s.spec.guaranteed_prb() for s in self.slices.values()
                        if s.state in ("COMMISSIONED", "ACTIVE", "RESERVED"))
        need = spec.guaranteed_prb()
        limit = ADMISSION_LIMIT * self.n_prb
        static_ok = committed + need <= limit

        # R6b: re-run the fit with running slices sized by their forecast, not their contract.
        projected = sum(self._expected_prb(s) if s.state == "ACTIVE" else s.spec.guaranteed_prb()
                        for s in self.slices.values()
                        if s.state in ("COMMISSIONED", "ACTIVE", "RESERVED"))
        predictive_ok = projected + need <= limit
        guard = self.admission_guard is not None
        ok = static_ok and (predictive_ok or not (self.predictive or guard))
        return {"committed": committed, "need": need, "limit": limit, "static_ok": static_ok,
                "projected": projected, "predictive_ok": predictive_ok, "guard": guard, "ok": ok}

    def allocate_nsi(self, spec: SliceSpec, t_s: float) -> bool:
        """TS 28.531 allocateNsi - admission control (R6, and R6b when predictive)."""
        return self.commit_allocation(spec, t_s, self.admission_decision(spec))

    def commit_allocation(self, spec: SliceSpec, t_s: float, decision: dict, network_ok=None) -> bool:
        """Log the admission decision and create the slice instance if admitted. In a multi-cell
        network the decision is taken network-wide (`network_ok`, see multicell.py) and every cell
        follows it; the cell's own figures are logged alongside."""
        committed, need, limit = decision["committed"], decision["need"], decision["limit"]
        static_ok, projected = decision["static_ok"], decision["projected"]
        predictive_ok = decision["predictive_ok"]
        ok = decision["ok"] if network_ok is None else bool(network_ok)

        if network_ok is not None:
            own = (f"this cell: guarantees {committed:.0f}+{need:.0f} PRB, forecast occupancy "
                   f"{projected:.0f}+{need:.0f} PRB vs limit {limit:.0f} PRB")
            reason = ("ACCEPTED network-wide" if ok else "REJECTED network-wide") + f" ({own})"
            trigger = "tenant request; network admission control (R6" + (
                "+R6b" if self.predictive else "") + " on the sum over all cells)"
        elif not static_ok:
            reason = (f"REJECTED: guarantees {committed:.0f}+{need:.0f} PRB vs limit {limit:.0f} PRB")
            trigger = "tenant request; admission control (R6: contracted guarantees do not fit)"
        elif not predictive_ok and (self.predictive or decision.get("guard")):
            reason = (f"REJECTED: forecast occupancy {projected:.0f}+{need:.0f} PRB vs limit "
                      f"{limit:.0f} PRB (contracted guarantees would have fit: "
                      f"{committed:.0f}+{need:.0f})")
            trigger = ("tenant request; predictive admission control "
                       "(R6b: forecast demand of running slices leaves no room)")
            if not self.predictive:
                trigger = ("tenant request; admission guard during a confirmed demand anomaly "
                           f"(R6c: {self.admission_guard['reason']})")
        else:
            reason = (f"ACCEPTED: guarantees {committed:.0f}+{need:.0f} PRB, forecast occupancy "
                      f"{projected:.0f}+{need:.0f} PRB vs limit {limit:.0f} PRB")
            trigger = "tenant request; admission control (R6" + ("+R6b)" if self.predictive else ")")

        self._log(t_s, "allocateNsi", spec.name, reason, spec.to_rfc9543(), trigger=trigger)
        self.events[-1]["details"] = {
            "committed_guaranteed_prb": round(committed, 3),
            "projected_forecast_prb": round(projected, 3),
            "requested_prb": round(need, 3),
            "limit_prb": round(limit, 3),
            "static_ok": static_ok,
            "predictive_ok": predictive_ok,
            "predictive_admission": self.predictive,
        }
        if decision.get("guard"):
            self.events[-1]["details"]["admission_guard"] = dict(self.admission_guard)
        if ok:
            fc = self.bank.make(spec.slice_type) if self.bank else HoltForecaster()
            self.slices[spec.name] = SliceInstance(spec, headroom=spec.policy.headroom, forecaster=fc)
            self.events[-1]["details"].update({"forecaster": getattr(fc, "kind", type(fc).__name__),
                                               "slice_type": spec.slice_type})
        return ok

    def activate_nsi(self, name, t_s):
        self.slices[name].state = "ACTIVE"
        self._log(t_s, "activateNsi", name, "ACTIVE", trigger="tenant request after admission")

    def deactivate_nsi(self, name, t_s, trigger="tenant request"):
        s = self.slices[name]
        s.state, s.quota = "INACTIVE", 0.0
        self._log(t_s, "deactivateNsi", name, "INACTIVE, resources released", trigger=trigger)

    def deallocate_nsi(self, name, t_s, trigger="tenant request"):
        self.slices[name].state = "DECOMMISSIONED"
        self._log(t_s, "deallocateNsi", name, "DECOMMISSIONED", trigger=trigger)

    def boost_margin(self, name, t_s, factor, reason):
        """Closed-loop assurance (autonomy.py): raise a running slice's provisioning margin at once,
        without waiting for the two bad periods the SLA feedback needs. The margin then decays back
        through the normal feedback (x0.97 per good period) and never exceeds 3x the policy value."""
        s = self.slices.get(name)
        if s is None or s.state != "ACTIVE":
            return False
        pol = s.spec.policy
        new = min(3.0 * pol.headroom, max(s.headroom, factor * pol.headroom))
        if new <= s.headroom + 1e-12:
            return False
        self._log(t_s, "assurance", name, f"margin {s.headroom:.2f} -> {new:.2f}", trigger=reason)
        s.headroom = new
        return True

    def active(self) -> Dict[str, SliceInstance]:
        return {k: v for k, v in self.slices.items() if v.state == "ACTIVE"}

    # ── Supervision + modification (every control period) ─────────────────
    def control_step(self, t_s: float, kpis: Dict[str, dict]) -> Dict[str, float]:
        """
        kpis[name] = {demand_bps, backlog_bits, bits_per_prb, delay_ok_frac,
                      tput_ok (bool), loss_rate}
        Returns PRB quotas per active slice.
        """
        t0 = time.perf_counter()
        act = self.active()
        need, guar, cap, floor, diag = {}, {}, {}, {}, {}
        ai = self.ai.decide(t_s, kpis, list(act)) if self.ai is not None and kpis else None
        self.ai_last = ai
        for name, s in act.items():
            k = kpis.get(name, {})
            pol, prof = s.spec.policy, s.spec.profile
            bpp = k.get("bits_per_prb") or nominal_bits_per_prb(pol.nominal_se_bits_per_re)
            s.last_bpp = bpp
            raw = k.get("demand_bps", 0.0)
            s.forecaster.update(raw)
            # Smooth noisy 100 ms measurements; delay-critical slices react to the raw peak
            s.demand_ewma = raw if s.demand_ewma < 0 else SMOOTH * raw + (1 - SMOOTH) * s.demand_ewma
            measured = max(raw, s.demand_ewma) if pol.delay_critical else s.demand_ewma
            demand = measured
            forecast = s.forecaster.forecast(h=3)
            if self.predictive:  # provision for the worse of now and ~300 ms ahead
                demand = max(demand, forecast)
            s.backlog_ewma = SMOOTH * k.get("backlog_bits", 0.0) + (1 - SMOOTH) * s.backlog_ewma

            # KPI-weighted SLA score (1 = all met) -> adapt headroom
            score = self._sla_score(s, k)
            s.last_score = score
            prev_headroom = s.headroom
            # debounce: raise the margin only after 2 consecutive bad periods
            s.bad_periods = s.bad_periods + 1 if score < 0.999 else 0
            if s.bad_periods >= 2:
                s.headroom = min(3.0 * pol.headroom, s.headroom * 1.15)
            elif s.bad_periods == 0:
                s.headroom = max(pol.headroom, s.headroom * 0.97)

            slot_s = CARRIER["slot_ms"] / 1e3
            lat_target = self._latency_target(s)
            drain_slots = max(1.0, lat_target / CARRIER["slot_ms"])   # clear backlog within the target
            margin = s.headroom
            ai_margin = ai is not None and ai["margins"].get(name) is not None
            if ai_margin:
                margin = ai["margins"][name]    # the AI's provisioning margin; R1-R7 apply below
            demand_term = (demand * slot_s / bpp) * margin
            backlog_term = s.backlog_ewma / bpp / drain_slots
            n = demand_term + backlog_term
            cap[name] = pol.max_share * self.n_prb
            floor[name] = pol.min_share * self.n_prb
            need[name] = min(max(n, floor[name]), cap[name])
            # guarantee = guaranteed throughput converted at the MEASURED link efficiency
            guar[name] = min(need[name], s.spec.guaranteed_prb_at(bpp))
            diag[name] = {"measured_mbps": measured / 1e6, "forecast_mbps": forecast / 1e6,
                          "forecast_used": self.predictive and forecast > measured + 1e-9,
                          "headroom_raised": not ai_margin and s.headroom > prev_headroom + 1e-12,
                          "sla_score": score,
                          "backlog_dominant": backlog_term > demand_term, "capped": n > cap[name] + 1e-9,
                          "margin": margin, "ai_margin": ai_margin}

        raw = self._allocate(act, need, guar, cap)
        quotas = self._rate_limit(act, raw, guar)
        log_threshold = 0.002 * self.n_prb  # 0.55 PRB on 273 PRB; 0.024 symbols on the ns-3 carrier
        for name, q in quotas.items():
            if abs(q - act[name].quota) > log_threshold:
                d = diag[name]
                self._log(t_s, "modifyNsi", name, f"quota {act[name].quota:.2f} -> {q:.2f} PRB",
                          trigger=self._modify_reason(q, act[name].quota, raw[name], need[name], d),
                          details={"measured_demand_mbps": round(d["measured_mbps"], 3),
                                   "forecast_demand_mbps": round(d["forecast_mbps"], 3),
                                   "need_prb": round(need[name], 3), "guaranteed_prb": round(guar[name], 3),
                                   "sla_score": round(d["sla_score"], 3),
                                   "margin": round(d["margin"], 3), "ai_margin": d["ai_margin"]})
            act[name].quota = q
        self._audit(t_s, act, raw, quotas, need, guar, cap)
        self.step_ms.append((time.perf_counter() - t0) * 1e3)
        return quotas

    @staticmethod
    def _modify_reason(q, prev, raw_q, need_q, d):
        reasons = []
        if q > prev:
            if d["forecast_used"]:
                reasons.append("forecast: demand expected to rise within 300 ms")
            if d["headroom_raised"]:
                reasons.append(f"SLA risk: KPI-weighted score {d['sla_score']:.2f} < 1, margin raised")
            if d["backlog_dominant"]:
                reasons.append("queued backlog above delay budget share")
            if not reasons:
                reasons.append("measured demand increased")
        else:
            reasons.append("measured demand decreased" if not d["forecast_used"] else "demand decreasing")
            if q > raw_q + 1e-9:
                reasons.append("gradual release (R7)")
        if d["capped"]:
            reasons.append("need capped at max share (R5)")
        if raw_q + 1e-9 < need_q:
            reasons.append("contention: higher-priority guarantees served first (R2-R4)")
        if d.get("ai_margin"):
            reasons.insert(0, f"AI policy: provisioning margin {d['margin']:.2f}")
        return "; ".join(reasons)

    def _allocate(self, act, need, guar, cap):
        N = self.n_prb
        q = {n: 0.0 for n in act}
        prio = sorted(act, key=lambda x: act[x].spec.qos.priority_level)
        # R2a: access floor for connection-priority slices (many devices > per-device throughput)
        floors = self._floors(act, need)
        for n in act:
            q[n] = floors[n]
        left = N - sum(floors.values())
        # R2: guarantees next, in 5QI priority order (decides the winner if they can't all fit)
        for n in prio:
            add = max(0.0, min(guar[n] - q[n], left))
            q[n] += add
            left -= add
        # R3: delay-critical slices next
        for n in sorted(act, key=lambda x: act[x].spec.qos.priority_level):
            if act[n].spec.policy.delay_critical:
                add = min(need[n] - q[n], left)
                q[n] += max(0.0, add)
                left -= max(0.0, add)
        # R4: rest by 5QI priority level; equal levels split by SLA risk * KPI weight
        levels = sorted({act[n].spec.qos.priority_level for n in act})
        for lvl in levels:
            group = [n for n in act if act[n].spec.qos.priority_level == lvl and need[n] > q[n]]
            while group and left > 1e-6:
                risk = {n: (2.0 - act[n].last_score) for n in group}
                tot = sum(risk.values())
                given = 0.0
                for n in group:
                    add = min(need[n] - q[n], left * risk[n] / tot)
                    q[n] += add
                    given += add
                left -= given
                group = [n for n in group if need[n] - q[n] > 1e-6]
                if given < 1e-6:
                    break
        # R5: never above cap
        return {n: min(q[n], cap[n]) for n in act}

    def _latency_target(self, s: SliceInstance) -> float:
        if self.targets == "design" and s.spec.sixg is not None:
            return min(s.spec.sixg.latency_ms, s.spec.profile.latency_ms)
        return s.spec.profile.latency_ms

    def _floors(self, act, need):
        return {n: min(need[n], act[n].spec.policy.min_share * self.n_prb) for n in act}

    def _rate_limit(self, act, quotas, guar):
        out = {}
        for n, q in quotas.items():
            prev = act[n].quota
            if q < prev:
                q = max(q, prev * (1 - MAX_DECREASE_PER_PERIOD))
            out[n] = q
        # a slow decrease must not break R1 / R2 for others: trim non-guaranteed excess
        over = sum(out.values()) - self.n_prb
        if over > 0:
            for n in sorted(out, key=lambda x: -act[x].spec.qos.priority_level):  # lowest priority first
                trim = min(over, out[n] - quotas[n])
                if trim > 0:
                    out[n] -= trim
                    over -= trim
                if over <= 1e-9:
                    break
        return out

    def _sla_score(self, s: SliceInstance, k: dict) -> float:
        if not k:
            return 1.0
        prof, w = s.spec.profile, s.spec.policy.kpi_weights
        # latency judged against the design target when configured and measured, else the contract
        use_design = self.targets == "design" and self.score_against == "design"
        delay_ok = k.get("delay_ok_frac_design") if use_design else None
        delay_ok = k.get("delay_ok_frac", 1.0) if delay_ok is None else delay_ok
        met = {
            "latency": delay_ok >= (prof.reliability if s.spec.slice_type == "URLLC" else 0.95),
            "throughput": bool(k.get("tput_ok", True)),
            "reliability": k.get("loss_rate", 0.0) <= (1 - prof.reliability),
            # device reports delivered within the latency budget = devices kept connected
            "connections": k.get("devices_served_frac", k.get("delay_ok_frac", 1.0)) >= CONNECTIONS_TARGET,
        }
        return sum(w.get(kpi, 0.0) * float(v) for kpi, v in met.items())

    # ── Rule audit ────────────────────────────────────────────────────────
    def _audit(self, t_s, act, raw, q, need, guar, cap):
        """R1/R2/R5 checked on final quotas; R3/R4 checked on the allocation
        decision (before the R7 slow-down, which is an explicit exception)."""
        self.audit_checks += 1
        tol = 1e-6

        def fail(rule, msg):
            self.audit_violations.append({"t_s": round(t_s, 3), "rule": rule, "detail": msg})

        if sum(q.values()) > self.n_prb + tol:
            fail("R1", f"sum quotas {sum(q.values()):.1f} > {self.n_prb}")
        floors = self._floors(act, need)
        total_floor = sum(floors.values())
        higher = 0.0  # guaranteed PRBs (beyond floors) of higher-priority slices
        for n in sorted(act, key=lambda x: act[x].spec.qos.priority_level):
            if q[n] + tol < floors[n]:
                fail("R2a", f"{n} quota {q[n]:.1f} < access floor {floors[n]:.1f}")
            extra_g = max(0.0, guar[n] - floors[n])
            owed = floors[n] + min(extra_g, max(0.0, self.n_prb - total_floor - higher))
            if q[n] + tol < owed:
                fail("R2", f"{n} quota {q[n]:.1f} < guaranteed need {owed:.1f}")
            higher += extra_g
            if q[n] > cap[n] + tol:
                fail("R5", f"{n} quota {q[n]:.1f} > cap {cap[n]:.1f}")
        base = {n: max(guar[n], floors[n]) for n in act}
        spare = self.n_prb - sum(raw.values())
        for hi in act:
            short = need[hi] - raw[hi]
            if short <= 1e-3:
                continue
            if spare > 1e-3 and raw[hi] < cap[hi] - 1e-3:
                fail("R4", f"{hi} short {short:.1f} PRB while {spare:.1f} PRB unallocated")
            for lo in act:
                if act[lo].spec.qos.priority_level > act[hi].spec.qos.priority_level \
                        and raw[lo] - base[lo] > 1e-3:
                    fail("R4", f"{lo} (priority {act[lo].spec.qos.priority_level}) holds "
                               f"{raw[lo] - base[lo]:.1f} extra PRB while {hi} "
                               f"(priority {act[hi].spec.qos.priority_level}) short {short:.1f}")
        for dc in act:  # R3: delay-critical need met before any non-critical extra
            if act[dc].spec.policy.delay_critical and need[dc] - raw[dc] > 1e-3:
                for n in act:
                    if not act[n].spec.policy.delay_critical and raw[n] - base[n] > 1e-3:
                        fail("R3", f"{n} holds extra PRB while delay-critical {dc} short")

    def _log(self, t_s, op, name, msg, rfc=None, trigger=None, details=None):
        e = {"t_s": round(t_s, 3), "operation": op, "slice": name, "result": msg}
        if trigger:
            e["trigger"] = trigger
        if details:
            e["details"] = details
        if rfc:
            e["rfc9543"] = rfc
        self.events.append(e)
