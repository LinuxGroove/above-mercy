"""Mercy's own light: levels the valley floor under the town, works out what
the sky, the canyon and the town itself send back to every corner, and draws
the sun's shadow as one sharp picture, since the sun never moves. Needs the
canyon's light done first (lit.npz), town.pkl and trees.pkl."""
import pickle
import struct
import sys
import time

import numpy as np

SRC, OUT = sys.argv[1], sys.argv[2]
RAYS = int(sys.argv[3]) if len(sys.argv) > 3 else 40
sys.argv = [sys.argv[0], SRC, OUT]
import light as L
import zstandard
from embreex import rtcore_scene as rs
from embreex.mesh_construction import TriangleMesh
from multiprocessing import Pool
from PIL import Image
from rock import Hill, chunk

YM = 96.0
# where the town stands: two flat stretches either side of the river
LOTS = ((860, 1500, 50, 236), (900, 1500, -238, -52))
# the canyon's own chunks here are left out of the game for these
VALLEY = (768, 1536, -384, 384)


def ground(x):
    return -0.004 * x - 0.6


class Valley(Hill):
    def lot(s, X, Y):
        """How far outside the town a spot is; less than nothing is inside."""
        d = None
        for x0, x1, y0, y1 in LOTS:
            a, b = np.maximum(x0 - X, X - x1), np.maximum(y0 - Y, Y - y1)
            e = np.hypot(np.maximum(a, 0), np.maximum(b, 0)) + np.minimum(np.maximum(a, b), 0)
            d = e if d is None else np.minimum(d, e)
        return d

    def near(s, d):
        k = np.clip(1 - d / 28, 0, 1)
        return k * k * (3 - 2 * k)

    def h(s, X, Y):
        d = s.lot(X, Y)
        k = s.near(d)
        want = ground(X) - 0.05 - np.clip(-d / 4, 0, 1) * 1.6
        return super().h(X, Y) * (1 - k) + want * k

    def rough(s, X, Y):
        return 1 - s.near(s.lot(X, Y) - 4)


VT = np.dtype([("p", "<f4", 3), ("n", "<i2", 4), ("c", "u1", 4), ("l", "u1", 4), ("b", "i1", 4), ("a", "u1", 4)])


def turn(a):
    return np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1)


def u8(a):
    return np.round(np.clip(a, 0, 1) * 255)


