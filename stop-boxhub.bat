@echo off
chcp 65001 >nul 2>&1
echo ========================================
echo   Box Hub - 停止
echo ========================================
echo.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\windows\stop-boxhub.ps1" %*
echo.
pause
