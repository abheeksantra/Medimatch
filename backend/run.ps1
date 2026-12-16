# Starts the MediMatch API on http://127.0.0.1:8000
# PostgreSQL is started first (no-op if already running); the API then waits
# for the database to accept connections before serving requests.
# --http h11 uses uvicorn's pure-Python HTTP parser. On this PC, Windows Smart App
# Control blocks some compiled Python extensions, and the default parser crashed.
Set-Location $PSScriptRoot
& .\scripts\db.ps1 start
if (-not $? -or $LASTEXITCODE -ne 0) { exit 1 }
& .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --http h11 --ws none
