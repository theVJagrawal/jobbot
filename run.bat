@echo off
REM ------------------------------------------------------------------
REM  jobbot one-click runner (Windows)
REM  Double-click: sets up .venv the first time, then does a dry run.
REM  From cmd you can pass options, e.g.
REM     run.bat --dry-run --since-minutes 1440
REM     run.bat              (no options = --dry-run)
REM ------------------------------------------------------------------
cd /d "%~dp0"

if not exist ".venv\Scripts\activate.bat" (
    echo [jobbot] Creating virtual environment...
    python -m venv .venv || goto :error
)

call ".venv\Scripts\activate.bat" || goto :error

echo [jobbot] Checking packages...
pip install -q --disable-pip-version-check -r requirements.txt || goto :error

if "%~1"=="" (
    python -m jobbot --dry-run
) else (
    python -m jobbot %*
)
if errorlevel 1 goto :failed

echo.
echo [jobbot] Done.
pause
exit /b 0

:failed
echo.
echo [jobbot] FAILED. Read the error above (email login, network, ...).
pause
exit /b 1

:error
echo.
echo [jobbot] Setup failed. Check that Python is installed and on PATH.
pause
exit /b 1
