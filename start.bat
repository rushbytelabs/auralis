@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"
title Auralis — AI Voice Studio

where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo  Python 3.10 or newer is required.
  echo  Install it from https://www.python.org/downloads/ and run this file again.
  echo.
  pause
  exit /b 1
)

if not exist "backend\.venv\Scripts\python.exe" (
  echo  [1/4] Creating a private Python environment...
  python -m venv backend\.venv
  if errorlevel 1 (
    echo  Could not create the Python environment.
    pause
    exit /b 1
  )
) else (
  echo  [1/4] Python environment is ready.
)
set "PY=backend\.venv\Scripts\python.exe"

echo  [2/4] Checking engine dependencies...
"%PY%" -c "import fastapi, uvicorn, edge_tts, numpy, scipy, soundfile, imageio_ffmpeg, pyloudnorm, mcp" >nul 2>nul
if errorlevel 1 (
  echo         Installing engine dependencies - this only happens once...
  "%PY%" -m pip install --disable-pip-version-check --quiet --upgrade pip
  "%PY%" -m pip install --disable-pip-version-check --quiet -r backend\requirements.txt
  if errorlevel 1 (
    echo  Dependency installation failed. Check your internet connection and try again.
    pause
    exit /b 1
  )
)

if not exist "frontend\dist\index.html" (
  where npm >nul 2>nul
  if errorlevel 1 (
    echo  The studio interface is not built and Node.js was not found.
    echo  Install Node.js 22+ from https://nodejs.org and run this file again.
    pause
    exit /b 1
  )
  echo  [3/4] Building the studio interface - this only happens once...
  pushd frontend
  call npm install --no-audit --no-fund
  if errorlevel 1 (
    popd
    echo  Could not install the interface packages.
    pause
    exit /b 1
  )
  call npm run build
  if errorlevel 1 (
    popd
    echo  Could not build the studio interface.
    pause
    exit /b 1
  )
  popd
) else (
  echo  [3/4] Studio interface is ready.
)

echo  [4/4] Starting Auralis at http://127.0.0.1:8000
echo.
echo  Keep this window open while you use the studio. Press Ctrl+C to stop.
echo.
if not defined AURALIS_NO_BROWSER start "" /b powershell -NoProfile -ExecutionPolicy Bypass -Command "$url='http://127.0.0.1:8000/api/health'; for($i=0; $i -lt 80; $i++){ try { $r=Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 2; if($r.StatusCode -eq 200){ Start-Process 'http://127.0.0.1:8000'; break } } catch {}; Start-Sleep -Milliseconds 500 }"
"%PY%" -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
if errorlevel 1 (
  echo.
  echo  Auralis stopped unexpectedly. Is port 8000 already in use by another app?
  pause
)
endlocal
