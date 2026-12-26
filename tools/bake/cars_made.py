"""Cars nobody gives away, made here from their measurements: a body is one
smooth sum over space, cut out where windows, lamps and wheels go, and its
lines are drawn on from the side, the top and the ends.

    python cars_made.py WORK [vette69 ...]     # writes WORK/cars/zz_*.npz"""
import sys

import numpy as np
from scipy.interpolate import PchipInterpolator, make_interp_spline
from skimage.measure import marching_cubes

from cars_more import *
from tri import cut


def through(*at_, soft=True):
    """A smooth line through these places."""
    a = np.array(sorted(at_), float)
    f = make_interp_spline(a[:, 0], a[:, 1], 2 if len(a) < 4 else 3) if soft else PchipInterpolator(a[:, 0], a[:, 1])
    lo, hi = a[0, 0], a[-1, 0]
    return lambda x: f(np.clip(x, lo, hi))


def both(a, b, r):
    """What's inside both, with the edge between them rounded this much."""
    h = np.clip(0.5 + 0.5 * (a - b) / r, 0, 1)
    return b + (a - b) * h + r * h * (1 - h)


def either(a, b, r):
    return -both(-a, -b, r)


def poly(pts, x, y):
    """How far outside this outline each place is, less than nothing within."""
    p = np.array(pts, float)
    x, y = np.asarray(x, float), np.asarray(y, float)
    d, w = np.full(x.shape, 1e9), np.zeros(x.shape, bool)
    for a, b in zip(p, np.roll(p, -1, 0)):
        e = b - a
        t = np.clip(((x - a[0]) * e[0] + (y - a[1]) * e[1]) / (e @ e), 0, 1)
        d = np.minimum(d, (x - a[0] - t * e[0]) ** 2 + (y - a[1] - t * e[1]) ** 2)
        c = (a[1] > y) != (b[1] > y)
        w ^= c & (x < a[0] + (y - a[1]) * e[0] / (e[1] if e[1] else 1e-9))
    return np.sqrt(d) * np.where(w, -1, 1)


def soft(pts, r, n=5):
    """An outline with its corners rounded this much."""
    p, out = np.array(pts, float), []
    for a, b, c in zip(np.roll(p, 1, 0), p, np.roll(p, -1, 0)):
        u, w = a - b, c - b
        k = min(r, 0.45 * np.linalg.norm(u), 0.45 * np.linalg.norm(w))
        u, w = b + u / np.linalg.norm(u) * k, b + w / np.linalg.norm(w) * k
        for t in np.linspace(0, 1, n):
            out.append(u * (1 - t) ** 2 + 2 * b * t * (1 - t) + w * t * t)
    return np.array(out)


def box(x, y, z, mid, half, r=0.004):
    q = [np.abs(a - m) - h + r for a, m, h in zip((x, y, z), mid, half)]
    out = np.sqrt(sum(np.maximum(a, 0) ** 2 for a in q))
    return out + np.minimum(np.maximum(np.maximum(*q[:2]), q[2]), 0) - r


def facing(f, p, e=0.004):
    g = np.stack([f(*(p + np.eye(3)[k] * e).T) - f(*(p - np.eye(3)[k] * e).T) for k in range(3)], 1)
    return g / (np.linalg.norm(g, axis=1, keepdims=True) + 1e-12)


def solid(f, lo, hi, step, want):
    """The skin of a sum over space, on the side where y is over nothing."""
    ax = [np.arange(a, b + step, step) for a, b in zip(lo, hi)]
    rows = [f(*[q.ravel() for q in np.meshgrid(ax[0][i : i + 40], ax[1], ax[2], indexing="ij")]).reshape(-1, len(ax[1]), len(ax[2])).astype(np.float32) for i in range(0, len(ax[0]), 40)]
    v, t, _, _ = marching_cubes(np.concatenate(rows), 0.0, spacing=(step,) * 3)
    v = v + [a[0] for a in ax]
    t = v[t]
    t, _ = thin(t, t * 0, want)
    # half of it, cut clean down the middle
    t = split(np.concatenate([t, t[..., 1:2]], 2), t * 0, 3, 0.0)[0][..., :3]
    t = t[t[:, :, 1].mean(1) > 0]
    t = t[np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) > 1e-10]
    n = facing(f, t.reshape(-1, 3)).reshape(-1, 3, 3)
    wrong = (np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) * n.sum(1)).sum(1) < 0
    t[wrong], n[wrong] = t[wrong][:, ::-1], n[wrong][:, ::-1]
    # corners that sank into a crease look the way their triangle does
    flat = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    flat /= np.linalg.norm(flat, axis=1, keepdims=True) + 1e-12
    off = (n * flat[:, None]).sum(2) < 0.55
    n[off] = np.repeat(flat[:, None], 3, 1)[off]
    return t, n


def spun(path, at_, axle=1, seg=72, sx=1.0):
    """turned(), about the way across the car (or any other)."""
    out = []
    for v, n, l in turned(path, np.zeros(3), seg, sx):
        if axle == 1:
            v, n = v[..., [1, 0, 2]] * [1, 1, 1], n[..., [1, 0, 2]]
            v, n = v[:, ::-1], n[:, ::-1]
        out.append((v + at_, n, l))
    return out


def sweep(line, shape, l, closed=False):
    """A bar whose cut end is this shape (out from the car, up), along a line
    of (place, which way is out)."""
    p, out = np.array([a for a, _ in line], float), np.array([b for _, b in line], float)
    out /= np.linalg.norm(out, axis=1, keepdims=True)
    along = np.gradient(p, axis=0)
    along /= np.linalg.norm(along, axis=1, keepdims=True)
    up = np.cross(along, out)
    up *= np.sign(up[:, 2:3] + 1e-9)
    s = np.array(shape, float)
    g = p[:, None] + out[:, None] * s[None, :, :1] + up[:, None] * s[None, :, 1:]
    d = np.gradient(s, axis=0) if not closed else (np.roll(s, -1, 0) - np.roll(s, 1, 0))
    m = out[:, None] * d[None, :, 1:] - up[:, None] * d[None, :, :1]
    m /= np.linalg.norm(m, axis=2, keepdims=True) + 1e-12
    if closed:
        g, m = np.concatenate([g, g[:, :1]], 1), np.concatenate([m, m[:, :1]], 1)
    if (m * (g - p[:, None] - (out * s[:, 0].mean())[:, None] - (up * s[:, 1].mean())[:, None])).sum() < 0:
        m = -m
    q = lambda a: np.concatenate([np.stack([a[:-1, :-1], a[1:, :-1], a[1:, 1:]], 2), np.stack([a[:-1, :-1], a[1:, 1:], a[:-1, 1:]], 2)]).reshape(-1, 3, 3)
    t, n = q(g), q(m)
    wrong = (np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) * n.sum(1)).sum(1) < 0
    t[wrong], n[wrong] = t[wrong][:, ::-1], n[wrong][:, ::-1]
    return [(t, n, l)]


