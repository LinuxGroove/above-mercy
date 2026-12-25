"""Pictures of torn water for the spray to be made of: ropes coming apart and
loose drops, as a slow shutter sees them. Red is how much of it covers, green
how thick it is there. Down the picture is the way it falls."""
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter as gf
from scipy.ndimage import gaussian_filter1d as g1

W, H, N = 256, 512, 16
out = sys.argv[1]
rng = np.random.default_rng(5)


def line(n, scale):
    """Smooth noise, one number to a row."""
    return g1(rng.normal(0, 1, n + 200), scale)[100:-100] * np.sqrt(scale) * 1.9


def drops(a, x, y, r, much):
    """Small soft discs, a few pixels across at most."""
    for X, Y, R, M in zip(x, y, r, much):
        k = int(np.ceil(R * 1.6)) + 1
        i, j = int(X), int(Y)
        if i < k or j < k or i >= W * 2 - k or j >= H * 2 - k:
            continue
        yy, xx = np.mgrid[j - k : j + k + 1, i - k : i + k + 1]
        d = np.hypot(xx - X, yy - Y)
        a[j - k : j + k + 1, i - k : i + k + 1] += M * np.clip(R + 0.5 - d, 0, 1)


layers = []
for n in range(N):
    a = np.zeros((H * 2, W * 2), np.float32)
    yy = np.arange(H * 2)
    loose = n >= 10
    torn = 0.15 + 0.85 * (n / 9.0) if not loose else 1.0
    if not loose:
        # ropes: a few that wander together, thinning and breaking
        c0 = W + line(H * 2, 160) * 34
        for k in range(rng.integers(10, 17)):
            c = c0 + rng.normal(0, 34 + 26 * torn) + line(H * 2, 70) * (12 + 14 * torn) + line(H * 2, 18) * 3.5
            wide = np.clip(np.exp(line(H * 2, 34) * 0.7) * rng.uniform(1.2, 5.5) * (1.25 - 0.7 * torn), 0.4, 13)
            whole = np.clip(line(H * 2, 22) * 1.1 + 1.15 - 1.7 * torn + rng.uniform(-0.3, 0.4), 0, 1)
            xx = np.arange(W * 2)[None]
            a += (np.clip(wide[:, None] + 0.5 - np.abs(xx - c[:, None]), 0, 1) * whole[:, None] * rng.uniform(0.5, 1.2)).astype(np.float32)
        m = int(1500 + 4200 * torn)
        y = rng.uniform(0, H * 2, m)
        off = rng.standard_t(2.6, m) * (22 + 44 * torn)
        x = c0[np.clip(y.astype(int), 0, H * 2 - 1)] + off
    else:
        m = [420, 700, 1100, 1700, 2600, 3800][n - 10]
        # loose drops keep company
        k = rng.integers(14, 40)
        cx, cy, cs = rng.uniform(60, W * 2 - 60, k), rng.uniform(60, H * 2 - 60, k), rng.uniform(12, 90, k)
        i = rng.integers(0, k, m)
        x, y = cx[i] + rng.normal(0, 1, m) * cs[i], cy[i] + rng.normal(0, 1.5, m) * cs[i]
    r = np.exp(rng.normal(-0.05, 0.62, m)).clip(0.35, 6.5)
    drops(a, x, y, r, rng.uniform(0.6, 1.3, m))
    # the shutter's smear, longer for some than others
    b = 0.55 * g1(a, 9, axis=0) + 0.45 * g1(a, 22, axis=0)
    b = b * 1.7
    X, Y = np.meshgrid(np.linspace(-1, 1, W * 2), np.linspace(-1, 1, H * 2))
    edge = np.clip((1 - np.abs(X) ** 2.2) * 2.4, 0, 1) * np.clip((1 - Y**2) * 2.6, 0, 1)
    b *= edge
    cover = 1 - np.exp(-b * 1.5)
    thick = 1 - np.exp(-gf(b, 5) * 0.9)
    s = lambda q: q.reshape(H, 2, W, 2).mean((1, 3))
    layers.append(np.stack([s(cover), s(thick)], -1))
    print(n, round(float(layers[-1][..., 0].mean()), 3), flush=True)
L = np.stack(layers)
(L * 255 + 0.5).astype(np.uint8).tofile(out + "drops.rg8")
v = np.concatenate([np.concatenate(list(L[k : k + 8, ..., 0]), 1) for k in (0, 8)], 0)
Image.fromarray((v * 255).astype(np.uint8)).save("/tmp/drops.png")
