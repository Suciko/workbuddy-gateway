@echo off
cd /d "%~dp0"
title CodeBuddy Gateway Starter
echo ====================================================
echo Starting CodeBuddy Gateway, Proxy, and Antigravity...
echo ====================================================

echo Starting local_proxy.js on port 8000...
start "CodeBuddy-Local-Proxy" cmd /c "node local_proxy.js"

echo Starting antigravity-proxy on port 8002...
start "Antigravity-Proxy" cmd /c "cd antigravity-proxy && set PORT=8002 && node src/index.js"

echo Starting new-api.exe on port 3000...
start "New-API-Gateway" cmd /c "new-api.exe --port 3000"

echo ====================================================
echo All services have been started in separate windows!
echo - Gateway Admin Panel:     http://localhost:3000
echo - Gateway API URL:         http://localhost:3000/v1
echo - CodeBuddy Local Proxy:   http://localhost:8000
echo - Antigravity Proxy:       http://localhost:8002
echo ====================================================
pause
