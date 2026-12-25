"""The canyon as real geometry: a distance field round the elevation data,
broken into beds, joints and blocks, then meshed chunk by chunk, fine near the
dam and coarser further out. Z is up here; the game turns it when it loads."""
import sys

import numpy as np
from numba import njit, prange
from scipy.ndimage import map_coordinates as mc, gaussian_filter as gf
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from skimage.measure import marching_cubes

from nz import pn, _h

SRC = "/root/dam/w/"


def load():
    n, m = np.load(SRC + "near.npz"), np.load(SRC + "mid.npz")
    return n, m


@njit(inline="always")
def sm(a, b, x):
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


@njit(inline="always")
def fb(x, y, z, o, s):
    a, r, f = 1.0, 0.0, 1.0
    for k in range(o):
        r += a * pn(x * f, y * f, z * f, s + k)
        a *= 0.5
        f *= 2.03
    return r


@njit(inline="always")
def blocks(x, y, z, s, w):
    """A block's push out of the wall, with its face tilted its own way, and
    how near this spot is to the joint beside it."""
    xi, yi, zi = int(np.floor(x)), int(np.floor(y)), int(np.floor(z))
    d1, d2, v, u = 9.0, 9.0, 0.0, 0.0
    for i in range(-1, 2):
        for j in range(-1, 2):
            for k in range(-1, 2):
                h = _h(xi + i, yi + j, zi + k, s)
                ax = xi + i + (h & 1023) / 1023.0 - x
                ay = yi + j + ((h >> 10) & 1023) / 1023.0 - y
                az = zi + k + ((h >> 20) & 1023) / 1023.0 - z
                d = ax * ax + ay * ay + az * az
                if d >= d2:
                    continue
                g = _h(xi + i, yi + j, zi + k, s + 7)
                e = (g & 1023) / 1023.0 - 0.5 + 0.9 * (ax * (((g >> 10) & 255) / 255.0 - 0.5) + ay * (((g >> 18) & 255) / 255.0 - 0.5) + az * (((g >> 24) & 63) / 63.0 - 0.35))
                if d < d1:
                    d2, u = d1, v
                    d1, v = d, e
                else:
                    d2, u = d, e
    j = np.sqrt(d2) - np.sqrt(d1)
    # the step from one block to the next is as steep as the grid can hold
    m = 0.5 + 0.5 * sm(0.0, w, j)
    return v * m + u * (1 - m), j


