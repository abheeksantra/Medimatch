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

The **public deployment** uses only the small demo list (see "Deployment" below). Locally,
the catalogue is stored permanently in **PostgreSQL**, which is the source of truth. It is
imported from C-DAC CDCI flat-file extracts (1,200 brands, 300 generics, 977 products,
80 suppliers, 300 comparison groups). The source CSVs are **not in git** because their
redistribution terms are unclear. See `backend/data/cdci/README.md` for how to provide them. Licence status is `UNKNOWN` in the
source. There are no prices, MRP, pack sizes or availability. Category labels are
heuristic. The selection report (`README_SELECTION_REPORT.md`) is supplied with the data files.

The 36-record demo CSV (`backend/data/demo_medicines.csv`) is not loaded locally; it is the dataset of the public deployment.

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

> **Public data: demo list only.** The C-DAC CDCI catalogue is **not** deployed, because its
> redistribution licence is unconfirmed. The public site uses the 36-brand demo list in
> `backend/data/demo_medicines.csv`, which the project team compiled by hand for Phase 1.
> Safeguards: `.vercelignore` never uploads `backend/data/cdci/*.csv`, the C-DAC importer
> refuses to write to any non-local database, and the demo importer refuses a database that
> already holds C-DAC rows. Do not change these until the licence is confirmed in writing.

### How it is wired

| File | Purpose |
|---|---|
| `vercel.json` | Vite build (`npm run build:demo` → `dist/`), the Python function, and the rewrite `/api/(.*)` → `/api/index` |
| `api/index.py` | Vercel Python entry point. Imports the FastAPI app from `backend/app/main.py` unchanged |
| `requirements.txt` (root) | Python packages for the function. Keep in step with `backend/requirements.txt` |
| `.vercelignore` | Keeps `.env` files, C-DAC CSVs, virtualenvs and local database files out of uploads |
| `.env.demo` | Not secret. Build mode `demo`: the site's wording describes the demo list, not C-DAC |
| `backend/app/demo_catalogue.py` | Creates the tables and imports the demo list into any PostgreSQL database |

On Vercel the API reads one environment variable, **`DATABASE_URL`**. A Neon URL such as
`postgresql://user:pass@ep-xxx-pooler.region.aws.neon.tech/neondb?sslmode=require` works as
is: the backend switches it to the pg8000 driver and uses certificate-verified TLS. On Vercel
the backend does not create tables at start-up (that would slow every cold start); you do it
once with the import step below.

What the deployed site does with prescriptions: images are read by Tesseract.js **in the
visitor's browser** and never uploaded. Only the (editable) text lines are sent to
`/api/prescription/match`, which does not store or log them. Tesseract downloads its engine
and English data from a public CDN on the first scan.

### Step 1: Create the Neon database (manual)

1. Sign in at <https://neon.tech> (or add **Neon** from the Vercel Marketplace: Vercel →
   your project → **Storage** → **Create Database** → Neon. That also sets `DATABASE_URL`
   on the project for you).
2. Create a project, PostgreSQL 15 or newer (the default is fine). Pick the region closest
   to your Vercel function region (Vercel's default is Washington, D.C., `iad1` → Neon
   `US East (N. Virginia)`).
3. Copy the **pooled** connection string (host contains `-pooler`). Keep it private: it
   contains the password. Never commit it or paste it into a file in this repository.

### Step 2: Load the demo data into Neon (manual, from your PC, once)

In PowerShell, from the project folder (the backend virtual environment must exist; see
`backend/README.md`):

```powershell
cd backend
$env:DATABASE_URL = Read-Host "Paste the Neon connection string"
.\.venv\Scripts\python.exe -m app.demo_catalogue import --dry-run
.\.venv\Scripts\python.exe -m app.demo_catalogue import
.\.venv\Scripts\python.exe -m app.demo_catalogue status
Remove-Item Env:DATABASE_URL
cd ..
```

The import creates every table (the schema needs the `pg_trgm` extension, which Neon
provides), loads 36 brands in 17 comparison groups in one transaction, and builds the
search aliases. Running it again changes nothing. `status` should show 36 brands, all from
the "MediMatch demo list" source, and `groups_with_wrong_brand_count: 0`.

### Step 3: Create the Vercel project (manual)

1. Sign in at <https://vercel.com> with GitHub and click **Add New… → Project**.
2. Import the `abheeksantra/Medimatch` repository. Leave **Root Directory** as `./`.
   The framework, build command and output folder come from `vercel.json` (Vite,
   `npm run build:demo`, `dist`).
3. Under **Environment Variables** add `DATABASE_URL` = the Neon pooled connection string,
   for **Production** and **Preview** (skip if the Neon Marketplace integration already
   added it).
4. Click **Deploy**. Later pushes to `main` redeploy automatically.

Optional variables: `MEDIMATCH_CORS_ORIGINS` (comma-separated extra origins, only needed if
another site calls the API).

### Step 4: Check the live site

Replace `<site>` with your deployment URL, e.g. `https://medimatch.vercel.app`:

```powershell
Invoke-RestMethod https://<site>/api/health
Invoke-RestMethod "https://<site>/api/medicines?q=dolo"
Invoke-RestMethod https://<site>/api/medicine-comparison-groups/DEMO-CG10
```

`/api/health` should report `"dataset": "demo"` and 36 brands. Then open the site and try:

- **Search**: type `Amlodipine`, open a result, and check its comparison group lists 4 brands.
- **Prescription OCR**: click **Try a sample prescription**, wait for the text, then
  **Find medicines in dataset**. All 3 lines (Dolo 650, Telma 40, Glycomet 500) should show
  an exact catalogue match.

If the API answers `503`: "temporarily unavailable" means it cannot reach Neon (check
`DATABASE_URL`, or wait a few seconds for a sleeping Neon database); "not set up yet" means
Step 2 was not run against that database; "not configured correctly" means `DATABASE_URL` is
missing. The details are in Vercel → project → **Logs**.

### Test the production setup locally

This runs the same entry point and build as Vercel, against a local database:

```powershell
npm run build:demo
$env:VERCEL = "1"; backend\.venv\Scripts\python.exe -m uvicorn api.index:app --port 8000 --http h11
# second terminal:
npx vite preview          # http://localhost:4173, /api is proxied to port 8000
```

Point it at an empty local database loaded with `python -m app.demo_catalogue import`
(never the C-DAC one: the demo importer refuses to mix them).

## Next steps (planned)

Add verified prices/pack sizes and licence data if an authoritative source becomes
available, and improve OCR (Hindi, PDF, offline language data).
