#!/bin/bash
echo "=== DriftLens Setup (Linux/Mac) ==="

echo "[1/4] Creating virtual environment..."
python3 -m venv venv
source venv/bin/activate

echo "[2/4] Installing dependencies..."
pip install -r requirements.txt

echo "[3/4] Initialising database and training models..."
python backend/database.py
python backend/model_random_forest.py
python backend/simulate_data.py

echo "[4/4] Done!"
echo ""
echo "To start the backend:   uvicorn backend.api:app --reload --port 8000"
echo "To start the frontend:  python -m http.server 5500 --directory frontend"
echo "Then open:              http://localhost:5500"
