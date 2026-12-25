"""Light that never changes, worked out once: how much of the sun each corner
sees and what the sky and the lit rock round it send back, by tracing rays
through the real geometry. Written as one file the game reads whole."""
import pickle
import struct
import sys
import time
from multiprocessing import Pool

import numpy as np
import OpenEXR
from embreex import rtcore_scene as rs
from embreex.mesh_construction import TriangleMesh
from numba import njit, prange

from nz import pn
from rock import fb, sm, blocks

SRC, OUT = sys.argv[1], sys.argv[2]
AZ, EL = np.radians(62), np.radians(31)
SUN = np.array([np.cos(EL) * np.cos(AZ), np.cos(EL) * np.sin(AZ), np.sin(EL)])
# as the mockups' sun: 22 W, warmed by the air it came through
_t = np.exp(-0.22 / np.sin(EL) * 0.55)
SUNC = 22 * np.array([1, 0.84 * _t**0.35, 0.62 * _t**0.8 + 0.08])
RAYS = int(sys.argv[3]) if len(sys.argv) > 3 else 48


@njit(inline="always")
def mixc(c, a, b, d, w):
    return c[0] + (a - c[0]) * w, c[1] + (b - c[1]) * w, c[2] + (d - c[2]) * w


@njit(parallel=True, cache=True)
def paint(P, N):
    """The rock's colour a metre at a time (scans add the rest), and how much
    of each spot is soil and scree rather than bare rock."""
    n = len(P)
    C = np.empty((n, 4), np.float32)
    for i in prange(n):
        x, y, z = P[i]
        w = fb(x / 80, y / 80, z / 80, 3, 201)
        t = z + x * 0.06 + y * 0.03 + w * 14
        b = 0.5 + 0.55 * (pn(0.3, 0.7, t / 23.0, 202) + 0.6 * pn(0.3, 5.7, t / 8.0, 203) + 0.35 * pn(4.3, 0.7, t / 2.6, 204))
        b = min(max(b, 0.0), 1.0)
        # dark brown, tan, red brown, pale buff
        if b < 0.4:
            k = b / 0.4
            c = (0.17 + 0.13 * k, 0.108 + 0.10 * k, 0.072 + 0.07 * k)
        elif b < 0.62:
            k = (b - 0.4) / 0.22
            c = (0.30 + 0.08 * k, 0.208 + 0.055 * k, 0.142 + 0.03 * k)
        else:
            k = (b - 0.62) / 0.38
            c = (0.38 + 0.10 * k, 0.263 + 0.11 * k, 0.172 + 0.10 * k)
        tone = 1 + 0.55 * fb(x / 26, y / 26, z / 26, 4, 205)
        grey = sm(-0.1, 0.5, fb(x / 44, y / 44, z / 44, 4, 206)) * 0.45
        g = (c[0] + c[1] + c[2]) / 3
        c = mixc(c, g * 1.03, g * 0.98, g * 0.90, grey)
        # desert varnish run down the steep faces
        st = 1 - abs(N[i, 2])
        v = sm(0.02, 0.45, fb(x / 7, y / 7, z / 95, 4, 207)) * sm(0.35, 0.8, st) * 0.72
        c = mixc(c, 0.066, 0.052, 0.045, v)
        # pale salts below the seeps
        s = sm(0.25, 0.6, fb(x / 4, y / 4, z / 60, 4, 208)) * sm(0.5, 0.9, st) * 0.35
        c = mixc(c, 0.50, 0.45, 0.38, s)
        f = N[i, 2] + 0.42 * fb(x / 13, y / 13, z / 13, 4, 209)
        soil = sm(0.66, 0.86, f)
        q = sm(-0.2, 0.35, fb(x / 24, y / 24, z / 24, 4, 210))
        a = (0.30 - 0.10 * q, 0.232 - 0.055 * q, 0.158 - 0.055 * q)
        # dry grass and brush
        g2 = sm(0.02, 0.35, fb(x / 3.2, y / 3.2, z / 3.2, 3, 211) + 0.5 * fb(x / 30, y / 30, 0.0, 2, 212)) * sm(0.8, 0.95, f)
        a = mixc(a, 0.092, 0.092, 0.046, g2 * 0.75)
        c = mixc((c[0] * tone, c[1] * tone, c[2] * tone), a[0], a[1], a[2], soil)
        # the old water line, bleached white along the lake
        if x < 6:
            u = sm(0, 3, z - 199.0) * (1 - sm(5.5, 7.5, z - 200 + 1.2 * fb(x / 9, y / 9, 0.5, 2, 213)))
            c = mixc(c, 0.56, 0.52, 0.46, u * 0.8)
        # damp and dark by the river
        d = 1 - sm(-7.0, 1.5 + 2 * fb(x / 5, y / 5, 0.5, 2, 214), z)
        c = mixc(c, c[0] * 0.38, c[1] * 0.38, c[2] * 0.38, d if x > 0 else 0.0)
        C[i, 0], C[i, 1], C[i, 2], C[i, 3] = c[0], c[1], c[2], soil
    return np.clip(C, 0.004, 0.9)


