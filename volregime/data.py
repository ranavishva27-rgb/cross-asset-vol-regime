"""Data loading: Yahoo Finance (via yfinance) with FRED as a no-key fallback.

All free sources. Index levels are end-of-day closes; nothing here is tick data.
"""
from __future__ import annotations

import io
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from . import config

log = logging.getLogger(__name__)


def _empty() -> pd.Series:
    return pd.Series(dtype=float, index=pd.DatetimeIndex([]))


def _fetch_yahoo(ticker: str, start: str, tries: int = 3) -> pd.Series:
    """One ticker from Yahoo, with backoff - Yahoo rate-limits cloud servers fairly often."""
    import time

    import yfinance as yf

    for attempt in range(tries):
        try:
            df = yf.download(ticker, start=start, progress=False, auto_adjust=False, threads=False)
            if df is not None and not df.empty:
                close = df["Close"]
                if isinstance(close, pd.DataFrame):  # newer yfinance returns a column per ticker
                    close = close.iloc[:, 0]
                close.index = pd.to_datetime(close.index).tz_localize(None).normalize()
                close = close.astype(float).dropna()
                if not close.empty:
                    return close
        except Exception as e:
            log.warning("Yahoo %s attempt %d: %s", ticker, attempt + 1, e)
        time.sleep(3 * (attempt + 1))
    return _empty()


def _fetch_fred(series_id: str, start: str) -> pd.Series:
    import requests

    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}&cosd={start}"
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text))
    df.columns = ["date", "value"]
    df["date"] = pd.to_datetime(df["date"])
    df["value"] = pd.to_numeric(df["value"], errors="coerce")  # FRED uses "." for gaps
    out = df.set_index("date")["value"].dropna()
    out.index = pd.DatetimeIndex(out.index)
    return out


def _fetch_stoxx(symbol: str, start: str) -> pd.Series:
    """Official STOXX daily history file (free, no key), e.g. VSTOXX = V2TX."""
    import requests

    url = f"https://www.stoxx.com/document/Indices/Current/HistoricalData/h_{symbol.lower()}.txt"
    r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0 (vol-regime research bot)"})
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text), sep=";")
    df.columns = [c.strip().lower() for c in df.columns]
    df["date"] = pd.to_datetime(df["date"], format="%d.%m.%Y", errors="coerce")
    df["indexvalue"] = pd.to_numeric(df["indexvalue"], errors="coerce")
    out = df.dropna(subset=["date", "indexvalue"]).set_index("date")["indexvalue"].sort_index()
    out.index = pd.DatetimeIndex(out.index)
    return out[out.index >= pd.Timestamp(start)]


def fetch_one(yahoo: str | None, fred: str | None, start: str,
              stoxx: str | None = None) -> tuple[pd.Series, str]:
    """Yahoo first; if Yahoo lacks history, use STOXX/FRED and append any newer Yahoo closes.

    Returns (series, source_label)."""
    y = _empty()
    if yahoo:
        try:
            y = _fetch_yahoo(yahoo, start)
            if len(y) > config.MIN_PERIODS:
                return y, f"Yahoo {yahoo}"
        except Exception as e:  # network / ticker issues are expected now and then
            log.warning("Yahoo %s failed: %s", yahoo, e)
    for name, fn, ident in (("STOXX", _fetch_stoxx, stoxx), ("FRED", _fetch_fred, fred)):
        if not ident:
            continue
        try:
            s = fn(ident, start)
        except Exception as e:
            log.warning("%s %s failed: %s", name, ident, e)
            continue
        if len(s) > config.MIN_PERIODS:
            label = f"{name} {ident}"
            if len(y) and y.index[-1] > s.index[-1]:  # FRED lags a day or two; splice Yahoo's latest closes
                s = pd.concat([s, y[y.index > s.index[-1]]])
                label += f" + latest from Yahoo {yahoo}"
            return s, label
    return _empty(), "unavailable"


def realised_vol(prices: pd.Series, window: int = config.REALISED_WINDOW) -> pd.Series:
    """Annualised close-to-close realised vol, in vol points (e.g. 7.5 = 7.5%)."""
    rets = np.log(prices).diff()
    return rets.rolling(window).std() * np.sqrt(252) * 100


