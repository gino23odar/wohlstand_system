@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>nul
    if errorlevel 1 (
        python -m venv .venv
    ) else (
        py -3 -m venv .venv
    )
    if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -c "import sys; sys.exit(sys.version_info < (3,11))"
if errorlevel 1 goto fail
fc /b requirements.txt .venv\planner-installed.txt >nul 2>nul
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto fail
    copy /y requirements.txt .venv\planner-installed.txt >nul
)
".venv\Scripts\python.exe" app.py --open %*
if errorlevel 1 goto fail
exit /b 0
:fail
echo Setup or startup failed. Check the error above and the README. Use Python 3.11 or newer.
pause
exit /b 1
