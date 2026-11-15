@echo off
chcp 65001 > nul
title A.U.R.A. 1.0 CLI Mode
cd /d "%~dp0backend"
echo ========================================================
echo       Starting A.U.R.A. 1.0 Command Line Interface
echo ========================================================
echo.
py -3.11 run_aura.py
pause
