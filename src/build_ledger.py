"""Build the SIFT evidence store from verified Infosys consolidated Ind AS filings.

Every figure below was read from the official Infosys quarterly results PDFs
(Standalone and consolidated results and Regulation 33 auditors reports) on
2026-12-10. Basis is consolidated Ind AS, INR crore, unless stated. Standalone
tables were rejected at read time. No USD or IFRS figure is used for canonical
math. Cross-checks (quarter sums vs reported half-year and full-year totals)
run at the end and must pass before the store is written.
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "data", "evidence_store.json")

Q2FY27_URL = "https://www.infosys.com/investors/reports-filings/quarterly-results/2026-2027/q2/documents/q2-and-h1-fy27-financial-results-auditorsreports.pdf"
Q4FY26_URL = "https://www.infosys.com/investors/reports-filings/quarterly-results/2025-2026/q4/documents/q4-and-12m-fy26-financial-results-auditorsreports.pdf"
Q2FY26_URL = "https://www.infosys.com/investors/reports-filings/quarterly-results/2025-2026/q2/documents/q2-and-h1-fy26-financial-results-auditorsreports.pdf"
Q4FY25_URL = "https://www.infosys.com/investors/reports-filings/quarterly-results/2024-2025/q4/documents/q4-and-12m-fy25-financial-results-auditorsreports.pdf"
Q2FY25_URL = "https://www.infosys.com/investors/reports-filings/quarterly-results/2024-2025/q2/documents/q2-and-h1-fy25-financial-results-auditorsreports.pdf"
Q4FY24_URL = "https://www.infosys.com/investors/reports-filings/quarterly-results/2023-2024/q4/documents/q4-and-12m-fy24-financial-results-auditorsreports.pdf"
Q2FY24_URL = "https://www.infosys.com/investors/reports-filings/quarterly-results/2023-2024/q2/documents/q2-and-h1-fy24-financial-results-auditorsreports.pdf"
Q4FY23_URL = "https://www.infosys.com/investors/reports-filings/quarterly-results/2022-2023/q4/documents/q4-and-12m-fy23-financial-results-auditorsreports.pdf"
Q2FY23_URL = "https://www.infosys.com/investors/reports-filings/quarterly-results/2022-2023/q2/documents/q2-and-h1-fy23-financial-results-auditorsreports.pdf"
Q4FY22_URL = "https://www.infosys.com/investors/reports-filings/quarterly-results/2021-2022/q4/documents/q4-and-12m-fy22-financial-results-auditorsreports.pdf"
Q2FY22_URL = "https://www.infosys.com/investors/reports-filings/quarterly-results/2021-2022/q2/documents/q2-and-h1-fy22-financial-results-auditorsreports.pdf"

# Quarterly consolidated figures. Keys: quarter label, period end, revenue, PAT
# attributable to owners, diluted EPS. All INR crore except EPS (Rs per share).
QUARTERS = [
    # (label, period_end, revenue, pat_owners, diluted_eps, source_url)
    ("Q4 FY21", "2021-03-31", 26311, 5076, 11.94, Q4FY22_URL),
    ("Q1 FY22", "2021-06-30", 27896, 5195, 12.21, Q2FY22_URL),
    ("Q2 FY22", "2021-09-30", 29602, 5421, 12.85, Q2FY22_URL),
    ("Q3 FY22", "2021-12-31", 31867, 5809, 13.83, Q4FY22_URL),
    ("Q4 FY22", "2022-03-31", 32276, 5686, 13.54, Q4FY22_URL),
    ("Q1 FY23", "2022-06-30", 34470, 5360, 12.76, Q2FY23_URL),
    ("Q2 FY23", "2022-09-30", 36538, 6021, 14.34, Q2FY23_URL),
    ("Q3 FY23", "2022-12-31", 38318, 6586, 15.70, Q4FY23_URL),
    ("Q4 FY23", "2023-03-31", 37441, 6128, 14.77, Q4FY23_URL),
    ("Q1 FY24", "2023-06-30", 37933, 5945, 14.35, Q2FY24_URL),
    ("Q2 FY24", "2023-09-30", 38994, 6212, 14.99, Q2FY24_URL),
    ("Q3 FY24", "2023-12-31", 38821, 6106, 14.74, Q4FY24_URL),
    ("Q4 FY24", "2024-03-31", 37923, 7969, 19.22, Q4FY24_URL),
    ("Q1 FY25", "2024-06-30", 39315, 6368, 15.35, Q2FY25_URL),
    ("Q2 FY25", "2024-09-30", 40986, 6506, 15.68, Q2FY25_URL),
    ("Q3 FY25", "2024-12-31", 41764, 6806, 16.39, Q4FY25_URL),
    ("Q4 FY25", "2025-03-31", 40925, 7033, 16.94, Q4FY25_URL),
    ("Q1 FY26", "2025-06-30", 42279, 6921, 16.68, Q2FY26_URL),
    ("Q2 FY26", "2025-09-30", 44490, 7364, 17.74, Q2FY26_URL),
    ("Q3 FY26", "2025-12-31", 45479, 6654, 16.14, Q4FY26_URL),
    ("Q4 FY26", "2026-03-31", 46402, 8501, 20.98, Q4FY26_URL),
    ("Q1 FY27", "2026-06-30", 48211, 7769, 19.17, Q2FY27_URL),
    ("Q2 FY27", "2026-09-30", 49244, 7823, 19.30, Q2FY27_URL),
]

# Reported half-year and full-year totals, used only as cross-checks.
REPORTED = {
    "H1 FY26 revenue": 86769, "H1 FY26 pat_owners": 14285, "H1 FY26 diluted_eps": 34.41,
    "H1 FY27 revenue": 97454, "H1 FY27 pat_owners": 15592, "H1 FY27 diluted_eps": 38.46,
    "FY26 revenue": 178650, "FY26 pat_owners": 29440, "FY26 diluted_eps": 71.46,
    "FY25 revenue": 162990, "FY25 pat_owners": 26713, "FY25 diluted_eps": 64.34,
    "FY24 revenue": 153670, "FY24 pat_owners": 26233, "FY24 diluted_eps": 63.29,
    "FY23 revenue": 146767, "FY23 pat_owners": 24095, "FY23 diluted_eps": 57.54,
    "FY22 revenue": 121641, "FY22 pat_owners": 22110, "FY22 diluted_eps": 52.41,
    "FY21 revenue": 100472, "FY21 pat_owners": 19351, "FY21 diluted_eps": 45.52,
}


def build():
    by_label = {q[0]: q for q in QUARTERS}
    entries = []
    for label, end, rev, pat, eps, url in QUARTERS:
        entries.append({
            "id": "E-" + label.replace(" ", ""),
            "company": "Infosys",
            "ticker": "INFY.NS",
            "basis": "consolidated",
            "standard": "Ind AS",
            "unit": "INR crore",
            "period": label,
            "period_end": end,
            "revenue_from_operations": rev,
            "profit_attributable_to_owners": pat,
            "diluted_eps_inr": eps,
            "document": "Statement of Consolidated Audited Results (Ind AS)",
            "source_url": url,
            "retrieved_on": "2026-12-10",
        })

    # Cross-checks: quarter sums against reported half-year and full-year totals.
    # Revenue and PAT may differ by up to 1 crore: the filing rounds each quarter
    # to the nearest crore, so four rounded quarters can sum 1 crore off the
    # rounded annual total. EPS sums may differ by up to 0.10 because quarterly
    # EPS uses each quarter's own weighted share count.
    def qsum(labels, field_idx):
        return sum(by_label[l][field_idx] for l in labels)

    checks = [
        ("H1 FY26 revenue", qsum(["Q1 FY26", "Q2 FY26"], 2), REPORTED["H1 FY26 revenue"], 1),
        ("H1 FY26 pat", qsum(["Q1 FY26", "Q2 FY26"], 3), REPORTED["H1 FY26 pat_owners"], 1),
        ("H1 FY27 pat", qsum(["Q1 FY27", "Q2 FY27"], 3), REPORTED["H1 FY27 pat_owners"], 1),
        ("FY26 revenue", qsum(["Q1 FY26", "Q2 FY26", "Q3 FY26", "Q4 FY26"], 2), REPORTED["FY26 revenue"], 1),
        ("FY26 pat", qsum(["Q1 FY26", "Q2 FY26", "Q3 FY26", "Q4 FY26"], 3), REPORTED["FY26 pat_owners"], 1),
        ("FY25 revenue", qsum(["Q1 FY25", "Q2 FY25", "Q3 FY25", "Q4 FY25"], 2), REPORTED["FY25 revenue"], 1),
        ("FY25 pat", qsum(["Q1 FY25", "Q2 FY25", "Q3 FY25", "Q4 FY25"], 3), REPORTED["FY25 pat_owners"], 1),
        ("FY24 revenue", qsum(["Q1 FY24", "Q2 FY24", "Q3 FY24", "Q4 FY24"], 2), REPORTED["FY24 revenue"], 1),
        ("FY24 pat", qsum(["Q1 FY24", "Q2 FY24", "Q3 FY24", "Q4 FY24"], 3), REPORTED["FY24 pat_owners"], 1),
        ("FY23 revenue", qsum(["Q1 FY23", "Q2 FY23", "Q3 FY23", "Q4 FY23"], 2), REPORTED["FY23 revenue"], 1),
        ("FY23 pat", qsum(["Q1 FY23", "Q2 FY23", "Q3 FY23", "Q4 FY23"], 3), REPORTED["FY23 pat_owners"], 1),
        ("FY22 revenue", qsum(["Q1 FY22", "Q2 FY22", "Q3 FY22", "Q4 FY22"], 2), REPORTED["FY22 revenue"], 1),
        ("FY22 pat", qsum(["Q1 FY22", "Q2 FY22", "Q3 FY22", "Q4 FY22"], 3), REPORTED["FY22 pat_owners"], 1),
        ("FY26 eps", qsum(["Q1 FY26", "Q2 FY26", "Q3 FY26", "Q4 FY26"], 4), REPORTED["FY26 diluted_eps"], 0.10),
        ("FY25 eps", qsum(["Q1 FY25", "Q2 FY25", "Q3 FY25", "Q4 FY25"], 4), REPORTED["FY25 diluted_eps"], 0.10),
        ("FY24 eps", qsum(["Q1 FY24", "Q2 FY24", "Q3 FY24", "Q4 FY24"], 4), REPORTED["FY24 diluted_eps"], 0.10),
        ("FY23 eps", qsum(["Q1 FY23", "Q2 FY23", "Q3 FY23", "Q4 FY23"], 4), REPORTED["FY23 diluted_eps"], 0.10),
        ("FY22 eps", qsum(["Q1 FY22", "Q2 FY22", "Q3 FY22", "Q4 FY22"], 4), REPORTED["FY22 diluted_eps"], 0.10),
    ]
    for name, got, want, tol in checks:
        assert abs(got - want) <= tol, f"CROSS-CHECK FAIL {name}: got {got}, want {want}"

    store = {
        "ledger_version": "2026-12-10-v1",
        "evidence_store_version": "2026-12-10-v1",
        "company": "Infosys",
        "ticker": "INFY.NS",
        "exchange": "NSE",
        "currency": "INR",
        "unit": "INR crore",
        "basis": "consolidated",
        "standard": "Ind AS",
        "fiscal_year_end": "March 31",
        "latest_quarter": "Q2 FY27",
        "latest_quarter_end": "2026-09-30",
        "latest_quarter_announced": "2026-10-23",
        "generated_on": "2026-12-10",
        "generated_by": "build_ledger.py from official Infosys quarterly results PDFs",
        "entries": entries,
        "balance_sheet": {
            "as_at": "2026-09-30",
            "document": "Audited Consolidated Balance Sheet (Ind AS)",
            "source_url": Q2FY27_URL,
            "total_equity_inr_cr": 99543,
            "total_equity_attributable_inr_cr": 99077,
            "non_controlling_interests_inr_cr": 466,
            "lease_liabilities_non_current_inr_cr": 4942,
            "lease_liabilities_current_inr_cr": 3583,
            "lease_liabilities_total_inr_cr": 8525,
            "total_borrowings_inr_cr": 0,
            "total_borrowings_note": "No borrowings line appears in the audited consolidated balance sheet; the only financial-liability debt is lease liabilities.",
            "total_assets_inr_cr": 163480,
            "previous_total_equity_inr_cr": 93297,
            "previous_as_at": "2026-03-31",
        },
        "cash_flow": {
            "document": "Audited Consolidated Statement of Cash Flows (Ind AS)",
            "source_url_q2fy27": Q2FY27_URL,
            "source_url_q4fy26": Q4FY26_URL,
            "h1_fy27_cfo_inr_cr": 18958,
            "h1_fy26_cfo_inr_cr": 17511,
            "fy26_cfo_inr_cr": 33986,
            "fy25_cfo_inr_cr": 35694,
        },
        "one_off_items": [
            {
                "id": "E-ONEOFF-LABOUR-CODES",
                "label": "Exceptional item: Impact of Labour Codes",
                "period": "Q3 FY26",
                "period_end": "2025-12-31",
                "amount_inr_cr": 1289,
                "tax_benefit_inr_cr": 318,
                "after_tax_impact_inr_cr": 971,
                "note": "Labour Codes notified Nov 21, 2025. Presented as Exceptional Item in the consolidated statement for the quarter ended Dec 31, 2025 and the year ended Mar 31, 2026. Q4 FY26 exceptional item is nil, so the full 1,289 sits in Q3 FY26.",
                "document": "Statement of Consolidated Audited Results (Ind AS), note 1(e)",
                "source_url": Q4FY26_URL,
            },
            {
                "id": "E-OBSERVE-IMPAIRMENT-Q4FY26",
                "label": "Impairment of customer-related intangibles",
                "period": "Q4 FY26",
                "amount_inr_cr": 241,
                "note": "Inside operating expenses, not an exceptional-items line. Recorded as an observation only; it does not trigger the one-off rule.",
                "source_url": Q4FY26_URL,
            },
            {
                "id": "E-OBSERVE-IMPAIRMENT-Q4FY25",
                "label": "Impairment of customer-related intangibles",
                "period": "Q4 FY25",
                "amount_inr_cr": 188,
                "note": "Inside operating expenses, not an exceptional-items line. Recorded as an observation only; it does not trigger the one-off rule.",
                "source_url": Q4FY25_URL,
            },
            {
                "id": "E-OBSERVE-TAX-REFUND-Q4FY26",
                "label": "Interest on income tax refund plus tax provision reversal",
                "period": "Q4 FY26",
                "amount_inr_cr": 1250,
                "note": "Interest income 381 plus tax provision reversal 869. In other income and tax, not an exceptional-items line. Recorded as an observation only.",
                "source_url": Q4FY26_URL,
            },
        ],
        "dividends": [
            {"label": "Interim dividend FY27", "per_share_inr": 26.0, "record_date": "2026-11-03", "paid_date": "2026-11-11", "source_url": Q2FY27_URL},
            {"label": "Final dividend FY26", "per_share_inr": 25.0, "record_date": "2026-06-10", "paid_date": "2026-06-25", "source_url": Q4FY26_URL},
            {"label": "Interim dividend FY26", "per_share_inr": 23.0, "record_date": "2025-10-27", "paid_date": "2025-11-07", "source_url": Q2FY26_URL},
        ],
        "guidance": {
            "label": "FY27 guidance, announced Oct 23, 2026",
            "revenue_growth_cc": "1%-2%",
            "operating_margin": "20%-22%",
            "source_url": Q2FY27_URL,
        },
        "rounding_notes": [
            "H1 FY27 revenue by quarter sum is 97,455 vs the filing H1 total of 97,454: a 1 crore rounding difference inside the filing itself. TTM revenue uses the quarter sum (189,336).",
            "Quarterly diluted EPS sums exceed reported annual EPS by 0.01 to 0.08 because each quarter uses its own weighted share count. TTM EPS uses the quarter sum (75.59).",
            "FY24 revenue by quarter sum is 153,671 vs the filing FY24 total of 153,670: the same 1 crore rounding effect. TTM figures use quarter sums.",
        ],
        "rejected_sources": [
            "Form 20-F and Form 6-K (IFRS, USD millions): secondary only, never used for canonical math.",
            "Standalone results tables in the same PDFs: rejected at read time; every entry here is consolidated.",
            "IFRS INR press release figures: not used for canonical math.",
        ],
    }
    with open(OUT, "w") as f:
        json.dump(store, f, indent=2)
    print(f"Wrote {OUT} with {len(entries)} quarterly entries; all cross-checks passed.")


if __name__ == "__main__":
    build()
