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
# An exact catalogue match whose prescription reading still needs confirming
# (low OCR confidence, OCR-corrected text, or a possible medicine line)
UNCERTAIN = "uncertain"
NO_MATCH = "no_match"

CATEGORY_LABELS = {
    EXACT: "Exact catalogue match",
    UNCERTAIN: "Possible catalogue match — confirm the prescription reading",
    NO_MATCH: "No exact catalogue matches found",
}
CATEGORY_HELP = {
    EXACT: "Ingredient set, strength of every ingredient, dosage form, route and release type match the "
           "catalogue record. Verify the formulation; this is not a substitution recommendation.",
    UNCERTAIN: "These catalogue records are candidates only. OCR may have corrected text or failed to read "
               "one or more strengths. Confirm the medicine, every strength and formulation against the original "
               "prescription with a pharmacist; these are not substitution recommendations.",
    NO_MATCH: "No catalogue record has the same ingredients, strengths and formulation as the prescription line.",
}
CATEGORY_LIMITS = {EXACT: 12, UNCERTAIN: 12}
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


def _strength_candidate_sort_key(display: str) -> tuple:
    parsed = find_strengths(display)
    if not parsed:
        return ("zz", Decimal("0"), "")
    strength = parsed[0][2]
    return (strength.dimension, strength.value, strength.per or "")


def classify(line: ParsedLine, f: CatalogueFormulation) -> Optional[tuple[str, list[str]]]:
    """Return (category, reasons) for an exact catalogue match, or None: a record that is not an exact
    match (other strength, extra or missing ingredients, other form, route or release) is never shown."""
    rx = {i.canonical: i for i in line.ingredients}
    # 1. The complete normalised active-ingredient set must be identical
    if not rx or frozenset(rx) != f.ingredient_set:
        return None
    # 2. Every ingredient needs a stated strength equal to the catalogue strength, and no conflicting salt
    for c in f.components:
        p = rx[c.canonical]
        if p.strength is None or c.strength is None or not p.strength.same_as(c.strength):
            return None
        rx_salt, cat_salt = _salt_core(p.salt, c.canonical), _salt_core(c.salt, c.canonical)
        if rx_salt and cat_salt and rx_salt != cat_salt:
            return None
    # 3. Dosage form must be known and the same
    if line.dosage_form is None or f.form is None or line.dosage_form != f.form:
        return None
    # 4. Route must agree when both are known
    if line.route and f.route and line.route != f.route:
        return None
    # 5. Release type must agree (unstated means standard release)
    if (line.release or "standard") != f.release:
        return None

    reasons: list[str] = []
    if any(i.ocr_corrected_from for i in line.ingredients):
        reasons.append("Ingredient name was corrected from unclear OCR text.")
    if line.confidence is not None and line.confidence < 70:
        reasons.append("OCR confidence for this line is low.")
    if reasons:
        return UNCERTAIN, reasons
    return EXACT, ["Same ingredient(s), strength, dosage form, route and release type as written."]


def _missing_strength_formulations(
    line: ParsedLine, formulations: list[CatalogueFormulation]
) -> list[CatalogueFormulation]:
    """Return catalogue formulations that can be shown only as strength candidates.

    Ingredient identity/set, any strength that *was* read, dosage form, route,
    release and any explicit salt constraints must agree. A missing prescription
    strength is never filled into ParsedLine and these records are always emitted
    in the UNCERTAIN bucket.
    """
    rx = {ingredient.canonical: ingredient for ingredient in line.ingredients}
    if not rx or not any(ingredient.strength is None for ingredient in rx.values()):
        return []
    rx_set = frozenset(rx)
    out = []
    for formulation in formulations:
        if formulation.ingredient_set != rx_set or len(formulation.components) != len(rx):
            continue
        if line.dosage_form is None or formulation.form is None or line.dosage_form != formulation.form:
            continue
        if line.route and formulation.route and line.route != formulation.route:
            continue
        if (line.release or "standard") != formulation.release:
            continue
        compatible = True
        for component in formulation.components:
            prescribed = rx[component.canonical]
            if component.strength is None:
                compatible = False
                break
            if prescribed.strength is not None and not prescribed.strength.same_as(component.strength):
                compatible = False
                break
            rx_salt = _salt_core(prescribed.salt, component.canonical)
            cat_salt = _salt_core(component.salt, component.canonical)
            if rx_salt and cat_salt and rx_salt != cat_salt:
                compatible = False
                break
        if compatible:
            out.append(formulation)
    return out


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
        "name": i.name,  # text as read (OCR or typed), kept for traceability
        "display_name": i.display_name or i.name,
        "canonical_name": i.canonical,
        "salt": i.salt,
        "strength": i.strength.display if i.strength else None,
        "strength_normalised": i.strength.canonical() if i.strength else None,
        "alias_note": i.alias_note,
        "ocr_corrected_from": i.ocr_corrected_from,
        "possible_strengths": list(i.possible_strengths),
    }


