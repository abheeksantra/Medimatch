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
  status  Shows which binaries and data folder are used and whether PostgreSQL is running.
  psql    Opens a psql shell as the medimatch user.

  Locations (override with environment variables):
    MEDIMATCH_PG_ROOT   Folder for data, log and superuser password
                        (default %USERPROFILE%\.medimatch; an existing
                        %LOCALAPPDATA%\MediMatch setup is still used if found)
    MEDIMATCH_PG_HOME   PostgreSQL install folder (the one containing bin\)
    MEDIMATCH_PG_DATA   Data folder          (default <root>\pgdata)

  PostgreSQL binaries are looked for, in order: MEDIMATCH_PG_HOME, <root>\pgsql,
  %LOCALAPPDATA%\MediMatch\pgsql, PATH, installs registered in the Windows
  registry, and %ProgramFiles%\PostgreSQL\<version>. Any installed PostgreSQL
  14+ works; an existing data folder needs the same major version it was made with.

  The data folder is deliberately outside OneDrive (syncing a live PostgreSQL
  data directory can lock or corrupt its files) and outside %LOCALAPPDATA%
  by default: packaged (Microsoft Store / MSIX) apps such as the Claude desktop
  app get a private copy of %LOCALAPPDATA%, so a folder created there from such
  an app is invisible to your normal terminal.
#>
param(
  [Parameter(Position = 0)]
  [ValidateSet('init', 'start', 'stop', 'status', 'psql')]
  [string]$Command = 'status'
)

$ErrorActionPreference = 'Stop'

$Port           = 5433
$MinMajor       = 14
$RecommendMajor = 18
$LegacyRoot     = Join-Path $env:LOCALAPPDATA 'MediMatch'
$DefaultRoot    = Join-Path $env:USERPROFILE '.medimatch'
$EnvFile        = Join-Path (Split-Path $PSScriptRoot -Parent) '.env'
$BinNames       = 'pg_ctl.exe', 'initdb.exe', 'psql.exe', 'postgres.exe', 'pg_isready.exe'

function Test-HasSetup([string]$Dir) {
  (Test-Path (Join-Path $Dir 'pgdata\PG_VERSION')) -or (Test-Path (Join-Path $Dir 'pgsql\bin\pg_ctl.exe'))
}

# Root: explicit override > new default if set up > older %LOCALAPPDATA% setup > new default.
$Root = if ($env:MEDIMATCH_PG_ROOT) { $env:MEDIMATCH_PG_ROOT }
        elseif (Test-HasSetup $DefaultRoot) { $DefaultRoot }
        elseif (Test-HasSetup $LegacyRoot) { $LegacyRoot }
        else { $DefaultRoot }
$PgData   = if ($env:MEDIMATCH_PG_DATA) { $env:MEDIMATCH_PG_DATA } else { Join-Path $Root 'pgdata' }
$LogFile  = Join-Path $Root 'postgresql.log'
$AdminPwd = Join-Path $Root 'superuser-password.txt'
$script:PgBin = $null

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

function Get-DataMajor {
  $f = Join-Path $PgData 'PG_VERSION'
  if (Test-Path $f) { return [int](Get-Content $f -TotalCount 1).Trim() }
  return $null
}

function Get-BinMajor([string]$Bin) {
  $text = & (Join-Path $Bin 'pg_ctl.exe') --version 2>$null
  if ($text -match '\(PostgreSQL\)\s+(\d+)') { return [int]$Matches[1] }
  return $null
}

