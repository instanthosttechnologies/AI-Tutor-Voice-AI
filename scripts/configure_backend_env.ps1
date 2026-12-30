# Secure Local Configuration Helper for PostgreSQL 18 + pgvector (PowerShell 5.1 compatible)
# Prompts locally for the postgres password (masked, never printed or committed),
# verifies pgvector in both existing AI Tutor databases, creates/updates a dedicated
# NON-SUPERUSER application role with Alembic schema permissions, and writes gitignored backend\.env.
param(
    [string]$PgBin = "C:\Program Files\PostgreSQL\18\bin",
    [string]$PgHost = "127.0.0.1",
    [int]$PgPort = 5432,
    [string]$AdminUser = "postgres",
    [string]$AppRole = "tutor_app",
    [string]$DevDb = "ai_tutor_dev",
    [string]$TestDb = "ai_tutor_test"
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$EnvFile = Join-Path $Root "backend\.env"
$Psql = Join-Path $PgBin "psql.exe"

if (-not (Test-Path $Psql)) {
    throw "psql.exe not found at $Psql"
}

function Invoke-PsqlScalar {
    param(
        [string]$Database,
        [string]$Sql
    )
    $out = & $Psql -h $PgHost -p $PgPort -U $AdminUser -d $Database -v ON_ERROR_STOP=1 -tA -c $Sql
    if ($LASTEXITCODE -ne 0) {
        throw "psql scalar query failed (exit code $LASTEXITCODE) on database '$Database'."
    }
    if ($null -eq $out) {
        return ""
    }
    return ([string]::Join("`n", @($out))).Trim()
}

function Invoke-PsqlExec {
    param(
        [string]$Database,
        [string]$Sql
    )
    & $Psql -h $PgHost -p $PgPort -U $AdminUser -d $Database -v ON_ERROR_STOP=1 -c $Sql | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "psql command failed (exit code $LASTEXITCODE) on database '$Database'."
    }
}

# Verify backend\.env is gitignored before writing any credentials
Push-Location $Root
try {
    $null = git check-ignore -q "backend/.env"
    if ($LASTEXITCODE -ne 0) {
        throw "Safety stop: backend/.env is NOT gitignored! Aborting before writing credentials."
    }
} finally {
    Pop-Location
}

# Preserve existing app role password from backend\.env if already present (avoid unnecessary rotation)
$existingAppPwd = $null
if (Test-Path $EnvFile) {
    $matchLine = Get-Content $EnvFile | Where-Object { $_ -match "^DATABASE_URL=" } | Select-Object -First 1
    if ($matchLine -and $matchLine -match "postgresql\+psycopg2://${AppRole}:([^@]+)@") {
        $existingAppPwd = $Matches[1]
    }
}

$secPwd = Read-Host -Prompt "Enter local PostgreSQL '$AdminUser' password (input hidden)" -AsSecureString
$bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($secPwd)
$adminPwd = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
[System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)

if ([string]::IsNullOrWhiteSpace($adminPwd)) {
    throw "PostgreSQL password cannot be empty."
}

$appPwd = $existingAppPwd
$generatedNew = $false
if ([string]::IsNullOrWhiteSpace($appPwd)) {
    $bytes = New-Object byte[] 24
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $rng.GetBytes($bytes)
    } finally {
        $rng.Dispose()
    }
    $appPwd = ([Convert]::ToBase64String($bytes) -replace '[+/=]', '')
    $generatedNew = $true
}