def match_line(line: ParsedLine, formulations: list[CatalogueFormulation], index=None) -> dict:
    """Match strictly; missing-strength catalogue formulations are candidates only."""
    _apply_shorthand(line, index)
    brand_note, brand_in_catalogue = _apply_brand(line, formulations, index)

    buckets: dict[str, list[dict]] = {EXACT: [], UNCERTAIN: []}
    excluded = 0
    rx_set = frozenset(i.canonical for i in line.ingredients)
    for f in formulations:
        result = classify(line, f)
        if result is None:
            if rx_set & f.ingredient_set:
                excluded += len(f.brands)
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

    missing_strength_candidates = _missing_strength_formulations(line, formulations) if not buckets[EXACT] else []
    for f in missing_strength_candidates:
        reason = [
            "Candidate only: the prescription strength was not reliably read. "
            "This catalogue strength is not confirmed as the prescribed strength."
        ]
        for b in f.brands:
            buckets[UNCERTAIN].append({
                "medicine": b,
                "category": UNCERTAIN,
                "category_label": CATEGORY_LABELS[UNCERTAIN],
                "reasons": reason,
                "catalogue_formulation": f.generic_name,
                "candidate_type": "missing_strength",
            })

    # Expose the possible strengths from compatible catalogue formulations as
    # candidate values, not as parsed/confirmed prescription values.
    for ingredient in line.ingredients:
        if ingredient.strength is not None:
            continue
        options = sorted({
            component.strength.display
            for formulation in missing_strength_candidates
            for component in formulation.components
            if component.canonical == ingredient.canonical and component.strength is not None
        }, key=_strength_candidate_sort_key)
        setattr(ingredient, "possible_strengths", options)

    status = next((c for c in (EXACT, UNCERTAIN) if buckets[c]), NO_MATCH)
    if status == NO_MATCH and line.ingredients:
        line.review_reasons.append("No exact catalogue match was found for this line.")
    elif missing_strength_candidates:
        line.review_reasons.append(
            "Catalogue formulations are shown only as possible strength candidates because the prescription strength was not read. Confirm the prescribed strength from the original image."
        )

    groups = []
    for category in (EXACT, UNCERTAIN):
        items = buckets[category]
        if items:
            is_missing_strength_group = category == UNCERTAIN and any(
                item.get("candidate_type") == "missing_strength" for item in items
            )
            groups.append({
                "category": category,
                "label": "Possible catalogue formulations — confirm strength" if is_missing_strength_group else CATEGORY_LABELS[category],
                "help": (
                    "These formulations share the identified ingredient(s) and dosage form. Their strengths come from the catalogue only; no strength has been inferred from the prescription. Check the original prescription."
                    if is_missing_strength_group else CATEGORY_HELP[category]
                ),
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
        "excluded_non_exact": excluded,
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
    """A possible medicine line is never shown as exact: its exact matches need confirmation."""
    result["detection"] = "known_brand_only"
    result["review_required"] = True
    candidates, total = [], 0
    for g in result["groups"]:
        for c in g["candidates"]:
            c["category"], c["category_label"] = UNCERTAIN, CATEGORY_LABELS[UNCERTAIN]
        candidates += g["candidates"]
        total += g["total"]
    result["groups"] = [{
        "category": UNCERTAIN, "label": CATEGORY_LABELS[UNCERTAIN], "help": CATEGORY_HELP[UNCERTAIN],
        "total": total, "candidates": candidates[: CATEGORY_LIMITS[UNCERTAIN]],
    }] if candidates else []
    result["status"] = UNCERTAIN if candidates else NO_MATCH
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
