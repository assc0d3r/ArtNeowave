@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "EXPECTED_VERSION=3.3.134"
title NEOWAVE V4.17 Local Intelligence Terminal %EXPECTED_VERSION%

rem Do not mistake an old server's generic /api/health response for this release.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0check_runtime.ps1" -Mode probe -ExpectedVersion "%EXPECTED_VERSION%" >nul 2>&1
set "PROBE_RC=%ERRORLEVEL%"
if "%PROBE_RC%"=="0" goto :reuse
if "%PROBE_RC%"=="2" goto :stale

echo [1/4] Preparing local Python environment...
where py >nul 2>nul
if %ERRORLEVEL%==0 (set PY=py) else (set PY=python)
if not exist .venv (
  %PY% -m venv .venv || goto :error
)
call .venv\Scripts\activate.bat || goto :error
echo [2/4] Installing/verifying local dependencies...
python -m pip install --disable-pip-version-check -r requirements.txt || goto :error
echo [3/4] Starting NEOWAVE %EXPECTED_VERSION% server...
start "NEOWAVE SERVER %EXPECTED_VERSION%" /b python server.py
set READY=0
for /l %%i in (1,1,25) do (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0check_runtime.ps1" -Mode wait -ExpectedVersion "%EXPECTED_VERSION%" >nul 2>nul
  if not errorlevel 1 (set READY=1&goto :ready)
  if errorlevel 2 goto :stale
  timeout /t 1 /nobreak >nul
)
:ready
if not "%READY%"=="1" goto :notready
echo [4/4] Verified build %EXPECTED_VERSION%; opening http://127.0.0.1:8080
start "" http://127.0.0.1:8080
echo Server reports the expected runtime version and workspace schema.
pause
goto :eof

:reuse
echo Detected the expected NEOWAVE %EXPECTED_VERSION% server with upload schema READY.
start "" http://127.0.0.1:8080
echo Reusing the verified server; no duplicate server was launched.
pause
goto :eof

:stale
echo ERROR: Port 8080 is already serving an older/unknown NEOWAVE build or missing upload schema.
echo This can cause "no such table: chart_uploads / ohlc_uploads" during workspace upload.
echo Close the older NEOWAVE server process/window, then run this start_local.bat again.
echo To identify the process, run: Get-NetTCPConnection -LocalPort 8080 ^| Select-Object LocalAddress,LocalPort,OwningProcess
pause
exit /b 2

:notready
echo ERROR: Expected NEOWAVE %EXPECTED_VERSION% did not become healthy within 25 seconds.
echo Check the NEOWAVE SERVER window for startup errors and verify the database path.
pause
exit /b 1

:error
echo.
echo NEOWAVE startup failed. Verify Python 3.10+ and dependency installation access.
pause
exit /b 1
