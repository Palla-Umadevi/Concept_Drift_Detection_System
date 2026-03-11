@echo off
echo === DriftLens Setup (Windows) ===
echo.
echo [1/4] Creating virtual environment...
python -m venv venv
call venv\Scripts\activate.bat

echo [2/4] Installing dependencies...
pip install -r requirements.txt

echo [3/4] Initialising database and training models...
python backend\database.py
python backend\model_random_forest.py
python backend\simulate_data.py

echo [4/4] Done!
echo.
echo To start the backend:   uvicorn backend.api:app --reload --port 8000
echo To start the frontend:  python -m http.server 5500 --directory frontend
echo Then open:              http://localhost:5500
echo.
pause
