@echo off
title Stop CodeBuddy Proxy
echo Stopping CodeBuddy local panel service on port 8000...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8000 ^| findstr LISTENING') do (
    taskkill /f /pid %%a
)
echo.
echo Server stopped.
pause
