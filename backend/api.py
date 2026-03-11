"""
api.py  –  DriftLens FastAPI Backend
Run:  cd DriftLens && uvicorn backend.api:app --reload --port 8000
  OR: cd DriftLens/backend && uvicorn api:app --reload --port 8000
"""
import sys, os, hashlib, datetime
sys.path.insert(0, os.path.dirname(__file__))

from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional

from database     import get_db, init_db
from drift_engine import compute_drift, label_from_score
from model_random_forest import train_and_save

app = FastAPI(title="DriftLens API", version="2.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.on_event("startup")
def on_startup():
    init_db()
    train_and_save()


# ── Auth helpers ──────────────────────────────────────────────────────────────
def _h(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()


def verify_token(x_user_id: str = Header(default=""), x_user_role: str = Header(default="")):
    if not x_user_id:
        raise HTTPException(401, "Missing X-User-Id header")
    conn = get_db()
    try:
        row = conn.execute("SELECT user_id,role FROM users WHERE user_id=?", (x_user_id,)).fetchone()
    finally:
        conn.close()
    if not row:
        raise HTTPException(401, "Unknown user")
    if x_user_role and row["role"] != x_user_role:
        raise HTTPException(403, "Role mismatch")
    return {"user_id": row["user_id"], "role": row["role"]}


def req_instructor(user=Depends(verify_token)):
    if user["role"] != "instructor":
        raise HTTPException(403, "Instructor access required")
    return user


def req_student(user=Depends(verify_token)):
    if user["role"] != "student":
        raise HTTPException(403, "Student access required")
    return user


# ── Pydantic models ───────────────────────────────────────────────────────────
class LoginReq(BaseModel):
    user_id: str
    password: str

class RegisterReq(BaseModel):
    user_id: str
    name: str
    email: str
    password: str
    role: str
    instructor_id: Optional[str] = None

class InteractionLog(BaseModel):
    student_id: str
    question_id: str
    answer_given: Optional[str] = ""
    time_taken_seconds: float
    retry_count: int
    is_correct: int


# ── Endpoints ─────────────────────────────────────────────────────────────────
@app.get("/health")
def health():
    return {"status": "ok", "version": "2.0"}


@app.post("/auth/login")
def login(body: LoginReq):
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT user_id,name,role FROM users WHERE user_id=? AND password=?",
            (body.user_id, _h(body.password))
        ).fetchone()
    finally:
        conn.close()
    if not row:
        raise HTTPException(401, "Invalid credentials")
    return {"token": row["user_id"], "user_id": row["user_id"], "name": row["name"], "role": row["role"]}


@app.post("/auth/register")
def register(body: RegisterReq):
    if body.role not in ("instructor", "student"):
        raise HTTPException(400, "Role must be instructor or student")
    conn = get_db()
    try:
        if conn.execute("SELECT 1 FROM users WHERE user_id=?", (body.user_id,)).fetchone():
            raise HTTPException(409, "User ID already exists")
        conn.execute(
            "INSERT INTO users(user_id,name,email,password,role,instructor_id) VALUES(?,?,?,?,?,?)",
            (body.user_id, body.name, body.email, _h(body.password), body.role, body.instructor_id)
        )
        conn.commit()
    finally:
        conn.close()
    return {"status": "registered", "user_id": body.user_id}


@app.get("/questions")
def get_questions(user=Depends(verify_token)):
    conn = get_db()
    try:
        rows = conn.execute("SELECT * FROM questions ORDER BY question_id").fetchall()
    finally:
        conn.close()
    return {"questions": [dict(r) for r in rows]}


@app.post("/interactions/log")
def log_interaction(body: InteractionLog, user=Depends(verify_token)):
    if user["role"] == "student" and user["user_id"] != body.student_id:
        raise HTTPException(403, "Cannot log for another student")
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO interactions(student_id,question_id,timestamp,answer_given,time_taken_seconds,retry_count,is_correct)"
            " VALUES(?,?,datetime('now'),?,?,?,?)",
            (body.student_id, body.question_id, body.answer_given,
             body.time_taken_seconds, body.retry_count, body.is_correct)
        )
        conn.commit()
    finally:
        conn.close()
    return {"status": "logged"}


