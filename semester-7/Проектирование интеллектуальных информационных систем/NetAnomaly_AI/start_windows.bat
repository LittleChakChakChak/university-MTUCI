@echo off
cd /d "%~dp0"
if exist .venv\Scripts\python.exe goto install
py -3.13 -c "import sys" >nul 2>nul
if not errorlevel 1 (
  py -3.13 -m venv .venv
) else (
  py -3.12 -m venv .venv
)
if not exist .venv\Scripts\python.exe goto fail
:install
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto fail
echo.
echo Open http://127.0.0.1:8000 in your browser.
.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
pause
exit /b
:fail
echo Install Python 3.12 or 3.13 and check Internet access.
pause
