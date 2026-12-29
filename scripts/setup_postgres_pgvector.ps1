# Setup & verify PostgreSQL 18 + pgvector databases for JAI AI Technical Voice Tutor
# Run in an elevated PowerShell after installing pgvector Windows binaries for PostgreSQL 18
param(
    [string]$PgBin = "C:\Program Files\PostgreSQL\18\bin",
    [string]$PgUser = "postgres",
    [string]$DevDb = "jai_ai_tutor_dev",
    [string]$TestDb = "jai_ai_tutor_test"
)
$ErrorActionPreference = "Stop"
Write-Host "Checking PostgreSQL availability..." -ForegroundColor Cyan
& "$PgBin\pg_isready.exe" -h 127.0.0.1 -p 5432

Write-Host "Creating dev and test databases (if missing)..." -ForegroundColor Cyan
& "$PgBin\psql.exe" -U $PgUser -h 127.0.0.1 -c "CREATE DATABASE $DevDb;" 2>$null
& "$PgBin\psql.exe" -U $PgUser -h 127.0.0.1 -c "CREATE DATABASE $TestDb;" 2>$null

Write-Host "Enabling pgvector extension..." -ForegroundColor Cyan
& "$PgBin\psql.exe" -U $PgUser -h 127.0.0.1 -d $DevDb -c "CREATE EXTENSION IF NOT EXISTS vector; SELECT extname, extversion FROM pg_extension WHERE extname = 'vector';"
& "$PgBin\psql.exe" -U $PgUser -h 127.0.0.1 -d $TestDb -c "CREATE EXTENSION IF NOT EXISTS vector; SELECT extname, extversion FROM pg_extension WHERE extname = 'vector';"

Write-Host "PostgreSQL + pgvector verification complete." -ForegroundColor Green