@njit(inline="always")
def push(x, y, z, steep, vox):
    """How far the rock stands out from the smooth hill here, in metres."""
    wx = fb(x / 55, y / 55, z / 55, 3, 11) * 7
    wy = fb(x / 55 + 9, y / 55, z / 55, 3, 14) * 7
    wz = fb(x / 70, y / 70 + 5, z / 70, 3, 17) * 6
    X, Y, Z = x + wx, y + wy, z + wz
    t = Z + x * 0.06 + y * 0.03
    # massive walls here, broken ones there
    brk = sm(-0.25, 0.45, fb(X / 60, Y / 60, Z / 45, 3, 111))
    # cliff and bench: each bed stands proud at its top and is cut back below
    q = t / 41.0 + 0.35 * pn(X / 130, Y / 130, 0.5, 113)
    f = q - np.floor(q)
    amp = 4.0 + 4.0 * pn(np.floor(q) * 7.3, 0.5, 0.5, 114)
    bed = amp * (sm(0.05, 0.75, f) - 1.35 * sm(0.80, 0.98, f) + 0.25)
    q2 = t / 9.7 + 0.5 * pn(X / 60, Y / 60, 3.5, 115)
    f2 = q2 - np.floor(q2)
    bed += (0.5 + brk) * 1.5 * (sm(0.0, 0.5, f2) - sm(0.78, 0.97, f2) - 0.4)
    # tall joints, then blocks between them
    c1, j1 = blocks(X / 21, Y / 21, Z / 75, 31, 1.6 * vox / 21)
    c2, j2 = blocks(X / 8.5, Y / 8.5, Z / 23, 41, 1.6 * vox / 8.5)
    rock = bed + c1 * 11.0 + c2 * (2.5 + 3.5 * brk) - (0.8 + 1.4 * brk) * np.exp(-j2 * 14.0) - 1.5 * np.exp(-j1 * 22.0)
    if vox < 3:
        b, jb = blocks(X / 3.4, Y / 3.4, Z / 4.6, 51, 1.6 * vox / 3.4)
        rock += b * (0.35 + 1.9 * brk) - (0.12 + 0.6 * brk) * np.exp(-jb * 11.0)
    if vox < 1.6:
        c, jc = blocks(x / 1.6, y / 1.6, z / 1.5, 61, 1.6 * vox / 1.6)
        rock += c * (0.15 + 0.6 * brk)
    rock += fb(x / 11, y / 11, z / 15, 4, 71) * (0.7 + 0.8 * brk)
    # gullies down the walls
    gl = 1 - abs(fb((x + wy * 2) / 62, (y + wx * 2) / 62, z / 260, 3, 81)) * 3.0
    rock -= max(gl, 0.0) ** 2 * 8.0
    # slopes: hummocks and fallen boulders
    soft = fb(x / 14, y / 14, z / 14, 4, 91) * 1.6
    if vox < 3:
        e, je = blocks(x / 5.2, y / 5.2, z / 5.2, 95, 1.6 * vox / 5.2)
        if e > 0.22:
            soft += min(je * 5.0, 1.3) * min((e - 0.22) * 9, 1.0) * 1.3
    return min(max(soft + (rock - soft) * steep, -21.0), 21.0)


@njit(parallel=True, cache=True)
def field(x0, y0, z0, vox, nx, ny, nz, H, G, Q):
    """The field on a chunk's grid; H and G are the hill's height and slope,
    and Q how rough it's let be."""
    F = np.empty((nx, ny, nz), np.float32)
    for i in prange(nx):
        x = x0 + i * vox
        for j in range(ny):
            y = y0 + j * vox
            h, g = H[i, j], G[i, j]
            k = 1.0 / np.sqrt(1 + g * g)
            st = sm(0.42, 0.95, g + 0.35 * fb(x / 40, y / 40, h / 40, 3, 101))
            for q in range(nz):
                z = z0 + q * vox
                d = (z - h) * k
                F[i, j, q] = d if abs(d) > 24 else d - push(x, y, z, st, vox) * Q[i, j]
    return F


class Hill:
    def __init__(s):
        s.n, s.m = load()
        s.nh = gf(s.n["H"], 3.5)
        s.mh = gf(s.m["H"], 1.2)
        s.far = np.load(SRC + "far.npz")

    def h(s, X, Y):
        f, m, n = s.far, s.m, s.n
        H = mc(f["H"], [(Y - f["y"][0]) / 40.0, (X - f["x"][0]) / 40.0], order=1, mode="nearest")
        for d, h, st, bl in ((m, s.mh, 6.0, 60.0), (n, s.nh, 2.0, 24.0)):
            x0, x1, y0, y1 = d["x"][0], d["x"][-1], d["y"][0], d["y"][-1]
            e = np.minimum(np.minimum(X - x0, x1 - X), np.minimum(Y - y0, y1 - Y))
            w = np.clip(e / bl, 0, 1)
            H = H * (1 - w) + w * mc(h, [(Y - y0) / st, (X - x0) / st], order=3, mode="nearest")
        return H

    def rough(s, X, Y):
        return np.ones_like(X)


