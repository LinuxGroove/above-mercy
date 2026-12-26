"""The town's four trees, all from one that was scanned (Poly Haven's
tree_small_02, CC0, taken apart by tree_parts.py into trees_src): its wood, and
every leaf and sprig where it really hung. Each at three levels of detail.

    python trees.py TREES.pkl BAKE_FOLDER"""
import os
import pickle
import sys

import numpy as np
from embreex import rtcore_scene as rs
from embreex.mesh_construction import TriangleMesh
from PIL import Image, ImageDraw
from scipy.ndimage import uniform_filter

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "trees_src")
# height, how much wider than it was, turned by, the leaves' tint
TREES = [(10.8, 1.0, 0.0, (0.86, 0.90, 0.56)), (12.6, 1.12, 2.1, (0.78, 0.86, 0.50)), (8.8, 1.08, 4.0, (0.95, 0.92, 0.55)), (14.5, 0.62, 5.2, (0.66, 0.78, 0.50))]
# which trunk, which twigs, and how many of the leaves
DETAIL = [(0, 1, 1.0), (1, 2, 0.32), (2, None, 0.075)]


def picture(f, out, k=3):
    """The leaves with what isn't leaf cut away, and the leaves' colors
    carried on past their edges so small sizes don't go dark."""
    im = Image.open(SRC + "/leaves.jpg").convert("RGB")
    S = im.size[0]
    cut = Image.new("L", (S * k, S * k), 0)
    d = ImageDraw.Draw(cut)
    for r in range(64):
        if f"one{r}_uv" not in f:
            break
        uv = f[f"one{r}_uv"] * S * k
        for t in f[f"one{r}_f"]:
            d.polygon([tuple(uv[i]) for i in t], fill=255)
    a = np.asarray(cut.resize((S, S), Image.BOX))
    c = np.asarray(im).astype(np.float32)
    on = (a > 200).astype(np.float32)
    w = uniform_filter(on, 31)
    round_ = np.stack([uniform_filter(c[..., i] * on, 31) for i in range(3)], -1) / (w[..., None] + 1e-6)
    fill = np.where((w > 0.002)[..., None], round_, (c * on[..., None]).sum((0, 1)) / on.sum())
    c = np.where(on[..., None] > 0, c, fill)
    Image.fromarray(np.concatenate([c.clip(0, 255).astype(np.uint8), a[..., None]], -1)).save(out + "/leaves.png")
    for name in ("trunk", "trunk_shape", "twigs"):
        Image.open(f"{SRC}/{name}.jpg").convert("RGB").save(f"{out}/tree_{name}.jpg", quality=90)
    return a


def up(v):
    return np.stack([v[..., 0], -v[..., 2], v[..., 1]], -1).astype(np.float64)


def facing(p, f):
    n = np.zeros_like(p)
    c = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])
    # corners in one place are one corner, whatever their picture says
    _, same = np.unique(np.round(p * 2000).astype(np.int64), axis=0, return_inverse=True)
    same = same.ravel()
    for k in range(3):
        np.add.at(n, same[f[:, k]], c)
    n = n[same]
    return n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-12)


