"""Medicine aliases: building the alias tables and resolving search queries.

Two parts:

* ``sync_aliases`` rebuilds the derived tables (``ingredients``,
  ``generic_ingredients``, ``generic_formulations``) from the C-DAC generic
  names and loads ``medicine_aliases`` from two sources: the catalogue itself
  (every ingredient name and C-DAC product name, approved because they are the
  source data) and the reviewed list in ``data/aliases/curated_aliases.csv``,
  whose rows keep their review status. The C-DAC tables are only read.

* ``resolve_query`` turns search text into an identity: ingredients and the
  exact strength, dosage form, route and release it names. Only approved
  aliases are used. Text similarity is used solely by ``suggest_correction``,
  which proposes a spelling; it never changes which records are returned.

CLI::

    python -m app.aliases sync              # rebuild from the catalogue + curated CSV
    python -m app.aliases list [--status pending]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
import csv
from difflib import SequenceMatcher
from typing import Optional

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .rx_parser import (
    FORM_PATTERNS,
    LABELS,
    RELEASE_PATTERNS,
    ROUTE_PATTERNS,
    SALT_WORDS,
    Strength,
    find_strengths,
    load_curated_aliases,
)

SHORTHANDS_FILE = Path(__file__).resolve().parent.parent / "data" / "aliases" / "combination_shorthands.csv"

ALIAS_TYPE_LABELS = {
    "generic_name": "Generic / active ingredient name",
    "brand_name": "Brand name",
    "synonym": "Synonym (alternative ingredient name)",
    "spelling_variant": "Spelling correction",
    "ocr_variant": "OCR error correction",
}
CURATED_TYPES = {"synonym", "brand_name", "spelling_variant", "ocr_variant"}
VARIANT_TYPES = {"spelling_variant", "ocr_variant"}
REVIEW_STATUSES = {"approved", "pending", "rejected"}

# When one text matches aliases of several types, the most specific identity wins
_TYPE_PRIORITY = ["generic_name", "synonym", "brand_name", "spelling_variant", "ocr_variant"]

VARIANT_MARGIN = 0.05        # a variant must be clearly closest to its own target
SUGGEST_MIN_RATIO = 0.85     # "did you mean" threshold
SUGGEST_MARGIN = 0.04
SUGGEST_MIN_LENGTH = 5
CONNECTOR_WORDS = {"and", "with", "plus", "+", "&", "of", "w"}


class AliasSyncError(Exception):
    """The curated list is invalid; nothing was written."""


def normalize_alias(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).lower()
    value = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", value)  # keep decimal points ("0.5 g")
    value = re.sub(r"[,;:()\[\]]", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def display_name(canonical: str) -> str:
    return canonical[:1].upper() + canonical[1:]


# ---------------------------------------------------------------------------
# Sync
# ---------------------------------------------------------------------------

def _ingredient_id(conn: Connection, canonical: str, in_catalogue: bool) -> int:
    return conn.execute(
        text(
            """INSERT INTO ingredients (canonical_name, display_name, in_catalogue)
               VALUES (:c, :d, :inc)
               ON CONFLICT (canonical_name) DO UPDATE
                 SET in_catalogue = ingredients.in_catalogue OR EXCLUDED.in_catalogue, updated_at = now()
               RETURNING ingredient_id"""
        ),
        {"c": canonical, "d": display_name(canonical), "inc": in_catalogue},
    ).scalar_one()


def _ingredient_ids(conn: Connection, canonicals: list[str], in_catalogue: bool) -> dict[str, int]:
    """Batch form of _ingredient_id: one statement for many ingredients."""
    if not canonicals:
        return {}
    rows = [{"c": c, "d": display_name(c), "o": n} for n, c in enumerate(canonicals)]
    result = conn.execute(
        text(
            """INSERT INTO ingredients (canonical_name, display_name, in_catalogue)
               SELECT x.c, x.d, :inc FROM jsonb_to_recordset(CAST(:rows AS jsonb)) AS x(c text, d text, o int)
               ORDER BY x.o
               ON CONFLICT (canonical_name) DO UPDATE
                 SET in_catalogue = ingredients.in_catalogue OR EXCLUDED.in_catalogue, updated_at = now()
               RETURNING canonical_name, ingredient_id"""
        ),
        {"rows": json.dumps(rows), "inc": in_catalogue},
    )
    return {name: iid for name, iid in result}


def _upsert_aliases(conn: Connection, rows: list[dict]) -> None:
    """Upsert many aliases with one statement; when two rows share a key the later one wins."""
    unique: dict[tuple, dict] = {}
    for r in rows:
        r = {"alias": r["alias"], "norm": normalize_alias(r["alias"]), "type": r["alias_type"],
             "ing": r.get("ingredient_id"), "prod": r.get("product_id"), "source": r["source"],
             "ref": r.get("reference"), "status": r["status"], "notes": r.get("notes")}
        unique[(r["norm"], r["type"], r["ing"], r["prod"])] = r
    if not unique:
        return
    conn.execute(
        text(
            """INSERT INTO medicine_aliases
                 (alias, alias_normalized, alias_type, ingredient_id, product_id, source,
                  source_reference, review_status, notes)
               SELECT x.alias, x.norm, x.type, x.ing, x.prod, x.source, x.ref, x.status, x.notes
               FROM jsonb_to_recordset(CAST(:rows AS jsonb)) AS x(alias text, norm text, type text, ing bigint,
                    prod text, source text, ref text, status text, notes text)
               ON CONFLICT ON CONSTRAINT medicine_aliases_unique DO UPDATE
                 SET alias = EXCLUDED.alias, source = EXCLUDED.source,
                     source_reference = EXCLUDED.source_reference, review_status = EXCLUDED.review_status,
                     notes = EXCLUDED.notes, updated_at = now()"""
        ),
        {"rows": json.dumps(list(unique.values()))},
    )


def validate_curated(rows: list[dict], catalogue_names: set[str], product_names: set[str],
                     synonyms: dict[str, str]) -> list[str]:
    """Problems with the curated list (empty list = valid)."""
    problems = []
    known = catalogue_names | set(synonyms) | set(synonyms.values())
    seen = set()
    for n, row in enumerate(rows, start=2):  # CSV line numbers
        alias, kind, status = row["alias"], row["alias_type"], row["review_status"]
        targets = [t.strip().lower() for t in row["ingredients"].split("+") if t.strip()]
        where = f"line {n} ({alias!r})"
        norm = normalize_alias(alias)
        if kind not in CURATED_TYPES:
            problems.append(f"{where}: alias_type must be one of {sorted(CURATED_TYPES)}")
            continue
        if status not in REVIEW_STATUSES:
            problems.append(f"{where}: review_status must be one of {sorted(REVIEW_STATUSES)}")
        if not row.get("source_reference"):
            problems.append(f"{where}: source_reference is required")
        if not targets:
            problems.append(f"{where}: no target ingredient")
        if kind != "brand_name" and len(targets) != 1:
            problems.append(f"{where}: a {kind} must name exactly one ingredient")
        if (norm, kind) in seen:
            problems.append(f"{where}: duplicate alias")
        seen.add((norm, kind))
        if kind == "brand_name" and norm in product_names:
            problems.append(f"{where}: already a C-DAC product name; brands from the catalogue are not curated")
        if kind in VARIANT_TYPES and status == "approved" and targets:
            # A validated variant is not itself a real name and is clearly
            # closest to its own target, so it can never stand for another medicine.
            if norm in known or norm in product_names:
                problems.append(f"{where}: is itself a known medicine name, so it cannot be a variant")
            else:
                scored = sorted(((SequenceMatcher(None, norm, k).ratio(), k) for k in known), reverse=True)
                best = synonyms.get(scored[0][1], scored[0][1])
                runner_up = next((r for r, k in scored[1:] if synonyms.get(k, k) != best), 0.0)
                if best != targets[0] or scored[0][0] - runner_up < VARIANT_MARGIN:
                    problems.append(f"{where}: not unambiguously closest to {targets[0]!r}")
    return problems


def load_shorthand_rows(path: Path = SHORTHANDS_FILE) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return [{k: (v or "").strip() for k, v in r.items()} for r in csv.DictReader(handle) if (r.get("ingredients") or "").strip()]


def _one_strength(value: str) -> Optional[Strength]:
    found = find_strengths(value)
    return found[0][2] if len(found) == 1 and value.strip() else None


def validate_shorthands(rows: list[dict]) -> list[str]:
    """Problems with the shorthand list. The sum check only catches typing
    mistakes; a row is trusted because it was reviewed, not because it adds up."""
    problems, seen = [], set()
    for n, row in enumerate(rows, start=2):
        where = f"shorthand line {n} ({row.get('shorthand')!r})"
        names = [x.strip().lower() for x in row["ingredients"].split("+") if x.strip()]
        parts = [x.strip() for x in row["components"].split("+") if x.strip()]
        total = _one_strength(row["shorthand"])
        strengths = [_one_strength(x) for x in parts]
        if row["review_status"] not in REVIEW_STATUSES:
            problems.append(f"{where}: review_status must be one of {sorted(REVIEW_STATUSES)}")
        if not row.get("source_reference"):
            problems.append(f"{where}: source_reference is required")
        if len(names) < 2 or len(names) != len(set(names)):
            problems.append(f"{where}: needs two or more different ingredients")
        if len(parts) != len(names):
            problems.append(f"{where}: one component strength per ingredient is required")
        if total is None or any(x is None for x in strengths):
            problems.append(f"{where}: strengths must each be one value with a unit")
        elif len(parts) == len(names):
            if any(x.dimension != total.dimension or x.per != total.per for x in strengths):
                problems.append(f"{where}: component units differ from the shorthand unit")
            elif sum(x.value for x in strengths) != total.value:
                problems.append(f"{where}: components do not make up the shorthand (check for a typing mistake)")
        key = ("+".join(sorted(names)), total.canonical() if total else row["shorthand"])
        if key in seen:
            problems.append(f"{where}: duplicate shorthand")
        seen.add(key)
    return problems


def _sync_shorthands(conn: Connection, rows: list[dict], ids: dict[str, int]) -> None:
    keep = []
    for row in rows:
        names = [x.strip().lower() for x in row["ingredients"].split("+") if x.strip()]
        parts = [x.strip() for x in row["components"].split("+") if x.strip()]
        total = _one_strength(row["shorthand"])
        ingredient_set = "+".join(sorted(names))
        sid = conn.execute(
            text(
                """INSERT INTO combination_shorthands
                     (shorthand_key, shorthand_display, ingredient_set, review_status, source_reference, notes)
                   VALUES (:key, :disp, :set, :status, :ref, :notes)
                   ON CONFLICT ON CONSTRAINT combination_shorthands_unique DO UPDATE
                     SET shorthand_display = EXCLUDED.shorthand_display, review_status = EXCLUDED.review_status,
                         source_reference = EXCLUDED.source_reference, notes = EXCLUDED.notes, updated_at = now()
                   RETURNING shorthand_id"""
            ),
            {"key": total.canonical(), "disp": total.display, "set": ingredient_set, "status": row["review_status"],
             "ref": row["source_reference"], "notes": row.get("notes") or None},
        ).scalar_one()
        keep.append(sid)
        conn.execute(text("DELETE FROM combination_shorthand_components WHERE shorthand_id = :sid"), {"sid": sid})
        for name, part in zip(names, parts):
            strength = _one_strength(part)
            conn.execute(
                text(
                    """INSERT INTO combination_shorthand_components (shorthand_id, ingredient_id, strength_key, strength_display)
                       VALUES (:sid, :iid, :key, :disp)"""
                ),
                {"sid": sid, "iid": ids.get(name) or _ingredient_id(conn, name, False),
                 "key": strength.canonical(), "disp": strength.display},
            )
    conn.execute(
        text(
            """UPDATE combination_shorthands SET review_status = 'withdrawn', updated_at = now()
               WHERE review_status <> 'withdrawn' AND NOT (shorthand_id = ANY(:keep))"""
        ),
        {"keep": keep},
    )


def sync_aliases(conn: Connection, curated_rows: Optional[list[dict]] = None,
                 shorthand_rows: Optional[list[dict]] = None) -> dict:
    """Rebuild derived ingredient data and aliases inside the caller's transaction."""
    from .rx_matcher import parse_generic  # local import: rx_matcher imports this module lazily too
    from .rx_parser import INGREDIENT_ALIASES

    curated_rows = load_curated_aliases() if curated_rows is None else curated_rows
    shorthand_rows = load_shorthand_rows() if shorthand_rows is None else shorthand_rows
    generics = conn.execute(text("SELECT generic_id, generic_name, dose_form_names FROM generics")).all()
    products = conn.execute(text("SELECT product_id, product_name FROM products")).all()
    parsed = [parse_generic(*row) for row in generics]

    unparsed = [f.generic_id for f in parsed if not f.components]
    if unparsed:
        raise AliasSyncError(f"Generic names with no parsable ingredient: {unparsed[:10]}")
    catalogue_names = {c.canonical for f in parsed for c in f.components}
    product_names = {normalize_alias(name) for _pid, name in products}
    synonyms = {k: v for k, v in INGREDIENT_ALIASES.items()}
    problems = validate_curated(curated_rows, catalogue_names, product_names, synonyms)
    problems += validate_shorthands(shorthand_rows)
    if problems:
        raise AliasSyncError("Curated alias list is invalid:\n  " + "\n  ".join(problems))

    ids = _ingredient_ids(conn, sorted(catalogue_names), True)
    conn.execute(
        text("UPDATE ingredients SET in_catalogue = FALSE, updated_at = now() WHERE NOT (canonical_name = ANY(:names))"),
        {"names": sorted(catalogue_names)},
    )

    # Composition and formulation of every generic (derived; rebuilt in full).
    # Rows are collected first and written with one statement per table.
    conn.execute(text("DELETE FROM generic_ingredients"))
    composition, formulations = [], []
    for f in parsed:
        used = set()
        for pos, comp in enumerate(f.components, start=1):
            if comp.canonical in used:
                raise AliasSyncError(f"{f.generic_id} lists {comp.canonical} twice")
            used.add(comp.canonical)
            s = comp.strength
            number = re.match(r"\s*([\d.]+)", s.display).group(1) if s else None
            composition.append(
                {"g": f.generic_id, "p": pos, "i": ids[comp.canonical], "w": comp.written, "salt": comp.salt,
                 "key": s.canonical() if s else None, "num": str(Decimal(number)) if number else None,
                 "disp": s.display if s else None}
            )
        formulations.append({"g": f.generic_id, "form": f.form, "route": f.route, "rel": f.release,
                             "n": len(f.components)})
    if composition:
        conn.execute(
            text(
                """INSERT INTO generic_ingredients
                     (generic_id, position, ingredient_id, written_name, salt, strength_key, strength_number, strength_display)
                   SELECT x.g, x.p, x.i, x.w, x.salt, x.key, x.num, x.disp
                   FROM jsonb_to_recordset(CAST(:rows AS jsonb)) AS x(g text, p smallint, i bigint, w text, salt text,
                        key text, num numeric, disp text)"""
            ),
            {"rows": json.dumps(composition)},
        )
    if formulations:
        conn.execute(
            text(
                """INSERT INTO generic_formulations (generic_id, form_class, route_class, release_class, ingredient_count)
                   SELECT x.g, x.form, x.route, x.rel, x.n
                   FROM jsonb_to_recordset(CAST(:rows AS jsonb)) AS x(g text, form text, route text, rel text, n smallint)
                   ON CONFLICT (generic_id) DO UPDATE SET form_class = EXCLUDED.form_class,
                     route_class = EXCLUDED.route_class, release_class = EXCLUDED.release_class,
                     ingredient_count = EXCLUDED.ingredient_count, updated_at = now()"""
            ),
            {"rows": json.dumps(formulations)},
        )

    # Catalogue aliases: ingredient names and C-DAC product (brand) names
    _upsert_aliases(conn, [
        {"alias": display_name(name), "alias_type": "generic_name", "ingredient_id": iid, "source": "cdci",
         "status": "approved", "notes": "Ingredient name from the C-DAC generic name"}
        for name, iid in ids.items()
    ] + [
        {"alias": name, "alias_type": "brand_name", "product_id": pid, "source": "cdci", "status": "approved",
         "notes": "C-DAC product name"}
        for pid, name in products
    ])
    # Catalogue aliases that no longer match the catalogue stay on record, unused
    current = [f"i{iid}|{normalize_alias(display_name(n))}" for n, iid in ids.items()]
    current += [f"p{pid}|{normalize_alias(name)}" for pid, name in products]
    conn.execute(
        text(
            """UPDATE medicine_aliases SET review_status = 'withdrawn', updated_at = now()
               WHERE source = 'cdci' AND review_status <> 'withdrawn'
                 AND NOT ((CASE WHEN product_id IS NULL THEN 'i' || ingredient_id::text ELSE 'p' || product_id END
                           || '|' || alias_normalized) = ANY(:keys))"""
        ),
        {"keys": current},
    )

    # Curated aliases keep their reviewed status
    curated_keys, curated = [], []
    for row in curated_rows:
        for target in (t.strip().lower() for t in row["ingredients"].split("+") if t.strip()):
            iid = ids.get(target) or _ingredient_id(conn, target, False)
            curated.append({"alias": row["alias"], "alias_type": row["alias_type"], "ingredient_id": iid,
                            "source": "curated", "status": row["review_status"],
                            "reference": row["source_reference"], "notes": row.get("notes") or None})
            curated_keys.append(f"{normalize_alias(row['alias'])}|{row['alias_type']}|{iid}")
    _upsert_aliases(conn, curated)
    # Rows removed from the curated list stay on record but are no longer used
    conn.execute(
        text(
            """UPDATE medicine_aliases SET review_status = 'withdrawn', updated_at = now()
               WHERE source = 'curated' AND review_status <> 'withdrawn'
                 AND NOT ((alias_normalized || '|' || alias_type || '|' || ingredient_id::text) = ANY(:keys))"""
        ),
        {"keys": curated_keys},
    )

    _sync_shorthands(conn, shorthand_rows, ids)

    counts = conn.execute(
        text("SELECT source, alias_type, review_status, count(*) FROM medicine_aliases GROUP BY 1, 2, 3 ORDER BY 1, 2, 3")
    ).all()
    shorthands = conn.execute(
        text("SELECT review_status, count(*) FROM combination_shorthands GROUP BY 1 ORDER BY 1")
    ).all()
    return {
        "ingredients": len(ids),
        "generics_parsed": len(parsed),
        "aliases": {f"{s}/{t}/{r}": n for s, t, r, n in counts},
        "shorthands": {r: n for r, n in shorthands},
    }


