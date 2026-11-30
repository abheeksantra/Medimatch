# MediMatch

College project demo (Phase 1). MediMatch helps users read medicine names from a
prescription image, look up each medicine's composition, and explore other brands
that list the same active ingredients.

**Stack:** React + Vite + Tailwind CSS (frontend) · FastAPI + SQLite (backend) ·
Tesseract.js (OCR, runs in the browser)

## Features

1. **Search** by brand name or active ingredient, with keyboard-friendly autocomplete.
2. **Medicine details:** composition, strength, dosage form, release type, manufacturer
   and data source.
3. **Prescription OCR:** upload a photo, get the text from real OCR, correct any
   mistakes, then look the lines up in the dataset.
4. **Potential alternatives:** found with three explainable rules (see below).
5. **Side-by-side comparison** with differences highlighted.

### Alternative matching rules

An alternative must list exactly the same set of active ingredients. It is then
grouped as one of:

| Group | Meaning |
|---|---|
| Same ingredients, strength & dosage form | Same composition, strength, form and release type |
| Same ingredients & strength, different form or release type | Shown with a warning |
| Same ingredients, different strength | Shown with a warning |

This is an ingredient-based comparison only. It is **not** a test of clinical
equivalence or bioequivalence.

### OCR text similarity

When OCR text is looked up, each suggestion shows a **text similarity** percentage:
how closely the scanned characters resemble a brand name or composition in the
dataset (Python `difflib`). It is not a medicine match or clinical score, and the
user must confirm each suggestion.

## Data

`backend/data/demo_medicines.csv` holds 36 **demo records** compiled for the
presentation. They are labelled `DEMO` everywhere in the UI and API, have **not** been
verified against the ABDM Drug Registry, and contain no prices, pack sizes or
certifications. These fields show "Not available" / "Price not available".

## Running the demo (Windows)

1. Start the backend (first time: see `backend/README.md` for setup):

   ```powershell
   .\backend\run.ps1
   ```

2. In a second terminal, start the frontend:

   ```powershell
   npm install
   npm run dev
   ```

3. Open the URL Vite prints (normally http://localhost:5173). Vite forwards `/api`
   requests to the backend on port 8000.

The first OCR scan downloads the Tesseract engine and English language data
(a few MB) from a CDN, so **the demo machine needs internet for the first scan**.

## Build

```powershell
npm run build
```

## Phase 2 (planned)

Import the ABDM Drug Registry dataset, add verified prices/pack sizes where available,
improve OCR (Hindi, PDF, offline language data), refine matching, tests and documentation.
