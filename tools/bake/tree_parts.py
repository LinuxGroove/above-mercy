"""Takes a scanned tree apart (Poly Haven's, CC0: millions of triangles) into
what the game can use: its wood with far fewer triangles, and its leaves as a
few kinds of spray with where each one hangs.

    python tree_parts.py TREE.gltf OUT.npz

Needs numpy, scipy and meshoptimizer. trees.py builds the town's trees from
the answer."""
import ctypes as ct
import json
import os
import sys

import meshoptimizer.simplifier as mo
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

SRC, OUT = sys.argv[1:3]
G = json.load(open(SRC))
BUF = [np.fromfile(os.path.join(os.path.dirname(SRC), os.path.basename(b["uri"])), np.uint8) for b in G["buffers"]]
TYPE = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDE = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
WOOD = (60000, 16000, 3500)


def get(i):
    a = G["accessors"][i]
    v = G["bufferViews"][a["bufferView"]]
    t, w = np.dtype(TYPE[a["componentType"]]), WIDE[a["type"]]
    at = v.get("byteOffset", 0) + a.get("byteOffset", 0)
    step = v.get("byteStride", t.itemsize * w)
    b = BUF[v["buffer"]]
    if step == t.itemsize * w:
        return b[at : at + step * a["count"]].view(t).reshape(-1, w)
    i = at + np.arange(a["count"])[:, None] * step + np.arange(t.itemsize * w)
    return b[i].copy().view(t).reshape(-1, w)


