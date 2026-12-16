@echo off
rem Project I.G.I - QVM Editor (Python edition)
rem Runs the editor with the Python interpreter found on PATH.
title Project I.G.I - QVM Editor
where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found on PATH. Install Python 3.9+ from python.org
  pause
  exit /b 1
)
python "%~dp0main.py"
if errorlevel 1 pause
