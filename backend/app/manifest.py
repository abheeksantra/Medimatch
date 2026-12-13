"""SHA-256 manifest for the C-DAC catalogue source files.

The CSVs themselves are kept out of git (redistribution terms unclear), but
``data/cdci/manifest.json`` IS committed. It records each file's SHA-256,
size and row count plus the expected entity counts, so anyone who supplies
the files locally can prove they have exactly the dataset this project was
built and tested with.

Usage (from the backend folder):

    .\\.venv\\Scripts\\python.exe -m app.manifest check    # verify local files
    .\\.venv\\Scripts\\python.exe -m app.manifest create   # (re)write manifest.json
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "cdci"
MANIFEST_PATH = DATA_DIR / "manifest.json"
CATALOGUE_NAME = "demo_catalogue_joined.csv"
GROUPS_NAME = "comparison_groups.csv"
REPORT_NAME = "README_SELECTION_REPORT.md"
REQUIRED_FILES = (CATALOGUE_NAME, GROUPS_NAME)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _csv_rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def expected_counts(catalogue: Path, groups: Path) -> dict:
    rows = _csv_rows(catalogue)
    return {
        "brands": len({r["brand_identifier"] for r in rows}),
        "generics": len({r["cdci_generic_identifier"] for r in rows}),
        "products": len({r["cdci_product_identifier"] for r in rows}),
        "suppliers": len({r["cdci_supplier_identifier"] for r in rows}),
        "comparison_groups": len(_csv_rows(groups)),
        "comparison_group_brands": len(rows),
    }


def build_manifest(data_dir: Path = DATA_DIR) -> dict:
    files = []
    for name in (CATALOGUE_NAME, GROUPS_NAME, REPORT_NAME):
        path = data_dir / name
        if not path.exists():
            if name in REQUIRED_FILES:
                raise FileNotFoundError(path)
            continue
        entry = {"name": name, "sha256": sha256_file(path), "bytes": path.stat().st_size}
        if name.endswith(".csv"):
            entry["data_rows"] = len(_csv_rows(path))
        files.append(entry)
    return {
        "dataset": "MediMatch C-DAC CDCI catalogue sample (1,200 brands / 300 comparison groups)",
        "source": "C-DAC CDCI Flat Files (supplied by project owner; not redistributed in git)",
        "hash_algorithm": "sha256",
        "created_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "files": files,
        "expected_counts": expected_counts(data_dir / CATALOGUE_NAME, data_dir / GROUPS_NAME),
    }


def load_manifest(path: Path = MANIFEST_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@dataclass
class FileCheck:
    ok: bool = True
    problems: list[str] = field(default_factory=list)
    checked: list[str] = field(default_factory=list)


def check_files(paths: dict[str, Path], manifest: dict) -> FileCheck:
    """Compare files (manifest name -> actual path) against the manifest."""
    result = FileCheck()
    entries = {f["name"]: f for f in manifest["files"]}
    for name, path in paths.items():
        entry = entries.get(name)
        if entry is None:
            result.problems.append(f"{name}: not listed in manifest")
            continue
        if not path.exists():
            result.problems.append(f"{name}: file not found at {path}")
            continue
        actual = sha256_file(path)
        if actual != entry["sha256"]:
            result.problems.append(f"{name}: SHA-256 mismatch (expected {entry['sha256'][:16]}..., got {actual[:16]}...)")
        elif path.stat().st_size != entry["bytes"]:
            result.problems.append(f"{name}: size mismatch")
        else:
            result.checked.append(name)
    result.ok = not result.problems
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create or check the catalogue SHA-256 manifest.")
    parser.add_argument("command", choices=["create", "check"])
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--manifest", type=Path, default=MANIFEST_PATH)
    args = parser.parse_args(argv)

    if args.command == "create":
        try:
            manifest = build_manifest(args.data_dir)
        except FileNotFoundError as exc:
            print(f"ERROR: required file missing: {exc}", file=sys.stderr)
            return 2
        args.manifest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {args.manifest}")
        for f in manifest["files"]:
            print(f"  {f['sha256']}  {f['name']}")
        print(f"  expected counts: {manifest['expected_counts']}")
        return 0

    if not args.manifest.exists():
        print(f"ERROR: manifest not found: {args.manifest}", file=sys.stderr)
        return 2
    manifest = load_manifest(args.manifest)
    paths = {f["name"]: args.data_dir / f["name"] for f in manifest["files"]}
    result = check_files(paths, manifest)
    for name in result.checked:
        print(f"OK        {name}")
    for problem in result.problems:
        print(f"MISMATCH  {problem}")
    print("All files match the manifest." if result.ok else "Files do NOT match the manifest.")
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())