def oval(a, b, n=14):
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return np.stack([a * np.sign(np.cos(t)) * np.abs(np.cos(t)) ** 0.8, b * np.sign(np.sin(t)) * np.abs(np.sin(t)) ** 0.8], 1)


def twice(parts):
    """And the same on the other side."""
    out = []
    for v, n, l in parts:
        out += [(v, n, l), ((v * [1, -1, 1])[:, ::-1], (n * [1, -1, 1])[:, ::-1], l)]
    return out


def along(v, n, d, level=0.0, where=None, fine=0.02):
    """Triangles cut exactly where d(x, y, z) is this much."""
    off = lambda a: d(*np.moveaxis(a, -1, 0)) - level
    done = []
    if where is not None:
        g = where(*np.moveaxis(v.mean(1), -1, 0), *np.moveaxis(n.mean(1), -1, 0))
        done.append((v[~g], n[~g]))
        v, n = v[g], n[g]
    # smaller and smaller toward the line
    for _ in range(24):
        long = np.linalg.norm(v - np.roll(v, -1, 1), axis=2).max(1)
        near = np.abs(off(v)).min(1) < long
        g = near & (long > fine)
        done.append((v[~near], n[~near]))
        if not g.any():
            break
        a, b, _ = halves(v[g], n[g], n[g])
        v, n = np.concatenate([a, v[near & ~g]]), np.concatenate([b, n[near & ~g]])
    if near.any():
        a, b = v[near], n[near]
        # split() goes by one of the ways a place is told, so tell it one more
        a, b = split(np.concatenate([a, off(a)[..., None]], 2), b, 3, 0.0)
        done.append((a[..., :3], b))
    return tuple(np.concatenate(q) for q in zip(*done))


def hole(v, n, d, push, where, l, back=True):
    """What's within d pushed in this far, with walls round it. Gives the
    skin that's left, and the hole's own parts."""
    v, n = along(v, n, d, 0.0, where)
    m, w = v.mean(1), n.mean(1)
    g = where(*m.T, *w.T)
    g[g] = d(*m[g].T) < 0
    a, b = v[g], n[g]
    q = np.abs(d(*np.moveaxis(a, -1, 0))) < 5e-4
    out = [(a + push, b, l)] if back else []
    if l[3] > 0.97:
        l = (*l[:3], 1.0, *l[4:])
    push = np.array(push, float)
    # its edge: the sides only one of its triangles has
    key = np.unique(np.round(a.reshape(-1, 3), 5), axis=0, return_inverse=True)[1].reshape(-1, 3)
    pairs = np.sort(np.stack([key, np.roll(key, -1, 1)], 2), 2).reshape(-1, 2)
    _, back_, count = np.unique(pairs, axis=0, return_inverse=True, return_counts=True)
    lone = (count[back_.reshape(-1)] == 1).reshape(-1, 3)
    for i, j in ((0, 1), (1, 2), (2, 0)):
        k = q[:, i] & q[:, j] & lone[:, i]
        p, r = a[k, i], a[k, j]
        t = np.concatenate([np.stack([r, p, p + push], 1), np.stack([r, p + push, r + push], 1)])
        f = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        f /= np.linalg.norm(f, axis=1, keepdims=True) + 1e-12
        out.append((t, np.repeat(f[:, None], 3, 1), l))
    return v[~g], n[~g], out


def dressed(v, n, what, looks, lines=(), fine=0.005):
    """Each part of the skin as what() says it is, with clean edges: exact
    along these lines (a distance, the levels of it, and where on the car),
    near enough on others."""
    v, n = cut(v, n, 0.08)
    for d, levels, *where in lines:
        for l in levels:
            v, n = along(v, n, d, l, *where)
    v, n, k = sort(v, n, np.concatenate([v, n], 2), lambda u: what(*np.moveaxis(u, -1, 0)), fine)
    n = n / (np.linalg.norm(n, axis=2, keepdims=True) + 1e-12)
    return [(v[k == q], n[k == q], l) for q, l in enumerate(looks) if (k == q).any()]


def keep(name, parts, plates=(), see=False):
    # nobody looks closely at what's black (but a hole's walls are too
    # long and narrow to thin)
    parts = [(*(thin(p, q, int(len(p) * 0.3)) if l[5] == PLASTIC and l[3] < 0.99 and len(p) > 1500 else (p, q)), l) for p, q, l in parts]
    v, n = np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts])
    c = np.concatenate([np.tile(np.array([*l[:6], 0, 0], np.float32), (len(p), 1)) for p, _, l in parts])
    # where a facing came to nothing, the triangle's own
    flat = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
    size = np.linalg.norm(flat, axis=1, keepdims=True)
    lost = ~(np.linalg.norm(n, axis=2) > 0.5)
    n[lost] = np.repeat((flat / (size + 1e-20))[:, None], 3, 1)[lost]
    good = size[:, 0] > 1e-11
    i = np.concatenate([np.full(len(p), bool(l[6])) for p, _, l in parts])
    v, n, c, i = v[good], n[good], c[good], i[good]
    mid = v.mean(1)
    for front in (False, True):
        t = (c[:, 5] == TIRE) & ((mid[:, 0] > 0) == front)
        q = v[t].reshape(-1, 3)
        g = np.isin(c[:, 5], (TIRE, WHEEL)) & ((mid[:, 0] > 0) == front)
        c[g, 6], c[g, 7] = (q[:, 0].min() + q[:, 0].max()) / 2, np.ptp(q[:, 2]) / 2
    np.savez_compressed(f"{SRC}/cars/zz_{name}.npz", v=v.astype(np.float32), n=n.astype(np.float32), c=c, i=i, plates=np.array(list(plates), np.float32), see=see)
    print(name, len(v), "size", np.ptp(v.reshape(-1, 3), axis=0).round(2), {int(k): int((c[:, 5] == k).sum()) for k in np.unique(c[:, 5])})


