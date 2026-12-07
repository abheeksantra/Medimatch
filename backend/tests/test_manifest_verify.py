"""Tests for the SHA-256 manifest, the importer's manifest gate and verify_db.

Needs the local source files in data/cdci/ and the imported database.
Nothing here leaves changes behind: the "broken database" case runs inside a
transaction that is rolled back.
"""

import shutil

import pytest
from sqlalchemy import text

from app import importer, manifest, verify_db
from app.database import get_engine

pytestmark = pytest.mark.skipif(
    not (manifest.DATA_DIR / manifest.CATALOGUE_NAME).exists(),
    reason="C-DAC source files are not present locally (they are not in git)",
)


@pytest.fixture(scope="module")
def committed_manifest():
    return manifest.load_manifest()


def test_local_files_match_manifest(committed_manifest):
    paths = {f["name"]: manifest.DATA_DIR / f["name"] for f in committed_manifest["files"]}
    result = manifest.check_files(paths, committed_manifest)
    assert result.ok, result.problems
    assert committed_manifest["expected_counts"] == {
        "brands": 1200, "generics": 300, "products": 977, "suppliers": 80,
        "comparison_groups": 300, "comparison_group_brands": 1200,
    }


def test_rebuilt_manifest_matches_committed(committed_manifest):
    rebuilt = manifest.build_manifest()
    assert rebuilt["files"] == committed_manifest["files"]
    assert rebuilt["expected_counts"] == committed_manifest["expected_counts"]


def test_tampered_file_is_detected_and_import_refused(tmp_path, committed_manifest):
    tampered = tmp_path / manifest.CATALOGUE_NAME
    shutil.copyfile(manifest.DATA_DIR / manifest.CATALOGUE_NAME, tampered)
    with tampered.open("ab") as handle:
        handle.write(b"\n")  # one extra byte

    result = manifest.check_files({manifest.CATALOGUE_NAME: tampered}, committed_manifest)
    assert not result.ok and "SHA-256 mismatch" in result.problems[0]

    with get_engine().connect() as conn:
        before = conn.execute(text("SELECT count(*) FROM dataset_imports")).scalar_one()
    assert importer.main(["--catalogue", str(tampered)]) == 1
    with get_engine().connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM dataset_imports")).scalar_one() == before


def test_verify_db_passes(committed_manifest):
    with get_engine().connect() as conn:
        checks = verify_db.run_checks(conn, committed_manifest)
        conn.rollback()
    failed = [c for c in checks if not c.ok]
    assert not failed, failed
    assert len(checks) == 13


def test_verify_db_detects_broken_group(committed_manifest):
    with get_engine().connect() as conn:
        trans = conn.begin()
        try:
            # The size trigger is deferred to COMMIT, so the broken state is visible
            # inside this transaction; it is rolled back and never committed.
            conn.execute(text("DELETE FROM comparison_group_brands WHERE group_id = 'CG001' AND position = 4"))
            checks = {c.name: c for c in verify_db.run_checks(conn, committed_manifest)}
        finally:
            trans.rollback()
    assert not checks["every group has exactly 4 brands"].ok
    assert "CG001" in checks["every group has exactly 4 brands"].detail
    assert not checks["row counts match manifest"].ok
    assert not checks["every brand belongs to a group"].ok


def test_verify_db_cli_exit_code():
    assert verify_db.main([]) == 0
