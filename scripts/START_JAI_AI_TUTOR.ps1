# Start isolated JAI AI Technical Voice Tutor (Backend :8005 + Frontend :3005)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"

Write-Host "Starting JAI AI Tutor Backend on http://127.0.0.1:8005 ..." -ForegroundColor Cyan
Start-Process -FilePath "python" -ArgumentList "-m uvicorn app.main:app --host 127.0.0.1 --port 8005" -WorkingDirectory $Backend -WindowStyle Normal

Write-Host "Starting JAI AI Tutor Frontend on http://127.0.0.1:3005 ..." -ForegroundColor Cyan
Start-Process -FilePath "cmd.exe" -ArgumentList "/c npm run dev" -WorkingDirectory $Frontend -WindowStyle Normal

Write-Host "JAI AI Tutor launched! Backend docs: http://127.0.0.1:8005/docs | UI: http://127.0.0.1:3005" -ForegroundColor Green