# ---------------------------------------------------------------------------
# Alias index (approved aliases only)
# ---------------------------------------------------------------------------

@dataclass
class AliasEntry:
    alias: str
    alias_type: str
    source: str
    source_reference: Optional[str]
    notes: Optional[str]
    ingredient_id: Optional[int] = None
    ingredient: Optional[str] = None          # canonical name
    in_catalogue: bool = True
    product_id: Optional[str] = None
    product_name: Optional[str] = None


@dataclass
class Shorthand:
    display: str                                  # '625 mg'
    key: str                                      # normalised, e.g. '625 mg'
    number: Decimal                               # the number as written, e.g. 625
    components: list[tuple[int, str, str, str]]   # (ingredient_id, canonical, strength key, display)
    source_reference: str

    def describe(self) -> str:
        return " + ".join(f"{display_name(c[1])} {c[3]}" for c in self.components)


@dataclass
class AliasIndex:
    by_norm: dict[str, list[AliasEntry]]
    synonyms_by_ingredient: dict[int, list[str]]
    max_words: int = 4
    shorthands: dict[frozenset, list[Shorthand]] = field(default_factory=dict)

    def find_shorthand(self, ingredient_ids, strength: Optional[Strength] = None,
                       number: Optional[Decimal] = None) -> Optional[Shorthand]:
        """An approved shorthand for exactly this ingredient set and strength."""
        for sh in self.shorthands.get(frozenset(ingredient_ids), []):
            if (strength is not None and sh.key == strength.canonical()) or (number is not None and sh.number == number):
                return sh
        return None

    def shorthand_for_names(self, names, strength: Strength) -> Optional[Shorthand]:
        wanted = frozenset(names)
        for group in self.shorthands.values():
            for sh in group:
                if frozenset(c[1] for c in sh.components) == wanted and sh.key == strength.canonical():
                    return sh
        return None

    def curated_brand(self, name: str) -> Optional[list[AliasEntry]]:
        """Approved curated brand alias (a brand that is not a C-DAC product)."""
        entries = [e for e in self.by_norm.get(normalize_alias(name), []) if e.alias_type == "brand_name"]
        if entries and not any(e.product_id for e in entries):
            return entries
        return None

    @property
    def empty(self) -> bool:
        return not self.by_norm


