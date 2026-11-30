from sqlalchemy.orm import Session

from .models import Medicine, SAMPLE_DATA_LABEL

ILLUSTRATIVE_SAMPLE_MEDICINES = [
    {
        "brand_name": "LipiDemo 20 (Sample)",
        "generic_name": "Atorvastatin",
        "active_ingredients": "Atorvastatin Calcium",
        "strength": "20 mg",
        "dosage_form": "Film-Coated Tablet",
        "manufacturer": "SampleHealth Pharma A",
        "route": "Oral",
    },
    {
        "brand_name": "AtorvaSample 20 (Sample)",
        "generic_name": "Atorvastatin",
        "active_ingredients": "Atorvastatin Calcium",
        "strength": "20 mg",
        "dosage_form": "Film-Coated Tablet",
        "manufacturer": "SampleCare Generics B",
        "route": "Oral",
    },
    {
        "brand_name": "AugmentDemo 625 (Sample)",
        "generic_name": "Amoxicillin / Clavulanate",
        "active_ingredients": "Amoxicillin + Clavulanic Acid",
        "strength": "500 mg / 125 mg",
        "dosage_form": "Tablet",
        "manufacturer": "SampleHealth Pharma A",
        "route": "Oral",
    },
    {
        "brand_name": "ClavSample 625 (Sample)",
        "generic_name": "Amoxicillin / Clavulanate",
        "active_ingredients": "Amoxicillin + Clavulanic Acid",
        "strength": "500 mg / 125 mg",
        "dosage_form": "Film-Coated Tablet",
        "manufacturer": "DemoBio Labs C",
        "route": "Oral",
    },
    {
        "brand_name": "GlucoDemo XR 500 (Sample)",
        "generic_name": "Metformin",
        "active_ingredients": "Metformin Hydrochloride",
        "strength": "500 mg",
        "dosage_form": "Extended-Release Tablet",
        "manufacturer": "SampleCare Generics B",
        "route": "Oral",
    },
    {
        "brand_name": "MetSample SR 500 (Sample)",
        "generic_name": "Metformin",
        "active_ingredients": "Metformin Hydrochloride",
        "strength": "500 mg",
        "dosage_form": "Sustained-Release Tablet",
        "manufacturer": "Illustrative MedCorp D",
        "route": "Oral",
    },
    {
        "brand_name": "NorvaDemo 5 (Sample)",
        "generic_name": "Amlodipine",
        "active_ingredients": "Amlodipine Besylate",
        "strength": "5 mg",
        "dosage_form": "Oral Tablet",
        "manufacturer": "SampleHealth Pharma A",
        "route": "Oral",
    },
    {
        "brand_name": "AmloSample 5 (Sample)",
        "generic_name": "Amlodipine",
        "active_ingredients": "Amlodipine Besylate",
        "strength": "5 mg",
        "dosage_form": "Tablet",
        "manufacturer": "DemoBio Labs C",
        "route": "Oral",
    },
    {
        "brand_name": "NexDemo 40 (Sample)",
        "generic_name": "Esomeprazole",
        "active_ingredients": "Esomeprazole Magnesium",
        "strength": "40 mg",
        "dosage_form": "Delayed-Release Capsule",
        "manufacturer": "Illustrative MedCorp D",
        "route": "Oral",
    },
    {
        "brand_name": "EsomeSample 40 (Sample)",
        "generic_name": "Esomeprazole",
        "active_ingredients": "Esomeprazole Magnesium",
        "strength": "40 mg",
        "dosage_form": "Enteric-Coated Capsule",
        "manufacturer": "SampleCare Generics B",
        "route": "Oral",
    },
]


def seed_sample_medicines(db: Session) -> int:
    """Populate the database with 10 illustrative sample records if empty.

    Returns the number of inserted rows.
    """
    existing_count = db.query(Medicine).count()
    if existing_count > 0:
        return 0

    records = [
        Medicine(
            **item,
            is_sample=True,
            data_label=SAMPLE_DATA_LABEL,
        )
        for item in ILLUSTRATIVE_SAMPLE_MEDICINES
    ]
    db.add_all(records)
    db.commit()
    return len(records)
