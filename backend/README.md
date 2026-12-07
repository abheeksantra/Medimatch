# MediMatch FastAPI Backend

FastAPI + PostgreSQL backend for the MediMatch C-DAC demo catalogue: medicine search,
comparison groups and prescription text lookup.

> **Data notice:** The catalogue is a 1,200-brand sample of the C-DAC CDCI flat files.
> The source CSVs are git-ignored (redistribution terms unclear): see `data/cdci/README.md`. Licence status is `UNKNOWN`
> in the source, so nothing is presented as regulator-approved. There are no prices, MRP,
> pack sizes or availability. Brands in a comparison group share a C-DAC Generic
> Identifier, which is a data-linkage rule, not a claim of clinical interchangeability.
> Category labels are heuristic. Clinical text is source metadata, not medical advice.

## Folder structure

```text
backend/
├── app/
│   ├── catalogue.py     # Parameterised read queries (search, detail, groups)
│   ├── catalogue_db.py  # Applies db/schema.sql, waits for DB readiness
│   ├── database.py      # PostgreSQL engine from environment variables (pg8000 driver)
│   ├── importer.py      # Validating, transactional, idempotent CSV import
│   ├── main.py          # API routes, startup, CORS, error handling
│   ├── matching.py      # OCR text similarity lookup against the catalogue
│   └── schemas.py       # Pydantic response models
├── data/cdci/           # Source CSVs (local only, git-ignored) + README on providing them
├── data/demo_medicines.csv  # Old Phase 1 demo data (no longer loaded)
├── db/schema.sql        # Tables, keys, constraints, indexes (idempotent)
├── scripts/db.ps1       # init | start | stop | status | psql
├── scripts/import-catalogue.ps1
├── tests/test_api.py    # Integration tests against the local database
├── requirements.txt / requirements-dev.txt
└── run.ps1              # Starts PostgreSQL, then the API
```

## Database setup (Windows, first time only)

PostgreSQL runs as a **portable** server, with no admin rights and no Windows service.
The binaries and data folder live in `%LOCALAPPDATA%\MediMatch\`, deliberately outside
OneDrive, because syncing a live database folder can corrupt it. It listens on
`127.0.0.1:5433` only.

1. Download the PostgreSQL Windows binaries zip from EnterpriseDB
   (`postgresql-18.x-windows-x64-binaries.zip`). Extract it so that
   `%LOCALAPPDATA%\MediMatch\pgsql\bin\pg_ctl.exe` exists.
2. Create the Python environment:

   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
   ```

3. Create the database. This generates random passwords and writes the app's credentials
   to `backend\.env`, which is git-ignored. The superuser password is kept in
   `%LOCALAPPDATA%\MediMatch\superuser-password.txt`.

   ```powershell
   .\scripts\db.ps1 init
   ```

4. Put the source CSVs in `data\cdci\` (see `data/cdci/README.md`), then import:

   ```powershell
   .\scripts\import-catalogue.ps1            # or add --dry-run to only validate
   ```

The import validates every row and group first (headers, required fields, duplicate IDs,
consistent attributes per ID, group references, exactly 4 brands per group, one generic
per group). If anything fails, nothing is written. The whole import is one transaction,
and re-running it with the same files changes nothing. Each run is logged in
`dataset_imports`.

## Start

```powershell
.\run.ps1          # starts PostgreSQL if needed, then the API
.\scripts\db.ps1 stop   # stop the database (data stays on disk)
```

API: http://127.0.0.1:8000 · Swagger docs: http://127.0.0.1:8000/docs

### Note for this PC (Windows Smart App Control)

Smart App Control blocks compiled Python extension files (`*.pyd`) in the virtual
environment. The project therefore uses **pg8000**, a pure-Python PostgreSQL driver.
SQLAlchemy's compiled speed-ups were renamed to `*.pyd.disabled`. `run.ps1` starts uvicorn
with `--http h11`. If you recreate the virtual environment and see
`DLL load failed ... Application Control policy`, repeat the rename.

## Schema

| Table | Key | Notes |
|---|---|---|
| `suppliers` | `supplier_id` TEXT | name, country |
| `products` | `product_id` TEXT | product name. A product can span several generics/strengths, so it has no generic or supplier link |
| `generics` | `generic_id` TEXT | formulation, substance/route/dose-form IDs, source clinical text |
| `brands` | `brand_id` TEXT | FKs to product, supplier, generic; licence fields; source date |
| `comparison_groups` | `group_id` TEXT | one per generic (`UNIQUE`), demo category, selection metadata |
| `comparison_group_brands` | (`group_id`, `brand_id`) | position 1-4; composite FKs guarantee the brand's generic equals the group's; a deferred trigger enforces the group size at commit |
| `dataset_imports` | serial | audit log: file hashes and per-table insert/update/unchanged counts |

All C-DAC identifiers are stored as `TEXT`. Search columns have `pg_trgm` GIN indexes.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Status and table counts |
| GET | `/api/medicines` | Search + pagination: `q`, `brand`, `generic`, `product`, `manufacturer`, `category`, `page` (≥1), `page_size` (1-100) |
| GET | `/api/medicines/{id}` | Brand record (C-DAC Brand ID), generic formulation, comparison group, associated brands |
| GET | `/api/medicine-comparison-groups` | Groups, filterable by `q`, `category`, paginated |
| GET | `/api/medicine-comparison-groups/{id}` | Group (e.g. `CG001`): generic formulation + its 4 brands |
| GET | `/api/medicine-categories` | Heuristic category labels with counts |
| GET | `/api/medicines/search?q=&limit=` | Compatibility alias for autocomplete |
| GET | `/api/medicines/{id}/alternatives` | Compatibility: other brands in the group |
| POST | `/api/prescription/match` | `{"text": "..."}` OCR text → per-line catalogue name suggestions |

All SQL is parameterised. An unknown ID returns 404, invalid paging returns 422, and a
database outage returns 503.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

These are integration tests against the local database. They are read-only and need the
catalogue imported.
