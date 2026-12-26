"""Real rock over the canyon's walls: photo-scanned cliffs and boulders
(assets/cliffs, CC0) set into the made rock wherever the pilot could see it
from, each turned to the wall's own way and sunk until its edges are inside.

    python cliffs_place.py WORK ../../assets/cliffs     # WORK/cliffs.pkl"""
import pickle
import sys
import time

import numpy as np
from embreex import rtcore_scene as rs
from embreex.mesh_construction import TriangleMesh
from scipy.spatial import cKDTree

from cliffs_scan import load
from light import damface

WORK, CLIFFS = sys.argv[1], sys.argv[2]
# how often each cliff is tried, and how big it may be made. The ones that are
# never tried are weathered round: made this big they look like heaped pebbles
WALLS = {"namaqualand_cliff_02": (0.44, 1.6, 3.0), "namaqualand_cliff_01": (0.0, 2.2, 3.6), "mountainside": (0.56, 1.6, 3.2)}
STONES = {"namaqualand_boulder_02": (0.38, 0.8, 2.0), "namaqualand_boulder_03": (0.30, 0.7, 2.0), "namaqualand_boulder_04": (0.0, 0.7, 2.6), "namaqualand_boulder_06": (0.0, 1.5, 4.0), "boulder_01": (0.32, 0.9, 2.4)}
rng = np.random.default_rng(57)


def rim(m):
    """The corners along a piece's open edges."""
    _, w = np.unique(np.round(m["p"] * 500).astype(int), axis=0, return_inverse=True)
    w = w.ravel()[m["f"]]
    e = np.sort(np.concatenate([w[:, [0, 1]], w[:, [1, 2]], w[:, [2, 0]]]), 1)
    u, c = np.unique(e, axis=0, return_counts=True)
    ids = np.unique(u[c == 1])
    return np.isin(np.unique(np.round(m["p"] * 500).astype(int), axis=0, return_inverse=True)[1].ravel(), ids)


def frame(out, roll, turn):
    """A piece's own right, out and up, given which way the wall faces."""
    y = out / np.linalg.norm(out)
    a = np.arctan2(y[1], y[0]) + turn
    h = np.hypot(y[0], y[1])
    y = np.array([np.cos(a) * h, np.sin(a) * h, y[2]])
    x = np.cross(y, [0, 0, 1.0])
    x /= np.linalg.norm(x)
    z = np.cross(x, y)
    c, s = np.cos(roll), np.sin(roll)
    return np.stack([x * c + z * s, y, z * c - x * s], 1)


def settle(placed, models, SC, facing):
    """Sinks each piece until the backs of its sides are inside the made rock,
    and drops those that would have to go in too far."""

    def open_air(o, v):
        """Whether what's met first that way, if anything, is its front."""
        h = SC.run((o + v * 0.03).astype(np.float32), np.tile(v, (len(o), 1)).astype(np.float32), query="INTERSECT")
        return (h < 0) | (facing[h] @ v < 0)

    kept, sunk = [], []
    for c in placed:
        m, R = models[c["name"]][2], c["R"]
        if m["end"].any():
            stone = c["name"] in STONES
            y = R[:, 2] if stone else R[:, 1]
            deep = np.ptp(m["p"][:, 2 if stone else 1]) * c["size"]
            q = m["p"][m["end"]][::2] * c["size"] @ R.T + c["at"]
            for sink in np.linspace(0, 0.4, 9) * deep:
                if open_air(q - y * sink, y).mean() < 0.03:
                    break
            else:
                continue
            c["at"] = c["at"] - y * sink
            sunk.append(sink / deep)
        kept.append(c)
    print("settled", len(kept), "of", len(placed), "sunk", np.mean(sunk).round(3), flush=True)
    return kept


