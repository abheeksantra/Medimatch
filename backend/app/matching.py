"""Prescription text lookup against the PostgreSQL catalogue.

Compares OCR text with product, brand and generic names using ``difflib``
character similarity. This is text similarity only; it is not evidence that
the medicine has been identified correctly, and the user must confirm it.
"""

import re
from difflib import SequenceMatcher
from typing import List, Tuple

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .catalogue import _MEDICINE_SELECT, escape_like, medicine_from_row

# --------------------------------------------------------------------------
# Prescription text lookup
# --------------------------------------------------------------------------

_PREFIX_RE = re.compile(
    r"^\s*(?:\d+\s*[\.\)]\s*)?(?:(?:tab|tabs|tablet|cap|caps|capsule|syp|syrup|inj|susp)\b\.?\s*)?",
    re.IGNORECASE,
)
_DOSAGE_LINE_RE = re.compile(r"^\s*(?:\d+\s*[\.\)]\s*)?(?:tab|tabs|tablet|cap|caps|capsule|syp|syrup|inj|susp)\b", re.I)
_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9\-]*")
_STOP_WORDS = {
    "tab", "tabs", "tablet", "cap", "caps", "capsule", "syp", "syrup", "inj", "the", "and", "for",
    "after", "before", "food", "meal", "meals", "daily", "days", "day", "week", "weeks", "morning",
    "night", "bedtime", "once", "twice", "thrice", "times", "with", "x", "od", "bd", "tds", "hs",
    "sos", "qid", "bid", "tid", "breakfast", "lunch", "dinner", "take", "dose",
}
MIN_TEXT_SIMILARITY = 60
MAX_SUGGESTIONS_PER_LINE = 3
MAX_GAP_FROM_BEST = 15


def _normalise(text: str) -> str:
    return " ".join(_TOKEN_RE.findall(text.lower()))


def _similarity(a: str, b: str) -> int:
    return round(SequenceMatcher(None, a, b).ratio() * 100)


def _best_window(tokens: List[str], target: str) -> Tuple[int, str]:
    """Best similarity between ``target`` and any run of 1-4 consecutive tokens."""
    best_score, best_text = 0, ""
    for start in range(len(tokens)):
        for size in range(1, 5):
            window = tokens[start:start + size]
            if len(window) < size:
                break
            text = " ".join(window)
            score = _similarity(text, target)
            if score > best_score:
                best_score, best_text = score, text
    return best_score, best_text


def _lead(text_value: str, words: int = 3) -> str:
    """First few normalised words, e.g. 'amoxicillin 500 mg' from a long generic name."""
    return " ".join(_normalise(text_value).split()[:words])


def match_prescription_text(conn: Connection, ocr_text: str) -> List[dict]:
    lines_out = []
    for raw_line in ocr_text.splitlines()[:60]:
        line = raw_line.strip()
        if sum(ch.isalpha() for ch in line) < 3:
            continue

        tokens = _TOKEN_RE.findall(_PREFIX_RE.sub("", line).lower())[:8]
        keywords = [t for t in tokens if len(t) >= 3 and any(c.isalpha() for c in t) and t not in _STOP_WORDS]
        if not keywords:
            continue

        # Cheap, parameterised pre-filter before the character comparison
        clauses, params = [], {}
        for i, kw in enumerate(keywords[:6]):
            params[f"p{i}"] = f"{escape_like(kw[:3])}%"
            clauses.append(f"p.product_name ILIKE :p{i} OR b.brand_name ILIKE :p{i}")
            if len(kw) >= 5:
                params[f"c{i}"] = f"%{escape_like(kw)}%"
                clauses.append(f"g.generic_name ILIKE :c{i}")
        rows = conn.execute(
            text(f"{_MEDICINE_SELECT} WHERE {' OR '.join(clauses)} LIMIT 300"), params
        ).mappings().all()

        scored = []
        for row in rows:
            brand_score, brand_text = max(
                _best_window(tokens, _normalise(row["product_name"])),
                _best_window(tokens, _lead(row["brand_name"])),
            )
            generic_score, generic_text = _best_window(tokens, _lead(row["generic_name"]))
            if brand_score >= generic_score:
                scored.append((brand_score, "brand name", brand_text, row))
            else:
                scored.append((generic_score, "generic name", generic_text, row))

        scored = [s for s in scored if s[0] >= MIN_TEXT_SIMILARITY]
        scored.sort(key=lambda s: (-s[0], s[3]["brand_name"].lower()))
        if scored:  # hide look-alikes far weaker than the closest name
            scored = [s for s in scored if s[0] >= scored[0][0] - MAX_GAP_FROM_BEST]
        matches = [
            {"medicine": medicine_from_row(row), "text_similarity": score, "compared_with": on, "matched_text": frag}
            for score, on, frag, row in scored[:MAX_SUGGESTIONS_PER_LINE]
        ]

        # Keep lines with suggestions, plus obvious medicine lines with none
        if matches or _DOSAGE_LINE_RE.match(line):
            lines_out.append({"text": line, "matches": matches})
    return lines_out
