"""Loads medicine records from CSV into SQLite.

Phase 1 uses a small demo CSV (backend/data/demo_medicines.csv).
``build_medicine`` is written so the same code can later load the ABDM Drug
Registry export with ``source="ABDM"`` and ``is_sample=False``.
"""

import csv
from pathlib import Path
from typing import Dict, Optional

from sqlalchemy.orm import Session

from . import composition as comp
from .models import DEMO_NOTE, DEMO_SOURCE, Medicine

DEMO_CSV = Path(__file__).resolve().parent.parent / "data" / "demo_medicines.csv"


def _clean(value: Optional[str]) -> Optional[str]:
    value = (value or "").strip()
    return value or None


def _parse_mrp(value: Optional[str]) -> Optional[float]:
    try:
        return float(value) if value not in (None, "") else None
    except ValueError:
        return None


def build_medicine(row: Dict[str, str], source: str, is_sample: bool, data_note: Optional[str]) -> Medicine:
    """Create a Medicine from a CSV row, computing the matching keys."""
    parts = comp.parse_composition(row["composition"])
    brand = row["brand_name"].strip()
    dosage_form = (row.get("dosage_form") or "").strip() or "Not specified"
    manufacturer = _clean(row.get("manufacturer"))

    return Medicine(
        brand_name=brand,
        composition=comp.composition_label(parts),
        strength=comp.strength_label(parts),
        dosage_form=dosage_form,
        release_type=comp.normalise_release(row.get("release_type")),
        route=_clean(row.get("route")),
        manufacturer=manufacturer,
        marketer=_clean(row.get("marketer")),
        pack_size=_clean(row.get("pack_size")),
        mrp=_parse_mrp(row.get("mrp")),
        source=source,
        registry_id=_clean(row.get("registry_id")),
        last_updated=_clean(row.get("last_updated")),
        is_sample=is_sample,
        data_note=data_note,
        ingredient_key=comp.ingredient_key(parts),
        composition_key=comp.composition_key(parts),
        base_form=comp.base_form(dosage_form),
        search_text=" ".join(
            filter(None, [brand.lower(), comp.composition_label(parts).lower(), (manufacturer or "").lower()])
        ),
    )


def sync_demo_medicines(db: Session) -> int:
    """Replace all DEMO rows with the contents of the demo CSV.

    Only rows with source == "DEMO" are touched, so registry data loaded
    later is never affected. Returns the number of rows inserted.
    """
    db.query(Medicine).filter(Medicine.source == DEMO_SOURCE).delete()
    with DEMO_CSV.open(newline="", encoding="utf-8") as handle:
        records = [
            build_medicine(row, source=DEMO_SOURCE, is_sample=True, data_note=DEMO_NOTE)
            for row in csv.DictReader(handle)
            if (row.get("brand_name") or "").strip()
        ]
    db.add_all(records)
    db.commit()
    return len(records)