def load_live(start: str = config.HISTORY_START) -> tuple[pd.DataFrame, dict]:
    """Download every series. Returns (panel of daily levels, {key: source})."""
    cols, sources, last_obs = {}, {}, {}
    for s in config.SERIES:
        raw, src = fetch_one(s["yahoo"], s["fred"], start, s.get("stoxx"))
        if not raw.empty:
            last_obs[s["key"]] = raw.index[-1]
        if s["kind"] == "realised" and not raw.empty:
            raw = realised_vol(raw)
        cols[s["key"]] = raw
        sources[s["key"]] = src
    for key, spec in config.SUPPORT.items():
        raw, src = fetch_one(spec["yahoo"], spec["fred"], start)
        if not raw.empty:
            last_obs[key] = raw.index[-1]
        cols[key] = raw
        sources[key] = src
    panel = pd.DataFrame(cols)
    panel.index = pd.DatetimeIndex(pd.to_datetime(panel.index))
    panel = panel.sort_index()
    # Different markets have different holidays: carry the last close forward a few days.
    panel = panel.ffill(limit=5)
    panel = panel[panel["VIX"].notna()] if panel["VIX"].notna().any() else panel
    # Only use completed sessions: before 21:30 UTC (US close + buffer) today's row is partial.
    now = pd.Timestamp.now(tz="UTC")
    if now.hour * 60 + now.minute < 21 * 60 + 30:
        panel = panel[panel.index < now.tz_localize(None).normalize()]
    if len(panel):
        last_obs = {k: min(d, panel.index[-1]) for k, d in last_obs.items()}
    for k, d in last_obs.items():
        sources[k] = f"{sources[k]} (last close {d:%Y-%m-%d})"
    panel.attrs["last_obs"] = last_obs
    return panel, sources


# ---------------------------------------------------------------------------
# Demo data: a regime-switching simulation so the pipeline can run offline.
# Clearly labelled as simulated in every output it produces.
# ---------------------------------------------------------------------------

_DEMO_LEVELS = {  # long-run mean, factor beta, idiosyncratic vol
    "VIX": (17, 1.0, 0.03), "V2TX": (19, 0.9, 0.035), "INDIAVIX": (14, 0.6, 0.045),
    "VXEEM": (20, 0.85, 0.035), "MOVE": (100, 0.55, 0.04), "OVX": (35, 0.5, 0.05),
    "GVZ": (16, 0.35, 0.045), "EURUSD_RV": (7, 0.35, 0.05), "USDJPY_RV": (9, 0.4, 0.06),
    "VVIX": (90, 0.6, 0.03),
}


def load_demo(days: int = 2600, seed: int = 7) -> tuple[pd.DataFrame, dict]:
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=days)
    # common vol factor: mean-reverting log process with occasional jumps
    f = np.zeros(days)
    for t in range(1, days):
        jump = rng.normal(0.35, 0.15) if rng.random() < 0.006 else 0.0
        f[t] = f[t - 1] * 0.975 + rng.normal(0, 0.045) + jump
    # push the last month into a stress-ish spike so the demo shows a story
    f[-25:] += np.linspace(0, 0.12, 25)
    panel = {}
    for key, (mu, beta, ivol) in _DEMO_LEVELS.items():
        e = np.zeros(days)
        for t in range(1, days):
            e[t] = e[t - 1] * 0.96 + rng.normal(0, ivol)
        panel[key] = mu * np.exp(beta * f + e - 0.5 * (beta * 0.2) ** 2)
    vix = panel["VIX"]
    slope = 0.10 - 0.25 * np.clip(f, -1, 1.5)          # contango in calm, inverts in stress
    panel["VIX9D"] = vix * (1 - slope * 0.6)
    panel["VIX3M"] = vix * (1 + slope)
    panel["VIX6M"] = vix * (1 + slope * 1.4)
    rets = rng.normal(0.0003, 1, days) * (vix / 100 / np.sqrt(252)) * 0.85
    panel["SPX"] = 4000 * np.exp(np.cumsum(rets))
    df = pd.DataFrame(panel, index=idx)
    return df, {k: "SIMULATED" for k in df.columns}


def save_panel(panel: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    panel.to_csv(path, float_format="%.4f")
