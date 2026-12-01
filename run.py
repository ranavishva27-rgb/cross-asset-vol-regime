"""Build the cross-asset volatility regime dashboard.

    python run.py            # live data (Yahoo Finance / FRED)
    python run.py --demo     # simulated data, runs offline
"""
from __future__ import annotations

import argparse
import logging
from pathlib import Path

from volregime import charts, data, regime, report

ROOT = Path(__file__).parent


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--demo", action="store_true", help="use simulated data (offline)")
    ap.add_argument("--out", default=str(ROOT / "output"), help="output folder")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    out = Path(args.out)
    if args.demo:
        panel, sources = data.load_demo()
    else:
        panel, sources = data.load_live()
        missing = [k for k, v in sources.items() if v == "unavailable"]
        if missing:
            logging.warning("No data for: %s (excluded, weights renormalised)", ", ".join(missing))
    data.save_panel(panel, out / "data" / "levels.csv")

    snap = regime.snapshot(panel)
    snap["composite"].dropna().round(2).to_csv(out / "data" / "composite_history.csv", header=["score"])

    files = charts.make_all(snap, out, demo=args.demo)
    (out / "latest.md").write_text(report.markdown(snap, sources, args.demo), encoding="utf-8")
    (out / "linkedin_post.txt").write_text(report.linkedin_post(snap, args.demo), encoding="utf-8")

    print(f"\n{snap['asof']:%Y-%m-%d}  score {snap['score']:.0f}/100  regime {snap['regime']}")
    for s in report.insights(snap):
        print(" -", s)
    print("\nWrote:", *[f.name for f in files], "latest.md", "linkedin_post.txt", sep="\n  ")


if __name__ == "__main__":
    main()
