#!/usr/bin/env bash
set -e

echo "========================================================"
echo "   Natural Pause Transcriber - Unix / Mac Setup"
echo "========================================================"

if ! command -v python3 &> /dev/null; then
    echo "[ERROR] python3 could not be found. Please install Python 3.10+."
    exit 1
fi

echo "[1/2] Upgrading pip..."
python3 -m pip install --upgrade pip

echo "[2/2] Installing requirements from requirements.txt..."
python3 -m pip install -r requirements.txt

echo "========================================================"
echo "[SUCCESS] Setup complete! Run: python3 gui_app.py"
echo "========================================================"
