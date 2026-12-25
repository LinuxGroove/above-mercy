"""What the pilot can't fly through: how far each spot in the air is from the
nearest rock, tower, roof or street, in a few boxes, finer round what's built.
The dam's own two faces are left out, since the game has them as sums."""
import pickle
import struct
import sys
import time

import numpy as np
import zstandard
from scipy.ndimage import distance_transform_edt as edt
from scipy.spatial import cKDTree

SRC, OUT, CLIFFS = sys.argv[1:4]
sys.argv = sys.argv[:3]  # what town_light reads
import town_light as T
from cliffs_scan import load
from rock import chunk

t0 = time.time()
FAR = 8.0  # as far as it's kept
# lowest corner, highest corner and how fine, in the bake's own z-up; the
# finest a spot is in is the one that's asked
BOXES = [
    ((140, -64, -18), (330, 64, 40), 1.0),
    ((-6, -236, 176), (152, 236, 240), 1.0),
    ((852, -244, -12), (1508, 244, 40), 1.0),
    ((-140, -320, -20), (440, 320, 330), 2.0),
    ((-140, -400, -20), (1580, 400, 340), 4.0),
]
d = np.load(SRC + "/lit.npz")
P, F = d["allP"], d["allF"]
groups, _ = pickle.load(open(SRC + "/groups.pkl", "rb"))
tris, at = [], 0
for name, a, b, nf, vx in groups:
    m = (P[a:b, :2].min(0) + P[a:b, :2].max(0)) / 2
    v = T.VALLEY
    gives_way = name == "rock" and vx == 5.0 and v[0] < m[0] < v[1] and v[2] < m[1] < v[3]
    if name != "dam_up" and not gives_way:
        tris.append(P[F[at : at + nf]])
    at += nf
hill = T.Valley()
for x in range(T.VALLEY[0], T.VALLEY[1], 192):
    for y in range(T.VALLEY[2], T.VALLEY[3], 192):
        c = chunk(hill, x, y, 192, 2.4)
        if c is not None:
            tris.append(c[0][c[2]])
objs, _, _, spots_ = pickle.load(open(SRC + "/town.pkl", "rb"))
placed = pickle.load(open(SRC + "/cliffs.pkl", "rb"))
scans = {k: load(CLIFFS, k)[2] for k in {c["name"] for c in placed}}
# (the sides they have inside the wall are in the way of nothing)
tris += [(m["p"] * c["size"] @ c["R"].T + c["at"])[m["f"][~m["end"][m["f"]].any(1)]] for c in placed for m in [scans[c["name"]]]]
tris += [o[2] for o in objs] + [c["v"] for c in T.park(spots_)]
tris = np.concatenate(tris).astype(np.float32)
print(len(tris), "triangles", round(time.time() - t0), flush=True)
rng = np.random.default_rng(2)


def spots(t, gap):
    """Points all over some triangles, about this far apart, and their facing."""
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    area = np.linalg.norm(n, axis=1) / 2
    n /= np.maximum(area * 2, 1e-12)[:, None]
    want = area / gap**2 * 1.6
    k = np.floor(want).astype(int) + (rng.random(len(t)) < want % 1)
    i = np.repeat(np.arange(len(t)), k)
    a, b = np.sqrt(rng.random(len(i))), rng.random(len(i))
    p = t[i, 0] * (1 - a)[:, None] + t[i, 1] * (a * (1 - b))[:, None] + t[i, 2] * (a * b)[:, None]
    return np.concatenate([p, t.reshape(-1, 3)]), np.concatenate([n[i], np.repeat(n, 3, 0)])


raw = [struct.pack("<I", len(BOXES))]
grids = []
for lo, hi, size in BOXES:
    lo, hi = np.array(lo, float), np.array(hi, float)
    dim = np.round((hi - lo) / size).astype(int) + 1
    near = ((tris.max(1) > lo - FAR) & (tris.min(1) < hi + FAR)).all(1)
    gap = size * 0.4
    p, n = spots(tris[near], gap)
    full = np.ones(dim, bool)
    c = np.round((p - lo) / size).astype(int)
    c = c[((c >= 0) & (c < dim)).all(1)]
    full[tuple(c.T)] = False
    ask = np.argwhere(edt(full, sampling=size) < FAR + size)
    q = (ask * size + lo).astype(np.float32)
    dist, i = cKDTree(p, leafsize=24, balanced_tree=False).query(q, workers=4, distance_upper_bound=FAR + size)
    ok = np.isfinite(dist)
    out = np.full(len(ask), FAR)
    g = q[ok] - p[i[ok]]
    level = np.abs((g * n[i[ok]]).sum(1))
    beside = np.maximum(np.sqrt(np.maximum(dist[ok] ** 2 - level**2, 0)) - gap, 0)
    out[ok] = np.hypot(level, beside)
    a = np.full(dim, 255, np.uint8)
    a[tuple(ask.T)] = np.round(np.clip(out / FAR, 0, 1) * 255)
    # the game's way up: x, then y up, then z, which runs the other way
    a = a[:, ::-1].transpose(1, 2, 0)
    raw.append(struct.pack("<4f3I", lo[0], lo[2], -hi[1], size, a.shape[2], a.shape[1], a.shape[0]))
    grids.append(a.tobytes())
    print(dim, len(p), "spots", len(ask), "asked", round(time.time() - t0), flush=True)
c = zstandard.ZstdCompressor(level=15, threads=4).compress(b"".join(raw + grids))
open(OUT + "/solid.z", "wb").write(c)
print("solid", round(len(c) / 1e6, 1), "MB", round(time.time() - t0))
