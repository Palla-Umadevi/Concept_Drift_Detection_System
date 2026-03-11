@echo off
echo.
echo  ===================================
echo   DriftLens — One-Click Setup
echo  ===================================
echo.

cd /d %~dp0

echo [1/5] Creating virtual environment...
python -m venv venv
if errorlevel 1 (echo ERROR: Python not found. Install Python 3.9+ first. & pause & exit /b 1)

echo [2/5] Activating virtual environment...
call venv\Scripts\activate.bat

echo [3/5] Installing dependencies...
pip install -r requirements.txt --quiet
if errorlevel 1 (echo ERROR: pip install failed. & pause & exit /b 1)

echo [4/5] Initialising database...
cd backend
python database.py
if errorlevel 1 (echo ERROR: database.py failed. & pause & exit /b 1)

echo [5/5] Generating simulation data...
python simulate_data.py
if errorlevel 1 (echo WARNING: simulate_data.py had an issue, continuing...)

cd ..
echo.
echo  ===================================
echo   Setup complete!
echo  ===================================
echo.
echo  To run DriftLens, open TWO terminals:
echo.
echo  Terminal 1 (Backend API):
echo    cd backend
echo    uvicorn api:app --reload --port 8000
echo.
echo  Terminal 2 (Frontend):
echo    cd frontend
echo    python -m http.server 5500
echo.
echo  Then open: http://localhost:5500/index.html
echo.
echo  API docs:  http://localhost:8000/docs
echo.
pause
