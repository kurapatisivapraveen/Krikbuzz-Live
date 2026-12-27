@echo off
setlocal
cd /d "%~dp0"
set "PORT="
set "RAILWAY_SERVICE_ID="
set "B=Krikbuzz-Starter\krikbuzz-live"
set "PY=%B%\.venv\Scripts\python.exe"
if not exist "%PY%" (
  python -m venv "%B%\.venv" || goto failed
)
"%PY%" -m pip install -r requirements.txt || goto failed
if not exist "%B%\.env" (
  "%PY%" "%B%\auth.py" init-env || goto failed
)
"%PY%" serve.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo Read the error above and see README.md.
pause
exit /b 1
