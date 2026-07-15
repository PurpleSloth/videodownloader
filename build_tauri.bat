@echo off
setlocal
cd /d "%~dp0"

echo [1/3] Preparing runtime dependencies...
powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\download_tauri_dependencies.ps1"
if errorlevel 1 goto :error

echo [2/3] Installing frontend dependencies...
call npm install
if errorlevel 1 goto :error

echo [3/3] Building NSIS installer...
call npm run tauri build
if errorlevel 1 goto :error

echo.
echo Installer is ready in src-tauri\target\release\bundle\nsis
exit /b 0

:error
echo.
echo Build failed.
exit /b 1
