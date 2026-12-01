"""Regime engine: percentile ranks, term structure, composite score, snapshot."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config

KEYS = [s["key"] for s in config.SERIES]
WEIGHTS = pd.Series({s["key"]: s["weight"] for s in config.SERIES})
NAMES = {s["key"]: s["name"] for s in config.SERIES}
GROUPS = {s["key"]: s["group"] for s in config.SERIES}


def rolling_percentile(s: pd.Series, window: int = config.LOOKBACK_DAYS,
                       min_periods: int = config.MIN_PERIODS) -> pd.Series:
    """Percentile (0-100) of each value within its own trailing window, today included."""
    return s.rolling(window, min_periods=min_periods).rank(pct=True) * 100


def percentiles(panel: pd.DataFrame) -> pd.DataFrame:
    cols = [k for k in KEYS if k in panel and panel[k].notna().sum() > config.MIN_PERIODS]
    return pd.DataFrame({k: rolling_percentile(panel[k].dropna()) for k in cols}).reindex(panel.index).ffill(limit=5)


def term_structure_ratio(panel: pd.DataFrame) -> pd.Series:
    """VIX / VIX3M. Below 1 = contango (normal), above 1 = backwardation (stress)."""
    if "VIX3M" not in panel:
        return pd.Series(np.nan, index=panel.index)
    return panel["VIX"] / panel["VIX3M"]


def ts_addon(ratio: pd.Series | float):
    """Extra stress points from an inverted VIX curve, 0..TS_MAX_ADD."""
    x = (ratio - config.TS_START) / (config.TS_FULL - config.TS_START)
    return np.clip(x, 0, 1) * config.TS_MAX_ADD


def composite(pct: pd.DataFrame, ratio: pd.Series) -> pd.Series:
    """Weighted mean of available percentiles (weights renormalised each day) + curve add-on."""
    w = WEIGHTS.reindex(pct.columns)
    mask = pct.notna()
    wsum = mask.mul(w, axis=1).sum(axis=1)
    base = pct.fillna(0).mul(w, axis=1).sum(axis=1) / wsum.replace(0, np.nan)
    # need at least 40% of the total weight present to publish a score
    base[wsum < 0.4 * WEIGHTS.sum()] = np.nan
    add = ts_addon(ratio.reindex(base.index)).fillna(0)
    return (base + add).clip(0, 100)


def regime_label(score: float) -> str:
    if score is None or np.isnan(score):
        return "n/a"
    label = config.REGIMES[0][1]
    for lo, name in config.REGIMES:
        if score >= lo:
            label = name
    return label


def variance_risk_premium(panel: pd.DataFrame) -> pd.Series:
    """VIX minus S&P 500 1M realised vol, in vol points."""
    if "SPX" not in panel:
        return pd.Series(np.nan, index=panel.index)
    rv = np.log(panel["SPX"]).diff().rolling(config.REALISED_WINDOW).std() * np.sqrt(252) * 100
    return panel["VIX"] - rv


def _ago(s: pd.Series, days: int):
    s = s.dropna()
    return s.iloc[-1 - days] if len(s) > days else np.nan


STALE_DAYS = 7  # a series whose last real close is older than this vs the as-of date is excluded


def drop_stale(panel: pd.DataFrame, last_obs: dict | None) -> tuple[pd.DataFrame, list[str]]:
    """Remove series that stopped updating, so forward-filled old prints never pose as today's data."""
    if not last_obs:
        return panel, []
    ref = max(last_obs.get("VIX", panel.index[-1]), panel.index[-1] - pd.Timedelta(days=3))
    stale = [k for k in KEYS if k in panel and (k not in last_obs or (ref - last_obs[k]).days > STALE_DAYS)]
    return panel.drop(columns=stale), stale


def snapshot(panel: pd.DataFrame, last_obs: dict | None = None) -> dict:
    """Everything the charts and the write-up need, for the latest date."""
    last_obs = last_obs if last_obs is not None else panel.attrs.get("last_obs")
    panel, excluded = drop_stale(panel, last_obs)
    pct = percentiles(panel)
    ratio = term_structure_ratio(panel)
    comp = composite(pct, ratio)
    vrp = variance_risk_premium(panel)
    comp_valid = comp.dropna()
    asof = comp_valid.index[-1]

    rows = []
    for k in pct.columns:
        lvl = panel[k].dropna()
        p = pct[k].dropna()
        rows.append({
            "key": k, "name": NAMES[k], "group": GROUPS[k],
            "level": lvl.iloc[-1], "chg_1w": lvl.iloc[-1] - _ago(lvl, 5),
            "chg_1w_pct": (lvl.iloc[-1] / _ago(lvl, 5) - 1) * 100,
            "pct": p.iloc[-1], "pct_1w": _ago(p, 5),
            "last_obs": (last_obs or {}).get(k, lvl.index[-1]),
        })
    table = pd.DataFrame(rows).set_index("key")
    table["pct_chg_1w"] = table["pct"] - table["pct_1w"]

    vvix_pct = rolling_percentile(panel["VVIX"].dropna()).iloc[-1] if "VVIX" in panel and panel["VVIX"].notna().sum() > config.MIN_PERIODS else np.nan

    curve = {}
    for k in ["VIX9D", "VIX", "VIX3M", "VIX6M"]:
        if k in panel and panel[k].notna().any():
            s = panel[k].dropna()
            curve[k] = {"now": s.iloc[-1], "1w": _ago(s, 5), "1m": _ago(s, 21)}

    score = comp_valid.iloc[-1]
    return {
        "asof": asof,
        "score": score,
        "score_1w": _ago(comp, 5),
        "score_1m": _ago(comp, 21),
        "regime": regime_label(score),
        "regime_1w": regime_label(_ago(comp, 5)),
        "ts_ratio": ratio.dropna().iloc[-1] if ratio.notna().any() else np.nan,
        "ts_ratio_1w": _ago(ratio, 5),
        "vrp": vrp.dropna().iloc[-1] if vrp.notna().any() else np.nan,
        "vvix": panel["VVIX"].dropna().iloc[-1] if "VVIX" in panel and panel["VVIX"].notna().any() else np.nan,
        "vvix_pct": vvix_pct,
        "table": table,
        "curve": curve,
        "composite": comp,
        "percentiles": pct,
        "score_pct_3y": rolling_percentile(comp.dropna()).iloc[-1],
        "excluded": excluded,
        "n_markets": len(table),
    }
