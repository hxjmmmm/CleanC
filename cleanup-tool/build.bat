@echo off
chcp 65001 >nul
echo ========================================
echo   C盘清理工具 - PyInstaller 打包
echo ========================================
echo.

:: 检查 Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [错误] 未找到 Python，请先安装 Python 3.8+
    pause
    exit /b 1
)

:: 检查 PyInstaller
python -c "import PyInstaller" >nul 2>&1
if %errorlevel% neq 0 (
    echo [安装] 正在安装 PyInstaller...
    pip install pyinstaller
    if %errorlevel% neq 0 (
        echo [错误] PyInstaller 安装失败
        pause
        exit /b 1
    )
)

echo [打包] 正在构建 CleanC.exe...
pyinstaller --onefile --windowed --name "CleanC" --clean main.py

if %errorlevel% equ 0 (
    echo.
    echo ========================================
    echo   打包成功！
    echo   输出: dist\CleanC.exe
    echo ========================================
) else (
    echo.
    echo [错误] 打包失败，请检查上方错误信息
)

pause