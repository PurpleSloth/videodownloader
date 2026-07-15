@echo off
setlocal

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    where uv >nul 2>nul
    if not errorlevel 1 (
        uv venv
    ) else (
        python -m venv .venv
    )
)

".venv\Scripts\python.exe" -m pip install --upgrade pip
if %ERRORLEVEL% NEQ 0 exit /b %ERRORLEVEL%

".venv\Scripts\python.exe" -m pip install --upgrade -r requirements-build.txt
if %ERRORLEVEL% NEQ 0 exit /b %ERRORLEVEL%

powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\download_ffmpeg.ps1"
if %ERRORLEVEL% NEQ 0 exit /b %ERRORLEVEL%

".venv\Scripts\python.exe" -m PyInstaller --clean --noconfirm "VideoDownloaderPortable.spec"
if %ERRORLEVEL% NEQ 0 exit /b %ERRORLEVEL%

copy /Y "README_PORTABLE.txt" "dist\VideoDownloaderPortable\README_RUN.txt" >nul
if %ERRORLEVEL% NEQ 0 exit /b %ERRORLEVEL%

if not exist "release" mkdir "release"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Compress-Archive -Path 'dist\VideoDownloaderPortable' -DestinationPath 'release\VideoDownloaderPortable.zip' -Force"
if %ERRORLEVEL% NEQ 0 exit /b %ERRORLEVEL%

echo.
echo Portable build is ready:
echo %CD%\dist\VideoDownloaderPortable
echo.
echo Send this zip to another person:
echo %CD%\release\VideoDownloaderPortable.zip
