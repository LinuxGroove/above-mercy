"""Packs the lit canyon for the game (y up there: x, z, -y)."""
import pickle
import struct
import sys

import numpy as np
import zstandard

from write_smooth import smooth

VT = np.dtype([("p", "<f4", 3), ("n", "<i2", 4), ("c", "u1", 4), ("l", "u1", 4), ("b", "i1", 4), ("a", "u1", 4)])


def turn(a):
    return np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1)


def write(WORK, OUT, Q, dark, d, groups, FS):
    """`Q` is each corner's light (from all round, how open, which way, the
    sun), and `dark` the corners something else has buried."""
    P, N, C, AX = [d[k] for k in ("P", "N", "C", "AX")]
    files = {"near": [], "mid": [], "far": [], "built": []}
    for (name, a, b, nf, vx), f in zip(groups, FS):
        n, f = b - a, f - a
        q = Q[a:b].astype(np.float32)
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
        if dark is not None:
            f = f[~dark[a:b][f].all(1)]
            if not len(f):
                continue
            keep, f = np.unique(f, return_inverse=True)
            o, f = o[keep], f.reshape(-1, 3)
        files["built" if name != "rock" else {1.0: "near", 2.0: "mid"}.get(vx, "far")].append((o, f.astype("<u4")))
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


if __name__ == "__main__":
    d = np.load(sys.argv[1] + "/lit.npz")
    groups, FS = pickle.load(open(sys.argv[1] + "/groups.pkl", "rb"))
    write(*sys.argv[1:3], np.concatenate([d["I"], d["AO"][:, None], d["BN"], d["V"][:, None]], 1), None, d, groups, FS)