# ---- a 1969 Corvette
def vette69():
    WB, R = 1.245, 0.335
    # the tops of the fenders, the hood and deck between them, and how wide
    # the car is where it's widest
    fender = through((2.27, 0.520), (2.0, 0.620), (1.65, 0.752), (1.27, 0.822), (0.95, 0.822), (0.55, 0.792), (0.1, 0.786), (-0.3, 0.812), (-0.7, 0.886), (-1.05, 0.938), (-1.3, 0.940), (-1.7, 0.893), (-2.1, 0.828), (-2.38, 0.805))
    middle = through((2.27, 0.515), (2.0, 0.572), (1.65, 0.640), (1.27, 0.700), (0.9, 0.742), (0.6, 0.768), (0.1, 0.79), (-0.5, 0.80), (-0.9, 0.845), (-1.3, 0.860), (-1.7, 0.850), (-2.1, 0.822), (-2.38, 0.815))
    wide = through((2.28, 0.700), (2.05, 0.785), (1.7, 0.850), (1.27, 0.876), (0.85, 0.830), (0.4, 0.772), (0.1, 0.764), (-0.3, 0.784), (-0.8, 0.848), (-1.27, 0.876), (-1.7, 0.852), (-2.1, 0.795), (-2.38, 0.735))
    ridge = through((2.28, 0.590), (2.0, 0.660), (1.6, 0.712), (1.2, 0.718), (0.7, 0.690), (0.2, 0.682), (-0.3, 0.698), (-0.8, 0.715), (-1.25, 0.715), (-1.7, 0.700), (-2.1, 0.670), (-2.38, 0.650))
    roof = through((0.70, 0.98), (0.40, 1.075), (0.10, 1.155), (-0.05, 1.187), (-0.25, 1.205), (-0.50, 1.200), (-0.72, 1.165), (-0.95, 1.080), (-1.20, 0.975), (-1.5, 0.83))
    glass_y = lambda z: 0.668 - 0.40 * np.clip(z - 0.80, 0, 1) - 0.55 * np.clip(z - 0.98, 0, 1) ** 1.5
    zw = 0.50

    # pointed in the middle, and running back under the bumper
    f_nose = lambda y, z: 2.285 - 0.07 * (np.sqrt((y / 0.75) ** 2 + 0.004) - 0.063) - 0.175 * (y / 0.75) ** 2.8 - 0.55 * np.clip(0.485 - z, 0, 1) - 0.9 * np.clip(0.33 - z, 0, 1)

    def side(x, z):
        W, F, P = wide(x), fender(x), ridge(x)
        up = np.clip((z - zw) / (F - zw), 0, 1.6)
        down = np.clip((zw - z) / 0.32, 0, 1.4)
        lip = lambda c: 0.011 * np.exp(-(((np.hypot(x - c, z - 0.335) - 0.395) / 0.022) ** 2)) * (z > 0.2)
        return W - (W - P) * up**2.15 - 0.075 * down**1.9 + lip(WB) + lip(-WB) - 0.004 * np.exp(-(((z - zw) / 0.02) ** 2)) * 0

    def top(x, y):
        t = np.clip(np.abs(y) / ridge(x), 0, 1)
        hood = 0.026 * np.clip((0.33 - np.abs(y)) / 0.07, 0, 1) ** 2 * (3 - 2 * np.clip((0.33 - np.abs(y)) / 0.07, 0, 1)) * np.interp(x, [0.62, 0.72, 1.55, 1.95], [0, 1, 0.8, 0])
        tail = 0.038 * np.clip((-2.17 - x) / 0.18, 0, 1) ** 1.7
        return middle(x) + (fender(x) - middle(x)) * t**3.2 + hood + tail

    def f(x, y, z):
        y = np.abs(y)
        b = both(y - side(x, z), z - top(x, y), 0.026)
        nose = f_nose(y, z)
        b = both(b, (x - nose) * 0.95, 0.040)
        end = -2.36 + 0.055 * (y / 0.7) ** 2 + 0.10 * np.clip(0.80 - z, 0, 0.36) + 0.9 * np.clip(0.38 - z, 0, 1)
        b = both(b, end - x, 0.016)
        b = both(b, 0.165 + 0.20 * np.clip(x - 1.68, 0, 1) + 0.30 * np.clip(-1.72 - x, 0, 1) - z, 0.03)
        # the roof, its glass leaning in, and the deep back window between
        # the two flying walls behind it
        shield = 0.67 - 1.62 * (z - 0.80) - 0.30 * y**2
        g = both((y - glass_y(z)) * 0.92, (z - roof(x) + 0.10 * y**2) * 0.8, 0.05)
        g = both(g, (x - shield) * 0.52, 0.03)
        g = both(g, np.maximum(0.70 - z, -1.62 - x), 0.02)
        well = np.maximum(np.maximum(y - 0.475 + 0.10 * np.clip(-0.7 - x, 0, 1), x + 0.665 - 0.12 * y**2), 0.72 - z)
        g = both(g, -well, 0.012)
        b = either(b, g, 0.022)
        b = both(b, -box(x, y, z, (-2.36, 0, 0.475), (0.12, 0.29, 0.085), 0.02), 0.008)
        return b

    v, n = solid(f, (-2.46, -0.051, 0.14), (2.36, 0.93, 1.24), 0.0085, 34000)
    # what's drawn on it
    window = soft([(0.40, 0.855), (0.118, 1.085), (-0.06, 1.146), (-0.40, 1.156), (-0.505, 1.120), (-0.535, 0.875), (-0.45, 0.855)], 0.05)
    door = soft([(0.52, 0.93), (0.52, 0.30), (0.46, 0.225), (-0.42, 0.225), (-0.47, 0.30), (-0.545, 0.60), (-0.545, 0.93)], 0.05)
    hood = soft([(1.99, -0.30), (1.99, 0.30), (1.78, 0.318), (1.60, 0.52), (0.86, 0.575), (0.86, -0.575), (1.60, -0.52), (1.78, -0.318)], 0.04)
    cowl = soft([(0.845, -0.575), (0.845, 0.575), (0.60, 0.60), (0.67, 0.0), (0.60, -0.60)], 0.03)
    eye = soft([(2.03, 0.33), (2.055, 0.40), (2.00, 0.655), (1.80, 0.655), (1.80, 0.34)], 0.03)
    top_ = soft([(0.03, 0.045), (0.03, 0.47), (-0.44, 0.47), (-0.44, 0.045)], 0.04)
    fuel = np.array([[-1.28 + 0.115 * np.cos(a), 0.115 * np.sin(a)] for a in np.linspace(0, 2 * np.pi, 40, endpoint=False)])

    def what(x, y, z, nx, ny, nz):
        k = np.zeros(x.shape, int)
        line = lambda d, w=0.0028: np.abs(d) < w
        up, out = nz > 0.45, ny > 0.25
        roofy = z > np.maximum(fender(x) + 0.015, 0.83)
        k[(line(poly(hood, x, y)) | line(poly(cowl, x, y))) & up & ~roofy] = 1
        k[line(poly(eye, x, y)) & up & (x > 1.6)] = 1
        k[line(poly(fuel, x, y)) & up & (x < -1.0)] = 1
        k[line(poly(door, x, z)) & out & (z < fender(x) + 0.05)] = 1
        k[line(poly(top_, x, y)) & up & roofy] = 1
        # glass, with bright metal round it
        d = poly(window, x, z)
        pane = roofy & (y > glass_y(z) - 0.05)
        k[(d < 0.012) & pane] = 2
        k[(d < 0) & pane] = 3
        s = np.maximum(np.maximum(0.838 - z, z - 1.128), y - glass_y(z) + 0.050)
        front = np.abs(x - 0.67 + 1.62 * (z - 0.80) + 0.30 * y**2) < 0.05
        k[(s < 0.012) & front] = 2
        k[(s < 0) & front] = 3
        back = np.maximum(np.maximum(0.885 - z, z - 1.105), y - 0.40)
        k[(back < 0.012) & (nx < -0.3) & (np.abs(x + 0.665 - 0.12 * y**2) < 0.02)] = 2
        k[(back < 0) & (nx < -0.3) & (np.abs(x + 0.665 - 0.12 * y**2) < 0.02)] = 3
        # sills, and everything under and inside
        k[(z < 0.232) & (np.abs(x) < 0.86) & (ny > 0.2)] = 4
        k[(nz < -0.6) & (z < 0.22)] = 1
        return k

    gap = look(PLASTIC, (0.010, 0.010, 0.010), 0.985)
    w = (-0.0028, 0.0028)
    shield = lambda x, y, z: np.where(x > -0.1, np.maximum(np.maximum(0.838 - z, z - 1.128), y - glass_y(z) + 0.050), 9)
    back = lambda x, y, z: np.maximum(np.maximum(0.885 - z, z - 1.105), y - 0.40)
    over, beside = lambda x, y, z, nx, ny, nz: nz > 0.3, lambda x, y, z, nx, ny, nz: ny > 0.15
    lines = [(lambda x, y, z, p=p: poly(p, x, y), w, over) for p in (hood, cowl, eye, fuel, top_)]
    lines += [(lambda x, y, z: poly(door, x, z), w, beside), (lambda x, y, z: poly(window, x, z), (0, 0.012), lambda x, y, z, nx, ny, nz: (z > 0.75) & (y > 0.3)), (shield, (0, 0.012), lambda x, y, z, nx, ny, nz: (z > 0.75) & (nx > 0.1))]
    lines += [(back, (0, 0.012), lambda x, y, z, nx, ny, nz: (np.abs(x + 0.65) < 0.06) & (nx < -0.3)), (lambda x, y, z: z, (0.232,), lambda x, y, z, nx, ny, nz: np.abs(x) < 0.9)]
    # wheels, gills and the mouth are cut out of it
    half, low = [], lambda x, y, z, nx, ny, nz: (y > 0.45) & (nz < 0.5)
    for c in (WB, -WB):
        v, n, more = hole(v, n, lambda x, y, z: np.hypot(x - c, z - 0.335) - 0.380, (0, -0.26, 0), low, gap)
        half += more
    for k in range(4):
        g = soft([(0.8 - 0.052 * k + 0.17 * b + a, 0.515 + b) for a, b in ((-0.013, -0.09), (0.013, -0.09), (0.013, 0.09), (-0.013, 0.09))], 0.008)
        v, n, more = hole(v, n, lambda x, y, z: poly(g, x, z), (0.012, -0.045, 0), beside, gap)
        half += more
    ahead = lambda x, y, z, nx, ny, nz: (x > 1.9) & (nx > 0.2)
    for g in (soft([(0.055, 0.360), (0.585, 0.360), (0.585, 0.450), (0.055, 0.450)], 0.018), soft([(0.606, 0.366), (0.705, 0.366), (0.705, 0.447), (0.606, 0.447)], 0.014)):
        v, n, more = hole(v, n, lambda x, y, z: poly(g, y, z), (-0.07, 0, 0), ahead, gap)
        half += more
    half += dressed(v, n, what, [paint, gap, chrome, glass, satin], lines)
    # the nose: a thin blade of a bumper each side, the grille, parking lamps
    y = np.linspace(0.012, 0.735, 30)
    run = [((f_nose(q, 0.5) - 0.004, q, 0.497 + 0.010 * q), (1, 1.1 * (q / 0.75) ** 1.6, 0)) for q in y]
    half += sweep(run, oval(0.017, 0.026), chrome, True)
    for z in np.linspace(0.372, 0.438, 5):
        half += sweep([((f_nose(q, z) - 0.022, q, z), (1, 0.4 * q, 0)) for q in np.linspace(0.0, 0.575, 12)], oval(0.007, 0.0032, 8), satin, True)
    for q in np.linspace(0.03, 0.57, 15):
        half += sweep([((f_nose(q, z) - 0.024, q, z), (1, 0, 0)) for z in np.linspace(0.362, 0.448, 4)], oval(0.007, 0.0028, 8), satin, True)
    half += spun([((-0.02, 0.040), (0.0, 0.040), chrome), *dome(-0.002, 0.036, 0.010, lamp)], np.array([f_nose(0.655, 0.4) - 0.03, 0.655, 0.405]), 0)
    # the tail: four round lamps, and a bumper at each corner
    end = lambda y, z: -2.36 + 0.055 * (y / 0.7) ** 2 + 0.10 * np.clip(0.80 - z, 0, 0.36)
    for q, l in ((0.315, look(LENS, RED)), (0.505, look(LENS, RED))):
        half += [(v, n, l_) for v, n, l_ in turned([((-0.005, 0.072), (0.010, 0.072), chrome), ((0.010, 0.072), (0.012, 0.064), chrome), ((0.012, 0.064), (0.002, 0.062), chrome), *dome(0.002, 0.062, 0.014, l)], np.array([end(q, 0.665), q, 0.665]), 48, -1.0)]
    run = [((end(q, 0.55) - 0.006, q, 0.550), (-1, 0.12, 0)) for q in np.linspace(0.33, 0.69, 14)]
    x0 = run[-1][0][0]
    run += [((x0 + 0.045 * np.sin(a) + 0.0, 0.69 + 0.05 * (1 - np.cos(a)) + 0.03 * np.sin(a), 0.550), (-np.cos(a), np.sin(a), 0)) for a in np.linspace(0.25, 1.5, 7)]
    run += [((x0 + 0.052 + d, float(wide(x0 + 0.052 + d)) + 0.006, 0.550), (0, 1, 0)) for d in np.linspace(0.02, 0.26, 7)]
    half += sweep(run, oval(0.020, 0.036), chrome, True)
    half += [(v, n, l) for v, n, l in turned([((-0.12, 0.030), (0.03, 0.032), chrome), ((0.03, 0.032), (0.028, 0.026), chrome), ((0.028, 0.026), (-0.05, 0.026), black)], np.array([-2.26, 0.40, 0.285]), 32, -1.0)]
    # a mirror on the door, the lock and the flap you pull
    half += twice([])
    m = np.array([0.36, 0.80, 0.915])
    half += spun([((-0.012, 0.0), (-0.012, 0.052), look(MIRROR, SILVER, 0.02, 1)), ((-0.012, 0.052), (-0.006, 0.056), chrome), ((-0.006, 0.056), (0.018, 0.050), chrome), ((0.018, 0.050), (0.030, 0.030), chrome), ((0.030, 0.030), (0.034, 0.0), chrome)], m, 0, 32)
    half += sweep([((0.375, 0.80 - 0.045 * t, 0.865 - 0.055 * t + 0.0), (1, 0, 0)) for t in np.linspace(0, 1.2, 6)], oval(0.016, 0.008), chrome, True)
    half += [(a, b, l) for a, b, l in spun([((-0.004, 0.010), (0.003, 0.010), chrome), ((0.003, 0.010), (0.004, 0.0), chrome)], np.array([-0.40, float(side(np.array(-0.40), np.array(0.70))), 0.70]), 1, 20)]
    # wheels: fat tires with a red line, and the pressed steel ones with
    # five slots, a bright ring and a cap
    for c in (WB, -WB):
        half += rally(np.array([c, 0.735, R]), R)
    keep("vette69", twice(half), [board(float(end(0, 0.475)) + 0.075, 0.475)])


