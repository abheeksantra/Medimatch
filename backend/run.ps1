# Starts the MediMatch API on http://127.0.0.1:8000
# --http h11 uses uvicorn's pure-Python HTTP parser. On this PC, Windows Smart App
# Control blocks some compiled Python extensions, and the default parser crashed.
Set-Location $PSScriptRoot
& .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --http h11 --ws none
