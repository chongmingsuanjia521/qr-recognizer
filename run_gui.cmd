@echo off
rem Launch QR Recognizer GUI without a console window
setlocal
cd /d "%~dp0"
where pythonw >nul 2>nul
if not errorlevel 1 (
    start "" pythonw "%~dp0qr_gui.py"
    exit /b 0
)
where pyw >nul 2>nul
if not errorlevel 1 (
    start "" pyw -3 "%~dp0qr_gui.py"
    exit /b 0
)
echo Python 3 not found. Please install Python 3.10+ and run install_deps.cmd first.
pause
