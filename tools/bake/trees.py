"""The town's four trees: limbs grown by dice, with sprays of leaves cut out of
one small picture. Each at three levels of detail."""
import pickle
import sys

import numpy as np
from embreex import rtcore_scene as rs
from embreex.mesh_construction import TriangleMesh
from PIL import Image, ImageDraw
from scipy.ndimage import uniform_filter

# height, spread, leaves' colour, how upright
TREES = [(1, 11.0, 1.0, (0.055, 0.095, 0.022), 0.0), (2, 13.0, 1.05, (0.055, 0.095, 0.022), 0.0), (3, 9.0, 0.9, (0.055, 0.095, 0.022), 0.0), (4, 15.0, 0.5, (0.04, 0.075, 0.02), 1.0)]
# sprays, how much bigger they are, the thinnest limb kept
DETAIL = [(5200, 1.0, 0.0), (1500, 1.75, 0.035), (420, 3.0, 0.09)]


def leaves(path, S=256, k=4):
    """Four sprays of leaves side by side: which way each leans, how light it
    is, and where there are any."""
    out = np.zeros((S, S * 4, 4), np.uint8)
    rng = np.random.default_rng(8)
    for v in range(4):
        tone = Image.new("L", (S * k, S * k), 0)
        lx, ly, al = (Image.new("L", tone.size, 128), Image.new("L", tone.size, 128), Image.new("L", tone.size, 0))
        D = [ImageDraw.Draw(i) for i in (tone, lx, ly, al)]
        # a twig with leaves either side of it, tip up
        spots = []
        for i in range(17):
            t = i / 16
            side = 1 if i % 2 else -1
            spots.append((0.5 + 0.10 * np.sin(t * 3 + v) + side * 0.03, 0.97 - 0.60 * t, side * rng.uniform(0.5, 1.25) * (1 - 0.7 * t)))
        for i in range(5):
            spots.append((rng.uniform(0.25, 0.75), rng.uniform(0.3, 0.75), rng.uniform(-1.4, 1.4)))
        D[3].line([(S * k * (0.5 + 0.10 * np.sin(t * 3 + v)), S * k * (1.0 - 0.66 * t)) for t in np.linspace(0, 1, 12)], fill=255, width=5)
        D[0].line([(S * k * (0.5 + 0.10 * np.sin(t * 3 + v)), S * k * (1.0 - 0.66 * t)) for t in np.linspace(0, 1, 12)], fill=60, width=5)
        for x, y, a in spots:
            a += rng.normal(0, 0.15)
            L, w = rng.uniform(0.24, 0.33), rng.uniform(0.07, 0.10)
            u = np.linspace(0, 1, 14)
            r = w * np.sin(np.pi * u**0.8) ** 0.9 * (1 - 0.35 * u)
            d, s = np.array([np.sin(a), -np.cos(a)]), np.array([np.cos(a), np.sin(a)])
            mid = np.array([x, y]) + d * (u[:, None] * L)
            g = int(rng.uniform(110, 235))
            for sg in (-1, 1):
                edge = mid + s * sg * r[:, None]
                q = [tuple(p * S * k) for p in np.concatenate([mid, edge[::-1]])]
                D[0].polygon(q, fill=int(g * (1 if sg > 0 else 0.86)))
                D[1].polygon(q, fill=int(128 + 80 * s[0] * sg))
                D[2].polygon(q, fill=int(128 + 80 * s[1] * sg))
                D[3].polygon(q, fill=255)
            D[0].line([tuple(p * S * k) for p in mid], fill=min(g + 40, 255), width=4)
        a = np.asarray(al.resize((S, S), Image.BOX))
        for c, im in enumerate((lx, ly, tone)):
            # what's in a leaf carries on past its edges, so small sizes don't
            # go dark
            on = (np.asarray(al) > 0).astype(np.float32)
            w = np.asarray(im, np.float32) * on
            much = uniform_filter(on, 49)
            f = np.where(on > 0, w, np.where(much > 0.002, uniform_filter(w, 49) / (much + 1e-6), 128.0))
            out[:, v * S : (v + 1) * S, c] = f.reshape(S, k, S, k).mean((1, 3)).clip(0, 255)
        out[:, v * S : (v + 1) * S, 3] = a
    Image.fromarray(out).save(path)