def write(name, parts):
    raw = [struct.pack("<I", len(parts))]
    for o, g in parts:
        raw += [struct.pack("<II", len(o), g.size), o.tobytes(), g.astype("<u4").tobytes()]
    raw = b"".join(raw)
    c = zstandard.ZstdCompressor(level=12, threads=4).compress(raw)
    open(f"{OUT}/{name}.mesh", "wb").write(c)
    print(name, sum(len(o) for o, _ in parts), "corners", sum(g.size // 3 for _, g in parts), "faces", round(len(raw) / 1e6), "MB", round(len(c) / 1e6, 1), "MB packed", flush=True)


# what cars are painted, roughly as often as they are; the last is dice
PAINTS = [
    (0.62, 0.62, 0.60), (0.60, 0.59, 0.55), (0.36, 0.37, 0.38), (0.33, 0.33, 0.34), (0.055, 0.06, 0.065), (0.008, 0.008, 0.010),
    (0.012, 0.012, 0.014), (0.21, 0.012, 0.012), (0.085, 0.008, 0.014), (0.012, 0.030, 0.095), (0.016, 0.065, 0.18), (0.014, 0.055, 0.038),
    (0.34, 0.27, 0.17), (0.16, 0.13, 0.095), (0.030, 0.13, 0.13),
]


# the ones worth stopping for: who's in which spot, in what, and whether
# there's metal in the paint
SHOW = {
    16: ("zz_camaro", (0.62, 0.34, 0.012), False), 17: ("zz_cobra", (0.007, 0.032, 0.20), True), 18: ("zz_mustang", (0.30, 0.012, 0.010), False),
    12: ("zz_corvette", (0.44, 0.085, 0.008), True), 24: ("zz_vette69", (0.68, 0.68, 0.66), False), 23: ("zz_mustang26", (0.004, 0.10, 0.12), True),
}


def park(spots):
    """Which car stands in each spot, in what paint, and its triangles there."""
    about = pickle.load(open(SRC + "/cars.pkl", "rb"))
    rng = np.random.default_rng(21)
    names = [a[0] for a in about]
    usual = sum(not n.startswith("zz_") for n in names)
    out, was = [], []
    for spot, (piece, M) in enumerate(spots):
        # none like the last few along
        k = next(k for k in rng.permutation(usual) if k not in was)
        was = (was + [k])[-5:]
        paint = np.array(PAINTS[int(rng.integers(len(PAINTS)))]) * rng.uniform(0.85, 1.1)
        dice = None
        if spot in SHOW:
            name, paint, metal = SHOW[spot]
            k = names.index(name)
            # dice that car.wesl reads as clean, with or without flakes
            dice = 0.0785 if metal else 0.002
        name, lo, hi, v, c, kind = about[k]
        # they were made to face down the street the way it's driven, on the right
        east = M[1, 3] < YM
        a = (0.0 if east else np.pi) + rng.normal(0, 0.012)
        x, y = M[0, 3], YM + (-1 if east else 1) * (6.02 - (hi[1] - lo[1]) / 2 - abs(rng.normal(0.12, 0.08)))
        R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
        at = np.array([x, y, ground(x) + 0.012])
        c = np.where((kind == 0)[:, None], paint, c)
        out.append({"model": int(k), "piece": piece, "at": at, "turn": a, "paint": paint, "dice": dice, "lo": lo, "hi": hi, "v": v @ R.T + at, "c": c, "R": R})
    return out


# which room (rooms.py) each sign on Main Street stands over, in the order the
# shops were put up
BEHIND = [1, 0, 2, 3, 1, 11, 4, 5, 6, 7, 8, 9, 10, 5, 2, 0, 5, 9]


def rooms(objs, kinds, tv, tc, tp, tint):
    """A pane keeps where it is in its building in place of a color: how far
    along, how wide the building is, and which room is behind it."""
    width = {}
    for base, piece, v, _, _ in objs:
        if base == "body":
            width[piece] = v[..., 0].min(), v[..., 0].max()
    shops = [k for k, sort in enumerate(kinds) if sort == "shop"]
    pane = tc[:, 6] == 6
    tint[pane, 1] = 0
    for k, piece in enumerate(shops):
        g = pane & (tp == piece)
        x0, x1 = width[piece]
        up = np.floor((tv[g, 2] - ground(tv[g, 0]) - 4.26) / 3.6).astype(int) + 1
        room = np.where(up <= 0, BEHIND[k % len(BEHIND)], 12 + (k * 7 + up * 3 + k // 5) % 4)
        # kept as roots, which is how colors are written
        tint[g, :3] = np.stack([(tv[g, 0] - (x0 + x1) / 2) / 16 + 0.5, np.full(g.sum(), (x1 - x0) / 32), room / 255], 1) ** 2


def _rows(j):
    return rows(j)


def _air(j):
    return air(j)


if __name__ == "__main__":
    t0 = time.time()
    said = lambda *a: print(*a, round(time.time() - t0, 1), flush=True)
    # the canyon as it was lit, but for the chunks that give way to the valley
    d = np.load(SRC + "/lit.npz")
    allP, allF, RAD0 = d["allP"], d["allF"], d["RAD"]
    groups, _ = pickle.load(open(SRC + "/groups.pkl", "rb"))
    keep = np.ones(len(allF), bool)
    at = 0
    for name, a, b, nf, vx in groups:
        m = allP[a:b, :2].min(0) + allP[a:b, :2].max(0)
        if name == "rock" and vx == 5.0 and VALLEY[0] < m[0] / 2 < VALLEY[1] and VALLEY[2] < m[1] / 2 < VALLEY[3]:
            keep[at : at + nf] = False
        at += nf
    print("canyon's faces left out", (~keep).sum())
    allF = allF[keep]
    # the valley
    hill = Valley()
    P, N, C, F = [], [], [], []
    at = 0
    spans = []
    for x in range(VALLEY[0], VALLEY[1], 192):
        for y in range(VALLEY[2], VALLEY[3], 192):
            c = chunk(hill, x, y, 192, 2.4)
            if c is None:
                continue
            v, _, f = c
            e = v[f]
            g = np.cross(e[:, 1] - e[:, 0], e[:, 2] - e[:, 0])
            vn = np.zeros_like(v)
            for q in range(3):
                np.add.at(vn, f[:, q], g)
            vn /= np.linalg.norm(vn, axis=1, keepdims=True) + 1e-9
            if vn[:, 2].mean() < 0:
                vn, f = -vn, f[:, ::-1]
            P.append(v), N.append(vn), F.append(f.astype(np.int64) + at)
            spans.append((at, at + len(v)))
            at += len(v)
    P, N = np.concatenate(P), np.concatenate(N).astype(np.float32)
    C = L.paint(P.astype(np.float64), N.astype(np.float64))
    nval = at
    said("valley", nval)
    # the town
    objs, kinds, stand, spots = pickle.load(open(SRC + "/town.pkl", "rb"))
    tv = np.concatenate([o[2] for o in objs])
    tn = np.concatenate([o[3] for o in objs])
    tc = np.concatenate([o[4] for o in objs])
    tp = np.concatenate([np.full(len(o[2]), o[1], np.int32) for o in objs])
    flatn = np.cross(tv[:, 1] - tv[:, 0], tv[:, 2] - tv[:, 0])
    area = np.linalg.norm(flatn, axis=1)
    g = area > 1e-7
    tv, tn, tc, tp, flatn = tv[g], tn[g], tc[g], tp[g], (flatn / np.maximum(area, 1e-12)[:, None])[g]
    turned = L.outward([("town", 0, tv, tc)], P, np.concatenate(F))[0][2]
    flip = (turned[:, 0] != tv[:, 0]).any(1)
    # most things were made the right way round, and only look better turned
    # where they stand against the shop next door: those stay as they came.
    # The rest go wall by wall
    which = np.concatenate([np.full(len(o[2]), k) for k, o in enumerate(objs)])[g]
    plane = np.column_stack([which, np.round(flatn * 50), np.round((flatn * tv[:, 0]).sum(1) * 50)]).astype(np.int64)
    _, wall = np.unique(plane, axis=0, return_inverse=True)
    wall = wall.ravel()
    sound = np.bincount(which, area[g] * flip) < 0.4 * np.bincount(which, area[g])
    most = np.bincount(wall, area[g] * flip) > 0.5 * np.bincount(wall, area[g])
    wrong = (most[wall] & ~sound[which]) != flip
    print("turned back", wrong.sum())
    flip ^= wrong
    turned[wrong] = turned[wrong][:, ::-1]
    # cloth is seen from both sides, so it's all left the one way round
    cloth = np.concatenate([np.full(len(o[2]), o[0] == "banner") for o in objs])[g]
    flip &= ~cloth
    turned[cloth] = tv[cloth]
    flatn[flip] *= -1
    tv = turned
    tn[flip] = tn[flip][:, ::-1]
    # each corner's own facing, the right way out
    tn *= np.sign((tn * flatn[:, None]).sum(2, keepdims=True) + 1e-9)
    # plain boxes came rounded off at their corners: flat walls are flat
    bent = np.zeros(wall.max() + 1)
    np.maximum.at(bent, wall, (1 - (tn * flatn[:, None]).sum(2)).max(1))
    square = bent[wall] > 0.29
    print("made flat", square.sum())
    tn[square] = flatn[square][:, None]
    v, n = tv.reshape(-1, 3), tn.reshape(-1, 3)
    key = np.concatenate([np.round(v * 250), np.round(n * 40), np.repeat(np.round(tc * 200), 3, 0), np.repeat(tp, 3)[:, None]], 1).astype(np.int32)
    key = np.ascontiguousarray(key).view(np.dtype((np.void, key.dtype.itemsize * key.shape[1]))).ravel()
    _, one, inv = np.unique(key, return_index=True, return_inverse=True)
    inv = inv.reshape(-1, 3)
    tv, tn, tc, tp = v[one], n[one].astype(np.float32), np.repeat(tc, 3, 0)[one], np.repeat(tp, 3)[one]
    ntown = len(tv)
    said("town", ntown, len(inv))
    # the trees, whole, for the rays
    trees = pickle.load(open(SRC + "/trees.pkl", "rb"))
    rng = np.random.default_rng(6)
    TP, TF, TC, TUV = [], [], [], []
    at = nval + ntown
    for i, M in stand:
        t = trees[i][1]
        f = t["f"]
        TP.append(t["p"] @ M[:3, :3].T + M[:3, 3])
        TC.append(t["c"] * np.where(t["l"][:, 2:3] > 0.9, [[0.085, 0.15, 0.055]], [[0.10, 0.085, 0.07]]))
        TUV.append(t["l"])
        TF.append(f + at)
        at += len(t["p"])
    parked = park(spots)
    for c in parked:
        v, col = c["v"].reshape(-1, 3), np.repeat(c["c"], 3, 0)
        TP.append(v)
        TC.append(col)
        TUV.append(np.zeros((len(v), 4)))
        TF.append(np.arange(len(v)).reshape(-1, 3) + at)
        at += len(v)
    TP, TF, TC, TUV = [np.concatenate(q) for q in (TP, TF, TC, TUV)]
    said("trees and cars", len(TP), len(TF))
    # everything the rays can hit; the canyon last, so its light can be put
    # straight in
    own = nval + ntown
    P = np.concatenate([P, tv]).astype(np.float32)
    N = np.concatenate([N, tn]).astype(np.float32)
    al = np.concatenate([C[:, :3], tc[:, :3], TC, np.zeros((len(allP), 3))])
    F2 = np.concatenate([np.concatenate(F), inv + nval, TF, allF + own + len(TP)]).astype(np.int32)
    ALL = np.concatenate([P, TP.astype(np.float32), allP.astype(np.float32)])
    ntri = len(np.concatenate(F)), len(inv), len(TF)
    del allF, d
    # for the town's own light leaves are let through half the time, by leaving
    # out half the cards
    leaf = np.zeros(len(F2), bool)
    leaf[ntri[0] + ntri[1] : ntri[0] + ntri[1] + ntri[2]] = TUV[TF[:, 0] - own, 2] > 0.9
    card = np.zeros(len(F2), bool)
    card[leaf] = np.repeat(rng.random(leaf.sum() // 2 + 1) < 0.40, 1)[(F2[leaf][:, 0] - F2[leaf][:, 0].min()) // 4 % (leaf.sum() // 2 + 1)]
    F3 = F2[~card]
    L.P, L.N, L.F = P, N, F3
    L.SC = rs.EmbreeScene()
    TriangleMesh(L.SC, ALL, F3)
    L.cast(np.zeros((1, 3)), np.array([[0, 0, 1.0]]))
    said("built", len(F3))
    with Pool(4) as pool:
        V = np.concatenate(pool.map(L.suns, L.split(own), 1))
    said("sun", V[:nval].mean(), V[nval:].mean())
    E = V[:, None] * np.maximum(N @ L.SUN, 0)[:, None] * L.SUNC
    glow = np.zeros((own, 3), np.float32)
    warm = (tc[:, 6] == 8) & (tc[:, 7] > 0.45) | (tc[:, 6] == 6) & (tc[:, 7] > 0.80)
    glow[nval:][warm] = np.array([1, 0.60, 0.27]) * 2.2
    glow[nval:] += (tc[:, :3] * tc[:, 5:6]).astype(np.float32)
    RAD = np.zeros((len(ALL), 3), np.float32)
    RAD[own + len(TP) :] = RAD0
    RAD[own : own + len(TP)] = TC / np.pi * 9.0
    RAD[:own] = al[:own] / np.pi * (E + np.array([5.0, 6.0, 8.0]) * 0.45) + glow
    L.RAD = RAD
    for m in (8, RAYS):
        with Pool(4) as pool:
            r = pool.map(L.skies, [(a, b, m) for a, b in L.split(own)], 1)
        I, AO, BN = [np.concatenate([q[k] for q in r]) for k in range(3)]
        L.RAD[:own] = al[:own] / np.pi * (E + I) + glow
        said("bounce", m, I[nval:].mean(0), AO[nval:].mean())
    from write_smooth import smooth

    # corners buried in the building next door take the light of the ones
    # beside them, or the wall goes dark in teeth along the join
    lit = np.concatenate([I, AO[:, None], BN], 1).astype(np.float64)
    long = np.linalg.norm(np.ptp(P[inv + nval], axis=1), axis=1) > 2.0
    for _ in range(3):
        dark = lit[:, 3] < 0.006
        level = lit[:, :3].mean(1)
        s, k = np.zeros((own, 7)), np.zeros(own)
        for q in range(3):
            for o in ((q + 1) % 3, (q + 2) % 3):
                a, b = inv[:, q] + nval, inv[:, o] + nval
                g = dark[a] & (lit[b, 3] > 0.02) | (level[a] < 0.12) & (level[b] > 0.6) & long
                np.add.at(s, a[g], lit[b[g]])
                np.add.at(k, a[g], 1)
        g = k > 0
        lit[g] = s[g] / k[g, None]
        print("buried corners lit", g.sum())
    I, AO, BN = [q.astype(np.float32) for q in (lit[:, :3], lit[:, 3], lit[:, 4:7])]

    def pack(a, b, f, c, w, make):
        o = np.empty(b - a, VT)
        q = np.concatenate([I[a:b], AO[a:b, None], BN[a:b]], 1).astype(np.float32)
        q = smooth(f, q, b - a)
        o["p"] = turn(P[a:b])
        o["n"][:, :3] = np.round(np.clip(turn(N[a:b]), -1, 1) * 32767)
        o["n"][:, 3] = w
        o["c"] = u8(np.concatenate([np.sqrt(c[:, :3]), c[:, 3:4]], 1))
        o["l"] = u8(np.concatenate([np.sqrt(np.maximum(q[:, :3], 0) / 32), q[:, 3:4]], 1))
        bn = q[:, 4:7] / (np.linalg.norm(q[:, 4:7], axis=1, keepdims=True) + 1e-9)
        o["b"][:, :3] = np.round(turn(bn) * 127)
        o["b"][:, 3] = 0
        o["a"] = make
        return o

    parts = []
    for (a, b), f in zip(spans, F):
        make = np.zeros((b - a, 4), np.uint8)
        make[:, 0] = round(0.9 * 255)
        parts.append((pack(a, b, f - a, C[a:b], np.round(V[a:b] * 32767), make), f - a))
    write("valley", parts)
    make = np.stack([tc[:, 6], u8(tc[:, 4]), u8(tc[:, 5] / 16), u8(tc[:, 7])], 1)
    # in stretches along the street, so what's out of sight isn't drawn
    tint = tc.copy()
    rooms(objs, kinds, tv, tc, tp, tint)
    whole = pack(nval, own, inv, tint, tp, make)
    where = np.floor((tv[inv[:, 0], 0] - 860) / 80).clip(0, 7) + 8 * (tv[inv[:, 0], 1] > 0)
    parts = []
    for k in np.unique(where):
        f = inv[where == k]
        u, i = np.unique(f, return_inverse=True)
        parts.append((whole[u], i.reshape(-1, 3)))
    write("town", parts)
    # the trees: three sizes of each, then where they stand
    parts = []
    for t in trees:
        for q in t:
            o = np.zeros(len(q["p"]), VT)
            o["p"] = turn(q["p"])
            o["n"][:, :3] = np.round(turn(q["n"]) * 32767)
            o["c"] = u8(np.concatenate([np.sqrt(q["c"]), q["a"][:, None]], 1))
            # where on its picture in sixteen bits: the low halves go where
            # what a thing's made of would
            w = np.round(q["l"][:, :2] % 1.0001 * 65535).astype(np.uint16)
            o["l"] = np.concatenate([(w >> 8).astype(np.uint8), u8(q["l"][:, 2:])], 1)
            o["a"][:, :2] = w & 255
            parts.append((o, q["f"]))
    write("trees", parts)
    # how light it is where each stands, halfway up
    o = np.array([M[:3, 3] + [0, 0, 5.0] for _, M in stand])
    sky = np.zeros((len(o), 3))
    for _ in range(128):
        d = rng.normal(0, 1, (len(o), 3))
        d[:, 2] = np.abs(d[:, 2])
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        h = L.SC.run((o + d * 4.5).astype(np.float32), d.astype(np.float32))
        sky += np.where(h[:, None] < 0, L.sky(d), RAD.mean(0)) * np.pi / 128
    with open(OUT + "/trees.bin", "wb") as f:
        f.write(struct.pack("<I", len(stand)))
        for (i, M), s in zip(stand, sky):
            c = M[:3, 0]
            z = np.linalg.norm(c)
            f.write(struct.pack("<I8f", i, M[0, 3], M[2, 3], -M[1, 3], np.arctan2(c[1], c[0]), z, *s))
    # the cars: where each stands and the light on each of its six sides
    faces = np.array([[1, 0, 0], [-1, 0, 0], [0, 0, 1], [0, 0, -1], [0, -1, 0], [0, 1, 0]], float)  # as the game has its axes
    with open(OUT + "/cars.bin", "wb") as f:
        f.write(struct.pack("<I", len(parked)))
        for c in parked:
            half = (c["hi"] - c["lo"]) / 2
            f.write(struct.pack("<2I8f", c["model"], c["piece"], c["at"][0], c["at"][2], -c["at"][1], c["turn"], *c["paint"], (rng.random(), c["dice"])[c["dice"] is not None]))
            for n in faces:
                n = c["R"] @ n
                a = c["R"].T @ n
                spots_ = []
                for _ in range(6):
                    p = (c["lo"] + c["hi"]) / 2 + half * (a + (1 - np.abs(a)) * rng.uniform(-0.7, 0.7, 3)) + a * 0.12
                    p[2] = max(p[2], 0.05)
                    spots_.append(c["at"] + c["R"] @ p)
                got = np.zeros(3)
                o = np.repeat(np.array(spots_), 64, 0)
                d = rng.normal(0, 1, (len(o), 3))
                d = d / np.linalg.norm(d, axis=1, keepdims=True) + n * 1.001
                d /= np.linalg.norm(d, axis=1, keepdims=True)
                g, hu, hv = L.cast(o, d)
                got = np.zeros((len(o), 3))
                got[g < 0] = L.sky(d[g < 0])
                h = g >= 0
                w = F3[g[h]]
                got[h] = RAD[w[:, 0]] * (1 - hu[h] - hv[h])[:, None] + RAD[w[:, 1]] * hu[h][:, None] + RAD[w[:, 2]] * hv[h][:, None]
                f.write(struct.pack("<3f", *(got.mean(0) * np.pi)))
    # the valley from above, for the river: how high it is and what it looks
    # like from there (maps.py does the same for the lake)
    KX, KY = 1024, 640
    X, Y = np.meshgrid(480 + (np.arange(KX) + 0.5) * 1.25, 400 - (np.arange(KY) + 0.5) * 1.25)
    o = np.stack([X, Y, 0 * X + 1500], -1).reshape(-1, 3)
    r = L.cast(o, np.tile([[0, 0, -1.0]], (len(o), 1)), True)
    w = F3[r["primID"]]
    q = np.zeros((len(o), 4), np.float16)
    q[:, :3] = RAD[w[:, 0]] * (1 - r["u"] - r["v"])[:, None] + RAD[w[:, 1]] * r["u"][:, None] + RAD[w[:, 2]] * r["v"][:, None]
    q[:, 3] = np.where(r["primID"] >= 0, 1500 - r["tfar"], -50)
    q.reshape(KY, KX, 4).astype("<f2").tofile(OUT + "/valley_above.rgba16f")
    said("from above", q[:, :3].mean(0))
    # the light in the air down Main Street, for whoever runs through it: from
    # six sides, every four metres along, three across and at two heights; and
    # last on the hillside where some end up
    def around(p, n=256, seed=5):
        rng = np.random.default_rng(seed)
        d = rng.normal(0, 1, (len(p) * n, 3))
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        g, hu, hv = L.cast(np.repeat(p, n, 0), d)
        got = np.zeros((len(d), 3))
        got[g < 0] = L.sky(d[g < 0])
        h = g >= 0
        w = F3[g[h]]
        got[h] = RAD[w[:, 0]] * (1 - hu[h] - hv[h])[:, None] + RAD[w[:, 1]] * hu[h][:, None] + RAD[w[:, 2]] * hv[h][:, None]
        k = np.clip(d @ faces.T, 0, None).reshape(len(p), n, 6)
        return np.einsum("pnf,pnc->pfc", k, got.reshape(len(p), n, 3)) / k.sum(1)[..., None] * np.pi

    along, over, high = np.arange(880, 1337, 4.0), np.arange(-12, 12.1, 3), (0.35, 1.7)
    X, Z, Y = np.meshgrid(along, over, high, indexing="ij")
    p = np.stack([X, YM - Z, ground(X) + 0.1 + Y], -1).reshape(-1, 3)
    street = around(p).reshape(len(along), len(over), 2, 6, 3)
    hill_ = np.array([[1256, -378 + a, 85.6 + b] for a in (-3, 0, 3) for b in (0, 1)], float)
    hill_ = around(hill_, 2048).mean(0)
    street = np.concatenate([street, np.broadcast_to(hill_[None, None, None], (2,) + street.shape[1:])])
    # across, then side and height, then along
    street = street.transpose(1, 3, 2, 0, 4).reshape(len(over), 12, len(along) + 2, 3)
    street = np.concatenate([street, np.ones(street.shape[:3] + (1,))], -1)
    print("air down the street", street.shape, street[..., :3].mean((0, 2)).round(2), "hill", hill_.round(2))
    street.astype("<f2").tofile(OUT + "/street_air.rgba16f")
    # what each piece is and where, for the water to take
    sorts = {"ground": 0, "shop": 1, "house": 2, "vehicles": 3, "street": 4, "landmark": 5}
    with open(OUT + "/pieces.bin", "wb") as f:
        f.write(struct.pack("<I", len(kinds)))
        for k, s in enumerate(kinds):
            g = tv[tp == k] if s != "vehicles" else next(c["v"] for c in parked if c["piece"] == k).reshape(-1, 3)
            lo, hi = g.min(0), g.max(0)
            f.write(struct.pack("<I6f", sorts[s], lo[0], lo[2], -hi[1], hi[0], hi[2], -lo[1]))
    said("packed")
    # the air over the valley carries on from the canyon's (maps.py), with the
    # same cells
    def air(j):
        i0, i1, voxel, n = j
        rng = np.random.default_rng(i0)
        p = AT[i0:i1]
        if n == 0:
            s = np.zeros(len(p), np.float32)
            for q in range(4):
                s += L.cast(p + rng.uniform(-voxel / 2, voxel / 2, (len(p), 3)), L.SUN + rng.normal(0, 0.0035, (len(p), 3)))[0] < 0
            return s / 4
        E = np.zeros((len(p), 3), np.float32)
        for q in range(n):
            z = 1 - 2 * ((q + 0.5) / n)
            f = q * 2.399963 + rng.random(len(p)) * 0.4
            r = np.sqrt(1 - z * z)
            v = np.stack([r * np.cos(f), r * np.sin(f), np.full(len(p), z)], 1)
            g, hu, hv = L.cast(p, v)
            h = g >= 0
            E[~h] += L.sky(v[~h])
            w = F3[g[h]]
            E[h] += RAD[w[:, 0]] * (1 - hu[h] - hv[h])[:, None] + RAD[w[:, 1]] * hu[h][:, None] + RAD[w[:, 2]] * hv[h][:, None]
        return E / n

    import multiprocessing as mp

    RAD = L.RAD
    for name, voxel, (nx, ny, nz), more, n, kind in (("air_sun.r8", 4.0, (208, 192, 112), 216, 0, np.uint8), ("air_light.rgba16f", 16.0, (52, 48, 28), 54, 32, np.dtype("<f2"))):
        lo = np.array([-120 + nx * voxel, -384, -16.0])
        AT = (np.stack(np.meshgrid(*[np.arange(k) + 0.5 for k in (more, ny, nz)], indexing="ij"), -1) * voxel + lo).reshape(-1, 3).astype(np.float32)
        with mp.get_context("fork").Pool(4) as pool:
            a = np.concatenate(pool.map(_air, [(i, j, voxel, n) for i, j in L.split(len(AT), 20000)], 1))
        a = a.reshape(more, ny, nz, -1)
        if n:
            a = np.concatenate([a, np.ones_like(a[..., :1])], -1).astype("<f2")
        else:
            a = np.round(a * 255).astype(np.uint8)
        a = a[:, ::-1].transpose(1, 2, 0, 3)
        was = np.fromfile(f"{OUT}/{name}", kind).reshape(ny, nz, -1, a.shape[3])[:, :, :nx]
        np.concatenate([was, a], 2).tofile(f"{OUT}/{name}")
        said("air", name)
    # the sun's own view: how far down its light gets, leaf by leaf
    R = np.cross([0, 0, 1.0], L.SUN)
    R /= np.linalg.norm(R)
    U = np.cross(L.SUN, R)
    box = np.array([[x, y, z] for x in (862, 1498) for y in (-236, 234) for z in (-9, 30)])
    a0, a1, b0, b1, c1, c0 = (box @ R).min(), (box @ R).max(), (box @ U).min(), (box @ U).max(), (box @ L.SUN).max() + 6, (box @ L.SUN).min() - 4
    S = 4096
    print("sun map", a0, a1, b0, b1, c0, c1, (a1 - a0) / S, (b1 - b0) / S)
    al_ = np.asarray(Image.open(OUT + "/leaves.png"))[:, :, 3]
    L.SC = rs.EmbreeScene()
    TriangleMesh(L.SC, ALL, F2)
    L.cast(np.zeros((1, 3)), np.array([[0, 0, 1.0]]))
    FAR = 2500.0

    def rows(j):
        x = a0 + (np.arange(S) + 0.5) / S * (a1 - a0)
        y = b0 + (np.arange(j, j + 64) + 0.5) / S * (b1 - b0)
        X, Y = np.meshgrid(x, y)
        o = X.ravel()[:, None] * R + Y.ravel()[:, None] * U + (c1 + FAR) * L.SUN
        d = np.tile(-L.SUN, (len(o), 1))
        far = np.zeros(len(o))
        live = np.arange(len(o))
        for _ in range(24):
            r = L.SC.run((o[live] + d[live] * far[live][:, None]).astype(np.float32), d[live].astype(np.float32), output=True)
            g = r["primID"]
            far[live] += np.where(g < 0, 9999, r["tfar"])
            hit = (g >= 0) & leaf[np.maximum(g, 0)]
            if not hit.any():
                break
            w = TUV[F2[g[hit]] - own]
            q = w[:, 0, :2] * (1 - r["u"][hit] - r["v"][hit])[:, None] + w[:, 1, :2] * r["u"][hit][:, None] + w[:, 2, :2] * r["v"][hit][:, None]
            i = (q[:, 1] * al_.shape[0]).clip(0, al_.shape[0] - 1).astype(int), (q[:, 0] * al_.shape[1]).clip(0, al_.shape[1] - 1).astype(int)
            miss = al_[i] < 110
            live = live[hit][miss]
            far[live] += 0.004
        dep = (far - FAR) / (c1 - c0)
        return np.round(np.clip(dep, 0, 1) * 65535).astype("<u2").reshape(64, S)

    with mp.get_context("fork").Pool(4) as pool:
        m = np.concatenate(pool.map(_rows, range(0, S, 64), 1))
    # neighbours along a row differ little, which packs well
    dl = m.copy()
    dl[:, 1:] -= m[:, :-1]
    b = dl.view(np.uint8).reshape(S * S, 2)
    raw = b[:, 0].tobytes() + b[:, 1].tobytes()
    c = zstandard.ZstdCompressor(level=12, threads=4).compress(struct.pack("<18f", *turn(R[None])[0], a0, a1, 0, *turn(U[None])[0], b0, b1, 0, c0, c1, 0, 0, 0, 0) + raw)
    open(OUT + "/town_sun.z", "wb").write(c)
    Image.fromarray((m >> 8).astype(np.uint8)).resize((1024, 1024)).save(SRC + "/town_sun.png")
    said("sun map", len(c) / 1e6, "MB")
    # what the wet street gives back: both sides of it, seen from the middle
    W, H = 4096, 256
    x = 880 + (np.arange(W) + 0.5) / W * 512
    z = -6 + (np.arange(H) + 0.5) / H * 26
    X, Z = np.meshgrid(x, z)
    both = []
    for sg in (1, -1):
        o = np.stack([X.ravel(), np.full(X.size, YM), Z.ravel()], 1)
        d = np.tile([0.0, sg, 0], (len(o), 1))
        r = L.SC.run(o.astype(np.float32), d.astype(np.float32), output=True)
        g = (r["primID"] >= 0) & (r["tfar"] < 60)
        w = F2[np.maximum(r["primID"], 0)]
        c = RAD[w[:, 0]] * (1 - r["u"] - r["v"])[:, None] + RAD[w[:, 1]] * r["u"][:, None] + RAD[w[:, 2]] * r["v"][:, None]
        both.append(np.concatenate([np.sqrt(np.clip(c / 8, 0, 1)), g[:, None]], 1).reshape(H, W, 4))
    a = np.concatenate(both)
    Image.fromarray((a * 255).astype(np.uint8)).save(OUT + "/street.png")
    said("done")
