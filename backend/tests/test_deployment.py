"""Deployment helpers: demo dataset conversion and DATABASE_URL handling (no database needed)."""

from app.database import _from_database_url
from app.demo_catalogue import DATA_SOURCE, build_rows, prepare, read_demo
from app.rx_matcher import parse_generic


def test_demo_list_converts_and_validates():
    data = prepare()
    assert len(data.catalogue) == 36
    assert len(data.groups) == 17
    assert all(r["data_source"] == DATA_SOURCE for r in data.catalogue)
    assert all(r["license_status"] == "UNKNOWN" for r in data.catalogue)
    # Demo ids, never C-DAC identifiers
    assert all(r["brand_identifier"].startswith("demo-b-") for r in data.catalogue)
    assert all(1 <= int(g["selected_brand_count"]) <= 4 for g in data.groups)


def test_demo_generics_parse_for_prescription_matching():
    _catalogue, groups = build_rows(read_demo())
    for g in groups:
        f = parse_generic(g["cdci_generic_identifier"], g["generic_name"], g["dose_form_names"])
        assert f.components and all(c.strength for c in f.components), g["generic_name"]
        assert f.form in {"tablet", "capsule"} and f.route == "oral"
    by_name = {g["generic_name"]: g for g in groups}
    sr = parse_generic("x", "Metformin 500 mg prolonged-release oral tablet", "Prolonged-release oral tablet")
    assert sr.release == "modified_release"
    assert "Ibuprofen 400 mg and Paracetamol 325 mg oral tablet" in by_name


def test_neon_url_becomes_pg8000_with_tls():
    url, args = _from_database_url(
        "postgresql://user:pw@ep-x-pooler.eu-central-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require"
    )
    assert url.drivername == "postgresql+pg8000"
    assert dict(url.query) == {}
    assert "ssl_context" in args


def test_local_url_has_no_tls():
    url, args = _from_database_url("postgres://u:p@127.0.0.1:5433/medimatch")
    assert url.drivername == "postgresql+pg8000"
    assert args == {}
