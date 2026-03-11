"""
server.py — Pure Python HTTP API server for DriftLens.
No FastAPI, no Flask — uses only stdlib http.server.
Run: python server.py
"""

import json
import hashlib
import datetime
import logging
import os
import sys
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

sys.path.insert(0, os.path.dirname(__file__))
from database import get_db, init_db, seed_demo_users
from features import extract_features
from drift_engine import compute_drift

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
)
logger = logging.getLogger(__name__)

PORT = 8000
_lock = threading.Lock()   # protect writes


# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────

def _hash(pwd: str) -> str:
    return hashlib.sha256(pwd.encode()).hexdigest()


def _now() -> str:
    return datetime.datetime.utcnow().isoformat()


def _json(data) -> bytes:
    return json.dumps(data, default=str).encode()


def _error(msg: str, code: int = 400) -> tuple:
    return {"error": msg}, code


def _get_interactions(student_id: str):
    conn = get_db()
    try:
        rows = conn.execute("""
            SELECT * FROM interactions
            WHERE student_id = ?
            ORDER BY timestamp ASC
        """, (student_id,)).fetchall()
        return rows
    finally:
        conn.close()


def _save_drift(student_id: str, result: dict):
    """Persist drift score and create alert if needed."""
    conn = get_db()
    try:
        f = result.get("features", {})
        conn.execute("""
            INSERT INTO drift_scores
              (student_id, drift_score, drift_label, if_score, rf_score,
               adwin_flag, avg_time, accuracy, entropy, calculated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?)
        """, (
            student_id,
            result["drift_score"],
            result["drift_label"],
            result.get("if_score"),
            result.get("rf_score"),
            result.get("adwin_flag"),
            f.get("avg_time_recent"),
            f.get("accuracy_recent"),
            f.get("answer_entropy"),
            _now(),
        ))

        if result["drift_score"] >= 0.70:
            # find instructor
            row = conn.execute(
                "SELECT instructor_id FROM users WHERE user_id=?",
                (student_id,)
            ).fetchone()
            ins_id = row["instructor_id"] if row else "INS001"
            msg = (f"{student_id} has significant drift "
                   f"({result['drift_score']:.3f}). "
                   f"Immediate intervention recommended.")
            conn.execute("""
                INSERT INTO alerts
                  (student_id, instructor_id, drift_score, message, triggered_at)
                VALUES (?,?,?,?,?)
            """, (student_id, ins_id, result["drift_score"], msg, _now()))

        conn.commit()
    finally:
        conn.close()


def _compute_and_save(student_id: str) -> dict:
    """Fetch interactions, compute drift, save, return result."""
    rows = _get_interactions(student_id)
    features = extract_features(rows)
    correctness = [int(r["is_correct"]) for r in rows]
    result = compute_drift(features, correctness)

    # get student name
    conn = get_db()
    try:
        u = conn.execute(
            "SELECT name FROM users WHERE user_id=?", (student_id,)
        ).fetchone()
        result["student_id"] = student_id
        result["student_name"] = u["name"] if u else student_id
    finally:
        conn.close()

    with _lock:
        _save_drift(student_id, result)

    return result


# ─────────────────────────────────────────────
# REQUEST HANDLER
# ─────────────────────────────────────────────

