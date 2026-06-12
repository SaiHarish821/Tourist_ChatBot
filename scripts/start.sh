#!/usr/bin/env bash
set -e

echo "========================================"
echo "  TravelMind AI Tourist Chatbot"
echo "========================================"

# Project root (parent of scripts/)
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# Copy .env if missing
if [ ! -f ".env" ]; then
  echo "[SETUP] .env not found. Copying from .env.example..."
  cp .env.example .env
  echo "[ACTION] Edit .env with your API keys, then re-run this script."
  exit 1
fi

# Create venv if missing
if [ ! -d "venv" ]; then
  echo "[SETUP] Creating Python virtual environment..."
  python3 -m venv venv
fi

echo "[SETUP] Activating virtual environment..."
source venv/bin/activate

echo "[SETUP] Installing dependencies..."
pip install -r requirements.txt --quiet

echo ""
echo "[START] Launching TravelMind AI at http://localhost:8000"
echo "[INFO]  Press Ctrl+C to stop."
echo ""
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
