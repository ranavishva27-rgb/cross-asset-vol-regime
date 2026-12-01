import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from volregime import config, data, regime, report

ROOT = Path(__file__).resolve().parents[1]


def test_rolling_percentile_top_and_bottom():
    s = pd.Series(np.arange(1, 301, dtype=float))
    p = regime.rolling_percentile(s, window=252, min_periods=252)
    assert p.iloc[:251].isna().all()
    assert p.iloc[-1] == pytest.approx(100.0)          # rising series -> always at the top
    s2 = pd.Series(np.arange(300, 0, -1, dtype=float))
    assert regime.rolling_percentile(s2, 252, 252).iloc[-1] == pytest.approx(100 / 252)


def test_ts_addon_bounds():
    assert regime.ts_addon(0.85) == 0
    assert regime.ts_addon(config.TS_START) == 0
    assert regime.ts_addon(config.TS_FULL) == pytest.approx(config.TS_MAX_ADD)
    assert regime.ts_addon(2.0) == pytest.approx(config.TS_MAX_ADD)


def test_composite_renormalises_missing_weights():
    idx = pd.RangeIndex(3)
    pct = pd.DataFrame({"VIX": [80.0, 80, 80], "MOVE": [20.0, np.nan, 20]}, index=idx)
    ratio = pd.Series([0.9, 0.9, 0.9], index=idx)
    out = regime.composite(pct, ratio)
    # full set below 40% of total weight -> no score published
    assert out.isna().all()
    # with all keys at 50 the composite is 50
    full = pd.DataFrame({k: [50.0] for k in regime.KEYS})
    assert regime.composite(full, pd.Series([0.9])).iloc[0] == pytest.approx(50.0)


def test_composite_adds_curve_penalty_and_clips():
    full = pd.DataFrame({k: [95.0] for k in regime.KEYS})
    assert regime.composite(full, pd.Series([1.2])).iloc[0] == 100.0


@pytest.mark.parametrize("score,label", [(0, "Calm"), (24.9, "Calm"), (25, "Normal"),
                                         (50, "Elevated"), (74.9, "Elevated"), (75, "Stress"), (100, "Stress")])
def test_regime_label(score, label):
    assert regime.regime_label(score) == label


def test_realised_vol_constant_returns_is_zero():
    prices = pd.Series(100 * np.exp(np.arange(60) * 0.001))
    rv = data.realised_vol(prices).dropna()
    assert rv.abs().max() < 1e-8


def test_snapshot_and_insights_on_demo():
    panel, _ = data.load_demo(days=1200, seed=3)
    snap = regime.snapshot(panel)
    assert 0 <= snap["score"] <= 100
    assert snap["regime"] in {"Calm", "Normal", "Elevated", "Stress"}
    assert set(snap["table"].index) <= set(regime.KEYS)
    ins = report.insights(snap)
    assert ins and ins[0].startswith("Composite vol score")
    assert "SIMULATED" in report.linkedin_post(snap, demo=True)
    assert report.curve_state(1.05) == "backwardation" and report.curve_state(0.85) == "contango"
    assert report.curve_state(float("nan")) == "unknown"