def load_alias_index(conn: Connection) -> AliasIndex:
    rows = conn.execute(
        text(
            """SELECT a.alias, a.alias_normalized, a.alias_type, a.source, a.source_reference, a.notes,
                      a.ingredient_id, i.canonical_name, i.in_catalogue, a.product_id, p.product_name
               FROM medicine_aliases a
               LEFT JOIN ingredients i ON i.ingredient_id = a.ingredient_id
               LEFT JOIN products p ON p.product_id = a.product_id
               WHERE a.review_status = 'approved'
               ORDER BY a.alias_id"""
        )
    ).all()
    by_norm: dict[str, list[AliasEntry]] = {}
    synonyms: dict[int, list[str]] = {}
    for r in rows:
        entry = AliasEntry(r.alias, r.alias_type, r.source, r.source_reference, r.notes, r.ingredient_id,
                           r.canonical_name, bool(r.in_catalogue) if r.ingredient_id else True,
                           r.product_id, r.product_name)
        by_norm.setdefault(r.alias_normalized, []).append(entry)
        if r.alias_type == "synonym":
            synonyms.setdefault(r.ingredient_id, []).append(r.alias)
    longest = max((len(k.split()) for k in by_norm), default=1)

    shorthands: dict[frozenset, list[Shorthand]] = {}
    sh_rows = conn.execute(
        text(
            """SELECT s.shorthand_id, s.shorthand_display, s.shorthand_key, s.source_reference,
                      c.ingredient_id, i.canonical_name, c.strength_key, c.strength_display
               FROM combination_shorthands s
               JOIN combination_shorthand_components c ON c.shorthand_id = s.shorthand_id
               JOIN ingredients i ON i.ingredient_id = c.ingredient_id
               WHERE s.review_status = 'approved'
               ORDER BY s.shorthand_id, c.strength_key DESC"""
        )
    ).all()
    grouped: dict[int, Shorthand] = {}
    for r in sh_rows:
        sh = grouped.get(r.shorthand_id)
        if sh is None:
            number = Decimal(re.match(r"\s*([\d.]+)", r.shorthand_display).group(1))
            sh = grouped[r.shorthand_id] = Shorthand(r.shorthand_display, r.shorthand_key, number, [], r.source_reference)
        sh.components.append((r.ingredient_id, r.canonical_name, r.strength_key, r.strength_display))
    for sh in grouped.values():
        shorthands.setdefault(frozenset(c[0] for c in sh.components), []).append(sh)
    return AliasIndex(by_norm, synonyms, min(longest, 4), shorthands)


