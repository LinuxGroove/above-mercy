"""Lights the photo-scanned rock where cliffs_place.py set it, lights the made
rock round it again, and packs both for the game.

Each piece keeps its light at the corners of its middle size; the other two
sizes say which of those corners each of theirs is nearest.

    python cliffs_light.py WORK ../../assets/bake 40 ../../assets/cliffs"""
import os
import pickle
import struct
import sys
import time
from multiprocessing import Pool

import numpy as np
import zstandard
from embreex import rtcore_scene as rs
from embreex.mesh_construction import TriangleMesh
from PIL import Image
from scipy.spatial import cKDTree

import light
from cliffs_scan import load
from light import SUN, SUNC, split
from write_smooth import smooth

WORK, OUT, RAYS, CLIFFS = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
VT = np.dtype([("p", "<f4", 3), ("uv", "<f4", 2), ("n", "<i2", 4), ("t", "<i2", 4), ("i", "<u2", 4), ("w", "u1", 4)])


def turn(a):
    return np.stack([a[..., 0], a[..., 2], -a[..., 1]], -1)


def tangents(m):
    p, uv, f, n = m["p"][m["f"]], m["uv"][m["f"]], m["f"], m["n"]
    a, b = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    s, t = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    r = s[:, 0] * t[:, 1] - t[:, 0] * s[:, 1]
    r = np.where(np.abs(r) < 1e-12, 1e-12, r)[:, None]
    du, dv = (a * t[:, 1:] - b * s[:, 1:]) / r, (b * s[:, :1] - a * t[:, :1]) / r
    T, B = np.zeros_like(n, float), np.zeros_like(n, float)
    # by how big each triangle is on the picture
    w = np.abs(r)
    for k in range(3):
        np.add.at(T, f[:, k], du * w)
        np.add.at(B, f[:, k], dv * w)
    T -= n * (T * n).sum(1, keepdims=True)
    T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-12
    return T, np.where((np.cross(n, T) * B).sum(1) < 0, -1.0, 1.0)


def nearest(m, to):
    """The corners of `to` nearest each of this one's that face much its way,
    and how much of each."""
    d, i = cKDTree(to["p"]).query(m["p"], k=24)
    d = d + 10.0 * ((to["n"][i] * m["n"][:, None]).sum(-1) < 0.25)
    o = np.argsort(d, axis=1)[:, :3]
    d, i = np.take_along_axis(d, o, 1), np.take_along_axis(i, o, 1)
    w = 1 / (d + 1e-4)
    return i, w / w.sum(1, keepdims=True)


