"""LinkedIn-ready charts: 1080x1350 (4:5 portrait), plus a PDF carousel."""
from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import FancyBboxPatch

from . import config
from .report import curve_state, ordinal

# --- palette (reference data-viz palette, light mode) -----------------------
SURFACE = "#ffffff"
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e8e8e8"
BLUE = "#257de0"
BLUE_DARK = "#1757ac"
SERIES = ["#257de0", "#f47230", "#00b894"]          # categorical slots 1-3, in order
SEQ = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
REGIME_COLORS = {"Calm": "#0aac23", "Normal": "#9c9c9c", "Elevated": "#fbb315", "Stress": "#dc3c3d"}

W, H, DPI = 7.2, 9.0, 150   # -> 1080 x 1350 px

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "text.color": TEXT,
    "axes.edgecolor": GRID, "axes.labelcolor": TEXT_2, "xtick.color": TEXT_2,
    "ytick.color": TEXT_2, "axes.spines.top": False, "axes.spines.right": False,
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE,
})


def _header(fig, title, subtitle):
    fig.text(0.07, 0.955, title, fontsize=19, fontweight="bold", va="top")
    fig.text(0.07, 0.915, subtitle, fontsize=11, color=TEXT_2, va="top")


def _footer(fig, demo, extra=""):
    src = "Data: Cboe, STOXX, NSE, ICE via Yahoo Finance, FRED and STOXX · end-of-day closes · not investment advice"
    lines = [src] + ([extra] if extra else [])
    fig.text(0.07, 0.045, "\n".join(lines), fontsize=7.5, color=TEXT_2, va="bottom", linespacing=1.5)
    fig.text(0.07, 0.022, f"{config.AUTHOR}  ·  {config.GITHUB_HANDLE}", fontsize=7.5, color=TEXT, va="bottom", fontweight="bold")
    if demo:
        fig.text(0.5, 0.5, "SIMULATED DATA", fontsize=54, color="#000000", alpha=0.06,
                 ha="center", va="center", rotation=30, fontweight="bold")


def _save(fig, path):
    fig.savefig(path, dpi=DPI, facecolor=SURFACE)
    plt.close(fig)


def _weekly(obj):
    """Last observation of each week, labelled with its real date (not a future Friday)."""
    g = obj.groupby(obj.index.to_period("W-FRI"))
    out = g.tail(1)
    return out


def _fmt(x, nd=1):
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{nd}f}"


