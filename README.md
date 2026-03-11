# DriftLens — Learning Intelligence Platform

**Concept Drift Detection System** · TechClash 2025 · Team Spark

Detects when students shift from genuine learning to guessing — using behavioural signals alone. No exam question content required.

---

## Folder Structure

```
DriftLens/
├── backend/
│   ├── api.py                    ← FastAPI REST API (all endpoints)
│   ├── database.py               ← SQLite schema + seed data
│   ├── drift_engine.py           ← 3-model ensemble orchestrator
│   ├── feature_engineering.py    ← 6 behavioural feature extractor
│   ├── model_isolation_forest.py ← Unsupervised anomaly (sklearn)
│   ├── model_random_forest.py    ← Supervised classifier (sklearn)
│   ├── model_adwin.py            ← Statistical stream detector (pure Python)
│   └── simulate_data.py          ← Synthetic demo data generator
├── frontend/
│   └── index.html                ← Single-file React dashboard
├── data/                         ← Auto-created: DB + trained models
├── scripts/
│   ├── setup.sh                  ← Linux/Mac setup script
│   └── setup.bat                 ← Windows setup script
├── requirements.txt
└── README.md
```

---

## Quick Start

### Windows (PowerShell)
```powershell
cd DriftLens
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Initialise DB + train models + seed data
python backend\database.py
python backend\model_random_forest.py
python backend\simulate_data.py

# Terminal 1 — Backend API
uvicorn backend.api:app --reload --port 8000

# Terminal 2 — Frontend
python -m http.server 5500 --directory frontend
```

### Linux / Mac
```bash
cd DriftLens
bash scripts/setup.sh

# Terminal 1
uvicorn backend.api:app --reload --port 8000

# Terminal 2
python3 -m http.server 5500 --directory frontend
```

Open `http://localhost:5500` in your browser.
API docs at `http://localhost:8000/docs`

---

## Demo Accounts

| Role       | User ID | Password   |
|------------|---------|------------|
| Instructor | INS001  | teacher123 |
| Student    | S001    | alice123   |
| Student    | S002    | bob123     |
| Student    | S003    | charlie123 |

---

## Ensemble Formula

```
Drift Score = (0.35 × RandomForest) + (0.35 × IsolationForest) + (0.30 × ADWIN)
```

| Score Range | Label             | Action                        |
|-------------|-------------------|-------------------------------|
| 0.00 – 0.39 | Stable            | Log, no alert                 |
| 0.40 – 0.69 | Early Warning     | Flag on dashboard             |
| 0.70 – 1.00 | Significant Drift | Alert instructor immediately  |

---

## Key API Endpoints

| Method | Endpoint                   | Auth     | Description              |
|--------|----------------------------|----------|--------------------------|
| POST   | /auth/login                | None     | Sign in                  |
| POST   | /auth/register             | None     | Create account           |
| GET    | /drift/class/all           | Instructor| All students' scores    |
| GET    | /drift/{student_id}        | Both     | Single student score     |
| POST   | /drift/{student_id}/run    | Both     | Compute + save score     |
| POST   | /interactions/log          | Both     | Log a quiz interaction   |
| GET    | /history/{student_id}      | Both     | Drift score history      |
| GET    | /alerts/{instructor_id}    | Instructor| All alerts              |
| GET    | /questions                 | Both     | Quiz questions           |