def chunk(hill, x0, y0, size, vox):
    """One column of rock: its corners and faces, or nothing under the lake."""
    n = int(size / vox) + 2
    x = x0 + np.arange(-1, n + 2) * vox
    y = y0 + np.arange(-1, n + 2) * vox
    X, Y = np.meshgrid(x, y, indexing="ij")
    H = hill.h(X, Y)
    e = 3.0
    G = np.hypot(hill.h(X + e, Y) - hill.h(X - e, Y), hill.h(X, Y + e) - hill.h(X, Y - e)) / (2 * e)
    G = np.minimum(G, 6.0)
    # nothing's seen deep under the lake
    lo, hi = H.min() - 28, H.max() + 28
    if x0 + size < -40:
        if H.max() < 185:
            return None
        lo = max(lo, 184.0)
    lo = np.floor(lo / vox) * vox
    F = field(x[0], y[0], lo, vox, len(x), len(y), int((hi - lo) / vox) + 2, H, G, hill.rough(X, Y))
    if F.min() > 0 or F.max() < 0:
        return None
    v, f, nr, _ = marching_cubes(F, 0.0, spacing=(vox,) * 3)
    v = v + np.array([x[0], y[0], lo])
    # keep the chunk's own faces, a hair over its edge so none show a gap
    c = v[f].mean(1)
    keep = (c[:, 0] > x0 - vox * 0.3) & (c[:, 0] < x0 + size + vox * 0.3) & (c[:, 1] > y0 - vox * 0.3) & (c[:, 1] < y0 + size + vox * 0.3)
    f = f[keep]
    if not len(f):
        return None
    # no crumbs left hanging in the air
    g = coo_matrix((np.ones(len(f) * 2, np.int8), (np.r_[f[:, 0], f[:, 1]], np.r_[f[:, 1], f[:, 2]])), shape=(len(v), len(v)))
    _, lab = connected_components(g, directed=False)
    big = np.bincount(lab[f[:, 0]], minlength=lab.max() + 1) > 1200 / vox
    f = f[big[lab[f[:, 0]]]]
    if not len(f):
        return None
    u, inv = np.unique(f, return_inverse=True)
    v = v[u]
    nr = nr[u]
    f = inv.reshape(-1, 3)
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    if (np.cross(b - a, c - a) * nr[f[:, 0]]).sum(1).mean() < 0:
        f = f[:, ::-1]
    return v.astype(np.float32), nr.astype(np.float32), f.astype(np.uint32)


def rings():
    """(x, y, size, voxel) for every chunk, fine where the pilot flies."""
    out = []
    fine = (-64, 448, -320, 320)
    near = (-448, 768, -576, 576)
    mid = (-1536, 4224, -1536, 1536)
    for x in range(near[0], near[1], 64):
        for y in range(near[2], near[3], 64):
            inside = fine[0] <= x < fine[1] and fine[2] <= y < fine[3]
            out.append((x, y, 64, 1.0 if inside else 2.0))
    for x in range(mid[0], mid[1], 192):
        for y in range(mid[2], mid[3], 192):
            if near[0] <= x < near[1] and near[2] <= y < near[3]:
                # the mid ring's chunks don't line up with the near one's
                continue
            out.append((x, y, 192, 5.0))
    return out


if __name__ == "__main__":
    import time

    hill = Hill()
    t = time.time()
    R = rings()
    if len(sys.argv) > 2:  # a quick look at the walls beside the dam
        R = [r for r in R if r[3] < 3 and -130 <= r[0] < 330 and abs(r[1]) < 330]
    V = N = F = 0
    C = []
    for x, y, s, vx in R:
        c = chunk(hill, x, y, s, vx)
        if c is None:
            continue
        C.append((x, y, s, vx, *c))
    print(len(C), "chunks", sum(len(c[4]) for c in C), "corners", sum(len(c[6]) for c in C), "faces", round(time.time() - t), "s")
    for vx in (1.0, 2.0, 5.0):
        print(vx, sum(len(c[6]) for c in C if c[3] == vx))
    import pickle

    pickle.dump(C, open(sys.argv[1], "wb"), 4)
