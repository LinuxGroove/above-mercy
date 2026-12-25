"""The photo-scanned rock as the bakes use it. A scan is only a skin, open at
its edges, so each is given sides that run back into the wall it's set in:
the picture folds back over them, and they're roughened so they pass for
broken rock (the game lays other scans over them where they show)."""
import numpy as np

# these lie with their backs to a wall; the others sit on the ground
WALLS = ("namaqualand_cliff_01", "namaqualand_cliff_02", "mountainside")
RINGS = np.array([0.0, 0.05, 0.16, 0.36, 0.65, 1.0])


def weld(p):
    return np.unique(np.round(p * 500).astype(int), axis=0, return_inverse=True)[1].ravel()


def rough(p, size):
    """Smooth noise in three directions, about -1 to 1."""
    out = np.zeros_like(p)
    for k, (f, a) in enumerate([(1.0, 0.6), (2.3, 0.3), (5.1, 0.15)]):
        q = p * f * 2 * np.pi / size
        out += a * np.stack([np.sin(q @ np.roll([1.0, 0.7, -0.5], j) + 1.7 * j + k) + np.sin(q @ np.roll([-0.6, 0.9, 0.8], j) + 4.1 * j - k) for j in range(3)], -1)
    return out / 2


def sides(m, axis):
    """The scan with its open edges carried back along `axis`. `side` marks
    the corners that were added, and `end` those that have to be out of sight."""
    p, uv, n, f = m["p"].astype(float), m["uv"].astype(float), m["n"].astype(float), m["f"].astype(np.int64)
    w = weld(p)
    e = np.concatenate([f[:, [0, 1, 2]], f[:, [1, 2, 0]], f[:, [2, 0, 1]]])
    key = np.sort(w[e[:, :2]], 1)
    _, back, count = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    e = e[(count[back.ravel()] == 1) & (key[:, 0] != key[:, 1])]
    m = dict(m, end=np.zeros(len(p), bool), side=np.zeros(len(p), bool), f=f)
    if not len(e):
        return m
    a, b, c = e.T
    along = p[b] - p[a]
    span = np.linalg.norm(along, axis=1, keepdims=True) + 1e-9
    along /= span
    t = ((p[c] - p[a]) * along).sum(1, keepdims=True)
    inward = p[c] - p[a] - along * t
    far = np.linalg.norm(inward, axis=1, keepdims=True) + 1e-9
    inward /= far
    fold = (uv[c] - uv[a] - (uv[b] - uv[a]) * t / span) / np.maximum(far, 0.02 * np.ptp(p, axis=0).max())
    up = np.zeros(3)
    up[axis] = 1.0
    # which way each side faces, evened out along the edge
    face = np.cross(along, up)
    face *= np.sign((face * -inward).sum(1, keepdims=True) + 1e-9)
    even = np.zeros((w.max() + 1, 3))
    np.add.at(even, w[a], face)
    np.add.at(even, w[b], face)
    face = even / (np.linalg.norm(even, axis=1, keepdims=True) + 1e-9)
    low, deep = p[:, axis].min(), np.ptp(p[:, axis])
    size = np.ptp(p, axis=0).max()
    quads = []
    for i in (a, b):
        long = p[i, axis] - low + 0.3 * deep
        rows = []
        for k, r in enumerate(RINGS):
            d = (r * long)[:, None]
            at = p[i] - up * d
            at = at + (rough(at, size * 0.3) - 0.7 * face[w[i]] * r) * np.minimum(d, 0.12 * size) * 0.45
            # there and back, never far from the edge
            reach = 0.14 * size
            s = np.abs((d + reach) % (2 * reach) - reach)
            s = np.where(d < reach, d, s)
            q = n[i] + face[w[i]] if k == 0 else face[w[i]]
            rows.append((at, uv[i] + fold * s, q / (np.linalg.norm(q, axis=1, keepdims=True) + 1e-9)))
        quads.append(rows)
    P, U, N, E, F = [p], [uv], [n], [m["end"]], [f]
    first, k = len(p), len(e)
    for r in range(len(RINGS)):
        for rows in quads:
            P.append(rows[r][0]), U.append(rows[r][1]), N.append(rows[r][2]), E.append(np.full(k, r == len(RINGS) - 1))
    i = np.arange(k)
    for r in range(len(RINGS) - 1):
        a0, b0 = first + 2 * k * r + i, first + 2 * k * r + k + i
        a1, b1 = a0 + 2 * k, b0 + 2 * k
        F += [np.stack([b0, a0, a1], 1), np.stack([b0, a1, b1], 1)]
    side = np.arange(first + 2 * k * len(RINGS)) >= first
    return dict(side=side, p=np.concatenate(P).astype(np.float32), uv=np.concatenate(U).astype(np.float32), n=np.concatenate(N).astype(np.float32), f=np.concatenate(F), end=np.concatenate(E))


def load(folder, name):
    """A scan's three sizes, sides and all."""
    q = np.load(f"{folder}/{name}.npz")
    return [sides(dict(p=q[f"p{k}"], uv=q[f"uv{k}"], n=q[f"n{k}"], f=q[f"f{k}"]), 1 if name in WALLS else 2) for k in range(3)]


def corners(placed, models, size):
    """Every placed piece's corners, which way they face, and triangles, together."""
    P, N, F, at = [], [], [], 0
    for c in placed:
        m = models[c["name"]][size]
        P.append(m["p"] * c["size"] @ c["R"].T + c["at"]), F.append(m["f"] + at)
        N.append(m["n"] @ c["R"].T)
        at += len(m["p"])
    return [np.concatenate(a) for a in (P, N, F)]