def test_end_to_end_demo(tmp_path):
    r = subprocess.run([sys.executable, str(ROOT / "run.py"), "--demo", "--out", str(tmp_path)],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr
    for f in ["1_regime_card.png", "2_composite_history.png", "3_vix_term_structure.png",
              "4_heatmap.png", "linkedin_carousel.pdf", "latest.md", "linkedin_post.txt"]:
        assert (tmp_path / f).stat().st_size > 0


def test_stale_series_excluded():
    panel, _ = data.load_demo(days=1200, seed=3)
    last = {k: panel.index[-1] for k in panel.columns}
    last["MOVE"] = panel.index[-1] - pd.Timedelta(days=20)
    snap = regime.snapshot(panel, last_obs=last)
    assert "MOVE" in snap["excluded"] and "MOVE" not in snap["table"].index


def test_live_pipeline_survives_yahoo_block(tmp_path, monkeypatch):
    """Yahoo blocked, FRED working: run must still finish and drop only Yahoo-only markets."""
    from volregime import charts
    demo, _ = data.load_demo(days=1500, seed=5)
    fred = {"VIXCLS": "VIX", "VXVCLS": "VIX3M", "OVXCLS": "OVX", "GVZCLS": "GVZ",
            "VXEEMCLS": "VXEEM", "SP500": "SPX", "DEXUSEU": "SPX", "DEXJPUS": "SPX"}

    def blocked(*a, **k):
        raise RuntimeError("YFRateLimitError")

    monkeypatch.setattr(data, "_fetch_yahoo", lambda t, s: data._empty())
    monkeypatch.setattr(data, "_fetch_fred", lambda sid, s: demo[fred[sid]].dropna() if sid in fred else data._empty())
    monkeypatch.setattr(data, "_fetch_stoxx", lambda sym, s: demo["V2TX"].dropna())
    panel, src = data.load_live()
    assert isinstance(panel.index, pd.DatetimeIndex)
    snap = regime.snapshot(panel)
    assert set(snap["excluded"]) == {"INDIAVIX", "MOVE"}
    assert src["V2TX"].startswith("STOXX V2TX")
    charts.make_all(snap, tmp_path, demo=False)
    assert (tmp_path / "1_regime_card.png").exists()


def test_fred_history_spliced_with_newer_yahoo_close(monkeypatch):
    hist = pd.Series(np.linspace(20, 30, 400), index=pd.bdate_range("2025-01-01", periods=400))
    newer = pd.Series([34.3], index=[hist.index[-1] + pd.offsets.BDay(1)])
    monkeypatch.setattr(data, "_fetch_yahoo", lambda t, s: newer)
    monkeypatch.setattr(data, "_fetch_fred", lambda sid, s: hist)
    s, label = data.fetch_one("^VXEEM", "VXEEMCLS", "2015-01-01")
    assert s.index[-1] == newer.index[0] and s.iloc[-1] == 34.3
    assert len(s) == 401 and "latest from Yahoo" in label


def test_stoxx_file_parsing(monkeypatch):
    import requests

    class R:
        text = "Date;Symbol;Indexvalue\n27.11.2026;V2TX;22.2891\n30.11.2026;V2TX;20.989\n"
        def raise_for_status(self):
            pass

    monkeypatch.setattr(requests, "get", lambda *a, **k: R())
    s = data._fetch_stoxx("V2TX", "2026-01-01")
    assert list(s.index.strftime("%Y-%m-%d")) == ["2026-11-27", "2026-11-30"]
    assert s.iloc[-1] == pytest.approx(20.989)


def test_lagged_series_flagged_in_report():
    panel, _ = data.load_demo(days=1200, seed=3)
    last = {k: panel.index[-1] for k in panel.columns}
    last["OVX"] = panel.index[-2]
    snap = regime.snapshot(panel, last_obs=last)
    md = report.markdown(snap, {}, demo=True)
    assert "OVX (Crude oil) †" in md and "Latest available close used" in md


def test_excluded_markets_listed_in_report():
    panel, _ = data.load_demo(days=1200, seed=3)
    last = {k: panel.index[-1] for k in panel.columns}
    last["MOVE"] = panel.index[-1] - pd.Timedelta(days=20)
    snap = regime.snapshot(panel, last_obs=last)
    assert "Excluded this run (no fresh data): MOVE" in report.markdown(snap, {}, demo=True)


@pytest.mark.parametrize("x,out", [(1, "1st"), (2, "2nd"), (3, "3rd"), (11, "11th"), (12, "12th"),
                                   (13, "13th"), (21, "21st"), (83, "83rd"), (92, "92nd"), (100, "100th")])
def test_ordinal(x, out):
    assert report.ordinal(x) == out
