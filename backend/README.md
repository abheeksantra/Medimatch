# MediMatch FastAPI Backend

FastAPI + SQLAlchemy + SQLite backend for medicine search, alternatives and prescription
text lookup.

> **Demo data notice:** On startup the API loads `data/demo_medicines.csv` into SQLite as
> `source = "DEMO"`, `is_sample = true` records. They are not verified against the ABDM Drug
> Registry and include no prices or regulatory information. DEMO rows are refreshed from
> the CSV on every start; rows from any other source are left untouched.

## Folder structure

```text
backend/
├── app/
│   ├── composition.py # Parses "A 500 mg + B 125 mg" and builds matching keys
│   ├── database.py    # SQLite engine & session (medimatch.db)
│   ├── main.py        # API routes, startup, CORS
│   ├── matching.py    # Alternative rules + OCR text similarity lookup
│   ├── models.py      # Medicine table
│   ├── schemas.py     # Pydantic response models
│   └── seed.py        # CSV loader (reusable for the ABDM import in Phase 2)
├── data/demo_medicines.csv
├── requirements.txt
└── run.ps1            # Start script
```

## Setup (Windows PowerShell, first time only)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Start

```powershell
.\run.ps1
```

API: http://127.0.0.1:8000 · Swagger docs: http://127.0.0.1:8000/docs

### Note for this PC (Windows Smart App Control)

Smart App Control blocked SQLAlchemy's compiled speed-up files (`*.pyd`). They were
renamed to `*.pyd.disabled` inside `.venv\Lib\site-packages\sqlalchemy\`, so SQLAlchemy
uses its bundled pure-Python versions instead. `run.ps1` also starts uvicorn with
`--http h11` (pure-Python HTTP parser), because the default parser crashed. If you
recreate the virtual environment and see `DLL load failed ... Application Control
policy`, repeat the rename.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Status and record counts |
| GET | `/api/medicines` | List records |
| GET | `/api/medicines/search?q=&limit=` | Every word must appear in brand, composition or manufacturer |
| GET | `/api/medicines/{id}` | One record |
| GET | `/api/medicines/{id}/alternatives` | Same-ingredient brands, grouped by strength/form/release match |
| POST | `/api/prescription/match` | `{"text": "..."}` OCR text, returns per-line name suggestions with text similarity |
