"""Make the figures for the PRISM IEEE paper from the measured run files.

Run from this folder:  python -X utf8 make_figures.py
Inputs  : ../runs/... (v1.1 campaign) and ../reports/V1.1_SEED_STATS.json
          v1 five-policy numbers are computed from the raw frozen v1 runs (PRISM_v1_final_19Sep).
Outputs : fig_architecture.png, fig_flowchart.png, fig_timeline.png, fig_violations.png, fig_seeds.png
"""
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Polygon  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))  # this file is in paper/
RUNS = os.path.join(REPO, "v1.1-milestones", "runs")

# validated categorical slots (dataviz reference palette, light mode, adjacent order passes)
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, INK2, GRID = "#191919", "#666666", "#e3e3e3"
MINUS = "−"
NL = "\n"

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "font.size": 8,
    "axes.edgecolor": INK2,
    "axes.labelcolor": INK,
    "axes.linewidth": 0.6,
    "xtick.color": INK2,
    "ytick.color": INK2,
    "xtick.labelcolor": INK,
    "ytick.labelcolor": INK,
    "text.color": INK,
    "legend.frameon": False,
    "savefig.dpi": 300,
})
COL_W = 3.5  # IEEE column width, inches

# v1 reference runs (3 seeds per policy and scenario), read RAW from the frozen v1 copy
V1_RUNS = os.path.join(REPO, "v1-single-cell", "reports", "ns3_reference", "runs")
SEED_STATS = os.path.join(REPO, "v1.1-milestones", "reports", "V1.1_SEED_STATS.json")
# Submission folder layout: this file is in 2_Code/paper_scripts and the raw runs are in 3_Data.
_DATA = os.path.abspath(os.path.join(HERE, "..", "..", "3_Data"))
if not os.path.isdir(V1_RUNS) and os.path.isdir(_DATA):
    RUNS = os.path.join(_DATA, "ns3_simulation_runs_v1.1_seeds1-8")
    V1_RUNS = os.path.join(_DATA, "ns3_simulation_runs_v1_seeds1-3", "runs")
    SEED_STATS = os.path.join(_DATA, "seed_statistics_8_seeds.json")
SLICES = ["URLLC-1", "eMBB-1", "MIoT-1", "eMBB-2"]


def violation_rate(run_dir):
    """% of active slice-windows after the 1 s warm-up that miss throughput, latency or loss."""
    act = viol = 0
    for line in open(os.path.join(run_dir, "windows.jsonl")):
        if not line.strip():
            continue
        w = json.loads(line)
        if w["t_s"] <= 1.0:
            continue
        for n in SLICES:
            x = w[n]
            if x["active"]:
                act += 1
                viol += not (x["tput_ok"] and x["lat_ok"] and x["rel_ok"])
    return 100.0 * viol / act


def v1_table():
    rows = []
    for label, pol in [("No slicing (shared)", "shared"), ("Static split", "static"),
                       ("Strict 5QI priority", "priority"), ("PRISM, reactive", "orch_reactive"),
                       ("PRISM, predictive", "orch")]:
        means = [sum(violation_rate(os.path.join(V1_RUNS, sc, pol, f"seed{s}")) for s in (1, 2, 3)) / 3
                 for sc in ("in_contract", "stress")]
        rows.append((label, means[0], means[1]))
    return rows


def style_axes(ax, grid_axis="y"):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.5)
    ax.set_axisbelow(True)
    ax.tick_params(width=0.5, length=2.5)


