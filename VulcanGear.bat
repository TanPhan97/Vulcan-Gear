@echo off
rem ==========================================================================
rem  Vulcan Gear - gears for SOLIDWORKS (desktop window)
rem    VulcanGear.bat           run (no console)
rem    VulcanGear.bat /build    rebuild the UI first
rem    VulcanGear.bat /debug    run with console log + DevTools (F12)
rem  First run: uv sync + npm build. Log: .cache\logs\desktop.log
rem ==========================================================================
setlocal
cd /d "%~dp0"
title Vulcan Gear

where uv >nul 2>nul
if errorlevel 1 (
    echo [Vulcan Gear] uv not found. Install: powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 ^| iex"
    pause
    exit /b 1
)
uv sync --inexact --quiet
if errorlevel 1 (
    echo [Vulcan Gear] uv sync failed.
    pause
    exit /b 1
)

if /i "%~1"=="/build" goto build
if not exist "frontend\dist\index.html" goto build
goto run

:build
where npm >nul 2>nul
if errorlevel 1 (
    echo [Vulcan Gear] Node.js ^>= 22 is required to build the UI: https://nodejs.org
    pause
    exit /b 1
)
pushd frontend
if not exist "node_modules" call npm install --no-fund --no-audit
if errorlevel 1 goto build_fail
call npm run build
if errorlevel 1 goto build_fail
popd
goto run

:build_fail
popd
echo [Vulcan Gear] UI build failed.
pause
exit /b 1

:run
if /i "%~1"=="/debug" (
    ".venv\Scripts\python.exe" -m vulcan_gear desktop --debug
    pause
    exit /b 0
)
start "" ".venv\Scripts\pythonw.exe" -m vulcan_gear desktop
exit /b 0
