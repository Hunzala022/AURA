@echo off
chcp 65001 > nul
title A.U.R.A. 1.0 Provision 13 Specialist Workspaces
cd /d "%~dp0.."
py -3.11 scripts\setup_workspaces.py
pause
