@echo off
REM ============================================================================
REM  dublin-analysis — start the whole app (API + UI) with one command.
REM
REM  Usage:   run.bat              start everything
REM           run.bat --build      rebuild the data first, then start
REM           run.bat --setup      install dependencies, then start
REM           run.bat --api-port 8010   force a specific API port
REM
REM  The API port is chosen automatically if the preferred one is already in
REM  use, so this can run alongside other local services. Ctrl+C in this window
REM  stops both the API and the UI.
REM ============================================================================

setlocal EnableDelayedExpansion
cd /d "%~dp0"

set "VENV_PY=%~dp0.venv\Scripts\python.exe"
set "DB=%~dp0data\processed\cache.sqlite"
set "API_PORT=8000"
set "UI_PORT=5173"

REM ---------- parse arguments ----------
:parse
if "%~1"=="" goto parsed
if /i "%~1"=="--build"    set "DO_BUILD=1"
if /i "%~1"=="--setup"    set "DO_SETUP=1"
if /i "%~1"=="--api-port" set "API_PORT=%~2" & shift
if /i "%~1"=="--ui-port"  set "UI_PORT=%~2" & shift
shift
goto parse
:parsed

echo.
echo  ============================================================
echo   DUBLIN ANALYSIS
echo  ============================================================
echo.

REM ---------- 1. Python environment ----------
if not exist "%VENV_PY%" (
  echo  [!] No virtual environment found at .venv
  echo      Creating it with Python 3.13 ...
  py -3.13 -m venv ".venv"
  if errorlevel 1 (
    echo  [X] Could not create the virtual environment.
    echo      Install Python 3.13, then run this file again.
    goto :fail
  )
  echo      Installing Python dependencies ...
  "%VENV_PY%" -m pip install --quiet --upgrade pip
  "%VENV_PY%" -m pip install --quiet -r "api\requirements-dev.txt"
  "%VENV_PY%" -m pip install --quiet -e .
  if errorlevel 1 (
    echo  [X] Python dependency install failed.
    echo      On a corporate network, set HTTPS_PROXY first.
    goto :fail
  )
)

REM ---------- 2. Config files ----------
if not exist ".env" (
  echo  [i] Creating .env from .env.example
  copy /y ".env.example" ".env" >nul
)
if not exist "api\.env" (
  echo  [i] Creating api\.env from .env.example
  copy /y ".env.example" "api\.env" >nul
)

REM ---------- 3. Optional dependency refresh ----------
if defined DO_SETUP (
  echo  [i] Refreshing Python dependencies ...
  "%VENV_PY%" -m pip install --quiet -r "api\requirements-dev.txt"
  "%VENV_PY%" -m pip install --quiet -e .
)

REM ---------- 4. Node / UI dependencies ----------
where node >nul 2>nul
if errorlevel 1 (
  echo  [X] Node.js was not found on PATH.
  echo      Install Node.js 20+ from https://nodejs.org and run this file again.
  goto :fail
)
if not exist "ui\node_modules" (
  echo  [i] Installing UI dependencies ^(first run only^) ...
  pushd ui
  call npm install
  if errorlevel 1 (
    popd
    echo  [X] npm install failed.
    echo      On a corporate network, set HTTPS_PROXY and the npm proxy.
    goto :fail
  )
  popd
)

REM ---------- 5. Build the data if missing ----------
if defined DO_BUILD (
  echo  [i] Rebuilding data from source ...
  call :builddata
  if errorlevel 1 goto :fail
) else (
  if not exist "%DB%" (
    echo  [i] No data cache found — building it now ^(this fetches from the CSO^) ...
    call :builddata
    if errorlevel 1 goto :fail
  ) else (
    echo  [i] Data cache found. Use --build to refresh it.
  )
)

REM ---------- 6. Choose a free API port ----------
call :findport %API_PORT% API_PORT
echo  [i] API port: !API_PORT!
call :findport %UI_PORT% UI_PORT
echo  [i] UI  port: !UI_PORT!

REM ---------- 7. Start the API ----------
echo  [i] Starting the API ...
REM /D sets the working directory, which avoids fragile nested quoting.
start "dublin-analysis API" /min /D "%~dp0api" cmd /c ""..\.venv\Scripts\python.exe" -m uvicorn dublin_analysis.app:app --host 127.0.0.1 --port !API_PORT!"

set "READY="
for /l %%i in (1,1,30) do (
  if not defined READY (
    call :sleep 1
    curl -s -o nul "http://127.0.0.1:!API_PORT!/api/health" && set "READY=1"
  )
)
if defined READY (
  echo  [OK] API is up on port !API_PORT!.
) else (
  echo  [!] API did not respond within 30s — see the "dublin-analysis API" window.
  echo      If it exited, port !API_PORT! may have been taken meanwhile.
)

REM ---------- 8. Start the UI and open it ----------
echo  [i] Starting the UI ...
REM The env vars tell vite.config.ts which ports were chosen.
start "dublin-analysis UI" /min /D "%~dp0ui" cmd /c "set DUBLIN_API_PORT=!API_PORT!&& set DUBLIN_UI_PORT=!UI_PORT!&& npm run dev"

call :sleep 6
start "" "http://localhost:!UI_PORT!/"

echo.
echo  ============================================================
echo   Running.
echo.
echo    UI   http://localhost:!UI_PORT!
echo    API  http://127.0.0.1:!API_PORT!/docs
echo.
echo   Two minimised windows were opened (API and UI).
echo   Close those windows to stop the app.
echo  ============================================================
echo.
pause
goto :eof

REM ============================================================================
REM  :sleep <seconds>
REM  `timeout` needs a console stdin, so it aborts when this script is run with
REM  redirected input. A ping delay is redirect-safe. The counter must use
REM  delayed expansion because this runs inside a called subroutine.
REM ============================================================================
:sleep
set /a "_t=%~1"
:sl_loop
if !_t! leq 0 goto :eof
ping -n 2 127.0.0.1 >nul 2>&1
set /a "_t-=1"
goto sl_loop

REM ============================================================================
REM  :findport <preferred> <out-var>
REM  Walks forward from the preferred port until one is free.
REM ============================================================================
:findport
set /a "_p=%~1"
set /a "_n=0"
:fp_loop
set "_busy="
for /f "tokens=*" %%c in ('netstat -ano ^| findstr /r /c:"LISTENING" ^| findstr /c:":!_p! "') do set "_busy=1"
if not defined _busy (
  set "%~2=!_p!"
  goto :eof
)
set /a "_p+=1"
set /a "_n+=1"
if !_n! lss 20 goto fp_loop
echo  [X] No free port found near %~1.
exit /b 1

REM ============================================================================
:builddata
echo      stations, districts and catchments ...
"%VENV_PY%" "api\scripts\fetch_geography.py"
if errorlevel 1 exit /b 1
echo      crime figures from CSO CJA11 ...
"%VENV_PY%" "api\scripts\build_data.py"
if errorlevel 1 exit /b 1
echo      rent figures from CSO RIA02 ...
"%VENV_PY%" "api\scripts\build_rent.py"
if errorlevel 1 exit /b 1
echo      [OK] Data built.
exit /b 0

:fail
echo.
pause
exit /b 1
