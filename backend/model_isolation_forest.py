"""
model_isolation_forest.py  –  DriftLens
Uses sklearn IsolationForest (no pyod dependency). Weight: 35%.
"""
import numpy as np
from sklearn.ensemble import IsolationForest


def get_isolation_forest_score(X_history: np.ndarray, x_current: np.ndarray) -> float:
    if X_history is None or len(X_history) < 5:
        return 0.0
    try:
        m = IsolationForest(n_estimators=100, contamination=0.1, random_state=42)
        m.fit(X_history)
        # decision_function: negative = anomalous, positive = normal
        raw = float(m.decision_function(x_current)[0])
        # normalise: raw typically in [-0.5, 0.5]; flip so anomalous -> high score
        score = float(np.clip(0.5 - raw, 0.0, 1.0))
        return round(score, 4)
    except Exception:
        return 0.0