# -- Fig. 1: control-loop flowchart ------------------------------------------
def fig_flowchart():
    fig, ax = plt.subplots(figsize=(COL_W, 4.9))
    ax.set_xlim(-0.75, 10.1)
    ax.set_ylim(0.75, 13.85)
    ax.axis("off")
    fs = 6.0

    def box(x, y, w, h, lines, fill="#f4f7fc", edge=BLUE, bold=False):
        p = FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02,rounding_size=0.18",
                           linewidth=0.8, edgecolor=edge, facecolor=fill)
        ax.add_patch(p)
        ax.text(x, y, NL.join(lines), ha="center", va="center", fontsize=fs,
                fontweight="bold" if bold else "normal", linespacing=1.15)

    def diamond(x, y, w, h, lines):
        ax.add_patch(Polygon([(x, y + h / 2), (x + w / 2, y), (x, y - h / 2), (x - w / 2, y)],
                             closed=True, linewidth=0.8, edgecolor=ORANGE, facecolor="#fff6f0"))
        ax.text(x, y, NL.join(lines), ha="center", va="center", fontsize=fs, linespacing=1.1)

    def arrow(x0, y0, x1, y1, text=None, tx=0.0, ty=0.0):
        ax.annotate("", xy=(x1, y1), xytext=(x0, y0),
                    arrowprops=dict(arrowstyle="-|>", color=INK2, lw=0.8, shrinkA=0, shrinkB=0,
                                    mutation_scale=7))
        if text:
            ax.text((x0 + x1) / 2 + tx, (y0 + y1) / 2 + ty, text, fontsize=fs, color=INK2,
                    ha="center", va="center")

    cx, w = 3.55, 6.95
    ys = [13.3, 12.05, 10.55, 8.95, 7.75, 6.55, 5.2, 3.85, 2.6, 1.35]
    box(cx, ys[0], w, 0.8, ["Start of control period $t$ (every 100 ms)"], fill="#e9f1fc", bold=True)
    box(cx, ys[1], w, 1.05, ["Step 1: collect per-slice KPIs from the ns-3 gNB",
                             "(demand, backlog, bits per symbol, delay, loss)"])
    diamond(cx, ys[2], 3.4, 1.4, ["Step 2: tenant", "request?"])
    box(cx, ys[3], w, 1.0, ["Step 3: forecast peak demand over the",
                            "next 300 ms (per-slice-type model)"])
    box(cx, ys[4], w, 0.85, ["Step 4: KPI-weighted SLA score; adapt headroom"])
    box(cx, ys[5], w, 0.85, ["Step 5: need $n_s$ and guarantee $G_s$ per slice"])
    box(cx, ys[6], w, 1.15, ["Step 6: allocate in rule order: floors (R2a),",
                             "guarantees (R2), URLLC (R3), spare (R4), caps (R5)"])
    box(cx, ys[7], w, 1.0, ["Step 7: gradual release (R7)",
                            "Step 8: audit R1–R5; log modifyNsi with reason"])
    box(cx, ys[8], w, 0.85, ["Step 9: send quotas to the slice-aware MAC"])
    box(cx, ys[9], w, 0.8, ["ns-3 schedules 0.25 ms slots with the quotas"], fill="#e9f1fc")

    # side branch: lifecycle + admission
    sx, sw, sh, sy = 8.6, 2.9, 2.2, 10.9
    box(sx, sy, sw, sh, ["Step 2a: lifecycle", "(TS 28.531)", "allocateNsi with", "admission R6 + R6b;",
                         "activate, deactivate,", "deallocateNsi"],
        fill="#fff6f0", edge=ORANGE)

    arrow(cx, ys[0] - 0.4, cx, ys[1] + 0.525)
    arrow(cx, ys[1] - 0.525, cx, ys[2] + 0.7)
    arrow(cx, ys[2] - 0.7, cx, ys[3] + 0.5, "no", tx=-0.35, ty=0.05)
    arrow(cx + 1.7, ys[2], sx - sw / 2, ys[2], "yes", ty=0.25)
    # branch rejoins between the diamond and step 3
    yj = (ys[2] - 0.7 + ys[3] + 0.5) / 2
    ax.plot([sx, sx], [sy - sh / 2, yj], color=INK2, lw=0.8)
    arrow(sx, yj, cx + 0.06, yj)
    for a, b, ha, hb in [(3, 4, 0.5, 0.425), (4, 5, 0.425, 0.425), (5, 6, 0.425, 0.575),
                         (6, 7, 0.575, 0.5), (7, 8, 0.5, 0.425), (8, 9, 0.425, 0.4)]:
        arrow(cx, ys[a] - ha, cx, ys[b] + hb)
    # loop back to the next period
    lx = -0.2
    ax.plot([cx - w / 2, lx, lx], [ys[9], ys[9], ys[0]], color=INK2, lw=0.8)
    arrow(lx, ys[0], cx - w / 2, ys[0])
    ax.text(lx - 0.12, (ys[0] + ys[9]) / 2, "next period", rotation=90, fontsize=fs, color=INK2,
            ha="right", va="center")
    fig.savefig(os.path.join(HERE, "fig_flowchart.png"), bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)


