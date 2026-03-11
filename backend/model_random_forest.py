"""
model_random_forest.py  –  DriftLens
Supervised drift classifier (Scikit-learn RF). Weight in ensemble: 35%.
Trains on synthetic data inline – no external file required.
"""
import os, pickle, numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler

_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
MODEL_PATH  = os.path.join(_DIR, "rf_model.pkl")
SCALER_PATH = os.path.join(_DIR, "scaler.pkl")


def _generate_data(n=2000):
    rng = np.random.default_rng(42)
    h = n // 2
    Xs = np.column_stack([rng.uniform(90,350,h), rng.uniform(0.60,0.95,h),
                          rng.uniform(-0.10,0.10,h), rng.uniform(0.5,3.0,h),
                          rng.uniform(0.10,0.45,h), rng.uniform(0.7,1.3,h)])
    Xd = np.column_stack([rng.uniform(3,25,h), rng.uniform(0.15,0.45,h),
                          rng.uniform(0.20,0.65,h), rng.uniform(0.0,0.4,h),
                          rng.uniform(0.65,1.00,h), rng.uniform(5.0,20.0,h)])
    X  = np.vstack([Xs, Xd])
    y  = np.array([0]*h + [1]*h)
    return X, y


def train_and_save():
    os.makedirs(_DIR, exist_ok=True)
    X, y = _generate_data()
    sc   = StandardScaler()
    Xs   = sc.fit_transform(X)
    clf  = RandomForestClassifier(n_estimators=200, max_depth=8,
                                   min_samples_split=4, random_state=42, n_jobs=-1)
    clf.fit(Xs, y)
    with open(MODEL_PATH, "wb")  as f: pickle.dump(clf, f)
    with open(SCALER_PATH, "wb") as f: pickle.dump(sc, f)


def _load():
    if not (os.path.exists(MODEL_PATH) and os.path.exists(SCALER_PATH)):
        train_and_save()
    with open(MODEL_PATH, "rb")  as f: clf = pickle.load(f)
    with open(SCALER_PATH, "rb") as f: sc  = pickle.load(f)
    return clf, sc


def get_random_forest_score(x: np.ndarray) -> float:
    try:
        clf, sc = _load()
        return round(float(clf.predict_proba(sc.transform(x))[0][1]), 4)
    except Exception:
        return 0.0


if __name__ == "__main__":
    train_and_save()
    print("RF model trained and saved.")
