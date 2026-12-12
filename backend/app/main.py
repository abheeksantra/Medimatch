import logging
import os
import re
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import InterfaceError, OperationalError, ProgrammingError

from . import aliases as al
from . import catalogue as cat
from .catalogue_db import apply_schema, wait_for_database
from .database import get_conn, get_engine, is_serverless
from .rx_matcher import match_prescription
from .rx_parser import OcrLine
from .schemas import (
    AlternativeOut,
    AlternativesResponse,
    CategoryListResponse,
    GroupDetailResponse,
    GroupListResponse,
    MedicineDetailResponse,
    MedicineListResponse,
    PrescriptionMatchRequest,
    PrescriptionMatchResponse,
)

log = logging.getLogger("medimatch")

ID_PATTERN = r"^[0-9A-Za-z._-]{1,64}$"
_ID_RE = re.compile(ID_PATTERN)
MAX_PAGE = 10_000
MAX_PAGE_SIZE = 100


def _startup_tasks() -> None:
    """Local start-up: wait for PostgreSQL, create missing tables, build aliases if needed."""
    engine = get_engine()
    wait_for_database(engine, timeout_seconds=30)  # backend waits for DB readiness
    with engine.begin() as conn:
        apply_schema(conn)  # creates missing tables only; never drops data
        brand_count = cat.counts(conn)["brands"]
    if brand_count == 0:
        log.warning("Catalogue is empty. Import a dataset first (see README: 'Deployment' or backend/README.md).")
    else:
        with engine.begin() as conn:
            alias_count = conn.execute(text("SELECT count(*) FROM medicine_aliases")).scalar_one()
            if alias_count == 0:  # first start after the alias tables were added
                try:
                    al.sync_aliases(conn)
                    log.info("Built medicine aliases from the catalogue")
                except al.AliasSyncError as exc:
                    log.warning("Alias sync refused (search falls back to plain names): %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # On Vercel every cold start would repeat this, and a slow or sleeping
    # database would fail the whole function. The schema and aliases are set
    # up once by `python -m app.demo_catalogue` instead (see README).
    if not is_serverless():
        _startup_tasks()
    yield


app = FastAPI(
    title="MediMatch API",
    description=(
        "FastAPI + PostgreSQL backend for the MediMatch medicine catalogue: medicine search, "
        "comparison groups and prescription text lookup. " + cat.DATA_NOTICE
    ),
    version="0.3.0",
    lifespan=lifespan,
)

# The deployed site calls /api on its own domain, so CORS is only needed for
# local development servers, plus any extra origins listed (comma-separated)
# in MEDIMATCH_CORS_ORIGINS.
_extra_origins = [o.strip() for o in os.getenv("MEDIMATCH_CORS_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
        *_extra_origins,
    ],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.exception_handler(OperationalError)
@app.exception_handler(InterfaceError)
async def database_error_handler(_request: Request, exc: Exception):
    log.exception("Database error", exc_info=exc)
    return JSONResponse(status_code=503, content={"detail": "The medicine database is temporarily unavailable."})


@app.exception_handler(ProgrammingError)
async def schema_error_handler(_request: Request, exc: Exception):
    # e.g. the tables were never created on a new database
    log.exception("Database schema error", exc_info=exc)
    return JSONResponse(status_code=503, content={"detail": "The medicine database is not set up yet."})


@app.exception_handler(RuntimeError)
async def config_error_handler(_request: Request, exc: Exception):
    # e.g. DATABASE_URL is missing: log the reason, never send it to the browser
    log.exception("Server configuration error", exc_info=exc)
    return JSONResponse(status_code=503, content={"detail": "The MediMatch service is not configured correctly."})


def _page_params(
    page: int = Query(1, ge=1, le=MAX_PAGE, description="1-based page number"),
    page_size: int = Query(20, ge=1, le=MAX_PAGE_SIZE, description=f"Results per page (max {MAX_PAGE_SIZE})"),
) -> tuple[int, int]:
    return page, page_size


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

@app.get("/", tags=["Health"])
@app.get("/api/health", tags=["Health"])
def health(conn: Connection = Depends(get_conn)):
    return {
        "service": "MediMatch Backend API",
        "status": "ok",
        "database": "postgresql",
        "dataset": cat.DATASET,
        "record_counts": cat.counts(conn),
        "data_notice": cat.DATA_NOTICE,
        "docs_url": "/docs",
    }


# ---------------------------------------------------------------------------
# Medicines
# ---------------------------------------------------------------------------

def _resolve(conn: Connection, q: Optional[str], composition: Optional[str], partial: bool = False):
    """Resolve approved aliases in the search text before querying the catalogue."""
    if not q or not q.strip():
        return None, None
    index = al.load_alias_index(conn)
    if index.empty:
        return None, None  # aliases not built yet: plain name search, as before
    return al.resolve_query(q, index, composition, partial), index


def _with_interpretation(body: dict, resolution, index, total: int) -> dict:
    if resolution is not None:
        if total == 0:
            resolution.suggestion = al.suggest_correction(resolution, index)
            if resolution.partial_number:
                resolution.notes.append("No strength starting with that number yet: keep typing.")
            elif resolution.ingredient_ids and (resolution.strengths or resolution.bare_numbers):
                resolution.notes.append(
                    "No catalogue record has this exact ingredient strength. Strengths are never rounded or added "
                    "together; a single strength for a combination is only understood when it is a verified shorthand."
                )
        body["query_interpretation"] = al.interpretation(resolution, index)
    return body


@app.get("/api/medicines", response_model=MedicineListResponse, tags=["Medicines"])
def list_medicines(
    q: Optional[str] = Query(None, max_length=100, description="Words matched against brand, product, generic and manufacturer names"),
    brand: Optional[str] = Query(None, max_length=100),
    generic: Optional[str] = Query(None, max_length=100),
    product: Optional[str] = Query(None, max_length=100),
    manufacturer: Optional[str] = Query(None, max_length=100),
    category: Optional[str] = Query(None, max_length=100),
    composition: Optional[str] = Query(
        None, pattern="^(exact|contains)$",
        description="When an ingredient is recognised: 'exact' = only that ingredient set, 'contains' = combinations too",
    ),
    partial: bool = Query(False, description="Live search while typing: a trailing number is an unfinished strength"),
    paging: tuple[int, int] = Depends(_page_params),
    conn: Connection = Depends(get_conn),
):
    page, page_size = paging
    resolution, index = _resolve(conn, q, composition, partial)
    medicines, total = cat.search_medicines(
        conn, q=q, brand=brand, generic=generic, product=product, manufacturer=manufacturer,
        category=category, page=page, page_size=page_size, resolution=resolution,
    )
    return _with_interpretation({
        "data_notice": cat.DATA_NOTICE,
        "pagination": cat.page_info(page, page_size, total),
        "count": len(medicines),
        "medicines": medicines,
    }, resolution, index, total)


@app.get("/api/medicines/search", response_model=MedicineListResponse, tags=["Medicines"])
def search_medicines(
    q: str = Query("", max_length=100),
    limit: int = Query(10, ge=1, le=50),
    partial: bool = Query(False, description="Live search while typing: a trailing number is an unfinished strength"),
    conn: Connection = Depends(get_conn),
):
    """Kept for compatibility: same as ``/api/medicines?q=...&page_size=limit``."""
    if not q.strip():
        return {"data_notice": cat.DATA_NOTICE, "pagination": cat.page_info(1, limit, 0), "count": 0, "medicines": []}
    resolution, index = _resolve(conn, q, None, partial)
    medicines, total = cat.search_medicines(conn, q=q, page=1, page_size=limit, resolution=resolution)
    return _with_interpretation({
        "data_notice": cat.DATA_NOTICE,
        "pagination": cat.page_info(1, limit, total),
        "count": len(medicines),
        "medicines": medicines,
    }, resolution, index, total)


@app.get("/api/medicine-categories", response_model=CategoryListResponse, tags=["Medicines"])
def list_categories(conn: Connection = Depends(get_conn)):
    return {"category_notice": cat.CATEGORY_NOTICE, "categories": cat.list_categories(conn)}


def _medicine_or_404(conn: Connection, medicine_id: str) -> dict:
    medicine = cat.get_medicine(conn, medicine_id) if _ID_RE.match(medicine_id) else None
    if medicine is None:
        raise HTTPException(status_code=404, detail="Medicine not found in the catalogue.")
    return medicine


@app.get("/api/medicines/{medicine_id}", response_model=MedicineDetailResponse, tags=["Medicines"])
def get_medicine_detail(
    medicine_id: str = Path(..., max_length=64, description="C-DAC Brand Identifier"),
    conn: Connection = Depends(get_conn),
):
    medicine = _medicine_or_404(conn, medicine_id)
    group_id = medicine["comparison_group_id"]
    group = cat.get_group_summary(conn, group_id) if group_id else None
    associated = [b for b in cat.group_brands(conn, group_id) if b["id"] != medicine_id] if group_id else []
    return {
        "data_notice": cat.DATA_NOTICE,
        "medicine": medicine,
        "comparison_group": group,
        "associated_brands": associated,
    }


@app.get("/api/medicines/{medicine_id}/alternatives", response_model=AlternativesResponse, tags=["Medicines"])
def get_alternatives(
    medicine_id: str = Path(..., max_length=64),
    conn: Connection = Depends(get_conn),
):
    """Kept for compatibility: the other brands in the medicine's comparison group."""
    medicine = _medicine_or_404(conn, medicine_id)
    group_id = medicine["comparison_group_id"]
    others = [b for b in cat.group_brands(conn, group_id) if b["id"] != medicine_id] if group_id else []
    return AlternativesResponse(
        medicine=medicine,
        rule=f"{cat.MATCH_LABEL}: {cat.GROUP_RULE}. " + cat.DATA_NOTICE,
        count=len(others),
        alternatives=[
            AlternativeOut(medicine=o, match_level="catalogue_match", match_label=cat.MATCH_LABEL, differences=[])
            for o in others
        ],
    )


# ---------------------------------------------------------------------------
# Comparison groups
# ---------------------------------------------------------------------------

@app.get("/api/medicine-comparison-groups", response_model=GroupListResponse, tags=["Comparison groups"])
def list_comparison_groups(
    q: Optional[str] = Query(None, max_length=100, description="Generic, brand, product or manufacturer name"),
    category: Optional[str] = Query(None, max_length=100),
    paging: tuple[int, int] = Depends(_page_params),
    conn: Connection = Depends(get_conn),
):
    page, page_size = paging
    resolution, index = _resolve(conn, q, None)
    groups, total = cat.search_groups(conn, q=q, category=category, page=page, page_size=page_size, resolution=resolution)
    return _with_interpretation({
        "data_notice": cat.DATA_NOTICE,
        "pagination": cat.page_info(page, page_size, total),
        "count": len(groups),
        "groups": groups,
    }, resolution, index, total)


@app.get("/api/medicine-comparison-groups/{group_id}", response_model=GroupDetailResponse, tags=["Comparison groups"])
def get_comparison_group(
    group_id: str = Path(..., max_length=64, description="Comparison group id, e.g. CG001"),
    conn: Connection = Depends(get_conn),
):
    group = cat.get_group(conn, group_id) if _ID_RE.match(group_id) else None
    if group is None:
        raise HTTPException(status_code=404, detail="Comparison group not found.")
    return {"data_notice": cat.DATA_NOTICE} | group


# ---------------------------------------------------------------------------
# Prescription text lookup
# ---------------------------------------------------------------------------

HEADER_FOOTER_BAND = 0.08  # top/bottom 8% of the page


def _ocr_lines(payload: PrescriptionMatchRequest) -> list[OcrLine]:
    """Pair each submitted text line with its OCR confidence and page position.

    Lines the user typed or edited have no OCR line with identical text, so they
    carry no confidence and are marked as edited/typed.
    """
    norm = lambda t: " ".join(t.split()).lower()  # noqa: E731
    by_text = {}
    for ocr in payload.ocr_lines or []:
        by_text.setdefault(norm(ocr.text), ocr)
    lines = []
    for raw in payload.text.splitlines()[:300]:
        if not raw.strip():
            continue
        ocr = by_text.get(norm(raw))
        if ocr is None:
            lines.append(OcrLine(raw, source="edited" if payload.ocr_lines else "typed"))
            continue
        position = None
        if ocr.bbox and payload.page_height:
            if ocr.bbox.y1 <= payload.page_height * HEADER_FOOTER_BAND:
                position = "header"
            elif ocr.bbox.y0 >= payload.page_height * (1 - HEADER_FOOTER_BAND):
                position = "footer"
            else:
                position = "body"
        lines.append(OcrLine(raw, confidence=ocr.confidence, position=position, source="ocr"))
    return lines


@app.post("/api/prescription/match", response_model=PrescriptionMatchResponse, tags=["Prescription"])
def match_prescription_endpoint(payload: PrescriptionMatchRequest, conn: Connection = Depends(get_conn)):
    """Extract prescription entries from OCR text and match them strictly against the catalogue.

    Only lines that are structurally medicine entries are parsed. Each entry is
    matched on ingredient identity, the exact ingredient set, strength, dosage
    form, route and release type. Results are catalogue matches, not medical
    advice or substitution recommendations.
    """
    result = match_prescription(conn, _ocr_lines(payload))
    return {**result, "data_notice": cat.DATA_NOTICE}
