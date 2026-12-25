"""Evening out what the rays found."""
import numpy as np


def smooth(f, a, n, times=2):
    """Evens out the tracing's grain along the surface."""
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    c = np.bincount(e.ravel(), minlength=n).astype(np.float32)[:, None] + 1
    for _ in range(times):
        s = a.copy()
        for k in range(a.shape[1]):
            s[:, k] += np.bincount(e[:, 0], a[e[:, 1], k], n) + np.bincount(e[:, 1], a[e[:, 0], k], n)
        a = s / c
    return a
