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

".venv\Scripts\python.exe" -m pip install -r requirements-build.txt
if %ERRORLEVEL% NEQ 0 exit /b %ERRORLEVEL%

".venv\Scripts\python.exe" -m PyInstaller --clean --noconfirm "AudioDownloaderMini.spec"
if %ERRORLEVEL% NEQ 0 exit /b %ERRORLEVEL%

if not exist "release" mkdir "release"
copy /Y "dist\AudioDownloaderMini.exe" "release\AudioDownloaderMini.exe" >nul
if %ERRORLEVEL% NEQ 0 exit /b %ERRORLEVEL%

copy /Y "README_COOKIES.txt" "release\README_COOKIES.txt" >nul
if %ERRORLEVEL% NEQ 0 exit /b %ERRORLEVEL%

echo.
echo Audio mini build is ready:
echo %CD%\release\AudioDownloaderMini.exe
echo %CD%\release\README_COOKIES.txt
