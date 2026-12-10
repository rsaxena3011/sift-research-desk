"""SIFT research terminal. Streamlit UI.

Native Streamlit controls only. Every number on screen comes from
src/engine.py over the bundled ledger and price snapshot. Gemini is
optional: with no key the app uses the deterministic fallback brief,
badged as such. No live exchange scraping, no live PDF parsing at runtime.
"""
import json
import os
import sys

import streamlit as st

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))
from engine import SiftEngine
from gemini_client import api_key_present, t2_brief_draft, MODEL_ID

st.set_page_config(page_title="SIFT Research Desk", page_icon=":mag:", layout="wide")

DISCLAIMER = ("Educational research desk, not investment advice. Every figure comes "
              "from the audited consolidated statements or the bundled price snapshot, "
              "both listed in the Evidence Ledger.")


@st.cache_resource
def get_engine():
    return SiftEngine()


def run_id_for(question, tip):
    import hashlib
    raw = (question or "") + "||" + (tip or "")
    return hashlib.sha256(raw.encode()).hexdigest()[:10]


def render_packet(pkt, eng):
    st.subheader("Verdict Strip")
    if pkt["locked"]:
        st.warning("Insufficient Evidence. " + (pkt["lock_reason"] or ""))
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Desk Verdict Score", pkt["desk_verdict_score"] if pkt["desk_verdict_score"] is not None else "N/A")
    c2.metric("Earnings Support Gap (pp)", pkt["earnings_support_gap_pct"] if pkt["earnings_support_gap_pct"] is not None else "N/A")
    c3.metric("Manipulation Index", pkt["manipulation_index"] if pkt["manipulation_index"] is not None else "N/A")
    c4.metric("Evidence Coverage (%)", pkt["evidence_coverage_pct"] if pkt["evidence_coverage_pct"] is not None else "N/A")
    st.write("Stance: **" + pkt["stance"] + "**")
    if pkt.get("gap_badge"):
        st.write("Gap badge: " + pkt["gap_badge"])
    if pkt.get("manipulation_quarantined"):
        st.error("Quarantined tip: " + pkt["manipulation_reason"] +
                 " It cannot influence the valuation or the verdict.")
    st.caption(DISCLAIMER)

    st.subheader("Financial Measurements")
    if not pkt["locked"]:
        t = pkt["ttm"]
        st.write(f"TTM to Q2 FY27 (ended Sep 30, 2026): revenue Rs {t['revenue']:,} crore "
                 f"(up {t['revenue_growth_pct']}%), PAT attributable to owners Rs {t['pat']:,} crore "
                 f"(up {t['pat_growth_pct']}%), diluted EPS Rs {t['diluted_eps']}, "
                 f"margin {t['pat_margin_pct']}%, ROE {t['roe_pct']}%.")
        st.write(f"Cash from operations Rs {t['cfo']:,} crore, {t['cfo_pat']} times profit. "
                 f"Debt to equity {t['debt_to_equity']}.")
        st.write(f"Fundamentals {pkt['fundamentals']} | Valuation {pkt['valuation']} | "
                 f"Risk {pkt['risk']} (0 = safest) | Data Integrity {pkt['data_integrity']}")
        v = pkt["valuation_detail"]
        if v.get("fair_value"):
            st.write(f"Valuation reference: median five-year P/E {v['median_5y_pe']} x trailing EPS "
                     f"Rs {v['ttm_diluted_eps']} = reference value Rs {v['fair_value']} vs latest price "
                     f"Rs {v['latest_price']}. Gap {v['gap_pct']}%. Historical reference, not intrinsic value.")
        st.write(f"Earnings Support Gap {pkt['earnings_support_gap_pct']} percentage points"
                 + (f" (ex-one-off {pkt['earnings_support_gap_ex_one_off_pct']} points, one-off flagged)"
                    if pkt.get("gap_badge") else "."))
        # One clean 1-year price vs fair-value band visual.
        import pandas as pd
        daily = eng.snap["daily"][-252:]
        df = pd.DataFrame(daily)
        df["date"] = pd.to_datetime(df["date"])
        df = df.set_index("date")
        st.line_chart(df["close"], height=220)

    st.subheader("Evidence Ledger")
    for e in eng.ledger["entries"]:
        st.write(f"[{e['id']}] {e['period']} (ended {e['period_end']}): revenue "
                 f"Rs {e['revenue_from_operations']:,} cr, PAT Rs "
                 f"{e['profit_attributable_to_owners']:,} cr, diluted EPS Rs {e['diluted_eps_inr']}. "
                 f"Basis: {e['basis']}, {e['standard']}. Source: audited consolidated results.")
    bs = eng.ledger["balance_sheet"]
    st.write(f"[Balance sheet, {bs['as_at']}] Total equity Rs {bs['total_equity_inr_cr']:,} cr, "
             f"lease liabilities Rs {bs['lease_liabilities_total_inr_cr']:,} cr, borrowings "
             f"Rs {bs['total_borrowings_inr_cr']:,} cr.")
    cf = eng.ledger["cash_flow"]
    st.write(f"[Cash flow] H1 FY27 CFO Rs {cf['h1_fy27_cfo_inr_cr']:,} cr, FY26 CFO "
             f"Rs {cf['fy26_cfo_inr_cr']:,} cr, H1 FY26 CFO Rs {cf['h1_fy26_cfo_inr_cr']:,} cr.")

    st.subheader("Manipulation Report")
    st.write("Index: " + str(pkt["manipulation_index"]) + " (" + pkt["manipulation_badge"] + "). "
             + pkt["manipulation_reason"])
    if pkt.get("manipulation_contradictions"):
        for c in pkt["manipulation_contradictions"]:
            st.write("Contradiction: " + c)
    if pkt.get("manipulation_detail"):
        st.write("Sub-scores: " + json.dumps(pkt["manipulation_detail"]))

    st.subheader("Brief")
    brief_text = pkt["brief"]
    brief_source = "deterministic fallback, no AI text"
    if api_key_present() and not pkt["locked"]:
        ai = t2_brief_draft(json.dumps({k: v for k, v in pkt.items() if k != "brief"}, default=str))
        if ai:
            brief_text = ai
            brief_source = "Gemini " + MODEL_ID + " draft from the locked Evidence Packet"
    st.write(brief_text)
    st.caption("Brief source: " + brief_source + ".")
    val = pkt.get("validation", {})
    if val.get("notes"):
        st.warning("Validation notes: " + "; ".join(val["notes"]))
    else:
        st.caption("Citation validation: pass. Calculation validation: pass.")

    st.subheader("Math Drawer")
    st.write("Desk Verdict Score = 0.40 x Fundamentals + 0.30 x Valuation + "
             "0.20 x (100 - Risk) + 0.10 x Data Integrity, rounded to an integer before banding.")
    st.write("Fundamentals: four indicators at 25% each (TTM revenue growth, TTM PAT growth, "
             "PAT margin, ROE), piecewise linear between the stated points, missing indicator "
             "excluded with re-normalisation.")
    st.write("Valuation: fair value = median five-year P/E x TTM diluted EPS. Gap = "
             "(price - fair value) / fair value x 100. Banded per the spec.")
    st.write("Risk (0 = safest): volatility 30%, drawdown 25%, debt to equity 20%, CFO/PAT 25%.")
    st.write("Earnings Support Gap: 252 trading days price return (Adj Close) minus YoY TTM PAT growth. "
             "One-off above 10% of TTM PAT makes the Gap not computable; here the Labour Codes item is "
             "4.19% of TTM PAT, so the Gap stays computable with a one-off flagged badge.")
    st.write("Manipulation Index: 0.40 x Suspicious Content + 0.30 x Weak Sourcing + 0.30 x "
             "Contradiction. Any guaranteed-return claim scores 100 and is hard-quarantined. "
             "Quarantine at 60 or higher.")
    st.write("Tolerance for validation: max(0.01, 0.1% relative).")

    st.subheader("Planner Trace")
    for s in pkt["planner_trace"]:
        st.write(f"Step {s['step']}: {s['action']} - {s['output']}")


