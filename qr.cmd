@echo off
rem Decode QR from clipboard (no args) or from image file(s)
chcp 65001 >nul
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
    py -3 "%~dp0qr_core.py" %*
    exit /b
)
where python >nul 2>nul
if not errorlevel 1 (
    python "%~dp0qr_core.py" %*
    exit /b
)
echo Python 3 not found. Please install Python 3.10+ and run install_deps.cmd first.
pause
