"""Load the small hand-compiled demo list into PostgreSQL (public deployment).

The public MediMatch site must not serve the C-DAC CDCI catalogue until its
redistribution licence is confirmed. This module converts
``data/demo_medicines.csv`` (36 common Indian brands, compiled by the project
team for the Phase 1 demo) into the same tables the C-DAC importer fills, so
search, details, comparison groups and prescription matching all work.

Usage (from the backend folder, with DATABASE_URL pointing at the database)::

    python -m app.demo_catalogue import --dry-run   # validate and show what would be written
    python -m app.demo_catalogue import             # create tables, import, build aliases, verify
    python -m app.demo_catalogue status             # read-only: what the database holds

What it does, in order:

1. Creates any missing tables (``db/schema.sql`` is idempotent; nothing is dropped).
2. Refuses to continue if the database already holds non-demo (e.g. C-DAC) brands.
3. Imports every row in ONE transaction (validated first; nothing is written on error).
   Re-running with the same file changes nothing.
4. Rebuilds the ingredient/alias tables used by search and prescription matching.

Identifiers are generated (``demo-b-...``, ``DEMO-G01``...). They are demo ids,
not C-DAC identifiers.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

from sqlalchemy import text

from .aliases import AliasSyncError, normalize_alias, sync_aliases
from .rx_parser import load_curated_aliases
from .catalogue_db import apply_schema, wait_for_database
from .database import database_host, get_engine
from .importer import CATALOGUE_COLUMNS, GROUP_COLUMNS, Validated, validate, verify, write

DEMO_FILE = Path(__file__).resolve().parent.parent / "data" / "demo_medicines.csv"
DEMO_COLUMNS = ["brand_name", "composition", "dosage_form", "release_type", "manufacturer"]
DATA_SOURCE = "MediMatch demo list (hand-compiled for the college project; not C-DAC data)"

# (dosage_form, release_type) in the demo CSV -> dose form text the matcher understands
DOSE_FORMS = {
    ("Tablet", "Immediate release"): "Oral tablet",
    ("Tablet", "Not specified"): "Oral tablet",
    ("Tablet", "Sustained release"): "Prolonged-release oral tablet",
    ("Tablet (gastro-resistant)", "Delayed release"): "Gastro-resistant oral tablet",
    ("Capsule", "Delayed release"): "Gastro-resistant oral capsule",
    ("Capsule", "Immediate release"): "Oral capsule",
}

# Heuristic browsing labels by first ingredient (like the C-DAC sample's demo_category)
CATEGORIES = {
    "paracetamol": "Pain & fever",
    "ibuprofen": "Pain & fever",
    "amoxicillin": "Anti-infectives",
    "azithromycin": "Anti-infectives",
    "metformin": "Diabetes",
    "atorvastatin": "Cardiovascular",
    "amlodipine": "Cardiovascular",
    "telmisartan": "Cardiovascular",
    "aspirin": "Cardiovascular",
    "pantoprazole": "Gastrointestinal",
    "omeprazole": "Gastrointestinal",
    "montelukast": "Respiratory & allergy",
    "cetirizine": "Respiratory & allergy",
    "levothyroxine": "Hormones & thyroid",
}

_SLUG_RE = re.compile(r"[^a-z0-9]+")


class DemoDataError(Exception):
    pass


def _slug(value: str) -> str:
    return _SLUG_RE.sub("-", value.lower()).strip("-")


def read_demo(path: Path = DEMO_FILE) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != DEMO_COLUMNS:
            raise DemoDataError(f"{path.name}: expected headers {DEMO_COLUMNS}, found {reader.fieldnames}")
        rows = []
        for line_no, row in enumerate(reader, start=2):
            row = {k: (v or "").strip() for k, v in row.items()}
            missing = [c for c in DEMO_COLUMNS if not row[c]]
            if missing:
                raise DemoDataError(f"{path.name} line {line_no}: missing {missing}")
            rows.append(row | {"_line": line_no})
        return rows


def _product_name(brand_name: str) -> str:
    """C-DAC style product name: the brand without its strength numbers.

    "Dolo 650" -> "Dolo", "Glycomet SR 500" -> "Glycomet SR". The prescription
    matcher recognises a written brand by this name ("Dolo 650" = product "Dolo"
    + strength hint 650), as with the C-DAC product names.
    """
    words = [w for w in brand_name.split() if not re.fullmatch(r"\d+(?:\.\d+)?", w)]
    return " ".join(words) or brand_name


def _generic_name(composition: str, dose_form: str) -> str:
    # "Ibuprofen 400 mg + Paracetamol 325 mg" + "Oral tablet"
    #   -> "Ibuprofen 400 mg and Paracetamol 325 mg oral tablet" (the C-DAC naming style)
    parts = [p.strip() for p in composition.split("+")]
    return " and ".join(parts) + " " + dose_form[0].lower() + dose_form[1:]


def build_rows(demo: list[dict]) -> tuple[list[dict], list[dict]]:
    """Convert demo rows to the importer's catalogue and group rows."""
    generic_ids: "OrderedDict[tuple, str]" = OrderedDict()
    supplier_ids: dict[str, str] = {}
    members: dict[str, list[dict]] = {}
    for row in demo:
        key = (row["dosage_form"], row["release_type"])
        if key not in DOSE_FORMS:
            raise DemoDataError(f"line {row['_line']}: no dose form mapping for {key}")
        gkey = (row["composition"].lower(), DOSE_FORMS[key])
        generic_ids.setdefault(gkey, f"DEMO-G{len(generic_ids) + 1:02d}")
        supplier_ids.setdefault(row["manufacturer"], f"demo-s-{_slug(row['manufacturer'])}"[:64])
        members.setdefault(generic_ids[gkey], []).append(row)

    catalogue, groups = [], []
    for (composition, dose_form), gid in generic_ids.items():
        rows = members[gid]
        first = rows[0]
        group_id = gid.replace("DEMO-G", "DEMO-CG")
        generic_name = _generic_name(first["composition"], dose_form)
        first_ingredient = first["composition"].split()[0].lower()
        category = CATEGORIES.get(first_ingredient, "Other")
        if len(rows) > 4:
            raise DemoDataError(f"{generic_name}: {len(rows)} brands; comparison groups hold at most 4")
        shared = {
            "cdci_generic_identifier": gid,
            "generic_name": generic_name,
            "substance_identifiers": "",
            "route_of_administration_codes": "",
            "dose_form_identifiers": "",
            "dose_form_names": dose_form,
            "therapeutic_role": "",
            "demo_category": category,
        }
        groups.append(shared | {
            "comparison_group_id": group_id,
            "selected_brand_count": str(len(rows)),
            "available_source_brand_count": str(len(rows)),
            "selection_rule": "Every brand in the demo list with this composition, dosage form and release type",
            "comparison_scope": "Same listed composition and dosage form in the demo list",
            "_line": first["_line"],
        })
        for position, row in enumerate(rows, start=1):
            catalogue.append(shared | {
                "comparison_group_id": group_id,
                "comparison_position": str(position),
                "brand_identifier": f"demo-b-{_slug(row['brand_name'])}"[:64],
                "brand_name": row["brand_name"],
                "cdci_product_identifier": f"demo-p-{_slug(_product_name(row['brand_name']))}"[:64],
                "product_name": _product_name(row["brand_name"]),
                "cdci_supplier_identifier": supplier_ids[row["manufacturer"]],
                "supplier_name": row["manufacturer"],
                "supplier_country": "India",
                "indication": "",
                "contra_indication": "",
                "interaction_with_drugs": "",
                "classification_of_drugs": "",
                "generic_source_regulatory": "",
                "generic_last_updated_on": "",
                "license_number": "",
                "license_status": "UNKNOWN",
                "excipient": "",
                "brand_last_updated_on": "",
                "data_source": DATA_SOURCE,
                "comparison_note": "",
                "_line": row["_line"],
            })
    # Same shape as the C-DAC files, so the importer's validation applies unchanged
    assert all(set(r) - {"_line"} == set(CATALOGUE_COLUMNS) for r in catalogue)
    assert all(set(g) - {"_line"} == set(GROUP_COLUMNS) for g in groups)
    return catalogue, groups


