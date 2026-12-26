"""White water up close: a tile of froth, stirred by eddies until it hangs
together in curls and threads, with bubbles and spatter over it.

    python foam.py ../../assets/bake     # foam.rgba8, 1024 a side

Red is how much foam there is, green and blue which way it leans (along the
tile and across), alpha how high it stands."""
import sys

import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree

OUT, N = sys.argv[1], 1024
rng = np.random.default_rng(57)
soft = lambda a, s: gaussian_filter(a, s, mode="wrap")
even = lambda a: (a - a.mean()) / a.std()


def noise(low, high, fall):
    """Even noise with waves from `low` to `high` to the tile."""
    f = np.hypot(np.fft.fftfreq(N)[:, None], np.fft.rfftfreq(N)[None]) * N
    keep = np.where((f >= low) & (f <= high), np.maximum(f, 1) ** -fall, 0)
    return even(np.fft.irfft2(np.fft.rfft2(rng.normal(size=(N, N))) * keep, s=(N, N)))


def bubbles(n):
    """Rounded tops packed together, 0 where they meet."""
    p = rng.uniform(0, N, (n, 2))
    g = np.stack(np.mgrid[:N, :N], -1).reshape(-1, 2) + 0.5
    d = cKDTree(p, boxsize=N).query(g, k=2, workers=-1)[0]
    e = ((d[:, 1] - d[:, 0]) / np.sqrt(N * N / n)).reshape(N, N)
    return 1 - np.exp(-3.2 * e)


# eddies inside eddies
stream = noise(2, 7, 1.6) + 0.42 * noise(6, 20, 1.5) + 0.15 * noise(18, 60, 1.4)
u, v = np.gradient(soft(stream, 1.5))
fast = np.hypot(u, v).std()
u, v = u / fast, -v / fast
y, x = np.mgrid[:N, :N].astype(float)
for _ in range(9):
    at = lambda a: map_coordinates(a, [y % N, x % N], order=1, mode="grid-wrap")
    y, x = y - at(v) * 2.1, x - at(u) * 2.1
stir = lambda a: map_coordinates(a, [y % N, x % N], order=1, mode="grid-wrap")

lumps = stir(even(bubbles(420)) + 0.7 * noise(3, 24, 0.9))
threads = stir(1 - np.abs(noise(5, 70, 0.8)))
froth = even(bubbles(3400)) * 0.55 + even(bubbles(15000)) * 0.45
spatter = even(np.maximum(noise(90, 420, 0.1), 0) ** 2)

high = even(even(soft(lumps, 1.6)) + 0.40 * even(threads) + 0.55 * stir(froth) + 0.25 * froth + 0.22 * spatter)
foam = even(0.75 * even(soft(lumps, 3)) + 0.60 * even(threads) + 0.55 * noise(2, 9, 1) + 0.40 * stir(froth) + 0.42 * spatter)
rank = np.empty(N * N)
rank[foam.ravel().argsort()] = np.linspace(0, 1, N * N)
s = soft(high, 0.7)
lean = [(np.roll(s, -1, k) - np.roll(s, 1, k)) / 2 for k in (1, 0)]
size = np.percentile(np.abs(lean), 99)
to = lambda a: np.round(np.clip(a, 0, 1) * 255).astype(np.uint8)
o = np.stack([to(rank.reshape(N, N)), *(to(0.5 + 0.5 * k / size) for k in lean), to(0.5 + high / 5)], -1)
o.tofile(OUT + "/foam.rgba8")
print("slope at full", size * N, "a tile")
