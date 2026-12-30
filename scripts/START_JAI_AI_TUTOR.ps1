# Start isolated AI Tutor Voice AI (Backend :8005 + Frontend :3005)
# Safety rules:
# - Prefers dedicated Python 3.12 runtime (backend\.venv_nova_sdk\Scripts\python.exe)
# - System python fallback is permitted ONLY in explicit mock mode (USE_MOCK_VOICE=true)
# - Live AWS mode fails safely if dedicated runtime or aws-sdk-bedrock-runtime is missing
# - Never prints secrets from backend\.env and never stops unrelated processes
param(
    [switch]$MockOnly
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$EnvFile = Join-Path $Backend ".env"
$VenvPython = Join-Path $Backend ".venv_nova_sdk\Scripts\python.exe"

# Read mode flags without printing any secret values
$isLiveRequested = $false
if (-not $MockOnly -and (Test-Path $EnvFile)) {
    foreach ($line in (Get-Content $EnvFile)) {
        if ($line -match "^\s*USE_MOCK_VOICE\s*=\s*false\s*$") { $isLiveRequested = $true }
        if ($line -match "^\s*LIVE_TEST_APPROVED\s*=\s*true\s*$") { $isLiveRequested = $true }
    }
}

if (Test-Path $VenvPython) {
    $PyExe = $VenvPython
    Write-Host "Using dedicated Python 3.12 runtime: backend\.venv_nova_sdk" -ForegroundColor Green
    if ($isLiveRequested) {
        & $PyExe -c "import aws_sdk_bedrock_runtime" 2>$null
        if ($LASTEXITCODE -ne 0) {
            throw "SAFETY STOP: Live AWS mode requested but aws-sdk-bedrock-runtime is unavailable in backend\.venv_nova_sdk."
        }
    }
} else {
    if ($isLiveRequested) {
        throw "SAFETY STOP: Live AWS mode requires the dedicated Python 3.12 runtime at backend\.venv_nova_sdk."
    }
    $PyExe = "python"
    Write-Host "Mock mode only: dedicated .venv_nova_sdk not found; falling back to system python." -ForegroundColor Yellow
}

Write-Host "Starting AI Tutor Backend on http://127.0.0.1:8005 ..." -ForegroundColor Cyan
Start-Process -FilePath $PyExe -ArgumentList "-m uvicorn app.main:app --host 127.0.0.1 --port 8005" -WorkingDirectory $Backend -WindowStyle Normal

Write-Host "Starting AI Tutor Frontend on http://127.0.0.1:3005 ..." -ForegroundColor Cyan
Start-Process -FilePath "cmd.exe" -ArgumentList "/c npm run dev" -WorkingDirectory $Frontend -WindowStyle Normal

Write-Host "AI Tutor launched! Backend docs: http://127.0.0.1:8005/docs | UI: http://127.0.0.1:3005" -ForegroundColor Green
