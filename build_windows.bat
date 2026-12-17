@echo off
setlocal
cd /d "%~dp0"

echo Building AirDraw for Windows...
py -3 -m pip install --upgrade pip
if errorlevel 1 goto :failed
py -3 -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto :failed
py -3 -m PyInstaller --noconfirm --clean --windowed --onefile --name AirDraw main.py
if errorlevel 1 goto :failed

echo.
echo Build complete: dist\AirDraw.exe
echo You can copy that file to another Windows computer and run it.
pause
exit /b 0

:failed
echo.
echo Build failed. Install Python 3.11 or newer, then run this file again.
pause
exit /b 1
