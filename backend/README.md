# MediMatch FastAPI Backend

FastAPI + PostgreSQL backend for the MediMatch C-DAC catalogue: medicine search,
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
│   ├── database.py      # PostgreSQL engine from environment variables (pg8000 driver; Neon URLs accepted)
│   ├── importer.py      # Validating, transactional, idempotent CSV import
│   ├── manifest.py      # SHA-256 manifest: create / check the source files
│   ├── main.py          # API routes, startup, CORS, error handling
│   ├── aliases.py       # Alias tables (synonyms, brand shorthands) and query resolution
│   ├── rx_parser.py     # Finds medicine lines in OCR text and parses them
│   ├── rx_matcher.py    # Matches parsed prescription lines to catalogue formulations
│   ├── schemas.py       # Pydantic response models
│   └── verify_db.py     # Read-only database verification report
├── data/aliases/        # Curated alias CSVs (committed)
├── data/cdci/           # Source CSVs (local only, git-ignored) + README + manifest.json (committed)
├── db/schema.sql        # Tables, keys, constraints, indexes (idempotent)
├── scripts/db.ps1       # init | start | stop | status | psql
├── scripts/import-catalogue.ps1
├── scripts/verify-db.ps1
├── tests/               # Integration tests (API, manifest, verification)
├── requirements.txt / requirements-dev.txt
└── run.ps1              # Starts PostgreSQL, then the API
```

## Database setup (Windows, first time only)

PostgreSQL runs as a **portable** server, with no admin rights and no Windows service.
The data folder, log and superuser password live in `%USERPROFILE%\.medimatch\`
(override with `MEDIMATCH_PG_ROOT`). That is deliberately outside OneDrive, because syncing
a live database folder can corrupt it, and outside `%LOCALAPPDATA%`: packaged (MSIX) apps such
as the Claude desktop app get a private copy of `%LOCALAPPDATA%`, so a folder created there
from such an app is invisible to your normal terminal. An existing
`%LOCALAPPDATA%\MediMatch\` setup is still used if no `.medimatch` folder exists.
It listens on `127.0.0.1:5433` only.

1. Get PostgreSQL binaries. `db.ps1` uses the first usable install it finds:
   `MEDIMATCH_PG_HOME`, `%USERPROFILE%\.medimatch\pgsql`, `%LOCALAPPDATA%\MediMatch\pgsql`,
   `PATH`, installs registered in the Windows registry, `%ProgramFiles%\PostgreSQL\<version>`.
   Any PostgreSQL 14+ works for a new data folder; an existing one needs the major version it
   was created with (`.\scripts\db.ps1 status` shows what is used). If you have none, download
   the PostgreSQL 18 Windows x64 binaries zip from
   https://www.enterprisedb.com/download-postgresql-binaries and extract it so that
   `%USERPROFILE%\.medimatch\pgsql\bin\pg_ctl.exe` exists.

   If `db.ps1` reports a MediMatch folder "inside an app's private storage", it prints a
   `robocopy` command that copies it to `%USERPROFILE%\.medimatch` (the original is kept).
2. Create the Python environment:

   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
   ```

3. Create the database. This generates random passwords and writes the app's credentials
   to `backend\.env`, which is git-ignored. The superuser password is kept in
   `%USERPROFILE%\.medimatch\superuser-password.txt`.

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

Before importing, the files are checked against the committed SHA-256 manifest
(`data/cdci/manifest.json`), along with the expected entity counts. Any mismatch stops the
import. Use `--skip-manifest` only for a deliberately new dataset version, then regenerate
the manifest with `.\.venv\Scripts\python.exe -m app.manifest create`.

The C-DAC importer only writes to a database on this computer (`localhost`/`127.0.0.1`).
The files' redistribution licence is unconfirmed, so a remote database (such as Neon) is
refused unless `--allow-remote-database` is passed, which is how the public Neon database
is loaded (see "Deployment" in the main README).

## Verifying the database

```powershell
.\scripts\verify-db.ps1          # 13 read-only checks; exit code 0 = all passed
.\scripts\verify-db.ps1 --json
.\.venv\Scripts\python.exe -m app.manifest check   # local files vs manifest
```

The verifier checks:
- the tables, constraints and group-size triggers exist;
- identifiers are stored as TEXT;
- row counts match the manifest;
- every group has exactly 4 brands, all with the group's generic, in positions 1-4 and from distinct suppliers;
- every brand belongs to a group, and there are no orphaned references;
- licence status is still the source value;
- the latest import used the files in the manifest.

Exit code 1 means a check failed; exit code 2 means the database is unreachable.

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
| `comparison_groups` | `group_id` TEXT | one per generic (`UNIQUE`), browsing category (`demo_category`), selection metadata |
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
