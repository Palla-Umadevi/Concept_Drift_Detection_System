"""
feature_engineering.py  –  DriftLens
Extracts 6 vectorised behavioural features from interaction history.
"""
import numpy as np
import pandas as pd
from typing import Optional

WINDOW = 10


def _entropy(s: pd.Series) -> float:
    v = s.dropna()
    if len(v) < 2:
        return 0.0
    c = v.value_counts(normalize=True)
    return float(np.clip(-np.sum(c * np.log2(c + 1e-10)), 0.0, 1.0))


def extract_features(df: pd.DataFrame) -> Optional[dict]:
    if df is None or len(df) < WINDOW:
        return None
    df = df.sort_values("timestamp").reset_index(drop=True)
    recent = df.tail(WINDOW)
    hist   = df.iloc[:-WINDOW] if len(df) > WINDOW else df.head(WINDOW)

    avg_time_r  = float(recent["time_taken_seconds"].mean())
    acc_r       = float(recent["is_correct"].mean())
    acc_h       = float(hist["is_correct"].mean()) if len(hist) > 0 else acc_r
    acc_drop    = float(acc_h - acc_r)
    retry_r     = float(recent["retry_count"].mean())
    entropy     = _entropy(recent["is_correct"])
    avg_time_h  = float(hist["time_taken_seconds"].mean()) if len(hist) > 0 else avg_time_r
    time_ratio  = float(avg_time_r / (avg_time_h + 1e-6))

    return {
        "avg_time_recent":   round(avg_time_r, 2),
        "accuracy_recent":   round(acc_r, 4),
        "accuracy_drop":     round(acc_drop, 4),
        "retry_rate_recent": round(retry_r, 4),
        "answer_entropy":    round(entropy, 4),
        "time_ratio":        round(time_ratio, 4),
    }


def features_to_vector(f: dict) -> np.ndarray:
    return np.array([
        f["avg_time_recent"], f["accuracy_recent"], f["accuracy_drop"],
        f["retry_rate_recent"], f["answer_entropy"], f["time_ratio"],
    ], dtype=float).reshape(1, -1)
