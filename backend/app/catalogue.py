"""Read-only, parameterised SQL queries over the PostgreSQL catalogue.

User input never becomes part of the SQL text: WHERE clauses are assembled
only from the fixed fragments below and every value is a bound parameter.
"""

from __future__ import annotations

import math
import os
from typing import Any, Optional

from sqlalchemy import text
from sqlalchemy.engine import Connection, RowMapping

# Which dataset the database holds: "cdci" (local C-DAC sample, the default) or
# "demo" (the small hand-compiled list used for the public deployment). Only
# the wording of the notices changes; queries are identical.
DATASET = os.getenv("MEDIMATCH_DATASET", "cdci").strip().lower()
IS_DEMO_DATASET = DATASET == "demo"

if IS_DEMO_DATASET:
    MATCH_LABEL = "Same demo generic formulation record"
    GROUP_RULE = "brands that share the same generic formulation in the demo list"
    DATA_NOTICE = (
        "Small hand-compiled demo list of common Indian brands, for a college project. It is not a "
        "complete or official catalogue and is not C-DAC data. Licence status is UNKNOWN, there are no "
        "prices, MRP, pack sizes, stock or availability, and details may be out of date. Brands in a "
        "comparison group have the same listed composition and dosage form: that is a data-linkage rule, "
        "not proof that the products are clinically interchangeable."
    )
    CLINICAL_TEXT_NOTICE = (
        "The demo list has no clinical text. Nothing here is medical advice. Ask a doctor or pharmacist."
    )
else:
    MATCH_LABEL = "Same C-DAC generic formulation record"
    GROUP_RULE = "brands that share the C-DAC Generic Identifier"
    DATA_NOTICE = (
        "Catalogue data from the C-DAC CDCI flat files. Licence status is UNKNOWN in the source, so "
        "no record is shown as regulator-approved. The source has no prices, MRP, pack sizes, stock or "
        "pharmacy availability. Brands in a comparison group share a C-DAC Generic Identifier: that is "
        "a data-linkage rule, not proof that the products are clinically interchangeable."
    )
    CLINICAL_TEXT_NOTICE = (
        "Clinical text is source metadata from the C-DAC GenericMaster. It is not personalised "
        "medical advice and may not reflect current guidance. Ask a doctor or pharmacist."
    )
CATEGORY_NOTICE = (
    "Categories are heuristic demo browsing labels, not official therapeutic classifications."
)

MAX_TERMS = 6

_MEDICINE_COLUMNS = """
SELECT b.brand_id, b.brand_name, b.license_status, b.license_number, b.excipient,
       b.source_last_updated_on AS brand_updated, b.data_source,
       p.product_id, p.product_name,
       s.supplier_id, s.supplier_name, s.country,
       g.generic_id, g.generic_name, g.dose_form_names, g.route_of_administration_codes,
       g.substance_identifiers, g.dose_form_identifiers, g.therapeutic_role, g.indication,
       g.contra_indication, g.interaction_with_drugs, g.classification_of_drugs,
       g.source_regulatory, g.source_last_updated_on AS generic_updated,
       m.group_id, m.position, cg.demo_category
"""
_MEDICINE_FROM = """
FROM brands b
JOIN products p ON p.product_id = b.product_id
JOIN suppliers s ON s.supplier_id = b.supplier_id
JOIN generics g ON g.generic_id = b.generic_id
LEFT JOIN comparison_group_brands m ON m.brand_id = b.brand_id
LEFT JOIN comparison_groups cg ON cg.group_id = m.group_id
"""
_MEDICINE_SELECT = _MEDICINE_COLUMNS + _MEDICINE_FROM


