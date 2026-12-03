@echo off
rem Native-messaging host launcher for AURA Chrome Bridge (spawned by Chrome).
rem Uses the system Python 3.11 runtime that also runs the voice harness.
"C:\Users\SBT\AppData\Local\Programs\Python\Python311\python.exe" "%~dp0aura_host_main.py" %*