# -- System architecture (two-column figure) ---------------------------------
def fig_architecture():
    fig, ax = plt.subplots(figsize=(7.0, 2.75))
    ax.set_xlim(0, 20)
    ax.set_ylim(0, 7.75)
    ax.axis("off")
    fs = 6.3

    def box(x, y, w, h, lines, fill="#f4f7fc", edge=BLUE):
        ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02,rounding_size=0.15",
                                    linewidth=0.8, edgecolor=edge, facecolor=fill))
        ax.text(x, y, NL.join(lines), ha="center", va="center", fontsize=fs, linespacing=1.15)

    def arrow(x0, y0, x1, y1, color=INK2, lw=0.8):
        ax.annotate("", xy=(x1, y1), xytext=(x0, y0),
                    arrowprops=dict(arrowstyle="-|>", color=color, lw=lw, shrinkA=0, shrinkB=0,
                                    mutation_scale=7))

    # the two processes
    for x0, x1, title in [(0.1, 8.4, "ns-O-RAN simulator (ns-3 mmWave): one 5G NR cell"),
                          (11.0, 19.9, "PRISM orchestrator (Python process): every 100 ms")]:
        ax.add_patch(FancyBboxPatch((x0, 0.15), x1 - x0, 7.3, boxstyle="round,pad=0.02,rounding_size=0.25",
                                    linewidth=0.7, edgecolor="#b8b8b8", facecolor="#fbfbfb"))
        ax.text((x0 + x1) / 2, 7.15, title, ha="center", va="center", fontsize=6.8, fontweight="bold")

    # UEs, one colour per slice (same colours as the timeline figure)
    ues = [("URLLC-1: 2 UEs", "factory control", BLUE, "#eaf2fc"),
           ("eMBB-1: 8 UEs", "AR / video", ORANGE, "#fff1ea"),
           ("MIoT-1: 2 gateways", "5,000 smart meters", AQUA, "#e6f8f4"),
           ("eMBB-2: 2 UEs", "live video, 30–100 s", YELLOW, "#fff7e0")]
    for i, (a, b, edge, fill) in enumerate(ues):
        y = 5.85 - i * 1.5
        box(1.75, y, 2.9, 1.05, [a, b], fill=fill, edge=edge)
        arrow(4.45, y, 3.2, y)
    ax.text(3.82, 6.5, "downlink", ha="center", va="bottom", fontsize=5.8, color=INK2)

    # gNB
    ax.add_patch(FancyBboxPatch((4.45, 0.45), 3.7, 6.25, boxstyle="round,pad=0.02,rounding_size=0.2",
                                linewidth=0.8, edgecolor=INK2, facecolor="white"))
    ax.text(6.3, 6.42, "gNB (n78, 100 MHz)", ha="center", va="center", fontsize=fs, fontweight="bold")
    box(6.3, 5.15, 3.3, 1.55, ["RLC AM, HARQ,", "EN-DC (LTE anchor),", "UMi channel, 120 m"],
        fill="#f4f4f4", edge=INK2)
    box(6.3, 3.35, 3.3, 1.55, ["KPI reporter (100 ms):", "demand, backlog, bits", "per symbol, delay, loss"],
        fill="#f4f4f4", edge=INK2)
    box(6.3, 1.45, 3.3, 1.6, ["Slice-aware MAC", "scheduler: per-slice", "quotas every 0.25 ms"],
        fill="#eaf2fc", edge=BLUE)

    # orchestrator modules: left column and right column
    lx, rx, lw_, rw_ = 13.05, 17.75, 3.5, 3.7
    box(lx, 5.85, lw_, 1.25, ["Lifecycle manager", "TS 28.531 operations,", "RFC 9543 export"],
        fill="#fff6f0", edge=ORANGE)
    box(rx, 5.85, rw_, 1.25, ["Admission control", "R6 (contracts) and", "R6b (forecasts)"],
        fill="#fff6f0", edge=ORANGE)
    box(lx, 3.35, lw_, 1.3, ["KPI collector:", "smoothed demand $m_s$,", "backlog $B_s$, efficiency $b_s$"])
    box(rx, 3.35, rw_, 1.45, ["Demand forecasters", "per slice type:", "persistence, GRU,", "Transformer"])
    box(lx, 1.45, lw_, 1.5, ["Rule-ordered allocator", "R1–R7 with SLA score", "and adaptive headroom"])
    box(rx, 1.45, rw_, 1.5, ["Audit and decision log", "R1–R5 checked every", "period; reasons logged"])

    edge_l, edge_r = lx + lw_ / 2, rx - rw_ / 2
    arrow(edge_l, 5.85, edge_r, 5.85)                   # lifecycle -> admission
    arrow(edge_l, 3.35, edge_r, 3.35)                   # collector -> forecasters
    arrow(rx, 4.08, rx, 5.22)                           # forecasts -> admission (R6b)
    ax.plot([rx, rx, 15.3], [2.62, 2.4, 2.4], color=INK2, lw=0.8)
    arrow(15.3, 2.4, edge_l, 1.95)                      # forecasts -> allocator
    arrow(lx, 2.7, lx, 2.2)                             # collector -> allocator
    arrow(lx, 5.22, lx, 4.0)                            # lifecycle -> active slice set
    arrow(edge_l, 1.2, edge_r, 1.2)                     # allocator -> audit

    # tenant requests and the closed loop between the two processes
    ax.text(9.7, 6.2, "tenant slice" + NL + "requests", ha="center", va="center", fontsize=5.9, color=INK2)
    arrow(10.45, 5.85, lx - lw_ / 2, 5.85, color=ORANGE)
    arrow(8.15, 3.35, lx - lw_ / 2, 3.35, color=INK, lw=1.0)
    ax.text(9.7, 3.55, "KPI report" + NL + "(JSON over FIFO)", ha="center", va="bottom", fontsize=5.9)
    arrow(lx - lw_ / 2, 1.45, 8.15, 1.45, color=INK, lw=1.0)
    ax.text(9.7, 1.65, "quotas and" + NL + "active slice set", ha="center", va="bottom", fontsize=5.9)
    fig.savefig(os.path.join(HERE, "fig_architecture.png"), bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)