def tree(f, much, H, wide, spin, tint, bush=False):
    r = np.random.default_rng(int(H * 10))
    base = up(f["trunk0_p"])
    foot = base[base[:, 2] < 0.12].mean(0) * [1, 1, 0]
    s = H / 4.45
    c, sn = np.cos(spin), np.sin(spin)
    M = np.array([[c, -sn, 0], [sn, c, 0], [0, 0, 1.0]]) @ np.diag([wide, wide, 1.0]) * s

    def put(p):
        p = p - foot
        # it leaned out of its hedge; a street tree has room to stand straight
        p = p - np.stack([p[:, 2] * 0.13, -p[:, 2] * 0.19, p[:, 2] * 0], 1) * np.minimum(p[:, 2:3] / 2.5, 1)
        return p @ M.T

    at = put(up(f["at"]))
    J = up(f["across"]) @ (M / wide ** 0.5).T
    lo, hi = f["rects"][f["kind"]][:, :2] / 100 - 0.008, f["rects"][f["kind"]][:, 2:] / 100 + 0.008
    lo, hi = lo.clip(0, 1), hi.clip(0, 1)
    if bush:
        # what's clipped into a round in a planter: the same sprigs, small
        n = 520
        i = r.choice(len(at), n, replace=False)
        f = dict(f, kind=f["kind"][i], uv=f["uv"][i])
        d = r.normal(0, 1, (n, 3))
        d[:, 2] = np.abs(d[:, 2])
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        lump = 1 + 0.16 * np.sin(d[:, 0] * 5 + 1) * np.cos(d[:, 1] * 6) + 0.10 * np.sin(d[:, 2] * 9 + d[:, 0] * 4)
        at = d * (r.uniform(0.35, 1.0, (n, 1)) ** 0.4) * lump[:, None] * [0.58, 0.31, 0.50] + [0, 0, 0.54]
        J, lo, hi = J[i] * (1.0 / s), lo[i], hi[i]
    area = np.linalg.norm(np.cross(J[:, 0], J[:, 1]), axis=1) * much[f["kind"]]
    mid = np.average(at, 0, area)
    size = at.std(0) * 2 + 0.5
    levels = []
    for trunk, twigs, share in DETAIL:
        P, N, L, F, n0 = [], [], [], [], 0
        for name, lev, kind in (("trunk", trunk, 0.0), ("twigs", twigs, 0.5)):
            if lev is None or bush:
                continue
            p, fc = put(up(f[f"{name}{lev}_p"])), f[f"{name}{lev}_f"].astype(np.int64)
            uv = f[f"{name}{lev}_uv"].astype(np.float64)
            P.append(p)
            N.append(facing(p, fc))
            L.append(np.concatenate([uv, np.full((len(p), 1), kind), np.full((len(p), 1), 0.5)], 1))
            F.append(fc + n0)
            n0 += len(p)
        if share < 1:
            # fewer and bigger, the ones that cover most kept most often
            n = int(len(at) * share)
            i = r.choice(len(at), n, replace=False, p=area**0.8 / (area**0.8).sum())
            big = min((area.sum() / area[i].sum()) ** 0.5, 2.6)
        else:
            i, big, n = np.arange(len(at)), 1.0, len(at)
        q, j, a, b, cu = at[i], J[i] * big, lo[i], hi[i], f["uv"][i]
        uv = np.stack([np.stack([a[:, 0], a[:, 1]], 1), np.stack([b[:, 0], a[:, 1]], 1), b, np.stack([a[:, 0], b[:, 1]], 1)], 1)
        P.append((q[:, None] + np.einsum("nki,nij->nkj", uv - cu[:, None], j)).reshape(-1, 3))
        face = np.cross(j[:, 0], j[:, 1])
        face /= np.linalg.norm(face, axis=1, keepdims=True) + 1e-12
        o = (q - mid) / size
        o /= np.linalg.norm(o, axis=1, keepdims=True) + 1e-6
        face *= np.sign((face * (o + [0, 0, 0.6])).sum(1, keepdims=True) + 1e-9)
        # lit partly as the crown it's in, more so the bigger it stands for
        k = 0.45 if share == 1 else 0.7
        nn = face * (1 - k) + o * k
        nn /= np.linalg.norm(nn, axis=1, keepdims=True) + 1e-9
        N.append(np.repeat(nn, 4, 0))
        L.append(np.concatenate([uv.reshape(-1, 2), np.ones((n * 4, 1)), np.repeat(r.random(n), 4)[:, None]], 1))
        g = np.arange(n)[:, None] * 4 + n0
        F.append(np.concatenate([g + [0, 1, 2], g + [0, 2, 3]], 1).reshape(-1, 3))
        levels.append([np.concatenate(v) for v in (P, N, L, F)])
    # how much of the sky each corner sees through the crown; a card is only
    # part leaf, so rays get through some of them
    p0, _, _, f0 = levels[1]
    sc = rs.EmbreeScene()
    TriangleMesh(sc, p0.astype(np.float32), f0.astype(np.int32))
    out = []
    for p, n, l, fc in levels:
        # by the card, not the corner
        q = p.copy()
        k = l[:, 2] > 0.9
        q[k] = np.repeat(p[k].reshape(-1, 4, 3).mean(1), 4, 0)
        _, one, inv = np.unique(np.round(q * 50).astype(np.int64), axis=0, return_index=True, return_inverse=True)
        o0 = q[one]
        A = np.zeros(len(o0))
        m = 24
        for _ in range(m):
            d = r.normal(0, 1, o0.shape)
            d[:, 2] = np.abs(d[:, 2])
            d /= np.linalg.norm(d, axis=1, keepdims=True)
            o, w = o0 + d * 0.20, np.ones(len(o0))
            for _ in range(6):
                h = sc.run(o.astype(np.float32), d.astype(np.float32), query="DISTANCE")
                hit = h < 90
                w[hit] *= 0.66
                o = np.where(hit[:, None], o + d * (h[:, None] + 0.03), o + d * 1000)
            A += w / m
        A = A[inv.ravel()]
        if bush:
            A *= 0.25 + 0.75 * np.clip(np.linalg.norm((q - [0, 0, 0.54]) / [0.58, 0.31, 0.50], axis=1), 0, 1) ** 2
        col = np.where(l[:, 2:3] > 0.9, np.array([tint]), 1.0)
        out.append(dict(p=p, n=n, l=l, f=fc, a=A, c=col))
        print(H, len(p), len(fc), "sees", A.mean().round(3), "from", p.min(0).round(1), "to", p.max(0).round(1), flush=True)
    return out


if __name__ == "__main__":
    f = np.load(SRC + "/tree_small_02.npz")
    a = picture(f, sys.argv[2]) / 255
    R = (f["rects"] / 100 * len(a)).astype(int)
    much = np.array([a[y0 : y1 + 1, x0 : x1 + 1].mean() * (x1 - x0) * (y1 - y0) / len(a) ** 2 for x0, y0, x1, y1 in R])
    pickle.dump([tree(f, much, *t) for t in TREES] + [tree(f, much, 1.1, 1.0, 0.0, (0.62, 0.80, 0.46), True)], open(sys.argv[1], "wb"), 4)
