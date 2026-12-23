param([switch]$Rebuild,[switch]$Standalone,[switch]$TestPair)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$root = $PSScriptRoot
$triage = Join-Path (Split-Path -Parent $root) '智慧导诊'
$consultPort = if ($TestPair) {18017} else {8017}
$triagePort = if ($TestPair) {18000} else {8018}
$env:MAAS_PORT="$consultPort"
$logDir = Join-Path $root 'var'
New-Item -ItemType Directory -Path $logDir -Force | Out-Null

$trainerFile=Join-Path $logDir 'trainer-path.txt'
if (Test-Path -LiteralPath $trainerFile) {
    $env:MAAS_TRAIN_PYTHON=(Get-Content -LiteralPath $trainerFile -Encoding UTF8 -Raw).Trim()
}

if (Test-Path -LiteralPath ".venv-train/ready") {
    $env:MAAS_TRAIN_PYTHON=Join-Path $root '.venv-train\Scripts\python.exe'
}

function Test-ProjectHttp([string]$Url) {
    try { return (Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec 2).StatusCode -eq 200 }
    catch { return $false }
}

function Assert-ProjectEndpoint([int]$Port,[string]$Module) {
    $origin = "http://127.0.0.1:$Port"
    $spec = Invoke-RestMethod -Uri "$origin/openapi.json" -TimeoutSec 5
    if ($Module -eq 'app.main:app') {
        if (!$spec.paths.'/api/triage/handoffs') { throw "Expected triage at $origin. Check port ownership." }
        $status = 0
        try {
            $status = (Invoke-WebRequest -UseBasicParsing -Uri "$origin/api/admin/audit" -Method Get -TimeoutSec 3).StatusCode
        } catch {
            if ($_.Exception.Response) { $status = [int]$_.Exception.Response.StatusCode }
        }
        if ($status -ne 401) { throw "Unpaired triage at $origin. Stop the standalone triage service and start this pair again." }
    } elseif (!$spec.paths.'/api/maas/state') {
        throw "Expected consultation with MaaS at $origin. Check port ownership."
    }
}

function Start-ProjectService([string]$Dir,[int]$Port,[string]$Module,[string]$Check) {
    $url = "http://127.0.0.1:$Port$Check"
    if (Test-ProjectHttp $url) { Assert-ProjectEndpoint $Port $Module; Write-Output "Already running at $url"; return }
    $log = Join-Path $logDir "$Port.log"
    $service = Start-Process -FilePath (Join-Path $Dir '.venv\Scripts\python.exe') -WorkingDirectory $Dir -WindowStyle Hidden -ArgumentList "-m uvicorn $Module --host 127.0.0.1 --port $Port --no-access-log" -PassThru -RedirectStandardError $log
    for ($i=0; $i -lt 45; $i++) {
        if ($service.HasExited) { break }
        if (Test-ProjectHttp $url) {
            $service.Id | Set-Content -LiteralPath (Join-Path $logDir "$Port.pid")
            Assert-ProjectEndpoint $Port $Module
            Write-Output "Started $Module at $url"
            return
        }
        Start-Sleep -Milliseconds 500
    }
    throw "Cannot start $Module. See $log"
}

function Build-ProjectWeb([string]$Dir) {
    Push-Location -LiteralPath $Dir
    try {
        if ($Rebuild -or !(Test-Path 'dist/index.html') -or ((Test-Path 'admin.html') -and !(Test-Path 'dist/admin.html'))) {
            npm.cmd ci --no-audit --no-fund
            if ($LASTEXITCODE) { throw 'npm ci failed' }
            npm.cmd run build
            if ($LASTEXITCODE) { throw 'Frontend build failed' }
        }
    } finally { Pop-Location }
}

if ($Rebuild -or !(Test-Path '.venv/Scripts/python.exe')) {
    uv sync --locked --python 3.12
    if ($LASTEXITCODE) { throw 'Python installation failed' }
}
if ($Rebuild -or !(Test-Path 'models/zh/tokens.txt') -or !(Test-Path 'models/zh/0.wav')) {
    & .\.venv\Scripts\python.exe scripts/prepare_asr.py
    if ($LASTEXITCODE) { throw 'Model verification failed' }
}
Build-ProjectWeb (Join-Path $root 'frontend')
if (!$Standalone) {
    $backend = Join-Path $triage 'backend'
    if (!(Test-Path (Join-Path $backend '.venv\Scripts\python.exe'))) {
        throw 'Prepare the adjacent triage backend first, or start with -Standalone.'
    }
    Build-ProjectWeb (Join-Path $triage 'frontend')
    $env:MAAS_HOME = Join-Path $logDir $(if ($TestPair) {'consult-test-maas'} else {'maas'})
    $savedSeed = $env:SEED_DEMO
    $savedDB = $env:DATABASE_URL
    try {
        $env:SEED_DEMO='false'
        if ($TestPair) {
            $env:DATABASE_URL = 'sqlite:///' + (Join-Path $logDir 'triage-test.sqlite').Replace('\','/')
        }
        Start-ProjectService $backend $triagePort 'app.main:app' '/api/health'
    } finally {
        $env:SEED_DEMO=$savedSeed
        $env:DATABASE_URL=$savedDB
    }
}
$savedConsult=$env:CONSULT_DATABASE_URL
$savedTriage=$env:TRIAGE_URL
$savedWeb=$env:TRIAGE_WEB_URL
try {
    if ($TestPair -or !$Standalone) {
        $env:TRIAGE_URL="http://127.0.0.1:$triagePort"
        $env:TRIAGE_WEB_URL=$env:TRIAGE_URL
    }
    if ($TestPair) {
        $env:CONSULT_DATABASE_URL="sqlite:///var/consult-test.sqlite"
    }
    Start-ProjectService $root $consultPort 'backend.main:app' '/api/v1/health'
} finally {
    $env:CONSULT_DATABASE_URL=$savedConsult
    $env:TRIAGE_URL=$savedTriage
    $env:TRIAGE_WEB_URL=$savedWeb
}
Write-Output "Open http://127.0.0.1:$consultPort/"
