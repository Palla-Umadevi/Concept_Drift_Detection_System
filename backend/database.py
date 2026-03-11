"""
database.py  –  DriftLens
All table creation, WAL mode, FK enforcement and demo seed data.
Run directly:  python backend/database.py
"""
import hashlib, os, sqlite3

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "driftlens.db")


def get_db() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def init_db() -> None:
    conn = get_db()
    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                user_id       TEXT PRIMARY KEY,
                name          TEXT NOT NULL,
                email         TEXT NOT NULL,
                password      TEXT NOT NULL,
                role          TEXT NOT NULL CHECK(role IN ('instructor','student')),
                instructor_id TEXT,
                created_at    TEXT DEFAULT (datetime('now'))
            );
            CREATE TABLE IF NOT EXISTS questions (
                question_id TEXT PRIMARY KEY,
                topic       TEXT NOT NULL,
                difficulty  INTEGER DEFAULT 2,
                text        TEXT NOT NULL,
                option_a    TEXT NOT NULL,
                option_b    TEXT NOT NULL,
                option_c    TEXT NOT NULL,
                option_d    TEXT NOT NULL,
                correct_idx INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS interactions (
                id                 INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id         TEXT NOT NULL,
                question_id        TEXT NOT NULL,
                timestamp          TEXT DEFAULT (datetime('now')),
                answer_given       TEXT,
                time_taken_seconds REAL NOT NULL DEFAULT 0,
                retry_count        INTEGER NOT NULL DEFAULT 0,
                is_correct         INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY(student_id) REFERENCES users(user_id)
            );
            CREATE TABLE IF NOT EXISTS drift_scores (
                id                     INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id             TEXT NOT NULL,
                calculated_at          TEXT DEFAULT (datetime('now')),
                drift_score            REAL NOT NULL,
                drift_label            TEXT NOT NULL,
                isolation_forest_score REAL DEFAULT 0,
                random_forest_score    REAL DEFAULT 0,
                adwin_detected         INTEGER DEFAULT 0,
                avg_time_recent        REAL DEFAULT 0,
                accuracy_recent        REAL DEFAULT 0,
                accuracy_drop          REAL DEFAULT 0,
                answer_entropy         REAL DEFAULT 0,
                time_ratio             REAL DEFAULT 1,
                retry_rate_recent      REAL DEFAULT 0,
                FOREIGN KEY(student_id) REFERENCES users(user_id)
            );
            CREATE TABLE IF NOT EXISTS alerts (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id    TEXT NOT NULL,
                instructor_id TEXT NOT NULL,
                drift_score   REAL NOT NULL,
                message       TEXT NOT NULL,
                triggered_at  TEXT DEFAULT (datetime('now')),
                FOREIGN KEY(student_id)    REFERENCES users(user_id),
                FOREIGN KEY(instructor_id) REFERENCES users(user_id)
            );
        """)
        conn.commit()
        _seed(conn)
    finally:
        conn.close()


def _h(pw):
    return hashlib.sha256(pw.encode()).hexdigest()


def _seed(conn):
    users = [
        ("INS001","Dr. Smith","smith@edu.com",_h("teacher123"),"instructor",None),
        ("S001","Alice","alice@edu.com",_h("alice123"),"student","INS001"),
        ("S002","Bob","bob@edu.com",_h("bob123"),"student","INS001"),
        ("S003","Charlie","charlie@edu.com",_h("charlie123"),"student","INS001"),
    ]
    for u in users:
        conn.execute("INSERT OR IGNORE INTO users(user_id,name,email,password,role,instructor_id) VALUES(?,?,?,?,?,?)", u)
    questions = [
        ("Q001","Arrays",2,"What is the time complexity of accessing an array element by index?","O(n)","O(log n)","O(1)","O(n^2)",2),
        ("Q002","Arrays",2,"Which dynamic-array operation has amortised O(1)?","Insert at 0","Delete middle","Append at end","Search value",2),
        ("Q003","Recursion",2,"What happens with no base case in recursion?","Returns None","Runs once","Stack overflow","Skips",2),
        ("Q004","Recursion",3,"Fibonacci(n) naive recursion time complexity?","O(n)","O(n log n)","O(2^n)","O(n^2)",2),
        ("Q005","Dynamic Programming",3,"What does DP primarily exploit?","Greedy choice","Overlapping subproblems","Divide only","Random sampling",1),
        ("Q006","Dynamic Programming",3,"0/1 Knapsack DP time complexity?","O(n)","O(n log n)","O(n*W)","O(2^n)",2),
        ("Q007","Trees",2,"Where is the smallest element in a BST?","Root","Right-most leaf","Left-most leaf","Random leaf",2),
        ("Q008","Trees",3,"Height of balanced BST with 7 nodes?","7","4","3","2",2),
        ("Q009","Graphs",2,"Shortest path in unweighted graph?","DFS","BFS","Dijkstra","Prim",1),
        ("Q010","Graphs",3,"What makes Dijkstra efficient?","Stack","Queue","Min-Heap","Hash Table",2),
    ]
    for q in questions:
        conn.execute("INSERT OR IGNORE INTO questions(question_id,topic,difficulty,text,option_a,option_b,option_c,option_d,correct_idx) VALUES(?,?,?,?,?,?,?,?,?)", q)
    conn.commit()


if __name__ == "__main__":
    init_db()
    print("DB ready at:", DB_PATH)