def ocr_vocabulary_aliases(index: AliasIndex) -> tuple[Optional[dict[str, str]], dict[str, str]]:
    """(synonyms, corrections) for the prescription parser; (None, {}) if no alias data."""
    if index.empty:
        return None, {}
    synonyms, corrections = {}, {}
    for norm, entries in index.by_norm.items():
        for e in entries:
            if e.alias_type == "synonym":
                synonyms[norm] = e.ingredient
            elif e.alias_type in VARIANT_TYPES:
                corrections[norm] = e.ingredient
    return synonyms, corrections


# ---------------------------------------------------------------------------
# Query resolution
# ---------------------------------------------------------------------------

@dataclass
class ResolvedTerm:
    text: str                         # as typed
    alias_type: str
    matched_alias: str                # the alias as stored
    ingredient_ids: list[int]
    ingredients: list[str]            # canonical names
    in_catalogue: bool
    product_name: Optional[str]
    source: str
    source_reference: Optional[str]
    note: Optional[str] = None


@dataclass
class QueryResolution:
    query: str
    terms: list[ResolvedTerm] = field(default_factory=list)
    literal_terms: list[str] = field(default_factory=list)   # matched literally against names
    ingredient_ids: list[int] = field(default_factory=list)
    ingredients: list[str] = field(default_factory=list)
    strengths: list[Strength] = field(default_factory=list)
    bare_numbers: list[Decimal] = field(default_factory=list)
    form: Optional[str] = None
    route: Optional[str] = None
    release: Optional[str] = None
    composition: Optional[str] = None   # 'exact' | 'contains' when ingredients are resolved
    notes: list[str] = field(default_factory=list)
    suggestion: Optional[dict] = None
    brand_names: list[str] = field(default_factory=list)       # exact C-DAC product names (lower case)
    component_strengths: list[tuple[int, str]] = field(default_factory=list)  # from a verified shorthand
    shorthand: Optional[dict] = None
    partial_number: Optional[str] = None   # live search: a strength still being typed ("4" of "40")

    @property
    def uses_aliases(self) -> bool:
        return bool(self.terms or self.strengths or self.bare_numbers or self.form or self.route or self.release
                    or self.partial_number)


