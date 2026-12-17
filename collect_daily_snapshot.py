"""Append today's (UTC) 24h volume per exchange and pair to data/bonk_daily_history.csv.

Run once a day, close to the end of the UTC day. Re-running on the same day replaces that day's rows.
"""
from pathlib import Path

import pandas as pd

from bonk_data import API_URL, get_json, parse_markets

PATH = Path(__file__).parent / "data" / "bonk_daily_history.csv"


def main():
    f = parse_markets(get_json(API_URL))
    if f.empty:
        raise SystemExit("No markets returned; nothing recorded.")
    today = pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d")
    snap = (f.groupby(["exchange", "pair"], as_index=False)
            .agg(volume=("volume", "sum"), volume_prev=("volume_prev", lambda s: s.sum(min_count=1))))
    snap.insert(0, "date", today)
    if PATH.exists():
        old = pd.read_csv(PATH)
        snap = pd.concat([old[old["date"] != today], snap], ignore_index=True)
    PATH.parent.mkdir(parents=True, exist_ok=True)
    snap.to_csv(PATH, index=False)
    print(f"Recorded {today}: {int((snap['date'] == today).sum())} rows")


if __name__ == "__main__":
    main()
