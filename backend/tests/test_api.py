"""Integration tests for the catalogue API.

They run against the real local PostgreSQL database (read-only), so start it
and import the catalogue first:

    .\\scripts\\db.ps1 start
    .\\scripts\\import-catalogue.ps1
    .\\.venv\\Scripts\\python.exe -m pytest -q
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app

EXPECTED = {
    "brands": 1200,
    "generics": 300,
    "products": 977,
    "suppliers": 80,
    "comparison_groups": 300,
    "comparison_group_brands": 1200,
}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:  # runs the lifespan (DB wait + schema check)
        yield c


def test_health_reports_postgres_counts(client):
    body = client.get("/api/health").json()
    assert body["database"] == "postgresql"
    assert body["record_counts"] == EXPECTED


def test_list_paginates(client):
    first = client.get("/api/medicines", params={"page": 1, "page_size": 25}).json()
    second = client.get("/api/medicines", params={"page": 2, "page_size": 25}).json()
    assert first["pagination"] == {"page": 1, "page_size": 25, "total": 1200, "total_pages": 48}
    assert len(first["medicines"]) == 25
    assert not {m["id"] for m in first["medicines"]} & {m["id"] for m in second["medicines"]}


@pytest.mark.parametrize(
    "params",
    [{"page": 0}, {"page": 10_001}, {"page_size": 0}, {"page_size": 101}, {"page": "x"}, {"q": "a" * 101}],
)
def test_invalid_paging_is_rejected(client, params):
    assert client.get("/api/medicines", params=params).status_code == 422


def test_identifiers_are_strings(client):
    m = client.get("/api/medicines", params={"page_size": 1}).json()["medicines"][0]
    for value in (m["id"], m["product_id"], m["supplier"]["id"], m["generic"]["id"]):
        assert isinstance(value, str) and value.isdigit()


@pytest.mark.parametrize(
    "params, field",
    [
        ({"brand": "omniclav"}, lambda m: m["brand_name"]),
        ({"product": "moxclav"}, lambda m: m["product_name"]),
        ({"generic": "levofloxacin"}, lambda m: m["generic"]["name"]),
        ({"manufacturer": "cipla"}, lambda m: m["manufacturer"]),
    ],
)
def test_field_filters(client, params, field):
    body = client.get("/api/medicines", params=params | {"page_size": 100}).json()
    assert body["pagination"]["total"] > 0
    needle = next(iter(params.values()))
    assert all(needle in field(m).lower() for m in body["medicines"])


def test_category_filter(client):
    body = client.get("/api/medicines", params={"category": "Cardiovascular", "page_size": 100}).json()
    assert body["pagination"]["total"] == 140
    assert {m["category"] for m in body["medicines"]} == {"Cardiovascular"}


def test_free_text_requires_every_word(client):
    body = client.get("/api/medicines", params={"q": "amoxicillin sun", "page_size": 100}).json()
    assert body["pagination"]["total"] > 0
    for m in body["medicines"]:
        assert "amoxicillin" in m["generic"]["name"].lower()
        assert "sun" in (m["manufacturer"] + m["brand_name"] + m["product_name"]).lower()


@pytest.mark.parametrize("q", ["'; DROP TABLE brands; --", "%", "_", "\\", "100%"])
def test_special_characters_are_literal(client, q):
    res = client.get("/api/medicines", params={"q": q})
    assert res.status_code == 200
    assert res.json()["pagination"]["total"] == 0
    assert client.get("/api/health").json()["record_counts"]["brands"] == 1200


def test_categories(client):
    body = client.get("/api/medicine-categories").json()
    assert sum(c["group_count"] for c in body["categories"]) == 300
    assert sum(c["brand_count"] for c in body["categories"]) == 1200
    assert "heuristic" in body["category_notice"].lower()


def test_medicine_detail(client):
    body = client.get("/api/medicines/849021000189109").json()
    med = body["medicine"]
    assert med["brand_name"].startswith("Omniclav")
    assert med["license_status"] == "UNKNOWN"
    assert med["generic"]["indication"]
    assert "not personalised medical advice" in med["generic"]["clinical_text_notice"]
    assert body["comparison_group"]["id"] == "CG001"
    assert body["comparison_group"]["match_label"] == "Same C-DAC generic formulation record"
    assert len(body["associated_brands"]) == 3
    assert all(b["generic"]["id"] == med["generic"]["id"] for b in body["associated_brands"])


@pytest.mark.parametrize("bad", ["999999999999999", "abc$", "CG001"])
def test_medicine_not_found(client, bad):
    assert client.get(f"/api/medicines/{bad}").status_code == 404


def test_group_list_and_search(client):
    body = client.get("/api/medicine-comparison-groups", params={"page_size": 100, "page": 3}).json()
    assert body["pagination"]["total"] == 300 and body["count"] == 100
    found = client.get("/api/medicine-comparison-groups", params={"q": "levofloxacin"}).json()
    assert any(g["id"] == "CG002" for g in found["groups"])
    assert all(len(g["brands"]) == 4 for g in found["groups"])


def test_every_group_returns_four_brands_with_one_generic(client):
    ids = []
    for page in (1, 2, 3):
        ids += [g["id"] for g in client.get(
            "/api/medicine-comparison-groups", params={"page": page, "page_size": 100}
        ).json()["groups"]]
    assert len(ids) == 300 == len(set(ids))
    for gid in ids:
        body = client.get(f"/api/medicine-comparison-groups/{gid}").json()
        assert len(body["brands"]) == 4, gid
        assert {b["generic"]["id"] for b in body["brands"]} == {body["generic"]["id"]}, gid
        assert [b["comparison_position"] for b in body["brands"]] == [1, 2, 3, 4], gid
        assert len({b["supplier"]["id"] for b in body["brands"]}) == 4, gid


def test_group_not_found(client):
    assert client.get("/api/medicine-comparison-groups/CG999").status_code == 404


def test_legacy_search_and_alternatives(client):
    body = client.get("/api/medicines/search", params={"q": "omniclav", "limit": 5}).json()
    assert body["count"] >= 1
    alt = client.get(f"/api/medicines/{body['medicines'][0]['id']}/alternatives").json()
    assert alt["count"] == 3
    assert {a["match_label"] for a in alt["alternatives"]} == {"Same C-DAC generic formulation record"}


def test_prescription_match_uses_catalogue(client):
    body = client.post("/api/prescription/match", json={"text": "1. Levofloxacin 500 mg tablet"}).json()
    exact = [c for g in body["lines"][0]["groups"] if g["category"] == "exact" for c in g["candidates"]]
    assert exact and all(c["catalogue_formulation"] == "Levofloxacin 500 mg oral tablet" for c in exact)


def test_no_invented_commercial_fields(client):
    med = client.get("/api/medicines/849021000189109").json()["medicine"]
    for key in ("mrp", "price", "pack_size", "stock"):
        assert key not in med
