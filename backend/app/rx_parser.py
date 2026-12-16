"""Prescription line extraction and structured parsing.

Pure functions, no database access. Two jobs:

1. **Medicine-line detection.** OCR returns every line on the page (clinic name,
   patient details, headings, watermarks, footers...). A line is treated as a
   prescription entry only when its *structure* says so: it names a known
   active ingredient, or it combines a strength-with-unit / dosage-form cue
   with a list marker or form prefix. Words are never looked up one by one,
   so "medicine", "document" or "testing" can never become a medicine.

2. **Structured parsing** of each entry into brand, ingredients (with
   aliases normalised), per-ingredient strength, dosage form, route and
   release type. Anything not stated is left empty (or marked "inferred")
   and reported for manual review; nothing is invented.

Strengths are kept as exact ``Decimal`` values. Unit normalisation only
rescales (1 g = 1000 mg, 1000 mcg = 1 mg, 125 mg/5 mL = 25 mg/mL); it never
rounds, so 500 mg and 650 mg can never compare equal.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
from pathlib import Path
from typing import Iterable, Optional

# ---------------------------------------------------------------------------
# Ingredient names
# ---------------------------------------------------------------------------

# INN / BAN / USAN spellings that name the same active moiety, loaded from the
# reviewed alias list (approved "synonym" rows only). Keys and values are
# lowercase; the value is the canonical spelling used for comparison.
CURATED_ALIASES_FILE = Path(__file__).resolve().parent.parent / "data" / "aliases" / "curated_aliases.csv"


def load_curated_aliases(path: Path = CURATED_ALIASES_FILE) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return [
            {k: (v or "").strip() for k, v in row.items()}
            for row in csv.DictReader(handle)
            if (row.get("alias") or "").strip()
        ]


def _approved(alias_type: str) -> dict[str, str]:
    out = {}
    for row in load_curated_aliases():
        targets = [t.strip().lower() for t in row["ingredients"].split("+") if t.strip()]
        if row["alias_type"] == alias_type and row["review_status"] == "approved" and len(targets) == 1:
            out[" ".join(row["alias"].lower().split())] = targets[0]
    return out


INGREDIENT_ALIASES = _approved("synonym")

# Salt / ester words that do not change the active moiety's identity. They are
# kept as the ingredient's "salt" attribute so a stated salt can still be
# compared, but "Metformin" and "Metformin hydrochloride" share one moiety.
SALT_WORDS = {
    "hydrochloride", "dihydrochloride", "hcl", "hydrobromide", "sodium", "potassium", "calcium",
    "magnesium", "maleate", "tartrate", "bitartrate", "succinate", "sulfate", "sulphate", "phosphate",
    "acetate", "mesylate", "besylate", "besilate", "citrate", "fumarate", "bromide", "proxetil",
    "axetil", "dipropionate", "propionate", "valerate", "monohydrate", "dihydrate", "trihydrate",
    "hyclate", "nitrate", "mononitrate", "dinitrate", "etabonate", "furoate", "pivoxil", "trometamol",
    "disodium", "ethylsuccinate", "estolate", "stearate", "decanoate", "enanthate", "dihydrate",
    "anhydrous", "pamoate", "embonate", "lactate", "gluconate", "carbonate", "oxalate", "xinafoate",
    "malate", "napsylate", "tosylate", "medoxomil", "cilexetil",
}


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"\s+", " ", text).strip()


def canonical_ingredient(name: str) -> tuple[str, Optional[str]]:
    """'Metformin (as metformin hydrochloride)' -> ('metformin', 'metformin hydrochloride').

    Returns (canonical moiety, salt description or None).
    """
    name = _fold(name)
    salt = None
    m = re.search(r"\(as ([^)]+)\)", name)
    if m:
        salt = m.group(1).strip()
        name = (name[: m.start()] + name[m.end():]).strip()
    words = name.split()
    kept = list(words)
    while len(kept) > 1 and kept[-1] in SALT_WORDS:
        kept.pop()
    if len(kept) < len(words) and salt is None:
        salt = name
    moiety = " ".join(kept)
    moiety = INGREDIENT_ALIASES.get(moiety, moiety)
    return moiety, salt


# ---------------------------------------------------------------------------
# Strengths
# ---------------------------------------------------------------------------

_MASS = {"mg": Decimal(1), "g": Decimal(1000), "gm": Decimal(1000), "gram": Decimal(1000), "grams": Decimal(1000),
         "mcg": Decimal("0.001"), "µg": Decimal("0.001"), "ug": Decimal("0.001"),
         "microgram": Decimal("0.001"), "micrograms": Decimal("0.001"),
         "nanogram": Decimal("0.000001"), "nanograms": Decimal("0.000001"), "ng": Decimal("0.000001")}
_VOLUME = {"ml": Decimal(1), "l": Decimal(1000)}
_UNITS = {"unit": Decimal(1), "units": Decimal(1), "iu": Decimal(1)}
_OTHER_DENOM = {"actuation", "dose", "puff", "spray", "drop", "vial", "tablet", "sachet"}

UNIT_RE = r"(?:mg|mcg|µg|ug|micrograms?|nanograms?|ng|grams?|gm|g|ml|l|units?|iu|%)"
STRENGTH_RE = re.compile(
    rf"(?<![\w.])(\d+(?:\.\d+)?)\s*(million\s+)?({UNIT_RE})(?![a-z])"
    rf"(?:\s*/\s*(\d+(?:\.\d+)?)?\s*(ml|l|g|gm|actuation|dose|puff|spray|drop|vial|tablet|sachet)\b)?",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Strength:
    """An exact strength, normalised to mg / mL / unit without rounding."""

    value: Decimal          # amount per one denominator unit
    dimension: str          # "mass" | "unit" | "percent" | "volume"
    per: Optional[str]      # None, "mL", "g", "actuation", ...
    display: str            # as written, e.g. "125 mg/5 mL"

    def same_as(self, other: "Strength") -> bool:
        return self.dimension == other.dimension and self.per == other.per and self.value == other.value

    def canonical(self) -> str:
        unit = {"mass": "mg", "unit": "unit", "percent": "%", "volume": "mL"}[self.dimension]
        per = f"/{self.per}" if self.per else ""
        return f"{self.value.normalize():f} {unit}{per}"


def parse_strength(num: str, unit: str, dnum: Optional[str], dunit: Optional[str], million: bool = False) -> Optional[Strength]:
    unit_l = unit.lower()
    try:
        value = Decimal(num)
    except InvalidOperation:
        return None
    if million:
        value *= Decimal(1_000_000)
    if unit_l in _MASS:
        dimension, value = "mass", value * _MASS[unit_l]
    elif unit_l in _UNITS:
        dimension = "unit"
    elif unit_l == "%":
        dimension = "percent"
    elif unit_l in _VOLUME:
        dimension, value = "volume", value * _VOLUME[unit_l]
    else:
        return None

    per = None
    if dunit:
        d = dunit.lower()
        dval = Decimal(dnum) if dnum else Decimal(1)
        if dval == 0:
            return None
        if d in ("ml", "l"):
            dval *= _VOLUME[d]
            per = "mL"
        elif d in ("g", "gm"):
            per = "g"
        elif d in _OTHER_DENOM:
            per = d
        value = value / dval
    display = f"{num} {'million ' if million else ''}{unit}" + (f"/{(dnum + ' ') if dnum else ''}{dunit}" if dunit else "")
    return Strength(value=value, dimension=dimension, per=per, display=display.replace("/ ", "/"))


def find_strengths(text: str) -> list[tuple[int, int, Strength]]:
    out = []
    for m in STRENGTH_RE.finditer(text):
        s = parse_strength(m.group(1), m.group(3), m.group(4), m.group(5), million=bool(m.group(2)))
        if s is not None:
            out.append((m.start(), m.end(), s))
    return out


# ---------------------------------------------------------------------------
# Dosage form, route, release
# ---------------------------------------------------------------------------

# (regex, form class, implied route)
FORM_PATTERNS = [
    (r"\b(?:eye|ophthalmic)\s+(?:drops?|solution|suspension|ointment)\b|\beye\s*drops?\b", "eye_preparation", "ophthalmic"),
    (r"\b(?:ear|otic)\s+drops?\b", "ear_preparation", "otic"),
    (r"\b(?:nasal\s+(?:sprays?|drops?)|saline\s+nasal)\b", "nasal_preparation", "nasal"),
    (r"\b(?:inhaler|inhalation|rotacaps?|respules?|nebuli[sz]er|mdi|dpi)\b", "inhalation", "inhalation"),
    (r"\b(?:inj|injection|injectable|vial|ampoule|amp|infusion)\b\.?", "injection", "parenteral"),
    (r"\bvaginal\b|\bpessary\b", "vaginal", "vaginal"),
    (r"\b(?:cream|ointment|oint|gel|lotion|cutaneous)\b", "topical", "cutaneous"),
    (r"\b(?:syrup|syp|suspension|susp|elixir|oral\s+(?:solution|drops?|liquid))\b\.?", "oral_liquid", "oral"),
    (r"\b(?:capsules?|caps?)\b\.?", "capsule", "oral"),
    (r"\b(?:tablets?|tabs?)\b\.?", "tablet", "oral"),
]
ROUTE_PATTERNS = [
    (r"\b(?:oral(?:ly)?|p\.?o\.?|by mouth)\b", "oral"),
    (r"\b(?:i\.?v\.?|i\.?m\.?|s\.?c\.?|intravenous|intramuscular|subcutaneous)\b", "parenteral"),
    (r"\b(?:topical(?:ly)?|local application|apply|cutaneous)\b", "cutaneous"),
    (r"\b(?:nasal|intranasal)\b", "nasal"),
    (r"\b(?:ophthalmic|eye)\b", "ophthalmic"),
    (r"\b(?:inhal(?:ed|ation))\b", "inhalation"),
    (r"\bvaginal(?:ly)?\b", "vaginal"),
]
RELEASE_PATTERNS = [
    (r"\b(?:sr|er|xr|xl|cr|pr|mr|la|retard|extended[- ]release|sustained[- ]release|prolonged[- ]release|controlled[- ]release|modified[- ]release)\b", "modified_release"),
    (r"\b(?:dr|ec|delayed[- ]release|enteric[- ]coated|gastro[- ]resistant)\b", "gastro_resistant"),
    (r"\b(?:odt|md|orodispersible|mouth[- ]dissolving)\b", "orodispersible"),
    (r"\b(?:dt|dispersible)\b", "dispersible"),
    (r"\b(?:effervescent)\b", "effervescent"),
    (r"\b(?:chewable)\b", "chewable"),
]
FORM_PREFIX_RE = re.compile(r"^(?:tab|tabs|tablet|cap|caps|capsule|syp|syr|syrup|inj|susp|oint|crm)\b\.?\s*", re.I)
# Number/list markers emitted by OCR at the *start* of a line. The single-letter
# alternatives require punctuation or whitespace after them, so ordinary names
# such as "Omez" are never truncated.
LIST_MARKER_RE = re.compile(
    r"^\s*(?:(?:\(?\d{1,2}[.)])|(?:[0oOlI|](?:[.)]|(?=\s)))|"
    r"\[(?:\d{1,2}|[0oOlI|])\]|\[(?=\s)|(?:['`|]\s*[.)])|[-•*·])\s*",
    re.I,
)
# Dosing instructions that follow an entry ("1 tab TDS after food x 3 days")
INSTRUCTION_RE = re.compile(
    r"\s(?:[-–—:]\s*)?(?:\d+\s*(?:tab|cap|tsp|ml)\b|\b(?:od|bd|bid|tds|tid|qid|hs|sos|stat|prn)\b|\bx\s*\d+\s*days?\b"
    r"|\b(?:once|twice|thrice)\b|\b\d-\d-\d\b|\bafter food\b|\bbefore food\b|\bfor \d+ days\b"
    r"|\b\d+\s*sprays?\b|\bin each nostril\b|\b\d-\d\s*times daily\b).*$",
    re.I,
)

LABELS = {
    "tablet": "Tablet", "capsule": "Capsule", "oral_liquid": "Oral liquid", "injection": "Injection",
    "topical": "Topical (cutaneous)", "eye_preparation": "Eye preparation", "ear_preparation": "Ear preparation",
    "nasal_preparation": "Nasal preparation", "inhalation": "Inhalation", "vaginal": "Vaginal preparation",
    "oral": "Oral", "parenteral": "Injection (parenteral)", "cutaneous": "Cutaneous (topical)", "nasal": "Nasal",
    "ophthalmic": "Eye", "otic": "Ear", "standard": "Standard (immediate) release",
    "modified_release": "Modified / extended release", "gastro_resistant": "Gastro-resistant / delayed release",
    "orodispersible": "Orodispersible", "dispersible": "Dispersible", "effervescent": "Effervescent",
    "chewable": "Chewable",
}


def detect_form(text: str) -> tuple[Optional[str], Optional[str]]:
    t = _fold(text)
    for pattern, form, route in FORM_PATTERNS:
        if re.search(pattern, t):
            return form, route
    return None, None


def detect_route(text: str) -> Optional[str]:
    t = _fold(text)
    for pattern, route in ROUTE_PATTERNS:
        if re.search(pattern, t):
            return route
    return None


def detect_release(text: str) -> Optional[str]:
    t = _fold(text)
    for pattern, release in RELEASE_PATTERNS:
        if re.search(pattern, t):
            return release
    return None


# ---------------------------------------------------------------------------
# Ingredient vocabulary lookup inside a line
# ---------------------------------------------------------------------------

@dataclass
class Vocabulary:
    """Ingredient names that may appear in a prescription line."""

    surface_to_canonical: dict[str, str]          # 'paracetamol' -> 'acetaminophen'
    max_words: int = 3
    # Approved spelling / OCR variants ('rnetformin' -> 'metformin'). A hit is
    # reported as a correction, so the line still needs manual review.
    corrections: dict[str, str] = field(default_factory=dict)

    @classmethod
    def build(
        cls,
        catalogue_moieties: Iterable[str],
        synonyms: Optional[dict[str, str]] = None,
        corrections: Optional[dict[str, str]] = None,
    ) -> "Vocabulary":
        mapping = {m: m for m in catalogue_moieties}
        for alias, canonical in (INGREDIENT_ALIASES if synonyms is None else synonyms).items():
            mapping.setdefault(alias, canonical)
            mapping.setdefault(canonical, canonical)
        fixes = {k: v for k, v in (corrections or {}).items() if k not in mapping}
        longest = max((len(k.split()) for k in [*mapping, *fixes]), default=1)
        return cls(surface_to_canonical=mapping, max_words=min(longest, 4), corrections=fixes)


@dataclass
class IngredientMention:
    surface: str                  # as written (after OCR), e.g. "Paracetamol"
    canonical: str                # e.g. "acetaminophen"
    salt: Optional[str]
    start: int
    end: int
    fuzzy_from: Optional[str] = None   # OCR text that was corrected to this name
    # Vocabulary spelling an OCR-corrected mention was identified as (e.g. "cetirizine"
    # for OCR "Cetirvizine"); None when the name was read as written.
    matched_surface: Optional[str] = None


_WORD_RE = re.compile(r"[a-zA-Z][a-zA-Z\-]*")
FUZZY_MIN_RATIO = 0.85
FUZZY_MIN_LENGTH = 6


def find_ingredients(text: str, vocab: Vocabulary) -> list[IngredientMention]:
    words = [(m.start(), m.end(), m.group(0).lower()) for m in _WORD_RE.finditer(text)]
    found: list[IngredientMention] = []
    i = 0
    while i < len(words):
        match = None
        for size in range(min(vocab.max_words, len(words) - i), 0, -1):
            phrase = " ".join(w[2] for w in words[i:i + size])
            canonical = vocab.surface_to_canonical.get(phrase)
            if canonical:
                match = (size, phrase, canonical, None, None)
                break
            if phrase in vocab.corrections:
                match = (size, phrase, vocab.corrections[phrase], phrase, vocab.corrections[phrase])
                break
        if match is None:
            # OCR sometimes inserts a space inside a medicine name (for example,
            # "Panto prazole"). Only accept a split-word repair when the joined
            # text maps to exactly one known catalogue ingredient. Mark it as
            # corrected so the line can never become an unreviewed exact match.
            for size in range(min(max(vocab.max_words, 3), len(words) - i), 1, -1):
                phrase_words = words[i:i + size]
                joined = "".join(w[2] for w in phrase_words)
                matches = {
                    canonical for surface, canonical in vocab.surface_to_canonical.items()
                    if surface.replace(" ", "") == joined
                }
                if len(matches) == 1:
                    original = " ".join(w[2] for w in phrase_words)
                    surface = next(k for k in vocab.surface_to_canonical if k.replace(" ", "") == joined)
                    match = (size, original, next(iter(matches)), original, surface)
                    break
        if match is None:
            # Conservative OCR correction for a single long word: one clearly
            # best vocabulary entry above a high similarity threshold.
            word = words[i][2]
            if len(word) >= FUZZY_MIN_LENGTH and not word.isupper():
                scored = sorted(
                    ((SequenceMatcher(None, word, k).ratio(), k) for k in vocab.surface_to_canonical if " " not in k),
                    reverse=True,
                )
                if scored and scored[0][0] >= FUZZY_MIN_RATIO and (len(scored) == 1 or scored[0][0] - scored[1][0] >= 0.05):
                    k = scored[0][1]
                    match = (1, k, vocab.surface_to_canonical[k], word, k)
        if match:
            size, phrase, canonical, fuzzy, matched_surface = match
            start, end = words[i][0], words[i + size - 1][1]
            # Absorb trailing salt words ("metformin hydrochloride") and "(as ...)"
            j = i + size
            salt_words = []
            while j < len(words) and words[j][2] in SALT_WORDS and words[j][0] - end <= 2:
                salt_words.append(words[j][2])
                end = words[j][1]
                j += 1
            salt = f"{phrase} {' '.join(salt_words)}" if salt_words else None
            found.append(IngredientMention(text[start:end], canonical, salt, start, end, fuzzy, matched_surface))
            i = j
        else:
            i += 1
    return found


# ---------------------------------------------------------------------------
# Line classification + parsing
# ---------------------------------------------------------------------------

@dataclass
class OcrLine:
    text: str
    confidence: Optional[float] = None     # 0-100, from the OCR engine
    position: Optional[str] = None         # "header" | "body" | "footer" (from layout)
    source: str = "ocr"                    # "ocr" | "edited" | "typed"


@dataclass
class ParsedIngredient:
    name: str
    canonical: str
    salt: Optional[str]
    strength: Optional[Strength]
    alias_note: Optional[str] = None
    ocr_corrected_from: Optional[str] = None
    # Name shown to the user. Equals ``name`` when read as written; for an
    # OCR-corrected mention it is the identified ingredient spelling, while
    # ``name`` keeps the original OCR text for traceability.
    display_name: str = ""
    possible_strengths: list[str] = field(default_factory=list)


@dataclass
class ParsedLine:
    text: str
    confidence: Optional[float]
    source: str
    brand: Optional[str] = None
    brand_strength_hint: Optional[str] = None
    ingredients: list[ParsedIngredient] = field(default_factory=list)
    dosage_form: Optional[str] = None
    dosage_form_source: Optional[str] = None   # "stated" | None
    route: Optional[str] = None
    route_source: Optional[str] = None         # "stated" | "inferred from dosage form" | None
    release: Optional[str] = None
    release_source: Optional[str] = None       # "stated" | None
    review_reasons: list[str] = field(default_factory=list)


@dataclass
class IgnoredLine:
    text: str
    reason: str


LOW_CONFIDENCE = 70.0


def is_medicine_line(line: OcrLine, vocab: Vocabulary) -> tuple[bool, str]:
    """Decide from the line's structure whether it is a prescription entry."""
    text = line.text.strip()
    letters = sum(c.isalpha() for c in text)
    if letters < 3:
        return False, "no readable words"
    body = LIST_MARKER_RE.sub("", text, count=1)
    has_marker = body != text
    has_prefix = bool(FORM_PREFIX_RE.match(body))
    ingredients = find_ingredients(text, vocab)
    exact_ingredient = any(m.fuzzy_from is None for m in ingredients)
    strengths = find_strengths(text)
    form, _ = detect_form(text)

    if line.position in ("header", "footer") and not (ingredients and strengths):
        return False, f"page {line.position} area"
    if exact_ingredient:
        return True, "names an active ingredient"
    if ingredients and (strengths or form or has_marker or has_prefix):
        return True, "names an active ingredient (OCR-corrected)"
    if has_prefix and re.search(r"[a-zA-Z]{3,}", FORM_PREFIX_RE.sub("", body, count=1)):
        return True, "starts with a dosage-form prefix"
    if strengths and (has_marker or form):
        return True, "strength with a list marker or dosage form"
    # A numbered prescription entry with a clear dosage-form cue is retained
    # even when OCR mangles the ingredient and unit. It is returned for manual
    # correction, never used to guess an ingredient or strength.
    if has_marker and form:
        return True, "numbered entry with a dosage-form cue; ingredient needs review"
    if has_marker and re.search(r"\bsaline\s+nasal\b", body, re.I):
        return True, "numbered saline nasal preparation; product needs review"
    return False, "no ingredient, strength or dosage-form structure"


