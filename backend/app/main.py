import logging
import re
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.engine import Connection
from sqlalchemy.exc import InterfaceError, OperationalError

from . import catalogue as cat
from .catalogue_db import apply_schema, wait_for_database
from .database import get_conn, get_engine
from .matching import match_prescription_text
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


@asynccontextmanager
async def lifespan(_app: FastAPI):
    engine = get_engine()
    wait_for_database(engine, timeout_seconds=30)  # backend waits for DB readiness
    with engine.begin() as conn:
        apply_schema(conn)  # creates missing tables only; never drops data
        brand_count = cat.counts(conn)["brands"]
    if brand_count == 0:
        log.warning("Catalogue is empty. Run backend\\scripts\\import-catalogue.ps1")
    yield


app = FastAPI(
    title="MediMatch API",
    description=(
        "FastAPI + PostgreSQL backend for the MediMatch C-DAC demo catalogue: medicine search, "
        "comparison groups and prescription text lookup. " + cat.DATA_NOTICE
    ),
    version="0.3.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.exception_handler(OperationalError)
@app.exception_handler(InterfaceError)
async def database_error_handler(_request: Request, exc: Exception):
    log.exception("Database error", exc_info=exc)
    return JSONResponse(status_code=503, content={"detail": "The medicine database is temporarily unavailable."})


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
        "record_counts": cat.counts(conn),
        "data_notice": cat.DATA_NOTICE,
        "docs_url": "/docs",
    }


# ---------------------------------------------------------------------------
# Medicines
# ---------------------------------------------------------------------------

@app.get("/api/medicines", response_model=MedicineListResponse, tags=["Medicines"])
def list_medicines(
    q: Optional[str] = Query(None, max_length=100, description="Words matched against brand, product, generic and manufacturer names"),
    brand: Optional[str] = Query(None, max_length=100),
    generic: Optional[str] = Query(None, max_length=100),
    product: Optional[str] = Query(None, max_length=100),
    manufacturer: Optional[str] = Query(None, max_length=100),
    category: Optional[str] = Query(None, max_length=100),
    paging: tuple[int, int] = Depends(_page_params),
    conn: Connection = Depends(get_conn),
):
    page, page_size = paging
    medicines, total = cat.search_medicines(
        conn, q=q, brand=brand, generic=generic, product=product, manufacturer=manufacturer,
        category=category, page=page, page_size=page_size,
    )
    return {
        "data_notice": cat.DATA_NOTICE,
        "pagination": cat.page_info(page, page_size, total),
        "count": len(medicines),
        "medicines": medicines,
    }


@app.get("/api/medicines/search", response_model=MedicineListResponse, tags=["Medicines"])
def search_medicines(
    q: str = Query("", max_length=100),
    limit: int = Query(10, ge=1, le=50),
    conn: Connection = Depends(get_conn),
):
    """Kept for compatibility: same as ``/api/medicines?q=...&page_size=limit``."""
    if not q.strip():
        return {"data_notice": cat.DATA_NOTICE, "pagination": cat.page_info(1, limit, 0), "count": 0, "medicines": []}
    medicines, total = cat.search_medicines(conn, q=q, page=1, page_size=limit)
    return {
        "data_notice": cat.DATA_NOTICE,
        "pagination": cat.page_info(1, limit, total),
        "count": len(medicines),
        "medicines": medicines,
    }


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
        rule=f"{cat.MATCH_LABEL}: brands that share the C-DAC Generic Identifier. " + cat.DATA_NOTICE,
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
    groups, total = cat.search_groups(conn, q=q, category=category, page=page, page_size=page_size)
    return {
        "data_notice": cat.DATA_NOTICE,
        "pagination": cat.page_info(page, page_size, total),
        "count": len(groups),
        "groups": groups,
    }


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

@app.post("/api/prescription/match", response_model=PrescriptionMatchResponse, tags=["Prescription"])
def match_prescription(payload: PrescriptionMatchRequest, conn: Connection = Depends(get_conn)):
    """Look up catalogue entries whose names resemble lines of OCR text.

    The similarity score compares characters only. Users must confirm each
    suggestion against their prescription.
    """
    return PrescriptionMatchResponse(
        lines=match_prescription_text(conn, payload.text),
        data_notice=(
            "Text similarity compares the OCR text with names in the catalogue. It does not "
            "confirm the medicine. Check every suggestion against the original prescription."
        ),
    )
