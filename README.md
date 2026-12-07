# MediMatch

College project demo (Phase 1). MediMatch helps users read medicine names from a
prescription image, look up each medicine's composition, and explore other brands
that list the same active ingredients.

**Stack:** React + Vite + Tailwind CSS (frontend) · FastAPI + PostgreSQL (backend) ·
Tesseract.js (OCR, runs in the browser)

## Features

1. **Search** 1,200 brand records by brand, generic, product or manufacturer, with a
   category filter, pagination and keyboard-friendly autocomplete.
2. **Medicine details:** generic formulation, dose form, route and substance codes,
   manufacturer, C-DAC identifiers, source dates and (collapsed) source clinical text.
3. **Comparison groups:** each group holds the 4 catalogue brands that share one C-DAC
   Generic Identifier ("Same C-DAC generic formulation record"), compared side by side.
4. **Prescription OCR:** upload a photo, get the text from real OCR, correct any
   mistakes, then look the lines up in the catalogue.

A comparison group is a **catalogue match** (a data-linkage rule). It is **not** a test of
clinical equivalence or a recommendation to substitute.

### OCR text similarity

When OCR text is looked up, each suggestion shows a **text similarity** percentage:
how closely the scanned characters resemble a product, brand or generic name in the
catalogue (Python `difflib`). It is not a medicine match or clinical score, and the
user must confirm each suggestion.

## Data

The catalogue is stored permanently in **PostgreSQL**, which is the source of truth. It is
imported from C-DAC CDCI flat-file extracts (1,200 brands, 300 generics, 977 products,
80 suppliers, 300 comparison groups). The source CSVs are **not in git** because their
redistribution terms are unclear. See `backend/data/cdci/README.md` for how to provide them. Licence status is `UNKNOWN` in the
source. There are no prices, MRP, pack sizes or availability. Category labels are
heuristic. The selection report (`README_SELECTION_REPORT.md`) is supplied with the data files.

The old 36-record demo CSV (`backend/data/demo_medicines.csv`) is no longer loaded.

## Running the demo (Windows)

1. First time only: set up PostgreSQL and import the catalogue (see `backend/README.md`):

   ```powershell
   .\backend\scripts\db.ps1 init
   .\backend\scripts\import-catalogue.ps1
   ```

2. Start the backend. This also starts PostgreSQL:

   ```powershell
   .\backend\run.ps1
   ```

3. In a second terminal, start the frontend:

   ```powershell
   npm install
   npm run dev
   ```

4. Open the URL Vite prints (normally http://localhost:5173). Vite forwards `/api`
   requests to the backend on port 8000. The browser never sees database credentials.

The first OCR scan downloads the Tesseract engine and English language data
(a few MB) from a CDN, so **the demo machine needs internet for the first scan**.

## Build

```powershell
npm run build
```

## Next steps (planned)

Add verified prices/pack sizes and licence data if an authoritative source becomes
available, and improve OCR (Hindi, PDF, offline language data).
