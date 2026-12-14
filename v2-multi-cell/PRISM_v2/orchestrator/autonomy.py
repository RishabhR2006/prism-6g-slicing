"""
autonomy.py - closed-loop slice automation on top of the TS 28.531 provisioning layer (v2.1).

Two loops that need no tenant request, in the spirit of the 3GPP closed-loop assurance of
TS 28.535 / TS 28.536 (the loop only acts on slices PRISM itself manages):

  Autonomous teardown   a running slice that has carried traffic and then has had no demand and no
                        backlog for `idle_teardown_s` is deactivated (deactivateNsi: resources
                        released, administrativeState LOCKED); if it is still idle `dealloc_after_s`
                        later it is deallocated (deallocateNsi: managed objects deleted). A slice
                        that has never carried traffic is left alone, so a tenant that activates
                        ahead of its traffic is not torn down.
  Anomaly -> action     a confirmed alarm from anomaly_monitor.py now acts on the network:
                          demand_surge   the slice's provisioning margin is raised at once (x`boost`
                                         of the policy margin, capped at 3x) and admission is
                                         guarded for `guard_s` (rule R6c: the forecast test R6b
                                         applies even to a reactive orchestrator, so no tenant is
                                         admitted into capacity the surge is using)
                          service_drop   the slice's margin is raised at once
                          demand_drop    no action (the normal feedback releases resources)

Every action is logged with its trigger; the TS 28.531 layer logs the lifecycle operations and
sends the TS 28.532 notifications as for a tenant request.
"""


class AutonomyAgent:
    def __init__(self, mns, idle_teardown_s=3.0, dealloc_after_s=2.0, anomaly_actions=True,
                 guard_s=5.0, boost=1.5, teardown=True):
        self.mns = mns
        self.engines = list(getattr(mns, "_cells", None) or getattr(mns, "cells", None) or [mns])
        self.idle_teardown_s = idle_teardown_s
        self.dealloc_after_s = dealloc_after_s
        self.anomaly_actions = anomaly_actions
        self.teardown = teardown
        self.guard_s = guard_s
        self.boost = boost
        self.idle_since = {}
        self.seen_traffic = set()
        self.pending_dealloc = {}   # slice -> due time
        self.actions = []

    # ── helpers ──────────────────────────────────────────────────────────
    def _act(self, t_s, kind, slice_name, detail):
        a = {"t_s": round(t_s, 3), "action": kind, "slice": slice_name, "detail": detail}
        self.actions.append(a)
        return a

    @staticmethod
    def _load(name, kpis, cells):
        """Network-wide demand (bit/s) and backlog (bit) of one slice."""
        if cells:
            d = sum(c.get(name, {}).get("demand_bps", 0.0) for c in cells)
            b = sum(c.get(name, {}).get("backlog_bits", 0.0) for c in cells)
            return d, b
        k = kpis.get(name, {})
        return k.get("demand_bps", 0.0), k.get("backlog_bits", 0.0)

    # ── loop 1: autonomous teardown ─────────────────────────────────────
    def observe(self, t_s, kpis, cells=None):
        """Call once per control period, after the allocation step."""
        for eng in self.engines:
            g = eng.admission_guard
            if g is not None and t_s >= g["until"] - 1e-9:
                eng.admission_guard = None
                if eng is self.engines[0]:
                    self._act(t_s, "admission_guard_off", g["slice"], "R6c guard expired")
        if not self.teardown or not kpis:
            return
        active = self.mns.active()
        for name in list(active):
            demand, backlog = self._load(name, kpis, cells)
            if demand > 0 or backlog > 0:
                self.seen_traffic.add(name)
                self.idle_since.pop(name, None)
                continue
            if name not in self.seen_traffic:
                continue
            since = self.idle_since.setdefault(name, t_s)
            if t_s - since >= self.idle_teardown_s - 1e-9:
                why = (f"autonomous: no traffic and no backlog for {t_s - since:.1f} s "
                       f"(idle-teardown threshold {self.idle_teardown_s:.1f} s)")
                self.mns.deactivate_nsi(name, t_s, trigger=why)
                self._act(t_s, "deactivateNsi", name, why)
                self.idle_since.pop(name, None)
                self.pending_dealloc[name] = t_s + self.dealloc_after_s
        for name, due in list(self.pending_dealloc.items()):
            s = self.mns.slices.get(name)
            if s is None or s.state != "INACTIVE":
                self.pending_dealloc.pop(name)    # reactivated or removed by the tenant meanwhile
            elif t_s >= due - 1e-9:
                why = f"autonomous: still idle {self.dealloc_after_s:.1f} s after deactivation"
                self.mns.deallocate_nsi(name, t_s, trigger=why)
                self._act(t_s, "deallocateNsi", name, why)
                self.pending_dealloc.pop(name)

    # ── loop 2: anomaly alarms -> margin and admission ──────────────────
    def on_alarms(self, t_s, alarms):
        if not self.anomaly_actions:
            return
        for a in alarms or []:
            kind, name = a.get("kind"), a.get("slice")
            if kind not in ("demand_surge", "service_drop"):
                continue
            engines = [self.engines[a["cell"]]] if a.get("cell") is not None else self.engines
            reason = f"anomaly alarm: {kind} on {name} (score {a.get('score')})"
            boosted = [eng.boost_margin(name, t_s, self.boost, reason) for eng in engines]
            if any(boosted):
                self._act(t_s, "margin_boost", name, reason)
            if kind == "demand_surge":
                until = t_s + self.guard_s
                for eng in self.engines:   # admission is network-wide: guard every cell
                    g = eng.admission_guard
                    if g is None or g["until"] < until:
                        eng.admission_guard = {"since": round(t_s, 3), "until": round(until, 3),
                                               "slice": name, "reason": reason}
                self._act(t_s, "admission_guard_on", name, f"R6c until t={until:.1f} s ({reason})")

    def report(self):
        by = {}
        for a in self.actions:
            by[a["action"]] = by.get(a["action"], 0) + 1
        return {"params": {"idle_teardown_s": self.idle_teardown_s, "dealloc_after_s": self.dealloc_after_s,
                           "teardown": self.teardown, "anomaly_actions": self.anomaly_actions,
                           "guard_s": self.guard_s, "boost": self.boost},
                "counts": by, "actions": self.actions}
