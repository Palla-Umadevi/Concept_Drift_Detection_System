"""
drift_engine.py  –  DriftLens
Orchestrates 3-model ensemble.  Score = 0.35*RF + 0.35*IF + 0.30*ADWIN
"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))

import numpy as np
import pandas as pd

from feature_engineering      import extract_features, features_to_vector, WINDOW
from model_random_forest      import get_random_forest_score
from model_isolation_forest   import get_isolation_forest_score
from model_adwin              import get_adwin_flag

RF_W = 0.35; IF_W = 0.35; AW_W = 0.30


def label_from_score(s: float) -> str:
    return "Significant Drift" if s >= 0.70 else "Early Warning" if s >= 0.40 else "Stable"


def compute_drift(student_id: str, conn) -> dict:
    rows = conn.execute(
        "SELECT timestamp,time_taken_seconds,is_correct,retry_count "
        "FROM interactions WHERE student_id=? ORDER BY timestamp ASC",
        (student_id,)
    ).fetchall()

    if not rows:
        return _empty(student_id)

    df = pd.DataFrame(list(rows), columns=["timestamp","time_taken_seconds","is_correct","retry_count"])
    features = extract_features(df)
    if not features:
        return _empty(student_id)

    x = features_to_vector(features)
    rf_s = get_random_forest_score(x)
    if_s = _if_score(df, x)
    aw_s = get_adwin_flag(df["is_correct"].tolist())

    score = float(np.clip(RF_W*rf_s + IF_W*if_s + AW_W*aw_s, 0.0, 1.0))
    return {
        "student_id":  student_id,
        "drift_score": round(score, 4),
        "drift_label": label_from_score(score),
        "details": {
            "random_forest_score":    rf_s,
            "isolation_forest_score": if_s,
            "adwin_detected":         bool(aw_s),
            "features":               features,
        },
    }


def _if_score(df: pd.DataFrame, x: np.ndarray) -> float:
    n = len(df)
    windows = []
    step = max(1, WINDOW // 2)
    for start in range(0, n - WINDOW, step):
        f = extract_features(df.iloc[start:start+WINDOW])
        if f:
            windows.append(features_to_vector(f).flatten())
    if len(windows) < 3:
        return 0.0
    return get_isolation_forest_score(np.array(windows), x)


def _empty(student_id: str) -> dict:
    return {
        "student_id": student_id, "drift_score": 0.0, "drift_label": "Stable",
        "details": {"random_forest_score":0.0,"isolation_forest_score":0.0,
                    "adwin_detected":False,"features":None},
    }
