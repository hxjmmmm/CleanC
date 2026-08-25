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

echo [BUILD] Building CleanC.exe...
pyinstaller --onefile --windowed --name "CleanC" --clean main.py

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