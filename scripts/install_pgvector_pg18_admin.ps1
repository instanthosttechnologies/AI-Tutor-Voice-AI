# Administrator Helper: Install & Verify pgvector for PostgreSQL 18 on Windows (Step 22)
# Run in an elevated (Run as Administrator) PowerShell terminal.
# Reference official source: https://github.com/pgvector/pgvector
param(
    [string]$PgRoot = "C:\Program Files\PostgreSQL\18",
    [string]$PgVectorZipPath = ""
)
$ErrorActionPreference = "Stop"

Write-Host "1. Verifying PostgreSQL 18 path: $PgRoot" -ForegroundColor Cyan
if (-not (Test-Path "$PgRoot\bin\psql.exe")) {
    throw "PostgreSQL 18 not found at $PgRoot"
}

if ($PgVectorZipPath -and (Test-Path $PgVectorZipPath)) {
    Write-Host "2. Extracting pgvector binaries from $PgVectorZipPath ..." -ForegroundColor Cyan
    $tmp = Join-Path $env:TEMP "pgvector_install_tmp"
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    Expand-Archive -Path $PgVectorZipPath -DestinationPath $tmp -Force
    Copy-Item "$tmp\lib\vector.dll" "$PgRoot\lib\" -Force
    Copy-Item "$tmp\share\extension\vector*" "$PgRoot\share\extension\" -Force
    Remove-Item $tmp -Recurse -Force
} else {
    Write-Host "2. No -PgVectorZipPath provided. Check installed files:" -ForegroundColor Yellow
}

Write-Host "3. Checking installed pgvector files..." -ForegroundColor Cyan
Get-ChildItem "$PgRoot\lib" -Filter "*vector*" -ErrorAction SilentlyContinue
Get-ChildItem "$PgRoot\share\extension" -Filter "*vector*" -ErrorAction SilentlyContinue
Write-Host "Next: configure backend\.env with DATABASE_URL, then run scripts\setup_postgres_pgvector.ps1 and 'alembic upgrade head'." -ForegroundColor Green
