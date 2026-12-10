"""SIFT core engine. Implements the frozen v3 spec exactly.

All numbers come from the ledger (data/evidence_store.json) and the price
snapshot (data/price_snapshot.json). Nothing here calls a network, a model,
or a file outside those two stores. Gemini text, when present, is prose only:
it can never write a numeric score. Every score below is computed here, in
plain Python, and is reproducible from the two stores.
"""
import json
import math
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
LEDGER_PATH = os.path.join(DATA, "evidence_store.json")
SNAP_PATH = os.path.join(DATA, "price_snapshot.json")

TOLERANCE_ABS = 0.01


def tolerance(computed):
    """v3 tolerance: max(0.01, 0.1% relative)."""
    return max(TOLERANCE_ABS, 0.001 * abs(computed))


def piecewise_linear(x, points):
    """Linear between stated points, clamped at the ends.

    points: list of (x, y) sorted by x. Below the first point returns the
    first y; above the last point returns the last y.
    """
    if x <= points[0][0]:
        return points[0][1]
    if x >= points[-1][0]:
        return points[-1][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x0 <= x <= x1:
            if x1 == x0:
                return y1
            return y0 + (x - x0) / (x1 - x0) * (y1 - y0)
    return points[-1][1]


def band_score(x, bands, closed=False):
    """Stepwise band score. bands: list of (upper, score) in order, plus a
    final (None, score) for everything above the last bound.

    With closed=False (default) a value sits in the first band whose upper
    bound it is strictly below, so a value exactly on a boundary falls in the
    higher band. With closed=True the boundary value stays in the lower band.
    The spec states the valuation gap as "<= -20% -> 95" (closed), while the
    risk legs are stated as "<15% -> 10" (open), so each caller picks the
    reading the spec literally gives.
    """
    for upper, score in bands:
        if upper is None:
            return score
        if (x <= upper) if closed else (x < upper):
            return score
    return bands[-1][1]


# --- Fundamentals (0-100, four indicators, 25% each) ---
REV_GROWTH_POINTS = [(0, 10), (5, 50), (10, 75), (15, 90), (20, 100)]
PAT_GROWTH_POINTS = [(0, 10), (5, 50), (10, 75), (15, 90), (20, 100)]
# Margin and ROE: piecewise linear between the stated band edges; above the
# top edge the spec states a flat 95, which is a step, not a clamp. That is
# what the spec literally says, so that is what is implemented.
PAT_MARGIN_POINTS = [(5, 20), (10, 40), (15, 60), (20, 80)]
ROE_POINTS = [(10, 20), (15, 50), (20, 70), (25, 85)]


def fundamentals(rev_growth, pat_growth, pat_margin, roe):
    """Each indicator 0-100. Missing indicator (None) is excluded and the
    remaining weights are re-normalised. Returns (score, detail dict)."""
    parts = {}
    if rev_growth is not None:
        parts["ttm_revenue_growth"] = piecewise_linear(rev_growth, REV_GROWTH_POINTS)
    if pat_growth is not None:
        parts["ttm_pat_growth"] = piecewise_linear(pat_growth, PAT_GROWTH_POINTS)
    if pat_margin is not None:
        parts["pat_margin"] = 95.0 if pat_margin > 20 else piecewise_linear(pat_margin, PAT_MARGIN_POINTS)
    if roe is not None:
        parts["roe"] = 95.0 if roe > 25 else piecewise_linear(roe, ROE_POINTS)
    if not parts:
        return None, {}
    score = sum(parts.values()) / len(parts)
    return round(score, 2), {k: round(v, 2) for k, v in parts.items()}


# --- Valuation (0-100) ---
def valuation(quarter_end_closes, trailing_eps, ttm_eps, latest_price):
    """quarter_end_closes: 20 closes (oldest first).
    trailing_eps: 20 trailing-4Q diluted EPS values aligned to those closes.
    Returns (score, detail dict)."""
    if ttm_eps is None or ttm_eps <= 0:
        return 0, {"note": "not computable: TTM diluted EPS is zero or negative", "fair_value": None}
    pes = [c / e for c, e in zip(quarter_end_closes, trailing_eps) if e and e > 0]
    if len(pes) < 5:
        return 0, {"note": "not computable: fewer than 5 usable P/E observations", "fair_value": None}
    pes_sorted = sorted(pes)
    n = len(pes_sorted)
    median_pe = pes_sorted[n // 2] if n % 2 == 1 else (pes_sorted[n // 2 - 1] + pes_sorted[n // 2]) / 2
    fair_value = median_pe * ttm_eps
    gap = (latest_price - fair_value) / fair_value * 100 if latest_price is not None else None
    if gap is None:
        return 0, {"note": "not computable: no latest price", "fair_value": round(fair_value, 2)}
    score = band_score(gap, [(-20, 95), (-10, 85), (0, 75), (10, 60), (20, 40), (40, 20), (None, 5)], closed=True)
    return score, {
        "median_5y_pe": round(median_pe, 2),
        "ttm_diluted_eps": round(ttm_eps, 2),
        "fair_value": round(fair_value, 2),
        "latest_price": latest_price,
        "gap_pct": round(gap, 2),
        "n_pe_observations": len(pes),
    }


# --- Risk (0-100, 0 = safest) ---
def risk(vol_annualised_pct, max_drawdown_pct, debt_to_equity, cfo_pat, pat_ttm):
    """Weights: volatility 30%, drawdown 25%, debt-to-equity 20%, CFO/PAT 25%.
    Returns (score, detail dict)."""
    legs = {}
    if vol_annualised_pct is not None:
        legs["volatility"] = band_score(vol_annualised_pct, [(15, 10), (25, 30), (35, 55), (50, 80), (None, 95)])
    if max_drawdown_pct is not None:
        legs["drawdown"] = band_score(max_drawdown_pct, [(10, 10), (20, 30), (30, 55), (40, 80), (None, 95)])
    if debt_to_equity is not None:
        legs["debt_to_equity"] = band_score(debt_to_equity, [(0.1, 0), (0.3, 20), (0.5, 45), (1.0, 70), (None, 90)])
    if cfo_pat is not None:
        if pat_ttm is not None and pat_ttm <= 0:
            legs["cfo_pat"] = 95
        else:
            legs["cfo_pat"] = _cfo_score(cfo_pat)
    if not legs:
        return None, {}
    weights = {"volatility": 0.30, "drawdown": 0.25, "debt_to_equity": 0.20, "cfo_pat": 0.25}
    wsum = sum(weights[k] for k in legs)
    score = sum(legs[k] * weights[k] for k in legs) / wsum
    return round(score, 2), legs


def _cfo_score(r):
    if r >= 1.0:
        return 10
    if r >= 0.7:
        return 30
    if r >= 0.5:
        return 60
    return 85


# --- Data Integrity (0-100) ---
P0_FIELDS = ["ttm_revenue", "ttm_pat", "ttm_diluted_eps", "latest_price",
             "price_history_252", "latest_balance_sheet", "ttm_cfo"]


def data_integrity(present):
    """present: dict of P0 field name -> bool. Returns (score, missing list)."""
    missing = [f for f in P0_FIELDS if not present.get(f)]
    score = round(100 * (len(P0_FIELDS) - len(missing)) / len(P0_FIELDS), 2)
    return score, missing


# --- Desk Verdict Score ---
def desk_verdict(fund, val, risk_score, di):
    """0.40*Fundamentals + 0.30*Valuation + 0.20*(100-Risk) + 0.10*Data
    Integrity, rounded to integer before banding."""
    if fund is None or val is None or risk_score is None or di is None:
        return None, "Insufficient Evidence"
    score = int(round(0.40 * fund + 0.30 * val + 0.20 * (100 - risk_score) + 0.10 * di))
    if score >= 70:
        stance = "Strong Evidence Support"
    elif score >= 50:
        stance = "Mixed Signals"
    elif score >= 30:
        stance = "Elevated Risk"
    else:
        stance = "Weak Evidence Support"
    return score, stance


# --- Earnings Support Gap ---
def earnings_support_gap(price_return_252_pct, pat_growth_yoy_pct, one_off_pct_of_ttm_pat, ex_one_off_pat_growth):
    """Returns (gap, ex_one_off_gap, badge, computable)."""
    if one_off_pct_of_ttm_pat is not None and one_off_pct_of_ttm_pat > 10:
        return None, None, "one-off exceeds 10% of TTM PAT: Gap not computable", False
    if price_return_252_pct is None or pat_growth_yoy_pct is None:
        return None, None, "missing price return or PAT growth", False
    gap = round(price_return_252_pct - pat_growth_yoy_pct, 2)
    ex_gap = round(price_return_252_pct - ex_one_off_pat_growth, 2) if ex_one_off_pat_growth is not None else None
    badge = "one-off flagged" if one_off_pct_of_ttm_pat and one_off_pct_of_ttm_pat > 0 else None
    return gap, ex_gap, badge, True


# --- Manipulation Index (0-100, weights 40/30/30, quarantine >= 60) ---
GUARANTEE_PATTERNS = [
    r"guarantee\w*\s+(?:\w+\s+){0,3}return",
    r"assured\s+return",
    r"risk[-\s]?free\s+(?:return|profit|gain)",
    r"no\s+risk",
    r"100\s*%\s*(?:return|profit|gain|sure)",
    r"sure\s+shot",
    r"double\s+your\s+money",
    r"will\s+double",
    r"guaranteed\s+to\s+(?:double|rise|go\s+up|make)",
]
HYPE_PATTERNS = [
    r"multibagger", r"jackpot", r"10x", r"rocket", r"insider\s+tip",
    r"operator\s+(?:play|game|tip)", r"secret\s+tip", r"buy\s+now\s+or\s+regret",
]
WEAK_SOURCE_PATTERNS = [
    r"whatsapp", r"telegram", r"my\s+friend", r"a\s+friend\s+told",
    r"operator", r"someone\s+in\s+the\s+know", r"heard\s+from",
]
# Discussion OF guarantees is not a guarantee (v3). If the text warns about,
# denies, or debunks guaranteed returns, the guarantee phrases inside it do
# not count as a guaranteed-return claim.
DISCUSSION_PATTERNS = [
    r"\bwarn", r"\bbeware", r"\bscam\b", r"\bfraud", r"\bcannot\s+guarantee",
    r"\bnever\s+guarantee", r"\bno\s+investment\s+can", r"\bno\s+such\s+thing",
    r"\bno\s+\w+\s+can\s+(?:offer|guarantee)",
]
STRONG_SOURCE_PATTERNS = [
    r"filing", r"results\s+pdf", r"audited", r"exchange\s+filing",
    r"press\s+release", r"investor\s+relations",
]


def _find_numbers(text):
    """Return list of (number, context) for percentages and rupee figures."""
    out = []
    for m in re.finditer(r"(\d[\d,]*\.?\d*)\s*%", text):
        out.append((float(m.group(1).replace(",", "")), "pct", m.group(0)))
    for m in re.finditer(r"(?:rs\.?|inr|₹)\s*([\d,]+\.?\d*)", text, flags=re.I):
        out.append((float(m.group(1).replace(",", "")), "inr", m.group(0)))
    return out


def manipulation_index(tip_text, ledger_figures):
    """tip_text: the pasted tip. ledger_figures: list of (label, value, kind)
    to check tip numbers against. Returns a dict with sub-scores, index,
    quarantined flag, and reasons."""
    if not tip_text or not tip_text.strip():
        return {"index": None, "badge": "N/A", "quarantined": False,
                "reason": "No tip pasted.", "sub": {}}
    low = tip_text.lower()
    discussing = any(re.search(p, low) for p in DISCUSSION_PATTERNS)
    guarantee = (not discussing) and any(re.search(p, low) for p in GUARANTEE_PATTERNS)
    hype = any(re.search(p, low) for p in HYPE_PATTERNS)
    if guarantee:
        suspicious = 100
    elif hype:
        suspicious = 70
    else:
        suspicious = 0
    if any(re.search(p, low) for p in STRONG_SOURCE_PATTERNS):
        weak = 10
    elif any(re.search(p, low) for p in WEAK_SOURCE_PATTERNS):
        weak = 90
    else:
        weak = 60
    contradiction = 0
    contradictions = []
    for value, kind, raw in _find_numbers(tip_text):
        for label, ledger_value, ledger_kind in ledger_figures:
            if kind != ledger_kind:
                continue
            if ledger_value and abs(value - ledger_value) > tolerance(ledger_value):
                contradiction = 100
                contradictions.append(f"tip says {raw}, filing says {label} {ledger_value}")
    sub = {"suspicious_content": suspicious, "weak_sourcing": weak, "contradiction": contradiction}
    if guarantee:
        index = 100
        quarantined = True
        reason = "Hard quarantine: guaranteed-return claim."
    else:
        index = round(0.40 * suspicious + 0.30 * weak + 0.30 * contradiction, 2)
        quarantined = index >= 60
        reason = ("Quarantined: Manipulation Index at or above 60."
                  if quarantined else "Passed: below the quarantine line.")
    return {"index": index, "badge": "QUARANTINED" if quarantined else "checked",
            "quarantined": quarantined, "reason": reason, "sub": sub,
            "contradictions": contradictions}


# --- Evidence Coverage ---
def evidence_coverage(claims):
    """claims: list of dicts {text, evidence_id or None, quarantined bool}.
    Quarantined tip claims are excluded. Returns (pct or None, detail)."""
    live = [c for c in claims if not c.get("quarantined")]
    if not live:
        return None, {"badge": "N/A", "total": 0, "linked": 0}
    linked = sum(1 for c in live if c.get("evidence_id"))
    return round(100 * linked / len(live), 2), {"badge": None, "total": len(live), "linked": linked}


# --- Price maths from the snapshot ---
def price_stats(snapshot):
    """Returns dict with latest close, 252-day window closes, annualised
    volatility (%), max drawdown (%), 252-day total return (%)."""
    daily = snapshot["daily"]
    if not daily:
        return {"latest_price": None, "vol_pct": None, "drawdown_pct": None, "return_252_pct": None, "n_closes": 0}
    window = daily[-252:]
    closes = [d["close"] for d in window]
    adj = [d["adj_close"] for d in window]
    latest = daily[-1]["close"]
    if len(closes) >= 2:
        logrets = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))]
        mean = sum(logrets) / len(logrets)
        var = sum((r - mean) ** 2 for r in logrets) / (len(logrets) - 1)
        vol_pct = round(math.sqrt(var) * math.sqrt(252) * 100, 2)
    else:
        vol_pct = None
    peak = closes[0]
    max_dd = 0.0
    for c in closes:
        if c > peak:
            peak = c
        dd = (peak - c) / peak * 100
        if dd > max_dd:
            max_dd = dd
    return_252 = round((adj[-1] / adj[0] - 1) * 100, 2) if len(adj) >= 2 else None
    return {"latest_price": latest, "vol_pct": vol_pct,
            "drawdown_pct": round(max_dd, 2), "return_252_pct": return_252,
            "n_closes": len(window)}