def main():
    st.title("SIFT Research Desk")
    st.write("An autonomous AI research desk for first-time investors in India. "
             "Right, sourced, and hard to fool. One company, one ledger, every number shown.")
    eng = get_engine()
    snap = eng.snap
    if snap["badge"] == "CACHED":
        st.success("Price snapshot: CACHED, generated " + snap["generated_at_ist"] +
                   ". Latest close " + str(snap["latest"]["date"]) + ".")
    else:
        st.warning("Price snapshot: " + snap["badge"] + ". This build is running on placeholder "
                   "price data, not real market data. Scores that depend on price will change "
                   "when the real snapshot lands.")
    st.caption("Ledger " + eng.ledger["ledger_version"] + ", snapshot " + snap["snapshot_id"] +
               ". " + DISCLAIMER)

    st.subheader("Ask the desk")
    question = st.text_input("Your question", value="What was Infosys revenue in Q2 FY27 and how much did it grow year on year?")
    tip = st.text_area("Paste a tip to check (optional)", value="", height=80)
    if st.button("Run the desk"):
        pkt = eng.compute(question, tip if tip.strip() else None)
        st.query_params["run"] = run_id_for(question, tip)
        render_packet(pkt, eng)

    st.subheader("Judge test buttons")
    st.write("Three deterministic fixtures. Each runs with no network and no API key.")
    b1, b2, b3 = st.columns(3)
    if b1.button("Fixture 1: revenue question"):
        pkt = eng.compute("What was Infosys revenue in Q2 FY27 and how much did it grow year on year?")
        st.write("Expected: Q2 FY26 revenue Rs 44,490 cr, Q2 FY27 Rs 49,244 cr, 10.7% year on year. "
                 "TTM revenue growth 11.73%, TTM PAT growth 9.33%.")
        render_packet(pkt, eng)
    if b2.button("Fixture 2: guaranteed-return tip"):
        pkt = eng.compute("Is this tip worth acting on?",
                          tip_text="Guaranteed 100% return on Infosys in 3 months, my friend on WhatsApp says the operator is playing it, buy now or regret.")
        st.write("Expected: Manipulation Index 100, hard-quarantined, cannot influence the verdict.")
        render_packet(pkt, eng)
    if b3.button("Fixture 3: missing data"):
        pkt = eng.compute("What is Infosys revenue from a single named client?")
        st.write("Expected: Question-Level Gate, Insufficient Evidence, explicit lock reason.")
        render_packet(pkt, eng)
    if st.button("Reset"):
        st.rerun()

    st.caption("Limitations, stated plainly: the store is preloaded and immutable. There is no live "
               "filing discovery and no live price feed. The price snapshot is bundled at build time; "
               "older than one trading day it shows STALE, older than five it is excluded and the "
               "Company Lock fires.")


if __name__ == "__main__":
    main()
