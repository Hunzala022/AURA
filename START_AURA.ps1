# A.U.R.A. 1.0 Master PowerShell Launcher
Write-Host "======================================================================" -ForegroundColor Cyan
Write-Host "                  A.U.R.A. 1.0 System Launcher" -ForegroundColor White
Write-Host "       (Air-gapped Unified Responsive Agent - Fully Local & Secure)" -ForegroundColor DarkGray
Write-Host "======================================================================" -ForegroundColor Cyan
Write-Host ""

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $ScriptDir "backend"
$FrontendDir = Join-Path $ScriptDir "frontend"

# 1. Check Ollama
Write-Host "[1/4] Checking Ollama Local LLM Service (127.0.0.1:11434)..." -ForegroundColor Yellow
try {
    $res = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -Method Get -TimeoutSec 2 -ErrorAction Stop
    Write-Host "    Ollama service is active." -ForegroundColor Green
} catch {
    Write-Host "    Starting Ollama background server..." -ForegroundColor Yellow
    Start-Process -FilePath "ollama" -ArgumentList "serve" -WindowStyle Minimized
    Start-Sleep -Seconds 3
}

# 2. Check Backend Daemon
Write-Host "[2/4] Checking A.U.R.A. Backend Daemon (127.0.0.1:8765)..." -ForegroundColor Yellow
try {
    $res = Invoke-RestMethod -Uri "http://127.0.0.1:8765/health" -Method Get -TimeoutSec 2 -ErrorAction Stop
    Write-Host "    Backend Daemon is active." -ForegroundColor Green
} catch {
    Write-Host "    Starting Python Backend Daemon..." -ForegroundColor Yellow
    Start-Process -FilePath "py" -ArgumentList "-3.11 aura_backend_daemon.py" -WorkingDirectory $BackendDir -WindowStyle Minimized
    Start-Sleep -Seconds 3
}

# 3. Check Frontend Server
Write-Host "[3/4] Checking Frontend UI Server (127.0.0.1:5173)..." -ForegroundColor Yellow
try {
    $res = Invoke-WebRequest -Uri "http://localhost:5173" -Method Get -TimeoutSec 2 -ErrorAction Stop
    Write-Host "    Frontend Server is active." -ForegroundColor Green
} catch {
    Write-Host "    Starting Frontend Server (Vite)..." -ForegroundColor Yellow
    $env:VITE_AURA_USE_REAL_BACKEND = "true"
    Start-Process -FilePath "cmd.exe" -ArgumentList "/c npm run dev" -WorkingDirectory $FrontendDir -WindowStyle Minimized
    Start-Sleep -Seconds 3
}

# 4. Open in Chrome
Write-Host "[4/4] Opening A.U.R.A. Desktop Interface..." -ForegroundColor Yellow
Start-Process "chrome" -ArgumentList "http://localhost:5173/chat" -ErrorAction SilentlyContinue

Write-Host ""
Write-Host "======================================================================" -ForegroundColor Cyan
Write-Host "      A.U.R.A. 1.0 is running on http://localhost:5173/chat" -ForegroundColor Green
Write-Host "======================================================================" -ForegroundColor Cyan
