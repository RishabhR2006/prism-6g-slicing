"""
anomaly_monitor.py — per-slice KPI anomaly detection inside the PRISM control loop (v2, monitor only).

Every 100 ms control period each slice's KPIs pass a two-stage cascade (the structure of the August
detector, rebuilt for the KPIs the ns-3 loop actually reports, in plain Python):

  Stage 1 (screen)   two channels on a log scale of the slice's demand:
                     burst - short-term level (~0.3 s) against a slow baseline (~5 s), relative to
                             the usual spread: sudden storms and alarm bursts
                     shift - 1 s level against a 20 s baseline: gradual ramps such as a flash
                             crowd, which the burst channel's baseline would slowly absorb
  Stage 2 (confirm)  the deviation persists for CONFIRM consecutive periods, OR the slice's service
                     degrades at the same time (delay compliance below 99 %, loss, throughput not
                     met); a service drop without a demand change is reported as "service_drop"
  Alarm handling     ONE alarm when an anomaly starts; it is over after `quiet` normal periods, and
                     a new alarm needs a new anomaly (plus a hold-off of `cooldown_s`). The baselines
                     are frozen while a slice is anomalous so the anomaly is not absorbed; a level that
                     stays anomalous for `rebase_s` is accepted as the new normal

It never changes an allocation: alarms are logged (orchestrator.json "anomalies") so detection can
be scored against the scenario's known events; any internal error disables the monitor instead of
stopping the simulation. Thresholds were chosen on ns-3 traffic of seeds 1-2 and tested on seed 3
(anomaly_study_v2.py).
"""
import math

# chosen by anomaly_study_v2.py on seeds 1-2 of the v1 ns-3 campaign; held-out seed 3: 6/6 events,
# 0 false alarms (models/anomaly_study_v2.json)
PARAMS = {"fast": 0.35, "slow": 0.02, "z": 4.0, "min_ratio": 1.25, "confirm": 1, "cooldown_s": 5.0,
          "warmup": 30, "mid": 0.1, "base": 0.005, "shift_ratio": 1.3, "shift_confirm": 5,
          "quiet": 10, "rebase_s": 60.0}


class _SliceState:
    def __init__(self):
        self.n = 0
        self.fast = None
        self.slow = None
        self.dev = 0.0
        self.streak = 0
        self.mid = None
        self.base = None
        self.shift_streak = 0
        self.last_alarm = {}
        self.active_since = None     # time the current anomaly started (None = normal)
        self.quiet = 0


class AnomalyMonitor:
    def __init__(self, **params):
        self.p = dict(PARAMS, **params)
        self.state = {}
        self.alarms = []
        self.checks = 0
        self.error = None

    def update(self, t_s, kpis, cell=None):
        if self.error is not None:
            return []
        try:
            return self._update(t_s, kpis, cell)
        except Exception as e:  # never let monitoring break the control loop
            self.error = f"monitor disabled at t={t_s}: {e!r}"
            return []

    @staticmethod
    def _degraded(k):
        return (k.get("delay_ok_frac", 1.0) < 0.99 or k.get("loss_rate", 0.0) > 1e-3
                or not k.get("tput_ok", True))

    def _alarm(self, st, t_s, name, cell, kind, score, k):
        if t_s - st.last_alarm.get(kind, -1e9) < self.p["cooldown_s"]:
            return None
        st.last_alarm[kind] = t_s
        a = {"t_s": round(t_s, 3), "slice": name, "kind": kind, "score": round(score, 2),
             "demand_mbps": round(k.get("demand_bps", 0.0) / 1e6, 3),
             "delay_ok_frac": k.get("delay_ok_frac"), "loss_rate": k.get("loss_rate"),
             "tput_ok": k.get("tput_ok")}
        if cell is not None:
            a["cell"] = cell
        self.alarms.append(a)
        return a

    def _update(self, t_s, kpis, cell):
        p = self.p
        out = []
        for name, k in kpis.items():
            self.checks += 1
            st = self.state.setdefault((name, cell), _SliceState())
            x = math.log1p(max(0.0, k.get("demand_bps", 0.0)) / 1e5)
            if st.fast is None:
                st.fast = st.slow = st.mid = st.base = x
                continue
            st.n += 1
            st.fast = p["fast"] * x + (1 - p["fast"]) * st.fast
            st.mid = p["mid"] * x + (1 - p["mid"]) * st.mid
            d = st.fast - st.slow
            score = abs(d) / (st.dev + 0.02)
            burst = st.n > p["warmup"] and score > p["z"] and math.exp(abs(d)) > p["min_ratio"]
            ds = st.mid - st.base
            shift = st.n > p["warmup"] and math.exp(abs(ds)) > p["shift_ratio"]
            degraded = self._degraded(k)
            st.streak = st.streak + 1 if burst else 0
            st.shift_streak = st.shift_streak + 1 if shift else 0
            confirmed = None
            if burst and (st.streak >= p["confirm"] or degraded):
                confirmed = ("demand_surge" if d > 0 else "demand_drop", score)
            elif shift and st.shift_streak >= p["shift_confirm"]:
                confirmed = ("demand_surge" if ds > 0 else "demand_drop", math.exp(abs(ds)))
            if confirmed is not None:
                st.quiet = 0
                if st.active_since is None:
                    st.active_since = t_s
                    a = self._alarm(st, t_s, name, cell, confirmed[0], confirmed[1], k)
                    if a:
                        out.append(a)
                elif t_s - st.active_since > p["rebase_s"]:
                    # anomalous for too long: this is the new normal level
                    st.slow = st.fast
                    st.base = st.mid
                    st.active_since = None
            if not burst and not shift:
                st.quiet += 1
                if st.quiet >= p["quiet"]:
                    st.active_since = None
                if st.n > p["warmup"] and degraded and k.get("demand_bps", 0.0) > 0:
                    a = self._alarm(st, t_s, name, cell, "service_drop", 0.0, k)
                    if a:
                        out.append(a)
                # baselines learn only from normal periods
                st.slow = p["slow"] * x + (1 - p["slow"]) * st.slow
                st.dev = p["slow"] * abs(x - st.slow) + (1 - p["slow"]) * st.dev
                st.base = p["base"] * x + (1 - p["base"]) * st.base
        return out

    def report(self):
        by = {}
        for a in self.alarms:
            key = f"{a['slice']}/{a['kind']}"
            by[key] = by.get(key, 0) + 1
        return {"params": self.p, "checks": self.checks, "alarms": len(self.alarms), "by_slice_and_kind": by,
                "error": self.error, "events": self.alarms}
