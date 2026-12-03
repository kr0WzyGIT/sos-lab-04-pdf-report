@echo off
setlocal
cd /d "%~dp0"
set "PYTHON_CMD=python"
if exist ".venv\Scripts\python.exe" set "PYTHON_CMD=.venv\Scripts\python.exe"
echo Swagger UI: http://127.0.0.1:8081/docs
"%PYTHON_CMD%" run.py
if errorlevel 1 pause