_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9\-']*|\+|&")


def _tokens(value: str) -> list[list]:
    """[[start, end, text, consumed]] for each word of the normalised query."""
    return [[m.start(), m.end(), m.group(0), False] for m in _TOKEN_RE.finditer(value)]


def _pick(entries: list[AliasEntry]) -> tuple[str, list[AliasEntry]]:
    for kind in _TYPE_PRIORITY:
        chosen = [e for e in entries if e.alias_type == kind]
        if kind == "brand_name" and any(e.product_id for e in chosen):
            chosen = [e for e in chosen if e.product_id]
        if chosen:
            return kind, chosen
    raise ValueError("no entries")


def _mark_patterns(value: str, tokens: list[list], patterns) -> Optional[str]:
    """Find the first pattern that matches unconsumed words; consume those words."""
    free = " ".join(t[2] for t in tokens if not t[3])
    for pattern, *result in patterns:
        m = re.search(pattern, free)
        if not m:
            continue
        hit_words = free[m.start():m.end()].split()
        # consume the matched words in order among the free tokens
        free_tokens = [t for t in tokens if not t[3]]
        words = [t[2] for t in free_tokens]
        for i in range(len(words) - len(hit_words) + 1):
            if [w.rstrip(".") for w in words[i:i + len(hit_words)]] == [w.rstrip(".") for w in hit_words]:
                for t in free_tokens[i:i + len(hit_words)]:
                    t[3] = True
                break
        return result[0]
    return None


