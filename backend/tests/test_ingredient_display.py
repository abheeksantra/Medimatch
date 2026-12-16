"""Canonical ingredient display for OCR-corrected prescription text.

The parser shows the identified ingredient name (``display_name``) while the
original reading stays in ``name`` / ``ocr_corrected_from`` for traceability.
Display changes must not affect matching: an OCR-corrected line is never an
exact match, and an unread strength is never filled in.

The API tests use the local PostgreSQL catalogue read-only, like the other
prescription tests.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.rx_parser import OcrLine, Vocabulary, parse_line

# OCR line read by the in-browser Tesseract from the CityCare prescription image.
CETIRIZINE_OCR = "0 Cetirvizine (Bes — | tab a night x = cla"


@pytest.fixture(scope="module")
def vocab():
    return Vocabulary.build(
        ["cetirizine", "pantoprazole", "azithromycin", "acetaminophen"],
        synonyms={"paracetamol": "acetaminophen"},
    )


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def match(client, text, **extra):
    res = client.post("/api/prescription/match", json={"text": text, **extra})
    assert res.status_code == 200, res.text
    return res.json()


def test_fuzzy_ocr_correction_displays_canonical_name_and_keeps_reading(vocab):
    line = parse_line(OcrLine(CETIRIZINE_OCR, confidence=61), vocab)
    ing = line.ingredients[0]
    assert ing.display_name == "Cetirizine"
    assert ing.name == "Cetirvizine"            # original OCR reading, unchanged
    assert ing.ocr_corrected_from == "cetirvizine"
    assert ing.canonical == "cetirizine"
    assert ing.strength is None                 # unread strength is not filled in
    assert line.text == CETIRIZINE_OCR          # raw OCR line is not overwritten
    assert "Strength not found for: Cetirizine." in line.review_reasons
    assert any('OCR text "cetirvizine" was read as cetirizine' in r for r in line.review_reasons)


def test_split_word_correction_displays_joined_name(vocab):
    line = parse_line(OcrLine("2) Panto prazole to ed __ | tab before breakfast", confidence=69), vocab)
    ing = line.ingredients[0]
    assert ing.display_name == "Pantoprazole"
    assert ing.name == "Panto prazole"
    assert ing.ocr_corrected_from == "panto prazole"


def test_fuzzy_correction_keeps_the_prescribers_ingredient_name(vocab):
    # A misread synonym is shown as the synonym, not swapped for the catalogue's name.
    line = parse_line(OcrLine("4) Paracetamal 650 mg tablet", confidence=80), vocab)
    ing = line.ingredients[0]
    assert ing.display_name == "Paracetamol"
    assert ing.name == "Paracetamal"
    assert ing.canonical == "acetaminophen"


@pytest.mark.parametrize("text, written", [
    ("1) Cetirizine 10 mg tablet", "Cetirizine"),
    ("2) Pantoprazole 40 mg tablet", "Pantoprazole"),
    ("4) Paracetamol 650 mg tablet", "Paracetamol"),
])
def test_cleanly_read_names_are_shown_as_written(vocab, text, written):
    ing = parse_line(OcrLine(text, confidence=95), vocab).ingredients[0]
    assert ing.display_name == ing.name == written
    assert ing.ocr_corrected_from is None


def test_unidentified_text_gets_no_display_name(vocab):
    line = parse_line(OcrLine("3) Artin women 500 mt | tab once daily x 3 days", confidence=63), vocab)
    assert line.ingredients == []               # nothing is guessed for Azithromycin


def test_api_returns_display_name_and_raw_reading_without_changing_status(client):
    body = match(client, CETIRIZINE_OCR, ocr_lines=[{"text": CETIRIZINE_OCR, "confidence": 61}])
    line = body["lines"][0]
    ing = line["parsed"]["ingredients"][0]
    assert ing["display_name"] == "Cetirizine"
    assert ing["name"] == "Cetirvizine"
    assert ing["ocr_corrected_from"] == "cetirvizine"
    assert ing["strength"] is None
    assert line["text"] == CETIRIZINE_OCR and line["source"] == "ocr"
    assert line["status"] == "uncertain"        # corrected OCR is never an exact match
    assert all(g["category"] != "exact" for g in line["groups"])


def test_api_clean_reading_display_name_equals_written_name(client):
    line = match(client, "Paracetamol 650 mg tablet")["lines"][0]
    ing = line["parsed"]["ingredients"][0]
    assert ing["display_name"] == ing["name"] == "Paracetamol"
    assert ing["ocr_corrected_from"] is None


def test_api_manually_corrected_line_stays_marked_as_edited(client):
    # The user replaced the OCR reading of line 3; the edited line must stay distinguishable.
    ocr = "3) Artin women 500 mt | tab once daily x 3 days"
    edited = "3) Azithromycin 500 mg | tab once daily x 3 days"
    body = match(client, f"{CETIRIZINE_OCR}\n{edited}", ocr_lines=[
        {"text": CETIRIZINE_OCR, "confidence": 61},
        {"text": ocr, "confidence": 63},
    ])
    by_text = {line["text"]: line for line in body["lines"]}
    assert by_text[CETIRIZINE_OCR]["source"] == "ocr"
    assert by_text[CETIRIZINE_OCR]["ocr_confidence"] == 61
    assert by_text[edited]["source"] == "edited"
    assert by_text[edited]["ocr_confidence"] is None
    assert by_text[edited]["parsed"]["ingredients"][0]["display_name"] == "Azithromycin"
