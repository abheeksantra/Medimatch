"""Tests for the medicine alias system (app/aliases.py) and alias-aware search.

Uses the real catalogue. Anything that changes data runs in a transaction
that is rolled back.
"""

import hashlib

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


def search(client, q, **params):
    res = client.get("/api/medicines", params={"q": q, "page_size": 100, **params})
    assert res.status_code == 200, res.text
    body = res.json()
    ids = [m["id"] for m in body["medicines"]]
    assert len(ids) == len(set(ids)), "a record was returned twice"
    return body


def terms(body):
    return [(t["text"].lower(), t["alias_type"], t["resolves_to"]) for t in body["query_interpretation"]["terms"]]


def products(body):
    return {m["product_name"] for m in body["medicines"]}


def generics(body):
    return {m["generic"]["name"] for m in body["medicines"]}


def source_fingerprint(conn):
    """Hash of every C-DAC source column that sync must never change."""
    h = hashlib.sha256()
    for sql in (
        "SELECT generic_id, generic_name, dose_form_names FROM generics ORDER BY 1",
        "SELECT brand_id, brand_name, product_id, generic_id, supplier_id FROM brands ORDER BY 1",
        "SELECT product_id, product_name FROM products ORDER BY 1",
    ):
        for row in conn.execute(text(sql)):
            h.update(repr(tuple(row)).encode())
    return h.hexdigest()


# --- Sync: derived tables, source data untouched --------------------------

def test_sync_is_idempotent_and_preserves_cdci_data():
    with get_engine().connect() as conn:
        trans = conn.begin()
        try:
            before = source_fingerprint(conn)
            ids_before = conn.execute(text("SELECT alias_id FROM medicine_aliases ORDER BY 1")).scalars().all()
            first = al.sync_aliases(conn)
            second = al.sync_aliases(conn)
            ids_after = conn.execute(text("SELECT alias_id FROM medicine_aliases ORDER BY 1")).scalars().all()
            assert source_fingerprint(conn) == before
        finally:
            trans.rollback()
    assert first == second
    assert ids_after == ids_before  # upserts, no duplicate alias rows
    assert first["generics_parsed"] == 300
    assert first["aliases"]["cdci/brand_name/approved"] == 977  # one per C-DAC product


def test_every_generic_has_composition_and_formulation():
    with get_engine().connect() as conn:
        missing = conn.execute(text(
            """SELECT count(*) FROM generics g
               WHERE NOT EXISTS (SELECT 1 FROM generic_ingredients gi WHERE gi.generic_id = g.generic_id)
                  OR NOT EXISTS (SELECT 1 FROM generic_formulations gf WHERE gf.generic_id = g.generic_id)""")).scalar_one()
        written = conn.execute(text(
            """SELECT count(*) FROM generic_ingredients gi JOIN generics g USING (generic_id)
               WHERE strpos(g.generic_name, gi.written_name) = 0""")).scalar_one()
    assert missing == 0
    assert written == 0  # each ingredient text is taken verbatim from the C-DAC name


def test_product_aliases_keep_cdci_identifiers():
    with get_engine().connect() as conn:
        bad = conn.execute(text(
            """SELECT count(*) FROM medicine_aliases a JOIN products p USING (product_id)
               WHERE a.alias <> p.product_name OR a.source <> 'cdci'""")).scalar_one()
    assert bad == 0


def test_database_rejects_curated_alias_pointing_at_a_product():
    with get_engine().connect() as conn:
        trans = conn.begin()
        try:
            with pytest.raises(Exception, match="medicine_aliases_product_is_cdci_brand"):
                conn.execute(text(
                    """INSERT INTO medicine_aliases (alias, alias_normalized, alias_type, product_id, source,
                                                     source_reference, review_status)
                       VALUES ('Fake', 'fake', 'brand_name', (SELECT min(product_id) FROM products),
                               'curated', 'test', 'approved')"""))
        finally:
            trans.rollback()


# --- Generic names ----------------------------------------------------------

def test_generic_name(client):
    body = search(client, "Acetaminophen")
    assert terms(body) == [("acetaminophen", "generic_name", ["Acetaminophen"])]
    assert body["pagination"]["total"] > 0
    assert all("acetaminophen" in g.lower() for g in generics(body))


def test_generic_name_with_salt(client):
    body = search(client, "Metformin hydrochloride")
    assert terms(body)[0][1:] == ("generic_name", ["Metformin"])
    assert "Zomet" in products(body)


# --- Synonyms (both directions) ---------------------------------------------

def test_synonym_both_directions(client):
    para, acet = search(client, "Paracetamol"), search(client, "Acetaminophen")
    assert terms(para) == [("paracetamol", "synonym", ["Acetaminophen"])]
    assert {m["id"] for m in para["medicines"]} == {m["id"] for m in acet["medicines"]}
    assert "Acetaminophen is also known as Paracetamol" in acet["query_interpretation"]["also_known_as"]