def rally(at_, R, rim=0.190):
    w = 0.105
    red = look(TIRE, (0.30, 0.012, 0.010), 0.7)
    t = [((-w, 0.20), (-w - 0.004, 0.27), tire), ((-w - 0.004, 0.27), (-w + 0.012, R - 0.012), tire), ((-w + 0.012, R - 0.012), (-w + 0.026, R), tire), ((-w + 0.026, R), (w - 0.026, R), tire), ((w - 0.026, R), (w - 0.012, R - 0.012), tire), ((w - 0.012, R - 0.012), (w + 0.003, 0.285), tire),
         ((w + 0.003, 0.285), (w + 0.0045, 0.262), tire), ((w + 0.0045, 0.262), (w + 0.0045, 0.254), red), ((w + 0.0045, 0.254), (w - 0.002, 0.222), tire), ((w - 0.002, 0.222), (w - 0.012, 0.205), tire)]
    # the ring round it, stepped
    b = [((w - 0.012, 0.208), (w - 0.002, 0.204), chrome), ((w - 0.002, 0.204), (w - 0.004, 0.196), chrome), ((w - 0.004, 0.196), (w - 0.030, 0.186), chrome), ((w - 0.030, 0.186), (w - 0.050, 0.172), chrome), ((w - 0.050, 0.172), (w - 0.052, 0.160), chrome)]
    # the face, bowed out toward the cap
    y = lambda r: w - 0.052 + 0.030 * np.sin(np.clip((0.160 - r) / 0.090, 0, 1) * np.pi * 0.62)
    r = np.linspace(0.160, 0.050, 15)
    face = [((y(p), p), (y(q), q), wheel) for p, q in zip(r[:-1], r[1:])]
    e = y(0.050)
    cap = [((e, 0.050), (e + 0.004, 0.048), chrome), ((e + 0.004, 0.048), (e + 0.030, 0.042), chrome), ((e + 0.030, 0.042), (e + 0.036, 0.036), chrome), ((e + 0.036, 0.036), (e + 0.036, 0.024), chrome), ((e + 0.036, 0.024), (e + 0.040, 0.020), look(PLASTIC, BLACK, 0.3)), ((e + 0.040, 0.020), (e + 0.041, 0.0), look(PLASTIC, BLACK, 0.3))]
    out = spun(t + b + cap, at_, 1, 84)
    v, n = [np.concatenate(q) for q in zip(*[(a, b) for a, b, _ in spun(face, at_, 1, 84)])]

    def slot(x, y, z):
        dx, dz = x - at_[0], z - at_[2]
        r, a = np.hypot(dx, dz), np.arctan2(dz, dx)
        a = (a + np.pi / 5) % (2 * np.pi / 5) - np.pi / 5
        return np.hypot(np.maximum(np.abs(a * r) - 0.027, 0), r - 0.124) - 0.0165

    def nut(x, y, z):
        dx, dz = x - at_[0], z - at_[2]
        r, a = np.hypot(dx, dz), np.arctan2(dz, dx) % (2 * np.pi / 5) - np.pi / 5
        return np.hypot(a * r, r - 0.074) - 0.0095

    v, n, more = hole(v, n, slot, (0, -0.02, 0), lambda *q: np.ones(len(q[0]), bool), black)
    return out + more + dressed(v, n, lambda x, y, z, *_: np.where(nut(x, y, z) < 0, 1, 0), [wheel, chrome], [(nut, (0,))], 0.003)


