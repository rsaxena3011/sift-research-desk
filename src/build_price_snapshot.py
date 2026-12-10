"""Build the INFY.NS price snapshot.

Two modes:
  1. from_yahoo_csv(csv_path): convert a Yahoo Finance history download
     (Date,Open,High,Low,Close,Adj Close,Volume) into the snapshot JSON.
     This is the real path. The CSV must come from a browser download
     (NSE/Yahoo are blocked from this VM's network), dropped into
     data/raw/ as infy_history.csv.
  2. placeholder(): build a clearly-marked synthetic snapshot so the engine,
     tests and UI run end-to-end before the real CSV lands. The snapshot is
     badged PLACEHOLDER-SYNTHETIC everywhere and must never ship.

Snapshot schema:
  snapshot_id, ticker, source, generated_at_utc/ist, badge (CACHED or
  PLACEHOLDER-SYNTHETIC), latest {date, close, adj_close},
  daily [{date, close, adj_close}] oldest first,
  quarter_end_closes [{quarter, period_end, close_date, close}] (20 entries),
  window_252 {start_date, end_date, count}
"""
import csv
import json
import os
import random
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
LEDGER_PATH = os.path.join(DATA, "evidence_store.json")
SNAP_PATH = os.path.join(DATA, "price_snapshot.json")

# The 20 quarter-ends for the P/E band: Q3 FY22 (Dec 2021) to Q2 FY27 (Sep 2026).
QUARTER_ENDS = [
    ("Q3 FY22", "2021-12-31"), ("Q4 FY22", "2022-03-31"),
    ("Q1 FY23", "2022-06-30"), ("Q2 FY23", "2022-09-30"),
    ("Q3 FY23", "2022-12-31"), ("Q4 FY23", "2023-03-31"),
    ("Q1 FY24", "2023-06-30"), ("Q2 FY24", "2023-09-30"),
    ("Q3 FY24", "2023-12-31"), ("Q4 FY24", "2024-03-31"),
    ("Q1 FY25", "2024-06-30"), ("Q2 FY25", "2024-09-30"),
    ("Q3 FY25", "2024-12-31"), ("Q4 FY25", "2025-03-31"),
    ("Q1 FY26", "2025-06-30"), ("Q2 FY26", "2025-09-30"),
    ("Q3 FY26", "2025-12-31"), ("Q4 FY26", "2026-03-31"),
    ("Q1 FY27", "2026-06-30"), ("Q2 FY27", "2026-09-30"),
]


def _ist_now():
    utc = datetime.now(timezone.utc)
    ist = utc + timedelta(hours=5, minutes=30)
    return utc.strftime("%Y-%m-%dT%H:%M:%SZ"), ist.strftime("%Y-%m-%dT%H:%M:%S+05:30")


def _build(daily, source, snapshot_id, badge):
    """daily: list of dicts {date, close, adj_close} sorted oldest first."""
    daily = sorted(daily, key=lambda d: d["date"])
    # Quarter-end close = last trading day on or before the calendar quarter-end.
    qe = []
    for label, end in QUARTER_ENDS:
        cands = [d for d in daily if d["date"] <= end]
        if not cands:
            qe.append({"quarter": label, "period_end": end, "close_date": None, "close": None})
        else:
            last = cands[-1]
            qe.append({"quarter": label, "period_end": end, "close_date": last["date"], "close": last["close"]})
    window = daily[-252:] if len(daily) >= 252 else daily
    utc_s, ist_s = _ist_now()
    snap = {
        "snapshot_id": snapshot_id,
        "ticker": "INFY.NS",
        "exchange": "NSE",
        "currency": "INR",
        "source": source,
        "generated_at_utc": utc_s,
        "generated_at_ist": ist_s,
        "badge": badge,
        "latest": {"date": daily[-1]["date"], "close": daily[-1]["close"], "adj_close": daily[-1]["adj_close"]},
        "daily_count": len(daily),
        "daily": daily,
        "quarter_end_closes": qe,
        "window_252": {
            "start_date": window[0]["date"] if window else None,
            "end_date": window[-1]["date"] if window else None,
            "count": len(window),
        },
    }
    return snap


def from_yahoo_csv(csv_path, out_path=SNAP_PATH):
    daily = []
    with open(csv_path, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                close = float(row["Close"])
                adj = float(row["Adj Close"])
            except (KeyError, ValueError, TypeError):
                continue
            if close <= 0 or adj <= 0:
                continue
            daily.append({"date": row["Date"], "close": round(close, 2), "adj_close": round(adj, 2)})
    assert len(daily) >= 252, f"need at least 252 closes, got {len(daily)}"
    snap = _build(daily, "NSE India historical data, direct browser download "
                  "(INFY.NS, EQ series, six yearly CSVs merged by "
                  "src/merge_nse_history.py). Adj Close set equal to Close: "
                  "NSE carries no adjustment factor, so the 252-day return "
                  "is a price return excluding dividends.",
                  "price-" + datetime.now(timezone.utc).strftime("%Y-%m-%d") + "-v1", "CACHED")
    missing_qe = [q for q in snap["quarter_end_closes"] if q["close"] is None]
    assert not missing_qe, f"missing quarter-end closes: {missing_qe}"
    with open(out_path, "w") as f:
        json.dump(snap, f, indent=2)
    print(f"Wrote {out_path}: {len(daily)} closes, latest {snap['latest']}")
    return snap


def placeholder(out_path=SNAP_PATH):
    """Deterministic synthetic series. PLACEHOLDER ONLY. Never ships."""
    import pandas as pd
    rng = random.Random(42)
    days = pd.bdate_range("2021-01-01", "2026-12-09")
    price = 1000.0
    daily = []
    for d in days:
        ret = rng.gauss(0.0004, 0.012)
        price = price * (1 + ret)
        daily.append({"date": d.strftime("%Y-%m-%d"), "close": round(price, 2), "adj_close": round(price, 2)})
    snap = _build(daily, "PLACEHOLDER-SYNTHETIC: deterministic random walk, seed 42. NOT real market data.",
                  "price-placeholder-2026-12-10-v1", "PLACEHOLDER-SYNTHETIC")
    with open(out_path, "w") as f:
        json.dump(snap, f, indent=2)
    print(f"Wrote placeholder {out_path}: {len(daily)} closes, latest {snap['latest']}")
    return snap


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "placeholder":
        placeholder()
    elif len(sys.argv) > 2 and sys.argv[1] == "csv":
        from_yahoo_csv(sys.argv[2])
    else:
        print("usage: build_price_snapshot.py placeholder | csv <path-to-infy_history.csv>")
