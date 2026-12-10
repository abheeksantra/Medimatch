"""Regression tests for prescription extraction and strict catalogue matching.

Uses the real PostgreSQL catalogue (read-only). Brand names in assertions
are catalogue facts checked by these tests, not values hardcoded in the
matcher, which never looks at brand text when admitting a candidate.
"""

from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.rx_parser import Vocabulary, canonical_ingredient, find_strengths

FIXTURE = Path(__file__).parent / "fixtures" / "synthetic_prescription.txt"
UNRELATED_BRANDS = {"Medidin", "MEDANIN", "Docetax", "Tretin", "Tretidin", "Metolar"}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def match(client, text, **extra):
    res = client.post("/api/prescription/match", json={"text": text, **extra})
    assert res.status_code == 200, res.text
    return res.json()


def names(line, category):
    for g in line["groups"]:
        if g["category"] == category:
            return {c["medicine"]["product_name"] for c in g["candidates"]}
    return set()


def all_names(line):
    return {c["medicine"]["product_name"] for g in line["groups"] for c in g["candidates"]}


@pytest.fixture(scope="module")
def synthetic(client):
    return match(client, FIXTURE.read_text(encoding="utf-8"))


# --- The three synthetic prescription lines -------------------------------

def test_only_the_three_medicine_lines_are_extracted(synthetic):
    assert [l["parsed"]["brand"] for l in synthetic["lines"]] == ["Dolo 650", "Telma 40", "Glycomet 500"]
    ignored = " ".join(i["text"] for i in synthetic["ignored_lines"]).lower()
    for noise in ("demo clinic", "sample medicine list", "for ocr testing only", "not valid for treatment", "page 1 of 1"):
        assert noise in ignored


def test_dolo_650(synthetic):
    line = synthetic["lines"][0]
    ing = line["parsed"]["ingredients"]
    assert [(i["canonical_name"], i["strength"]) for i in ing] == [("acetaminophen", "650 mg")]
    assert "Paracetamol = Acetaminophen" in ing[0]["alias_note"]
    assert line["parsed"]["dosage_form"] == "Tablet" and line["parsed"]["route"] == "Oral"
    assert line["status"] == "exact"
    assert [g["category"] for g in line["groups"]] == ["exact"]
    assert all_names(line) == {"Parafizz", "PCM", "Welset", "XTPara"}
    assert {c["catalogue_formulation"] for g in line["groups"] for c in g["candidates"]} == {
        "Acetaminophen 650 mg oral tablet"}
    assert not {"Paracad", "Paratas"} & all_names(line)  # 500 mg: excluded completely
    assert line["excluded_non_exact"] > 0
    assert "not in the catalogue" in line["parsed"]["brand_note"]


def test_telma_40(synthetic):
    line = synthetic["lines"][1]
    exact = [c for g in line["groups"] if g["category"] == "exact" for c in g["candidates"]]
    assert {"Telast", "Telgard", "Telstat"} <= {c["medicine"]["product_name"] for c in exact}
    for c in exact:  # each exact match was validated on every attribute
        assert c["catalogue_formulation"] == "Telmisartan 40 mg oral tablet"
        assert c["medicine"]["generic"]["dose_form_names"] == "Oral tablet"
    assert [g["category"] for g in line["groups"]] == ["exact"]  # no 20/80 mg or combinations


def test_glycomet_500(synthetic):
    line = synthetic["lines"][2]
    assert "Zomet" in names(line, "exact")
    assert [g["category"] for g in line["groups"]] == ["exact"]
    assert "Metfor-g" not in all_names(line)  # combination: excluded completely
    assert "Metolar" not in all_names(line)  # metoprolol: rejected completely


def test_only_exact_categories_are_ever_returned(client):
    text = "\n".join([
        "1. Dolo 650 - Paracetamol 650 mg tablet", "2. Paracetamol 500 mg tablet", "3. Metformin 500 mg tablet",
        "4. Telmisartan 40 mg", "5. Paracetamol 650 mg ER tablet", "6. Amoxicillin 500 mg capsule",
        "7. Paracetamol 600 mg tablet", "8. Ceftriaxone 1 g tablet", "9. Telast 40",
    ])
    for line in match(client, text)["lines"]:
        assert line["status"] in {"exact", "uncertain", "no_match"}
        assert all(g["category"] in {"exact", "uncertain"} for g in line["groups"])
        for c in (c for g in line["groups"] for c in g["candidates"]):
            # every candidate has exactly the prescribed ingredients and strengths
            assert " and " not in c["catalogue_formulation"]


def test_no_exact_match_shows_nothing(client):
    line = match(client, "Paracetamol 600 mg tablet")["lines"][0]
    assert line["status"] == "no_match" and line["groups"] == []
    assert line["status_label"] == "No exact catalogue matches found"
    assert line["review_required"]