# ---- this year's Mustang
def mustang26():
    WB, R = 1.359, 0.348
    led = look(LAMP)
    gap = look(PLASTIC, (0.010, 0.010, 0.010), 0.985)
    dark = look(STRIPE, (0.010, 0.010, 0.011), 0.3)
    fender = through((2.32, 0.715), (2.1, 0.790), (1.75, 0.885), (1.36, 0.938), (0.9, 0.962), (0.4, 0.972), (0.0, 0.975), (-0.5, 0.990), (-1.0, 1.030), (-1.36, 1.052), (-1.8, 1.058), (-2.2, 1.055), (-2.52, 1.040))
    middle = through((2.32, 0.735), (2.1, 0.815), (1.75, 0.900), (1.36, 0.950), (0.9, 0.988), (0.6, 1.000), (0.0, 1.000), (-1.0, 1.050), (-1.5, 1.075), (-1.9, 1.078), (-2.2, 1.078), (-2.52, 1.065))
    wide = through((2.34, 0.800), (2.15, 0.868), (1.85, 0.922), (1.36, 0.950), (0.85, 0.936), (0.2, 0.922), (-0.4, 0.926), (-0.9, 0.944), (-1.36, 0.958), (-1.85, 0.945), (-2.2, 0.915), (-2.52, 0.865))
    ridge = through((2.34, 0.720), (2.0, 0.795), (1.36, 0.822), (0.8, 0.815), (0.0, 0.818), (-0.6, 0.828), (-1.36, 0.845), (-1.9, 0.830), (-2.52, 0.765))
    roof = through((0.95, 1.10), (0.55, 1.235), (0.20, 1.345), (-0.05, 1.384), (-0.30, 1.397), (-0.60, 1.384), (-0.95, 1.322), (-1.30, 1.222), (-1.60, 1.130), (-1.85, 1.050), (-2.1, 0.96))
    glass_y = lambda z: 0.812 - 0.42 * np.clip(z - 0.98, 0, 1) - 0.62 * np.clip(z - 1.16, 0, 1) ** 1.5
    # the crease that climbs over the back wheel, and where it's widest
    crease = through((2.2, 0.72), (1.36, 0.80), (0.5, 0.815), (-0.4, 0.825), (-1.0, 0.870), (-1.5, 0.915), (-2.0, 0.930), (-2.5, 0.925))

    def f_nose(y, z):
        t = np.sqrt((y / 0.85) ** 2 + 0.01) - 0.1
        return 2.325 - 0.035 * t - 0.17 * np.clip(y / 0.85, 0, 1.3) ** 3.4 - 0.55 * np.clip(z - 0.66, 0, 1) ** 1.3 - 0.16 * np.clip(0.55 - z, 0, 0.2) + 0.12 * np.clip(0.33 - z, 0, 0.12)

    def f_end(y, z):
        return -2.485 + 0.02 * (y / 0.85) ** 2 + 0.12 * np.clip(y / 0.85, 0, 1.3) ** 4 + 0.42 * np.clip(z - 0.985, 0, 1) * 0 + 0.22 * np.clip(0.98 - z, 0, 0.20) - 0.24 * np.clip(0.78 - z, 0, 0.20) + 0.5 * np.clip(0.40 - z, 0, 1)

    def side(x, z):
        W, F, P, C = wide(x), fender(x), ridge(x), crease(x)
        # eased, or the light on the crease would be ragged
        ease = lambda q: 0.5 * (q + np.sqrt(q * q + 0.014**2)) - 0.007
        up = np.clip(ease(z - C) / np.maximum(F - C, 0.04), 0, 1.5)
        top_ = W - 0.010 - (W - 0.010 - P) * up**1.35
        # under the crease it falls in, and comes out again at the sill
        d = np.clip(ease(C - z), 0, 1)
        between = np.exp(-(((x - 0.05) / 0.78) ** 4))
        low = W - 0.010 - 0.034 * np.clip(d / 0.09, 0, 1) ** 0.9 * between - (0.050 * between) * np.clip((d - 0.10) / 0.25, 0, 1) + (0.062 * between) * np.clip((0.40 - z) / 0.17, 0, 1) ** 1.5
        low = low - 0.014 * (1 - between) * np.sin(np.clip(d / 0.14, 0, 1) * np.pi) + 0.012 * (1 - between) * np.clip(d / 0.20, 0, 1) - 0.10 * np.clip(0.30 - z, 0, 1) - 0.05 * (1 - between) * np.clip(0.50 - z, 0, 1)
        lip = lambda c: 0.010 * np.exp(-(((np.hypot(x - c, z - R) - 0.415) / 0.026) ** 2)) * (z > 0.2)
        return top_ + low - (W - 0.010) + lip(WB) + lip(-WB)

    def top(x, y):
        y = np.abs(y)
        t = np.clip(y / ridge(x), 0, 1)
        # two folds down the hood, the middle standing up between them
        fold = np.interp(x, [0.7, 2.25], [0.50, 0.30])
        dome_ = 0.026 * (lambda q: q * q * (3 - 2 * q))(np.clip((fold - y) / 0.075, 0, 1)) * np.interp(x, [0.65, 0.80, 1.9, 2.25], [0, 1, 0.9, 0.1])
        lip = 0.030 * np.clip((-2.28 - x) / 0.17, 0, 1) ** 1.5
        return middle(x) + (fender(x) - middle(x)) * t**2.4 + dome_ + lip

    def f(x, y, z):
        y = np.abs(y)
        b = both(y - side(x, z), z - top(x, y), 0.020)
        b = both(b, (x - f_nose(y, z)) * 0.93, 0.028)
        b = both(b, (f_end(y, z) - x) * 0.93, 0.018)
        b = both(b, 0.150 + 0.10 * np.clip(-1.9 - x, 0, 1) - z, 0.02)
        shield = 0.80 - 2.10 * (z - 0.99) - 0.26 * y**2
        g = both((y - glass_y(z)) * 0.90, (z - roof(x) + 0.11 * y**2) * 0.9, 0.055)
        g = both(g, (x - shield) * 0.43, 0.035)
        g = both(g, np.maximum(0.90 - z, -2.05 - x), 0.02)
        b = either(b, g, 0.020)
        b = both(b, -box(x, y, z, (-2.49, 0, 0.585), (0.05, 0.27, 0.085), 0.02), 0.01)
        return b

    v, n = solid(f, (-2.62, -0.054, 0.12), (2.42, 1.01, 1.43), 0.009, 34000)
    # what's cut out of it
    every = lambda x, y, z, nx, ny, nz: np.ones(len(x), bool)
    low = lambda x, y, z, nx, ny, nz: (y > 0.45) & (nz < 0.5)
    ahead = lambda x, y, z, nx, ny, nz: (x > 1.95) & (nx > 0.12)
    behind = lambda x, y, z, nx, ny, nz: (x < -2.1) & (nx < -0.12)
    half = []

    def cut_out(outline, a, push, where, l, flip=False):
        nonlocal v, n
        d = (lambda x, y, z: poly(outline, x, z)) if a == "side" else (lambda x, y, z: poly(outline, y, z))
        v, n, more = hole(v, n, d, push, where, l)
        half.extend(more)

    for c in (WB, -WB):
        v, n, more = hole(v, n, lambda x, y, z: np.hypot(x - c, z - R) - 0.395, (0, -0.28, 0), low, gap)
        half += more
    mouth = soft([(-0.55, 0.706), (0.572, 0.706), (0.597, 0.632), (0.505, 0.468), (-0.505, 0.468)], 0.022)
    chin = soft([(-0.50, 0.355), (0.50, 0.355), (0.56, 0.235), (-0.56, 0.235)], 0.025)
    duct = soft([(0.655, 0.520), (0.775, 0.545), (0.765, 0.300), (0.640, 0.270)], 0.025)
    lamp_ = soft([(0.603, 0.704), (0.96, 0.746), (0.96, 0.690), (0.845, 0.628), (0.618, 0.618)], 0.012)
    cut_out(mouth, "front", (-0.07, 0, 0), ahead, gap)
    cut_out(chin, "front", (-0.06, 0, 0), ahead, gap)
    cut_out(duct, "front", (-0.06, 0, 0), ahead, gap)
    # the vent in the middle of the hood
    vent = soft([(1.50, -0.185), (1.50, 0.185), (1.30, 0.225), (1.27, 0.0), (1.30, -0.225)], 0.02)
    v, n, more = hole(v, n, lambda x, y, z: poly(vent, x, y), (-0.02, 0, -0.035), lambda x, y, z, nx, ny, nz: nz > 0.5, gap)
    half += more
    for q in (1.44, 1.39, 1.34):
        half += sweep([((q, y, float(top(np.array(q), np.array(y))) - 0.012), (-0.5, 0, 1)) for y in np.linspace(0, 0.20, 6)], oval(0.003, 0.018, 8), dark, True)
    # the lamps' own black boxes, three blades of light in each
    d = lambda x, y, z: np.maximum(poly(lamp_, y, z), 2.055 - x)
    v, n = along(v, n, d, 0.0, lambda x, y, z, nx, ny, nz: x > 1.9)
    m = v.mean(1)
    g = m[:, 0] > 1.95
    g[g] = d(*m[g].T) < 0
    a, b = v[g], n[g]
    v, n = v[~g], n[~g]
    blade = lambda x, y, z: np.minimum.reduce([poly([(q, 0.632 + 0.006 * k), (q + 0.018, 0.632 + 0.006 * k), (q + 0.046, 0.696 + 0.010 * k), (q + 0.028, 0.694 + 0.010 * k)], y, z) for k, q in enumerate((0.645, 0.722, 0.799))])
    half += [(p - [0.006, 0, 0], q, l) for p, q, l in dressed(a, b, lambda x, y, z, *_: np.where(blade(x, y, z) < 0, 1, 0), [dark, led], [(blade, (0,))])]
    # and the back: a black band with three bars at each end
    band = soft([(-0.80, 0.965), (0.80, 0.965), (0.835, 0.895), (0.765, 0.795), (-0.765, 0.795)], 0.02)
    v, n, more = hole(v, n, lambda x, y, z: poly(band, y, z), (0.022, 0, 0), behind, dark)
    a, b, _ = more[0]
    bars = [soft([(q + 0.020, 0.945), (q + 0.075, 0.945), (q + 0.105, 0.880), (q + 0.060, 0.815), (q + 0.005, 0.815), (q + 0.050, 0.880)], 0.006) for q in (0.40, 0.52, 0.64)]
    bar = lambda x, y, z: np.minimum.reduce([poly(q, y, z) for q in bars])
    a, b, lit = hole(a, b, bar, (-0.018, 0, 0), every, look(LENS, RED))
    half += [(a, b, dark)] + more[1:] + lit
    tray = soft([(-0.62, 0.40), (0.62, 0.40), (0.70, 0.30), (0.70, 0.10), (-0.70, 0.10), (-0.70, 0.30)], 0.03)
    # what's drawn on it
    window = soft([(0.60, 1.020), (0.06, 1.262), (-0.12, 1.318), (-0.40, 1.336), (-0.72, 1.312), (-1.02, 1.215), (-1.19, 1.118), (-1.10, 1.080), (-0.60, 1.046)], 0.03)
    door = soft([(0.62, 1.05), (0.66, 0.80), (0.64, 0.40), (0.57, 0.27), (-0.56, 0.27), (-0.66, 0.42), (-0.70, 0.80), (-0.62, 1.06)], 0.07)
    hood = soft([(2.215, -0.66), (2.235, 0.0), (2.215, 0.66), (1.95, 0.765), (0.88, 0.790), (0.70, 0.62), (0.83, 0.0), (0.70, -0.62), (0.88, -0.790), (1.95, -0.765)], 0.05)
    lid = soft([(-1.80, -0.60), (-1.80, 0.60), (-2.02, 0.735), (-2.60, 0.735), (-2.60, -0.735), (-2.02, -0.735)], 0.05)
    rear = soft([(-0.93, -0.545), (-0.93, 0.545), (-1.68, 0.640), (-1.74, 0.0), (-1.68, -0.640)], 0.06)
    fuel = np.array([[-1.52 + 0.085 * np.cos(a), 0.945 + 0.075 * np.sin(a)] for a in np.linspace(0, 2 * np.pi, 36, endpoint=False)])
    bumper = lambda x, y, z: x - 1.86 + 0.25 * (z - 0.55)
    tail = lambda x, y, z: x + 2.02 - 0.30 * (z - 0.6)
    s_ = lambda x, y, z: np.maximum(np.maximum(1.012 - z, z - 1.322), y - glass_y(z) + 0.058)
    w = (-0.0022, 0.0022)
    over, beside = lambda x, y, z, nx, ny, nz: nz > 0.3, lambda x, y, z, nx, ny, nz: ny > 0.15
    cabin_ = lambda x, y, z, nx, ny, nz: (z > 0.99) & (y > 0.4)
    pane = lambda x, y, z, nx, ny, nz: (z > 0.97) & (nx > 0.08) & (x < 0.95) & (x > -0.1)

    def what(x, y, z, nx, ny, nz):
        k = np.zeros(x.shape, int)
        line = lambda d: np.abs(d) < 0.0022
        up, out = nz > 0.3, ny > 0.15
        house = z > np.maximum(fender(x) + 0.018, 0.99)
        k[line(poly(hood, x, y)) & up & ~(house & (x < 0.6))] = 1
        k[line(poly(lid, x, y)) & up & (x < -1.7)] = 1
        k[line(poly(door, x, z)) & out & (z < fender(x) + 0.03)] = 1
        k[line(poly(fuel, x, z)) & out & (z < fender(x) + 0.03)] = 1
        k[line(bumper(x, y, z)) & (ny > 0.4) & (z < 0.80)] = 1
        k[line(tail(x, y, z)) & (ny > 0.4) & (z < 0.93)] = 1
        g = house & (y > glass_y(z) - 0.06)
        d = poly(window, x, z)
        k[(d < 0.013) & g] = 2
        k[(d < 0) & g & (np.abs(x + 0.56 - 0.12 * (z - 1.2)) > 0.016)] = 3
        s = s_(x, y, z)
        front = (np.abs(x - 0.80 + 2.10 * (z - 0.99) + 0.26 * y**2) < 0.07) & (x > 0.0)
        k[(s < 0.014) & front] = 2
        k[(s < 0) & front] = 3
        d = poly(rear, x, y)
        k[(d < 0.016) & (nz > 0.3) & (z > 1.08)] = 2
        k[(d < 0) & (nz > 0.3) & (z > 1.08)] = 3
        # black along the bottom: sills, lip and the back's tray
        k[(z < 0.215) & (ny > -0.5)] = 4
        k[(nz < -0.6) & (z < 0.25)] = 1
        k[(poly(tray, y, z) < 0) & (nx < -0.2) & (x < -2.2)] = 4
        return k

    lines = [(lambda x, y, z: poly(hood, x, y), w, over), (lambda x, y, z: poly(lid, x, y), w, lambda x, y, z, nx, ny, nz: (nz > 0.3) & (x < -1.6)), (lambda x, y, z: poly(rear, x, y), (0, 0.016), lambda x, y, z, nx, ny, nz: (nz > 0.3) & (z > 1.05))]
    lines += [(lambda x, y, z: poly(door, x, z), w, beside), (lambda x, y, z: poly(fuel, x, z), w, beside), (bumper, w, beside), (tail, w, beside), (lambda x, y, z: poly(window, x, z), (0, 0.013), cabin_)]
    lines += [(lambda x, y, z: x + 0.56 - 0.12 * (z - 1.2), (-0.016, 0.016), cabin_), (s_, (0, 0.014), pane), (lambda x, y, z: z, (0.215,), every), (lambda x, y, z: poly(tray, y, z), (0,), behind)]
    half += dressed(v, n, what, [paint, gap, dark, glass, black], lines)
    # the grille's mesh, and two bars across the lower one
    for z in np.linspace(0.49, 0.695, 9):
        end = np.interp(z, [0.468, 0.632, 0.706], [0.50, 0.592, 0.57])
        half += sweep([((f_nose(q, z) - 0.030, q, z), (1, 0.2 * q, 0)) for q in np.linspace(0, end, 10)], oval(0.008, 0.0035, 8), dark, True)
    for q in np.linspace(0.035, 0.525, 15):
        half += sweep([((f_nose(q, z) - 0.034, q, z), (1, 0, 0)) for z in np.linspace(0.478, 0.703, 4)], oval(0.008, 0.0030, 8), dark, True)
    for z in (0.275, 0.315):
        half += sweep([((f_nose(q, z) - 0.030, q, z), (1, 0.2 * q, 0)) for q in np.linspace(0, 0.54, 10)], oval(0.010, 0.006, 8), black, True)
    # a lip under the chin
    half += sweep([((f_nose(q, 0.2) + 0.012, q, 0.178), (1, 1.5 * (q / 0.85) ** 3, 0)) for q in np.linspace(0, 0.84, 24)], oval(0.040, 0.009, 12), black, True)
    # four tail pipes
    for q in (0.50, 0.615):
        half += turned([((-0.10, 0.044), (0.0, 0.046), chrome), ((0.0, 0.046), (0.002, 0.039), chrome), ((0.002, 0.039), (-0.08, 0.038), black)], np.array([float(f_end(q, 0.32)) - 0.02, q, 0.315]), 40, -1.0)
    # mirrors
    a, b = np.meshgrid(np.linspace(0, np.pi, 17), np.linspace(0, 2 * np.pi, 33), indexing="ij")
    sg = lambda q, e: np.sign(q) * np.abs(q) ** e
    p = np.stack([0.075 * sg(np.cos(a), 0.7), 0.100 * sg(np.sin(a), 0.7) * sg(np.cos(b), 0.8), 0.060 * sg(np.sin(a), 0.7) * sg(np.sin(b), 0.8)], 2)
    p[..., 0] = np.maximum(p[..., 0], -0.040)
    p[..., 0] -= 0.22 * p[..., 1]
    q = lambda a: np.concatenate([np.stack([a[:-1, :-1], a[1:, :-1], a[1:, 1:]], 2), np.stack([a[:-1, :-1], a[1:, 1:], a[:-1, 1:]], 2)]).reshape(-1, 3, 3)
    t = q(p)
    t = t[np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) > 1e-9]
    m = t / np.array([0.075, 0.100, 0.060]) ** 2
    m /= np.linalg.norm(m, axis=2, keepdims=True)
    face = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    wrong = (face * m.sum(1)).sum(1) < 0
    t[wrong], m[wrong], face[wrong] = t[wrong][:, ::-1], m[wrong][:, ::-1], -face[wrong]
    face /= np.linalg.norm(face, axis=1, keepdims=True)
    flat = face[:, 0] < -0.93
    m[flat] = face[flat][:, None]
    at_ = np.array([0.50, 0.945, 1.060])
    half += [(t[~flat] + at_, m[~flat], paint), (t[flat] + at_, m[flat], look(MIRROR, SILVER, 0.02, 1))]
    half += sweep([((0.50, 0.77 + 0.10 * k, 0.985 + 0.045 * k), (1, 0, 0)) for k in np.linspace(0, 1, 5)], oval(0.040, 0.014, 12), black, True)
    # the pull on the door, and the markers at each corner
    half += sweep([((x, float(side(np.array(x), np.array(0.90))) + 0.012 * np.sqrt(np.clip(np.sin((x + 0.52) / 0.22 * np.pi), 0, 1)) + 0.001, 0.90), (0, 1, 0.2)) for x in np.linspace(-0.52, -0.30, 12)], oval(0.007, 0.013, 10), paint, True)
    for x, z, l in ((2.02, 0.565, look(LENS, AMBER)), (-2.20, 0.66, look(LENS, RED))):
        half += sweep([((x + d, float(side(np.array(x + d), np.array(z))) + 0.002, z), (0, 1, 0)) for d in np.linspace(-0.05, 0.05, 5)], oval(0.004, 0.011, 10), l, True)
    for c in (WB, -WB):
        half += alloy(np.array([c, 0.805, R]), R)
    keep("mustang26", twice(half), [board(float(f_end(0, 0.585)) + 0.030, 0.585)])