# -- Fig. 2: per-slice quota timeline (orch, in_contract, seed 1) -------------
def fig_timeline():
    path = os.path.join(RUNS, "in_contract", "orch", "seed1", "windows.jsonl")
    rows = [json.loads(line) for line in open(path) if line.strip()]
    series = [("URLLC-1", BLUE, "-"), ("eMBB-1", ORANGE, "-"), ("MIoT-1", AQUA, "--"), ("eMBB-2", YELLOW, "-.")]
    fig, ax = plt.subplots(figsize=(COL_W, 2.15))
    for x0, x1 in [(40, 80), (60, 63), (90, 92)]:
        ax.axvspan(x0, x1, color="#f0f0f0", zorder=0, lw=0)
    for name, color, ls in series:
        t, q = [], []
        for r in rows:
            w = r[name]
            t.append(r["t_s"])
            q.append(100.0 * w["quota"] / 12.0 if w["active"] else float("nan"))
        ax.plot(t, q, color=color, lw=1.1, ls=ls, label=name, zorder=3)
    ax.set_xlim(0, 120)
    ax.set_ylim(0, 100)
    ax.set_xlabel("Simulation time (s)")
    ax.set_ylabel("Share of carrier (%)")
    style_axes(ax)
    ax.text(60, 96, "eMBB-1 flash crowd 40–80 s", ha="center", va="top", fontsize=6.5, color=INK2)
    for xy, xyt, txt in [((61.5, 3.5), (52, 22), "mMTC storm" + NL + "60–63 s"),
                         ((90.3, 37), (80, 44), "URLLC alarm" + NL + "90–92 s"),
                         ((30, 11), (18, 26), "eMBB-2 joins"),
                         ((100, 10), (110, 26), "leaves")]:
        ax.annotate(txt, xy=xy, xytext=xyt, fontsize=6.3, color=INK2, ha="center",
                    arrowprops=dict(arrowstyle="-", color=INK2, lw=0.5))
    ax.legend(ncol=4, loc="lower center", bbox_to_anchor=(0.5, 1.0), fontsize=6.8, handlelength=2.2,
              columnspacing=1.2)
    fig.savefig(os.path.join(HERE, "fig_timeline.png"), bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)