def merge_wrapped_lines(lines: list[OcrLine], vocab: Vocabulary) -> list[OcrLine]:
    """Join an entry split over two lines ('1. Dolo 650 -' / 'Paracetamol 650 mg tablet')."""
    out: list[OcrLine] = []
    i = 0
    while i < len(lines):
        cur = lines[i]
        nxt = lines[i + 1] if i + 1 < len(lines) else None
        if (
            nxt is not None
            and LIST_MARKER_RE.match(cur.text)
            and not find_ingredients(cur.text, vocab)
            and not find_strengths(cur.text)
            and re.search(r"[-–—:(]\s*$", cur.text.strip())
            and not LIST_MARKER_RE.match(nxt.text)
            and find_ingredients(nxt.text, vocab)
        ):
            conf = [c for c in (cur.confidence, nxt.confidence) if c is not None]
            out.append(OcrLine(f"{cur.text.strip()} {nxt.text.strip()}", min(conf) if conf else None, cur.position, cur.source))
            i += 2
        else:
            out.append(cur)
            i += 1
    return out


def ingredient_display_name(m: IngredientMention) -> str:
    """Name to show for a mention: as written, or the identified ingredient if OCR-corrected."""
    if not m.fuzzy_from:
        return m.surface
    name = m.matched_surface or m.canonical
    return name[:1].upper() + name[1:]


