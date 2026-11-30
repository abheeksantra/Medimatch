from sqlalchemy import Boolean, Column, Float, Integer, String

from .database import Base

DEMO_SOURCE = "DEMO"
DEMO_NOTE = (
    "Demo record prepared for the project presentation. Not verified against "
    "the ABDM Drug Registry. No price or regulatory information is included."
)


class Medicine(Base):
    """A single medicine brand / SKU."""

    __tablename__ = "medicines"

    id = Column(Integer, primary_key=True, index=True)
    brand_name = Column(String(200), nullable=False, index=True)

    # Human-readable composition, e.g. "Amoxicillin 500 mg + Clavulanic Acid 125 mg"
    composition = Column(String(500), nullable=False)
    strength = Column(String(120), nullable=False)
    dosage_form = Column(String(120), nullable=False)
    release_type = Column(String(80), nullable=False, default="Not specified")
    route = Column(String(80), nullable=True)

    manufacturer = Column(String(200), nullable=True)
    marketer = Column(String(200), nullable=True)
    pack_size = Column(String(80), nullable=True)
    mrp = Column(Float, nullable=True)  # INR, only when present in the source data

    # Provenance - lets the UI clearly separate demo rows from registry rows
    source = Column(String(40), nullable=False, default=DEMO_SOURCE, index=True)
    registry_id = Column(String(120), nullable=True)
    last_updated = Column(String(40), nullable=True)
    is_sample = Column(Boolean, nullable=False, default=True)
    data_note = Column(String(300), nullable=True)

    # Derived keys used by the explainable matching rules (see composition.py)
    ingredient_key = Column(String(500), nullable=False, index=True)
    composition_key = Column(String(500), nullable=False, index=True)
    base_form = Column(String(60), nullable=False)
    search_text = Column(String(1000), nullable=False)