if __name__ == "__main__":
    t0 = time.time()
    placed = pickle.load(open(WORK + "/cliffs.pkl", "rb"))
    names = sorted({c["name"] for c in placed})
    models = {k: load(CLIFFS, k) for k in names}
    means = {}
    for k in names:
        a = np.asarray(Image.open(f"{CLIFFS}/{k}_col.jpg").resize((256, 256), Image.BOX)).astype(np.float32) / 255
        means[k] = np.median((a**2.2).reshape(-1, 3), 0)
    d = np.load(WORK + "/lit.npz")
    P0, F0, RAD0 = d["allP"], d["allF"], d["RAD"]
    groups, FS = pickle.load(open(WORK + "/groups.pkl", "rb"))
    PS, NS, KS, FC, at = [], [], [], [], len(P0)
    for c in placed:
        m = models[c["name"]][1]
        c["first"] = at - len(P0)
        PS.append(m["p"] * c["size"] @ c["R"].T + c["at"]), NS.append(m["n"] @ c["R"].T)
        # as the made rock beside it, with some of its own
        t, mean = c["tint"], means[c["name"]]
        t = (t * 0.55 + t @ [0.3, 0.5, 0.2] * np.array([1.26, 0.95, 0.72]) * 0.45) * 0.86
        c["color"] = t * 0.62 + mean * (t.mean() / mean.mean()) * 0.38
        KS.append(np.tile(c["color"], (len(m["p"]), 1)))
        FC.append(m["f"] + at)
        at += len(m["p"])
    P1, N1, K1 = [np.concatenate(a).astype(np.float32) for a in (PS, NS, KS)]
    del PS, NS, KS
    print(len(placed), "pieces", len(P1), "corners", round(time.time() - t0), flush=True)
    SC = rs.EmbreeScene()
    TriangleMesh(SC, np.concatenate([P0, P1]).astype(np.float32), np.concatenate([F0, *FC]).astype(np.int32))
    light.SC, light.F = SC, np.concatenate([F0, *FC]).astype(np.int32)
    del FC

    # the made rock near any of it needs its light again
    close = np.zeros(len(P0), bool)
    where = cKDTree(np.array([c["at"] for c in placed]))
    # (the valley's are far bigger, and throw their shade further)
    wide = np.array([45.0 * max(1.0, c["size"] / 3.6) for c in placed])
    for _, a, b, _, _ in [g for g in groups if g[0] == "rock"]:
        far, i = where.query(P0[a:b])
        close[a:b] = far < wide[i]
    again = np.where(close)[0]
    P = np.concatenate([P1, P0[again]]).astype(np.float32)
    N = np.concatenate([N1, d["allN"][again]]).astype(np.float32)
    C = np.concatenate([K1, d["C"][again, :3]]).astype(np.float32)
    n1 = len(P1)
    del N1, K1
    light.P, light.N = P, N

    def every(fn, jobs):
        with Pool(4) as pool:
            return pool.map(fn, jobs, 1)

    V = np.concatenate(every(light.suns, split(len(P))))
    print("sun", V[:n1].mean(), V[n1:].mean(), len(again), round(time.time() - t0), flush=True)
    E = V[:, None] * np.maximum(N @ SUN, 0)[:, None] * SUNC
    I = np.tile(np.array([3.0, 3.4, 4.2], np.float32), (len(P), 1))
    RAD = np.concatenate([RAD0.astype(np.float32), np.zeros_like(P1)])
    del RAD0, P1
    for m in (8, RAYS):
        now = (C / np.pi * (E + I)).astype(np.float32)
        RAD[len(P0) :], RAD[again] = now[:n1], now[n1:]
        light.RAD = RAD
        r = every(light.skies, [(a, b, m) for a, b in split(len(P))])
        I, AO, B = [np.concatenate([q[k] for q in r]) for k in range(3)]
        print("bounce", m, I[:n1].mean(0), AO[:n1].mean(), round(time.time() - t0), flush=True)

    # ---- the made rock, without what's now buried
    Q = np.concatenate([d["I"], d["AO"][:, None], d["BN"], d["V"][:, None]], 1).astype(np.float32)
    Q[again] = np.concatenate([I[n1:], AO[n1:, None], B[n1:], V[n1:, None]], 1)
    dark = np.zeros(len(P0), bool)
    dark[again] = (AO[n1:] == 0) & (I[n1:].sum(1) < 0.12) & (V[n1:] == 0)
    np.savez(WORK + "/cliffs_lit.npz", Q=Q, dark=dark)
    import write_rock

    write_rock.write(WORK, OUT, Q, dark, d, groups, FS)

    # ---- the pieces
    raw = [struct.pack("<II", len(names), len(placed))]
    for k in names:
        L = models[k]
        for m in L:
            T, sign = tangents(m)
            i, w = nearest(m, L[1]) if m is not L[1] else (np.tile(np.arange(len(m["p"]))[:, None], 3), np.tile([1.0, 0, 0], (len(m["p"]), 1)))
            o = np.zeros(len(m["p"]), VT)
            o["p"], o["uv"] = turn(m["p"]), np.stack([m["uv"][:, 0], 1 - m["uv"][:, 1]], 1)
            o["n"][:, :3], o["t"][:, :3] = np.round(turn(m["n"]) * 32767), np.round(turn(T) * 32767)
            o["t"][:, 3] = np.round(sign * np.where(m["side"], 0.5, 1.0) * 32767)
            o["i"][:, :3] = i
            o["w"][:, :3] = np.round(w * 255)
            raw += [struct.pack("<II", len(o), m["f"].size), o.tobytes(), m["f"].astype("<u4").tobytes()]
    M = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0.0]])
    for c in placed:
        R = M @ c["R"] @ M.T
        raw.append(struct.pack("<II16f", names.index(c["name"]), c["first"], *(M @ c["at"]), c["size"], *R.T.ravel(), *(c["color"] / means[c["name"]])))
    q = np.concatenate([I[:n1], AO[:n1, None], B[:n1], V[:n1, None]], 1).astype(np.float32)
    for c in placed:
        m = models[c["name"]][1]
        s = slice(c["first"], c["first"] + len(m["p"]))
        q[s, :7] = smooth(m["f"], q[s, :7], len(m["p"]))
        q[s, 7:] = smooth(m["f"], q[s, 7:], len(m["p"]), 1)
    b = turn(q[:, 4:7] / (np.linalg.norm(q[:, 4:7], axis=1, keepdims=True) + 1e-9))
    byte = lambda a: np.round(np.clip(a, 0, 1) * 255).astype(np.uint8)
    lit = np.concatenate([byte(np.sqrt(q[:, :3] / 32)), byte(q[:, 3:4]), byte(q[:, 7:8]), byte(b * 0.5 + 0.5)], 1)
    # finer than anyone could see, and it packs far smaller for it
    few = np.array([3, 3, 3, 4, 8, 12, 12, 12])
    lit = np.minimum(np.round(lit / few) * few, 255).astype(np.uint8)
    raw += [struct.pack("<I", len(lit)), lit.T.tobytes()]
    raw = b"".join(raw)
    c = zstandard.ZstdCompressor(level=12, threads=4).compress(raw)
    open(OUT + "/cliffs.z", "wb").write(c)
    print("cliffs", len(raw) >> 20, "MB", len(c) >> 20, "packed", os.path.getsize(OUT + "/near.mesh") >> 20, round(time.time() - t0))
