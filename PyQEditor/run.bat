@echo off
rem PyQEditor launcher (Windows)
rem Requires Python 3.8+ from python.org (tkinter is included by default)
where python >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw "%~dp0pyqeditor.py"
    exit /b
)
where py >nul 2>nul
if %errorlevel%==0 (
    start "" pyw "%~dp0pyqeditor.py"
    exit /b
)
echo Python was not found. Install it from https://www.python.org/downloads/
echo (enable "tcl/tk and IDLE" during installation^) and run again.
pause
