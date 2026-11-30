from sqlalchemy import Boolean, Column, Integer, String

from .database import Base

SAMPLE_DATA_LABEL = "ILLUSTRATIVE SAMPLE DATA — NOT CLINICALLY VERIFIED"


class Medicine(Base):
    """SQLAlchemy model representing a medicine catalog entry."""

    __tablename__ = "medicines"

    id = Column(Integer, primary_key=True, index=True)
    brand_name = Column(String(150), nullable=False, index=True)
    generic_name = Column(String(150), nullable=False, index=True)
    active_ingredients = Column(String(255), nullable=False, index=True)
    strength = Column(String(80), nullable=False)
    dosage_form = Column(String(100), nullable=False)
    manufacturer = Column(String(150), nullable=False)
    route = Column(String(80), nullable=False)

    # Clearly distinguishes illustrative seed rows from verified clinical data
    is_sample = Column(Boolean, nullable=False, default=True)
    data_label = Column(String(160), nullable=False, default=SAMPLE_DATA_LABEL)
