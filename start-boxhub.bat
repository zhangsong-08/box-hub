@echo off
chcp 65001 >nul 2>&1
echo ========================================
echo   Box Hub - 启动
echo ========================================
echo.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\windows\start-boxhub.ps1" %*
if errorlevel 1 (
    echo.
    echo [错误] 启动失败，请检查上方日志。
    pause
)
