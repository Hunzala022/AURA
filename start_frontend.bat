@echo off
chcp 65001 > nul
title A.U.R.A. 1.0 Frontend Server
cd /d "%~dp0frontend"
echo ========================================================
echo       Starting A.U.R.A. 1.0 Desktop UI (Vite Port 5173)
echo ========================================================
echo.
set VITE_AURA_USE_REAL_BACKEND=true
npm run dev
pause
