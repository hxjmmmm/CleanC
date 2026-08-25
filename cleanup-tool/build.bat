@echo off
echo ========================================
echo   CleanC - PyInstaller Build
echo ========================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found
    echo Please install Python 3.8 or later
    pause
    exit /b 1
)

python -c "import PyInstaller" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Installing PyInstaller...
    pip install pyinstaller
    if errorlevel 1 (
        echo [ERROR] Failed to install PyInstaller
        pause
        exit /b 1
    )
)

echo [CLEAN] Removing build cache...
if exist build rmdir /s /q build 2>nul
if exist dist rmdir /s /q dist 2>nul
if exist __pycache__ rmdir /s /q __pycache__ 2>nul
for /d /r . %%d in (__pycache__) do @if exist "%%d" rmdir /s /q "%%d" 2>nul
if exist "%LOCALAPPDATA%\pyinstaller" rmdir /s /q "%LOCALAPPDATA%\pyinstaller" 2>nul

set ICON_FLAG=
echo [INFO] Generating icon...
python generate_icon.py
if errorlevel 1 goto :icon_failed
echo [INFO] Icon generated: app.ico
set ICON_FLAG=--icon=app.ico
goto :icon_done
:icon_failed
echo [WARN] Icon generation failed, building without icon
:icon_done

echo [BUILD] Building CleanC.exe...
pyinstaller --onefile --windowed --name "CleanC" --clean %ICON_FLAG% main.py

if errorlevel 1 (
    echo.
    echo [ERROR] Build failed, check errors above
) else (
    echo.
    echo ========================================
    echo   Build success!
    echo   Output: dist\CleanC.exe
    echo ========================================
)

pause