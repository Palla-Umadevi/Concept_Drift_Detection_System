"""
simulate_data.py  –  DriftLens
Generates realistic synthetic interaction data for demo purposes.
Run AFTER database.py:  python backend/simulate_data.py
"""
import sys, os, random, datetime
sys.path.insert(0, os.path.dirname(__file__))
from database import get_db, init_db


def _ts(mins_ago: int) -> str:
    return (datetime.datetime.now() - datetime.timedelta(minutes=mins_ago)).strftime("%Y-%m-%d %H:%M:%S")


def simulate_student(conn, student_id, mode="stable", n=50):
    qids = [f"Q{str(i).zfill(3)}" for i in range(1, 11)]
    opts = ["A","B","C","D"]
    for i in range(n):
        q  = random.choice(qids)
        ts = _ts((n - i) * 15)
        if mode == "stable":
            t, r, c = random.uniform(90,300), random.randint(0,3), int(random.random()<0.76)
        elif mode == "drifting":
            t, r, c = random.uniform(3,20), 0, int(random.random()<0.26)
        else:  # transition
            if i < n//2:
                t, r, c = random.uniform(90,300), random.randint(0,3), int(random.random()<0.76)
            else:
                t, r, c = random.uniform(3,20), 0, int(random.random()<0.26)
        conn.execute(
            "INSERT INTO interactions(student_id,question_id,timestamp,answer_given,time_taken_seconds,retry_count,is_correct)"
            " VALUES(?,?,?,?,?,?,?)",
            (student_id, q, ts, random.choice(opts), round(t,1), r, c)
        )
    conn.commit()
    print(f"  {student_id} [{mode}] — {n} interactions inserted")


if __name__ == "__main__":
    init_db()
    conn = get_db()
    try:
        simulate_student(conn, "S001", "drifting",   50)
        simulate_student(conn, "S002", "transition", 50)
        simulate_student(conn, "S003", "stable",     50)
        print("\nSimulation complete.")
    finally:
        conn.close()
