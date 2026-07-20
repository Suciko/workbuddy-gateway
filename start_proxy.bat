@echo off
title CodeBuddy Local Panel
cd /d "%~dp0"

set "DASHBOARD_URL=http://127.0.0.1:8000/checkin-dashboard"

where node >nul 2>nul
if errorlevel 1 (
    echo Node.js was not found. Please install Node.js or add it to PATH.
    pause
    exit /b 1
)

netstat -aon | findstr ":8000" | findstr "LISTENING" >nul
if errorlevel 1 (
    echo Starting CodeBuddy local panel service...
    start /min "CodeBuddy Local Proxy" node local_proxy.js
) else (
    echo CodeBuddy local panel service is already running.
)

echo Waiting for local panel...
for /l %%i in (1,1,20) do (
    powershell -NoProfile -ExecutionPolicy Bypass -Command "try { $r = Invoke-WebRequest -UseBasicParsing '%DASHBOARD_URL%' -TimeoutSec 1; if ($r.StatusCode -eq 200) { exit 0 } } catch { exit 1 }" >nul 2>nul
    if not errorlevel 1 goto ready
    timeout /t 1 >nul
)

:ready
if /i not "%~1"=="--no-browser" (
    echo Opening %DASHBOARD_URL%
    start "" "%DASHBOARD_URL%"
) else (
    echo Browser opening skipped.
)
echo.
echo Local panel is ready: %DASHBOARD_URL%
echo You can close this window. The service window is running minimized.
if /i not "%~1"=="--no-browser" pause
