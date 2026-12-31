@echo off
rem Install Python dependencies for QR Recognizer
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
    py -3 -m pip install -r "%~dp0requirements.txt"
    goto :done
)
where python >nul 2>nul
if not errorlevel 1 (
    python -m pip install -r "%~dp0requirements.txt"
    goto :done
)
echo Python 3 not found. Please install Python 3.10+ first: https://www.python.org/downloads/
:done
pause
