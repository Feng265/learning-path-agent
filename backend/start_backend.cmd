@echo off
setlocal
cd /d "%~dp0"
"%~dp0venv\Scripts\python.exe" -m uvicorn api_app:app --reload --host 127.0.0.1 --port 8000
