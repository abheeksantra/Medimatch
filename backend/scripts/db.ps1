<#
.SYNOPSIS
  Manage the local MediMatch PostgreSQL server (portable, no admin rights needed).

.DESCRIPTION
  Usage:  .\backend\scripts\db.ps1 init | start | stop | status | psql

  init    One-time setup: creates the data folder, a random superuser password,
          the "medimatch" login role and database, and writes the app's
          credentials to backend\.env (git-ignored). Safe to re-run: existing
          data and credentials are kept.
  start   Starts PostgreSQL (localhost only) and waits until it accepts connections.
  stop    Stops PostgreSQL cleanly. Data stays on disk.
  status  Shows whether PostgreSQL is running.
  psql    Opens a psql shell as the medimatch user.

  Locations (override with environment variables):
    MEDIMATCH_PG_HOME   PostgreSQL binaries  (default %LOCALAPPDATA%\MediMatch\pgsql)
    MEDIMATCH_PG_DATA   Data folder          (default %LOCALAPPDATA%\MediMatch\pgdata)

  The data folder is deliberately outside OneDrive: syncing a live PostgreSQL
  data directory can lock or corrupt its files.
#>
param(
  [Parameter(Position = 0)]
  [ValidateSet('init', 'start', 'stop', 'status', 'psql')]
  [string]$Command = 'status'
)

$ErrorActionPreference = 'Stop'

$Root     = Join-Path $env:LOCALAPPDATA 'MediMatch'
$PgHome   = if ($env:MEDIMATCH_PG_HOME) { $env:MEDIMATCH_PG_HOME } else { Join-Path $Root 'pgsql' }
$PgData   = if ($env:MEDIMATCH_PG_DATA) { $env:MEDIMATCH_PG_DATA } else { Join-Path $Root 'pgdata' }
$PgBin    = Join-Path $PgHome 'bin'
$LogFile  = Join-Path $Root 'postgresql.log'
$AdminPwd = Join-Path $Root 'superuser-password.txt'
$EnvFile  = Join-Path (Split-Path $PSScriptRoot -Parent) '.env'
$Port     = 5433

function Get-EnvValue([string]$Name) {
  if (-not (Test-Path $EnvFile)) { return $null }
  foreach ($line in Get-Content $EnvFile) {
    if ($line -match "^\s*$Name\s*=\s*(.*)\s*$") { return $Matches[1].Trim('"') }
  }
  return $null
}