$env:PGPASSWORD = $adminPwd
try {
    Write-Host "1. Verifying PostgreSQL authentication..." -ForegroundColor Cyan
    $null = Invoke-PsqlScalar -Database "postgres" -Sql "SELECT 1;"

    Write-Host "2. Verifying databases exist (never deleting/recreating)..." -ForegroundColor Cyan
    foreach ($db in @($DevDb, $TestDb)) {
        $dbCount = Invoke-PsqlScalar -Database "postgres" -Sql "SELECT COUNT(*) FROM pg_database WHERE datname = '$db';"
        if ($dbCount -eq "0") {
            Write-Host "   Creating missing database '$db'..." -ForegroundColor Yellow
            Invoke-PsqlExec -Database "postgres" -Sql "CREATE DATABASE $db;"
        } elseif ($dbCount -eq "1") {
            Write-Host "   Database '$db' exists." -ForegroundColor Green
        } else {
            throw "Unexpected database count '$dbCount' for '$db'."
        }
    }

    Write-Host "3. Verifying pgvector extension in both databases..." -ForegroundColor Cyan
    foreach ($db in @($DevDb, $TestDb)) {
        Invoke-PsqlExec -Database $db -Sql "CREATE EXTENSION IF NOT EXISTS vector;"
        $vecVer = Invoke-PsqlScalar -Database $db -Sql "SELECT extversion FROM pg_extension WHERE extname = 'vector';"
        if ([string]::IsNullOrWhiteSpace($vecVer)) {
            throw "pgvector extension is missing in database '$db'."
        }
        Write-Host "   Database '$db': pgvector $vecVer active." -ForegroundColor Green
    }

    Write-Host "4. Configuring dedicated non-superuser role '$AppRole'..." -ForegroundColor Cyan
    $roleCount = Invoke-PsqlScalar -Database "postgres" -Sql "SELECT COUNT(*) FROM pg_roles WHERE rolname = '$AppRole';"
    if ($roleCount -eq "0") {
        Invoke-PsqlExec -Database "postgres" -Sql "CREATE ROLE $AppRole LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '$appPwd';"
        Write-Host "   Created non-superuser role '$AppRole'." -ForegroundColor Green
    } elseif ($roleCount -eq "1") {
        if ($generatedNew) {
            Invoke-PsqlExec -Database "postgres" -Sql "ALTER ROLE $AppRole WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '$appPwd';"
            Write-Host "   Updated password for existing role '$AppRole'." -ForegroundColor Green
        } else {
            Invoke-PsqlExec -Database "postgres" -Sql "ALTER ROLE $AppRole WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;"
            Write-Host "   Role '$AppRole' already exists; preserved existing password." -ForegroundColor Green
        }
    } else {
        throw "Unexpected role count '$roleCount' for '$AppRole'."
    }

    Write-Host "5. Granting schema permissions for Alembic migrations..." -ForegroundColor Cyan
    foreach ($db in @($DevDb, $TestDb)) {
        Invoke-PsqlExec -Database $db -Sql "GRANT CONNECT, TEMPORARY ON DATABASE $db TO $AppRole;"
        Invoke-PsqlExec -Database $db -Sql "GRANT USAGE, CREATE ON SCHEMA public TO $AppRole;"
        Invoke-PsqlExec -Database $db -Sql "GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO $AppRole;"
        Invoke-PsqlExec -Database $db -Sql "GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO $AppRole;"
        Invoke-PsqlExec -Database $db -Sql "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO $AppRole;"
        Invoke-PsqlExec -Database $db -Sql "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO $AppRole;"
        Write-Host "   Granted Alembic permissions on '$db'." -ForegroundColor Green
    }
} finally {
    Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
}

if (-not (Test-Path $EnvFile) -or $generatedNew) {
    Write-Host "6. Writing gitignored backend\.env ..." -ForegroundColor Cyan
    $lines = @(
        "ENVIRONMENT=development",
        "PROJECT_NAME=AI Technical Voice Tutor",
        "LOG_LEVEL=INFO",
        "ALLOWED_CORS_ORIGINS=http://localhost:3005,http://127.0.0.1:3005",
        "",
        "DATABASE_URL=postgresql+psycopg2://${AppRole}:${appPwd}@${PgHost}:${PgPort}/${DevDb}",
        "TEST_DATABASE_URL=postgresql+psycopg2://${AppRole}:${appPwd}@${PgHost}:${PgPort}/${TestDb}",
        "",
        "EMBEDDING_PROVIDER=sentence_transformer",
        "EMBEDDING_DIM=384",
        "BEDROCK_EMBEDDING_MODEL_ID=amazon.titan-embed-text-v2:0",
        "",
        "USE_MOCK_VOICE=true",
        "LIVE_TEST_APPROVED=false",
        "DISABLE_AWS_ACCESS=true",
        "BEDROCK_MODEL_ID=amazon.nova-2-5-sonic",
        "BEDROCK_REASONING_MODEL_ID=amazon.nova-2-lite-v1:0",
        "AWS_REGION=ap-northeast-1",
        "DEFAULT_LANGUAGE=en-IN"
    )
    Set-Content -Path $EnvFile -Value $lines -Encoding utf8
    Write-Host "SUCCESS: backend\.env written using non-superuser role '$AppRole'. No secrets printed." -ForegroundColor Green
} else {
    Write-Host "6. Preserved existing backend\.env (already configured)." -ForegroundColor Green
}
