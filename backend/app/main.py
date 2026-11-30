from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import or_
from sqlalchemy.orm import Session

from .database import Base, SessionLocal, engine, get_db
from .models import Medicine
from .schemas import MedicineDetailResponse, MedicineListResponse
from .seed import seed_sample_medicines

SAMPLE_NOTICE = (
    "All records currently returned by this API are illustrative sample entries for "
    "development only. They are not clinically verified, bioequivalent-tested, "
    "regulatory-approved, or priced."
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite tables and seed illustrative sample data on startup."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_sample_medicines(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="MediMatch API",
    description=(
        "FastAPI + SQLite backend for MediMatch medicine lookup. "
        "Note: Initial records are clearly labelled illustrative sample data."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

# Allow the local Vite React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", tags=["Health"])
def read_root():
    """Health check and API entrypoint summary."""
    return {
        "service": "MediMatch Backend API",
        "status": "ok",
        "is_sample_dataset": True,
        "data_notice": SAMPLE_NOTICE,
        "docs_url": "/docs",
    }


@app.get("/api/medicines", response_model=MedicineListResponse, tags=["Medicines"])
def list_medicines(
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(50, ge=1, le=200, description="Maximum records to return"),
    db: Session = Depends(get_db),
):
    """List medicines stored in the SQLite database."""
    medicines = db.query(Medicine).order_by(Medicine.id.asc()).offset(skip).limit(limit).all()
    return MedicineListResponse(
        is_sample_dataset=any(m.is_sample for m in medicines),
        data_notice=SAMPLE_NOTICE,
        count=len(medicines),
        medicines=medicines,
    )


@app.get("/api/medicines/search", response_model=MedicineListResponse, tags=["Medicines"])
def search_medicines(
    q: str = Query("", description="Search query matching brand name or active ingredients"),
    db: Session = Depends(get_db),
):
    """Search medicines by brand_name or active_ingredients (case-insensitive)."""
    term = q.strip()
    query = db.query(Medicine)
    if term:
        pattern = f"%{term}%"
        query = query.filter(
            or_(
                Medicine.brand_name.ilike(pattern),
                Medicine.active_ingredients.ilike(pattern),
            )
        )
    medicines = query.order_by(Medicine.id.asc()).all()
    return MedicineListResponse(
        is_sample_dataset=any(m.is_sample for m in medicines),
        data_notice=SAMPLE_NOTICE,
        count=len(medicines),
        medicines=medicines,
    )


@app.get("/api/medicines/{medicine_id}", response_model=MedicineDetailResponse, tags=["Medicines"])
def get_medicine_detail(
    medicine_id: int,
    db: Session = Depends(get_db),
):
    """Fetch full details for a single medicine by its ID."""
    medicine = db.query(Medicine).filter(Medicine.id == medicine_id).first()
    if medicine is None:
        raise HTTPException(status_code=404, detail=f"Medicine with id {medicine_id} not found")

    return MedicineDetailResponse(
        is_sample_data=medicine.is_sample,
        data_notice=SAMPLE_NOTICE,
        medicine=medicine,
    )