def place(n):
    if "matrix" in n:
        return np.array(n["matrix"], float).reshape(4, 4).T
    M = np.eye(4)
    x, y, z, w = n.get("rotation", (0, 0, 0, 1))
    M[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * np.array(n.get("scale", (1, 1, 1)))
    M[:3, 3] = n.get("translation", (0, 0, 0))
    return M


def meshes(i, M=np.eye(4)):
    n = G["nodes"][i]
    M = M @ place(n)
    if "mesh" in n:
        for p in G["meshes"][n["mesh"]]["primitives"]:
            a = p["attributes"]
            yield G["materials"][p["material"]]["name"], get(a["POSITION"]) @ M[:3, :3].T + M[:3, 3], get(a["TEXCOORD_0"]).astype(np.float32), get(p["indices"]).ravel().astype(np.uint32)
    for c in n.get("children", ()):
        yield from meshes(c, M)


def thin(F, P, U, most):
    """Fewer triangles, keeping the shape and where the picture goes. (The
    package's own call for this doesn't say what size its numbers are.)"""
    d, err, n = np.zeros(len(F), np.uint32), ct.c_float(0), ct.c_size_t
    a = lambda v, t: v.ctypes.data_as(ct.POINTER(t))
    w = np.array([0.3, 0.3], np.float32)
    want = n(min(most * 3, len(F)))
    P, U = np.ascontiguousarray(P), np.ascontiguousarray(U)
    go = mo.lib.meshopt_simplifyWithAttributes
    go.restype = n
    k = go(a(d, ct.c_uint), a(F, ct.c_uint), n(len(F)), a(P, ct.c_float), n(len(P)), n(12), a(U, ct.c_float), n(8), a(w, ct.c_float), n(2), None, want, ct.c_float(1.0), ct.c_uint(0), ct.byref(err))
    return d[:k], err.value


got = {}
for root in G["scenes"][G.get("scene", 0)]["nodes"]:
    for name, p, uv, f in meshes(root):
        kind = "leaves" if "leaves" in name else "twigs" if "branch" in name else "trunk"
        print(name, kind, len(p), "corners", len(f) // 3, "triangles", p.min(0).round(2), p.max(0).round(2), "uv", uv.min(0).round(2), uv.max(0).round(2), flush=True)
        got.setdefault(kind, []).append((p, uv, f))

out = {}
for kind in ("trunk", "twigs"):
    if kind not in got:
        continue
    at, P, U, F = 0, [], [], []
    for p, uv, f in got[kind]:
        P.append(p)
        U.append(uv)
        F.append(f + at)
        at += len(p)
    P, U, F = np.concatenate(P).astype(np.float32), np.concatenate(U).astype(np.float32), np.concatenate(F).astype(np.uint32)
    size = float(np.ptp(P, 0).max())
    for lev, most in enumerate(WOOD):
        most = most if kind == "twigs" else most // 4
        f, err = thin(F, P, U, most)
        n = len(f)
        u, i = np.unique(f, return_inverse=True)
        print(kind, lev, len(F) // 3, "to", n // 3, "corners", len(u), "off by", err * size, flush=True)
        out[f"{kind}{lev}_p"], out[f"{kind}{lev}_uv"], out[f"{kind}{lev}_f"] = P[u], U[u].astype(np.float16), i.reshape(-1, 3).astype(np.uint32)

# the leaves: what hangs together is one spray, and those cut from the same
# place in the picture are one kind
P, U, F, at = [], [], [], 0
for p, uv, f in got["leaves"]:
    P.append(p)
    U.append(uv)
    F.append(f.reshape(-1, 3).astype(np.int64) + at)
    at += len(p)
P, U, F = np.concatenate(P), np.concatenate(U).astype(np.float64), np.concatenate(F)
_, same = np.unique(np.round(P * 1e4).astype(np.int64), axis=0, return_inverse=True)
same = same.ravel()
E = np.concatenate([same[F[:, :2]], same[F[:, 1:]]])
n, lab = connected_components(coo_matrix((np.ones(len(E)), (E[:, 0], E[:, 1])), shape=(same.max() + 1,) * 2), directed=False)
own = lab[same]
cnt = np.bincount(own, minlength=n).astype(float)
mean = lambda v: np.stack([np.bincount(own, v[:, k], n) / cnt for k in range(v.shape[1])], 1)
cp, cu = mean(P), mean(U)
lo, hi = np.full((n, 2), 9e9), np.full((n, 2), -9e9)
np.minimum.at(lo, own, U)
np.maximum.at(hi, own, U)
tris = np.bincount(own[F[:, 0]], minlength=n)
# how each goes from the picture into the tree: p = cp + (u - cu) J
dp, du = P - cp[own], U - cu[own]
A = np.stack([np.bincount(own, du[:, i] * du[:, j], n) for i in (0, 1) for j in (0, 1)], 1).reshape(-1, 2, 2)
B = np.stack([np.bincount(own, du[:, i] * dp[:, j], n) for i in (0, 1) for j in (0, 1, 2)], 1).reshape(-1, 2, 3)
J = np.linalg.solve(A + np.eye(2) * 1e-12, B)
off = dp - np.einsum("ni,nij->nj", du, J[own])
off = np.sqrt(np.bincount(own, (off**2).sum(1), n) / cnt)
key = np.concatenate([np.round(lo * 100), np.round(hi * 100)], 1).astype(np.int64)
kinds, first, kind, many = np.unique(key, axis=0, return_index=True, return_inverse=True, return_counts=True)
kind = kind.ravel()
print(n, "sprays of", len(kinds), "kinds; triangles in each", np.percentile(tris, [0, 50, 100]), "bent by", np.percentile(off, [50, 95]), flush=True)
for k in np.argsort(-many)[:40]:
    print(" kind", k, "x", many[k], "uv", kinds[k] / 100, "triangles", tris[first[k]], flush=True)
out.update(at=cp.astype(np.float32), across=J.astype(np.float32), uv=cu.astype(np.float32), kind=kind.astype(np.uint16), rects=kinds.astype(np.int16))
# the shape of one of each kind (of the commonest), to cut the picture by
for r, k in enumerate(np.argsort(-many)[:64]):
    f = F[own[F[:, 0]] == first[k]]
    u, i = np.unique(f, return_inverse=True)
    out[f"one{r}_kind"], out[f"one{r}_uv"], out[f"one{r}_p"], out[f"one{r}_f"] = np.int32(k), U[u].astype(np.float32), (P[u] - cp[first[k]]).astype(np.float32), i.reshape(-1, 3).astype(np.uint16)
np.savez_compressed(OUT, **out)
print(OUT, os.path.getsize(OUT) >> 10, "KB")