# -- Fig. 3: SLA violation rate by policy (v1 reference, 3 seeds) -------------
def fig_violations():
    fig, ax = plt.subplots(figsize=(COL_W, 2.2))
    table = v1_table()
    labels = [r[0] for r in table][::-1]
    inc = [r[1] for r in table][::-1]
    st = [r[2] for r in table][::-1]
    h = 0.36
    ys = list(range(len(labels)))
    b1 = ax.barh([y + h / 2 + 0.01 for y in ys], inc, height=h, color=BLUE, label="In contract",
                 edgecolor="white", linewidth=0.6)
    b2 = ax.barh([y - h / 2 - 0.01 for y in ys], st, height=h, color=ORANGE, label="Stress",
                 edgecolor="white", linewidth=0.6, hatch="////")
    for bars, vals in ((b1, inc), (b2, st)):
        for bar, v in zip(bars, vals):
            ax.text(bar.get_width() + 0.35, bar.get_y() + bar.get_height() / 2, f"{v:.2f}",
                    va="center", ha="left", fontsize=6.6, color=INK)
    ax.set_yticks(ys)
    ax.set_yticklabels(labels)
    ax.set_xlim(0, 31)
    ax.set_xlabel("SLA-violating slice windows (%)")
    style_axes(ax, grid_axis="x")
    ax.legend(ncol=2, loc="lower right", fontsize=6.8)
    fig.savefig(os.path.join(HERE, "fig_violations.png"), bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)


# -- Fig. 4: paired per-seed differences (8 seeds, v1.1) ----------------------
def fig_seeds():
    stats = json.load(open(SEED_STATS))
    fig, ax = plt.subplots(figsize=(COL_W, 2.1))
    order = [("in_contract", "In contract"), ("stress", "Stress")]
    for i, (key, label) in enumerate(order):
        s = stats[key]
        diffs = [a - b for a, b in zip(s["orch"], s["orch_reactive"])]
        n = len(diffs)
        xs = [i + (k - (n - 1) / 2) * 0.035 for k in range(n)]
        ax.scatter(xs, diffs, s=12, color="#9c9c9c", edgecolor="white", linewidth=0.5, zorder=3,
                   label="single seed" if i == 0 else None)
        m, lo, hi = s["mean_diff"], s["ci95"][0], s["ci95"][1]
        ax.errorbar(i + 0.25, m, yerr=[[m - lo], [hi - m]], fmt="o", color=BLUE, ms=4.5, capsize=3,
                    elinewidth=1.1, capthick=1.1, zorder=4, label="mean, 95 % CI" if i == 0 else None)
        txt = f"{m:+.2f} pp{NL}[{lo:+.2f}, {hi:+.2f}]{NL}p = {s['wilcoxon_p']:.2f}".replace("-", MINUS)
        ax.text(i + 0.33, m + 0.03, txt, va="bottom", ha="left", fontsize=6.3, color=INK)
    ax.axhline(0, color=INK2, lw=0.7, ls="--", zorder=2)
    ax.set_xticks([0, 1])
    ax.set_xticklabels([o[1] for o in order])
    ax.set_xlim(-0.4, 1.85)
    ax.set_ylabel("Predictive " + MINUS + " reactive" + NL + "violation rate (pp)")
    ax.text(1.83, -0.62, "below 0: forecasting helps", ha="right", va="bottom", fontsize=6.3, color=INK2)
    ax.text(1.83, 0.86, "above 0: forecasting hurts", ha="right", va="top", fontsize=6.3, color=INK2)
    ax.set_ylim(-0.65, 0.9)
    style_axes(ax)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2, fontsize=6.5, handletextpad=0.3)
    fig.savefig(os.path.join(HERE, "fig_seeds.png"), bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)


if __name__ == "__main__":
    fig_architecture()
    fig_flowchart()
    fig_timeline()
    fig_violations()
    fig_seeds()
    print("figures written to", HERE)
