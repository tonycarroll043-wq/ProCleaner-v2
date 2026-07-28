@echo off
echo ============================================
echo   CleanerPro - Building standalone .exe
echo ============================================
echo.
if not exist venv\Scripts\python.exe (
    echo Virtual environment not found. Run install.bat first.
    pause
    exit /b 1
)

venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if %ERRORLEVEL% NEQ 0 (
    echo ERROR: Failed to install build dependencies.
    pause
    exit /b 1
)

venv\Scripts\pyinstaller.exe cleanerpro.spec --noconfirm
if %ERRORLEVEL% NEQ 0 (
    echo ERROR: Build failed.
    pause
    exit /b 1
)

echo.
echo Build complete: dist\CleanerPro.exe
echo.
pause
