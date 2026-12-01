"""Turns the snapshot into plain-English conclusions and a LinkedIn post draft.

The rules are deliberately simple and transparent - every sentence maps to a number
in the snapshot, so nothing is claimed that the data doesn't show.
"""
from __future__ import annotations

import math

from . import config


def _f(x, nd=1):
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{nd}f}"


def _signed(x, nd=1):
    return "n/a" if x is None or math.isnan(x) else f"{x:+.{nd}f}"


def ordinal(x) -> str:
    """92 -> '92nd', 83 -> '83rd', 11 -> '11th'."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "n/a"
    n = int(round(x))
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def curve_state(ratio: float) -> str:
    if math.isnan(ratio):
        return "unknown"
    if ratio >= 1.0:
        return "backwardation"
    if ratio >= 0.95:
        return "flat"
    return "contango"


def insights(snap: dict) -> list[str]:
    t = snap["table"]
    out = []

    # 1. Headline + change
    d1w = snap["score"] - snap["score_1w"]
    head = f"Composite vol score is {_f(snap['score'], 0)}/100 ({snap['regime']}), {_signed(d1w, 0)} points on the week"
    if snap["regime"] != snap["regime_1w"]:
        head += f" - a regime shift from {snap['regime_1w']} to {snap['regime']}"
    out.append(head + ".")

    # 2. Term structure
    r, r1 = snap["ts_ratio"], snap["ts_ratio_1w"]
    state = curve_state(r)
    if state == "backwardation":
        out.append(f"The VIX curve is inverted (VIX/VIX3M {_f(r, 2)}): near-term protection costs more than 3-month - the market is pricing stress now, not later.")
    elif state == "flat":
        out.append(f"The VIX curve has flattened to {_f(r, 2)} (VIX/VIX3M). Not inverted yet, but the usual cushion of contango is gone.")
    elif state == "contango":
        txt = f"The VIX curve is in normal contango (VIX/VIX3M {_f(r, 2)})"
        if not math.isnan(r1) and r - r1 > 0.04:
            txt += f", though it steepened toward flat from {_f(r1, 2)} last week"
        out.append(txt + ".")

    # 3. Breadth: broad vs concentrated
    hi, lo = t["pct"].idxmax(), t["pct"].idxmin()
    spread = t.loc[hi, "pct"] - t.loc[lo, "pct"]
    above70 = int((t["pct"] >= 70).sum())
    if above70 >= len(t) * 0.6:
        out.append(f"Stress is broad: {above70} of {len(t)} markets sit above their 70th percentile of the last 3 years.")
    elif spread > 50:
        out.append(f"Stress is concentrated, not broad: {t.loc[hi, 'name']} is at the {ordinal(t.loc[hi, 'pct'])} percentile while {t.loc[lo, 'name']} is only at the {ordinal(t.loc[lo, 'pct'])}.")
    else:
        out.append(f"Vol is fairly even across assets - the gap between the most and least stretched market is {_f(spread, 0)} percentile points.")

    # 4. Biggest mover
    mover = t["pct_chg_1w"].abs().idxmax()
    m = t.loc[mover]
    direction = "jumped" if m["pct_chg_1w"] > 0 else "dropped"
    out.append(f"Biggest move: {m['name']} {direction} {abs(m['pct_chg_1w']):.0f} percentile points this week (level {_f(m['level'])}, {_signed(m['chg_1w_pct'], 0)}%).")

    # 5. Rates vs equities
    if "MOVE" in t.index and "VIX" in t.index:
        gap = t.loc["MOVE", "pct"] - t.loc["VIX", "pct"]
        if gap > 30:
            out.append(f"Bonds are more nervous than stocks: MOVE ranks {_f(t.loc['MOVE', 'pct'], 0)} vs VIX {_f(t.loc['VIX', 'pct'], 0)} (percentiles).")
        elif gap < -30:
            out.append(f"Equity vol is running ahead of rates vol (VIX percentile {_f(t.loc['VIX', 'pct'], 0)} vs MOVE {_f(t.loc['MOVE', 'pct'], 0)}) - this looks equity-specific rather than macro.")

    # 6. India vs US
    if "INDIAVIX" in t.index and "VIX" in t.index:
        gap = t.loc["INDIAVIX", "pct"] - t.loc["VIX", "pct"]
        if abs(gap) > 30:
            side = "calmer than" if gap < 0 else "more stressed than"
            out.append(f"India is {side} the US on a relative basis: India VIX percentile {_f(t.loc['INDIAVIX', 'pct'], 0)} vs VIX {_f(t.loc['VIX', 'pct'], 0)}.")

    # 7. Variance risk premium
    vrp = snap["vrp"]
    if not math.isnan(vrp):
        if vrp < 0:
            out.append(f"VIX is below S&P 500 realised vol (VRP {_signed(vrp)} pts) - options are cheap against what the market is actually delivering.")
        elif vrp > 6:
            out.append(f"Options look rich: VIX sits {_f(vrp)} pts above 1M realised vol - the market is paying up for protection.")

    # 8. Vol of vol
    if not math.isnan(snap["vvix_pct"]) and snap["vvix_pct"] >= 80:
        out.append(f"VVIX is at the {ordinal(snap['vvix_pct'])} percentile ({_f(snap['vvix'])}) - options on the VIX itself are expensive, a sign of hedging demand.")

    return out


def markdown(snap: dict, sources: dict, demo: bool) -> str:
    t = snap["table"].sort_values("pct", ascending=False)
    lines = [f"# Cross-Asset Volatility Regime - {snap['asof']:%d %b %Y}", ""]
    if demo:
        lines += ["> **SIMULATED DATA** - demo run, not real market levels.", ""]
    lines += [f"**Composite score:** {_f(snap['score'], 0)}/100 - **{snap['regime']}** "
              f"(1w ago {_f(snap['score_1w'], 0)}, 1m ago {_f(snap['score_1m'], 0)})", "",
              "## What the data says", ""]
    lines += [f"- {s}" for s in insights(snap)]
    lines += ["", "## Dashboard", "", "| Market | Level | 1w chg | 3y percentile | 1w pct chg |", "|---|---:|---:|---:|---:|"]
    for k, r in t.iterrows():
        lag = " †" if "last_obs" in r and r["last_obs"] < snap["asof"] else ""
        lines.append(f"| {r['name']}{lag} | {_f(r['level'])} | {_signed(r['chg_1w'])} | {_f(r['pct'], 0)} | {_signed(r['pct_chg_1w'], 0)} |")
    lines += ["", f"VIX/VIX3M: {_f(snap['ts_ratio'], 2)} ({curve_state(snap['ts_ratio'])}) · "
              f"VRP: {_signed(snap['vrp'])} pts · VVIX: {_f(snap['vvix'])}"]
    lag_rows = t[t["last_obs"] < snap["asof"]] if "last_obs" in t else t.iloc[0:0]
    if len(lag_rows):
        lines += ["", "† Latest available close used: "
                  + ", ".join(f"{r['name']} ({r['last_obs']:%d %b})" for _, r in lag_rows.iterrows())]
    if snap.get("excluded"):
        lines += ["", f"Excluded this run (no fresh data): {', '.join(snap['excluded'])}. "
                  f"Weights renormalised over {snap['n_markets']} markets."]
    lines += ["", "## Sources", ""]
    lines += [f"- {k}: {v}" for k, v in sources.items()]
    lines += ["", TRADEMARKS, "", "_Observations from public data, not investment advice._", ""]
    return "\n".join(lines)


TRADEMARKS = ("VIX®, VVIX®, OVX® and GVZ® are trademarks of Cboe Exchange, Inc.; MOVE Index is ICE BofA's; "
              "VSTOXX® is STOXX Ltd.'s; India VIX is NSE Indices Ltd.'s. This project is independent and not affiliated with any of them.")


def linkedin_post(snap: dict, demo: bool) -> str:
    ins = insights(snap)
    asof = f"{snap['asof']:%d %b %Y}"
    groups = list(dict.fromkeys(snap["table"]["group"]))
    labels = {"US equity": "US equities", "EU equity": "European equities", "India equity": "Indian equities",
              "EM equity": "EM equities", "Rates": "Treasuries", "Commodities": "commodities (oil, gold)", "FX": "FX"}
    covered = [labels.get(g, g) for g in groups]
    covered_txt = ", ".join(covered[:-1]) + " and " + covered[-1] if len(covered) > 1 else covered[0]
    body = [
        f"Cross-asset volatility check - data as of {asof} close",
        "",
        f"My composite vol score: {_f(snap['score'], 0)}/100 -> {snap['regime']} "
        f"(data to {snap['asof']:%d %b} close, {snap['n_markets']} markets).",
        "",
        "What stood out:",
    ]
    body += [f"• {s}" for s in ins[1:5]]
    body += [
        "",
        f"The score blends 3-year percentile ranks of volatility across {covered_txt}, "
        "with an extra penalty when the VIX curve inverts.",
        "",
        "Code and method are open on GitHub (link in comments). Happy to hear how others read the vol picture this week.",
        "",
        "Not investment advice - a description of what public data shows, not a forecast.",
        "",
        "#Volatility #Derivatives #Options #VIX #MacroMarkets #QuantFinance",
    ]
    if demo:
        body.insert(0, "[DEMO - SIMULATED DATA, DO NOT POST]\n")
    return "\n".join(body)
