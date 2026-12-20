@echo off
setlocal DisableDelayedExpansion
set "ROOT=%~dp0"
cd /d "%ROOT%" || goto root_error

rem Locate a Windows virtual environment before starting any services.
set "VENV="
call :try_venv "%ROOT%.venv"
if not defined VENV call :try_venv "%ROOT%venv"
if not defined VENV call :try_venv "%ROOT%env"
if not defined VENV if defined VIRTUAL_ENV call :try_venv "%VIRTUAL_ENV%"
if not defined VENV goto venv_error
call "%VENV%\Scripts\activate.bat"
if errorlevel 1 goto venv_error
if not exist "%VENV%\Scripts\python.exe" goto venv_error
set "PYTHON=%VENV%\Scripts\python.exe"

if /i "%~1"=="--service" goto service

echo Starting E-Waste Sorting System from "%ROOT%"
"%PYTHON%" -c "import fastapi, uvicorn, sqlalchemy, pydantic, httpx, numpy, cv2, requests, serial, PIL; import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('tensorflow') else 1)" >nul 2>&1
if errorlevel 1 goto python_deps_error

where npm.cmd >nul 2>&1
if not errorlevel 1 goto node_check
if exist "%ProgramFiles%\nodejs\npm.cmd" set "PATH=%ProgramFiles%\nodejs;%PATH%"
where npm.cmd >nul 2>&1
if errorlevel 1 goto node_error

:node_check
where node.exe >nul 2>&1
if errorlevel 1 goto node_error
node -e "const v=process.versions.node.split('.').map(Number); process.exit((v[0]===20 && v[1]>=19 || v[0]===22 && v[1]>=12 || v[0]>22) ? 0 : 1)" >nul 2>&1
if errorlevel 1 goto node_error
if not exist "%ROOT%frontend\node_modules\.bin\vite.cmd" goto frontend_deps_error
where powershell.exe >nul 2>&1
if errorlevel 1 goto powershell_error

rem Check that the configured local ports are free before launching.
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; foreach ($p in 8000,8765,5173) { try { $l=[System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback,$p); $l.Start(); $l.Stop() } catch { Write-Host ('Port ' + $p + ' is unavailable. Close the process using it and retry.'); exit 1 } }; exit 0"
if errorlevel 1 goto startup_error

start "E-Waste Backend" /D "%ROOT%" "%ComSpec%" /d /k call "%~f0" --service backend
if errorlevel 1 goto startup_error
call :wait_http "http://127.0.0.1:8000/health" 120
if errorlevel 1 goto backend_error

start "E-Waste Edge Agent" /D "%ROOT%" "%ComSpec%" /d /k call "%~f0" --service edge
if errorlevel 1 goto startup_error
call :wait_http "http://127.0.0.1:8765/api/health" 180
if errorlevel 1 goto edge_error

start "E-Waste Frontend" /D "%ROOT%" "%ComSpec%" /d /k call "%~f0" --service frontend
if errorlevel 1 goto startup_error
call :wait_http "http://127.0.0.1:5173/" 120
if errorlevel 1 goto frontend_error

echo All services are ready. Opening the marketplace.
start "" "http://127.0.0.1:5173/"
echo Service logs remain in their separate terminal windows.
exit /b 0

:try_venv
if exist "%~1\Scripts\activate.bat" if exist "%~1\Scripts\python.exe" set "VENV=%~1"
exit /b 0

:wait_http
set "WAIT_URL=%~1"
set "WAIT_SECONDS=%~2"
echo Waiting for %WAIT_URL% ...
powershell.exe -NoProfile -Command "$end=(Get-Date).AddSeconds([int]$env:WAIT_SECONDS); while ((Get-Date) -lt $end) { try { $r=Invoke-WebRequest -UseBasicParsing -Uri $env:WAIT_URL -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } } catch {} ; Start-Sleep -Seconds 1 }; exit 1"
exit /b %errorlevel%

:service
if /i "%~2"=="backend" goto run_backend
if /i "%~2"=="edge" goto run_edge
if /i "%~2"=="frontend" goto run_frontend
echo Unknown service: %~2
exit /b 1

:run_backend
echo Starting backend on http://127.0.0.1:8000
"%PYTHON%" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
goto service_exit

:run_edge
rem Start in the project's simulation mode. Hardware can be selected in the local dashboard.
set "EDGE_AGENT_SIMULATION=true"
echo Starting Edge Agent on http://127.0.0.1:8765
"%PYTHON%" -m edge.agent.main
goto service_exit

:run_frontend
rem Use the existing Vite development proxies for the local services.
set "VITE_BACKEND_BASE_URL=/api"
set "VITE_EDGE_AGENT_BASE_URL=/edge-agent"
cd /d "%ROOT%frontend" || exit /b 1
echo Starting frontend on http://127.0.0.1:5173
call npm.cmd run dev -- --host 127.0.0.1 --port 5173
goto service_exit

:service_exit
set "RESULT=%errorlevel%"
echo.
echo Service stopped with exit code %RESULT%. Review the log above.
exit /b %RESULT%

:root_error
echo ERROR: Cannot open the repository directory.
goto fail
:venv_error
echo ERROR: No usable Windows virtual environment was found.
echo Create one in the repository with py -3.12 -m venv .venv
echo Then run .venv\Scripts\python.exe -m pip install -r edge\agent\requirements.txt -r backend\requirements.txt
goto fail
:python_deps_error
echo ERROR: Python dependencies are missing or cannot be imported.
"%PYTHON%" -c "import fastapi, uvicorn, sqlalchemy, pydantic, httpx, numpy, cv2, requests, serial, PIL; import importlib.util; print('TensorFlow installed:', bool(importlib.util.find_spec('tensorflow')))"
echo Run python -m pip install -r edge\agent\requirements.txt -r backend\requirements.txt in the virtual environment.
goto fail
:node_error
echo ERROR: Node.js and npm are required. Install Node.js 20.19+ or 22.12+ and reopen the launcher.
goto fail
:frontend_deps_error
echo ERROR: Frontend dependencies are missing.
echo Run npm ci from the frontend directory, then retry.
goto fail
:powershell_error
echo ERROR: Windows PowerShell is required for startup checks.
goto fail
:backend_error
echo ERROR: Backend did not become ready. Check the E-Waste Backend window.
goto fail
:edge_error
echo ERROR: Edge Agent did not become ready. Check the E-Waste Edge Agent window.
goto fail
:frontend_error
echo ERROR: Frontend did not become ready. Check the E-Waste Frontend window.
goto fail
:startup_error
echo ERROR: Startup failed. Review the messages and any service windows already opened.
goto fail
:fail
echo Close any service windows started by this launcher before retrying.
pause
exit /b 1
