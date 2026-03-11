"""
model_adwin.py  –  DriftLens
Pure-Python ADWIN implementation (no River dependency). Weight: 30%.
ADWIN detects when the mean of a stream shifts significantly.
"""
import math


def _adwin_detect(stream: list, delta: float = 0.002) -> bool:
    """
    Simplified ADWIN: slide a window and test for distribution change
    using a Hoeffding-bound check between two halves.
    """
    if len(stream) < 10:
        return False
    n = len(stream)
    half = n // 2
    w1 = stream[:half]
    w2 = stream[half:]
    m1, m2 = sum(w1)/len(w1), sum(w2)/len(w2)
    # Hoeffding bound on difference of means
    bound = math.sqrt(math.log(2.0 / delta) / (2 * min(len(w1), len(w2))))
    return abs(m1 - m2) > bound


def get_adwin_flag(accuracy_stream: list) -> float:
    if not accuracy_stream or len(accuracy_stream) < 5:
        return 0.0
    return 1.0 if _adwin_detect(accuracy_stream) else 0.0
