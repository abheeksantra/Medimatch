from typing import List
from pydantic import BaseModel, ConfigDict


class MedicineOut(BaseModel):
    """Serialized medicine record returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    brand_name: str
    generic_name: str
    active_ingredients: str
    strength: str
    dosage_form: str
    manufacturer: str
    route: str
    is_sample: bool
    data_label: str


class MedicineListResponse(BaseModel):
    """Collection response with explicit sample-data notice."""

    is_sample_dataset: bool
    data_notice: str
    count: int
    medicines: List[MedicineOut]


class MedicineDetailResponse(BaseModel):
    """Single-medicine response with explicit sample-data notice."""

    is_sample_data: bool
    data_notice: str
    medicine: MedicineOut