function New-Secret {
  $bytes = New-Object byte[] 24
  [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  return ([BitConverter]::ToString($bytes) -replace '-', '').ToLower()
}

function Assert-Binaries {
  if (-not (Test-Path (Join-Path $PgBin 'pg_ctl.exe'))) {
    throw "PostgreSQL binaries not found in $PgBin. See backend\README.md (Database setup)."
  }
}

function Test-Running {
  & (Join-Path $PgBin 'pg_ctl.exe') status -D $PgData *> $null
  return ($LASTEXITCODE -eq 0)
}

function Start-Db {
  if (Test-Running) { Write-Host "PostgreSQL is already running on 127.0.0.1:$Port."; return }
  # Run through cmd with output sent to nul: otherwise the server inherits
  # this shell's output pipe and PowerShell waits forever for it to close.
  $pgCtl = Join-Path $PgBin 'pg_ctl.exe'
  cmd /c "`"$pgCtl`" start -D `"$PgData`" -l `"$LogFile`" -w -t 60 >nul 2>&1"
  if ($LASTEXITCODE -ne 0) { throw "PostgreSQL failed to start. See $LogFile" }
  & (Join-Path $PgBin 'pg_isready.exe') -h 127.0.0.1 -p $Port -t 30 | Out-Null
  if ($LASTEXITCODE -ne 0) { throw "PostgreSQL did not become ready. See $LogFile" }
  Write-Host "PostgreSQL is running on 127.0.0.1:$Port (data: $PgData)."
}

function Invoke-AdminSql([string]$Sql, [hashtable]$Vars = @{}) {
  $env:PGPASSWORD = (Get-Content $AdminPwd -Raw).Trim()
  try {
    $varArgs = @()
    foreach ($k in $Vars.Keys) { $varArgs += @('-v', "$k=$($Vars[$k])") }
    $out = $Sql | & (Join-Path $PgBin 'psql.exe') -X -q -t -A -v ON_ERROR_STOP=1 -h 127.0.0.1 -p $Port -U postgres -d postgres @varArgs
    if ($LASTEXITCODE -ne 0) { throw "psql failed" }
    return $out
  } finally {
    Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
  }
}

switch ($Command) {
  'init' {
    Assert-Binaries
    New-Item -ItemType Directory -Force $Root | Out-Null

    if (-not (Test-Path (Join-Path $PgData 'PG_VERSION'))) {
      if (-not (Test-Path $AdminPwd)) { Set-Content -Path $AdminPwd -Value (New-Secret) -NoNewline -Encoding ascii }
      & (Join-Path $PgBin 'initdb.exe') -D $PgData -U postgres --pwfile=$AdminPwd -E UTF8 --no-locale --auth=scram-sha-256 | Out-Null
      if ($LASTEXITCODE -ne 0) { throw 'initdb failed' }
      # Listen on localhost only; never exposed on the network.
      Add-Content -Path (Join-Path $PgData 'postgresql.conf') -Encoding ascii -Value @(
        '', '# MediMatch settings', "listen_addresses = '127.0.0.1'", "port = $Port"
      )
      Write-Host "Created data folder $PgData"
    } else {
      Write-Host "Data folder already exists, keeping it: $PgData"
    }

    Start-Db

    $appPwd = Get-EnvValue 'MEDIMATCH_DB_PASSWORD'
    if (-not $appPwd) { $appPwd = New-Secret }

    $roleExists = Invoke-AdminSql "SELECT 1 FROM pg_roles WHERE rolname = 'medimatch';"
    if (-not $roleExists) {
      Invoke-AdminSql "CREATE ROLE medimatch LOGIN PASSWORD :'pw';" @{ pw = $appPwd } | Out-Null
      Write-Host 'Created role medimatch'
    }
    $dbExists = Invoke-AdminSql "SELECT 1 FROM pg_database WHERE datname = 'medimatch';"
    if (-not $dbExists) {
      Invoke-AdminSql 'CREATE DATABASE medimatch OWNER medimatch ENCODING ''UTF8'';' | Out-Null
      Write-Host 'Created database medimatch'
    }

    if (-not (Get-EnvValue 'MEDIMATCH_DB_PASSWORD')) {
      Add-Content -Path $EnvFile -Encoding ascii -Value @(
        '# Local PostgreSQL connection for the MediMatch API (generated by scripts\db.ps1 init).',
        '# Do not commit this file.',
        'MEDIMATCH_DB_HOST=127.0.0.1',
        "MEDIMATCH_DB_PORT=$Port",
        'MEDIMATCH_DB_NAME=medimatch',
        'MEDIMATCH_DB_USER=medimatch',
        "MEDIMATCH_DB_PASSWORD=$appPwd"
      )
      Write-Host "Wrote database credentials to $EnvFile"
    }
    Write-Host 'Done. Next: import the catalogue with backend\scripts\import-catalogue.ps1'
  }
  'start'  { Assert-Binaries; Start-Db }
  'stop' {
    Assert-Binaries
    if (Test-Running) {
      & (Join-Path $PgBin 'pg_ctl.exe') stop -D $PgData -m fast -w | Out-Null
      Write-Host 'PostgreSQL stopped. Data is kept on disk.'
    } else { Write-Host 'PostgreSQL is not running.' }
  }
  'status' {
    Assert-Binaries
    if (Test-Running) { Write-Host "PostgreSQL is running on 127.0.0.1:$Port (data: $PgData)." }
    else { Write-Host 'PostgreSQL is not running. Start it with: .\backend\scripts\db.ps1 start' }
  }
  'psql' {
    Assert-Binaries
    $env:PGPASSWORD = Get-EnvValue 'MEDIMATCH_DB_PASSWORD'
    try { & (Join-Path $PgBin 'psql.exe') -h 127.0.0.1 -p $Port -U medimatch -d medimatch }
    finally { Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue }
  }
}
