"""Reusable, read-only verification of the catalogue stored in PostgreSQL.

Usage (from the backend folder):

    .\\.venv\\Scripts\\python.exe -m app.verify_db          # human-readable report
    .\\.venv\\Scripts\\python.exe -m app.verify_db --json   # machine-readable

Exit code 0 when every check passes, 1 when any check fails, 2 when the
database cannot be reached. Nothing is written to the database.

Expected counts come from data/cdci/manifest.json, so the database is checked
against the exact dataset the manifest describes.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .catalogue_db import wait_for_database
from .database import get_engine
from .manifest import CATALOGUE_NAME, GROUPS_NAME, MANIFEST_PATH, load_manifest

TABLES = ("brands", "generics", "products", "suppliers", "comparison_groups", "comparison_group_brands", "dataset_imports")
ID_COLUMNS = {
    "brands": ("brand_id", "product_id", "supplier_id", "generic_id"),
    "products": ("product_id",),
    "suppliers": ("supplier_id",),
    "generics": ("generic_id",),
    "comparison_groups": ("group_id", "generic_id"),
    "comparison_group_brands": ("group_id", "brand_id", "generic_id"),
}
EXPECTED_CONSTRAINTS = (
    "brands_brand_generic_key",
    "comparison_groups_group_generic_key",
    "comparison_group_brands_group_fk",
    "comparison_group_brands_brand_fk",
    "comparison_group_brands_position_key",
    "comparison_group_brands_brand_key",
)
EXPECTED_TRIGGERS = ("comparison_group_brands_size_check", "comparison_groups_size_check")


@dataclass
class Check:
    name: str
    ok: bool
    detail: str


def _scalar(conn: Connection, sql: str, params: dict | None = None):
    return conn.execute(text(sql), params or {}).scalar_one()


def run_checks(conn: Connection, manifest: dict | None) -> list[Check]:
    checks: list[Check] = []

    def add(name: str, ok: bool, detail: str) -> None:
        checks.append(Check(name, bool(ok), detail))

    # 1. Schema objects
    existing = set(conn.execute(text(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
    )).scalars())
    missing = [t for t in TABLES if t not in existing]
    add("tables exist", not missing, "all present" if not missing else f"missing: {missing}")
    if missing:
        return checks  # nothing else can be checked meaningfully

    constraints = set(conn.execute(text(
        "SELECT conname FROM pg_constraint WHERE connamespace = 'public'::regnamespace"
    )).scalars())
    missing_c = [c for c in EXPECTED_CONSTRAINTS if c not in constraints]
    add("integrity constraints present", not missing_c, "all present" if not missing_c else f"missing: {missing_c}")

    triggers = set(conn.execute(text("SELECT tgname FROM pg_trigger WHERE NOT tgisinternal")).scalars())
    missing_t = [t for t in EXPECTED_TRIGGERS if t not in triggers]
    add("group-size triggers present", not missing_t, "all present" if not missing_t else f"missing: {missing_t}")

    pairs = [(t, c) for t, cols in ID_COLUMNS.items() for c in cols]
    types = conn.execute(text(
        """SELECT table_name, column_name, data_type FROM information_schema.columns
           WHERE table_schema = 'public' AND table_name = ANY(:tables)"""
    ), {"tables": list(ID_COLUMNS)}).all()
    type_map = {(r.table_name, r.column_name): r.data_type for r in types}
    bad_types = [f"{t}.{c}={type_map.get((t, c))}" for t, c in pairs if type_map.get((t, c)) != "text"]
    add("C-DAC identifiers stored as TEXT", not bad_types, f"{len(pairs)} columns are text" if not bad_types else f"not text: {bad_types}")

    # 2. Row counts against the manifest
    counts = {t: _scalar(conn, f"SELECT count(*) FROM {t}") for t in TABLES if t != "dataset_imports"}
    if manifest:
        expected = manifest["expected_counts"]
        diffs = {t: f"{counts.get(t)} != {n}" for t, n in expected.items() if counts.get(t) != n}
        add("row counts match manifest", not diffs, json.dumps(counts) if not diffs else f"differences: {diffs}")
    else:
        add("row counts match manifest", False, f"manifest not available; counts: {json.dumps(counts)}")

    # 3. Comparison-group integrity
    wrong_size = conn.execute(text(
        """SELECT cg.group_id FROM comparison_groups cg
           LEFT JOIN comparison_group_brands m ON m.group_id = cg.group_id
           GROUP BY cg.group_id, cg.selected_brand_count
           HAVING count(m.brand_id) <> cg.selected_brand_count OR count(m.brand_id) <> 4"""
    )).scalars().all()
    add("every group has exactly 4 brands", not wrong_size, f"{counts['comparison_groups']} groups checked" if not wrong_size else f"wrong size: {wrong_size[:10]}")

    mixed = conn.execute(text(
        """SELECT m.group_id FROM comparison_group_brands m
           JOIN brands b ON b.brand_id = m.brand_id
           JOIN comparison_groups cg ON cg.group_id = m.group_id
           GROUP BY m.group_id
           HAVING count(DISTINCT b.generic_id) > 1 OR bool_or(b.generic_id <> cg.generic_id)"""
    )).scalars().all()
    add("group brands share the group's generic", not mixed, "all consistent" if not mixed else f"inconsistent: {mixed[:10]}")

    bad_positions = conn.execute(text(
        """SELECT group_id FROM comparison_group_brands GROUP BY group_id
           HAVING array_agg(position ORDER BY position) <> ARRAY[1,2,3,4]::smallint[]"""
    )).scalars().all()
    add("positions are 1-4 in every group", not bad_positions, "all consistent" if not bad_positions else f"bad: {bad_positions[:10]}")

    dup_suppliers = _scalar(conn,
        """SELECT count(*) FROM (SELECT m.group_id FROM comparison_group_brands m
           JOIN brands b ON b.brand_id = m.brand_id GROUP BY m.group_id
           HAVING count(DISTINCT b.supplier_id) <> count(*)) x""")
    add("suppliers distinct within each group", dup_suppliers == 0, "all distinct" if dup_suppliers == 0 else f"{dup_suppliers} groups repeat a supplier")

    ungrouped = _scalar(conn,
        "SELECT count(*) FROM brands b WHERE NOT EXISTS (SELECT 1 FROM comparison_group_brands m WHERE m.brand_id = b.brand_id)")
    add("every brand belongs to a group", ungrouped == 0, "none ungrouped" if ungrouped == 0 else f"{ungrouped} brands without a group")

    # 4. Referential orphans (should be impossible with the FKs, checked anyway)
    orphans = _scalar(conn,
        """SELECT count(*) FROM brands b
           WHERE NOT EXISTS (SELECT 1 FROM products p WHERE p.product_id = b.product_id)
              OR NOT EXISTS (SELECT 1 FROM suppliers s WHERE s.supplier_id = b.supplier_id)
              OR NOT EXISTS (SELECT 1 FROM generics g WHERE g.generic_id = b.generic_id)""")
    add("no orphaned brand references", orphans == 0, "none" if orphans == 0 else f"{orphans} orphaned brands")

    # 5. Source-data limitations preserved (nothing presented as verified)
    statuses = dict(conn.execute(text("SELECT license_status, count(*) FROM brands GROUP BY 1")).all())
    add("licence status left as source value", set(statuses) <= {"UNKNOWN"}, json.dumps(statuses))

    # 6. Provenance: latest import used the files in the manifest
    last = conn.execute(text(
        "SELECT import_id, imported_at, catalogue_sha256, groups_sha256 FROM dataset_imports ORDER BY import_id DESC LIMIT 1"
    )).first()
    if last is None:
        add("latest import matches manifest hashes", False, "no import recorded")
    elif manifest:
        hashes = {f["name"]: f["sha256"] for f in manifest["files"]}
        ok = last.catalogue_sha256 == hashes.get(CATALOGUE_NAME) and last.groups_sha256 == hashes.get(GROUPS_NAME)
        add("latest import matches manifest hashes", ok,
            f"import #{last.import_id} at {last.imported_at.isoformat(timespec='seconds')}" + ("" if ok else ": hashes differ"))
    else:
        add("latest import matches manifest hashes", False, "manifest not available")
    return checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify the MediMatch catalogue in PostgreSQL (read-only).")
    parser.add_argument("--json", action="store_true", help="Print results as JSON")
    args = parser.parse_args(argv)

    manifest = load_manifest(MANIFEST_PATH) if MANIFEST_PATH.exists() else None
    engine = get_engine()
    try:
        wait_for_database(engine, timeout_seconds=10)
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    with engine.connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        checks = run_checks(conn, manifest)
        conn.rollback()

    passed = all(c.ok for c in checks)
    if args.json:
        print(json.dumps({"passed": passed, "checks": [asdict(c) for c in checks]}, indent=2, default=str))
    else:
        for c in checks:
            print(f"{'PASS' if c.ok else 'FAIL'}  {c.name:<42} {c.detail}")
        print(f"\n{sum(c.ok for c in checks)}/{len(checks)} checks passed.")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