def test_synonym_of_second_ingredient(client):
    body = search(client, "amoxycillin clavulanate tablet")
    assert [t[2] for t in terms(body)] == [["Amoxicillin"], ["Clavulanic acid"]]
    assert body["pagination"]["total"] > 0
    assert all(g.lower().startswith("amoxicillin") and "clavulanic acid" in g.lower() for g in generics(body))


def test_all_aliases_of_one_ingredient_do_not_duplicate_records(client):
    one = search(client, "Paracetamol")
    both = search(client, "Paracetamol Acetaminophen")
    assert both["pagination"]["total"] == one["pagination"]["total"]
    assert both["query_interpretation"]["ingredients"] == ["Acetaminophen"]


# --- Brand names --------------------------------------------------------------

def test_cdci_brand_name(client):
    body = search(client, "Telast 40")
    assert terms(body) == [("telast", "brand_name", ["Telast"])]
    assert generics(body) == {"Telmisartan 40 mg oral tablet"}


def test_curated_brand_resolves_to_ingredient_not_a_fake_product(client):
    body = search(client, "Accutane")
    assert terms(body) == [("accutane", "brand_name", ["Isotretinoin"])]
    assert body["query_interpretation"]["composition"] == "exact"
    assert generics(body) == {"Isotretinoin 20 mg oral capsule"}
    assert "Accutane" not in products(body)  # no brand is invented
    assert "not a C-DAC catalogue brand" in body["query_interpretation"]["terms"][0]["note"]


def test_pending_aliases_are_not_used(client):
    for q in ("Tylenol", "Augmentin", "Glucophage"):
        body = search(client, q)
        assert body["pagination"]["total"] == 0
        assert body["query_interpretation"]["terms"] == []


def test_rejected_alias_is_not_used():
    with get_engine().connect() as conn:
        trans = conn.begin()
        try:
            conn.execute(text("UPDATE medicine_aliases SET review_status = 'rejected' WHERE alias_normalized = 'accutane'"))
            index = al.load_alias_index(conn)
        finally:
            trans.rollback()
    assert al.resolve_query("Accutane", index).terms == []


# --- Spelling and OCR variants ----------------------------------------------

def test_spelling_variant(client):
    body = search(client, "Paracetmol 650 mg tablet")
    assert terms(body)[0][1:] == ("spelling_variant", ["Acetaminophen"])
    assert "recognised spelling" in body["query_interpretation"]["terms"][0]["note"]
    assert products(body) == products(search(client, "Paracetamol 650 mg tablet"))


def test_ocr_variant(client):
    body = search(client, "Rnetformin 500 mg")
    assert terms(body)[0][1:] == ("ocr_variant", ["Metformin"])
    assert "Zomet" in products(body)


def test_ocr_variant_in_prescription_needs_review(client):
    line = client.post("/api/prescription/match", json={"text": "1. Rnetformin 500 mg tablet"}).json()["lines"][0]
    assert line["parsed"]["ingredients"][0]["canonical_name"] == "metformin"
    assert line["parsed"]["ingredients"][0]["ocr_corrected_from"] == "rnetformin"
    assert line["status"] != "exact" and line["review_required"]


# --- Typos: suggestion only, never a silent substitution ---------------------

def test_typo_gets_a_suggestion_but_no_results(client):
    body = search(client, "Accutance")
    assert body["pagination"]["total"] == 0 and body["medicines"] == []
    s = body["query_interpretation"]["suggestion"]
    assert s["suggested"] == "Accutane" and s["resolves_to"] == ["Isotretinoin"]
    assert s["query"] == "Accutane"


def test_fuzzy_never_overrides_identity(client):
    # 'metfornin' is close to metformin, but is not an approved alias: no results
    body = search(client, "metfornin 500 mg")
    assert body["medicines"] == []
    assert body["query_interpretation"]["suggestion"]["suggested"].lower() == "metformin"
    # Metoprolol and metformin never stand for each other
    assert "Metolar" not in products(search(client, "Metformin"))
    assert "Zomet" not in products(search(client, "Metoprolol"))


def test_ambiguous_typo_gets_no_suggestion():
    entry = lambda name: [al.AliasEntry(name, "generic_name", "cdci", None, None, 1, name)]  # noqa: E731
    index = al.AliasIndex({"cefixime": entry("cefixime"), "cefoxime": entry("cefoxime")}, {})
    res = al.resolve_query("cefaxime", index)
    assert al.suggest_correction(res, index) is None


def test_short_or_unknown_words_get_no_suggestion(client):
    assert search(client, "xyzzy")["query_interpretation"]["suggestion"] is None
    assert search(client, "dolo")["query_interpretation"]["suggestion"] is None


# --- Strength, composition and form after normalisation ----------------------

def test_exact_strength(client):
    p500 = generics(search(client, "Paracetamol 500 mg"))
    p650 = generics(search(client, "Paracetamol 650 mg"))
    assert p500 == {"Acetaminophen 500 mg oral tablet"}
    assert p650 == {"Acetaminophen 650 mg oral tablet"}


