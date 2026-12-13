import re
from datetime import datetime
from difflib import SequenceMatcher
from lexicon import NEGATION_RE, FAMILY_HISTORY_RE, UNCERTAINTY_RE, NO_ALLERGY_RE


def verify_quote_in_chunk(quote: str, chunk_text: str) -> dict:
    """
    Verifies that `quote` exists in `chunk_text`.
    Returns:
      {
        "verified": bool,
        "matched_quote": str,     # Always the exact verbatim substring from chunk_text
        "rel_start": int | None,
        "rel_end": int | None,
        "match_type": "exact" | "normalized_whitespace" | "ocr_fuzzy" | "unverified"
      }
    """
    if not quote or not chunk_text:
        return {"verified": False, "matched_quote": "", "rel_start": None, "rel_end": None, "match_type": "unverified"}

    cleaned_quote = quote.strip().strip('"').strip("'")
    if len(cleaned_quote) < 2:
        return {"verified": False, "matched_quote": "", "rel_start": None, "rel_end": None, "match_type": "unverified"}

    # 1. Exact substring match
    idx = chunk_text.find(cleaned_quote)
    if idx != -1:
        return {
            "verified": True,
            "matched_quote": chunk_text[idx : idx + len(cleaned_quote)],
            "rel_start": idx,
            "rel_end": idx + len(cleaned_quote),
            "match_type": "exact",
        }

    # 2. Case-insensitive exact match (preserves exact original substring)
    m_ci = re.search(re.escape(cleaned_quote), chunk_text, flags=re.IGNORECASE)
    if m_ci:
        return {
            "verified": True,
            "matched_quote": chunk_text[m_ci.start() : m_ci.end()],
            "rel_start": m_ci.start(),
            "rel_end": m_ci.end(),
            "match_type": "exact",
        }

    # 3. Whitespace/newline-normalized match (EasyOCR breaks lines mid-phrase)
    tokens = cleaned_quote.split()
    if tokens:
        ws_pattern = r"\s+".join(re.escape(tok) for tok in tokens)
        m_ws = re.search(ws_pattern, chunk_text, flags=re.IGNORECASE)
        if m_ws:
            return {
                "verified": True,
                "matched_quote": chunk_text[m_ws.start() : m_ws.end()],
                "rel_start": m_ws.start(),
                "rel_end": m_ws.end(),
                "match_type": "normalized_whitespace",
            }

    # 4. Conservative sliding-window fuzzy match for minor OCR glyph noise (0/O, 1/l, mg/rng)
    q_len = len(cleaned_quote)
    if q_len >= 10 and len(chunk_text) >= q_len - 2:
        best_ratio = 0.0
        best_span = None
        min_w = max(8, q_len - 3)
        max_w = min(len(chunk_text), q_len + 3)
        q_low = cleaned_quote.lower()

        for w in range(min_w, max_w + 1):
            for i in range(0, len(chunk_text) - w + 1):
                cand = chunk_text[i : i + w]
                ratio = SequenceMatcher(None, q_low, cand.lower()).ratio()
                if ratio > best_ratio:
                    best_ratio = ratio
                    best_span = (i, i + w)

        if best_ratio >= 0.92 and best_span is not None:
            s, e = best_span
            return {
                "verified": True,
                "matched_quote": chunk_text[s:e],  # Return actual verbatim text from chunk
                "rel_start": s,
                "rel_end": e,
                "match_type": "ocr_fuzzy",
            }

    return {"verified": False, "matched_quote": "", "rel_start": None, "rel_end": None, "match_type": "unverified"}


def parse_clinical_date(raw: str | None) -> str:
    """
    Deterministically parses date strings into ISO YYYY-MM-DD (Indian DD/MM/YYYY priority).
    Returns 'not documented' if missing or unparseable. Never guesses.
    """
    if not raw or str(raw).strip().lower() in {"", "none", "null", "unknown", "not documented", "n/a"}:
        return "not documented"

    s = str(raw).strip()
    # Already ISO YYYY-MM-DD
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return s

    formats = [
        "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y",
        "%d/%m/%y", "%d-%m-%y",
        "%Y/%m/%d",
        "%d %b %Y", "%d %B %Y", "%d %b, %Y", "%d %B, %Y",
        "%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%B %d %Y",
    ]
    cleaned = re.sub(r"\s+", " ", s)
    for fmt in formats:
        try:
            dt = datetime.strptime(cleaned, fmt)
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue

    # Month + Year only (e.g. "Jan 2025")
    for fmt in ("%b %Y", "%B %Y", "%m/%Y", "%Y-%m"):
        try:
            dt = datetime.strptime(cleaned, fmt)
            return dt.strftime("%Y-%m")
        except ValueError:
            continue

    return "not documented"


def classify_clinical_assertion(matched_quote: str, chunk_text: str, rel_start: int | None, rel_end: int | None) -> str:
    """
    Deterministically inspects local context around the verified quote to flag:
      - 'family_history'
      - 'negated'
      - 'uncertain'
      - 'affirmed'
    """
    if rel_start is not None and rel_end is not None:
        left_ctx = chunk_text[max(0, rel_start - 45) : rel_start]
        local_span = chunk_text[max(0, rel_start - 35) : min(len(chunk_text), rel_end + 25)]
    else:
        left_ctx = ""
        local_span = matched_quote

    if FAMILY_HISTORY_RE.search(left_ctx) or FAMILY_HISTORY_RE.search(matched_quote):
        return "family_history"

    # Keep explicit NKDA as affirmed allergy record; negate other negated mentions
    if not NO_ALLERGY_RE.search(matched_quote):
        if NEGATION_RE.search(left_ctx) or NEGATION_RE.search(matched_quote):
            return "negated"

    if UNCERTAINTY_RE.search(local_span):
        return "uncertain"

    return "affirmed"