# ---------------------------------------------------------------------------
def regime_card(snap: dict, path: Path, demo: bool):
    fig = plt.figure(figsize=(W, H))
    _header(fig, "Cross-Asset Volatility Regime", f"Data as of {snap['asof']:%d %b %Y} close")

    # hero number + regime pill
    score, regime = snap["score"], snap["regime"]
    n = snap["n_markets"]
    if snap.get("excluded"):
        fig.text(0.93, 0.915, f"{n} of {n + len(snap['excluded'])} markets (stale data excluded)", fontsize=8.5, color=TEXT_2, ha="right", va="top")
    fig.text(0.07, 0.855, f"{score:.0f}", fontsize=58, fontweight="bold", va="top")
    fig.text(0.255, 0.835, "/100", fontsize=16, color=TEXT_2, va="top")
    col = REGIME_COLORS[regime]
    pill = FancyBboxPatch((0.43, 0.795), 0.25, 0.05, boxstyle="round,pad=0.005,rounding_size=0.02",
                          transform=fig.transFigure, facecolor=col, edgecolor="none", alpha=0.18)
    fig.patches.append(pill)
    fig.text(0.445, 0.82, "●", color=col, fontsize=14, va="center")
    fig.text(0.48, 0.82, regime.upper(), fontsize=15, fontweight="bold", va="center")
    d = score - snap["score_1w"]
    arrow = "▲" if d > 0 else "▼" if d < 0 else "■"
    fig.text(0.43, 0.77, f"{arrow} {d:+.0f} vs last week   ·   1m ago: {_fmt(snap['score_1m'], 0)}",
             fontsize=10, color=TEXT_2, va="center")

    # regime band scale
    ax = fig.add_axes([0.07, 0.69, 0.86, 0.03])
    bounds = [b for b, _ in config.REGIMES] + [100]
    for (lo, name), hi in zip(config.REGIMES, bounds[1:]):
        ax.barh(0, hi - lo - 0.6, left=lo + 0.3, height=1, color=REGIME_COLORS[name], alpha=0.35)
        ax.text((lo + hi) / 2, -1.25, name, ha="center", va="center", fontsize=8.5, color=TEXT_2)
    ax.plot([score], [0.95], marker="v", markersize=11, color=TEXT, clip_on=False)
    ax.set_xlim(0, 100); ax.set_ylim(-0.5, 0.5); ax.axis("off")

    # per-market percentile bars
    t = snap["table"].sort_values("pct", ascending=True)
    ax = fig.add_axes([0.40, 0.235, 0.42, 0.38])
    y = np.arange(len(t))
    ax.barh(y, [100] * len(t), color="#f2f2f2", height=0.55)
    ax.barh(y, t["pct"], color=BLUE, height=0.55)
    for yi, (k, r) in zip(y, t.iterrows()):
        ax.text(r["pct"] + 2, yi, f"{r['pct']:.0f}", va="center", fontsize=9, color=TEXT) if r["pct"] < 88 else \
            ax.text(r["pct"] - 2, yi, f"{r['pct']:.0f}", va="center", ha="right", fontsize=9, color="white", fontweight="bold")
    ax.set_yticks(y, [""] * len(t))
    ax.set_xlim(0, 100); ax.set_xticks([0, 50, 100])
    ax.tick_params(axis="y", length=0); ax.spines["left"].set_visible(False)
    ax.axvline(50, color=GRID, lw=1, zorder=0)
    # left labels (name + level) and right column (1w change)
    trans = ax.get_yaxis_transform()
    lagged = t[pd.to_datetime(t["last_obs"]) < pd.Timestamp(snap["asof"])]
    for yi, (k, r) in zip(y, t.iterrows()):
        mark = " †" if k in lagged.index else ""
        ax.text(-0.78, yi, r["name"] + mark, transform=trans, va="center", fontsize=9.5, color=TEXT)
        ax.text(-0.05, yi, _fmt(r["level"]), transform=trans, va="center", ha="right", fontsize=9.5, color=TEXT_2)
        c = r["chg_1w"]
        ax.text(1.24, yi, f"{c:+.1f}", transform=trans, va="center", ha="right", fontsize=9.5, color=TEXT)
    ax.text(-0.78, len(t) - 0.2, "Market", transform=trans, fontsize=8.5, color=TEXT_2, fontweight="bold")
    ax.text(-0.05, len(t) - 0.2, "Level", transform=trans, ha="right", fontsize=8.5, color=TEXT_2, fontweight="bold")
    ax.text(0.0, len(t) - 0.2, "3-year percentile", transform=trans, fontsize=8.5, color=TEXT_2, fontweight="bold")
    ax.text(1.24, len(t) - 0.2, "1w chg", transform=trans, ha="right", fontsize=8.5, color=TEXT_2, fontweight="bold")

    if len(lagged):
        when = ", ".join(f"{r['name'].split(' (')[0]} {pd.Timestamp(r['last_obs']):%d %b}" for _, r in lagged.iterrows())
        fig.text(0.07, 0.195, f"† latest available close used: {when}", fontsize=7.5, color=TEXT_2)

    # mini stats
    stats = [("VIX / VIX3M", _fmt(snap["ts_ratio"], 2), curve_state(snap["ts_ratio"])),
             ("VIX − realised", f"{snap['vrp']:+.1f}" if not math.isnan(snap["vrp"]) else "n/a", "vol pts (VRP)"),
             ("VVIX", _fmt(snap["vvix"]), f"{ordinal(snap['vvix_pct'])} pct")]
    for i, (lab, val, sub) in enumerate(stats):
        x = 0.07 + i * 0.30
        fig.text(x, 0.165, lab, fontsize=8.5, color=TEXT_2)
        fig.text(x, 0.132, val, fontsize=15, fontweight="bold")
        fig.text(x, 0.112, sub, fontsize=8, color=TEXT_2)

    _footer(fig, demo, "Composite = weighted 3y percentile of implied/realised vol + VIX-curve inversion add-on")
    _save(fig, path)


def composite_history(snap: dict, path: Path, demo: bool, years: int = 3):
    comp = snap["composite"].dropna()
    comp = comp[comp.index >= comp.index[-1] - pd.DateOffset(years=years)]
    comp = _weekly(comp)
    fig = plt.figure(figsize=(W, H))
    _header(fig, "Composite vol score", f"Weekly, last {years} years · regime bands shaded")
    ax = fig.add_axes([0.09, 0.15, 0.78, 0.68])
    bounds = [b for b, _ in config.REGIMES] + [100]
    for (lo, name), hi in zip(config.REGIMES, bounds[1:]):
        ax.axhspan(lo, hi, color=REGIME_COLORS[name], alpha=0.10, lw=0)
        ax.text(1.01, (lo + hi) / 2, name, transform=ax.get_yaxis_transform(), va="center", fontsize=9, color=TEXT_2)
    ax.plot(comp.index, comp.values, color=BLUE_DARK, lw=2)
    ax.plot(comp.index[-1], comp.iloc[-1], "o", ms=8, color=BLUE_DARK, mec=SURFACE, mew=2, clip_on=False, zorder=5)
    ax.annotate(f"{comp.iloc[-1]:.0f}", (comp.index[-1], comp.iloc[-1]), xytext=(-8, 10),
                textcoords="offset points", ha="right", fontsize=11, fontweight="bold")
    ax.set_ylim(0, 100); ax.set_yticks([0, 25, 50, 75, 100])
    ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True)
    ax.set_xlim(comp.index[0], comp.index[-1])
    pct3 = snap["score_pct_3y"]
    fig.text(0.07, 0.875, f"Today's score sits at the {ordinal(pct3)} percentile of its own 3-year history.",
             fontsize=10, color=TEXT)
    _footer(fig, demo)
    _save(fig, path)


