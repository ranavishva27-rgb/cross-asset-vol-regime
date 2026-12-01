# Cross-Asset Volatility Regime Dashboard

A single score, from 0 to 100, for how stressed global markets are right now, built from implied and realised volatility across equities, rates, commodities and FX.

It refreshes automatically every weekday evening (22:15 UTC, after the US close) via GitHub Actions, using completed trading sessions only. Each run produces LinkedIn-ready charts and a plain-English summary of what changed.

![Regime card](output/1_regime_card.png)

## Why

Vol indices are usually watched one at a time: VIX for US stocks, MOVE for Treasuries, India VIX for Nifty. But stress rarely stays in one place. It can start in rates and spill into equities, or stay local to one market.

This project puts the main vol gauges on one common scale. That way it's easy to see whether stress is **broad or concentrated**, and whether it's **building or fading**.

## What it tracks

| Market | Gauge | Type |
|---|---|---|
| US equity | VIX (S&P 500) | Implied |
| European equity | VSTOXX | Implied |
| Indian equity | India VIX (Nifty) | Implied |
| EM equity | Cboe EM ETF Vol (VXEEM) | Implied |
| US rates | ICE BofA MOVE | Implied |
| Crude oil | OVX | Implied |
| Gold | GVZ | Implied |
| FX | EUR/USD, USD/JPY 1M realised vol | Realised (computed from spot) |

Supporting data: VIX9D, VIX3M and VIX6M (term structure), VVIX (vol of vol), and S&P 500 (realised vol for the variance risk premium).

## Method

1. **Normalise.** Each gauge is converted to its percentile rank over the trailing 3 years (756 trading days, at least 1 year of history required). A MOVE of 110 and an India VIX of 15 now mean something comparable.
2. **Blend.** The composite is a weighted average of the percentiles (weights are in `volregime/config.py`: VIX 22%, MOVE 16%, VSTOXX 10%, India VIX 10%, OVX 10%, FX 18% combined, EM 8%, gold 6%). If a series is missing on a given day, the weights are renormalised. No score is published if less than 40% of the weight is available.
3. **Curve penalty.** When VIX/VIX3M rises above 0.95, up to 15 extra points are added, reaching the full 15 at 1.10. An inverted VIX curve is one of the cleanest signs that stress is being priced *now*.
4. **Regime.** Calm < 25 ≤ Normal < 50 ≤ Elevated < 75 ≤ Stress.

The written conclusions in `output/latest.md` come from simple, transparent rules: curve state, breadth of stress, biggest weekly mover, rates vs equities, India vs US, VRP sign and VVIX extremes. Every sentence maps directly to a number.

## Output (each run)

| File | Use |
|---|---|
| `output/1_regime_card.png` | Headline image: score, regime, every market's percentile |
| `output/2_composite_history.png` | 3-year history with regime bands |
| `output/3_vix_term_structure.png` | VIX curve today vs 1 week and 1 month ago |
| `output/4_heatmap.png` | Percentile heatmap, last 12 weeks |
| `output/linkedin_carousel.pdf` | All four charts as a LinkedIn document carousel |
| `output/latest.md` | Dashboard table + written conclusions |
| `output/linkedin_post.txt` | Draft post text |
| `output/data/composite_history.csv` | Composite score history (raw vendor levels are kept local, not published) |

All images are 1080×1350 (4:5), the format LinkedIn's feed displays largest.

## Run it

```bash
pip install -r requirements.txt
python run.py          # live data
python run.py --demo   # simulated data, works offline
pytest -q
```

## Data and limitations

- **Free sources only:** Yahoo Finance via `yfinance`; VSTOXX from STOXX's official daily history file; FRED as a no-key fallback (VIX, VIX3M, OVX, GVZ, VXEEM, S&P 500, EUR/USD, USD/JPY). Levels are end-of-day closes, not intraday ticks.
- When FRED supplies the history but lags by a day or two, the latest closes from Yahoo are appended so the reading is current.
- Partial sessions are never used: a run before 21:30 UTC ignores the current day.
- A market whose latest close is older than the dashboard date is marked † on the card and in `latest.md` with the date used.
- Download retries with backoff; a market with no fresh data is excluded, named in `latest.md`, and the weights are renormalised.
- Spot checks of the 30 Nov 2026 run against Yahoo's published closes matched for VIX, VIX3M, MOVE, India VIX, OVX, GVZ and VVIX.
- FX implied vol has no free daily index, so FX uses 1-month realised vol as a proxy.
- Percentile ranks are relative to the last 3 years. After a long calm spell, a modest rise can rank high.
- Any series that stops updating for more than 7 days is excluded from that run and named in `latest.md`, so old prints never pass as today's data.
- Raw index levels are not committed to the repo; only derived percentiles, scores and charts are published.
- This is a research and monitoring tool that describes current conditions. It is **not a forecast and not investment advice**.

VIX®, VVIX®, OVX® and GVZ® are trademarks of Cboe Exchange, Inc.; the MOVE Index belongs to ICE BofA; VSTOXX® to STOXX Ltd.; India VIX to NSE Indices Ltd. This project is independent and not affiliated with or endorsed by any of them.

## Author

Vishvajeet Singh: equity derivatives and market research (~5 years), MBA candidate at Durham University Business School, CMT Level II.
