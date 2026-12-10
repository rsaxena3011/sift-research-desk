"""Gemini client for SIFT, T1 ClaimExtract and T2 BriefDraft.

Optional by design. If no API key is present (environment GEMINI_API_KEY or
Streamlit secrets), every call returns None and the engine uses the
deterministic fallback brief. Gemini text is prose only: it can never write
a numeric score, and it never sees quarantined tip text.
"""
import json
import os

MODEL_ID = "gemini-2.5-flash"
PROMPT_VERSION = "2026-12-10-v1"


def api_key_present():
    return bool(os.environ.get("GEMINI_API_KEY"))


def _call(prompt):
    """One Gemini call. Returns the response text, or None on any failure
    (no key, network error, quota exhausted, bad response)."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    try:
        import requests
        url = ("https://generativelanguage.googleapis.com/v1beta/models/"
               f"{MODEL_ID}:generateContent?key={key}")
        payload = {"contents": [{"parts": [{"text": prompt}]}],
                   "generationConfig": {"temperature": 0.0}}
        r = requests.post(url, json=payload, timeout=30)
        if r.status_code != 200:
            return None
        data = r.json()
        parts = data["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts)
    except Exception:
        return None


def t1_claim_extract(tip_text):
    """T1: extract factual claims from a tip as strict JSON. Returns a list
    of claim strings, or None if Gemini is unavailable."""
    prompt = (
        "Extract the factual claims from this stock tip as a JSON list of "
        "short strings. Do not add facts. Do not judge the tip.\n\n"
        "<<<TIP>>>\n" + tip_text + "\n<<<END TIP>>>\n\n"
        "Return only the JSON list."
    )
    out = _call(prompt)
    if out is None:
        return None
    try:
        start = out.index("[")
        end = out.rindex("]") + 1
        claims = json.loads(out[start:end])
        return [str(c) for c in claims if str(c).strip()]
    except Exception:
        return None


def t2_brief_draft(packet_json):
    """T2: draft a brief from the locked Evidence Packet as strict JSON with
    [E#] citations. Returns the brief text, or None if Gemini is unavailable."""
    prompt = (
        "Write a short plain-language research brief from this locked Evidence "
        "Packet. Use only the numbers in the packet. Cite each fact as [E#] "
        "using the evidence ids in the packet. Do not add facts, do not change "
        "any number, do not give investment advice. Return strict JSON: "
        '{"brief": "..."}.\n\n<<<PACKET>>>\n' + packet_json + "\n<<<END PACKET>>>"
    )
    out = _call(prompt)
    if out is None:
        return None
    try:
        start = out.index("{")
        end = out.rindex("}") + 1
        return json.loads(out[start:end]).get("brief")
    except Exception:
        return None