def test_units_are_normalised(client):
    assert products(search(client, "Paracetamol 0.5 g")) == products(search(client, "Paracetamol 500 mg"))


def test_bare_number_is_flagged(client):
    body = search(client, "Paracetamol 650")
    assert generics(body) == {"Acetaminophen 650 mg oral tablet"}
    assert any("has no unit" in n for n in body["query_interpretation"]["notes"])


def test_strengths_are_never_added_together(client):
    # 375 = 250 + 125 is only pending review, 750 is not a shorthand at all: neither is guessed
    for q in ("amoxicillin clavulanic acid 375 mg", "amoxicillin clavulanic acid 750 mg"):
        body = search(client, q)
        assert body["pagination"]["total"] == 0 and body["query_interpretation"]["shorthand"] is None
        assert any("never rounded or added" in n for n in body["query_interpretation"]["notes"])


def test_composition_contains_vs_exact(client):
    contains = search(client, "Metformin")
    exact = search(client, "Metformin", composition="exact")
    kinds = [m["composition_match"] for m in contains["medicines"]]
    assert "combination" in kinds and "same_ingredients" in kinds
    assert kinds == sorted(kinds, key=lambda k: k != "same_ingredients")  # same ingredients listed first
    assert {m["composition_match"] for m in exact["medicines"]} == {"same_ingredients"}
    assert "Metfor-g" in products(contains) and "Metfor-g" not in products(exact)


def test_strength_query_excludes_combinations(client):
    body = search(client, "Paracetamol 325 mg")
    assert body["query_interpretation"]["composition"] == "exact"
    assert all(" and " not in g for g in generics(body))


def test_dosage_form_filter(client):
    assert search(client, "Isotretinoin capsule")["pagination"]["total"] == 4
    assert search(client, "Isotretinoin tablet")["pagination"]["total"] == 0
    inj = search(client, "Ceftriaxone injection")
    assert inj["pagination"]["total"] > 0 and all("injection" in g for g in generics(inj))


def test_literal_words_still_work(client):
    body = search(client, "cipla paracetamol")
    assert body["pagination"]["total"] > 0
    assert all(m["manufacturer"].lower().startswith("cipla") for m in body["medicines"])
    assert search(client, "para")["pagination"]["total"] > 0  # partial typing, as before aliases


def test_comparison_groups_use_aliases(client):
    body = client.get("/api/medicine-comparison-groups", params={"q": "Paracetamol 650 mg"}).json()
    assert [g["generic"]["name"] for g in body["groups"]] == ["Acetaminophen 650 mg oral tablet"]
    assert body["query_interpretation"]["terms"][0]["alias_type"] == "synonym"


def test_autocomplete_endpoint_uses_aliases(client):
    body = client.get("/api/medicines/search", params={"q": "Accutane", "limit": 5}).json()
    assert {m["product_name"] for m in body["medicines"]} == {"ISOTROIN", "Sotret", "Tretiva", "Eunozit"}


# --- Curated list validation -------------------------------------------------

def row(alias, kind, target, status="approved", ref="test"):
    return {"alias": alias, "alias_type": kind, "ingredients": target, "review_status": status,
            "source_reference": ref, "notes": ""}


@pytest.mark.parametrize("bad, problem", [
    (row("Metoprolol", "spelling_variant", "metformin"), "known medicine name"),
    (row("Metforlol", "spelling_variant", "metformin"), "not unambiguously closest"),
    (row("Telast", "brand_name", "telmisartan"), "already a C-DAC product name"),
    (row("Foo", "synonym", "metformin", ref=""), "source_reference is required"),
    (row("Foo", "generic_name", "metformin"), "alias_type must be"),
    (row("Foo", "synonym", "metformin", status="maybe"), "review_status must be"),
    (row("Foo", "synonym", "metformin+glipizide"), "exactly one ingredient"),
])
def test_invalid_curated_rows_are_refused(bad, problem):
    names = {"metformin", "metoprolol", "telmisartan"}
    problems = al.validate_curated([bad], names, {"telast"}, {})
    assert problems and problem in problems[0]


def test_unvalidated_variant_may_stay_pending():
    names = {"metformin", "metoprolol"}
    assert al.validate_curated([row("Metforlol", "spelling_variant", "metformin", status="pending")], names, set(), {}) == []


def test_invalid_curated_list_writes_nothing():
    with get_engine().connect() as conn:
        trans = conn.begin()
        try:
            before = conn.execute(text("SELECT count(*), max(updated_at) FROM medicine_aliases")).one()
            with pytest.raises(al.AliasSyncError):
                al.sync_aliases(conn, curated_rows=[row("Metoprolol", "spelling_variant", "metformin")])
            after = conn.execute(text("SELECT count(*), max(updated_at) FROM medicine_aliases")).one()
        finally:
            trans.rollback()
    assert before == after
