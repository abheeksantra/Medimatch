"""Regression tests: OCR brand aliases, brand ranking, live-search strengths,
and verified combination-strength shorthand. Data changes are rolled back."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import aliases as al
from app.database import get_engine
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def rx(client, text_, confidence=None):
    payload = {"text": text_}
    if confidence is not None:
        payload["ocr_lines"] = [{"text": text_, "confidence": confidence}]
    body = client.post("/api/prescription/match", json=payload).json()
    assert len(body["lines"]) == 1, body
    return body["lines"][0]


def names(line, category):
    return {c["medicine"]["product_name"] for g in line["groups"] if g["category"] == category for c in g["candidates"]}


def search(client, q, **params):
    res = client.get("/api/medicines", params={"q": q, "page_size": 50, **params})
    assert res.status_code == 200, res.text
    return res.json()


# --- 1. Prescription OCR uses approved brand aliases ------------------------

def test_ocr_brand_alias_resolves_ingredient_and_strength(client):
    line = rx(client, "1. Accutane 20 mg capsule")
    assert [(i["canonical_name"], i["strength"]) for i in line["parsed"]["ingredients"]] == [("isotretinoin", "20 mg")]
    assert line["parsed"]["brand"] == "Accutane" and not line["parsed"]["brand_in_catalogue"]
    assert names(line, "exact") == {"ISOTROIN", "Sotret", "Tretiva", "Eunozit"}
    assert "Accutane" not in str([c["medicine"]["product_name"] for g in line["groups"] for c in g["candidates"]])
    assert line["review_required"]
    assert any("approved brand alias" in r for r in line["review_reasons"])


def test_ocr_brand_alias_keeps_low_confidence_review(client):
    line = rx(client, "1. Accutane 20 mg capsule", confidence=55)
    assert line["status"] == "uncertain" and not names(line, "exact")
    assert any("Low OCR confidence" in r for r in line["review_reasons"])


def test_ocr_brand_alias_does_not_change_strength(client):
    line = rx(client, "1. Accutane 10 mg capsule")
    assert line["status"] == "no_match" and line["groups"] == []


def test_ocr_brand_alias_cross_checks_written_ingredient(client):
    ok = rx(client, "1. Accutane - Isotretinoin 20 mg capsule")
    assert ok["status"] == "exact"
    clash = rx(client, "1. Accutane - Metformin 500 mg tablet")
    assert any("differs from the ingredients written" in r for r in clash["review_reasons"])


def test_ocr_pending_brand_alias_is_not_used(client):
    line = rx(client, "1. Tylenol 500 mg tablet")
    assert line["status"] == "no_match" and line["parsed"]["ingredients"] == []


def test_ocr_extraction_unchanged_for_three_test_lines(client):
    from pathlib import Path
    fixture = Path(__file__).parent / "fixtures" / "synthetic_prescription.txt"
    body = client.post("/api/prescription/match", json={"text": fixture.read_text(encoding="utf-8")}).json()
    assert [l["parsed"]["brand"] for l in body["lines"]] == ["Dolo 650", "Telma 40", "Glycomet 500"]
    assert [l["status"] for l in body["lines"]] == ["exact", "exact", "exact"]


# --- 2. Ranking: exact brand first, no unrelated substrings ------------------

def test_exact_brand_ranks_first_and_excludes_substring_names(client):
    body = search(client, "Telast")
    products = [m["product_name"] for m in body["medicines"]]
    assert products and products[0] == "Telast"
    assert "Montelast" not in products
    assert {m["name_match"] for m in body["medicines"] if m["product_name"] == "Telast"} == {"exact_brand"}


def test_related_brand_names_follow_the_exact_brand():
    with get_engine().connect() as conn:
        family = conn.execute(text(
            """SELECT a.product_name, b.product_name FROM products a JOIN products b
               ON lower(b.product_name) LIKE lower(a.product_name) || ' %' LIMIT 1""")).first()
    if family is None:
        pytest.skip("no brand family in the catalogue")
    base, related = family
    with TestClient(app) as c:
        meds = search(c, base)["medicines"]
    kinds = [m["name_match"] for m in meds]
    assert kinds == sorted(kinds, key=lambda k: k != "exact_brand")  # exact first
    assert any(m["product_name"] == related and m["name_match"] == "related_brand" for m in meds)


def test_partial_brand_typing_prefers_word_starts(client):
    products = [m["product_name"] for m in search(client, "telas")["medicines"]]
    assert products.index("Telast") < products.index("Montelast")


def test_comparison_groups_brand_filter(client):
    body = client.get("/api/medicine-comparison-groups", params={"q": "Telast"}).json()
    assert body["groups"] and all(any(b["product_name"] == "Telast" for b in g["brands"]) for g in body["groups"])


# --- 3. Live search with an incomplete strength ------------------------------

def test_incomplete_strength_while_typing(client):
    body = search(client, "Telmisartan 4", partial="true")
    assert body["query_interpretation"]["partial_strength"] == "4"
    assert {m["generic"]["name"] for m in body["medicines"]} == {"Telmisartan 40 mg oral tablet"}


def test_incomplete_strength_does_not_broaden(client):
    for q in ("Telmisartan 4", "Telmisartan 8"):
        gens = {m["generic"]["name"] for m in search(client, q, partial="true")["medicines"]}
        assert "Telmisartan 20 mg oral tablet" not in gens and all(" and " not in g for g in gens)


def test_unfinished_unit_and_denominator(client):
    unit = search(client, "Telmisartan 40 m", partial="true")
    assert {m["generic"]["name"] for m in unit["medicines"]} == {"Telmisartan 40 mg oral tablet"}
    assert "m" not in unit["query_interpretation"]["literal_terms"]
    per = search(client, "Paracetamol 125 mg/", partial="true")
    assert per["pagination"]["total"] > 0
    assert all("125 mg/5 mL" in m["generic"]["name"] for m in per["medicines"])


def test_no_strength_yet_says_keep_typing(client):
    body = search(client, "Telmisartan 5", partial="true")
    assert body["pagination"]["total"] == 0
    assert any("keep typing" in n for n in body["query_interpretation"]["notes"])


def test_submitted_search_stays_exact(client):
    body = search(client, "Telmisartan 4")  # not partial: the user pressed Search
    assert body["pagination"]["total"] == 0 and body["query_interpretation"]["partial_strength"] is None


# --- 4. Verified combination-strength shorthand ------------------------------

def test_verified_shorthand_in_search(client):
    for q in ("amoxicillin clavulanic acid 625 mg", "amoxycillin clavulanate 625"):
        body = search(client, q)
        gens = {m["generic"]["name"] for m in body["medicines"]}
        assert gens == {"Amoxicillin 500 mg and clavulanic acid (as clavulanate potassium) 125 mg oral tablet"}
        assert body["query_interpretation"]["shorthand"]["components"] == ["Amoxicillin 500 mg", "Clavulanic acid 125 mg"]


def test_shorthand_in_comparison_groups(client):
    body = client.get("/api/medicine-comparison-groups", params={"q": "amoxicillin clavulanic acid 625 mg"}).json()
    assert len(body["groups"]) == 1


def test_unverified_or_pending_shorthand_is_not_guessed(client):
    for q in ("amoxicillin clavulanic acid 375 mg", "amoxicillin clavulanic acid 750 mg", "amoxicillin 625 mg"):
        body = search(client, q)
        assert body["pagination"]["total"] == 0 and body["query_interpretation"]["shorthand"] is None


def test_verified_shorthand_in_prescription(client):
    line = rx(client, "1. Amoxicillin + Clavulanic acid 625 mg tablet")
    assert [(i["canonical_name"], i["strength"]) for i in line["parsed"]["ingredients"]] == [
        ("amoxicillin", "500 mg"), ("clavulanic acid", "125 mg")]
    assert line["status"] == "exact" and "Omniclav" in names(line, "exact")
    assert any("625 mg was read as the verified shorthand" in r for r in line["review_reasons"])


def test_unverified_shorthand_in_prescription_is_not_expanded(client):
    line = rx(client, "1. Amoxicillin + Clavulanic acid 375 mg tablet")
    assert line["status"] != "exact" and line["review_required"]


@pytest.mark.parametrize("row, problem", [
    ({"shorthand": "600 mg", "components": "500 mg+125 mg"}, "do not make up the shorthand"),
    ({"shorthand": "625 mg", "components": "500 mg"}, "one component strength per ingredient"),
    ({"shorthand": "625 mg", "components": "500 mg+125 mcg"}, "do not make up"),
    ({"shorthand": "625 mg", "components": "500 mg+125 mg", "source_reference": ""}, "source_reference is required"),
])
def test_invalid_shorthand_rows_are_refused(row, problem):
    base = {"ingredients": "amoxicillin+clavulanic acid", "review_status": "approved", "source_reference": "test",
            "notes": ""}
    problems = al.validate_shorthands([base | row])
    assert problems and any(problem in p for p in problems)


def test_rejected_shorthand_is_not_used():
    with get_engine().connect() as conn:
        trans = conn.begin()
        try:
            conn.execute(text("UPDATE combination_shorthands SET review_status = 'rejected'"))
            index = al.load_alias_index(conn)
        finally:
            trans.rollback()
    assert al.resolve_query("amoxicillin clavulanic acid 625 mg", index).shorthand is None


# --- 5. Known brand with no unit or form: kept for confirmation, not dropped --

def _possible(client, text_):
    return client.post("/api/prescription/match", json={"text": text_}).json()


def test_brand_alias_without_unit_is_a_possible_line(client):
    body = _possible(client, "2. Accutane 20")
    assert body["ignored_lines"] == [] and len(body["lines"]) == 1
    line = body["lines"][0]
    assert line["detection"] == "known_brand_only" and line["review_required"]
    assert [(i["canonical_name"], i["strength"]) for i in line["parsed"]["ingredients"]] == [("isotretinoin", None)]
    assert line["status"] == "no_match" and line["groups"] == []  # no strength unit: nothing is exact
    assert "Possible medicine line" in line["review_reasons"][0]


def test_catalogue_brand_possible_line_is_never_exact(client):
    line = _possible(client, "Telast 40")["lines"][0]
    assert line["detection"] == "known_brand_only"
    assert line["status"] == "uncertain" and line["groups"][0]["category"] == "uncertain"
    assert "Telast" in names(line, "uncertain") and not names(line, "exact")


@pytest.mark.parametrize("noise", ["Accutane is used for acne", "DEMO CLINIC 2026", "Patient: Test Patient", "Tylenol 500"])
def test_other_unstructured_lines_stay_ignored(client, noise):
    body = _possible(client, noise)
    assert body["lines"] == [] and len(body["ignored_lines"]) == 1


def test_possible_line_keeps_prescription_order(client):
    body = _possible(client, "1. Dolo 650 - Paracetamol 650 mg tablet\n2. Accutane 20\n3. Telma 40 - Telmisartan 40 mg tablet")
    assert [l["detection"] for l in body["lines"]] == ["structure", "known_brand_only", "structure"]
    assert [l["status"] for l in body["lines"]] == ["exact", "no_match", "exact"]


def test_manual_search_still_shows_other_strengths(client):
    gens = {m["generic"]["name"] for m in search(client, "Paracetamol")["medicines"]}
    assert {"Acetaminophen 500 mg oral tablet", "Acetaminophen 650 mg oral tablet"} <= gens


def test_header_band_brand_is_not_promoted(client):
    body = client.post("/api/prescription/match", json={
        "text": "Accutane 20", "page_height": 1000,
        "ocr_lines": [{"text": "Accutane 20", "confidence": 95, "bbox": {"x0": 0, "y0": 5, "x1": 300, "y1": 40}}],
    }).json()
    assert body["lines"] == [] and body["ignored_lines"][0]["reason"] == "page header area"
