"""Regression tests for OCR text seen in the supplied CityCare prescription.

These tests exercise parsing/matching without a database. Catalogue formulations
are small in-memory examples; they do not modify or fabricate production data.
"""

from decimal import Decimal

from app.rx_parser import (
    LIST_MARKER_RE,
    OcrLine,
    Vocabulary,
    extract_prescription,
    find_ingredients,
    find_strengths,
    is_medicine_line,
    parse_line,
)
from app.rx_matcher import (
    CatalogueComponent,
    CatalogueFormulation,
    UNCERTAIN,
    match_line,
)


def test_ocr_list_markers_only_strip_at_the_start():
    for value in ("0 Cetirizine 10 mg tablet", "O Cetirizine 10 mg tablet", "l) Cetirizine 10 mg tablet", "|) Cetirizine 10 mg tablet", "[ Cetirizine 10 mg tablet", "') Cetirizine 10 mg tablet"):
        assert LIST_MARKER_RE.sub("", value, count=1).startswith("Cetirizine")
    assert LIST_MARKER_RE.sub("", "Omez 20 mg tablet", count=1) == "Omez 20 mg tablet"
    assert LIST_MARKER_RE.sub("", "650 mg paracetamol", count=1) == "650 mg paracetamol"


def _vocabulary():
    return Vocabulary.build(
        {"cetirizine", "pantoprazole", "azithromycin", "acetaminophen"},
        synonyms={"paracetamol": "acetaminophen"},
    )


def _formulation(name, ingredient, strength, generic_id, product):
    strength_obj = find_strengths(strength)[0][2]
    return CatalogueFormulation(
        generic_id=generic_id,
        generic_name=name,
        components=[CatalogueComponent(ingredient, None, strength_obj, ingredient.capitalize())],
        form="tablet",
        route="oral",
        release="standard",
        brands=[{"id": generic_id + "-brand", "product_name": product}],
    )


def test_citycare_raw_ocr_lines_are_retained_as_prescription_entries():
    vocab = _vocabulary()
    raw_lines = [
        "') Cetirizine loon — | tab ot night x Tea",
        "2) Panto prazole 40 me — | tab before breakfast x 7 days",
        "3) Aizithvomecin 500 m4 — | tab once daily x 3 dows",
        "4) Paracetamol 650 tee — | tab sos for fever (max 3/day)",
        "5) Saline Nasal ee — 2 sprays in each nostril",
    ]
    parsed, ignored = extract_prescription([OcrLine(x, confidence=60) for x in raw_lines], vocab)
    assert len(parsed) == 5
    assert not ignored
    assert parsed[0].ingredients[0].canonical == "cetirizine"
    assert parsed[0].ingredients[0].strength is None
    assert parsed[1].ingredients[0].canonical == "pantoprazole"
    assert parsed[1].ingredients[0].ocr_corrected_from == "panto prazole"
    assert parsed[1].ingredients[0].strength is None
    # The OCR reading is too far from Azithromycin to auto-correct safely.
    assert parsed[2].ingredients == []
    assert "Aizithvomecin" in (parsed[2].brand or "")
    assert any("could not be identified confidently" in r for r in parsed[2].review_reasons)
    assert parsed[3].ingredients[0].canonical == "acetaminophen"
    assert parsed[3].ingredients[0].strength is None
    assert parsed[4].dosage_form == "nasal_preparation"
    assert parsed[4].route == "nasal"
    assert parsed[4].ingredients == []


def test_split_pantoprazole_is_corrected_and_requires_confirmation():
    vocab = _vocabulary()
    mentions = find_ingredients("Panto prazole 40 me", vocab)
    assert len(mentions) == 1
    assert mentions[0].canonical == "pantoprazole"
    assert mentions[0].fuzzy_from == "panto prazole"


