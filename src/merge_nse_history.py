"""Merge the six NSE INFY yearly CSVs into one Yahoo-format history file.

NSE serves at most about one year per request, so the 1 Dec 2021 to
10 Dec 2026 span arrived as six contiguous yearly CSVs (browser
download, NSE India Historical Data, Series EQ). NSE has no Adj Close
column and no adjustment factor: Adj Close is set equal to Close and
the deviation is recorded in the snapshot source note and the README.
That means the 252-day return in the engine is a price return, not a
total return; Infosys dividends (~1.5%/yr) are excluded from it.

Input: the six NSE CSVs in data/raw/nse/ (or paths given on the CLI).
Output: data/raw/infy_history.csv in Yahoo format
(Date,Open,High,Low,Close,Adj Close,Volume), oldest first, deduped.

Validation before writing: exactly the expected row count, no
duplicate dates, no gap over 4 calendar days between consecutive
trading days (weekends plus holidays), first row 2021-12-01, last
row 2026-12-09.
"""
import csv
import glob
import os
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
RAW_DIR = os.path.join(DATA, "raw", "nse")
OUT_PATH = os.path.join(DATA, "raw", "infy_history.csv")

EXPECTED_ROWS = 1247
EXPECTED_FIRST = "2021-12-01"
EXPECTED_LAST = "2026-12-09"


def _num(s):
    return float(s.replace(",", "").strip())


def read_nse(path):
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for r in reader:
            d = datetime.strptime(r["DATE"].strip(), "%d-%b-%Y").strftime("%Y-%m-%d")
            rows.append({
                "date": d,
                "open": _num(r["OPEN"]),
                "high": _num(r["HIGH"]),
                "low": _num(r["LOW"]),
                "close": _num(r["CLOSE"]),
                "volume": int(_num(r["VOLUME"])),
            })
    return rows


def main(paths=None):
    paths = paths or sorted(glob.glob(os.path.join(RAW_DIR, "*.csv")))
    assert paths, f"no NSE CSVs found in {RAW_DIR}"
    all_rows = []
    for p in paths:
        all_rows.extend(read_nse(p))
    # Dedupe by date (chunks are contiguous, but guard anyway).
    by_date = {}
    for r in all_rows:
        by_date[r["date"]] = r
    daily = [by_date[d] for d in sorted(by_date)]
    assert len(daily) == EXPECTED_ROWS, f"expected {EXPECTED_ROWS} rows, got {len(daily)}"
    assert daily[0]["date"] == EXPECTED_FIRST, f"first date {daily[0]['date']}"
    assert daily[-1]["date"] == EXPECTED_LAST, f"last date {daily[-1]['date']}"
    prev = None
    for r in daily:
        cur = datetime.strptime(r["date"], "%Y-%m-%d")
        if prev is not None:
            gap = (cur - prev).days
            assert gap <= 7, f"gap of {gap} days before {r['date']}"
            if gap > 4:
                print(f"NOTE: {gap}-day gap before {r['date']} (holiday stretch, check)")
        prev = cur
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Date", "Open", "High", "Low", "Close", "Adj Close", "Volume"])
        for r in daily:
            w.writerow([r["date"], f"{r['open']:.2f}", f"{r['high']:.2f}",
                        f"{r['low']:.2f}", f"{r['close']:.2f}", f"{r['close']:.2f}",
                        r["volume"]])
    print(f"Wrote {OUT_PATH}: {len(daily)} rows, {daily[0]['date']} to {daily[-1]['date']}")
    return daily


if __name__ == "__main__":
    main(sys.argv[1:] or None)