def escape_like(value: str) -> str:
    """Escape LIKE wildcards so user text is matched literally."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _contains(value: str) -> str:
    return f"%{escape_like(value)}%"


def page_info(page: int, page_size: int, total: int) -> dict:
    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": max(1, math.ceil(total / page_size)) if total else 0,
    }


# ---------------------------------------------------------------------------
# Alias-resolved identity filters
# ---------------------------------------------------------------------------

def identity_filters(resolution, params: dict, generic_col: str) -> list[str]:
    """SQL conditions on a generic id for a resolved query (see app.aliases).

    Every condition is an IN / EXISTS test on the generic, so a brand is
    returned at most once however many aliases point at it. Strengths are
    compared on the exact normalised value; nothing is similarity-scored.
    """
    if resolution is None:
        return []
    where = []
    ids = resolution.ingredient_ids
    if ids:
        params["ing_ids"] = ids
        params["ing_n"] = len(ids)
        exact = "AND gf.ingredient_count = :ing_n" if resolution.composition == "exact" else ""
        where.append(
            f"""{generic_col} IN (SELECT gi.generic_id FROM generic_ingredients gi
                    JOIN generic_formulations gf ON gf.generic_id = gi.generic_id
                    WHERE gi.ingredient_id = ANY(:ing_ids)
                    GROUP BY gi.generic_id, gf.ingredient_count
                    HAVING count(*) = :ing_n {exact})"""
        )
    only_resolved = "AND gi.ingredient_id = ANY(:ing_ids)" if ids else ""
    for i, (iid, key) in enumerate(resolution.component_strengths):  # verified combination shorthand
        params[f"ci{i}"], params[f"ck{i}"] = iid, key
        where.append(
            f"""EXISTS (SELECT 1 FROM generic_ingredients gi WHERE gi.generic_id = {generic_col}
                    AND gi.ingredient_id = :ci{i} AND gi.strength_key = :ck{i})"""
        )
    if resolution.partial_number:  # live search: strength still being typed
        params["pnum"] = escape_like(resolution.partial_number) + "%"
        where.append(
            f"""EXISTS (SELECT 1 FROM generic_ingredients gi WHERE gi.generic_id = {generic_col}
                    AND trim_scale(gi.strength_number)::text LIKE :pnum {only_resolved})"""
        )
    for i, strength in enumerate(resolution.strengths):
        params[f"sk{i}"] = strength.canonical()
        where.append(
            f"""EXISTS (SELECT 1 FROM generic_ingredients gi WHERE gi.generic_id = {generic_col}
                    AND gi.strength_key = :sk{i} {only_resolved})"""
        )
    for i, number in enumerate(resolution.bare_numbers):
        params[f"sn{i}"] = number
        where.append(
            f"""EXISTS (SELECT 1 FROM generic_ingredients gi WHERE gi.generic_id = {generic_col}
                    AND gi.strength_number = :sn{i} {only_resolved})"""
        )
    for attr, column in (("form", "form_class"), ("route", "route_class"), ("release", "release_class")):
        value = getattr(resolution, attr)
        if value:
            params[f"f_{attr}"] = value
            where.append(
                f"EXISTS (SELECT 1 FROM generic_formulations gf WHERE gf.generic_id = {generic_col} AND gf.{column} = :f_{attr})"
            )
    return where


def brand_filters(resolution, params: dict, product_col: str) -> list[str]:
    """Exact C-DAC brand names: that product, or a brand name that extends it
    ("Telast H", "Telast-AM"). A name that only contains it ("Montelast") is not a match."""
    where = []
    for i, name in enumerate(resolution.brand_names if resolution else []):
        params[f"bn{i}"] = name
        params[f"bnw{i}"] = escape_like(name) + " %"
        params[f"bnh{i}"] = escape_like(name) + "-%"
        where.append(f"(lower({product_col}) = :bn{i} OR lower({product_col}) LIKE :bnw{i} OR lower({product_col}) LIKE :bnh{i})")
    return where


def _ingredient_counts(conn: Connection, generic_ids: list[str]) -> dict[str, int]:
    if not generic_ids:
        return {}
    rows = conn.execute(
        text("SELECT generic_id, ingredient_count FROM generic_formulations WHERE generic_id = ANY(:ids)"),
        {"ids": list(set(generic_ids))},
    ).all()
    return {g: n for g, n in rows}


# ---------------------------------------------------------------------------
# Row -> dict helpers
# ---------------------------------------------------------------------------

def _generic_summary(r: RowMapping) -> dict:
    return {
        "id": r["generic_id"],
        "name": r["generic_name"],
        "dose_form_names": r["dose_form_names"],
        "route_of_administration_codes": r["route_of_administration_codes"],
    }


def _generic_detail(r: RowMapping, updated_key: str = "generic_updated") -> dict:
    return _generic_summary(r) | {
        "substance_identifiers": r["substance_identifiers"],
        "dose_form_identifiers": r["dose_form_identifiers"],
        "therapeutic_role": r["therapeutic_role"],
        "indication": r["indication"],
        "contra_indication": r["contra_indication"],
        "interaction_with_drugs": r["interaction_with_drugs"],
        "classification_of_drugs": r["classification_of_drugs"],
        "source_regulatory": r["source_regulatory"],
        "source_last_updated_on": r[updated_key],
        "clinical_text_notice": CLINICAL_TEXT_NOTICE,
    }


def medicine_from_row(r: RowMapping, detail: bool = False) -> dict:
    out = {
        "id": r["brand_id"],
        "brand_name": r["brand_name"],
        "product_id": r["product_id"],
        "product_name": r["product_name"],
        "manufacturer": r["supplier_name"],
        "supplier": {"id": r["supplier_id"], "name": r["supplier_name"], "country": r["country"]},
        "generic": _generic_detail(r) if detail else _generic_summary(r),
        "category": r["demo_category"],
        "comparison_group_id": r["group_id"],
        "comparison_position": r["position"],
        "license_status": r["license_status"],
        "license_number": r["license_number"],
        "source_last_updated_on": r["brand_updated"],
        "data_source": r["data_source"],
        "is_sample": False,
    }
    if detail:
        out["excipient"] = r["excipient"]
    return out


# ---------------------------------------------------------------------------
# Medicines
# ---------------------------------------------------------------------------

def search_medicines(
    conn: Connection,
    *,
    q: Optional[str] = None,
    brand: Optional[str] = None,
    generic: Optional[str] = None,
    product: Optional[str] = None,
    manufacturer: Optional[str] = None,
    category: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    resolution=None,
) -> tuple[list[dict], int]:
    where: list[str] = []
    params: dict[str, Any] = {}

    # With a resolved query, recognised names become identity filters and only
    # the remaining words are matched literally.
    terms = (resolution.literal_terms if resolution else (q or "").split())[:MAX_TERMS]
    where += identity_filters(resolution, params, "g.generic_id")
    where += brand_filters(resolution, params, "p.product_name")
    for i, term in enumerate(terms):
        # Every word must appear in at least one of the searchable names
        where.append(
            f"(b.brand_name ILIKE :t{i} OR p.product_name ILIKE :t{i} "
            f"OR g.generic_name ILIKE :t{i} OR s.supplier_name ILIKE :t{i})"
        )
        params[f"t{i}"] = _contains(term)
    for value, column, name in (
        (brand, "b.brand_name", "brand"),
        (generic, "g.generic_name", "generic"),
        (product, "p.product_name", "product"),
        (manufacturer, "s.supplier_name", "manufacturer"),
    ):
        if value and value.strip():
            where.append(f"{column} ILIKE :{name}")
            params[name] = _contains(value.strip())
    if category and category.strip():
        where.append("cg.demo_category = :category")
        params["category"] = category.strip()

    where_sql = f"WHERE {' AND '.join(where)}" if where else ""
    total = conn.execute(text(f"SELECT count(*) {_MEDICINE_FROM} {where_sql}"), params).scalar_one()

    # Brand / product names that start with the query rank first
    whole = (q or "").strip()
    params.update(
        prefix=f"{escape_like(whole)}%",
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    composition_rank = ""
    if resolution is not None and resolution.brand_names:
        params["exact_brands"] = resolution.brand_names
        composition_rank += "CASE WHEN lower(p.product_name) = ANY(:exact_brands) THEN 0 ELSE 1 END,"
    if resolution is not None and resolution.ingredient_ids:
        composition_rank += """(SELECT CASE WHEN gf.ingredient_count = :ing_n THEN 0 ELSE 1 END
                                FROM generic_formulations gf WHERE gf.generic_id = g.generic_id),"""
    # Names that start with a searched word rank above names that only contain it
    params["word0"] = f"% {escape_like(terms[0].lower())}%" if terms else "%"
    rows = conn.execute(
        text(
            f"""{_MEDICINE_SELECT} {where_sql}
            ORDER BY {composition_rank}
                     CASE WHEN b.brand_name ILIKE :prefix THEN 0
                          WHEN p.product_name ILIKE :prefix THEN 1
                          WHEN g.generic_name ILIKE :prefix THEN 2
                          WHEN (' ' || lower(p.product_name)) LIKE :word0 THEN 3
                          WHEN (' ' || lower(b.brand_name)) LIKE :word0 THEN 4
                          ELSE 5 END,
                     lower(b.brand_name), b.brand_id
            LIMIT :limit OFFSET :offset"""
        ),
        params,
    ).mappings().all()
    medicines = [medicine_from_row(r) for r in rows]
    if resolution is not None and resolution.ingredient_ids:
        counts = _ingredient_counts(conn, [m["generic"]["id"] for m in medicines])
        n = len(resolution.ingredient_ids)
        for m in medicines:
            m["composition_match"] = "same_ingredients" if counts.get(m["generic"]["id"]) == n else "combination"
    if resolution is not None and resolution.brand_names:
        for m in medicines:
            m["name_match"] = "exact_brand" if m["product_name"].lower() in resolution.brand_names else "related_brand"
    return medicines, total


def get_medicine(conn: Connection, brand_id: str) -> Optional[dict]:
    row = conn.execute(text(f"{_MEDICINE_SELECT} WHERE b.brand_id = :id"), {"id": brand_id}).mappings().first()
    return medicine_from_row(row, detail=True) if row else None


def group_brands(conn: Connection, group_id: str) -> list[dict]:
    rows = conn.execute(
        text(f"{_MEDICINE_SELECT} WHERE m.group_id = :gid ORDER BY m.position"), {"gid": group_id}
    ).mappings().all()
    return [medicine_from_row(r) for r in rows]


def list_categories(conn: Connection) -> list[dict]:
    rows = conn.execute(
        text(
            """SELECT cg.demo_category AS category, count(DISTINCT cg.group_id) AS group_count,
                      count(m.brand_id) AS brand_count
               FROM comparison_groups cg
               LEFT JOIN comparison_group_brands m ON m.group_id = cg.group_id
               GROUP BY cg.demo_category ORDER BY cg.demo_category"""
        )
    ).mappings().all()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Comparison groups
# ---------------------------------------------------------------------------

_GROUP_SELECT = """
SELECT cg.group_id, cg.demo_category, cg.selected_brand_count, cg.available_source_brand_count,
       cg.selection_rule, cg.comparison_scope, cg.comparison_note,
       g.generic_id, g.generic_name, g.dose_form_names, g.route_of_administration_codes,
       g.substance_identifiers, g.dose_form_identifiers, g.therapeutic_role, g.indication,
       g.contra_indication, g.interaction_with_drugs, g.classification_of_drugs,
       g.source_regulatory, g.source_last_updated_on AS generic_updated,
       (SELECT count(*) FROM comparison_group_brands m WHERE m.group_id = cg.group_id) AS brand_count
