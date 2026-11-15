@echo off
chcp 65001 > nul
title A.U.R.A. 1.0 Backend Daemon
cd /d "%~dp0backend"
echo ========================================================
echo       Starting A.U.R.A. 1.0 Backend Daemon (Port 8765)
echo ========================================================
echo.
py -3.11 aura_backend_daemon.py
pause
