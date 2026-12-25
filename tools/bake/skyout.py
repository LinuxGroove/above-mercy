"""The sky picture for the screen (shared exponent, half the sphere) and a
blurred stack of it for reflections."""
import sys

import numpy as np

from light import TOP


def rgb9e5(a):
    a = np.clip(a, 0, 65408)
    m = np.maximum(a.max(-1), 1e-9)
    e = np.maximum(-16, np.floor(np.log2(m))).astype(int) + 16
    d = 2.0 ** (e - 24)
    k = np.floor(m / d + 0.5) == 512
    d = np.where(k, d * 2, d)
    e = np.where(k, e + 1, e)
    q = np.floor(a / d[..., None] + 0.5).astype(np.uint32)
    return q[..., 0] | q[..., 1] << 9 | q[..., 2] << 18 | e.astype(np.uint32) << 27


h, w = 1536, 6144
out = []
a = TOP[:h, :w].astype(np.float64)
while True:
    out.append(rgb9e5(a).astype("<u4").tobytes())
    if a.shape[0] == 6:
        break
    if a.shape[0] > 1:
        a = (a[::2] + a[1::2]) / 2
    a = (a[:, ::2] + a[:, 1::2]) / 2
open(sys.argv[1], "wb").write(b"".join(out))
