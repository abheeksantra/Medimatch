# MediMatch FastAPI Backend

Python backend built with **FastAPI**, **SQLAlchemy**, and **SQLite** for listing, searching, and inspecting medicine records.

> **Sample Data Notice:** The 10 seeded database rows are **illustrative sample records** (`is_sample = True`). They are not clinically verified, bioequivalence-tested, regulatory-approved, or priced.

## Folder Structure

```text
backend/
├── app/
│   ├── __init__.py
│   ├── database.py   # SQLite engine & SQLAlchemy session setup (medimatch.db)
│   ├── main.py       # FastAPI routes, startup table creation/seeding, CORS
│   ├── models.py     # Medicine SQLAlchemy ORM model
│   ├── schemas.py    # Pydantic response models
│   └── seed.py       # 10 illustrative sample medicine records
├── requirements.txt
└── README.md
```

## Windows Setup Instructions (PowerShell)

1. Open **PowerShell** and navigate to the `backend` folder:

   ```powershell
   cd c:\Users\abhee\OneDrive\Desktop\medimatch\backend
   ```

2. Create a Python virtual environment:

   ```powershell
   python -m venv .venv
   ```

3. Activate the virtual environment:

   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```

   *(If PowerShell blocks script execution, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and retry activation, or run `.\.venv\Scripts\activate.bat` in Command Prompt.)*

4. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

5. Start the FastAPI development server:

   ```powershell
   uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```

## Available Endpoints

- `GET /` — API health check
- `GET /api/medicines` — List all medicines (seeded with 10 illustrative sample records on first startup)
- `GET /api/medicines/search?q=` — Case-insensitive search by `brand_name` or `active_ingredients`
- `GET /api/medicines/{id}` — Retrieve details for a single medicine by `id`
- `GET /docs` — Interactive Swagger UI documentation

## CORS Configuration

Configured to allow requests from the Vite React dev server at:
- `http://localhost:5173`
- `http://127.0.0.1:5173`