_UNIT_WORDS = ["mg", "mcg", "ml", "gm", "gram", "grams", "milligram", "microgram", "micrograms", "nanogram",
               "units", "unit", "iu"]
_DENOMINATORS = {"ml", "l", "g", "gm", "actuation", "dose", "puff", "spray", "drop", "vial", "tablet", "sachet"}


def _is_unit_prefix(word: str) -> bool:
    """'m', 'mc', 'mi', 'un'...: the start of a unit that is still being typed."""
    return any(u.startswith(word) and u != word for u in _UNIT_WORDS)


def resolve_query(query: str, index: AliasIndex, composition: Optional[str] = None,
                  partial: bool = False) -> QueryResolution:
    """partial=True is for live search while typing: a trailing number is an
    unfinished strength (matched as a prefix), and an unfinished unit or
    "/..." is ignored instead of being searched as a word."""
    res = QueryResolution(query=query)
    value = normalize_alias(query)
    unfinished_per = False
    if partial:
        m = re.search(r"/\s*([\d.]*)\s*([a-z]*)$", value)
        if m and m.group(2) not in _DENOMINATORS:
            value, unfinished_per = value[: m.start()], True

    # 1. Strengths with units ("650 mg", "0.5 g", "125 mg/5 mL")
    found = find_strengths(value)
    for start, end, strength in found:
        res.strengths.append(strength)
        value = value[:start] + " " * (end - start) + value[end:]
    if unfinished_per and found and not value[found[-1][1]:].strip():
        # "125 mg/" while typing: the strength is not finished (125 mg/5 mL?), match its number as typed
        res.strengths.pop()
        res.partial_number = re.match(r"\s*([\d.]+)", found[-1][2].display).group(1)
    tokens = _tokens(value)

    # 2. Aliases: longest phrase first, approved entries only
    i = 0
    while i < len(tokens):
        if tokens[i][2] in CONNECTOR_WORDS or tokens[i][2][0].isdigit():
            i += 1
            continue
        hit = None
        for size in range(min(index.max_words, len(tokens) - i), 0, -1):
            phrase = " ".join(t[2] for t in tokens[i:i + size])
            if phrase in index.by_norm:
                hit = (size, phrase)
                break
        if hit is None:
            i += 1
            continue
        size, phrase = hit
        kind, entries = _pick(index.by_norm[phrase])
        typed = query_slice(query, tokens[i:i + size])
        for t in tokens[i:i + size]:
            t[3] = True
        j = i + size
        salt_words = []
        while j < len(tokens) and tokens[j][2] in SALT_WORDS and kind != "brand_name":
            salt_words.append(tokens[j][2])
            tokens[j][3] = True
            j += 1
        first = entries[0]
        term = ResolvedTerm(
            text=typed, alias_type=kind, matched_alias=first.alias,
            ingredient_ids=[e.ingredient_id for e in entries if e.ingredient_id],
            ingredients=[e.ingredient for e in entries if e.ingredient],
            in_catalogue=all(e.in_catalogue for e in entries), product_name=first.product_name,
            source=first.source, source_reference=first.source_reference,
        )
        if kind == "brand_name" and first.product_id:
            # A C-DAC brand: that product first, then brand names that extend it
            # ("Telast H"); names that merely contain it ("Montelast") are excluded
            res.brand_names.append(first.product_name.lower())
            term.note = f"C-DAC brand name: {first.product_name} is listed first, then brand names that start with it."
        else:
            for iid, name in zip(term.ingredient_ids, term.ingredients):
                if iid not in res.ingredient_ids:
                    res.ingredient_ids.append(iid)
                    res.ingredients.append(name)
            names = " + ".join(display_name(n) for n in term.ingredients)
            if kind == "synonym":
                term.note = f"{first.alias} is another name for {names}."
            elif kind in VARIANT_TYPES:
                label = "spelling" if kind == "spelling_variant" else "OCR reading"
                term.note = f"“{typed}” is a recognised {label} of {names}. Check the name is what you meant."
            elif kind == "brand_name":
                term.note = (
                    f"{first.alias} is not a C-DAC catalogue brand. Showing catalogue records with the same active "
                    f"ingredient ({names}); they are not the {first.alias} product."
                )
            if salt_words:
                term.note = (term.note or "") + f" Salt “{' '.join(salt_words)}” is not used as a filter."
        res.terms.append(term)
        i = j

    # 3. Dosage form, route, release from the remaining words
    form = _mark_patterns(value, tokens, [(p, f) for p, f, _r in FORM_PATTERNS])
    if form:
        res.form = form
    route = _mark_patterns(value, tokens, ROUTE_PATTERNS)
    if route:
        res.route = route
    release = _mark_patterns(value, tokens, RELEASE_PATTERNS)
    if release:
        res.release = release

    # 4. What is left: bare numbers and literal words
    free = [t for t in tokens if not t[3] and t[2] not in CONNECTOR_WORDS]
    if partial and len(free) >= 2 and free[-1] is tokens[-1] and _is_unit_prefix(free[-1][2]) \
            and re.fullmatch(r"\d+(?:\.\d+)?", free[-2][2]):
        free = free[:-1]  # "40 m": the unit is still being typed; 40 is complete
    elif partial and free and free[-1] is tokens[-1] and re.fullmatch(r"\d+(?:\.\d+)?", free[-1][2]):
        res.partial_number = free[-1][2]  # "Telmisartan 4": maybe 40, 400...
        free = free[:-1]
    for t in free:
        if re.fullmatch(r"\d+(?:\.\d+)?", t[2]):
            res.bare_numbers.append(Decimal(t[2]))
        else:
            res.literal_terms.append(t[2])

    if not res.uses_aliases and not res.literal_terms:
        # Nothing recognisable (e.g. only symbols): match the raw words literally, never "everything"
        res.literal_terms = query.split()

    if res.ingredient_ids:
        curated_brand = any(t.alias_type == "brand_name" and not t.product_name for t in res.terms)
        formulation_given = bool(res.strengths or res.bare_numbers or res.form or res.partial_number)
        res.composition = composition or ("exact" if curated_brand or formulation_given else "contains")
        missing = [display_name(t.ingredients[0]) for t in res.terms if t.ingredients and not t.in_catalogue]
        if missing:
            res.notes.append(f"{', '.join(missing)}: not in the C-DAC catalogue.")
        _apply_shorthand(res, index)
    if res.partial_number:
        res.notes.append(f"Strength still being typed: showing strengths that start with {res.partial_number}.")
    if res.bare_numbers:
        nums = ", ".join(f"{n.normalize():f}" for n in res.bare_numbers)
        res.notes.append(f"Strength {nums} has no unit: matched records whose strength is written as {nums} (any unit).")
    return res


