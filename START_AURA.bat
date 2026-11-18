@echo off
chcp 65001 > nul
title A.U.R.A. 1.0 Complete System Launcher
color 0B

echo ======================================================================
echo                  A.U.R.A. 1.0 System Launcher
echo       (Air-gapped Unified Responsive Agent - Fully Local and Secure)
echo ======================================================================
echo.

set "SCRIPT_DIR=%~dp0"
set "BACKEND_DIR=%SCRIPT_DIR%backend"
set "FRONTEND_DIR=%SCRIPT_DIR%frontend"

:: 1. Check Permanent 4B AI Brain (llama-server on 127.0.0.1:8080)
echo [1/4] Checking A.U.R.A. Brain Service (127.0.0.1:8080)...
curl -s http://127.0.0.1:8080/health > nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo     Starting Permanent 4B AI Brain server...
    start "AURA 4B Brain Server" /min cmd /c "cd /d %SCRIPT_DIR% && START_BRAIN_SERVER.bat"
    ping 127.0.0.1 -n 6 > nul
) else (
    echo     Brain service is active.
)

:: 2. Check & Start Python Backend Daemon (Port 8765)
echo [2/4] Checking A.U.R.A. Backend Daemon (127.0.0.1:8765)...
curl -s http://127.0.0.1:8765/health > nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo     Starting Python Backend Daemon...
    start "AURA Backend Daemon" /min cmd /c "cd /d %BACKEND_DIR% && py -3.11 aura_backend_daemon.py"
    ping 127.0.0.1 -n 4 > nul
) else (
    echo     Backend Daemon is active.
)

:: 3. Check & Start Frontend Server (Port 5173)
echo [3/4] Checking Frontend UI Server (127.0.0.1:5173)...
curl -s http://localhost:5173 > nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo     Starting Frontend Server Vite...
    start "AURA Frontend Server" /min cmd /c "cd /d %FRONTEND_DIR% && set VITE_AURA_USE_REAL_BACKEND=true && npm run dev"
    ping 127.0.0.1 -n 5 > nul
) else (
    echo     Frontend Server is active.
)

:: 4. Launch Browser at http://localhost:5173/chat
echo [4/4] Opening A.U.R.A. Desktop Interface...
start chrome "http://localhost:5173/chat" 2>nul || start "" "http://localhost:5173/chat"

echo.
echo ======================================================================
echo      A.U.R.A. 1.0 is running on http://localhost:5173/chat
echo ======================================================================
echo.
echo All services have been launched in background windows:
echo   - Brain Server:    http://127.0.0.1:8080/health
echo   - Backend Daemon:  http://127.0.0.1:8765/health
echo   - Frontend UI:     http://localhost:5173/chat
echo.
echo Press any key to close this launcher window (services keep running)...
pause > nul
