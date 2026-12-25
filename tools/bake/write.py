"""Packs the lit canyon for the game (y up there: x, z, -y)."""
import pickle
import struct
import sys

import numpy as np
import zstandard

SRC, OUT = sys.argv[1], sys.argv[2]
d = np.load(SRC + "/lit.npz")
groups, FS = pickle.load(open(SRC + "/groups.pkl", "rb"))
P, N, C, AX, V, I, AO, BN = [d[k] for k in ("P", "N", "C", "AX", "V", "I", "AO", "BN")]


def turn(a):
    return np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1)


def smooth(f, a, n, times=2):
    """Evens out the tracing's grain along the surface."""
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    c = np.bincount(e.ravel(), minlength=n).astype(np.float32)[:, None] + 1
    for _ in range(times):
        s = a.copy()
        for k in range(a.shape[1]):
            s[:, k] += np.bincount(e[:, 0], a[e[:, 1], k], n) + np.bincount(e[:, 1], a[e[:, 0], k], n)
        a = s / c
    return a


VT = np.dtype([("p", "<f4", 3), ("n", "<i2", 4), ("c", "u1", 4), ("l", "u1", 4), ("b", "i1", 4), ("a", "u1", 4)])


def pack(f, a, b, base):
    n = b - a
    f = f - base
    q = np.concatenate([I[a:b], AO[a:b, None], BN[a:b], V[a:b, None]], 1).astype(np.float32)
    q[:, :7] = smooth(f, q[:, :7], n)
    q[:, 7:] = smooth(f, q[:, 7:], n, 1)
    o = np.empty(n, VT)
    o["p"] = turn(P[a:b])
    o["n"][:, :3] = np.round(np.clip(turn(N[a:b]), -1, 1) * 32767)
    o["n"][:, 3] = np.round(np.clip(q[:, 7], 0, 1) * 32767)
    o["c"] = np.round(np.clip(np.concatenate([np.sqrt(C[a:b, :3]), C[a:b, 3:]], 1), 0, 1) * 255)
    o["l"] = np.round(np.clip(np.concatenate([np.sqrt(q[:, :3] / 32), q[:, 3:4]], 1), 0, 1) * 255)
    bn = q[:, 4:7] / (np.linalg.norm(q[:, 4:7], axis=1, keepdims=True) + 1e-9)
    o["b"][:, :3] = np.round(turn(bn) * 127)
    o["b"][:, 3] = 0
    o["a"] = np.round(np.clip(AX[a:b], 0, 1) * 255)
    return o, f.astype("<u4")


files = {"near": [], "mid": [], "far": [], "built": []}
for (name, a, b, nf, vx), f in zip(groups, FS):
    o, g = pack(f, a, b, a)
    files["built" if name != "rock" else {1.0: "near", 2.0: "mid"}.get(vx, "far")].append((o, g))
# what's built is one mesh: it's small and always in view together
at, vs, fs = 0, [], []
for o, g in files["built"]:
    vs.append(o), fs.append(g + at)
    at += len(o)
files["built"] = [(np.concatenate(vs), np.concatenate(fs))]
z = zstandard.ZstdCompressor(level=9, threads=4)
for k, L in files.items():
    raw = [struct.pack("<I", len(L))]
    for o, g in L:
        raw += [struct.pack("<II", len(o), g.size), o.tobytes(), g.tobytes()]
    raw = b"".join(raw)
    c = z.compress(raw)
    open(f"{OUT}/{k}.mesh", "wb").write(c)
    print(k, len(L), sum(len(o) for o, _ in L), round(len(raw) / 1e6), "MB", round(len(c) / 1e6), "MB")