def _apply_shorthand(res: QueryResolution, index: AliasIndex) -> None:
    """One strength written for a combination: expand it only via a verified shorthand."""
    if len(res.ingredient_ids) < 2 or len(res.strengths) + len(res.bare_numbers) != 1:
        return
    strength = res.strengths[0] if res.strengths else None
    number = res.bare_numbers[0] if res.bare_numbers else None
    sh = index.find_shorthand(res.ingredient_ids, strength, number)
    if sh is None:
        return
    res.strengths, res.bare_numbers = [], []
    res.component_strengths = [(c[0], c[2]) for c in sh.components]
    res.composition = "exact"
    entered = strength.display if strength else f"{number.normalize():f}"
    res.shorthand = {
        "entered": entered,
        "shorthand": sh.display,
        "components": [f"{display_name(c[1])} {c[3]}" for c in sh.components],
        "source_reference": sh.source_reference,
    }
    res.notes.append(
        f"{entered} is the verified combination shorthand for {sh.describe()}. Each ingredient is matched at "
        "its own strength; strengths are never added up to find a product."
    )


def query_slice(query: str, tokens: list[list]) -> str:
    """The typed words for a token run (from the normalised form, title-cased if typed so)."""
    words = [t[2] for t in tokens]
    m = re.search(r"\b" + r"\W+".join(re.escape(w) for w in words) + r"\b", query, re.I)
    return m.group(0) if m else " ".join(words)