def test_missing_strength_shows_catalogue_candidates_but_does_not_fill_strength():
    vocab = _vocabulary()
    line = parse_line(OcrLine("0 Cetirizine loon — | tab at night x Tea", confidence=62), vocab)
    f10 = _formulation("Cetirizine 10 mg oral tablet", "cetirizine", "10 mg", "cet-10", "Cetirizine 10")
    f5 = _formulation("Cetirizine 5 mg oral tablet", "cetirizine", "5 mg", "cet-5", "Cetirizine 5")

    result = match_line(line, [f10, f5])
    assert result["status"] == UNCERTAIN
    assert result["parsed"]["ingredients"][0]["strength"] is None
    assert result["parsed"]["ingredients"][0]["possible_strengths"] == ["5 mg", "10 mg"]
    assert result["groups"][0]["category"] == UNCERTAIN
    assert result["groups"][0]["label"] == "Possible catalogue formulations — confirm strength"
    assert all(c.get("candidate_type") == "missing_strength" for c in result["groups"][0]["candidates"])


def test_missing_strength_candidate_respects_formulation_and_existing_strengths():
    vocab = _vocabulary()
    line = parse_line(OcrLine("2) Panto prazole 40 me — | tab before breakfast x 7 days", confidence=62), vocab)
    p40 = _formulation("Pantoprazole 40 mg oral tablet", "pantoprazole", "40 mg", "pan-40", "Pantoprazole 40")
    p20 = _formulation("Pantoprazole 20 mg oral tablet", "pantoprazole", "20 mg", "pan-20", "Pantoprazole 20")
    # Both catalogue strengths can be shown only as candidates because the OCR unit is unreadable.
    result = match_line(line, [p40, p20])
    assert result["status"] == UNCERTAIN
    assert result["parsed"]["ingredients"][0]["strength"] is None
    assert result["parsed"]["ingredients"][0]["possible_strengths"] == ["20 mg", "40 mg"]


def test_unknown_ingredient_with_number_and_dosage_form_is_retained_not_guessed():
    vocab = _vocabulary()
    line = OcrLine("3) Aizithvomecin 500 m4 — | tab once daily x 3 days", confidence=60)
    ok, _ = is_medicine_line(line, vocab)
    assert ok
    parsed = parse_line(line, vocab)
    assert parsed.ingredients == []
    assert "Aizithvomecin" in (parsed.brand or "")
    assert "tab" not in (parsed.brand or "").lower()
    assert any("Edit this line" in reason for reason in parsed.review_reasons)

    # The earlier Tesseract.js read was even less certain; this must not be
    # silently turned into Azithromycin either.
    artin = OcrLine("3) Artin women 500 mt — | tab once daily x 3 days", confidence=50)
    artin_parsed = parse_line(artin, vocab)
    assert artin_parsed.ingredients == []
    assert "Artin women" in (artin_parsed.brand or "")
    assert any("Edit this line" in reason for reason in artin_parsed.review_reasons)


def test_salinenasal_entry_is_kept_without_inventing_catalogue_product():
    vocab = _vocabulary()
    line = OcrLine("5) Saline Nasal ee — 2 sprays in each nostril", confidence=73)
    ok, _ = is_medicine_line(line, vocab)
    assert ok
    parsed = parse_line(line, vocab)
    assert parsed.dosage_form == "nasal_preparation"
    assert parsed.route == "nasal"
    assert parsed.ingredients == []
    assert any("no corresponding catalogue product" in r for r in parsed.review_reasons)


def test_numbered_brand_with_form_prefix_keeps_brand_name():
    # "Tab." before the brand is a form prefix, not a trailing dosing instruction.
    vocab = Vocabulary.build(["acetaminophen"], synonyms={"paracetamol": "acetaminophen"})
    line = parse_line(OcrLine("1. Tab. Dolo 650 - 1 tab TDS after food x 3 days"), vocab)
    assert line.brand == "Dolo 650"
    line = parse_line(OcrLine("3) Artin women 500 mt | tab once daily x 3 days", confidence=50), vocab)
    assert line.brand and line.brand.startswith("Artin women")
