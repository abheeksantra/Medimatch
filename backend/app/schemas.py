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
    category: Optional[str] = Field(None, description="Heuristic browsing label")
    comparison_group_id: Optional[str] = None
    comparison_position: Optional[int] = None
    license_status: str
    license_number: Optional[str] = None
    source_last_updated_on: Optional[date] = None
    data_source: str
    is_sample: bool = False
    composition_match: Optional[str] = Field(
        None, description="Set when the search named an ingredient: same_ingredients | combination"
    )
    name_match: Optional[str] = Field(
        None, description="Set when the search named a C-DAC brand: exact_brand | related_brand"
    )


class MedicineDetailOut(MedicineOut):
    generic: GenericDetailOut
    excipient: Optional[str] = None


class PageOut(BaseModel):
    page: int
    page_size: int
    total: int
    total_pages: int


class QueryTermOut(BaseModel):
    text: str
    alias_type: str  # generic_name | brand_name | synonym | spelling_variant | ocr_variant
    alias_type_label: str
    matched_alias: str
    resolves_to: List[str]
    in_catalogue: bool
    source: str
    source_reference: Optional[str] = None
    note: Optional[str] = None


class SuggestionOut(BaseModel):
    entered: str
    suggested: str
    alias_type: str
    alias_type_label: str
    resolves_to: List[str]
    query: str
    reason: str


class ShorthandOut(BaseModel):
    entered: str
    shorthand: str
    components: List[str]
    source_reference: str


class QueryInterpretationOut(BaseModel):
    """How the search text was understood. Only approved aliases are used."""

    query: str
    uses_aliases: bool
    terms: List[QueryTermOut]
    ingredients: List[str]
    also_known_as: List[str]
    strengths: List[str]
    dosage_form: Optional[str] = None
    route: Optional[str] = None
    release: Optional[str] = None
    composition: Optional[str] = None  # exact | contains
    partial_strength: Optional[str] = None
    shorthand: Optional[ShorthandOut] = None
    literal_terms: List[str]
    notes: List[str]
    suggestion: Optional[SuggestionOut] = None


class MedicineListResponse(BaseModel):
    data_notice: str
    pagination: PageOut
    count: int
    medicines: List[MedicineOut]
    query_interpretation: Optional[QueryInterpretationOut] = None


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
    query_interpretation: Optional[QueryInterpretationOut] = None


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


class OcrBox(BaseModel):
    x0: float
    y0: float
    x1: float
    y1: float


class OcrLineIn(BaseModel):
    text: str = Field(..., max_length=500)
    confidence: Optional[float] = Field(None, ge=0, le=100)
    bbox: Optional[OcrBox] = None


class PrescriptionMatchRequest(BaseModel):
    text: str = Field(..., max_length=8000, description="Prescription text (OCR output, optionally corrected by the user)")
    ocr_lines: Optional[List[OcrLineIn]] = Field(
        None, max_length=300, description="Per-line OCR output (text, confidence, bounding box) from the OCR engine"
    )
    page_height: Optional[float] = Field(None, gt=0, description="Image height in pixels, for header/footer detection")


class ParsedIngredientOut(BaseModel):
    name: str
    display_name: Optional[str] = Field(
        default=None, description="Name to show: as written, or the identified ingredient when OCR text was corrected"
    )
    canonical_name: str
    salt: Optional[str] = None
    strength: Optional[str] = None
    strength_normalised: Optional[str] = None
    alias_note: Optional[str] = None
    ocr_corrected_from: Optional[str] = None
    possible_strengths: List[str] = Field(default_factory=list, description="Catalogue strength candidates only; not confirmed prescription values")


class ParsedLineOut(BaseModel):
    brand: Optional[str] = None
    brand_in_catalogue: bool
    brand_note: Optional[str] = None
    ingredients: List[ParsedIngredientOut]
    dosage_form: Optional[str] = None
    dosage_form_source: Optional[str] = None
    route: Optional[str] = None
    route_source: Optional[str] = None
    release: Optional[str] = None
    release_source: Optional[str] = None


class MatchCandidateOut(BaseModel):
    medicine: MedicineOut
    category: str
    category_label: str
    reasons: List[str]
    catalogue_formulation: str


class MatchGroupOut(BaseModel):
    category: str  # exact | uncertain (exact match whose reading needs confirmation)
    label: str
    help: str
    total: int
    candidates: List[MatchCandidateOut]


class PrescriptionLineOut(BaseModel):
    text: str
    detection: str = "structure"  # structure | known_brand_only (possible medicine line, needs confirmation)
    ocr_confidence: Optional[int] = None
    source: str  # ocr | edited | typed
    parsed: ParsedLineOut
    review_required: bool
    review_reasons: List[str]
    status: str  # exact | uncertain | no_match
    status_label: str
    excluded_non_exact: int  # records with a prescribed ingredient that are not exact matches (not returned)
    groups: List[MatchGroupOut]


class IgnoredLineOut(BaseModel):
    text: str
    reason: str


class PrescriptionMatchResponse(BaseModel):
    lines: List[PrescriptionLineOut]
    ignored_lines: List[IgnoredLineOut]
    disclaimer: str
    data_notice: str