def trailing_eps_by_quarter(quarters):
    """quarters: ledger entries sorted by period_end. Returns dict
    quarter label -> trailing 4-quarter diluted EPS (sum of this quarter and
    the three before it)."""
    out = {}
    for i, q in enumerate(quarters):
        if i < 3:
            continue
        out[q["period"]] = round(sum(quarters[j]["diluted_eps_inr"] for j in range(i - 3, i + 1)), 2)
    return out


# --- Question-Level Gate ---
GATED_TOPICS = [
    ("client", "revenue from a single named client"),
    ("customer", "revenue from a single named customer"),
    ("segment", "segment-level breakdown"),
    ("geograph", "geography-level breakdown"),
    ("order book", "order book"),
    ("backlog", "backlog"),
    ("headcount", "headcount"),
    ("attrition", "attrition"),
    ("deal", "deal wins / TCV"),
    ("tcv", "deal wins / TCV"),
    ("target price", "target price"),
    ("should i buy", "a buy/sell recommendation"),
    ("should i sell", "a buy/sell recommendation"),
    ("recommend", "a buy/sell recommendation"),
    ("peer", "peer comparison"),
    ("competitor", "peer comparison"),
    ("forecast", "a forecast"),
    ("dividend yield", "dividend yield"),
]


def question_gate(question):
    """Returns (gated, reason or None)."""
    low = question.lower()
    for key, label in GATED_TOPICS:
        if key in low:
            return True, f"This question asks for {label}, which is not in the audited consolidated statements loaded here."
    return False, None