def term_structure(snap: dict, path: Path, demo: bool):
    curve = snap["curve"]
    order = [k for k in ["VIX9D", "VIX", "VIX3M", "VIX6M"] if k in curve]
    labels = {"VIX9D": "9 days", "VIX": "1 month", "VIX3M": "3 months", "VIX6M": "6 months"}
    fig = plt.figure(figsize=(W, H))
    state = curve_state(snap["ts_ratio"])
    _header(fig, "VIX term structure", f"Curve is in {state} · VIX/VIX3M = {_fmt(snap['ts_ratio'], 2)}")
    ax = fig.add_axes([0.10, 0.15, 0.72, 0.62])
    x = np.arange(len(order))
    for (lab, key), c in zip([("Today", "now"), ("1 week ago", "1w"), ("1 month ago", "1m")], SERIES):
        yv = [curve[k][key] for k in order]
        ax.plot(x, yv, color=c, lw=2, marker="o", ms=8, mec=SURFACE, mew=2, label=lab)
        ax.text(x[-1] + 0.12, yv[-1], lab, va="center", fontsize=9.5, color=TEXT)
    ax.set_xticks(x, [labels[k] for k in order])
    ax.set_xlim(-0.2, len(order) - 0.4)
    ax.set_ylabel("Implied vol (%)")
    ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.01), ncol=3, frameon=False, fontsize=9)
    note = {"backwardation": "Upward-sloping is normal. An inverted curve means traders pay more for near-term protection - stress is priced now.",
            "flat": "Upward-sloping is normal. A flat curve means the usual contango cushion has gone.",
            "contango": "Upward-sloping (contango) is the normal state: near-term risk priced below longer-dated risk."}.get(state, "")
    import textwrap
    fig.text(0.07, 0.875, textwrap.fill(note, 78), fontsize=9.5, color=TEXT, va="top")
    _footer(fig, demo)
    _save(fig, path)


def heatmap(snap: dict, path: Path, demo: bool, weeks: int = 12):
    pct = snap["percentiles"].dropna(how="all")
    wk = _weekly(pct).iloc[-weeks:]
    order = snap["table"].sort_values("pct", ascending=False).index
    wk = wk[order]
    names = snap["table"].loc[order, "name"]
    fig = plt.figure(figsize=(W, H))
    _header(fig, "Where is vol stretched?", f"3-year percentile by market · last {weeks} weeks")
    ax = fig.add_axes([0.33, 0.15, 0.62, 0.70])
    cmap = LinearSegmentedColormap.from_list("seq", SEQ)
    data = wk.T.values
    ax.imshow(data, cmap=cmap, vmin=0, vmax=100, aspect="auto")
    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            v = data[i, j]
            if not np.isnan(v):
                ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=8,
                        color="white" if v >= 55 else TEXT)
    ax.set_yticks(range(len(names)), names, fontsize=9.5, color=TEXT)
    ax.set_xticks(range(len(wk)), [d.strftime("%d %b") for d in wk.index], rotation=90, fontsize=8)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_xticks(np.arange(-0.5, len(wk)), minor=True)
    ax.set_yticks(np.arange(-0.5, len(names)), minor=True)
    ax.grid(which="minor", color=SURFACE, lw=2)
    fig.text(0.07, 0.875, "Darker = vol high versus its own 3-year history (100 = highest)", fontsize=9.5, color=TEXT_2)
    _footer(fig, demo)
    _save(fig, path)


def carousel(pngs: list[Path], path: Path):
    from PIL import Image

    imgs = [Image.open(p).convert("RGB") for p in pngs]
    imgs[0].save(path, save_all=True, append_images=imgs[1:], resolution=150)


def make_all(snap: dict, outdir: Path, demo: bool) -> list[Path]:
    outdir.mkdir(parents=True, exist_ok=True)
    files = [outdir / "1_regime_card.png", outdir / "2_composite_history.png",
             outdir / "3_vix_term_structure.png", outdir / "4_heatmap.png"]
    regime_card(snap, files[0], demo)
    composite_history(snap, files[1], demo)
    term_structure(snap, files[2], demo)
    heatmap(snap, files[3], demo)
    pdf = outdir / "linkedin_carousel.pdf"
    carousel(files, pdf)
    return files + [pdf]