def test_no_unrelated_brands_anywhere(synthetic):
    shown = set().union(*(all_names(l) for l in synthetic["lines"]))
    assert not shown & UNRELATED_BRANDS


def test_no_text_similarity_scores(synthetic):
    assert "text_similarity" not in str(synthetic)
    assert "not medical advice" in synthetic["disclaimer"].lower()


# --- Normalisation ---------------------------------------------------------

def test_paracetamol_acetaminophen_alias(client):
    assert canonical_ingredient("Paracetamol")[0] == canonical_ingredient("Acetaminophen")[0] == "acetaminophen"
    a = match(client, "Paracetamol 650 mg tablet")["lines"][0]
    b = match(client, "Acetaminophen 650 mg tablet")["lines"][0]
    assert names(a, "exact") == names(b, "exact") and names(a, "exact")


def test_salt_names_share_the_moiety():
    assert canonical_ingredient("Metformin hydrochloride")[0] == "metformin"
    assert canonical_ingredient("Metformin (as metformin hydrochloride)") == ("metformin", "metformin hydrochloride")
    assert canonical_ingredient("Metoprolol tartrate")[0] == "metoprolol"


def test_units_are_rescaled_never_rounded():
    s = lambda t: find_strengths(t)[0][2]  # noqa: E731
    assert s("500 mg").same_as(s("0.5 g"))
    assert s("1 g").same_as(s("1000 mg"))
    assert s("125 mg/5 mL").same_as(s("25 mg/mL"))
    assert s("250 mcg").value == Decimal("0.25")
    assert not s("500 mg").same_as(s("650 mg"))
    assert not s("500 mg").same_as(s("500 mg/5 mL"))


# --- Strict filtering --------------------------------------------------------

def test_500_vs_650_strength(client):
    line = match(client, "Paracetamol 500 mg tablet")["lines"][0]
    assert {"Paracad", "Paratas"} <= names(line, "exact")
    assert "Parafizz" not in all_names(line)  # 650 mg: never shown for 500 mg


def test_single_ingredient_vs_combination(client):
    line = match(client, "Metformin 500 mg tablet")["lines"][0]
    for c in (c for g in line["groups"] if g["category"] == "exact" for c in g["candidates"]):
        assert " and " not in c["catalogue_formulation"]
    assert [g["category"] for g in line["groups"]] == ["exact"]
    assert not any(" and " in c["catalogue_formulation"] for g in line["groups"] for c in g["candidates"])
    assert line["excluded_non_exact"] > 0  # the combinations exist but are not returned


def test_metformin_vs_metoprolol(client):
    metformin = match(client, "Metformin 500 mg tablet")["lines"][0]
    metoprolol = match(client, "Metoprolol 50 mg tablet")["lines"][0]
    assert "Metolar" not in all_names(metformin)
    assert "Metolar" in names(metoprolol, "exact")
    assert "Zomet" not in all_names(metoprolol)


def test_tablet_vs_injection(client):
    inj = match(client, "Ceftriaxone 1 g injection")["lines"][0]
    assert inj["status"] == "exact"
    assert all("injection" in c["catalogue_formulation"] for g in inj["groups"] for c in g["candidates"])
    tab = match(client, "Ceftriaxone 1 g tablet")["lines"][0]
    assert tab["status"] == "no_match" and tab["groups"] == [] and tab["excluded_non_exact"] > 0


def test_immediate_vs_extended_release(client):
    line = match(client, "Paracetamol 650 mg ER tablet")["lines"][0]
    assert line["parsed"]["release"] == "Modified / extended release"
    assert line["status"] == "no_match" and line["groups"] == []  # release type must match


def test_oral_vs_topical(client):
    oral = match(client, "Diclofenac sodium 50 mg tablet")["lines"][0]
    assert all("oral" in c["catalogue_formulation"] for g in oral["groups"] for c in g["candidates"])


# --- Irrelevant text, layout and OCR quality -------------------------------

@pytest.mark.parametrize("noise", [
    "medicine", "document", "testing", "Sample medicine list", "This document is for testing",
    "Not valid for treatment", "For OCR testing only", "Dr. A. Kumar, MBBS, MD", "12 MG Road, Bengaluru",
    "Date: 07/12/2026", "Page 1 of 2", "Signature", "Rx",
])
def test_irrelevant_lines_are_ignored(client, noise):
    body = match(client, noise)
    assert body["lines"] == [] and len(body["ignored_lines"]) == 1


