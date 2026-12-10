# SIFT Research Desk

An autonomous AI research desk for first-time investors in India. Right, sourced, and hard to fool. Built for PromptWars (PromptWars x JSMYN Labs, Hack2Skill / Devfolio).

One company, one ledger, every number shown. Infosys (INFY.NS, NSE), consolidated Ind AS, INR crore.

## What it does

Ask a question about Infosys. The desk answers from a preloaded, immutable evidence store built from the official audited consolidated results, plus a bundled price snapshot. It shows four numbers on the Verdict Strip: Desk Verdict Score, Earnings Support Gap, Manipulation Index, and Evidence Coverage. It also shows the math behind every number, the evidence for every claim, and a planner trace for every run.

Paste a tip and the desk checks it. A guaranteed-return claim scores Manipulation Index 100 and is hard-quarantined: it is shown as caught noise and cannot influence the valuation or the verdict.

## The numbers

- Fundamentals 0-100: TTM revenue growth, TTM PAT growth, PAT margin, ROE, 25% each.
- Valuation 0-100: fair value = median five-year P/E x TTM diluted EPS. Historical reference, never intrinsic value.
- Risk 0-100, 0 = safest: volatility 30%, drawdown 25%, debt to equity 20%, CFO/PAT 25%.
- Data Integrity 0-100: present P0 fields out of 7.
- Desk Verdict Score = 0.40 x Fundamentals + 0.30 x Valuation + 0.20 x (100 - Risk) + 0.10 x Data Integrity, rounded to an integer. Bands: 70+ Strong Evidence Support, 50-70 Mixed Signals, 30-50 Elevated Risk, under 30 Weak Evidence Support.
- Earnings Support Gap: 252 trading days price return (Adj Close) minus YoY TTM PAT growth, in percentage points. The Labour Codes exceptional item (Rs 1,289 crore in Q3 FY26) is 4.19% of TTM PAT, under the 10% line, so the Gap stays computable with a one-off flagged badge and an ex-one-off figure.
- Manipulation Index: 0.40 x Suspicious Content + 0.30 x Weak Sourcing + 0.30 x Contradiction. Quarantine at 60 or higher. Guaranteed-return claims score 100.
- Evidence Coverage: material claims with linked evidence out of total material claims. Quarantined tip claims are excluded.
- Validation tolerance: max(0.01, 0.1% relative).

## Verified figures (from the audited consolidated results)

- Q2 FY26 revenue Rs 44,490 crore; Q2 FY27 revenue Rs 49,244 crore; year-on-year growth 10.7%.
- TTM to Q2 FY27: revenue Rs 189,336 crore (up 11.73%), PAT attributable to owners Rs 30,747 crore (up 9.33%), diluted EPS Rs 75.59, margin 16.24%, ROE 31.89%.
- Balance sheet Sep 30, 2026: total equity Rs 99,543 crore, lease liabilities Rs 8,525 crore, borrowings nil, so debt to equity 0.086.
- TTM cash from operations Rs 35,433 crore, 1.15 times profit.
- Latest reported quarter: Q2 FY27, ended Sep 30, 2026, announced Oct 23, 2026.

## Run it

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest tests/ -q
.venv/bin/streamlit run app.py
```

CLI: `.venv/bin/python -m src.cli fixtures` runs the three demo fixtures; `.venv/bin/python -m src.cli run --question "..." [--tip "..."]` runs one question.

## Price data

The price snapshot is bundled at build time from official NSE historical data. The snapshot in this repo is built from six direct NSE India downloads of INFY (EQ series), 1 Dec 2021 to 9 Dec 2026, 1,247 trading days, merged by `src/merge_nse_history.py` (the six source CSVs live in `data/raw/nse/`). It is badged CACHED with its generation time. Older than one trading day it shows STALE; older than five trading days it is excluded and the Company Lock fires.

One honest limit: NSE carries no adjustment factor, so Adj Close is set equal to Close. The 252-day return is a price return, not a total return; Infosys dividends (about 1.5% a year) are excluded from it, and the Earnings Support Gap is computed on that basis.

To rebuild the snapshot from a fresh download, drop the CSV as `data/raw/infy_history.csv` and run:

```bash
.venv/bin/python src/build_price_snapshot.py csv data/raw/infy_history.csv
```

## Gemini (optional)

The desk works with no API key: it uses a deterministic fallback brief, badged as such. To enable Gemini drafts, set `GEMINI_API_KEY` (Streamlit secrets at deploy time). Model: gemini-2.5-flash. Two tasks only: T1 ClaimExtract (tips only) and T2 BriefDraft (from the locked Evidence Packet). Gemini text is prose only and can never write a numeric score. Quarantined tip text never reaches Gemini.

## Limits, stated plainly

- The store is preloaded and immutable. There is no live filing discovery and no live price feed.
- One company only: Infosys.
- This is an educational research desk, not investment advice.

## Files

- `app.py` - Streamlit research terminal.
- `src/engine.py` - all formulas, planner, locks, validation.
- `src/build_ledger.py` - builds `data/evidence_store.json` from the verified filing figures, with cross-checks.
- `src/build_price_snapshot.py` - builds `data/price_snapshot.json` from a Yahoo-format history CSV (`data/raw/infy_history.csv`) or a synthetic placeholder. `src/merge_nse_history.py` builds that CSV from the six NSE yearly downloads in `data/raw/nse/`.
- `src/gemini_client.py` - optional Gemini T1/T2.
- `src/cli.py` - command line runner and fixtures.
- `data/evidence_store.json` - the immutable evidence store.
- `data/price_snapshot.json` - the bundled price snapshot.
- `tests/test_engine.py` - 13 tests: ledger figures, formulas, fixtures, hostile tips, injection strings.
