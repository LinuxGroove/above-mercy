"""Light kept in pictures: on the dam's face (sharp, for the towers'
shadows), through the canyon's air (for mist, spray and the pilot), and the
canyon from above (for reflections in the lake)."""
import sys
import time
from multiprocessing import Pool

import numpy as np
from embreex import rtcore_scene as rs
from embreex.mesh_construction import TriangleMesh

import light
from light import SUN, SUNC, damface, split
from scipy.ndimage import gaussian_filter as gf

SRC, OUT = sys.argv[1], sys.argv[2]
t0 = time.time()
d = np.load(SRC + "/lit.npz")
P, F, RAD = d["allP"], d["allF"], d["RAD"]
SC = rs.EmbreeScene()
TriangleMesh(SC, P.astype(np.float32), F)
light.SC, light.F, light.RAD = SC, F, RAD


def sun_at(a):
    i0, i1 = a
    p = PT[i0:i1]
    rng = np.random.default_rng(i0)
    o = np.zeros(len(p), np.float32)
    for q in range(M):
        v = SUN + rng.normal(0, 0.0035, (len(p), 3))
        o += light.cast(p + (NT[i0:i1] * 0.15 if NT is not None else rng.uniform(-VOX / 2, VOX / 2, (len(p), 3))), v)[0] < 0
    return o / M


def air(a):
    """The light from all round at a spot in the air."""
    i0, i1 = a
    p = PT[i0:i1]
    rng = np.random.default_rng(i0)
    E = np.zeros((len(p), 3), np.float32)
    n = 32
    for q in range(n):
        z = 1 - 2 * ((q + 0.5) / n)
        f = q * 2.399963 + rng.random(len(p)) * 0.4
        r = np.sqrt(1 - z * z)
        v = np.stack([r * np.cos(f), r * np.sin(f), np.full(len(p), z)], 1)
        g, hu, hv = light.cast(p, v)
        L = np.zeros((len(p), 3), np.float32)
        h = g >= 0
        L[~h] = light.sky(v[~h])
        w = F[g[h]]
        L[h] = RAD[w[:, 0]] * (1 - hu[h] - hv[h])[:, None] + RAD[w[:, 1]] * hu[h][:, None] + RAD[w[:, 2]] * hv[h][:, None]
        E += L
    return E / n


def run(fn, n, size=60000):
    with Pool(4) as p:
        return np.concatenate(p.map(fn, split(n, size), 1))


PH = np.radians(62)
# the face: how much sun, 5 cm to a texel across
W, H = 4096, 2048
u, v = np.meshgrid((np.arange(W) + 0.5) / W, 1 - (np.arange(H) + 0.5) / H)
p, n = damface(u * 2 * PH - PH, -14 + 224 * v)
PT, NT, M = p.reshape(-1, 3).astype(np.float32), n.reshape(-1, 3).astype(np.float32), 5
s = run(sun_at, len(PT), 200000).reshape(H, W)
gf(s, 0.8).__mul__(255).round().clip(0, 255).astype(np.uint8).tofile(OUT + "/dam_sun.r8")
print("face sun", s.mean(), round(time.time() - t0), flush=True)
W, H = 512, 256
u, v = np.meshgrid((np.arange(W) + 0.5) / W, 1 - (np.arange(H) + 0.5) / H)
p, n = damface(u * 2 * PH - PH, -14 + 224 * v)
light.P, light.N = p.reshape(-1, 3).astype(np.float32), n.reshape(-1, 3).astype(np.float32)
with Pool(4) as pool:
    r = pool.map(light.skies, [(a, b, 96) for a, b in split(W * H, 20000)], 1)
I = np.concatenate([q[0] for q in r]).reshape(H, W, 3)
A = np.concatenate([q[1] for q in r]).reshape(H, W)
B = np.concatenate([q[2] for q in r]).reshape(H, W, 3)
I, A, B = [gf(q, (1.2, 1.2, 0)[: q.ndim]) for q in (I, A, B)]
np.concatenate([np.sqrt(I / 32), A[..., None]], -1).__mul__(255).round().clip(0, 255).astype(np.uint8).tofile(OUT + "/dam_light.rgba")
print("face sky", I.mean((0, 1)), round(time.time() - t0), flush=True)
# the canyon's air: sun in a fine grid, the rest in a coarse one
lo = np.array([-120, -384, -16.0])
VOX, NT, M = 4.0, None, 4
c = (208, 192, 112)
g = np.stack(np.meshgrid(*[np.arange(k) + 0.5 for k in c], indexing="ij"), -1) * VOX + lo
PT = g.reshape(-1, 3).astype(np.float32)
s = run(sun_at, len(PT), 200000).reshape(c)
# stored x, then up, then toward the game's +z
s[:, ::-1].transpose(1, 2, 0).__mul__(255).round().astype(np.uint8).tofile(OUT + "/air_sun.r8")
print("air sun", s.mean(), round(time.time() - t0), flush=True)
VOX = 16.0
c = (52, 48, 28)
g = np.stack(np.meshgrid(*[np.arange(k) + 0.5 for k in c], indexing="ij"), -1) * VOX + lo
PT = g.reshape(-1, 3).astype(np.float32)
s = run(air, len(PT), 10000).reshape(*c, 3)
q = np.ones((*c, 4), np.float16)
q[..., :3] = s
q[:, ::-1].transpose(1, 2, 0, 3).astype("<f2").tofile(OUT + "/air_light.rgba16f")
print("air sky", s.mean((0, 1, 2)), round(time.time() - t0), flush=True)
# from above, for the lake: height and what it looks like
K = 1024
x = -1700 + (np.arange(K) + 0.5) * 2200 / K
y = 1100 - (np.arange(K) + 0.5) * 2200 / K
X, Y = np.meshgrid(x, y)
o = np.stack([X, Y, 0 * X + 3000], -1).reshape(-1, 3)
r = light.cast(o, np.tile([[0, 0, -1.0]], (len(o), 1)), True)
ok = r["primID"] >= 0
w = F[r["primID"]]
c = RAD[w[:, 0]] * (1 - r["u"] - r["v"])[:, None] + RAD[w[:, 1]] * r["u"][:, None] + RAD[w[:, 2]] * r["v"][:, None]
q = np.zeros((K * K, 4), np.float16)
q[:, :3] = c
q[:, 3] = np.where(ok, 3000 - r["tfar"], -50)
q.astype("<f2").tofile(OUT + "/above.rgba16f")
print("above", round(time.time() - t0), flush=True)