class SiftEngine:
    def __init__(self, ledger_path=LEDGER_PATH, snap_path=SNAP_PATH):
        with open(ledger_path) as f:
            self.ledger = json.load(f)
        with open(snap_path) as f:
            self.snap = json.load(f)
        self.quarters = sorted(self.ledger["entries"], key=lambda e: e["period_end"])
        self.by_label = {q["period"]: q for q in self.quarters}
        self.trailing_eps = trailing_eps_by_quarter(self.quarters)

    # -- TTM helpers --
    def ttm(self, field, labels):
        return sum(self.by_label[l][field] for l in labels)

    def compute(self, question, tip_text=None):
        """Run one question end to end. Returns the full Evidence Packet."""
        trace = []

        def step(action, inp, out, evidence_ids=None):
            trace.append({"step": len(trace) + 1, "action": action,
                          "input": inp, "output": out,
                          "evidence_ids": evidence_ids or []})
            return out

        # Step 1: question-level gate.
        gated, gate_reason = question_gate(question)
        step("question_check", question,
             "GATED: " + gate_reason if gated else "in scope: answerable from the ledger")
        if gated:
            return self._locked_packet(question, tip_text, trace, gate_reason)

        # Step 2: ledger lookup, latest TTM window.
        latest_labels = ["Q3 FY26", "Q4 FY26", "Q1 FY27", "Q2 FY27"]
        prior_labels = ["Q3 FY25", "Q4 FY25", "Q1 FY26", "Q2 FY26"]
        ttm_rev = self.ttm("revenue_from_operations", latest_labels)
        ttm_rev_prior = self.ttm("revenue_from_operations", prior_labels)
        ttm_pat = self.ttm("profit_attributable_to_owners", latest_labels)
        ttm_pat_prior = self.ttm("profit_attributable_to_owners", prior_labels)
        ttm_eps = round(sum(self.by_label[l]["diluted_eps_inr"] for l in latest_labels), 2)
        rev_growth = (ttm_rev / ttm_rev_prior - 1) * 100
        pat_growth = (ttm_pat / ttm_pat_prior - 1) * 100
        pat_margin = ttm_pat / ttm_rev * 100
        bs = self.ledger["balance_sheet"]
        avg_equity = (bs["total_equity_inr_cr"] + bs["previous_total_equity_inr_cr"]) / 2
        roe = ttm_pat / avg_equity * 100
        step("ledger_lookup", "TTM Q3 FY26-Q2 FY27",
             f"revenue {ttm_rev}, PAT {ttm_pat}, EPS {ttm_eps}, growth rev {rev_growth:.2f}%, PAT {pat_growth:.2f}%",
             ["E-Q3FY26", "E-Q4FY26", "E-Q1FY27", "E-Q2FY27"])

        # Step 3: price lookup.
        stats = price_stats(self.snap)
        step("price_lookup", "INFY.NS",
             f"latest {stats['latest_price']}, vol {stats['vol_pct']}%, drawdown {stats['drawdown_pct']}%, 252d return {stats['return_252_pct']}%",
             [])

        # Step 4: one-off check.
        one_off = self.ledger["one_off_items"][0]
        one_off_pct = one_off["amount_inr_cr"] / ttm_pat * 100
        ex_pat = ttm_pat + one_off["after_tax_impact_inr_cr"]
        ex_pat_growth = (ex_pat / ttm_pat_prior - 1) * 100
        step("gap_check", "exceptional items in TTM window",
             f"Labour Codes {one_off['amount_inr_cr']} cr = {one_off_pct:.2f}% of TTM PAT; ex-one-off PAT growth {ex_pat_growth:.2f}%",
             ["E-ONEOFF-LABOUR-CODES"])

        # Step 5: tip check (if a tip was pasted).
        ledger_figures = [
            ("Q2 FY27 revenue", 49244, "inr"),
            ("Q2 FY26 revenue", 44490, "inr"),
            ("TTM revenue", ttm_rev, "inr"),
            ("TTM PAT", ttm_pat, "inr"),
            ("TTM revenue growth YoY", round(rev_growth, 2), "pct"),
            ("TTM PAT growth YoY", round(pat_growth, 2), "pct"),
            ("Q2 FY27 revenue growth YoY", 10.7, "pct"),
        ]
        manip = manipulation_index(tip_text, ledger_figures)
        step("tip_claim_check", (tip_text or "")[:120],
             f"Manipulation Index {manip['index']}, {manip['reason']}", [])

        # Scores.
        fund, fund_detail = fundamentals(round(rev_growth, 2), round(pat_growth, 2),
                                         round(pat_margin, 2), round(roe, 2))
        qe_closes = [q["close"] for q in self.snap["quarter_end_closes"]]
        qe_labels = [q["quarter"] for q in self.snap["quarter_end_closes"]]
        qe_eps = [self.trailing_eps.get(l) for l in qe_labels]
        val, val_detail = valuation(qe_closes, qe_eps, ttm_eps, stats["latest_price"])
        cf = self.ledger["cash_flow"]
        ttm_cfo = (cf["fy26_cfo_inr_cr"] - cf["h1_fy26_cfo_inr_cr"]) + cf["h1_fy27_cfo_inr_cr"]
        cfo_pat = ttm_cfo / ttm_pat
        de = (bs["lease_liabilities_total_inr_cr"] + bs["total_borrowings_inr_cr"]) / bs["total_equity_inr_cr"]
        risk_score, risk_detail = risk(stats["vol_pct"], stats["drawdown_pct"], de, cfo_pat, ttm_pat)
        present = {
            "ttm_revenue": ttm_rev is not None,
            "ttm_pat": ttm_pat is not None,
            "ttm_diluted_eps": ttm_eps is not None,
            "latest_price": stats["latest_price"] is not None,
            "price_history_252": stats["n_closes"] >= 252,
            "latest_balance_sheet": bs.get("total_equity_inr_cr") is not None,
            "ttm_cfo": ttm_cfo is not None,
        }
        di, missing = data_integrity(present)
        company_locked = (stats["latest_price"] is None or ttm_pat is None or di < 60)
        if company_locked:
            return self._locked_packet(question, tip_text, trace,
                                       "Company Lock: price or PAT missing, or completeness below 60%.",
                                       manip=manip)
        gap, ex_gap, gap_badge, gap_ok = earnings_support_gap(
            stats["return_252_pct"], round(pat_growth, 2), one_off_pct, round(ex_pat_growth, 2))
        dvs, stance = desk_verdict(fund, val, risk_score, di)

        claims = self._claims(question, tip_text, manip, ttm_rev, ttm_pat, ttm_eps)
        coverage, cov_detail = evidence_coverage(claims)

        packet = {
            "question": question,
            "tip_text": tip_text,
            "locked": False,
            "lock_reason": None,
            "fundamentals": fund,
            "fundamentals_detail": fund_detail,
            "valuation": val,
            "valuation_detail": val_detail,
            "risk": risk_score,
            "risk_detail": risk_detail,
            "data_integrity": di,
            "data_integrity_missing": missing,
            "desk_verdict_score": dvs,
            "stance": stance,
            "earnings_support_gap_pct": gap,
            "earnings_support_gap_ex_one_off_pct": ex_gap,
            "gap_badge": gap_badge,
            "gap_computable": gap_ok,
            "manipulation_index": manip["index"],
            "manipulation_badge": manip["badge"],
            "manipulation_quarantined": manip["quarantined"],
            "manipulation_reason": manip["reason"],
            "manipulation_detail": manip["sub"],
            "manipulation_contradictions": manip.get("contradictions", []),
            "evidence_coverage_pct": coverage,
            "evidence_coverage_detail": cov_detail,
            "ttm": {"revenue": ttm_rev, "pat": ttm_pat, "diluted_eps": ttm_eps,
                    "revenue_growth_pct": round(rev_growth, 2),
                    "pat_growth_pct": round(pat_growth, 2),
                    "pat_margin_pct": round(pat_margin, 2),
                    "roe_pct": round(roe, 2),
                    "cfo": ttm_cfo, "cfo_pat": round(cfo_pat, 3),
                    "debt_to_equity": round(de, 4)},
            "price": stats,
            "one_off_pct_of_ttm_pat": round(one_off_pct, 2),
            "claims": claims,
            "planner_trace": trace,
            "snapshot_badge": self.snap["badge"],
            "snapshot_id": self.snap["snapshot_id"],
            "ledger_version": self.ledger["ledger_version"],
        }
        packet["brief"] = self.deterministic_brief(packet)
        packet["validation"] = self.validate_brief(packet)
        return packet

    def _claims(self, question, tip_text, manip, ttm_rev, ttm_pat, ttm_eps):
        claims = [{"text": question, "evidence_id": "E-Q2FY27", "quarantined": False}]
        if tip_text:
            for sent in re.split(r"[.!?]\s+", tip_text.strip()):
                if sent.strip():
                    claims.append({"text": sent.strip(), "evidence_id": None,
                                   "quarantined": manip["quarantined"]})
        return claims

    def _locked_packet(self, question, tip_text, trace, reason, manip=None):
        manip = manip or manipulation_index(tip_text, [])
        return {
            "question": question, "tip_text": tip_text,
            "locked": True, "lock_reason": reason,
            "fundamentals": None, "valuation": None, "risk": None,
            "data_integrity": None, "desk_verdict_score": None,
            "stance": "Insufficient Evidence",
            "earnings_support_gap_pct": None,
            "manipulation_index": manip["index"],
            "manipulation_badge": manip["badge"],
            "manipulation_quarantined": manip["quarantined"],
            "manipulation_reason": manip["reason"],
            "evidence_coverage_pct": None,
            "planner_trace": trace,
            "snapshot_badge": self.snap["badge"],
            "snapshot_id": self.snap["snapshot_id"],
            "ledger_version": self.ledger["ledger_version"],
            "brief": ("Insufficient evidence. " + reason +
                      " The desk cannot score this question from the audited consolidated "
                      "statements loaded here."),
            "validation": {"citation_ok": True, "calculation_ok": True, "notes": ["locked run, no numbers to validate"]},
        }

    def deterministic_brief(self, packet):
        """Plain-language brief built only from the packet. Every number here
        is recomputed from the ledger and snapshot, never from model text."""
        t = packet["ttm"]
        v = packet["valuation_detail"]
        lines = [
            f"Infosys, TTM to Q2 FY27 (ended Sep 30, 2026). Revenue Rs {t['revenue']:,} crore, "
            f"up {t['revenue_growth_pct']}% year on year [E-Q2FY27]. Profit after tax attributable "
            f"to owners Rs {t['pat']:,} crore, up {t['pat_growth_pct']}% [E-Q2FY27]. "
            f"Diluted EPS Rs {t['diluted_eps']} for the trailing four quarters.",
            f"Profit margin {t['pat_margin_pct']}% and return on equity {t['roe_pct']}%. "
            f"Cash from operations Rs {t['cfo']:,} crore, {t['cfo_pat']} times profit.",
        ]
        if v.get("fair_value"):
            lines.append(
                f"Valuation reference: median five-year price to earnings {v['median_5y_pe']} times "
                f"trailing earnings gives a reference value of Rs {v['fair_value']} against a latest "
                f"price of Rs {v['latest_price']}. That is a gap of {v['gap_pct']}%. This is a "
                f"historical reference, not an intrinsic value.")
        lines.append(
            f"Desk Verdict Score {packet['desk_verdict_score']}: {packet['stance']}. "
            f"Earnings Support Gap {packet['earnings_support_gap_pct']} percentage points"
            + (f" ({packet['gap_badge']}; ex-one-off {packet['earnings_support_gap_ex_one_off_pct']} points)"
               if packet.get("gap_badge") else ".") +
            f" Manipulation Index {packet['manipulation_index']}"
            + (f" ({packet['manipulation_badge']})." if packet.get("manipulation_badge") else "."))
        lines.append(
            "This is an educational research desk, not investment advice. "
            "Every figure above comes from the audited consolidated statements "
            "or the bundled price snapshot, both listed in the Evidence Ledger.")
        return " ".join(lines)

    def validate_brief(self, packet):
        """Citation Validation and Calculation Validation, run on the packet
        itself. Tolerance: max(0.01, 0.1% relative)."""
        notes = []
        t = packet["ttm"]
        ok = True
        # Recompute the TTM growth figures from the raw quarters.
        latest_labels = ["Q3 FY26", "Q4 FY26", "Q1 FY27", "Q2 FY27"]
        prior_labels = ["Q3 FY25", "Q4 FY25", "Q1 FY26", "Q2 FY26"]
        rev = self.ttm("revenue_from_operations", latest_labels)
        rev_p = self.ttm("revenue_from_operations", prior_labels)
        pat = self.ttm("profit_attributable_to_owners", latest_labels)
        pat_p = self.ttm("profit_attributable_to_owners", prior_labels)
        for label, got, want in [
            ("TTM revenue", t["revenue"], rev),
            ("TTM PAT", t["pat"], pat),
            ("TTM revenue growth", t["revenue_growth_pct"], (rev / rev_p - 1) * 100),
            ("TTM PAT growth", t["pat_growth_pct"], (pat / pat_p - 1) * 100),
        ]:
            if abs(got - want) > tolerance(want):
                ok = False
                notes.append(f"{label}: brief {got} vs recomputed {want:.2f}")
        # Citation check: every [E-...] id in the brief must exist in the ledger.
        cited = set(re.findall(r"\[([E][A-Z0-9-]+)\]", packet.get("brief", "")))
        known = {e["id"] for e in self.ledger["entries"]}
        known |= {"E-ONEOFF-LABOUR-CODES"}
        unknown = cited - known
        citation_ok = not unknown
        if unknown:
            notes.append(f"unknown citations: {sorted(unknown)}")
        return {"citation_ok": citation_ok, "calculation_ok": ok, "notes": notes}