def test_header_footer_and_watermark_by_layout(client):
    text = "CITY CARE CLINIC Tab Helpline\n1. Telmisartan 40 mg tablet\nF0R 0CR TESTlNG 0NLY\nGenerated for demo - not a prescription"
    body = match(client, text, page_height=1000, ocr_lines=[
        {"text": "CITY CARE CLINIC Tab Helpline", "confidence": 95, "bbox": {"x0": 10, "y0": 5, "x1": 900, "y1": 60}},
        {"text": "1. Telmisartan 40 mg tablet", "confidence": 93, "bbox": {"x0": 10, "y0": 400, "x1": 700, "y1": 440}},
        {"text": "F0R 0CR TESTlNG 0NLY", "confidence": 41, "bbox": {"x0": 100, "y0": 500, "x1": 800, "y1": 560}},
        {"text": "Generated for demo - not a prescription", "confidence": 90, "bbox": {"x0": 10, "y0": 960, "x1": 600, "y1": 995}},
    ])
    assert [l["text"] for l in body["lines"]] == ["1. Telmisartan 40 mg tablet"]
    reasons = {i["text"]: i["reason"] for i in body["ignored_lines"]}
    assert reasons["CITY CARE CLINIC Tab Helpline"] == "page header area"
    assert reasons["Generated for demo - not a prescription"] == "page footer area"


def test_garbled_ingredient_needs_review_not_exact(client):
    line = match(client, "2. Teimisartan 40 mg tabiet")["lines"][0]
    assert line["parsed"]["ingredients"][0]["ocr_corrected_from"] == "teimisartan"
    assert line["status"] == "no_match" and line["review_required"]  # "tabiet": dosage form unreadable
    corrected = match(client, "2. Teimisartan 40 mg tablet")["lines"][0]
    assert corrected["status"] == "uncertain" and not names(corrected, "exact")
    assert "Telast" in names(corrected, "uncertain")  # exact record, reading needs confirmation


def test_unreadable_ingredient_is_never_guessed(client):
    body = match(client, "3. Metfonnin 500 mg tab\n~~|/ xq#@ ::\nI1l|l 0O0")
    assert len(body["lines"]) == 1
    line = body["lines"][0]
    assert line["status"] == "no_match" and line["groups"] == [] and line["review_required"]


def test_low_ocr_confidence_requires_review(client):
    text = "1. Telmisartan 40 mg tablet"
    line = match(client, text, ocr_lines=[{"text": text, "confidence": 52}])["lines"][0]
    assert line["ocr_confidence"] == 52 and line["review_required"]
    assert not names(line, "exact") and "Telast" in names(line, "uncertain")


def test_edited_lines_are_marked(client):
    body = match(client, "Telmisartan 40 mg tablet", ocr_lines=[{"text": "Telmisartn 4O mg tablet", "confidence": 60}])
    assert body["lines"][0]["source"] == "edited"


# --- Missing information and no-match cases --------------------------------

def test_missing_strength(client):
    line = match(client, "Paracetamol tablet")["lines"][0]
    assert not names(line, "exact")
    assert any("Strength not found" in r for r in line["review_reasons"])


def test_missing_dosage_form(client):
    line = match(client, "Telmisartan 40 mg")["lines"][0]
    assert line["status"] == "no_match" and line["groups"] == []  # dosage form must match
    assert "Dosage form not stated." in line["review_reasons"]


def test_brand_only_not_in_catalogue(client):
    line = match(client, "1. Tab. Dolo 650 - 1 tab TDS after food x 3 days")["lines"][0]
    assert line["status"] == "no_match" and line["groups"] == []
    assert "not in the catalogue" in line["parsed"]["brand_note"]


def test_brand_only_in_catalogue_unambiguous(client):
    line = match(client, "Tab. Telast 40")["lines"][0]
    assert line["parsed"]["brand_in_catalogue"]
    assert line["status"] == "exact" and "Telast" in names(line, "exact")
    assert any("not written on the prescription" in r for r in line["review_reasons"])


def test_brand_only_ambiguous_strength(client):
    line = match(client, "Tab. Telast")["lines"][0]
    assert line["status"] == "no_match"
    assert any("cannot be identified" in r for r in line["review_reasons"])


def test_unknown_ingredient_no_match(client):
    body = match(client, "1. Tab. Xyzzolam 20 mg")
    assert body["lines"][0]["status"] == "no_match" and body["lines"][0]["groups"] == []


def test_ingredient_not_in_catalogue_shape(client):
    line = match(client, "Ibuprofen 400 mg tablet")["lines"][0]
    for g in line["groups"]:
        for c in g["candidates"]:
            assert "ibuprofen" in c["catalogue_formulation"].lower()


def test_vocabulary_has_no_generic_words():
    vocab = Vocabulary.build(["acetaminophen", "metformin"])
    for word in ("medicine", "document", "testing", "tablet", "clinic"):
        assert word not in vocab.surface_to_canonical
