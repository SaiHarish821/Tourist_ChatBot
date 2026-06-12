@echo off
echo ========================================
echo   TravelMind AI Tourist Chatbot
echo ========================================

if not exist ".env" (
    echo [SETUP] .env not found. Copying from .env.example...
    copy .env.example .env
    echo [ACTION] Please edit .env with your API keys, then re-run this script.
    pause
    exit /b 1
)

if not exist "venv" (
    echo [SETUP] Creating Python virtual environment...
    python -m venv venv
)

echo [SETUP] Activating virtual environment...
call venv\Scripts\activate.bat

echo [SETUP] Installing dependencies...
pip install -r requirements.txt --quiet

echo [START] Launching TravelMind AI on http://localhost:8000
echo [INFO]  Press Ctrl+C to stop.
echo.
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
