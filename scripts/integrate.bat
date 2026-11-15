@echo off
chcp 65001 > nul
title A.U.R.A. 1.0 Specialist Integration Gate
cd /d "%~dp0.."

if "%~1"=="" (
    echo Usage: integrate.bat ^<specialist-branch^>
    echo Example: integrate.bat specialist/os-agent
    exit /b 1
)

py -3.11 scripts\integrate.py %*