function Get-BinCandidates {
  $c = New-Object System.Collections.Generic.List[string]
  if ($env:MEDIMATCH_PG_HOME) { $c.Add((Join-Path $env:MEDIMATCH_PG_HOME 'bin')) }
  $c.Add((Join-Path $Root 'pgsql\bin'))
  $c.Add((Join-Path $DefaultRoot 'pgsql\bin'))
  $c.Add((Join-Path $LegacyRoot 'pgsql\bin'))
  $onPath = Get-Command pg_ctl.exe -ErrorAction SilentlyContinue
  if ($onPath) { $c.Add((Split-Path $onPath.Source -Parent)) }
  foreach ($key in 'HKLM:\SOFTWARE\PostgreSQL\Installations', 'HKLM:\SOFTWARE\WOW6432Node\PostgreSQL\Installations') {
    Get-ChildItem $key -ErrorAction SilentlyContinue | ForEach-Object {
      $base = (Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue).'Base Directory'
      if ($base) { $c.Add((Join-Path $base 'bin')) }
    }
  }
  foreach ($pf in @($env:ProgramFiles, ${env:ProgramFiles(x86)}) | Where-Object { $_ }) {
    Get-ChildItem (Join-Path $pf 'PostgreSQL') -Directory -ErrorAction SilentlyContinue |
      Sort-Object { [double]($_.Name -replace '[^\d.]', '') } -Descending |
      ForEach-Object { $c.Add((Join-Path $_.FullName 'bin')) }
  }
  return $c | Select-Object -Unique
}

# A copy made from inside a packaged app (e.g. the Claude desktop app) ends up here
# and is invisible to a normal terminal.
function Find-StrandedCopies {
  Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Packages') -Directory -ErrorAction SilentlyContinue |
    ForEach-Object { Join-Path $_.FullName 'LocalCache\Local\MediMatch' } |
    Where-Object { (Test-Path $_) -and ($_ -ne $LegacyRoot) }
}