FROM comparison_groups cg
JOIN generics g ON g.generic_id = cg.generic_id
"""


def group_summary(r: RowMapping) -> dict:
    return {
        "id": r["group_id"],
        "category": r["demo_category"],
        "generic": _generic_summary(r),
        "brand_count": r["brand_count"],
        "match_label": MATCH_LABEL,
    }


def get_group_summary(conn: Connection, group_id: str) -> Optional[dict]:
    row = conn.execute(text(f"{_GROUP_SELECT} WHERE cg.group_id = :gid"), {"gid": group_id}).mappings().first()
    return group_summary(row) if row else None


def search_groups(
    conn: Connection,
    *,
    q: Optional[str] = None,
    category: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    resolution=None,
) -> tuple[list[dict], int]:
    where: list[str] = []
    params: dict[str, Any] = {}
    where += identity_filters(resolution, params, "cg.generic_id")
    for clause in brand_filters(resolution, params, "p3.product_name"):
        where.append(f"""EXISTS (SELECT 1 FROM comparison_group_brands m3 JOIN brands b3 ON b3.brand_id = m3.brand_id
                    JOIN products p3 ON p3.product_id = b3.product_id WHERE m3.group_id = cg.group_id AND {clause})""")
    terms = resolution.literal_terms if resolution else (q or "").split()
    for i, term in enumerate(terms[:MAX_TERMS]):
        where.append(
            f"""(g.generic_name ILIKE :t{i} OR EXISTS (
                    SELECT 1 FROM comparison_group_brands m2
                    JOIN brands b2 ON b2.brand_id = m2.brand_id
                    JOIN products p2 ON p2.product_id = b2.product_id
                    JOIN suppliers s2 ON s2.supplier_id = b2.supplier_id
                    WHERE m2.group_id = cg.group_id
                      AND (b2.brand_name ILIKE :t{i} OR p2.product_name ILIKE :t{i}
                           OR s2.supplier_name ILIKE :t{i})))"""
        )
        params[f"t{i}"] = _contains(term)
    if category and category.strip():
        where.append("cg.demo_category = :category")
        params["category"] = category.strip()
    where_sql = f"WHERE {' AND '.join(where)}" if where else ""

    total = conn.execute(
        text(f"SELECT count(*) FROM comparison_groups cg JOIN generics g ON g.generic_id = cg.generic_id {where_sql}"),
        params,
    ).scalar_one()
    rows = conn.execute(
        text(f"{_GROUP_SELECT} {where_sql} ORDER BY cg.group_id LIMIT :limit OFFSET :offset"),
        params | {"limit": page_size, "offset": (page - 1) * page_size},
    ).mappings().all()

    groups = [group_summary(r) for r in rows]
    if groups:
        brand_rows = conn.execute(
            text(
                """SELECT m.group_id, b.brand_id, b.brand_name, p.product_name, s.supplier_name
                   FROM comparison_group_brands m
                   JOIN brands b ON b.brand_id = m.brand_id
                   JOIN products p ON p.product_id = b.product_id
                   JOIN suppliers s ON s.supplier_id = b.supplier_id
                   WHERE m.group_id = ANY(:gids) ORDER BY m.group_id, m.position"""
            ),
            {"gids": [g["id"] for g in groups]},
        ).mappings().all()
        by_group: dict[str, list] = {}
        for b in brand_rows:
            by_group.setdefault(b["group_id"], []).append(
                {"id": b["brand_id"], "brand_name": b["brand_name"], "product_name": b["product_name"],
                 "manufacturer": b["supplier_name"]}
            )
        for g in groups:
            g["brands"] = by_group.get(g["id"], [])
    return groups, total


def get_group(conn: Connection, group_id: str) -> Optional[dict]:
    row = conn.execute(text(f"{_GROUP_SELECT} WHERE cg.group_id = :gid"), {"gid": group_id}).mappings().first()
    if not row:
        return None
    return {
        "id": row["group_id"],
        "category": row["demo_category"],
        "category_notice": CATEGORY_NOTICE,
        "match_label": MATCH_LABEL,
        "selection_rule": row["selection_rule"],
        "comparison_scope": row["comparison_scope"],
        "comparison_note": row["comparison_note"],
        "selected_brand_count": row["selected_brand_count"],
        "available_source_brand_count": row["available_source_brand_count"],
        "generic": _generic_detail(row),
        "brands": group_brands(conn, group_id),
    }


def counts(conn: Connection) -> dict:
    return {
        t: conn.execute(text(f"SELECT count(*) FROM {t}")).scalar_one()
        for t in ("brands", "generics", "products", "suppliers", "comparison_groups", "comparison_group_brands")
    }
