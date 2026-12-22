@echo off
cd /d "%~dp0"
py -3 -m wfc
if errorlevel 1 (
  echo.
  echo Could not start. Python 3.9+ with tkinter is required: https://www.python.org/downloads/
  pause
)
