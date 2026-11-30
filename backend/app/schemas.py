from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class MedicineOut(BaseModel):
    """Serialized medicine record returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    brand_name: str
    composition: str
    strength: str
    dosage_form: str
    release_type: str
    route: Optional[str] = None
    manufacturer: Optional[str] = None
    marketer: Optional[str] = None
    pack_size: Optional[str] = None
    mrp: Optional[float] = None
    source: str
    registry_id: Optional[str] = None
    last_updated: Optional[str] = None
    is_sample: bool
    data_note: Optional[str] = None


class MedicineListResponse(BaseModel):
    is_sample_dataset: bool
    data_notice: str
    count: int
    medicines: List[MedicineOut]


class MedicineDetailResponse(BaseModel):
    is_sample_data: bool
    data_notice: str
    medicine: MedicineOut


class AlternativeOut(BaseModel):
    medicine: MedicineOut
    match_level: str  # same_composition_form | different_form_or_release | different_strength
    match_label: str
    differences: List[str]


class AlternativesResponse(BaseModel):
    medicine: MedicineOut
    rule: str
    count: int
    alternatives: List[AlternativeOut]


class PrescriptionMatchRequest(BaseModel):
    text: str = Field(..., max_length=8000, description="OCR text (optionally corrected by the user)")


class LineMatchOut(BaseModel):
    """A dataset entry whose name resembles a line of OCR text.

    ``text_similarity`` (0-100) only measures how similar the OCR'd characters
    are to the brand/composition text. It says nothing about whether the
    medicine is correct or clinically equivalent - the user must confirm it.
    """

    medicine: MedicineOut
    text_similarity: int
    compared_with: str  # "brand name" | "composition"
    matched_text: str  # the fragment of the OCR line that was compared


class PrescriptionLineOut(BaseModel):
    text: str
    matches: List[LineMatchOut]


class PrescriptionMatchResponse(BaseModel):
    lines: List[PrescriptionLineOut]
    data_notice: str
