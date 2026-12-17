@echo off
cd /d "%~dp0"
py -3 -m pip install -r requirements.txt
if errorlevel 1 (
  echo Could not install AirDraw requirements. Install Python 3.11 or newer and try again.
  pause
  exit /b 1
)
py -3 main.py
if errorlevel 1 pause
