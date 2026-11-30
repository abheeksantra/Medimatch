"""Explainable, rule-based matching used by MediMatch.

1. Alternatives - other brands with the same active ingredients, grouped by
   whether strength, dosage form and release type also match.
2. Prescription text lookup - compares OCR text with brand names using
   ``difflib`` character similarity. This is text similarity only; it is not
   evidence that the medicine has been identified correctly.
"""

import re
from difflib import SequenceMatcher
from typing import List, Tuple

from sqlalchemy import or_
from sqlalchemy.orm import Session

from .models import Medicine

# --------------------------------------------------------------------------
# Alternatives
# --------------------------------------------------------------------------

SAME = "same_composition_form"
FORM_DIFF = "different_form_or_release"
STRENGTH_DIFF = "different_strength"

MATCH_LABELS = {
    SAME: "Same ingredients, strength & dosage form",
    FORM_DIFF: "Same ingredients & strength - different form or release type",
    STRENGTH_DIFF: "Same ingredients - different strength",
}
_LEVEL_ORDER = {SAME: 0, FORM_DIFF: 1, STRENGTH_DIFF: 2}

ALTERNATIVES_RULE = (
    "Alternatives share exactly the same set of active ingredients. They are "
    "grouped by whether strength, dosage form and release type also match. "
    "This is an ingredient-based comparison only, not a test of clinical "
    "equivalence."
)


def find_alternatives(db: Session, medicine: Medicine) -> List[Tuple[Medicine, str, List[str]]]:
    candidates = (
        db.query(Medicine)
        .filter(Medicine.ingredient_key == medicine.ingredient_key, Medicine.id != medicine.id)
        .all()
    )
    results = []
    for other in candidates:
        differences = []
        strength_differs = other.composition_key != medicine.composition_key
        form_differs = other.base_form != medicine.base_form
        release_differs = other.release_type.lower() != medicine.release_type.lower()

        if strength_differs:
            differences.append(f"Strength: {other.strength} vs {medicine.strength}")
        if form_differs:
            differences.append(f"Dosage form: {other.dosage_form} vs {medicine.dosage_form}")
        if release_differs:
            differences.append(f"Release type: {other.release_type} vs {medicine.release_type}")

        if strength_differs:
            level = STRENGTH_DIFF
        elif form_differs or release_differs:
            level = FORM_DIFF
        else:
            level = SAME
        results.append((other, level, differences))

    results.sort(key=lambda item: (_LEVEL_ORDER[item[1]], item[0].brand_name.lower()))
    return results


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


def match_prescription_text(db: Session, text: str) -> List[dict]:
    lines_out = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if sum(ch.isalpha() for ch in line) < 3:
            continue

        tokens = _TOKEN_RE.findall(_PREFIX_RE.sub("", line).lower())[:8]
        keywords = [t for t in tokens if len(t) >= 3 and any(c.isalpha() for c in t) and t not in _STOP_WORDS]
        if not keywords:
            continue

        # Cheap pre-filter so this also works on a large registry table
        filters = [Medicine.brand_name.ilike(f"{kw[:3]}%") for kw in keywords]
        filters += [Medicine.search_text.ilike(f"%{kw}%") for kw in keywords if len(kw) >= 5]
        candidates = db.query(Medicine).filter(or_(*filters)).limit(300).all()

        scored = []
        for med in candidates:
            brand_score, brand_text = _best_window(tokens, _normalise(med.brand_name))
            comp_score, comp_text = _best_window(tokens, _normalise(med.composition))
            if brand_score >= comp_score:
                scored.append((brand_score, "brand name", brand_text, med))
            else:
                scored.append((comp_score, "composition", comp_text, med))

        scored = [s for s in scored if s[0] >= MIN_TEXT_SIMILARITY]
        scored.sort(key=lambda s: (-s[0], s[3].brand_name.lower()))
        if scored:  # hide look-alikes far weaker than the closest name
            scored = [s for s in scored if s[0] >= scored[0][0] - MAX_GAP_FROM_BEST]
        matches = [
            {"medicine": med, "text_similarity": score, "compared_with": on, "matched_text": frag}
            for score, on, frag, med in scored[:MAX_SUGGESTIONS_PER_LINE]
        ]

        # Keep lines with suggestions, plus obvious medicine lines with none
        if matches or _DOSAGE_LINE_RE.match(line):
            lines_out.append({"text": line, "matches": matches})
    return lines_out