class Handler(BaseHTTPRequestHandler):

    def log_message(self, format, *args):  # silence default logging
        logger.debug("HTTP %s %s", self.command, self.path)

    # ── CORS headers ──
    def _send_cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods",
                         "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers",
                         "Content-Type, X-User-Id, X-User-Role")

    def do_OPTIONS(self):
        self.send_response(200)
        self._send_cors()
        self.end_headers()

    def _respond(self, data, code: int = 200):
        body = _json(data)
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self._send_cors()
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw)
        except Exception:
            return {}

    def _user_id(self) -> str:
        return self.headers.get("X-User-Id", "")

    def _role(self) -> str:
        return self.headers.get("X-User-Role", "")

    # ── ROUTE DISPATCH ──
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")
        qs = parse_qs(parsed.query)

        try:
            if path == "/health":
                self._respond({"status": "ok", "time": _now()})

            elif path == "/drift/class/all":
                self._route_class_all()

            elif path.startswith("/drift/"):
                sid = path.split("/drift/")[1]
                self._route_drift(sid)

            elif path.startswith("/history/"):
                sid = path.split("/history/")[1]
                self._route_history(sid)

            elif path.startswith("/alerts/"):
                ins = path.split("/alerts/")[1]
                self._route_alerts(ins)

            elif path == "/students":
                self._route_students()

            elif path == "/questions":
                self._route_questions()

            else:
                self._respond({"error": "not found"}, 404)

        except Exception as e:
            logger.exception("GET error: %s", e)
            self._respond({"error": str(e)}, 500)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")

        try:
            if path == "/auth/login":
                self._route_login()
            elif path == "/auth/register":
                self._route_register()
            elif path == "/interactions/log":
                self._route_log_interaction()
            elif path == "/drift/compute":
                self._route_compute()
            else:
                self._respond({"error": "not found"}, 404)

        except Exception as e:
            logger.exception("POST error: %s", e)
            self._respond({"error": str(e)}, 500)

    # ── ROUTES ──

    def _route_login(self):
        body = self._read_body()
        uid = body.get("user_id", "").strip()
        pwd = body.get("password", "")
        if not uid or not pwd:
            self._respond({"error": "user_id and password required"}, 400)
            return

        conn = get_db()
        try:
            row = conn.execute(
                "SELECT * FROM users WHERE user_id=?", (uid,)
            ).fetchone()
        finally:
            conn.close()

        if not row or row["password"] != _hash(pwd):
            self._respond({"error": "Invalid credentials"}, 401)
            return

        self._respond({
            "user_id":      row["user_id"],
            "name":         row["name"],
            "role":         row["role"],
            "instructor_id":row["instructor_id"],
            "token":        row["user_id"],
        })

    def _route_register(self):
        body = self._read_body()
        uid   = body.get("user_id", "").strip()
        name  = body.get("name", "").strip()
        email = body.get("email", "").strip()
        pwd   = body.get("password", "")
        role  = body.get("role", "student")
        ins   = body.get("instructor_id")

        if not all([uid, name, email, pwd]):
            self._respond({"error": "All fields required"}, 400)
            return
        if role not in ("instructor", "student"):
            self._respond({"error": "Invalid role"}, 400)
            return
        if len(pwd) < 8:
            self._respond({"error": "Password must be ≥ 8 characters"}, 400)
            return

        conn = get_db()
        try:
            existing = conn.execute(
                "SELECT user_id FROM users WHERE user_id=?", (uid,)
            ).fetchone()
            if existing:
                self._respond({"error": "User ID already exists"}, 409)
                return
            conn.execute("""
                INSERT INTO users
                  (user_id, name, email, password, role, instructor_id, created_at)
                VALUES (?,?,?,?,?,?,?)
            """, (uid, name, email, _hash(pwd), role, ins, _now()))
            conn.commit()
        finally:
            conn.close()

        self._respond({"status": "registered", "user_id": uid})

    def _route_drift(self, student_id: str):
        uid = self._user_id()
        role = self._role()
        if role == "student" and uid != student_id:
            self._respond({"error": "Forbidden"}, 403)
            return
        result = _compute_and_save(student_id)
        self._respond(result)

    def _route_class_all(self):
        if self._role() != "instructor":
            self._respond({"error": "Forbidden"}, 403)
            return
        conn = get_db()
        try:
            students = conn.execute(
                "SELECT user_id FROM users WHERE role='student'"
            ).fetchall()
        finally:
            conn.close()

        results = []
        for s in students:
            results.append(_compute_and_save(s["user_id"]))
        self._respond({"students": results})

    def _route_history(self, student_id: str):
        uid = self._user_id()
        role = self._role()
        if role == "student" and uid != student_id:
            self._respond({"error": "Forbidden"}, 403)
            return
        conn = get_db()
        try:
            rows = conn.execute("""
                SELECT drift_score, drift_label, avg_time, accuracy,
                       entropy, calculated_at
                FROM drift_scores
                WHERE student_id=?
                ORDER BY calculated_at ASC
                LIMIT 60
            """, (student_id,)).fetchall()
            history = [dict(r) for r in rows]
        finally:
            conn.close()
        self._respond({"student_id": student_id, "history": history})

    def _route_alerts(self, instructor_id: str):
        if self._role() != "instructor":
            self._respond({"error": "Forbidden"}, 403)
            return
        conn = get_db()
        try:
            rows = conn.execute("""
                SELECT * FROM alerts
                WHERE instructor_id=?
                ORDER BY triggered_at DESC
                LIMIT 100
            """, (instructor_id,)).fetchall()
            alerts = [dict(r) for r in rows]
        finally:
            conn.close()
        self._respond({"alerts": alerts})

    def _route_students(self):
        if self._role() != "instructor":
            self._respond({"error": "Forbidden"}, 403)
            return
        conn = get_db()
        try:
            rows = conn.execute("""
                SELECT user_id, name, email FROM users WHERE role='student'
            """).fetchall()
            students = [dict(r) for r in rows]
        finally:
            conn.close()
        self._respond({"students": students})

    def _route_log_interaction(self):
        body = self._read_body()
        required = ["student_id", "question_id", "time_taken_secs", "is_correct"]
        for field in required:
            if field not in body:
                self._respond({"error": f"Missing field: {field}"}, 400)
                return

        conn = get_db()
        try:
            conn.execute("""
                INSERT INTO interactions
                  (student_id, question_id, answer_given, time_taken_secs,
                   retry_count, is_correct, timestamp)
                VALUES (?,?,?,?,?,?,?)
            """, (
                body["student_id"],
                body["question_id"],
                body.get("answer_given", ""),
                float(body["time_taken_secs"]),
                int(body.get("retry_count", 0)),
                int(body["is_correct"]),
                _now(),
            ))
            conn.commit()
        finally:
            conn.close()

        self._respond({"status": "logged"})

    def _route_compute(self):
        body = self._read_body()
        sid = body.get("student_id", self._user_id())
        if not sid:
            self._respond({"error": "student_id required"}, 400)
            return
        result = _compute_and_save(sid)
        self._respond(result)

    def _route_questions(self):
        questions = [
            {"id": "Q001", "topic": "Arrays",
             "text": "What is the time complexity of accessing an element in an array by index?",
             "options": ["O(n)", "O(log n)", "O(1)", "O(n²)"], "correct": 2},
            {"id": "Q002", "topic": "Arrays",
             "text": "Which operation is O(n) in a dynamic array?",
             "options": ["Access", "Insert at end (amortised)", "Insert at beginning", "Length check"],
             "correct": 2},
            {"id": "Q003", "topic": "Recursion",
             "text": "What happens if a recursive function has no base case?",
             "options": ["Runs once", "Returns null", "Infinite recursion / stack overflow", "Skips execution"],
             "correct": 2},
            {"id": "Q004", "topic": "Recursion",
             "text": "Which traversal naturally uses recursion on a binary tree?",
             "options": ["Level order", "Inorder", "BFS", "Dijkstra's"],
             "correct": 1},
            {"id": "Q005", "topic": "Dynamic Programming",
             "text": "Dynamic Programming primarily exploits which property?",
             "options": ["Greedy choice", "Overlapping subproblems", "Divide only", "Random sampling"],
             "correct": 1},
            {"id": "Q006", "topic": "Dynamic Programming",
             "text": "What is the DP time complexity of the 0/1 Knapsack problem (n items, W capacity)?",
             "options": ["O(n)", "O(n log n)", "O(nW)", "O(2ⁿ)"],
             "correct": 2},
            {"id": "Q007", "topic": "Trees",
             "text": "In a Binary Search Tree, where is the smallest element always found?",
             "options": ["Root", "Rightmost node", "Leftmost node", "Any leaf"],
             "correct": 2},
            {"id": "Q008", "topic": "Trees",
             "text": "What is the height of a balanced BST with n nodes?",
             "options": ["O(n)", "O(log n)", "O(n²)", "O(1)"],
             "correct": 1},
            {"id": "Q009", "topic": "Graphs",
             "text": "Which algorithm finds the shortest path in an unweighted graph?",
             "options": ["DFS", "BFS", "Dijkstra", "Prim's"],
             "correct": 1},
            {"id": "Q010", "topic": "Graphs",
             "text": "What data structure does BFS use internally?",
             "options": ["Stack", "Priority queue", "Queue", "Heap"],
             "correct": 2},
        ]
        self._respond({"questions": questions})


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

def run():
    init_db()
    seed_demo_users()
    logger.info("DriftLens API starting on http://localhost:%d", PORT)
    logger.info("Docs: GET /health  POST /auth/login  GET /drift/class/all")

    server = HTTPServer(("", PORT), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("Server stopped.")


if __name__ == "__main__":
    run()