if __name__ == "__main__":
    t0 = time.time()
    d = np.load(WORK + "/lit.npz")
    P, F = d["allP"], d["allF"]
    groups, FS = pickle.load(open(WORK + "/groups.pkl", "rb"))
    SC = rs.EmbreeScene()
    TriangleMesh(SC, P.astype(np.float32), F)
    ray = lambda o, v: SC.run(o.astype(np.float32), v.astype(np.float32), query="DISTANCE")
    way = d["allN"][F].sum(1)
    near = np.concatenate([np.arange(a, b) for n, a, b, _, vx in groups if n == "rock" and vx <= 2.0])
    p, n = P[near], d["N"][near]
    # where the pilot flies: before the dam, over it, and down the canyon
    eyes = []
    while len(eyes) < 70:
        e = rng.uniform([-10, -200, 5], [300, 200, 250])
        r = 260 - np.hypot(260 - e[0], e[1])
        if e[0] < 60 and e[2] < 212 and r < damface(np.array(0.0), np.array(e[2]))[0][0] + 6:
            continue
        up = ray(np.array([e]), np.array([[0, 0, 1.0]]))[0]
        if up > 1e4:
            eyes.append(e)
    seen = np.zeros(len(p), int)
    closest = np.full(len(p), 1e9)
    o = p + n * 0.6
    for e in eyes:
        v = e - o
        far = np.linalg.norm(v, axis=1)
        ok = ((v * n).sum(1) > 0) & (far < 520)
        h = ray(o[ok], v[ok] / far[ok][:, None])
        k = np.where(ok)[0]
        k = k[h > far[ok] - 1]
        seen[k] += 1
        closest[k] = np.minimum(closest[k], far[k])
    print("seen", (seen > 0).mean().round(3), round(time.time() - t0), flush=True)
    tree = cKDTree(p)

    def facing(tree, n, q, r):
        i = tree.query_ball_point(q, r)
        v = n[i].sum(0)
        return v / np.linalg.norm(v)

    def cover(p, n, want, tree, names, bigger, most, rest):
        """Sets cliffs over what's wanted of the made rock until only `rest`
        of it still shows."""
        left = want.copy()
        total = left.sum()
        odds = np.array([WALLS[k][0] for k in names])
        placed, tries = [], 0
        ids = np.where(want)[0]
        while left.sum() > rest * total and tries < most:
            tries += 1
            live = ids[left[ids]]
            i = live[rng.integers(len(live))]
            name = names[rng.choice(len(names), p=odds / odds.sum())]
            _, a, b = WALLS[name]
            size = a + (b - a) * rng.random() ** 1.4
            if tries > most * 0.55:
                size = a * rng.uniform(0.7, 1.1)
            size *= bigger
            m = bare[name]
            half = np.abs(m["p"][:, [0, 2]]).max(0) * size
            out = facing(tree, n, p[i], 0.55 * half.max())
            if out[2] > 0.80 or out[2] < -0.5:
                left[i] = False
                continue
            best = None
            for _ in range(5):
                # its beds lie nearly level, as they do in one canyon
                R = frame(out, rng.normal(0, 0.06) + (np.pi if rng.random() < 0.3 else 0), rng.normal(0, 0.20))
                q = m["p"] * size @ R.T + p[i]
                y = R[:, 1]
                # how deep inside the made rock each corner would be
                up = 40 * bigger
                s = up - ray(q + y * up, np.tile(-y, (len(q), 1)))
                s = np.where(s < -1.5 * up, -1.5 * up, s) / bigger
                edge = rims[name] & (m["p"][:, 1] < 0.6 * m["p"][:, 1].max())
                push = np.percentile(s[edge], 24)
                shown = (s < push) & (m["n"][:, 1] > 0)
                hang = np.maximum(push - s[edge], 0).mean()
                score = shown.sum() / (m["n"][:, 1] > 0).sum() - 0.06 * hang - max(push, 0) * 0.02
                if best is None or score > best[0]:
                    best = (score, R, push)
            score, R, push = best
            if score < 0.30 or push < -9:
                left[i] = tries % 2 > 0
                continue
            at = p[i] + R[:, 1] * push * bigger
            # what of the made rock this hides
            j = np.array(tree.query_ball_point(p[i], half.max() * 1.3))
            g = (p[j] - at) @ R / size
            ext = np.abs(m["p"]).max(0)
            in_ = (np.abs(g[:, 0]) < ext[0] * 0.86) & (np.abs(g[:, 2]) < ext[2] * 0.86) & (g[:, 1] < ext[1] * 1.1) & (g[:, 1] > -ext[1] * 1.2)
            if left[j[in_]].sum() < 0.30 * want[j[in_]].sum():
                continue
            left[j[in_]] = False
            left[i] = False
            placed.append(dict(name=name, at=at, R=R, size=size))
        placed = settle(placed, models, SC, way)
        print("walls", len(placed), "covered", round(1 - left.sum() / max(total, 1), 3), "tries", tries, round(time.time() - t0), flush=True)
        return placed

    # the walls
    steep = np.abs(n[:, 2]) < 0.80
    dry = np.where(p[:, 0] < 4, p[:, 2] > 199, p[:, 2] > -9)
    # not over the road, the towers or the powerhouse
    clear = ~((np.abs(np.hypot(260 - p[:, 0], p[:, 1]) - 252) < 9) & (np.abs(p[:, 2] - 210) < 9) & (p[:, 0] < 170))
    want = (seen >= 3) & (closest < 135) & (p[:, 0] < 330) & (p[:, 0] > -60) & steep & dry & clear
    models = {k: load(CLIFFS, k) for k in (*WALLS, *STONES)}
    bare = {k: dict(zip("pnf", (q["p2"], q["n2"], q["f2"]))) for k in WALLS for q in [np.load(f"{CLIFFS}/{k}.npz")]}
    rims = {k: rim(bare[k]) for k in WALLS}
    placed = cover(p, n, want, tree, list(WALLS), 1.0, 3600, 0.12)
    walls = len(placed)

    # stones on the slopes and by the river, thickest at the foot of things
    flat = (seen >= 2) & (closest < 170) & (n[:, 2] > 0.72) & dry & clear & (np.hypot(p[:, 0] - 120, p[:, 1]) < 420)
    ids = np.where(flat)[0]
    names, odds = list(STONES), np.array([v[0] for v in STONES.values()])
    for i in rng.choice(ids, min(420, len(ids)), replace=False):
        for k in range(rng.integers(1, 4)):
            q = p[i] + np.array([*rng.normal(0, 2.4, 2), 30.0]) * (k > 0) + np.array([0, 0, 30.0]) * (k == 0)
            h = ray(q[None], np.array([[0, 0, -1.0]]))[0]
            if h > 60:
                continue
            name = names[rng.choice(len(names), p=odds / odds.sum())]
            _, a, b = STONES[name]
            size = (a + (b - a) * rng.random() ** 2.2) * (1 if k == 0 else 0.55)
            t = rng.uniform(0, 2 * np.pi)
            lean = n[i] * 0.6 + np.array([0, 0, 0.6]) + rng.normal(0, 0.16, 3)
            z = lean / np.linalg.norm(lean)
            x = np.cross([np.sin(t), np.cos(t), 0], z)
            x /= np.linalg.norm(x)
            R = np.stack([x, np.cross(z, x), z], 1)
            tall = models[name][2]["p"][:, 2].max() * size
            at = q - np.array([0, 0, h]) - z * tall * rng.uniform(0.12, 0.40)
            placed.append(dict(name=name, at=at, R=R, size=size))
    placed = settle(placed, models, SC, way)
    print("stones", len(placed) - walls, round(time.time() - t0), flush=True)
    for c in placed:
        c["tint"] = d["C"][near[tree.query(c["at"] + c["R"][:, 1] * 2, k=60)[1]], :3].mean(0)

    # the valley's own walls, behind and beside Mercy, only ever seen from
    # the town: fewer and far bigger, and none of the round stones, which
    # look like pebbles when they're made that big
    rock = np.concatenate([np.arange(a, b) for name, a, b, _, _ in groups if name == "rock"])
    q = P[rock]
    rock = rock[(q[:, 0] > 325) & (q[:, 0] < 1750) & (np.abs(q[:, 1]) < 700)]
    p, n = P[rock], d["N"][rock]
    seen = np.zeros(len(p), int)
    o = p + n * 1.5
    for _ in range(40):
        e = rng.uniform([880, -60, 5], [1460, 180, 130])
        v = e - o
        far = np.linalg.norm(v, axis=1)
        k = np.where((v * n).sum(1) > 0)[0]
        h = ray(o[k], v[k] / far[k][:, None])
        seen[k[h > far[k] - 3]] += 1
    want = (seen >= 3) & (np.abs(n[:, 2]) < 0.72) & (p[:, 2] > 4)
    print("valley", want.sum(), "of", len(p), flush=True)
    tree = cKDTree(p)
    more = cover(p, n, want, tree, ["mountainside"], 2.8, 1100, 0.10)
    for c in more:
        c["tint"] = d["C"][rock[tree.query(c["at"] + c["R"][:, 1] * 6, k=60)[1]], :3].mean(0)
    placed += more
    pickle.dump(placed, open(WORK + "/cliffs.pkl", "wb"))
    from collections import Counter

    print(Counter(c["name"] for c in placed))
