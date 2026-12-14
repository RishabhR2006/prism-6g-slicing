"""
multicell.py — PRISM orchestrator for a multi-cell RAN (v2).

One SliceOrchestrator per NR cell: each cell has its own resource pool, so its allocation rules
(R1-R7), per-slice forecasters, SLA-driven margins and rule audit run on that cell's own demand,
backlog and link efficiency. The TS 28.531 lifecycle is network-wide:

  allocateNsi   admission against the network's total capacity: R6 (contracted guarantees) and,
                when predictive, R6b (forecast occupancy of running slices) are checked on the SUM
                over all cells, so a temporary hotspot in one cell does not veto a tenant whose
                traffic is spread over the network (per-cell hotspots are handled by each cell's
                allocation). With identical cells this is exactly the single-cell rule.
  activateNsi / deactivateNsi / deallocateNsi   applied to every cell

The per-slice SLA status measured network-wide by ns-3 (delay_ok_frac, tput_ok, loss_rate, ...)
is shared by all cells; demand_bps, backlog_bits and bits_per_prb come from each cell.
With one cell the bridge uses SliceOrchestrator directly (exactly the v1 controller).
"""
import time

from orchestrator import SliceOrchestrator

PER_CELL_FIELDS = ("demand_bps", "backlog_bits", "bits_per_prb")


class MultiCellOrchestrator:
    def __init__(self, n_cells, **kw):
        if n_cells < 2:
            raise ValueError("MultiCellOrchestrator needs at least 2 cells; use SliceOrchestrator for one")
        self.cells = [SliceOrchestrator(**kw) for _ in range(n_cells)]
        self.events = []          # network-level lifecycle events
        self.step_ms = []         # wall-clock time of one whole control step (all cells)

    # properties used by the bridge / reports, identical across cells
    @property
    def predictive(self):
        return self.cells[0].predictive

    @property
    def targets(self):
        return self.cells[0].targets

    @property
    def score_against(self):
        return self.cells[0].score_against

    @property
    def bank(self):
        return self.cells[0].bank

    @property
    def slices(self):
        return self.cells[0].slices

    @property
    def audit_checks(self):
        return sum(c.audit_checks for c in self.cells)

    @property
    def audit_violations(self):
        out = []
        for i, c in enumerate(self.cells):
            out += [dict(v, cell=i) for v in c.audit_violations]
        return out

    def active(self):
        return self.cells[0].active()

    # ── lifecycle (network-wide) ─────────────────────────────────────────
    def admission_decision(self, spec):
        """Network-wide R6 / R6b: per-cell figures summed over the cells."""
        per_cell = [c.admission_decision(spec) for c in self.cells]
        tot = {k: sum(d[k] for d in per_cell) for k in ("committed", "need", "limit", "projected")}
        static_ok = tot["committed"] + tot["need"] <= tot["limit"]
        predictive_ok = tot["projected"] + tot["need"] <= tot["limit"]
        guard = any(d.get("guard") for d in per_cell)   # R6c, set network-wide by autonomy.py
        ok = static_ok and (predictive_ok or not (self.predictive or guard))
        return dict(tot, static_ok=static_ok, predictive_ok=predictive_ok, guard=guard, ok=ok,
                    per_cell=per_cell)

    def allocate_nsi(self, spec, t_s):
        net = self.admission_decision(spec)
        ok = net["ok"]
        for c, d in zip(self.cells, net["per_cell"]):
            c.commit_allocation(spec, t_s, d, network_ok=ok)
        first = self.cells[0].events[-1]  # cell 0's allocateNsi record (RFC 9543 profile, trigger)
        if not net["static_ok"]:
            why = "contracted guarantees do not fit the network (R6)"
        elif not net["predictive_ok"] and self.predictive:
            why = "forecast demand of running slices leaves no room in the network (R6b)"
        elif not net["predictive_ok"] and net["guard"]:
            why = ("admission guard during a confirmed demand anomaly; forecast demand leaves no room "
                   f"(R6c: {self.cells[0].admission_guard['reason']})")
        else:
            why = ""
        e = {"t_s": round(t_s, 3), "operation": "allocateNsi", "slice": spec.name,
             "result": (f"ACCEPTED: network guarantees {net['committed']:.0f}+{net['need']:.0f} PRB, forecast "
                        f"occupancy {net['projected']:.0f}+{net['need']:.0f} PRB vs limit {net['limit']:.0f} PRB"
                        if ok else f"REJECTED: {why}: guarantees {net['committed']:.0f}+{net['need']:.0f}, "
                        f"forecast occupancy {net['projected']:.0f}+{net['need']:.0f} vs limit "
                        f"{net['limit']:.0f} PRB (sum over {len(self.cells)} cells)"),
             "trigger": "tenant request; network admission control (R6" + (
                 "+R6b" if self.predictive else "") + " on the sum over all cells)",
             "details": {"committed_guaranteed_prb": round(net["committed"], 3),
                         "projected_forecast_prb": round(net["projected"], 3),
                         "requested_prb": round(net["need"], 3),
                         "limit_prb": round(net["limit"], 3),
                         "static_ok": net["static_ok"],
                         "predictive_ok": net["predictive_ok"],
                         "predictive_admission": self.predictive,
                         "per_cell": [{k: (round(v, 3) if isinstance(v, float) else v) for k, v in d.items()}
                                      for d in net["per_cell"]]}}
        if "rfc9543" in first:
            e["rfc9543"] = first["rfc9543"]
        if ok and "forecaster" in first.get("details", {}):
            e["details"]["forecaster"] = first["details"]["forecaster"]
            e["details"]["slice_type"] = first["details"]["slice_type"]
        self.events.append(e)
        return ok

    def _broadcast(self, op, name, t_s, **kw):
        for c in self.cells:
            getattr(c, op)(name, t_s, **kw)
        self.events.append(dict(self.cells[0].events[-1], note="applied in every cell"))

    def activate_nsi(self, name, t_s):
        self._broadcast("activate_nsi", name, t_s)

    def deactivate_nsi(self, name, t_s, **kw):
        self._broadcast("deactivate_nsi", name, t_s, **kw)

    def deallocate_nsi(self, name, t_s, **kw):
        self._broadcast("deallocate_nsi", name, t_s, **kw)

    # ── control ──────────────────────────────────────────────────────────
    @staticmethod
    def cell_kpis(kpis, cell_kpis):
        """Per-slice KPI dict for one cell: network SLA status + that cell's demand/backlog/efficiency."""
        out = {}
        for name, k in kpis.items():
            m = dict(k)
            c = cell_kpis.get(name)
            if c is not None:
                for f in PER_CELL_FIELDS:
                    if f in c:
                        m[f] = c[f]
            out[name] = m
        return out

    def control_step(self, t_s, kpis, cells_kpis):
        if len(cells_kpis) != len(self.cells):
            raise ValueError(f"ns-3 reported {len(cells_kpis)} cells, orchestrator has {len(self.cells)}")
        t0 = time.perf_counter()
        quotas = [c.control_step(t_s, self.cell_kpis(kpis, ck)) for c, ck in zip(self.cells, cells_kpis)]
        self.step_ms.append((time.perf_counter() - t0) * 1e3)
        return quotas

    def modifications(self):
        out = []
        for i, c in enumerate(self.cells):
            out += [dict(e, cell=i) for e in c.events if e["operation"] == "modifyNsi"]
        return sorted(out, key=lambda e: (e["t_s"], e["cell"]))