def grown(seed, H, spread, upright):
    r = np.random.default_rng(seed)
    limbs, tips = [], []

    def grow(p, d, L, rad, lev):
        n = max(3, int(L / 0.35))
        pts = [p.copy()]
        for _ in range(n):
            d = d + r.normal(0, 0.10 + 0.03 * lev, 3)
            d[2] += 0.02 + upright * 0.05 if lev else 0
            d /= np.linalg.norm(d)
            p = p + d * L / n
            pts.append(p.copy())
        rr = np.linspace(rad, rad * (0.55 if lev < 4 else 0.25), n + 1)
        limbs.append((np.array(pts), rr))
        if lev >= 4 or L < 0.45:
            tips.append(np.array(pts))
            return
        if lev >= 3:
            tips.append(np.array(pts[n // 2 :]))
        k = [0, 5, 4, 4, 3, 3][lev + 1]
        for i in range(k):
            t = r.uniform(0.42 if lev == 0 else 0.3, 1.0) if i else 1.0
            j = int(t * n)
            b = r.normal(0, 1, 3)
            b -= d * (b @ d)
            b /= np.linalg.norm(b)
            a = r.uniform(0.45, 1.0) * spread if i else 0.25
            nd = d * np.cos(a) + b * np.sin(a)
            nd[2] += 0.10
            nd /= np.linalg.norm(nd)
            grow(pts[j], nd, L * r.uniform(0.55, 0.78), rr[j] * r.uniform(0.5, 0.7) if i else rr[-1], lev + 1)

    grow(np.zeros(3), np.array([0, 0, 1.0]), H * 0.36, H * 0.022, 0)
    return limbs, np.concatenate(tips), r


def tree(seed, H, spread, tint, upright):
    limbs, tips, r = grown(seed, H, spread, upright)
    mid = tips.mean(0)
    size = tips.std(0) * 2 + 0.5
    levels = []
    for nl, big, thin in DETAIL:
        P, Nn, L, F = [], [], [], []
        at = 0
        for p, rr in limbs:
            if rr[0] < thin:
                continue
            if thin > 0.05:
                p, rr = p[:: max(1, len(p) // 3)], rr[:: max(1, len(rr) // 3)]
                if len(p) < 2:
                    continue
            k = 8 if rr[0] > 0.05 and thin < 0.05 else 4
            a = np.linspace(0, 2 * np.pi, k, endpoint=False)
            t = np.gradient(p, axis=0)
            t /= np.linalg.norm(t, axis=1, keepdims=True)
            e = np.cross(t, [0.3, 0.9, 0.1])
            e /= np.linalg.norm(e, axis=1, keepdims=True)
            g = np.cross(t, e)
            n = np.cos(a)[None, :, None] * e[:, None] + np.sin(a)[None, :, None] * g[:, None]
            P.append((p[:, None] + rr[:, None, None] * n).reshape(-1, 3))
            Nn.append(n.reshape(-1, 3))
            L.append(np.tile([0.0, 0, 0, 0.5], (len(p) * k, 1)))
            i = np.arange(len(p) - 1)[:, None] * k + np.arange(k)[None]
            j = np.arange(len(p) - 1)[:, None] * k + (np.arange(k)[None] + 1) % k
            F.append(np.concatenate([np.stack([i, j, j + k], -1).reshape(-1, 3), np.stack([i, j + k, i + k], -1).reshape(-1, 3)]) + at)
            at += len(p) * k
        q = tips[r.integers(0, len(tips), nl)] + r.normal(0, 0.20, (nl, 3))
        a = r.normal(0, 1, (nl, 3)) + (q - mid) / size * 0.8 + [0, 0, -0.2]
        a /= np.linalg.norm(a, axis=1, keepdims=True)
        b = np.cross(a, r.normal(0, 1, (nl, 3)))
        b /= np.linalg.norm(b, axis=1, keepdims=True)
        s = r.uniform(0.27, 0.40, (nl, 1)) * (H / 11) ** 0.3 * big
        P.append(np.stack([q - b * s - a * s, q + b * s - a * s, q + b * s + a * s, q - b * s + a * s], 1).reshape(-1, 3))
        # lit as part of the crown more than as a flat card
        n = np.cross(b, a)
        o = (q - mid) / size**1.5
        n *= np.sign((n * o).sum(1, keepdims=True) + 1e-9)
        n = n * 0.45 + o / (np.linalg.norm(o, axis=1, keepdims=True) + 1e-6)
        n /= np.linalg.norm(n, axis=1, keepdims=True)
        Nn.append(np.repeat(n, 4, 0))
        v = r.integers(0, 4, nl)
        uv = np.stack([np.stack([(v + x) / 4, np.full(nl, y)], 1) for x, y in ((0.02, 1.0), (0.98, 1.0), (0.98, 0.0), (0.02, 0.0))], 1)
        dice = np.repeat(r.random(nl), 4)
        L.append(np.concatenate([uv.reshape(-1, 2), np.ones((nl * 4, 1)), dice[:, None]], 1))
        i = np.arange(nl)[:, None] * 4 + at
        F.append(np.concatenate([i + [0, 1, 2], i + [0, 2, 3]]))
        levels.append([np.concatenate(P), np.concatenate(Nn), np.concatenate(L), np.concatenate(F), len(P) and at])
    # how much of the sky each corner sees through the crown: a card is only
    # part leaves, so rays get through some of them
    p0, _, _, f0, _ = levels[0]
    sc = rs.EmbreeScene()
    TriangleMesh(sc, p0.astype(np.float32), f0.astype(np.int32))
    out = []
    for p, n, l, f, bark in levels:
        A = np.zeros(len(p))
        m = 24
        for _ in range(m):
            d = r.normal(0, 1, (len(p), 3))
            d[:, 2] = np.abs(d[:, 2])
            d /= np.linalg.norm(d, axis=1, keepdims=True)
            o, w = p + d * 0.25, np.ones(len(p))
            for _ in range(5):
                h = sc.run(o.astype(np.float32), d.astype(np.float32), query="DISTANCE")
                hit = h < 90
                w[hit] *= 0.55
                o = np.where(hit[:, None], o + d * (h[:, None] + 0.03), o + d * 1000)
            A += w / m
        col = np.where(l[:, 2:3] > 0.5, np.array([tint]), np.array([[0.105, 0.085, 0.066]]))
        out.append(dict(p=p, n=n, l=l, f=f, a=A, c=col, bark=bark))
        print(seed, len(p), len(f), A.mean())
    return out


if __name__ == "__main__":
    leaves(sys.argv[2] + "/leaves.png")
    pickle.dump([tree(*t) for t in TREES], open(sys.argv[1], "wb"), 4)