def _clean_brand(text: str) -> Optional[str]:
    text = re.sub(r"[\s\-–—:(,]+$", "", text).strip()
    text = FORM_PREFIX_RE.sub("", text).strip()
    text = re.sub(r"^[\s\-–—:]+", "", text)
    return text or None


def parse_line(line: OcrLine, vocab: Vocabulary) -> ParsedLine:
    raw = unicodedata.normalize("NFKC", line.text)
    raw = re.sub(r"\s*[–—]\s*", " - ", raw)
    raw = re.sub(r"\s+", " ", raw).strip()
    parsed = ParsedLine(text=line.text.strip(), confidence=line.confidence, source=line.source)

    body = LIST_MARKER_RE.sub("", raw, count=1)
    # Drop dosing instructions so "1 tab" or "x 3 days" are not read as product data
    body = INSTRUCTION_RE.sub("", body).strip()

    mentions = find_ingredients(body, vocab)
    strengths = find_strengths(body)

    if mentions:
        parsed.brand = _clean_brand(body[: mentions[0].start])
        comp_start = mentions[0].start
        comp_strengths = [s for s in strengths if s[0] >= comp_start]
        brand_strengths = [s for s in strengths if s[0] < comp_start]
        if brand_strengths:  # e.g. "Crocin 500 mg - Paracetamol 500 mg": keep as a hint only
            parsed.brand_strength_hint = ", ".join(s[2].display for s in brand_strengths)

        assigned: list[Optional[Strength]] = [None] * len(mentions)
        # Strength written after each ingredient (before the next ingredient)
        for idx, m in enumerate(mentions):
            nxt = mentions[idx + 1].start if idx + 1 < len(mentions) else len(body)
            own = [s for s in comp_strengths if m.end <= s[0] < nxt]
            if len(own) == 1:
                assigned[idx] = own[0][2]
            elif len(own) > 1:
                parsed.review_reasons.append(f"More than one strength written for {m.surface}.")
        # "Amoxicillin + Clavulanic acid (500 mg + 125 mg)": strengths listed after all names
        if all(a is None for a in assigned) and len(comp_strengths) == len(mentions) > 1:
            if all(s[0] > mentions[-1].end for s in comp_strengths):
                assigned = [s[2] for s in comp_strengths]
        for m, strength in zip(mentions, assigned):
            written = " ".join(w for w in _fold(m.surface).split() if w not in SALT_WORDS)
            alias_note = (
                f"{m.surface} = {m.canonical.capitalize()} (same active ingredient, different name)"
                if m.fuzzy_from is None and written in INGREDIENT_ALIASES
                else None
            )
            parsed.ingredients.append(
                ParsedIngredient(
                    name=m.surface, canonical=m.canonical, salt=m.salt, strength=strength,
                    alias_note=alias_note, ocr_corrected_from=m.fuzzy_from,
                    display_name=ingredient_display_name(m),
                )
            )
            if m.fuzzy_from:
                parsed.review_reasons.append(
                    f'OCR text "{m.fuzzy_from}" was read as {m.canonical}. Check the prescription.'
                )
        if len({i.canonical for i in parsed.ingredients}) < len(parsed.ingredients):
            parsed.review_reasons.append("The same ingredient appears twice on this line.")
        missing = [i.display_name for i in parsed.ingredients if i.strength is None]
        if missing:
            parsed.review_reasons.append(f"Strength not found for: {', '.join(missing)}.")
    else:
        # A leading dosage-form prefix ("Tab. Dolo 650") is not an instruction.
        unknown_body = FORM_PREFIX_RE.sub("", body).strip()
        if LIST_MARKER_RE.match(raw):
            # Retain the OCR medicine-name text, but remove the trailing dosage
            # instruction so it is not displayed as part of the name. The
            # lookbehind keeps the name itself from being removed.
            unknown_body = re.sub(
                r"(?<=\S)\s*[-–—:|]*\s*(?:tab(?:let)?s?|caps?|capsules?|syp|syrup)\b.*$",
                "",
                unknown_body,
                flags=re.I,
            ).strip()
        parsed.brand = _clean_brand(unknown_body)
        if strengths:
            parsed.brand_strength_hint = ", ".join(s[2].display for s in strengths)

    # Brand: keep a trailing bare number ("Dolo 650") as a hint, never as a strength
    if parsed.brand:
        m = re.search(r"\s(\d+(?:\.\d+)?)$", parsed.brand)
        if m and not parsed.brand_strength_hint:
            parsed.brand_strength_hint = m.group(1)

    form, implied_route = detect_form(raw)
    if form:
        parsed.dosage_form, parsed.dosage_form_source = form, "stated"
    route = detect_route(re.sub(r"\b(?:eye|nasal|ear)\s+(?:drops?|spray)\b", "", _fold(raw)))
    if route:
        parsed.route, parsed.route_source = route, "stated"
    elif implied_route:
        parsed.route, parsed.route_source = implied_route, "inferred from dosage form"
    release = detect_release(raw)
    if release:
        parsed.release, parsed.release_source = release, "stated"

    if not parsed.ingredients:
        parsed.review_reasons.append("No active ingredient is written on this line.")
        if LIST_MARKER_RE.match(raw) and (detect_form(raw)[0] or re.search(r"\bsaline\s+nasal\b", raw, re.I)):
            parsed.review_reasons.append(
                "The medicine name could not be identified confidently from OCR. Edit this line and confirm it against the original prescription."
            )
        if re.search(r"\bsaline\s+nasal\b", raw, re.I):
            parsed.review_reasons.append(
                "A saline nasal preparation was detected, but no corresponding catalogue product was identified. Confirm the exact product and concentration."
            )
    if parsed.dosage_form is None:
        parsed.review_reasons.append("Dosage form not stated.")
    if line.confidence is not None and line.confidence < LOW_CONFIDENCE:
        parsed.review_reasons.append(
            f"Low OCR confidence ({round(line.confidence)}%). Check this line against the prescription."
        )
    return parsed


def extract_prescription(lines: list[OcrLine], vocab: Vocabulary) -> tuple[list[ParsedLine], list[IgnoredLine]]:
    parsed, ignored = [], []
    for line in merge_wrapped_lines([l for l in lines if l.text.strip()], vocab):
        ok, reason = is_medicine_line(line, vocab)
        if ok:
            parsed.append(parse_line(line, vocab))
        else:
            ignored.append(IgnoredLine(line.text.strip(), reason))
    return parsed, ignored
