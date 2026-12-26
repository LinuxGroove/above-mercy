"""The scans again for far off: three more sizes, each a fraction of the one
before, from what cliffs_light.py packed. A valley of them seen from the town is
over a thousand pieces, most only a few dots across.

    python cliffs_far.py ../../assets/bake"""
import struct
import sys

import bpy
import numpy as np
import zstandard
from scipy.spatial import cKDTree

OUT = sys.argv[1]
VT = np.dtype([("p", "<f4", 3), ("uv", "<f4", 2), ("n", "<i2", 4), ("t", "<i2", 4), ("i", "<u2", 4), ("w", "u1", 4)])
SIZES = 3
WANT = (1400, 400, 160)


def fewer(v, f, want):
    """A lighter version, its picture and light taken from the corners nearest."""
    p, at = np.unique(np.round(v["p"], 5), axis=0, return_inverse=True)
    g = at.reshape(-1)[f]
    ok = (g[:, 0] != g[:, 1]) & (g[:, 1] != g[:, 2]) & (g[:, 0] != g[:, 2])
    g, corner = g[ok], f[ok]
    me = bpy.data.meshes.new("far")
    me.from_pydata(p.tolist(), [], g.tolist())
    uv = me.uv_layers.new(name="uv")
    uv.data.foreach_set("uv", v["uv"][corner].reshape(-1))
    ob = bpy.data.objects.new("far", me)
    bpy.context.scene.collection.objects.link(ob)
    if len(g) > want:
        d = ob.modifiers.new("fewer", "DECIMATE")
        d.ratio = want / len(g)
        d.use_collapse_triangulate = True
    got = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    n = len(got.loops)
    q, w, u = np.zeros(len(got.vertices) * 3, np.float32), np.zeros(n, np.int32), np.zeros(n * 2, np.float32)
    got.vertices.foreach_get("co", q), got.loops.foreach_get("vertex_index", w)
    got.uv_layers["uv"].data.foreach_get("uv", u)
    q, u = q.reshape(-1, 3), u.reshape(-1, 2)
    assert all(len(k.vertices) == 3 for k in got.polygons)
    bpy.data.objects.remove(ob)
    # a corner for each place on the picture it's part of
    key, first, back = np.unique(np.concatenate([w[:, None], np.round(u * 2048).astype(int)], 1), axis=0, return_index=True, return_inverse=True)
    out = np.zeros(len(key), VT)
    P, U = q[w[first]], u[first]
    tri = back.reshape(-1, 3)
    face = np.cross(P[tri[:, 1]] - P[tri[:, 0]], P[tri[:, 2]] - P[tri[:, 0]])
    N = np.zeros_like(P)
    for k in range(3):
        np.add.at(N, tri[:, k], face)
    N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-12
    size = np.ptp(v["p"], axis=0).max()
    d, i = cKDTree(v["p"]).query(P, k=16)
    d = d / size + 0.5 * np.linalg.norm(v["uv"][i] - U[:, None], axis=2) + 0.2 * ((v["n"][i, :3] / 32767 * N[:, None]).sum(-1) < 0.2)
    near = i[np.arange(len(P)), d.argmin(1)]
    out[:] = v[near]
    out["p"], out["uv"] = P, U
    return out, tri.astype(np.uint32)


raw = zstandard.ZstdDecompressor().decompress(open(OUT + "/cliffs.z", "rb").read(), max_output_size=1 << 31)
kinds, at = struct.unpack_from("<I", raw)[0], 8
made = []
for k in range(kinds * SIZES):
    n, m = struct.unpack_from("<II", raw, at)
    v = np.frombuffer(raw, VT, n, at + 8)
    f = np.frombuffer(raw, "<u4", m, at + 8 + v.nbytes).reshape(-1, 3)
    at += 8 + v.nbytes + f.nbytes
    if k % SIZES == SIZES - 1:
        for want in WANT:
            o, t = fewer(v, f, min(want, len(f) * want // 2800))
            made += [struct.pack("<II", len(o), t.size), o.tobytes(), t.astype("<u4").tobytes()]
            print(k // SIZES, len(f), "->", len(t), "triangles,", len(o), "corners", flush=True)
z = zstandard.ZstdCompressor(level=19).compress(b"".join(made))
open(OUT + "/cliffs_far.z", "wb").write(z)
print(len(z) >> 10, "KB")
