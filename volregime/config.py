"""Series universe, weights and regime thresholds.

Everything tunable lives here so the methodology is easy to read and change.
"""

# Each series: key, display name, asset-class group, data sources (tried in order),
# composite weight, and kind ("implied" = an implied-vol index, "realised" = computed
# from spot prices).  A FRED id is a no-key fallback for the US Cboe indices; "stoxx" is the
# index symbol in STOXX's official free history files (VSTOXX is no longer on Yahoo).
SERIES = [
    {"key": "VIX",      "name": "VIX (S&P 500)",        "group": "US equity",     "yahoo": "^VIX",      "fred": "VIXCLS",  "weight": 0.22, "kind": "implied"},
    {"key": "V2TX",     "name": "VSTOXX (Euro Stoxx)",  "group": "EU equity",     "yahoo": None, "stoxx": "V2TX", "fred": None, "weight": 0.10, "kind": "implied"},
    {"key": "INDIAVIX", "name": "India VIX (Nifty)",    "group": "India equity",  "yahoo": "^INDIAVIX", "fred": None,      "weight": 0.10, "kind": "implied"},
    {"key": "VXEEM",    "name": "EM equity vol (EEM)",  "group": "EM equity",     "yahoo": "^VXEEM",    "fred": "VXEEMCLS","weight": 0.08, "kind": "implied"},
    {"key": "MOVE",     "name": "MOVE (US Treasuries)", "group": "Rates",         "yahoo": "^MOVE",     "fred": None,      "weight": 0.16, "kind": "implied"},
    {"key": "OVX",      "name": "OVX (Crude oil)",      "group": "Commodities",   "yahoo": "^OVX",      "fred": "OVXCLS",  "weight": 0.10, "kind": "implied"},
    {"key": "GVZ",      "name": "GVZ (Gold)",           "group": "Commodities",   "yahoo": "^GVZ",      "fred": "GVZCLS",  "weight": 0.06, "kind": "implied"},
    {"key": "EURUSD_RV","name": "EUR/USD 1M realised",  "group": "FX",            "yahoo": "EURUSD=X",  "fred": "DEXUSEU",       "weight": 0.09, "kind": "realised"},
    {"key": "USDJPY_RV","name": "USD/JPY 1M realised",  "group": "FX",            "yahoo": "JPY=X",     "fred": "DEXJPUS",       "weight": 0.09, "kind": "realised"},
]

# Supporting series used for term structure, vol-of-vol and the variance risk premium.
# They are not part of the composite average.
SUPPORT = {
    "VIX9D": {"yahoo": "^VIX9D", "fred": None},
    "VIX3M": {"yahoo": "^VIX3M", "fred": "VXVCLS"},
    "VIX6M": {"yahoo": "^VIX6M", "fred": None},
    "VVIX":  {"yahoo": "^VVIX",  "fred": None},
    "SPX":   {"yahoo": "^GSPC",  "fred": "SP500"},
}

LOOKBACK_DAYS = 756          # ~3 trading years for percentile ranks
MIN_PERIODS = 252            # need at least 1 year of history to rank
REALISED_WINDOW = 21         # 1-month realised vol
HISTORY_START = "2015-01-01"

# Term-structure stress add-on: VIX/VIX3M above TS_START adds up to TS_MAX_ADD points,
# reaching the max at TS_FULL (deep backwardation).
TS_START = 0.95
TS_FULL = 1.10
TS_MAX_ADD = 15.0

# Composite score -> regime (lower bound inclusive)
REGIMES = [
    (0,  "Calm"),
    (25, "Normal"),
    (50, "Elevated"),
    (75, "Stress"),
]

import os

# On GitHub Actions this fills in automatically (e.g. "github.com/vishvajeet/cross-asset-vol-regime")
GITHUB_HANDLE = "github.com/" + os.environ.get("GITHUB_REPOSITORY", "<your-username>/cross-asset-vol-regime")
AUTHOR = "Vishvajeet Singh"
