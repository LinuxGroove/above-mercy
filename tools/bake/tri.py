"""Triangles small enough to hold light at their corners."""
import numpy as np


def cut(v, uv, longest):
    """Halve the longest edges until none is longer than `longest`."""
    v, uv = v.copy(), uv.copy()
    for _ in range(24):
        e = np.linalg.norm(v - np.roll(v, -1, 1), axis=2)
        k = e.argmax(1)
        big = e.max(1) > longest
        if not big.any():
            break
        keep, kuv = v[~big], uv[~big]
        q, quv, kb = v[big], uv[big], k[big]
        i = np.arange(len(q))
        a, b, c = q[i, kb], q[i, (kb + 1) % 3], q[i, (kb + 2) % 3]
        ua, ub, uc = quv[i, kb], quv[i, (kb + 1) % 3], quv[i, (kb + 2) % 3]
        m, um = (a + b) / 2, (ua + ub) / 2
        v = np.concatenate([keep, np.stack([a, m, c], 1), np.stack([m, b, c], 1)])
        uv = np.concatenate([kuv, np.stack([ua, um, uc], 1), np.stack([um, ub, uc], 1)])
    return v, uv
