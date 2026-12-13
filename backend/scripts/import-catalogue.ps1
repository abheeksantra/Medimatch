# Imports (or re-imports) the C-DAC CDCI catalogue sample into PostgreSQL.
# Idempotent and transactional. Extra arguments are passed through, e.g.
#   .\backend\scripts\import-catalogue.ps1 --dry-run
$backend = Split-Path $PSScriptRoot -Parent
Push-Location $backend
try {
  & .\.venv\Scripts\python.exe -m app.importer @args
  exit $LASTEXITCODE
} finally {
  Pop-Location
}