def prepare(path: Path = DEMO_FILE) -> Validated:
    catalogue, groups = build_rows(read_demo(path))
    data = validate(catalogue, groups, group_size=None)
    if data.rejected or data.errors:
        raise DemoDataError("Demo data failed validation:\n  " + "\n  ".join(data.rejected + data.errors))
    return data


def status() -> dict:
    engine = get_engine()
    wait_for_database(engine, timeout_seconds=20)
    with engine.connect() as conn:
        exists = conn.execute(text("SELECT to_regclass('public.brands') IS NOT NULL")).scalar_one()
        if not exists:
            return {"database_host": database_host(), "schema": "missing"}
        sources = dict(conn.execute(text("SELECT data_source, count(*) FROM brands GROUP BY data_source")).all())
        aliases = conn.execute(text("SELECT count(*) FROM medicine_aliases")).scalar_one()
        return {"database_host": database_host(), "schema": "present", "brands_by_source": sources,
                "alias_rows": aliases} | verify(conn)


def import_demo(dry_run: bool = False, path: Path = DEMO_FILE) -> int:
    data = prepare(path)
    print(f"Demo list: {len(data.catalogue)} brands in {len(data.groups)} comparison groups. Validation passed.")
    for line in data.warnings:
        print(f"  WARNING {line}")
    if dry_run:
        return 0

    engine = get_engine()
    print(f"Connecting to database host {database_host()!r} ...")
    wait_for_database(engine, timeout_seconds=60)  # a sleeping Neon database can take a few seconds
    try:
        with engine.begin() as conn:  # one transaction; rolls back on any error
            apply_schema(conn)
            other = conn.execute(
                text("SELECT count(*) FROM brands WHERE data_source <> :src"), {"src": DATA_SOURCE}
            ).scalar_one()
            if other:
                raise DemoDataError(
                    f"The database already holds {other} brands from another dataset (e.g. C-DAC). "
                    "Use an empty database for the public demo; nothing was written."
                )
            summary = write(conn, data, path, path)
    except DemoDataError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 3
    except Exception as exc:  # noqa: BLE001 - report and exit non-zero
        print(f"Import failed and was rolled back: {exc}", file=sys.stderr)
        return 1
    print("Import committed:")
    for table, counts in summary.items():
        print(f"  {table:<24} {counts}")

    # A curated brand alias may name a brand that the demo list itself contains
    # (e.g. "Lipitor"). Catalogue brands are never curated, so those rows are
    # left out here; the demo product name already finds the brand.
    products = {normalize_alias(r["product_name"]) for r in data.catalogue}
    curated = []
    for r in load_curated_aliases():
        if r["alias_type"] == "brand_name" and normalize_alias(r["alias"]) in products:
            print(f"  Curated brand alias {r['alias']!r} skipped: it is a product in the demo list")
        else:
            curated.append(r)
    try:
        with engine.begin() as conn:
            alias_summary = sync_aliases(conn, curated_rows=curated)
        print(f"Aliases rebuilt: {alias_summary['ingredients']} ingredients, "
              f"{sum(alias_summary['aliases'].values())} alias rows")
    except AliasSyncError as exc:
        print(f"Alias sync refused (search falls back to plain names): {exc}", file=sys.stderr)
        return 1
    with engine.connect() as conn:
        print(f"Database checks: {json.dumps(verify(conn), indent=2)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load the MediMatch demo list into PostgreSQL.")
    sub = parser.add_subparsers(dest="command", required=True)
    imp = sub.add_parser("import", help="Create tables, import the demo list and build aliases")
    imp.add_argument("--dry-run", action="store_true", help="Validate only; do not connect to the database")
    imp.add_argument("--file", type=Path, default=DEMO_FILE)
    sub.add_parser("status", help="Read-only summary of the database")
    args = parser.parse_args(argv)
    try:
        if args.command == "status":
            print(json.dumps(status(), indent=2, default=str))
            return 0
        return import_demo(dry_run=args.dry_run, path=args.file)
    except (DemoDataError, RuntimeError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
