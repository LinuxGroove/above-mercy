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
# straight up the canyon the clouds had a gap with an edge as straight as a
# wall's: the bank beside it goes over that
s = np.roll(a, 800, 1)
x0, x1, y0, y1, beside = 752, 1320, 1251, 1481, 506
yy, xx = np.mgrid[y0:y1, x0:x1]
fx, fy = np.clip(np.minimum(xx - x0, x1 - xx) / 90, 0, 1), np.clip(np.minimum(yy - y0, y1 - yy) / 45, 0, 1)
over = (fx * fx * (3 - 2 * fx) * fy * fy * (3 - 2 * fy))[..., None]
s[y0:y1, x0:x1] = s[y0:y1, x0:x1] * (1 - over) + s[y0:y1, x0 - beside:x1 - beside] * over
a = np.roll(s, -800, 1)
while True:
    out.append(rgb9e5(a).astype("<u4").tobytes())
    if a.shape[0] == 6:
        break
    if a.shape[0] > 1:
        a = (a[::2] + a[1::2]) / 2
    a = (a[:, ::2] + a[:, 1::2]) / 2
open(sys.argv[1], "wb").write(b"".join(out))