def suggest_correction(res: QueryResolution, index: AliasIndex) -> Optional[dict]:
    """A 'did you mean' for an unrecognised word. Never applied automatically."""
    candidates = [
        (norm, entries) for norm, entries in index.by_norm.items()
        if any(e.alias_type in ("generic_name", "synonym", "brand_name") for e in entries)
    ]
    for word in res.literal_terms:
        if len(word) < SUGGEST_MIN_LENGTH or not word.isalpha():
            continue
        scored = sorted(
            ((SequenceMatcher(None, word, norm).ratio(), norm, entries)
             for norm, entries in candidates if abs(len(norm) - len(word)) <= 3),
            key=lambda x: x[0], reverse=True,
        )
        if not scored or scored[0][0] < SUGGEST_MIN_RATIO:
            continue
        ratio, norm, entries = scored[0]
        if len(scored) > 1 and ratio - scored[1][0] < SUGGEST_MARGIN:
            continue  # two names are about equally close: no suggestion
        kind, chosen = _pick(entries)
        suggested = chosen[0].alias
        typed = query_slice(res.query, [[0, 0, word, False]])
        return {
            "entered": typed,
            "suggested": suggested,
            "alias_type": kind,
            "alias_type_label": ALIAS_TYPE_LABELS[kind],
            "resolves_to": [display_name(e.ingredient) for e in chosen if e.ingredient] or [suggested],
            "query": re.sub(re.escape(typed), suggested, res.query, count=1, flags=re.I),
            "reason": "Possible spelling mistake. Results are not changed automatically; confirm the suggestion to search for it.",
        }
    return None


def interpretation(res: QueryResolution, index: AliasIndex) -> dict:
    also_known_as = []
    for iid, name in zip(res.ingredient_ids, res.ingredients):
        others = [s for s in index.synonyms_by_ingredient.get(iid, []) if normalize_alias(s) != name]
        if others:
            also_known_as.append(f"{display_name(name)} is also known as {', '.join(others)}")
    return {
        "query": res.query,
        "uses_aliases": res.uses_aliases,
        "terms": [
            {
                "text": t.text,
                "alias_type": t.alias_type,
                "alias_type_label": ALIAS_TYPE_LABELS[t.alias_type],
                "matched_alias": t.matched_alias,
                "resolves_to": [display_name(n) for n in t.ingredients] or ([t.product_name] if t.product_name else []),
                "in_catalogue": t.in_catalogue,
                "source": "C-DAC catalogue" if t.source == "cdci" else "Curated alias list",
                "source_reference": t.source_reference,
                "note": t.note,
            }
            for t in res.terms
        ],
        "ingredients": [display_name(n) for n in res.ingredients],
        "also_known_as": also_known_as,
        "strengths": [s.display for s in res.strengths] + [f"{n.normalize():f} (no unit)" for n in res.bare_numbers]
                     + ([f"{res.partial_number}… (still typing)"] if res.partial_number else []),
        "partial_strength": res.partial_number,
        "shorthand": res.shorthand,
        "dosage_form": LABELS.get(res.form) if res.form else None,
        "route": LABELS.get(res.route) if res.route else None,
        "release": LABELS.get(res.release) if res.release else None,
        "composition": res.composition,
        "literal_terms": res.literal_terms,
        "notes": res.notes,
        "suggestion": res.suggestion,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv: Optional[list[str]] = None) -> int:
    from .catalogue_db import apply_schema, wait_for_database
    from .database import get_engine

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("sync", help="Rebuild ingredients and aliases from the catalogue and the curated CSV")
    lst = sub.add_parser("list", help="List aliases")
    lst.add_argument("--status", choices=sorted(REVIEW_STATUSES | {"withdrawn"}))
    lst.add_argument("--source", choices=["cdci", "curated"], default="curated")
    args = parser.parse_args(argv)

    engine = get_engine()
    wait_for_database(engine)
    if args.command == "sync":
        try:
            with engine.begin() as conn:
                apply_schema(conn)
                summary = sync_aliases(conn)
        except AliasSyncError as exc:
            print(f"Alias sync refused; nothing was written.\n{exc}", file=sys.stderr)
            return 1
        print(f"Ingredients: {summary['ingredients']}  Generics parsed: {summary['generics_parsed']}")
        for key, n in summary["aliases"].items():
            print(f"  {key:<40} {n}")
        for status, n in summary["shorthands"].items():
            print(f"  {'shorthand/' + status:<40} {n}")
        return 0

    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """SELECT a.alias, a.alias_type, a.review_status, coalesce(i.canonical_name, p.product_name) AS target,
                          a.source_reference
                   FROM medicine_aliases a
                   LEFT JOIN ingredients i ON i.ingredient_id = a.ingredient_id
                   LEFT JOIN products p ON p.product_id = a.product_id
                   WHERE a.source = :source AND (CAST(:status AS TEXT) IS NULL OR a.review_status = :status)
                   ORDER BY a.alias_type, a.alias_normalized"""
            ),
            {"source": args.source, "status": args.status},
        ).all()
    for r in rows:
        print(f"{r.alias:<24} {r.alias_type:<17} {r.review_status:<9} -> {r.target:<28} {r.source_reference or ''}")
    print(f"{len(rows)} alias(es)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