@app.get("/drift/class/all")
def drift_class_all(user=Depends(req_instructor)):
    conn = get_db()
    try:
        students = conn.execute(
            "SELECT user_id,name FROM users WHERE role='student' AND instructor_id=?",
            (user["user_id"],)
        ).fetchall()
    finally:
        conn.close()
    results = []
    for s in students:
        c2 = get_db()
        try:
            r = compute_drift(s["user_id"], c2)
        finally:
            c2.close()
        r["name"] = s["name"]
        results.append(r)
        _maybe_alert(s["user_id"], user["user_id"], r["drift_score"])
    return {"students": results, "count": len(results)}


@app.get("/drift/{student_id}")
def drift_student(student_id: str, user=Depends(verify_token)):
    if user["role"] == "student" and user["user_id"] != student_id:
        raise HTTPException(403, "Cannot access another student's data")
    conn = get_db()
    try:
        result = compute_drift(student_id, conn)
    finally:
        conn.close()
    return result


@app.post("/drift/{student_id}/run")
def run_and_save(student_id: str, user=Depends(verify_token)):
    if user["role"] == "student" and user["user_id"] != student_id:
        raise HTTPException(403, "Cannot run for another student")
    conn = get_db()
    try:
        r = compute_drift(student_id, conn)
        f = r["details"].get("features") or {}
        conn.execute(
            "INSERT INTO drift_scores(student_id,drift_score,drift_label,"
            "isolation_forest_score,random_forest_score,adwin_detected,"
            "avg_time_recent,accuracy_recent,accuracy_drop,answer_entropy,time_ratio,retry_rate_recent)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (student_id, r["drift_score"], r["drift_label"],
             r["details"]["isolation_forest_score"], r["details"]["random_forest_score"],
             1 if r["details"]["adwin_detected"] else 0,
             f.get("avg_time_recent",0), f.get("accuracy_recent",0),
             f.get("accuracy_drop",0),  f.get("answer_entropy",0),
             f.get("time_ratio",1),     f.get("retry_rate_recent",0))
        )
        conn.commit()
    finally:
        conn.close()
    _maybe_alert(student_id, None, r["drift_score"])
    return r


@app.get("/history/{student_id}")
def history(student_id: str, user=Depends(verify_token)):
    if user["role"] == "student" and user["user_id"] != student_id:
        raise HTTPException(403, "Cannot access another student's history")
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT calculated_at,drift_score,drift_label,isolation_forest_score,random_forest_score,adwin_detected"
            " FROM drift_scores WHERE student_id=? ORDER BY calculated_at ASC",
            (student_id,)
        ).fetchall()
    finally:
        conn.close()
    return {"student_id": student_id, "history": [dict(r) for r in rows]}


@app.get("/alerts/{instructor_id}")
def get_alerts(instructor_id: str, user=Depends(req_instructor)):
    if user["user_id"] != instructor_id:
        raise HTTPException(403, "Cannot access another instructor's alerts")
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT a.*,u.name as student_name FROM alerts a"
            " JOIN users u ON u.user_id=a.student_id"
            " WHERE a.instructor_id=? ORDER BY a.triggered_at DESC LIMIT 100",
            (instructor_id,)
        ).fetchall()
    finally:
        conn.close()
    return {"alerts": [dict(r) for r in rows]}


@app.get("/instructor/students")
def instructor_students(user=Depends(req_instructor)):
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT user_id,name,email FROM users WHERE role='student' AND instructor_id=?",
            (user["user_id"],)
        ).fetchall()
    finally:
        conn.close()
    return {"students": [dict(r) for r in rows]}


# ── Alert helper ──────────────────────────────────────────────────────────────
def _maybe_alert(student_id: str, instructor_id, score: float):
    if score < 0.70:
        return
    conn = get_db()
    try:
        if not instructor_id:
            row = conn.execute("SELECT instructor_id FROM users WHERE user_id=?", (student_id,)).fetchone()
            instructor_id = row["instructor_id"] if row else None
        if not instructor_id:
            return
        if conn.execute(
            "SELECT 1 FROM alerts WHERE student_id=? AND instructor_id=? AND triggered_at > datetime('now','-1 hour')",
            (student_id, instructor_id)
        ).fetchone():
            return
        msg = f"{student_id} has significant concept drift (score {score:.3f}). Immediate intervention recommended."
        conn.execute(
            "INSERT INTO alerts(student_id,instructor_id,drift_score,message) VALUES(?,?,?,?)",
            (student_id, instructor_id, score, msg)
        )
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api:app", host="0.0.0.0", port=8000, reload=True)