def alloy(at_, R):
    """Ten thin spokes in pairs, dark, over a drilled brake."""
    w, rim, r0 = 0.125, 0.246, look(WHEEL, (0.30, 0.30, 0.31), 0.3, 1)
    t = [((-w, 0.235), (-w - 0.004, 0.29), tire), ((-w - 0.004, 0.29), (-w + 0.012, R - 0.010), tire), ((-w + 0.012, R - 0.010), (-w + 0.024, R), tire), ((-w + 0.024, R), (w - 0.024, R), tire), ((w - 0.024, R), (w - 0.010, R - 0.010), tire), ((w - 0.010, R - 0.010), (w + 0.004, 0.300), tire), ((w + 0.004, 0.300), (w - 0.002, 0.262), tire), ((w - 0.002, 0.262), (w - 0.010, 0.252), tire)]
    b = [((w - 0.012, 0.254), (w - 0.004, 0.250), r0), ((w - 0.004, 0.250), (w - 0.008, 0.242), r0), ((w - 0.008, 0.242), (w - 0.030, 0.234), r0), ((w - 0.030, 0.234), (-0.02, 0.226), r0)]
    disc = [((0.012, 0.178), (0.014, 0.176), satin), ((0.014, 0.176), (0.014, 0.105), satin), ((0.014, 0.105), (0.030, 0.100), black), ((0.030, 0.100), (0.030, 0.0), black), ((-0.03, 0.230), (-0.03, 0.170), black)]
    y = lambda r: w - 0.014 - 0.040 * np.clip(1 - r / 0.236, 0, 1) ** 0.8
    r = np.linspace(0.238, 0.0, 17)
    face = [((y(p), p), (y(q), q), r0) for p, q in zip(r[:-1], r[1:])]
    out = spun(t + b + disc, at_, 1, 96)
    v, n = [np.concatenate(q) for q in zip(*[(a, b) for a, b, _ in spun(face, at_, 1, 120)])]

    def gaps(x, y, z):
        dx, dz = x - at_[0], z - at_[2]
        r, a = np.hypot(dx, dz), np.arctan2(dz, dx) + 0.3
        # five pairs: each spoke splits on its way out
        a = np.abs((a + np.pi / 5) % (2 * np.pi / 5) - np.pi / 5)
        mid = np.interp(r, [0.06, 0.236], [0.17, 0.235])
        spoke = np.abs(a - mid) * r - np.interp(r, [0.05, 0.236], [0.017, 0.0115])
        hub = r - 0.066
        ring = 0.226 - r
        return np.minimum(-np.minimum(np.minimum(spoke, hub), ring), 9)

    def nut(x, y, z):
        dx, dz = x - at_[0], z - at_[2]
        r, a = np.hypot(dx, dz), (np.arctan2(dz, dx) + 0.3) % (2 * np.pi / 5) - np.pi / 5
        return np.minimum(np.hypot(a * r, r - 0.052) - 0.008, r - 0.030)

    v, n, more = hole(v, n, gaps, (0, -0.024, 0), lambda *q: np.ones(len(q[0]), bool), r0, back=False)
    # a caliper, red as the fast ones have
    c = []
    a = np.linspace(-0.45, 0.45, 9) + np.pi * 0.0
    for u, l in ((0.0, look(STRIPE, (0.35, 0.012, 0.010), 0.4)),):
        c += sweep([((at_[0] - np.cos(k) * 0.150, at_[1] + 0.026, at_[2] + np.sin(k) * 0.150), (-np.cos(k), 0, np.sin(k))) for k in a], oval(0.032, 0.022, 12), l, True)
    return out + more + c + dressed(v, n, lambda x, y, z, *_: np.where(nut(x, y, z) < 0, 1, 0), [r0, black], [(nut, (0,))], 0.003)


if __name__ == "__main__":
    ALL = {"vette69": vette69, "mustang26": mustang26}
    for k in sys.argv[2:] or ALL:
        ALL[k]()
