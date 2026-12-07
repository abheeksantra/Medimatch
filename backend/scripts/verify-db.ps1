# Read-only verification of the catalogue in PostgreSQL against data\cdci\manifest.json.
# Exit code: 0 all checks passed, 1 a check failed, 2 database unreachable.
#   .\backend\scripts\verify-db.ps1          # report
#   .\backend\scripts\verify-db.ps1 --json   # JSON output
$backend = Split-Path $PSScriptRoot -Parent
Push-Location $backend
try {
  & .\.venv\Scripts\python.exe -m app.verify_db @args
  exit $LASTEXITCODE
} finally {
  Pop-Location
}