function Resolve-PgBin {
  if ($script:PgBin) { return $script:PgBin }
  $need = Get-DataMajor
  $rejected = @()
  foreach ($bin in Get-BinCandidates) {
    $missing = $BinNames | Where-Object { -not (Test-Path (Join-Path $bin $_)) }
    if ($missing) { if (Test-Path $bin) { $rejected += "$bin (missing $($missing -join ', '))" }; continue }
    $major = Get-BinMajor $bin
    if (-not $major) { $rejected += "$bin (could not run pg_ctl --version)"; continue }
    if ($need -and $major -ne $need) { $rejected += "$bin (PostgreSQL $major, data folder needs $need)"; continue }
    if (-not $need -and $major -lt $MinMajor) { $rejected += "$bin (PostgreSQL $major, need $MinMajor+)"; continue }
    $script:PgBin = $bin
    return $bin
  }

  $want = if ($need) { "PostgreSQL $need (your data folder $PgData was created with it)" }
          else { "PostgreSQL $MinMajor or newer ($RecommendMajor recommended)" }
  $msg = @("PostgreSQL binaries not found. Needed: $want.", '', 'Looked in:')
  $msg += (Get-BinCandidates | ForEach-Object { "  $_" })
  if ($rejected) { $msg += @('', 'Found but not usable:'); $msg += ($rejected | ForEach-Object { "  $_" }) }
  $stranded = @(Find-StrandedCopies)
  if ($stranded) {
    $msg += @('',
      'A MediMatch PostgreSQL folder exists inside an app''s private storage, where this',
      'terminal cannot use it (it was probably set up from inside the Claude desktop app):')
    $msg += ($stranded | ForEach-Object { "  $_" })
    $msg += @('Copy it (the original is left untouched) and re-run this command:',
      "  robocopy `"$($stranded[0])`" `"$DefaultRoot`" /E /XF postmaster.pid")
  }
  $msg += @('',
    'To install (no admin rights needed):',
    "  1. Download the PostgreSQL $(if ($need) { $need } else { $RecommendMajor }) Windows x64 binaries zip from",
    '     https://www.enterprisedb.com/download-postgresql-binaries',
    "  2. Extract it so that $(Join-Path $Root 'pgsql\bin\pg_ctl.exe') exists.",
    'Or point MEDIMATCH_PG_HOME at an existing install (the folder containing bin\).',
    'See backend\README.md (Database setup).')
  throw ($msg -join [Environment]::NewLine)
}

function Invoke-Pg([string]$Exe) { Join-Path (Resolve-PgBin) $Exe }

function Assert-DataDir {
  if (-not (Test-Path (Join-Path $PgData 'PG_VERSION'))) {
    throw "No PostgreSQL data folder at $PgData. Create it with: .\backend\scripts\db.ps1 init"
  }
}

function Assert-NotInOneDrive([string]$Path) {
  foreach ($od in @($env:OneDrive, $env:OneDriveConsumer, $env:OneDriveCommercial) | Where-Object { $_ }) {
    if ($Path.StartsWith($od, [StringComparison]::OrdinalIgnoreCase)) {
      throw "Refusing to use ${Path}: it is inside OneDrive ($od), which can corrupt a live database. Set MEDIMATCH_PG_ROOT or MEDIMATCH_PG_DATA to a folder outside OneDrive."
    }
  }
}

function New-WritableDir([string]$Path) {
  try {
    New-Item -ItemType Directory -Force $Path | Out-Null
    $probe = Join-Path $Path ".write-test-$PID"
    Set-Content -Path $probe -Value '' -ErrorAction Stop
    Remove-Item $probe -Force
  } catch {
    throw "Cannot create or write to $Path ($($_.Exception.Message)). Choose another folder with MEDIMATCH_PG_ROOT."
  }
}

function Test-Running {
  if (-not (Test-Path (Join-Path $PgData 'PG_VERSION'))) { return $false }
  & (Invoke-Pg 'pg_ctl.exe') status -D $PgData *> $null
  return ($LASTEXITCODE -eq 0)
}

function Test-PortInUse {
  $client = New-Object System.Net.Sockets.TcpClient
  try {
    $async = $client.BeginConnect('127.0.0.1', $Port, $null, $null)
    return ($async.AsyncWaitHandle.WaitOne(500) -and $client.Connected)
  } catch { return $false } finally { $client.Close() }
}

function Start-Db {
  Assert-DataDir
  if (Test-Running) { Write-Host "PostgreSQL is already running on 127.0.0.1:$Port (data: $PgData)."; return }
  if (Test-PortInUse) {
    throw "Port $Port on 127.0.0.1 is already used by another program (not this data folder's server). Stop it, or check with: Get-NetTCPConnection -LocalPort $Port"
  }
  # Run through cmd with output sent to nul: otherwise the server inherits
  # this shell's output pipe and PowerShell waits forever for it to close.
  $pgCtl = Invoke-Pg 'pg_ctl.exe'
  cmd /c "`"$pgCtl`" start -D `"$PgData`" -l `"$LogFile`" -w -t 60 >nul 2>&1"
  if ($LASTEXITCODE -ne 0) { throw "PostgreSQL failed to start. See $LogFile" }
  & (Invoke-Pg 'pg_isready.exe') -h 127.0.0.1 -p $Port -t 30 | Out-Null
  if ($LASTEXITCODE -ne 0) { throw "PostgreSQL did not become ready. See $LogFile" }
  Write-Host "PostgreSQL is running on 127.0.0.1:$Port (data: $PgData)."
}

function Invoke-AdminSql([string]$Sql, [hashtable]$Vars = @{}) {
  if (-not (Test-Path $AdminPwd)) {
    throw "Superuser password file not found: $AdminPwd. It is created with the data folder; if you moved the data folder, copy this file next to it."
  }
  $env:PGPASSWORD = (Get-Content $AdminPwd -Raw).Trim()
  try {
    $varArgs = @()
    foreach ($k in $Vars.Keys) { $varArgs += @('-v', "$k=$($Vars[$k])") }
    $out = $Sql | & (Invoke-Pg 'psql.exe') -X -q -t -A -v ON_ERROR_STOP=1 -h 127.0.0.1 -p $Port -U postgres -d postgres @varArgs
    if ($LASTEXITCODE -ne 0) { throw "psql failed" }
    return $out
  } finally {
    Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
  }
}

try {
switch ($Command) {
  'init' {
    Assert-NotInOneDrive $PgData
    $bin = Resolve-PgBin
    Write-Host "Using PostgreSQL $(Get-BinMajor $bin) from $bin"
    New-WritableDir $Root

    if (-not (Test-Path (Join-Path $PgData 'PG_VERSION'))) {
      if ((Test-Path $PgData) -and (Get-ChildItem -Force $PgData | Select-Object -First 1)) {
        throw "$PgData exists and is not empty but is not a PostgreSQL data folder. Not touching it; move it away or set MEDIMATCH_PG_DATA."
      }
      if (-not (Test-Path $AdminPwd)) { Set-Content -Path $AdminPwd -Value (New-Secret) -NoNewline -Encoding ascii }
      & (Invoke-Pg 'initdb.exe') -D $PgData -U postgres --pwfile=$AdminPwd -E UTF8 --no-locale --auth=scram-sha-256 | Out-Null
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

    $envPwd = Get-EnvValue 'MEDIMATCH_DB_PASSWORD'
    $appPwd = if ($envPwd) { $envPwd } else { New-Secret }

    $roleExists = Invoke-AdminSql "SELECT 1 FROM pg_roles WHERE rolname = 'medimatch';"
    if (-not $roleExists) {
      Invoke-AdminSql "CREATE ROLE medimatch LOGIN PASSWORD :'pw';" @{ pw = $appPwd } | Out-Null
      Write-Host 'Created role medimatch'
    } elseif (-not $envPwd) {
      # The role exists but backend\.env has no password for it: set a new one so they match.
      Invoke-AdminSql "ALTER ROLE medimatch PASSWORD :'pw';" @{ pw = $appPwd } | Out-Null
      Write-Host 'Role medimatch exists; set a new password for it (saved to backend\.env)'
    }
    $dbExists = Invoke-AdminSql "SELECT 1 FROM pg_database WHERE datname = 'medimatch';"
    if (-not $dbExists) {
      Invoke-AdminSql 'CREATE DATABASE medimatch OWNER medimatch ENCODING ''UTF8'';' | Out-Null
      Write-Host 'Created database medimatch'
    } else {
      Write-Host 'Database medimatch exists, keeping its contents'
    }

    if (-not $envPwd) {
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
    Write-Host 'Done. If the catalogue is not imported yet: backend\scripts\import-catalogue.ps1'
  }
  'start'  { Start-Db }
  'stop' {
    Assert-DataDir
    if (Test-Running) {
      & (Invoke-Pg 'pg_ctl.exe') stop -D $PgData -m fast -w | Out-Null
      Write-Host 'PostgreSQL stopped. Data is kept on disk.'
    } else { Write-Host 'PostgreSQL is not running.' }
  }
  'status' {
    $bin = Resolve-PgBin
    Write-Host "Binaries: $bin (PostgreSQL $(Get-BinMajor $bin))"
    Write-Host "Data:     $PgData"
    if (-not (Test-Path (Join-Path $PgData 'PG_VERSION'))) { Write-Host 'No data folder yet. Create it with: .\backend\scripts\db.ps1 init' }
    elseif (Test-Running) { Write-Host "PostgreSQL is running on 127.0.0.1:$Port." }
    else { Write-Host 'PostgreSQL is not running. Start it with: .\backend\scripts\db.ps1 start' }
  }
  'psql' {
    $env:PGPASSWORD = Get-EnvValue 'MEDIMATCH_DB_PASSWORD'
    try { & (Invoke-Pg 'psql.exe') -h 127.0.0.1 -p $Port -U medimatch -d medimatch }
    finally { Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue }
  }
}
} catch {
  Write-Host $_.Exception.Message -ForegroundColor Red
  exit 1
}
