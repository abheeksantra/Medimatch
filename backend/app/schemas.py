"""Response models for the catalogue-backed MediMatch API.

All C-DAC identifiers are strings. They are never converted to numbers.
"""

from datetime import date
from typing import List, Optional

from pydantic import BaseModel, Field


class SupplierOut(BaseModel):
    id: str
    name: str
    country: Optional[str] = None


class GenericSummaryOut(BaseModel):
    id: str
    name: str
    dose_form_names: Optional[str] = None
    route_of_administration_codes: Optional[str] = None


class GenericDetailOut(GenericSummaryOut):
    substance_identifiers: Optional[str] = None
    dose_form_identifiers: Optional[str] = None
    therapeutic_role: Optional[str] = None
    indication: Optional[str] = None
    contra_indication: Optional[str] = None
    interaction_with_drugs: Optional[str] = None
    classification_of_drugs: Optional[str] = None
    source_regulatory: Optional[str] = None
    source_last_updated_on: Optional[date] = None
    clinical_text_notice: str


class MedicineOut(BaseModel):
    """One brand record with its product, supplier and generic formulation."""

    id: str = Field(description="C-DAC Brand Identifier")
    brand_name: str = Field(description="Full source formulation label")
    product_id: str
    product_name: str = Field(description="Short product label")
    manufacturer: str = Field(description="Supplier name from SupplierMaster")
    supplier: SupplierOut
    generic: GenericSummaryOut
    category: Optional[str] = Field(None, description="Heuristic demo browsing label")
    comparison_group_id: Optional[str] = None
    comparison_position: Optional[int] = None
    license_status: str
    license_number: Optional[str] = None
    source_last_updated_on: Optional[date] = None
    data_source: str
    is_sample: bool = False


class MedicineDetailOut(MedicineOut):
    generic: GenericDetailOut
    excipient: Optional[str] = None


class PageOut(BaseModel):
    page: int
    page_size: int
    total: int
    total_pages: int


class MedicineListResponse(BaseModel):
    data_notice: str
    pagination: PageOut
    count: int
    medicines: List[MedicineOut]


class GroupSummaryOut(BaseModel):
    id: str
    category: str
    generic: GenericSummaryOut
    brand_count: int
    match_label: str


class MedicineDetailResponse(BaseModel):
    data_notice: str
    medicine: MedicineDetailOut
    comparison_group: Optional[GroupSummaryOut] = None
    associated_brands: List[MedicineOut]


class GroupBrandOut(BaseModel):
    id: str
    brand_name: str
    product_name: str
    manufacturer: str


class GroupListItemOut(GroupSummaryOut):
    brands: List[GroupBrandOut]


class GroupListResponse(BaseModel):
    data_notice: str
    pagination: PageOut
    count: int
    groups: List[GroupListItemOut]


class GroupDetailResponse(BaseModel):
    data_notice: str
    id: str
    category: str
    category_notice: str
    match_label: str
    selection_rule: Optional[str] = None
    comparison_scope: Optional[str] = None
    comparison_note: Optional[str] = None
    selected_brand_count: int
    available_source_brand_count: Optional[int] = None
    generic: GenericDetailOut
    brands: List[MedicineOut]


class CategoryOut(BaseModel):
    category: str
    group_count: int
    brand_count: int


class CategoryListResponse(BaseModel):
    category_notice: str
    categories: List[CategoryOut]


class AlternativeOut(BaseModel):
    medicine: MedicineOut
    match_level: str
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
    """A catalogue entry whose name resembles a line of OCR text.

    ``text_similarity`` (0-100) only measures how similar the OCR'd characters
    are to a product/brand/generic name. It says nothing about whether the
    medicine is correct or clinically equivalent - the user must confirm it.
    """

    medicine: MedicineOut
    text_similarity: int
    compared_with: str  # "brand name" | "generic name"
    matched_text: str


class PrescriptionLineOut(BaseModel):
    text: str
    matches: List[LineMatchOut]


class PrescriptionMatchResponse(BaseModel):
    lines: List[PrescriptionLineOut]
    data_notice: str
