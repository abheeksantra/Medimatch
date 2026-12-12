"""Import the C-DAC demo catalogue into PostgreSQL.

Usage (from the backend folder):

    .\\.venv\\Scripts\\python.exe -m app.importer            # import
    .\\.venv\\Scripts\\python.exe -m app.importer --dry-run  # validate only

By default it reads ``data/cdci/demo_catalogue_joined.csv`` and
``data/cdci/comparison_groups.csv``; pass ``--catalogue`` / ``--groups`` to
use other paths.

Behaviour
---------
* Every row is validated before anything is written. If any row is rejected
  or any group check fails, the import stops and nothing is written.
* Everything is written in ONE transaction: either the whole dataset is
  imported or nothing changes.
* Idempotent: rows are upserted by their C-DAC identifier. Re-running with
  the same files changes nothing (rows are only updated when a value differs).
* Only catalogue tables are touched. Brands, suppliers etc. that are not in
  the files are left alone; group membership is only synchronised for the
  groups present in the files.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .aliases import AliasSyncError, sync_aliases
from .catalogue_db import apply_schema, wait_for_database
from .database import database_host, get_engine, is_local_database
from .manifest import CATALOGUE_NAME, GROUPS_NAME, MANIFEST_PATH, check_files, load_manifest

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "cdci"
DEFAULT_CATALOGUE = DATA_DIR / "demo_catalogue_joined.csv"
DEFAULT_GROUPS = DATA_DIR / "comparison_groups.csv"

CATALOGUE_COLUMNS = [
    "comparison_group_id", "comparison_position", "demo_category", "brand_identifier", "brand_name",
    "cdci_product_identifier", "product_name", "cdci_supplier_identifier", "supplier_name",
    "supplier_country", "cdci_generic_identifier", "generic_name", "substance_identifiers",
    "route_of_administration_codes", "dose_form_identifiers", "dose_form_names", "therapeutic_role",
    "indication", "contra_indication", "interaction_with_drugs", "classification_of_drugs",
    "generic_source_regulatory", "generic_last_updated_on", "license_number", "license_status",
    "excipient", "brand_last_updated_on", "data_source", "comparison_note",
]
GROUP_COLUMNS = [
    "comparison_group_id", "cdci_generic_identifier", "generic_name", "substance_identifiers",
    "route_of_administration_codes", "dose_form_identifiers", "dose_form_names", "therapeutic_role",
    "demo_category", "selected_brand_count", "available_source_brand_count", "selection_rule",
    "comparison_scope",
]
CATALOGUE_REQUIRED = [
    "comparison_group_id", "comparison_position", "demo_category", "brand_identifier", "brand_name",
    "cdci_product_identifier", "product_name", "cdci_supplier_identifier", "supplier_name",
    "cdci_generic_identifier", "generic_name", "license_status", "data_source",
]
GROUP_REQUIRED = ["comparison_group_id", "cdci_generic_identifier", "generic_name", "demo_category", "selected_brand_count"]
ID_COLUMNS = ["comparison_group_id", "brand_identifier", "cdci_product_identifier", "cdci_supplier_identifier", "cdci_generic_identifier"]
ID_RE = re.compile(r"^[0-9A-Za-z._-]{1,64}$")
GROUP_SIZE = 4

GENERIC_FIELDS = [
    "generic_name", "substance_identifiers", "route_of_administration_codes", "dose_form_identifiers",
    "dose_form_names", "therapeutic_role", "indication", "contra_indication", "interaction_with_drugs",
    "classification_of_drugs", "generic_source_regulatory", "generic_last_updated_on",
]
# Fields that appear in both files and must agree
SHARED_GROUP_FIELDS = [
    "cdci_generic_identifier", "generic_name", "substance_identifiers", "route_of_administration_codes",
    "dose_form_identifiers", "dose_form_names", "therapeutic_role", "demo_category",
]


class ImportValidationError(Exception):
    pass


@dataclass
class Validated:
    catalogue: list[dict]
    groups: list[dict]
    rejected: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _read_csv(path: Path, expected: list[str]) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        headers = reader.fieldnames or []
        missing = [c for c in expected if c not in headers]
        extra = [c for c in headers if c not in expected]
        if missing or extra:
            raise ImportValidationError(f"{path.name}: unexpected headers. Missing={missing} extra={extra}")
        rows = []
        for line_no, row in enumerate(reader, start=2):
            if None in row:  # more cells than headers
                raise ImportValidationError(f"{path.name} line {line_no}: more values than headers")
            rows.append({k: (v or "").strip() for k, v in row.items()} | {"_line": line_no})
        return rows


def _parse_date(value: str) -> dt.date | None:
    if not value:
        return None
    return dt.datetime.strptime(value, "%Y%m%d").date()


def _blank_to_none(value: str) -> str | None:
    return value or None


def validate(catalogue: list[dict], groups: list[dict], group_size: int | None = GROUP_SIZE) -> Validated:
    """Check the rows. ``group_size=None`` allows 1-4 brands per group (the demo list)."""
    result = Validated(catalogue=[], groups=[])

    # ---- Row-level checks: rejected rows are reported, the import then aborts
    for row in catalogue:
        problems = [f"missing {c}" for c in CATALOGUE_REQUIRED if not row[c]]
        problems += [f"bad identifier {c}={row[c]!r}" for c in ID_COLUMNS if row[c] and not ID_RE.match(row[c])]
        if row["comparison_position"] and row["comparison_position"] not in {"1", "2", "3", "4"}:
            problems.append(f"comparison_position={row['comparison_position']!r}")
        for col in ("generic_last_updated_on", "brand_last_updated_on"):
            try:
                _parse_date(row[col])
            except ValueError:
                problems.append(f"bad date {col}={row[col]!r}")
        if problems:
            result.rejected.append(f"catalogue line {row['_line']}: " + "; ".join(problems))
        else:
            result.catalogue.append(row)

    for row in groups:
        problems = [f"missing {c}" for c in GROUP_REQUIRED if not row[c]]
        problems += [
            f"bad identifier {c}={row[c]!r}"
            for c in ("comparison_group_id", "cdci_generic_identifier")
            if row[c] and not ID_RE.match(row[c])
        ]
        for col in ("selected_brand_count", "available_source_brand_count"):
            if row[col] and not row[col].isdigit():
                problems.append(f"{col}={row[col]!r} is not a whole number")
        if problems:
            result.rejected.append(f"groups line {row['_line']}: " + "; ".join(problems))
        else:
            result.groups.append(row)

    cat, grp, err = result.catalogue, result.groups, result.errors

    # ---- Duplicate identifiers
    for key, label in (("brand_identifier", "brand identifier"), ("brand_name", "brand name")):
        dupes = [k for k, n in Counter(r[key] for r in cat).items() if n > 1]
        if dupes:
            err.append(f"duplicate {label}s in catalogue: {dupes[:10]}")
    dupes = [k for k, n in Counter(g["comparison_group_id"] for g in grp).items() if n > 1]
    if dupes:
        err.append(f"duplicate comparison_group_id in groups file: {dupes[:10]}")
    dupes = [k for k, n in Counter(g["cdci_generic_identifier"] for g in grp).items() if n > 1]
    if dupes:
        err.append(f"generic identifier used by more than one group: {dupes[:10]}")

    # ---- Each entity's attributes must be identical wherever its id appears
    def consistent(id_col: str, fields: list[str], label: str) -> None:
        seen: dict[str, set] = defaultdict(set)
        for r in cat:
            seen[r[id_col]].add(tuple(r[f] for f in fields))
        bad = [k for k, v in seen.items() if len(v) > 1]
        if bad:
            err.append(f"{label} with conflicting values for {fields}: {bad[:10]}")

    consistent("cdci_product_identifier", ["product_name"], "products")
    consistent("cdci_supplier_identifier", ["supplier_name", "supplier_country"], "suppliers")
    consistent("cdci_generic_identifier", GENERIC_FIELDS, "generics")
    consistent("comparison_group_id", ["comparison_note", "demo_category"], "groups")

    # ---- Comparison group references and structure
    group_by_id = {g["comparison_group_id"]: g for g in grp}
    members: dict[str, list[dict]] = defaultdict(list)
    for r in cat:
        members[r["comparison_group_id"]].append(r)
    unresolved = sorted(set(members) - set(group_by_id))
    if unresolved:
        err.append(f"catalogue rows reference unknown comparison groups: {unresolved[:10]}")
    for gid, g in group_by_id.items():
        rows = members.get(gid, [])
        if group_size is not None and len(rows) != group_size:
            err.append(f"{gid}: has {len(rows)} brand records, expected {group_size}")
        elif not 1 <= len(rows) <= GROUP_SIZE:
            err.append(f"{gid}: has {len(rows)} brand records, expected 1 to {GROUP_SIZE}")
        if g["selected_brand_count"] and int(g["selected_brand_count"]) != len(rows):
            err.append(f"{gid}: selected_brand_count={g['selected_brand_count']} but {len(rows)} rows found")
        if sorted(r["comparison_position"] for r in rows) != [str(i) for i in range(1, len(rows) + 1)]:
            err.append(f"{gid}: positions are not 1..{len(rows)}")
        generics = {r["cdci_generic_identifier"] for r in rows}
        if len(generics) > 1:
            err.append(f"{gid}: brands have different generic identifiers {sorted(generics)}")
        for r in rows:
            for f in SHARED_GROUP_FIELDS:
                if r[f] != g[f]:
                    err.append(f"{gid}: catalogue line {r['_line']} {f} disagrees with groups file")
                    break
        for col in ("cdci_product_identifier", "cdci_supplier_identifier", "brand_name"):
            if len({r[col] for r in rows}) != len(rows):
                result.warnings.append(f"{gid}: {col} is not distinct within the group")

    statuses = Counter(r["license_status"] for r in cat)
    if set(statuses) != {"UNKNOWN"}:
        result.warnings.append(f"license_status values other than UNKNOWN present: {dict(statuses)}")
    return result


# --------------------------------------------------------------------------
# Database writes
# --------------------------------------------------------------------------

STAGING_DDL = [
    "CREATE TEMP TABLE stage_suppliers (supplier_id TEXT PRIMARY KEY, supplier_name TEXT, country TEXT) ON COMMIT DROP",
    "CREATE TEMP TABLE stage_products (product_id TEXT PRIMARY KEY, product_name TEXT) ON COMMIT DROP",
    """CREATE TEMP TABLE stage_generics (
        generic_id TEXT PRIMARY KEY, generic_name TEXT, substance_identifiers TEXT,
        route_of_administration_codes TEXT, dose_form_identifiers TEXT, dose_form_names TEXT,
        therapeutic_role TEXT, indication TEXT, contra_indication TEXT, interaction_with_drugs TEXT,
        classification_of_drugs TEXT, source_regulatory TEXT, source_last_updated_on DATE) ON COMMIT DROP""",
    """CREATE TEMP TABLE stage_brands (
        brand_id TEXT PRIMARY KEY, brand_name TEXT, product_id TEXT, supplier_id TEXT, generic_id TEXT,
        license_number TEXT, license_status TEXT, excipient TEXT, source_last_updated_on DATE,
        data_source TEXT) ON COMMIT DROP""",
    """CREATE TEMP TABLE stage_groups (
        group_id TEXT PRIMARY KEY, generic_id TEXT, demo_category TEXT, selected_brand_count SMALLINT,
        available_source_brand_count INTEGER, selection_rule TEXT, comparison_scope TEXT,
        comparison_note TEXT) ON COMMIT DROP""",
    """CREATE TEMP TABLE stage_group_brands (
        group_id TEXT, brand_id TEXT, generic_id TEXT, position SMALLINT,
        PRIMARY KEY (group_id, brand_id)) ON COMMIT DROP""",
]


def _upsert(conn: Connection, table: str, key: str, columns: list[str]) -> dict:
    """Insert new rows, update changed rows, leave identical rows untouched."""
    cols = ", ".join([key] + columns)
    sets = ", ".join(f"{c} = EXCLUDED.{c}" for c in columns)
    changed = " OR ".join(f"t.{c} IS DISTINCT FROM EXCLUDED.{c}" for c in columns)
    sql = (
        f"INSERT INTO {table} AS t ({cols}) SELECT {cols} FROM stage_{table} "
        f"ON CONFLICT ({key}) DO UPDATE SET {sets}, updated_at = now() WHERE {changed} "
        f"RETURNING (xmax = 0) AS inserted"
    )
    flags = [row.inserted for row in conn.execute(text(sql))]
    staged = conn.execute(text(f"SELECT count(*) FROM stage_{table}")).scalar_one()
    inserted = sum(1 for f in flags if f)
    updated = len(flags) - inserted
    return {"in_file": staged, "inserted": inserted, "updated": updated, "unchanged": staged - inserted - updated}


def _json_value(value):
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()
    raise TypeError(f"cannot stage {type(value).__name__}")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(conn: Connection, data: Validated, catalogue_path: Path, groups_path: Path, manifest_verified: bool = False) -> dict:
    for ddl in STAGING_DDL:
        conn.execute(text(ddl))

    cat = data.catalogue
    first = {}
    for r in cat:  # one representative row per entity (validated consistent)
        first.setdefault(("s", r["cdci_supplier_identifier"]), r)
        first.setdefault(("p", r["cdci_product_identifier"]), r)
        first.setdefault(("g", r["cdci_generic_identifier"]), r)

    suppliers = [
        {"supplier_id": k[1], "supplier_name": r["supplier_name"], "country": _blank_to_none(r["supplier_country"])}
        for k, r in first.items() if k[0] == "s"
    ]
    products = [{"product_id": k[1], "product_name": r["product_name"]} for k, r in first.items() if k[0] == "p"]
    generics = [
        {
            "generic_id": k[1],
            "generic_name": r["generic_name"],
            "substance_identifiers": _blank_to_none(r["substance_identifiers"]),
            "route_of_administration_codes": _blank_to_none(r["route_of_administration_codes"]),
            "dose_form_identifiers": _blank_to_none(r["dose_form_identifiers"]),
            "dose_form_names": _blank_to_none(r["dose_form_names"]),
            "therapeutic_role": _blank_to_none(r["therapeutic_role"]),
            "indication": _blank_to_none(r["indication"]),
            "contra_indication": _blank_to_none(r["contra_indication"]),
            "interaction_with_drugs": _blank_to_none(r["interaction_with_drugs"]),
            "classification_of_drugs": _blank_to_none(r["classification_of_drugs"]),
            "source_regulatory": _blank_to_none(r["generic_source_regulatory"]),
            "source_last_updated_on": _parse_date(r["generic_last_updated_on"]),
        }
        for k, r in first.items() if k[0] == "g"
    ]
    brands = [
        {
            "brand_id": r["brand_identifier"],
            "brand_name": r["brand_name"],
            "product_id": r["cdci_product_identifier"],
            "supplier_id": r["cdci_supplier_identifier"],
            "generic_id": r["cdci_generic_identifier"],
            "license_number": _blank_to_none(r["license_number"]),
            "license_status": r["license_status"],
            "excipient": _blank_to_none(r["excipient"]),
            "source_last_updated_on": _parse_date(r["brand_last_updated_on"]),
            "data_source": r["data_source"],
        }
        for r in cat
    ]
    note_by_group = {r["comparison_group_id"]: _blank_to_none(r["comparison_note"]) for r in cat}
    groups = [
        {
            "group_id": g["comparison_group_id"],
            "generic_id": g["cdci_generic_identifier"],
            "demo_category": g["demo_category"],
            "selected_brand_count": int(g["selected_brand_count"]),
            "available_source_brand_count": int(g["available_source_brand_count"]) if g["available_source_brand_count"] else None,
            "selection_rule": _blank_to_none(g["selection_rule"]),
            "comparison_scope": _blank_to_none(g["comparison_scope"]),
            "comparison_note": note_by_group.get(g["comparison_group_id"]),
        }
        for g in data.groups
    ]
    memberships = [
        {
            "group_id": r["comparison_group_id"],
            "brand_id": r["brand_identifier"],
            "generic_id": r["cdci_generic_identifier"],
            "position": int(r["comparison_position"]),
        }
        for r in cat
    ]

    def stage(table: str, rows: list[dict]) -> None:
        # One statement per table (rows sent as a JSON array) instead of one
        # round trip per row: matters for remote databases such as Neon.
        if not rows:
            return
        cols = ", ".join(rows[0])
        conn.execute(
            text(
                f"INSERT INTO stage_{table} ({cols}) SELECT {cols} "
                f"FROM jsonb_populate_recordset(NULL::stage_{table}, CAST(:rows AS jsonb))"
            ),
            {"rows": json.dumps(rows, default=_json_value)},
        )

    stage("suppliers", suppliers)
    stage("products", products)
    stage("generics", generics)
    stage("brands", brands)
    stage("groups", groups)
    stage("group_brands", memberships)
    conn.execute(text("ALTER TABLE stage_groups RENAME TO stage_comparison_groups"))

    summary = {
        "suppliers": _upsert(conn, "suppliers", "supplier_id", ["supplier_name", "country"]),
        "products": _upsert(conn, "products", "product_id", ["product_name"]),
        "generics": _upsert(conn, "generics", "generic_id", [k for k in generics[0] if k != "generic_id"]),
        "brands": _upsert(conn, "brands", "brand_id", [k for k in brands[0] if k != "brand_id"]),
        "comparison_groups": _upsert(conn, "comparison_groups", "group_id", [k for k in groups[0] if k != "group_id"]),
    }

    # Group membership: only for the groups in the files, remove stale links,
    # then insert/update. The size trigger is checked at COMMIT.
    removed = conn.execute(
        text(
            """DELETE FROM comparison_group_brands m
               WHERE m.group_id IN (SELECT group_id FROM stage_comparison_groups)
                 AND NOT EXISTS (SELECT 1 FROM stage_group_brands s
                                 WHERE s.group_id = m.group_id AND s.brand_id = m.brand_id
                                   AND s.generic_id = m.generic_id)"""
        )
    ).rowcount
    flags = [
        row.inserted
        for row in conn.execute(
            text(
                """INSERT INTO comparison_group_brands AS t (group_id, brand_id, generic_id, position)
                   SELECT group_id, brand_id, generic_id, position FROM stage_group_brands
                   ON CONFLICT (group_id, brand_id) DO UPDATE SET position = EXCLUDED.position
                   WHERE t.position IS DISTINCT FROM EXCLUDED.position
                   RETURNING (xmax = 0) AS inserted"""
            )
        )
    ]
    ins = sum(1 for f in flags if f)
    summary["comparison_group_brands"] = {
        "in_file": len(memberships),
        "inserted": ins,
        "updated": len(flags) - ins,
        "removed": removed,
        "unchanged": len(memberships) - len(flags),
    }

    conn.execute(
        text(
            """INSERT INTO dataset_imports (catalogue_file, catalogue_sha256, groups_file, groups_sha256, summary)
               VALUES (:cf, :cs, :gf, :gs, CAST(:summary AS JSONB))"""
        ),
        {
            "cf": catalogue_path.name,
            "cs": _sha256(catalogue_path),
            "gf": groups_path.name,
            "gs": _sha256(groups_path),
            "summary": json.dumps(summary | {"manifest_verified": manifest_verified}),
        },
    )
    return summary


def verify(conn: Connection) -> dict:
    """Post-import checks run against the database itself."""
    q = lambda sql: conn.execute(text(sql)).scalar_one()  # noqa: E731
    return {
        "table_counts": {
            t: q(f"SELECT count(*) FROM {t}")
            for t in ("brands", "generics", "products", "suppliers", "comparison_groups", "comparison_group_brands")
        },
        "groups_without_exactly_4_brands": q(
            """SELECT count(*) FROM comparison_groups g
               WHERE (SELECT count(*) FROM comparison_group_brands m WHERE m.group_id = g.group_id) <> 4"""
        ),
        "groups_with_wrong_brand_count": q(
            """SELECT count(*) FROM comparison_groups g
               WHERE (SELECT count(*) FROM comparison_group_brands m WHERE m.group_id = g.group_id)
                     <> g.selected_brand_count"""
        ),
        "groups_with_mixed_generics": q(
            """SELECT count(*) FROM (SELECT m.group_id FROM comparison_group_brands m
               JOIN brands b ON b.brand_id = m.brand_id
               GROUP BY m.group_id HAVING count(DISTINCT b.generic_id) > 1) x"""
        ),
        "brands_not_in_any_group": q(
            "SELECT count(*) FROM brands b WHERE NOT EXISTS (SELECT 1 FROM comparison_group_brands m WHERE m.brand_id = b.brand_id)"
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Import the C-DAC demo catalogue into PostgreSQL.")
    parser.add_argument("--catalogue", type=Path, default=DEFAULT_CATALOGUE)
    parser.add_argument("--groups", type=Path, default=DEFAULT_GROUPS)
    parser.add_argument("--dry-run", action="store_true", help="Validate the files without writing to the database")
    parser.add_argument("--manifest", type=Path, default=MANIFEST_PATH, help="SHA-256 manifest to check the files against")
    parser.add_argument(
        "--allow-remote-database", action="store_true",
        help="Import into a database that is not on this computer. The C-DAC files' redistribution "
             "terms are unclear, so this is refused by default.",
    )
    parser.add_argument(
        "--skip-manifest", action="store_true",
        help="Import files that are not in the manifest (e.g. a new dataset version). Recorded in the import log.",
    )
    args = parser.parse_args(argv)

    # ---- File integrity against the committed SHA-256 manifest
    manifest = None
    if args.skip_manifest:
        print("Manifest check SKIPPED (--skip-manifest).")
    elif not args.manifest.exists():
        print(f"ERROR: manifest not found: {args.manifest} (use --skip-manifest to import anyway)", file=sys.stderr)
        return 2
    else:
        manifest = load_manifest(args.manifest)
        files = check_files({CATALOGUE_NAME: args.catalogue, GROUPS_NAME: args.groups}, manifest)
        for problem in files.problems:
            print(f"  MANIFEST {problem}")
        if not files.ok:
            print("Files do not match the SHA-256 manifest: nothing was written.", file=sys.stderr)
            return 1
        print(f"SHA-256 manifest check passed for {', '.join(files.checked)}.")

    try:
        catalogue = _read_csv(args.catalogue, CATALOGUE_COLUMNS)
        groups = _read_csv(args.groups, GROUP_COLUMNS)
    except (OSError, ImportValidationError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    data = validate(catalogue, groups)
    print(f"Read {len(catalogue)} catalogue rows and {len(groups)} group rows.")
    print(
        "Distinct in file: "
        f"brands={len({r['brand_identifier'] for r in data.catalogue})}, "
        f"generics={len({r['cdci_generic_identifier'] for r in data.catalogue})}, "
        f"products={len({r['cdci_product_identifier'] for r in data.catalogue})}, "
        f"suppliers={len({r['cdci_supplier_identifier'] for r in data.catalogue})}, "
        f"groups={len(data.groups)}, group-brand links={len(data.catalogue)}"
    )
    print(f"Rejected records: {len(data.rejected)}")
    for line in data.rejected[:50]:
        print(f"  REJECTED {line}")
    for line in data.warnings:
        print(f"  WARNING {line}")
    for line in data.errors[:50]:
        print(f"  ERROR {line}")
    if data.rejected or data.errors:
        print("Validation failed: nothing was written to the database.", file=sys.stderr)
        return 1
    if manifest:
        found = {
            "brands": len({r["brand_identifier"] for r in data.catalogue}),
            "generics": len({r["cdci_generic_identifier"] for r in data.catalogue}),
            "products": len({r["cdci_product_identifier"] for r in data.catalogue}),
            "suppliers": len({r["cdci_supplier_identifier"] for r in data.catalogue}),
            "comparison_groups": len(data.groups),
            "comparison_group_brands": len(data.catalogue),
        }
        if found != manifest["expected_counts"]:
            print(f"Counts {found} differ from manifest {manifest['expected_counts']}: nothing was written.", file=sys.stderr)
            return 1
    print("Validation passed.")
    if args.dry_run:
        return 0

    if not is_local_database() and not args.allow_remote_database:
        print(
            f"REFUSED: the database host {database_host()!r} is not on this computer. The C-DAC catalogue's "
            "redistribution licence is unconfirmed, so it is only imported into a local database. "
            "For a public deployment use the demo list: python -m app.demo_catalogue import",
            file=sys.stderr,
        )
        return 3

    engine = get_engine()
    wait_for_database(engine)
    try:
        with engine.begin() as conn:  # single transaction; rolls back on any error
            apply_schema(conn)
            summary = write(conn, data, args.catalogue, args.groups, manifest_verified=manifest is not None)
    except Exception as exc:  # noqa: BLE001 - report and exit non-zero
        print(f"Import failed and was rolled back: {exc}", file=sys.stderr)
        return 1

    print("Import committed:")
    for table, counts in summary.items():
        print(f"  {table:<24} {counts}")
    try:
        with engine.begin() as conn:  # separate transaction: the catalogue import stands on its own
            alias_summary = sync_aliases(conn)
        print(f"Aliases rebuilt: {alias_summary['ingredients']} ingredients, {sum(alias_summary['aliases'].values())} alias rows")
    except AliasSyncError as exc:
        print(f"Alias sync refused (catalogue import kept): {exc}", file=sys.stderr)
    with engine.connect() as conn:
        checks = verify(conn)
    print(f"Database checks: {json.dumps(checks, indent=2)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
