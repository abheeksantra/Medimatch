from contextlib import asynccontextmanager
from typing import List

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import and_, inspect
from sqlalchemy.orm import Session

from .database import Base, SessionLocal, engine, get_db
from .matching import ALTERNATIVES_RULE, MATCH_LABELS, find_alternatives, match_prescription_text
from .models import Medicine
from .schemas import (
    AlternativeOut,
    AlternativesResponse,
    MedicineDetailResponse,
    MedicineListResponse,
    PrescriptionMatchRequest,
    PrescriptionMatchResponse,
)
from .seed import sync_demo_medicines

DEMO_NOTICE = (
    "Results include DEMO records prepared for the project presentation. They "
    "have not been verified against the ABDM Drug Registry and contain no "
    "prices, certifications or bioequivalence data."
)
REGISTRY_NOTICE = "Records come from the imported registry dataset shown in each record's source field."


def _notice(medicines: List[Medicine]) -> str:
    return DEMO_NOTICE if any(m.is_sample for m in medicines) else REGISTRY_NOTICE


def _prepare_database() -> None:
    """Create tables, replacing the pre-Phase-1 schema if it is still present."""
    inspector = inspect(engine)
    if inspector.has_table("medicines"):
        columns = {col["name"] for col in inspector.get_columns("medicines")}
        if "composition_key" not in columns:
            Medicine.__table__.drop(bind=engine)
    Base.metadata.create_all(bind=engine)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _prepare_database()
    db = SessionLocal()
    try:
        sync_demo_medicines(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="MediMatch API",
    description="FastAPI + SQLite backend for MediMatch medicine search, alternatives and prescription text lookup.",
    version="0.2.0",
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
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", tags=["Health"])
@app.get("/api/health", tags=["Health"])
def health(db: Session = Depends(get_db)):
    total = db.query(Medicine).count()
    demo = db.query(Medicine).filter(Medicine.is_sample.is_(True)).count()
    return {
        "service": "MediMatch Backend API",
        "status": "ok",
        "total_records": total,
        "demo_records": demo,
        "data_notice": DEMO_NOTICE if demo else REGISTRY_NOTICE,
        "docs_url": "/docs",
    }


@app.get("/api/medicines", response_model=MedicineListResponse, tags=["Medicines"])
def list_medicines(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    medicines = db.query(Medicine).order_by(Medicine.brand_name.asc()).offset(skip).limit(limit).all()
    return MedicineListResponse(
        is_sample_dataset=any(m.is_sample for m in medicines),
        data_notice=_notice(medicines),
        count=len(medicines),
        medicines=medicines,
    )


@app.get("/api/medicines/search", response_model=MedicineListResponse, tags=["Medicines"])
def search_medicines(
    q: str = Query("", max_length=100, description="Brand name, ingredient or manufacturer"),
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
):
    """Every word in the query must appear in the brand, composition or manufacturer."""
    terms = q.lower().split()
    if not terms:
        return MedicineListResponse(is_sample_dataset=False, data_notice="", count=0, medicines=[])

    rows = (
        db.query(Medicine)
        .filter(and_(*[Medicine.search_text.like(f"%{term}%") for term in terms]))
        .limit(200)
        .all()
    )
    q_lower = q.strip().lower()

    def rank(med: Medicine):
        brand = med.brand_name.lower()
        if brand == q_lower:
            return (0, brand)
        if brand.startswith(q_lower):
            return (1, brand)
        if q_lower in brand:
            return (2, brand)
        return (3, brand)

    medicines = sorted(rows, key=rank)[:limit]
    return MedicineListResponse(
        is_sample_dataset=any(m.is_sample for m in medicines),
        data_notice=_notice(medicines),
        count=len(medicines),
        medicines=medicines,
    )


def _get_or_404(db: Session, medicine_id: int) -> Medicine:
    medicine = db.query(Medicine).filter(Medicine.id == medicine_id).first()
    if medicine is None:
        raise HTTPException(status_code=404, detail=f"Medicine with id {medicine_id} not found")
    return medicine


@app.get("/api/medicines/{medicine_id}", response_model=MedicineDetailResponse, tags=["Medicines"])
def get_medicine_detail(medicine_id: int, db: Session = Depends(get_db)):
    medicine = _get_or_404(db, medicine_id)
    return MedicineDetailResponse(
        is_sample_data=medicine.is_sample,
        data_notice=_notice([medicine]),
        medicine=medicine,
    )


@app.get(
    "/api/medicines/{medicine_id}/alternatives",
    response_model=AlternativesResponse,
    tags=["Medicines"],
)
def get_alternatives(medicine_id: int, db: Session = Depends(get_db)):
    medicine = _get_or_404(db, medicine_id)
    alternatives = [
        AlternativeOut(medicine=alt, match_level=level, match_label=MATCH_LABELS[level], differences=diffs)
        for alt, level, diffs in find_alternatives(db, medicine)
    ]
    return AlternativesResponse(
        medicine=medicine,
        rule=ALTERNATIVES_RULE,
        count=len(alternatives),
        alternatives=alternatives,
    )


@app.post("/api/prescription/match", response_model=PrescriptionMatchResponse, tags=["Prescription"])
def match_prescription(payload: PrescriptionMatchRequest, db: Session = Depends(get_db)):
    """Look up dataset entries whose names resemble lines of OCR text.

    The similarity score compares characters only. Users must confirm each
    suggestion against their prescription.
    """
    lines = match_prescription_text(db, payload.text)
    return PrescriptionMatchResponse(
        lines=lines,
        data_notice=(
            "Text similarity compares the OCR text with names in the dataset. It does not "
            "confirm the medicine. Check every suggestion against the original prescription."
        ),
    )
