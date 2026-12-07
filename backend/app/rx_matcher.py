"""Strict prescription-to-catalogue matching.

Each parsed prescription line is compared with every catalogue generic
formulation on *structured* attributes, in this order:

1. active-ingredient identity (aliases and salts normalised),
2. the exact set of active ingredients,
3. exact strength of every ingredient,
4. dosage form, 5. route, 6. release type.

Brand-name or text similarity is never used to admit a candidate. A product
with a different active ingredient is never returned. Results are grouped
into explicit categories; nothing is padded to fill a quota.

This is catalogue matching only. It does not recommend substitutions or
establish clinical interchangeability.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Optional

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .catalogue import _MEDICINE_SELECT, medicine_from_row
from .rx_parser import (
    LABELS,
    IgnoredLine,
    OcrLine,
    ParsedIngredient,
    ParsedLine,
    Strength,
    Vocabulary,
    canonical_ingredient,
    detect_form,
    detect_release,
    FORM_PREFIX_RE,
    INSTRUCTION_RE,
    LIST_MARKER_RE,
    extract_prescription,
    find_strengths,
    parse_line,
)

# Reason given by the extractor for a line with no medicine structure at all
NO_STRUCTURE = "no ingredient, strength or dosage-form structure"

EXACT = "exact"
DIFFERENT_STRENGTH = "different_strength"
COMBINATION = "combination"
UNCERTAIN = "uncertain"
NO_MATCH = "no_match"

CATEGORY_LABELS = {
    EXACT: "Exact catalogue match",
    DIFFERENT_STRENGTH: "Same ingredient, different strength",
    COMBINATION: "Combination product (contains additional active ingredients)",
    UNCERTAIN: "Partial or uncertain match: manual verification required",
    NO_MATCH: "No reliable match found",
}
CATEGORY_HELP = {
    EXACT: "Ingredient, strength, dosage form, route and release type match the catalogue record. "
           "Verify the formulation; this is not a substitution recommendation.",
    DIFFERENT_STRENGTH: "Same active ingredient(s) and formulation, but a different strength. Not an exact match.",
    COMBINATION: "Contains the prescribed ingredient plus other active ingredients. Not an exact match.",
    UNCERTAIN: "Some attributes could not be confirmed or differ. Check with a pharmacist.",
    NO_MATCH: "No catalogue record matched the prescribed ingredient(s) and formulation.",
}
CATEGORY_LIMITS = {EXACT: 12, DIFFERENT_STRENGTH: 8, COMBINATION: 6, UNCERTAIN: 6}
DISCLAIMER = (
    "Catalogue matching only, not medical advice. A match means the catalogue record has the same "
    "listed ingredient(s), strength and formulation as the text read from the prescription. It is not "
    "a substitution recommendation and does not establish clinical interchangeability. Never change a "
    "medicine or dose without your doctor or pharmacist."
)


# ---------------------------------------------------------------------------
# Catalogue formulations
# ---------------------------------------------------------------------------

@dataclass
class CatalogueComponent:
    canonical: str
    salt: Optional[str]
    strength: Optional[Strength]
    written: str


@dataclass
class CatalogueFormulation:
    generic_id: str
    generic_name: str
    components: list[CatalogueComponent]
    form: Optional[str]
    route: Optional[str]
    release: str
    brands: list[dict] = field(default_factory=list)

    @property
    def ingredient_set(self) -> frozenset[str]:
        return frozenset(c.canonical for c in self.components)


def parse_generic(generic_id: str, generic_name: str, dose_form_names: Optional[str]) -> CatalogueFormulation:
    strengths = find_strengths(generic_name)
    components, prev_end = [], 0
    for start, end, strength in strengths:
        segment = generic_name[prev_end:start]
        segment = re.sub(r"^\s*(?:and|\+|,)\s*", "", segment).strip(" ,")
        if segment:
            canonical, salt = canonical_ingredient(segment)
            components.append(CatalogueComponent(canonical, salt, strength, segment))
        prev_end = end
    form_text = dose_form_names or generic_name[prev_end:]
    form, route = detect_form(form_text)
    release = detect_release(form_text) or "standard"
    return CatalogueFormulation(generic_id, generic_name, components, form, route, release)


def load_catalogue(conn: Connection) -> list[CatalogueFormulation]:
    rows = conn.execute(text(f"{_MEDICINE_SELECT} ORDER BY lower(b.brand_name)")).mappings().all()
    formulations: dict[str, CatalogueFormulation] = {}
    for row in rows:
        f = formulations.get(row["generic_id"])
        if f is None:
            f = parse_generic(row["generic_id"], row["generic_name"], row["dose_form_names"])
            formulations[row["generic_id"]] = f
        f.brands.append(medicine_from_row(row))
    return list(formulations.values())


def build_vocabulary(
    formulations: list[CatalogueFormulation],
    synonyms: Optional[dict[str, str]] = None,
    corrections: Optional[dict[str, str]] = None,
) -> Vocabulary:
    return Vocabulary.build({c.canonical for f in formulations for c in f.components}, synonyms, corrections)


# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------

def _salt_core(salt: Optional[str], canonical: str) -> Optional[str]:
    if not salt:
        return None
    words = [w for w in salt.lower().replace("(", " ").replace(")", " ").split() if w not in canonical.split()]
    return " ".join(words) or None


def _fmt_strength(s: Optional[Strength]) -> str:
    return s.display if s else "strength not stated"


def classify(line: ParsedLine, f: CatalogueFormulation) -> Optional[tuple[str, list[str]]]:
    """Return (category, reasons) or None when the record must not be shown at all."""
    rx = {i.canonical: i for i in line.ingredients}
    rx_set, cat_set = frozenset(rx), f.ingredient_set
    if not rx_set or not (rx_set & cat_set):
        return None  # different active ingredient(s): never shown

    # Dosage form and route are filters, not ranking signals
    if line.dosage_form and f.form and line.dosage_form != f.form:
        return None
    if line.route and line.route_source == "stated" and f.route and line.route != f.route:
        return None

    reasons: list[str] = []
    uncertain = False

    if cat_set > rx_set:
        extra = ", ".join(sorted(cat_set - rx_set))
        reasons.append(f"Also contains {extra}.")
        for c in f.components:
            if c.canonical in rx and rx[c.canonical].strength and c.strength:
                same = rx[c.canonical].strength.same_as(c.strength)
                reasons.append(
                    f"{c.canonical.capitalize()} {c.strength.display}"
                    + (" (same strength as prescribed)." if same else f" (prescribed {rx[c.canonical].strength.display}).")
                )
        return COMBINATION, reasons
    if cat_set < rx_set:
        missing = ", ".join(sorted(rx_set - cat_set))
        return UNCERTAIN, [f"Contains only some of the prescribed ingredients; lacks {missing}."]
    if cat_set != rx_set:
        return None  # overlapping but different combinations are not related enough to show

    # Same ingredient set: compare strength of every ingredient
    strength_differs, strength_unknown = [], []
    for c in f.components:
        p = rx[c.canonical]
        if p.strength is None or c.strength is None:
            strength_unknown.append(c.canonical)
        elif not p.strength.same_as(c.strength):
            strength_differs.append(f"{c.canonical.capitalize()} {c.strength.display} (prescribed {p.strength.display})")
        rx_salt, cat_salt = _salt_core(p.salt, c.canonical), _salt_core(c.salt, c.canonical)
        if rx_salt and cat_salt and rx_salt != cat_salt:
            uncertain = True
            reasons.append(f"Salt differs: catalogue lists {c.salt}, prescription says {p.salt}.")

    if strength_differs and not strength_unknown:
        return DIFFERENT_STRENGTH, strength_differs
    if strength_unknown:
        uncertain = True
        reasons.append("Strength could not be confirmed: " + ", ".join(
            f"{c.canonical.capitalize()} {_fmt_strength(c.strength)} in catalogue" for c in f.components
        ) + ".")

    if line.dosage_form is None:
        uncertain = True
        reasons.append(f"Dosage form not stated on the prescription; catalogue record is {LABELS.get(f.form, 'an unknown form').lower()}.")
    rx_release = line.release or "standard"
    if rx_release != f.release:
        uncertain = True
        if line.release is None:
            reasons.append(f"Catalogue record is {LABELS.get(f.release, f.release).lower()}; the prescription does not state a release type.")
        else:
            reasons.append(f"Release type differs: prescribed {LABELS.get(rx_release, rx_release).lower()}, catalogue {LABELS.get(f.release, f.release).lower()}.")

    if any(i.ocr_corrected_from for i in line.ingredients):
        uncertain = True
        reasons.append("Ingredient name was corrected from unclear OCR text.")
    if line.confidence is not None and line.confidence < 70:
        uncertain = True
        reasons.append("OCR confidence for this line is low.")

    if uncertain:
        return UNCERTAIN, reasons
    return EXACT, ["Same ingredient(s), strength, dosage form, route and release type as written."]


# ---------------------------------------------------------------------------
# Brand handling
# ---------------------------------------------------------------------------

def _norm_brand(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def _brand_records(brand: str, formulations: list[CatalogueFormulation]) -> list[tuple[CatalogueFormulation, dict]]:
    """Catalogue records whose product name equals the prescribed brand (exact, normalised)."""
    words = brand.split()
    name = " ".join(w for w in words if not re.fullmatch(r"\d+(?:\.\d+)?", w))
    key = _norm_brand(name)
    if not key:
        return []
    return [(f, b) for f in formulations for b in f.brands if _norm_brand(b["product_name"]) == key]


def _numeric_hint(line: ParsedLine) -> Optional[str]:
    hint = line.brand_strength_hint
    return hint if hint and re.fullmatch(r"\d+(?:\.\d+)?", hint) else None


def _brand_name_words(brand: str) -> list[str]:
    """Leading words of the brand text, before the first number or dosage-form word."""
    words = []
    for word in brand.split():
        if re.search(r"\d", word) or detect_form(word)[0]:
            break
        words.append(word)
    return words


def _curated_brand(brand: str, index) -> tuple[Optional[str], Optional[list]]:
    """(brand name, approved alias entries) for a brand that is not a C-DAC product."""
    if index is None:
        return None, None
    words = _brand_name_words(brand)
    for size in range(min(len(words), 4), 0, -1):
        name = " ".join(words[:size])
        entries = index.curated_brand(name)
        if entries:
            return name, entries
    return None, None


def _strength_of(display: str) -> Strength:
    return find_strengths(display)[0][2]


def _apply_shorthand(line: ParsedLine, index) -> None:
    """A combination written with one strength ("Amoxicillin + Clavulanic acid 625 mg"):
    expand it only through an approved shorthand; never by adding strengths."""
    if index is None or len(line.ingredients) < 2:
        return
    given = [i for i in line.ingredients if i.strength is not None]
    if len(given) != 1:
        return
    sh = index.shorthand_for_names({i.canonical for i in line.ingredients}, given[0].strength)
    if sh is None:
        return
    written = given[0].strength.display
    by_name = {c[1]: c for c in sh.components}
    for ing in line.ingredients:
        ing.strength = _strength_of(by_name[ing.canonical][3])
    line.review_reasons = [r for r in line.review_reasons if not r.startswith("Strength not found for")]
    line.review_reasons.append(
        f"{written} was read as the verified shorthand for {sh.describe()}. Check the prescription."
    )


def _apply_brand_alias(line: ParsedLine, index) -> Optional[tuple[str, bool]]:
    """Brand-only line whose brand is an approved curated alias (e.g. Accutane):
    take the ingredients from the alias, never from text similarity."""
    name, entries = _curated_brand(line.brand, index)
    if entries is None:
        return None
    names = [e.ingredient for e in entries]
    label = " + ".join(n.capitalize() for n in names)
    if line.ingredients:  # ingredients written as well: only cross-check
        if {i.canonical for i in line.ingredients} != set(names):
            line.review_reasons.append(
                f'The approved alias list gives "{name}" as {label}, which differs from the ingredients written.'
            )
        return (f'"{name}" is not a C-DAC catalogue brand (approved alias for {label}); matched on the written '
                "ingredients."), False

    strengths = find_strengths(line.brand)
    line.brand = name
    line.ingredients = [ParsedIngredient(name=n.capitalize(), canonical=n, salt=None, strength=None) for n in names]
    if len(names) == 1 and len(strengths) == 1:
        line.ingredients[0].strength = strengths[0][2]
    elif len(names) > 1 and len(strengths) == 1:
        line.ingredients[-1].strength = strengths[0][2]
        _apply_shorthand(line, index)
        if any(i.strength is None for i in line.ingredients):
            for i in line.ingredients:
                i.strength = None
    line.review_reasons = [r for r in line.review_reasons if not r.startswith("No active ingredient")]
    line.review_reasons.append(
        f'Ingredients taken from the approved brand alias "{name}" ({label}); they are not written on the '
        "prescription. Verify against the prescription."
    )
    missing = [i.name for i in line.ingredients if i.strength is None]
    if missing:
        line.review_reasons.append(
            f"Strength with a unit not found for: {', '.join(missing)}."
            + (f' (the line shows "{_numeric_hint(line)}" without a unit)' if _numeric_hint(line) else "")
        )
    return f'"{name}" is not a C-DAC catalogue brand; read as {label} from the approved brand alias list.', False


def _apply_brand(line: ParsedLine, formulations: list[CatalogueFormulation], index=None) -> tuple[Optional[str], bool]:
    """Cross-check or fill in from the brand. Returns (brand note, brand_in_catalogue)."""
    if not line.brand:
        return None, False
    records = _brand_records(line.brand, formulations)
    hint = _numeric_hint(line)
    if not records:
        from_alias = _apply_brand_alias(line, index)
        if from_alias is not None:
            return from_alias

    if line.ingredients:
        single = len(line.ingredients) == 1 and line.ingredients[0].strength
        if hint and single and line.ingredients[0].strength.dimension == "mass" and line.ingredients[0].strength.per is None:
            if line.ingredients[0].strength.value != Decimal(hint):
                line.review_reasons.append(
                    f'Brand "{line.brand}" suggests {hint} but the written strength is {line.ingredients[0].strength.display}.'
                )
        if not records:
            return (f'Prescribed brand "{line.brand}" is not in the catalogue; matched on the written '
                    "ingredient, strength and form."), False
        rx_set = frozenset(i.canonical for i in line.ingredients)
        if not any(f.ingredient_set == rx_set for f, _ in records):
            line.review_reasons.append(
                f'Catalogue lists "{records[0][1]["product_name"]}" with different ingredients from those written.'
            )
        return f'Prescribed brand "{line.brand}" is in the catalogue.', True

    # Brand only: take ingredients from the catalogue record when it is unambiguous
    if not records:
        return f'"{line.brand}" is not in the catalogue and no ingredient is written, so nothing can be matched safely.', False
    candidates = records
    if hint:
        candidates = [
            (f, b) for f, b in records
            if len(f.components) == 1 and f.components[0].strength
            and f.components[0].strength.dimension == "mass" and f.components[0].strength.per is None
            and f.components[0].strength.value == Decimal(hint)
        ]
    generics = {f.generic_id: f for f, _ in candidates}
    if len(generics) != 1:
        line.review_reasons.append(
            f'"{line.brand}" matches {len({f.generic_id for f, _ in records})} catalogue strengths/formulations; '
            "the exact product cannot be identified."
        )
        line.ingredients = []
        return f'"{line.brand}" is in the catalogue but is ambiguous.', True
    f = next(iter(generics.values()))
    line.ingredients = [
        ParsedIngredient(name=c.written, canonical=c.canonical, salt=c.salt, strength=c.strength)
        for c in f.components
    ]
    line.review_reasons = [r for r in line.review_reasons if not r.startswith("No active ingredient")]
    line.review_reasons.append(
        f'Ingredients taken from the catalogue record for "{line.brand}" ({f.generic_name}); they are not written on the prescription.'
    )
    if line.dosage_form is None:
        line.dosage_form, line.dosage_form_source = f.form, "from catalogue brand record"
        line.review_reasons = [r for r in line.review_reasons if r != "Dosage form not stated."]
    return f'Prescribed brand "{line.brand}" found in the catalogue.', True


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def _ingredient_out(i: ParsedIngredient) -> dict:
    return {
        "name": i.name,
        "canonical_name": i.canonical,
        "salt": i.salt,
        "strength": i.strength.display if i.strength else None,
        "strength_normalised": i.strength.canonical() if i.strength else None,
        "alias_note": i.alias_note,
        "ocr_corrected_from": i.ocr_corrected_from,
    }


def match_line(line: ParsedLine, formulations: list[CatalogueFormulation], index=None) -> dict:
    """index: approved aliases (app.aliases.AliasIndex), used after extraction for
    curated brand names and verified combination shorthand."""
    _apply_shorthand(line, index)
    brand_note, brand_in_catalogue = _apply_brand(line, formulations, index)

    buckets: dict[str, list[dict]] = {EXACT: [], DIFFERENT_STRENGTH: [], COMBINATION: [], UNCERTAIN: []}
    excluded_other_form = 0
    rx_set = frozenset(i.canonical for i in line.ingredients)
    for f in formulations:
        result = classify(line, f)
        if result is None:
            if rx_set and f.ingredient_set == rx_set:
                excluded_other_form += len(f.brands)
            continue
        category, reasons = result
        for b in f.brands:
            buckets[category].append({
                "medicine": b,
                "category": category,
                "category_label": CATEGORY_LABELS[category],
                "reasons": reasons,
                "catalogue_formulation": f.generic_name,
            })

    status = next((c for c in (EXACT, DIFFERENT_STRENGTH, COMBINATION, UNCERTAIN) if buckets[c]), NO_MATCH)
    if status != EXACT and line.ingredients:
        line.review_reasons.append("No exact catalogue match was found for this line.")

    groups = []
    for category in (EXACT, DIFFERENT_STRENGTH, COMBINATION, UNCERTAIN):
        items = buckets[category]
        if items:
            groups.append({
                "category": category,
                "label": CATEGORY_LABELS[category],
                "help": CATEGORY_HELP[category],
                "total": len(items),
                "candidates": items[: CATEGORY_LIMITS[category]],
            })

    return {
        "text": line.text,
        "detection": "structure",
        "ocr_confidence": round(line.confidence) if line.confidence is not None else None,
        "source": line.source,
        "parsed": {
            "brand": line.brand,
            "brand_in_catalogue": brand_in_catalogue,
            "brand_note": brand_note,
            "ingredients": [_ingredient_out(i) for i in line.ingredients],
            "dosage_form": LABELS.get(line.dosage_form) if line.dosage_form else None,
            "dosage_form_source": line.dosage_form_source,
            "route": LABELS.get(line.route) if line.route else None,
            "route_source": line.route_source,
            "release": LABELS.get(line.release) if line.release else None,
            "release_source": line.release_source,
        },
        "review_required": bool(line.review_reasons) or status != EXACT,
        "review_reasons": list(dict.fromkeys(line.review_reasons)),
        "status": status,
        "status_label": CATEGORY_LABELS[status],
        "excluded_other_formulations": excluded_other_form,
        "groups": groups,
    }


def _known_brand_only(text_: str, formulations: list[CatalogueFormulation], index) -> Optional[str]:
    """The brand name if a line is only a known brand plus bare numbers ("2. Accutane 20")."""
    body = LIST_MARKER_RE.sub("", text_.strip(), count=1)
    body = FORM_PREFIX_RE.sub("", INSTRUCTION_RE.sub("", body).strip()).strip()
    words = _brand_name_words(body)
    rest = body.split()[len(words):]
    if not words or any(not re.fullmatch(r"\d+(?:\.\d+)?", w) for w in rest):
        return None
    name = " ".join(words)
    if (index is not None and index.curated_brand(name)) or _brand_records(name, formulations):
        return name
    return None


def _needs_confirmation(result: dict) -> dict:
    """A possible medicine line is never shown with exact matches: they become uncertain."""
    result["detection"] = "known_brand_only"
    result["review_required"] = True
    groups = {g["category"]: g for g in result["groups"]}
    exact = groups.pop(EXACT, None)
    if exact:
        for c in exact["candidates"]:
            c["category"], c["category_label"] = UNCERTAIN, CATEGORY_LABELS[UNCERTAIN]
        uncertain = groups.get(UNCERTAIN)
        if uncertain:
            uncertain["candidates"] = exact["candidates"] + uncertain["candidates"]
            uncertain["total"] += exact["total"]
        else:
            groups[UNCERTAIN] = exact | {"category": UNCERTAIN, "label": CATEGORY_LABELS[UNCERTAIN],
                                         "help": CATEGORY_HELP[UNCERTAIN]}
    # The would-be exact records stay first, but labelled uncertain
    order = [UNCERTAIN, DIFFERENT_STRENGTH, COMBINATION] if exact else [DIFFERENT_STRENGTH, COMBINATION, UNCERTAIN]
    result["groups"] = [groups[c] for c in order if c in groups]
    result["status"] = result["groups"][0]["category"] if result["groups"] else NO_MATCH
    result["status_label"] = CATEGORY_LABELS[result["status"]]
    return result


def match_prescription(conn: Connection, lines: list[OcrLine]) -> dict:
    from .aliases import load_alias_index, ocr_vocabulary_aliases  # aliases imports this module

    formulations = load_catalogue(conn)
    # Approved aliases from the database: synonyms, and spelling / OCR variants
    # (reported as corrections, so a line using one still needs review)
    index = load_alias_index(conn)
    synonyms, corrections = ocr_vocabulary_aliases(index)
    vocab = build_vocabulary(formulations, synonyms, corrections)
    parsed, ignored = extract_prescription(lines, vocab)
    alias_index = None if index.empty else index
    results = [match_line(p, formulations, alias_index) for p in parsed]

    # After extraction: a line dropped only for lacking structure, that is just a
    # known brand name plus numbers ("2. Accutane 20"), is kept as a possible
    # medicine line for manual confirmation instead of being dropped silently.
    by_text = {l.text.strip(): l for l in lines}
    still_ignored = []
    for item in ignored:
        name = _known_brand_only(item.text, formulations, alias_index) if item.reason == NO_STRUCTURE else None
        if name is None:
            still_ignored.append(item)
            continue
        source = by_text.get(item.text) or OcrLine(item.text, None, None, "typed")
        line = parse_line(source, vocab)
        line.review_reasons.insert(0, (
            f'Possible medicine line: it has no strength unit or dosage form, so it was not read as a medicine '
            f'entry. Kept only because "{name}" is a known brand name. Confirm it is a prescribed medicine.'
        ))
        results.append(_needs_confirmation(match_line(line, formulations, alias_index)))

    order = {l.text.strip(): n for n, l in enumerate(lines)}
    results.sort(key=lambda r: order.get(r["text"].strip(), len(order)))
    return {
        "lines": results,
        "ignored_lines": [{"text": i.text, "reason": i.reason} for i in still_ignored],
        "disclaimer": DISCLAIMER,
    }
