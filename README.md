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

The public deployment serves the same C-DAC catalogue from Neon (see "Deployment" below).
Locally, the catalogue is stored permanently in **PostgreSQL**, which is the source of truth. It is
imported from C-DAC CDCI flat-file extracts (1,200 brands, 300 generics, 977 products,
80 suppliers, 300 comparison groups). The source CSVs are **not in git** because their
redistribution terms are unclear. See `backend/data/cdci/README.md` for how to provide them. Licence status is `UNKNOWN` in the
source. There are no prices, MRP, pack sizes or availability. Category labels are
heuristic. The selection report (`README_SELECTION_REPORT.md`) is supplied with the data files.

The 36-record Phase 1 demo CSV (`backend/data/demo_medicines.csv`) is not loaded by default; see "Demo dataset (optional)".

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

## Deployment (Vercel + Neon PostgreSQL)

The public site runs on **Vercel** (React frontend + FastAPI as a Python function) with a
**Neon** PostgreSQL database. Everything is served from one domain: the browser calls
`/api/...` on the same site, so there is no CORS setup and no API URL to configure.

> **Public data: the C-DAC catalogue sample.** The live site serves the 1,200-brand C-DAC CDCI
> sample (300 comparison groups) from Neon. Its redistribution licence is still **unconfirmed**
> (licence status `UNKNOWN` in the source); the project owner decided on 2026-12-12 to publish
> it anyway. The raw CSVs are still not committed to git or uploaded to Vercel: they are only
> read on your PC by the importer, which writes the rows into Neon.

### How it is wired

| File | Purpose |
|---|---|
| `vercel.json` | Vite build (`npm run build` → `dist/`), the Python function, and the rewrite `/api/(.*)` → `/api/index` |
| `api/index.py` | Vercel Python entry point. Imports the FastAPI app from `backend/app/main.py` unchanged |
| `requirements.txt` (root) | Python packages for the function. Keep in step with `backend/requirements.txt` |
| `.vercelignore` | Keeps `.env` files, the raw C-DAC CSVs, virtualenvs and local database files out of uploads |
| `backend/app/importer.py` | The existing C-DAC importer: validates against the SHA-256 manifest, then upserts in one transaction |

On Vercel the API reads one environment variable, **`DATABASE_URL`**. A Neon URL such as
`postgresql://user:pass@ep-xxx-pooler.region.aws.neon.tech/neondb?sslmode=require` works as
is: the backend switches it to the pg8000 driver and uses certificate-verified TLS. Use the
**pooled** string (host contains `-pooler`) on Vercel. On Vercel the backend does not create
tables at start-up (that would slow every cold start); the importer does it once.

What the deployed site does with prescriptions: images are read by Tesseract.js **in the
visitor's browser** and never uploaded. Only the (editable) text lines are sent to
`/api/prescription/match`, which does not store or log them. Tesseract downloads its engine
and English data from a public CDN on the first scan.

### Step 1: Neon database

Use a Neon project with PostgreSQL 15 or newer (needs `pg_trgm`, which Neon provides). Before
importing into production, create a **development branch** from the production branch in the
Neon console (Branches → New branch) and import there first. Copy each branch's pooled
connection string. Keep it private: it contains the password. Never commit it or paste it
into a file in this repository.

The Vercel function runs in the same region as the database: this project's Neon database is
in AWS Singapore, so `vercel.json` sets `"regions": ["sin1"]`.

### Step 2: Import the C-DAC catalogue into Neon (from your PC)

The source CSVs must be in `backend/data/cdci/` (see `backend/data/cdci/README.md`). The
importer refuses any non-local database unless `--allow-remote-database` is given.

```powershell
cd backend
$env:DATABASE_URL = Read-Host "Paste the Neon pooled connection string"
.\.venv\Scripts\python.exe -m app.importer --dry-run
.\.venv\Scripts\python.exe -m app.importer --allow-remote-database
.\scripts\verify-db.ps1
Remove-Item Env:DATABASE_URL
cd ..
```

The import checks the files against `data/cdci/manifest.json`, validates every row, writes
everything in one transaction and rebuilds the search aliases. Re-running it with the same
files changes nothing. `verify-db.ps1` must report **13/13 checks passed** (1,200 brands,
300 groups of exactly 4 brands, no orphans, latest import matches the manifest). The backend
tests can run against the same database: `.\.venv\Scripts\python.exe -m pytest -q`.

### Step 3: Vercel project

1. Sign in at <https://vercel.com> with GitHub and click **Add New… → Project**.
2. Import the `abheeksantra/Medimatch` repository. Leave **Root Directory** as `./`.
   The framework, build command and output folder come from `vercel.json`.
3. Under **Environment Variables** add `DATABASE_URL` = the Neon **production** pooled
   connection string, for **Production** (and **Preview** if you want previews to work).
4. Click **Deploy**. Later pushes to `main` redeploy automatically.

Optional variables: `MEDIMATCH_CORS_ORIGINS` (comma-separated extra origins, only needed if
another site calls the API).

### Step 4: Check the live site

Replace `<site>` with your deployment URL:

```powershell
Invoke-RestMethod https://<site>/api/health
Invoke-RestMethod "https://<site>/api/medicines?q=metformin"
Invoke-RestMethod https://<site>/api/medicine-comparison-groups/CG001
```

`/api/health` should report `"dataset": "cdci"`, 1,200 brands and 300 comparison groups.
Then open the site and try a search, open a comparison group (4 brands), and click
**Try a sample prescription** → **Find medicines in dataset**: all 3 lines should show exact
catalogue matches.

If the API answers `503`: "temporarily unavailable" means it cannot reach Neon (check
`DATABASE_URL`, or wait a few seconds for a sleeping Neon database); "not set up yet" means
Step 2 was not run against that database; "not configured correctly" means `DATABASE_URL` is
missing. The details are in Vercel → project → **Logs**.

### Test the production setup locally

This runs the same entry point and build as Vercel, against your local C-DAC database:

```powershell
npm run build
$env:VERCEL = "1"; backend\.venv\Scripts\python.exe -m uvicorn api.index:app --port 8000 --http h11
# second terminal:
npx vite preview          # http://localhost:4173, /api is proxied to port 8000
```

### Demo dataset (optional)

`python -m app.demo_catalogue import` loads the 36-brand Phase 1 list into an **empty**
database instead (build with `npm run build:demo` and set `MEDIMATCH_DATASET=demo` on Vercel).
It refuses a database that already holds C-DAC rows, so the two are never mixed.

## Next steps (planned)

Add verified prices/pack sizes and licence data if an authoritative source becomes
available, and improve OCR (Hindi, PDF, offline language data).
