$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$backend = Join-Path $root "backend"
$frontend = Join-Path $root "frontend"

Write-Host "==> 检查后端环境..." -ForegroundColor Cyan
if (-not (Test-Path (Join-Path $backend ".venv\Scripts\python.exe"))) {
    Push-Location $backend
    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    Pop-Location
}

Write-Host "==> 启动后端 FastAPI (8018)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd `"$backend`"; .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8018"

if (-not (Test-Path (Join-Path $frontend "node_modules"))) {
    Push-Location $frontend
    npm install
    Pop-Location
}

Write-Host "==> 启动前端 Vite (5173)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd `"$frontend`"; npm run dev"

Write-Host "已启动：前端 http://127.0.0.1:5173  |  后端 http://127.0.0.1:8018/docs" -ForegroundColor Green
