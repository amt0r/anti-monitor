@echo off
echo ============================================
echo   Anti Monitor - Build Script
echo ============================================
echo.

cd /d "%~dp0"

echo [1/4] Installing Python dependencies...
pip install -r requirements.txt --quiet 2>nul
pip install pyinstaller --quiet 2>nul
echo       Done.
echo.

if not exist "icon.ico" (
    echo [2/4] Generating application icon...
    python assets\generate_icon.py
) else (
    echo [2/4] Icon already exists, skipping.
)
echo.

echo [3/4] Building executable with PyInstaller...
echo       This may take 1-2 minutes...
pyinstaller ^
    --noconfirm ^
    --noconsole ^
    --name "Anti Monitor" ^
    --icon=icon.ico ^
    --add-data "icon.ico;." ^
    --hidden-import=pystray._win32 ^
    --hidden-import=customtkinter ^
    --collect-all customtkinter ^
    main.py

if errorlevel 1 (
    echo.
    echo [ERROR] PyInstaller build failed!
    pause
    exit /b 1
)
echo       Build successful!
echo.

echo [4/4] Checking for Inno Setup...
set ISCC=
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe

if defined ISCC (
    echo       Found Inno Setup at: "%ISCC%"
    echo       Building installer...
    "%ISCC%" installer.iss
    if errorlevel 1 (
        echo [ERROR] Inno Setup compilation failed!
        pause
        exit /b 1
    )
    echo.
    echo ============================================
    echo   SUCCESS! Installer created at:
    echo   installer_output\AntiMonitor_Setup_1.0.6.exe
    echo ============================================
) else (
    echo       Inno Setup 6 not found in standard paths.
    echo       You can run the app directly:
    echo         dist\Anti Monitor\Anti Monitor.exe
    echo ============================================
)

echo.