def env():
    with OpenEXR.File("/root/bake/env.exr") as e:
        a = np.array(e.parts[0].channels["RGB"].pixels).astype(np.float32)
    # the picture runs a little under the horizon
    h = a.shape[0]
    top = a[: a.shape[1] // 4]
    return top, a


TOP, _ = env()
k = 8
LOW = TOP[: TOP.shape[0] // k * k].reshape(TOP.shape[0] // k, k, TOP.shape[1] // k, k, 3).mean((1, 3))


def sky(d):
    az = np.arctan2(d[:, 1], d[:, 0])
    u = (0.5 - az / (2 * np.pi)) % 1.0
    el = np.arcsin(np.clip(d[:, 2], -1, 1))
    j = np.clip(((1 - np.maximum(el, 0) / (np.pi / 2)) * LOW.shape[0]).astype(int), 0, LOW.shape[0] - 1)
    c = LOW[j, np.minimum((u * LOW.shape[1]).astype(int), LOW.shape[1] - 1)]
    return np.where(el[:, None] < 0, c * 0.35, c)


def basis(n):
    s = np.where(n[:, 2] >= 0, 1.0, -1.0)
    a = -1 / (s + n[:, 2])
    b = n[:, 0] * n[:, 1] * a
    return np.stack([1 + s * n[:, 0] ** 2 * a, s * b, -s * n[:, 0]], 1), np.stack([b, s + n[:, 1] ** 2 * a, -n[:, 1]], 1)


def cast(o, d, dist=False):
    r = SC.run(o.astype(np.float32), d.astype(np.float32), output=True)
    return (r["primID"], r["u"], r["v"]) if not dist else r


def suns(a):
    i0, i1 = a
    p, n = P[i0:i1], N[i0:i1]
    rng = np.random.default_rng(i0)
    out = np.zeros(len(p), np.float32)
    o = p + n * 0.12 + SUN * 0.05
    m = 6
    for q in range(m):
        d = SUN + rng.normal(0, 0.0035, (len(p), 3))
        out += cast(o, d / np.linalg.norm(d, axis=1, keepdims=True))[0] < 0
    return out / m


def skies(a):
    i0, i1, m = a
    p, n = P[i0:i1].astype(np.float64), N[i0:i1].astype(np.float64)
    rng = np.random.default_rng(i0 + 7)
    t, b = basis(n)
    E = np.zeros((len(p), 3), np.float32)
    B = np.zeros((len(p), 3), np.float32)
    A = np.zeros(len(p), np.float32)
    o = p + n * 0.15
    r1, r2 = rng.random(len(p)), rng.random(len(p))
    for q in range(m):
        u = (r1 + q * 0.7548776662466927) % 1
        v = (r2 + q * 0.5698402909980532) % 1
        r, f = np.sqrt(u), 2 * np.pi * v
        d = t * (r * np.cos(f))[:, None] + b * (r * np.sin(f))[:, None] + n * np.sqrt(1 - u)[:, None]
        g, hu, hv = cast(o, d)
        free = g < 0
        L = np.zeros((len(p), 3), np.float32)
        L[free] = sky(d[free])
        h = ~free
        w = F[g[h]]
        k0 = (1 - hu[h] - hv[h])[:, None]
        L[h] = RAD[w[:, 0]] * k0 + RAD[w[:, 1]] * hu[h][:, None] + RAD[w[:, 2]] * hv[h][:, None]
        E += L
        A += free
        B += d * (L.mean(1) + 0.02)[:, None]
    B /= np.linalg.norm(B, axis=1, keepdims=True) + 1e-9
    return E * np.pi / m, A / m, B


def split(n, size=60000):
    return [(i, min(i + size, n)) for i in range(0, n, size)]


def normals(t):
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    return n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-12)


def outward(objs, v, f):
    """Turns every built triangle to face the side with more room, since the
    scene's makers never minded which way round they were."""
    T = np.concatenate([t for _, _, t, _ in objs])
    k = len(v)
    sc = rs.EmbreeScene()
    TriangleMesh(sc, np.concatenate([v, T.reshape(-1, 3)]).astype(np.float32), np.concatenate([f, np.arange(len(T) * 3).reshape(-1, 3) + k]).astype(np.int32))
    n, c = normals(T), T.mean(1)
    tb = basis(n)
    rng = np.random.default_rng(3)
    room = np.zeros((2, len(T)))
    for side, sg in enumerate((1, -1)):
        for _ in range(24):
            u, w = rng.random(len(T)), rng.random(len(T)) * 2 * np.pi
            r = np.sqrt(u)
            d = tb[0] * (r * np.cos(w))[:, None] + tb[1] * (r * np.sin(w))[:, None] + n * sg * np.sqrt(1 - u)[:, None]
            h = sc.run((c + n * sg * 0.03).astype(np.float32), d.astype(np.float32), query="DISTANCE")
            room[side] += np.minimum(h, 40)
    flip = room[1] > room[0] * 1.05
    print("turned", flip.sum(), "of", len(T))
    out, at = [], 0
    for name, look, t, uv in objs:
        g = flip[at : at + len(t)]
        at += len(t)
        t = t.copy()
        t[g] = t[g][:, ::-1]
        out.append((name, look, t, uv))
    return out


def damface(phi, z):
    """A spot on the wet face of the dam and the way it faces."""
    th = lambda z: 13.7 + 128 * np.clip((210 - z) / 210, 0, 1.1) ** 1.55
    r = 260 - th(z)
    dr = th(z + 0.5) - th(z - 0.5)
    p = np.stack([260 - r * np.cos(phi), r * np.sin(phi), z], -1)
    n = np.stack([np.cos(phi), -np.sin(phi), -dr], -1)
    return p, n / np.linalg.norm(n, axis=-1, keepdims=True)


if __name__ == "__main__":
    t0 = time.time()
    chunks = pickle.load(open(SRC + "/rock.pkl", "rb"))
    objs, LOOK = pickle.load(open(SRC + "/scene.pkl", "rb"))
    PS, NS, CS, AS, FS, groups = [], [], [], [], [], []
    at = 0
    for x, y, s, vx, v, nr, f in chunks:
        # the marching's own slopes point into the rock
        e = v[f]
        g = np.cross(e[:, 1] - e[:, 0], e[:, 2] - e[:, 0])
        vn = np.zeros_like(v)
        for q in range(3):
            np.add.at(vn, f[:, q], g)
        vn /= np.linalg.norm(vn, axis=1, keepdims=True) + 1e-9
        PS.append(v), NS.append(vn), FS.append(f.astype(np.int64) + at)
        groups.append(("rock", at, at + len(v), len(f), vx))
        at += len(v)
    nrock = at
    P = np.concatenate(PS)
    N = np.concatenate(NS).astype(np.float32)
    # outward is up on average
    if N[:, 2].mean() < 0:
        N = -N
        FS = [f[:, ::-1] for f in FS]
    c = paint(P.astype(np.float64), N.astype(np.float64))
    CS.append(c)
    a = np.zeros((at, 4), np.float32)
    a[:, 0] = 0.9
    AS.append(a)
    print("rock", at, round(time.time() - t0, 1), flush=True)
    PS, NS = [P], [N]
    rng = np.random.default_rng(1)
    objs = outward(objs, P, np.concatenate(FS))
    for name, look, t, uv in objs:
        if name == "dam_face":
            continue
        al, ro, me, gl, de = LOOK[look]
        n = normals(t)
        v = t.reshape(-1, 3)
        nn = np.repeat(n, 3, 0)
        u, inv = np.unique(np.round(np.concatenate([v * 200, nn * 50], 1)).astype(np.int64), axis=0, return_index=True, return_inverse=True)[1:]
        v, nn = v[u], nn[u]
        inv = inv.reshape(-1, 3)
        cc = np.tile(np.array([*al, 0.0], np.float32), (len(v), 1))
        if de == 1:
            q = v.astype(np.float64)
            m = np.array([1 + 0.45 * fb(*(p / 8), 4, 301) + 0.25 * fb(*(p / 1.3), 3, 302) for p in q], np.float32)
            st = np.array([sm(0.0, 0.5, fb(p[0] / 1.2, p[1] / 1.2, p[2] / 26, 4, 303)) for p in q], np.float32) * (np.abs(nn[:, 2]) < 0.5)
            cc[:, :3] *= (m * (1 - 0.5 * st))[:, None]
        PS.append(v.astype(np.float32)), NS.append(nn.astype(np.float32)), CS.append(cc)
        a = np.zeros((len(v), 4), np.float32)
        a[:] = (ro, me, gl / 16, de / 8)
        AS.append(a), FS.append(inv + at)
        groups.append((name, at, at + len(v), len(inv), 0))
        at += len(v)
    nshow = at
    # what light bounces from but the game draws its own way: the dam's face,
    # the lake and the river
    ph = np.linspace(-np.radians(62), np.radians(62), 500)
    z = np.linspace(-14, 210, 180)
    A_, Z_ = np.meshgrid(ph, z)
    dp, dn = damface(A_, Z_)
    i = np.arange(A_.size).reshape(A_.shape)
    q = np.stack([i[:-1, :-1], i[:-1, 1:], i[1:, 1:], i[1:, :-1]], -1).reshape(-1, 4)
    PS.append(dp.reshape(-1, 3).astype(np.float32)), NS.append(dn.reshape(-1, 3).astype(np.float32))
    CS.append(np.tile(np.array([0.33, 0.30, 0.26, 0], np.float32), (A_.size, 1)))
    FS.append(np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]) + at)
    at += A_.size
    for zz, x0, x1, w, col in ((200.0, -9000, 6, 6000, 0.03), (-7.5, 118, 6000, 70, 0.10)):
        n = 60
        X, Y = np.meshgrid(np.linspace(x0, x1, n), np.linspace(-w, w, n))
        i = np.arange(n * n).reshape(n, n)
        q = np.stack([i[:-1, :-1], i[:-1, 1:], i[1:, 1:], i[1:, :-1]], -1).reshape(-1, 4)
        PS.append(np.stack([X, Y, 0 * X + zz], -1).reshape(-1, 3).astype(np.float32))
        NS.append(np.tile(np.array([0, 0, 1], np.float32), (n * n, 1)))
        CS.append(np.tile(np.array([col, col, col, 0], np.float32), (n * n, 1)))
        FS.append(np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]) + at)
        at += n * n
    P, N, C, F = np.concatenate(PS), np.concatenate(NS), np.concatenate(CS), np.concatenate(FS).astype(np.int32)
    AX = np.concatenate(AS)
    SC = rs.EmbreeScene()
    TriangleMesh(SC, P.astype(np.float32), F)
    cast(np.zeros((1, 3)), np.array([[0, 0, 1.0]]))
    print("built", P.shape, F.shape, round(time.time() - t0, 1), flush=True)
    with Pool(4) as pool:
        V = np.concatenate(pool.map(suns, split(len(P)), 1))
    print("sun", V.mean(), round(time.time() - t0, 1), flush=True)
    E = V[:, None] * np.maximum(N @ SUN, 0)[:, None] * SUNC
    glow = np.zeros((len(P), 3), np.float32)
    first = E + np.array([5.0, 6.0, 8.0]) * 0.5
    RAD = (C[:, :3] / np.pi * first).astype(np.float32)
    for m in (10, RAYS):
        with Pool(4) as pool:
            r = pool.map(skies, [(a, b, m) for a, b in split(len(P))], 1)
        I = np.concatenate([q[0] for q in r])
        AO = np.concatenate([q[1] for q in r])
        BN = np.concatenate([q[2] for q in r])
        RAD = (C[:, :3] / np.pi * (E + I)).astype(np.float32)
        print("bounce", m, I.mean(0), AO.mean(), round(time.time() - t0, 1), flush=True)
    np.savez(SRC + "/lit.npz", P=P[:nshow], N=N[:nshow], C=C[:nshow], AX=AX, V=V[:nshow], I=I[:nshow], AO=AO[:nshow], BN=BN[:nshow], RAD=RAD, allP=P, allF=F, allN=N, nrock=nrock)
    pickle.dump((groups, [f for f in FS[: len(groups)]]), open(SRC + "/groups.pkl", "wb"), 4)
    print("saved", round(time.time() - t0, 1))
