@echo off
REM Starts the CyberSentinel API on http://localhost:8000  (docs at /docs)
if exist venv\Scripts\activate.bat call venv\Scripts\activate.bat
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
