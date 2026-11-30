"""Helpers for parsing and normalising medicine compositions.

The matching logic in MediMatch is deliberately rule-based so it can be
explained in a presentation:

* ``ingredient_key``  - sorted active ingredient names (no strengths)
* ``composition_key`` - sorted ingredient names *with* strengths
* ``base_form``       - simplified dosage form (tablet, capsule, syrup, ...)

Two medicines with the same ``composition_key``, ``base_form`` and release
type contain the same listed active ingredients in the same strengths and the
same form. That is an ingredient-based similarity only - it is NOT a claim of
clinical bioequivalence.
"""

import re
from typing import List, Tuple

# "Amoxicillin 500 mg" -> ("Amoxicillin", "500", "mg")
_INGREDIENT_RE = re.compile(
    r"^(?P<name>.*?)\s*(?P<amount>\d+(?:\.\d+)?)\s*(?P<unit>mcg|mg|g|ml|iu|%|mg/ml|mg/5ml)?\s*$",
    re.IGNORECASE,
)

_BASE_FORMS = [
    ("tablet", "tablet"),
    ("capsule", "capsule"),
    ("syrup", "syrup"),
    ("suspension", "suspension"),
    ("injection", "injection"),
    ("drops", "drops"),
    ("cream", "cream"),
    ("ointment", "ointment"),
    ("gel", "gel"),
    ("inhaler", "inhaler"),
]


def parse_composition(text: str) -> List[Tuple[str, str]]:
    """Split "A 500 mg + B 125 mg" into [("A", "500 mg"), ("B", "125 mg")].

    Ingredients without a recognisable strength keep an empty strength string.
    """
    parts = [p.strip() for p in re.split(r"\+|,", text or "") if p.strip()]
    result = []
    for part in parts:
        match = _INGREDIENT_RE.match(part)
        if match and match.group("name").strip():
            unit = (match.group("unit") or "mg").lower()
            amount = match.group("amount")
            result.append((match.group("name").strip(), f"{amount} {unit}"))
        else:
            result.append((part, ""))
    return result


def _norm(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip().lower())


def ingredient_key(parts: List[Tuple[str, str]]) -> str:
    return "|".join(sorted(_norm(name) for name, _ in parts))


def composition_key(parts: List[Tuple[str, str]]) -> str:
    return "|".join(sorted(f"{_norm(name)}:{_norm(strength).replace(' ', '')}" for name, strength in parts))


def strength_label(parts: List[Tuple[str, str]]) -> str:
    return " + ".join(strength for _, strength in parts if strength) or "Not specified"


def composition_label(parts: List[Tuple[str, str]]) -> str:
    return " + ".join(f"{name} {strength}".strip() for name, strength in parts)


def base_form(dosage_form: str) -> str:
    lowered = _norm(dosage_form)
    for keyword, base in _BASE_FORMS:
        if keyword in lowered:
            return base
    return lowered or "not specified"


def normalise_release(value: str) -> str:
    return (value or "").strip() or "Not specified"
