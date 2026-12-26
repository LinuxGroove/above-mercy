"""What's behind Mercy's windows: a room for each trade on Main Street and a few
for the floors above, built and lit here, then kept as a picture and how deep
each dot of it is. town.wesl looks through the pane into that, so counters
stand in front of shelves as you go past.

  python rooms.py WORK OUT [room ...]     # all of them, or only some again

Every room is 11 m wide, 4 m high and 7 m deep, seen from 9 m outside the
glass; the shader stretches it to the shop it's in. Needs pip's bpy."""
import math
import os
import sys

import bpy
import numpy as np

WORK, OUT = sys.argv[1], sys.argv[2]
ONLY = sys.argv[3:]
W, D, H, BACK = 5.5, 7.0, 4.0, 9.0
SIZE = (1280, 466)

rng = np.random.default_rng(1)
parts = []


def add(v, f, c, rough=0.6, emit=0.0):
    parts.append((np.asarray(v, np.float32), np.asarray(f, np.int32), tuple(c), rough, emit))


CUBE = np.array([[a, b, c] for a in (0, 1) for b in (0, 1) for c in (0, 1)], float)
CUBE_F = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [1, 5, 7], [1, 7, 3], [0, 2, 6], [0, 6, 4]])


def box(x0, x1, y0, y1, z0, z1, c, rough=0.6, emit=0.0, turn=0.0, lean=0.0):
    v = (CUBE - [0.5, 0.5, 0]) * [x1 - x0, y1 - y0, z1 - z0]
    if lean:
        k, s = math.cos(lean), math.sin(lean)
        v = np.stack([v[:, 0] * k + v[:, 2] * s, v[:, 1], -v[:, 0] * s + v[:, 2] * k], 1)
    if turn:
        k, s = math.cos(turn), math.sin(turn)
        v = np.stack([v[:, 0] * k - v[:, 1] * s, v[:, 0] * s + v[:, 1] * k, v[:, 2]], 1)
    add(v + [(x0 + x1) / 2, (y0 + y1) / 2, z0], CUBE_F, c, rough, emit)


def lathe(x, y, z, line, c, rough=0.4, emit=0.0, n=14):
    """Turned things: a line of (radius, height) taken round."""
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    r = np.array(line, float)
    v = np.stack([x + r[:, :1] * np.cos(a), y + r[:, :1] * np.sin(a), z + r[:, 1:] * np.ones(n)], -1).reshape(-1, 3)
    f = []
    for i in range(len(r) - 1):
        for j in range(n):
            a_, b_ = i * n + j, i * n + (j + 1) % n
            f += [[a_, b_, b_ + n], [a_, b_ + n, a_ + n]]
    add(v, f, c, rough, emit)


def can(x, y, z, r, h, c, rough=0.4, n=12):
    lathe(x, y, z, [(0, 0), (r, 0), (r, h), (0, h)], c, rough, n=n)


def ball(x, y, z, rx, ry, rz, c, rough=0.6, emit=0.0, n=9):
    t = np.linspace(0.02, np.pi - 0.02, 7)
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    v = np.stack([x + rx * np.sin(t)[:, None] * np.cos(a), y + ry * np.sin(t)[:, None] * np.sin(a), z + rz * np.cos(t)[:, None] * np.ones(n)], -1).reshape(-1, 3)
    f = []
    for i in range(6):
        for j in range(n):
            a_, b_ = i * n + j, i * n + (j + 1) % n
            f += [[a_, b_ + n, b_], [a_, a_ + n, b_ + n]]
    add(v, f, c, rough, emit)


WOOD, DARKWOOD, PAINTED = (0.23, 0.12, 0.055), (0.075, 0.035, 0.018), (0.52, 0.49, 0.42)
STEEL, BRASS, BLACK, CREAM = (0.42, 0.42, 0.42), (0.50, 0.32, 0.10), (0.015, 0.015, 0.016), (0.66, 0.60, 0.48)
GROCER = [(0.45, 0.03, 0.02), (0.60, 0.42, 0.04), (0.04, 0.16, 0.09), (0.04, 0.08, 0.26), (0.62, 0.58, 0.48), (0.50, 0.17, 0.03), (0.16, 0.05, 0.03), (0.62, 0.62, 0.60)]
BOOKS = [(0.20, 0.03, 0.02), (0.03, 0.08, 0.05), (0.03, 0.05, 0.13), (0.30, 0.20, 0.08), (0.10, 0.05, 0.03), (0.42, 0.36, 0.26), (0.05, 0.04, 0.04), (0.33, 0.10, 0.04)]
CLOTH = [(0.05, 0.07, 0.14), (0.30, 0.25, 0.17), (0.16, 0.05, 0.04), (0.50, 0.47, 0.40), (0.07, 0.10, 0.06), (0.14, 0.13, 0.13), (0.35, 0.16, 0.06), (0.10, 0.18, 0.24)]
BLOOM = [(0.62, 0.03, 0.05), (0.70, 0.28, 0.35), (0.72, 0.50, 0.04), (0.70, 0.68, 0.62), (0.32, 0.08, 0.42), (0.70, 0.20, 0.03)]


def pick(from_, spread=0.25):
    c = np.array(from_[int(rng.integers(len(from_)))])
    return np.clip(c * rng.uniform(1 - spread, 1 + spread), 0, 0.85)


# ---- what stands on a shelf: each fills from u0 to u1 along it. `put` turns
# along, out and up into a place, so one shelf works on any wall
def packets(put, u0, u1, d, h, of=GROCER):
    u = u0
    while u < u1 - 0.06:
        w, c = rng.uniform(0.07, 0.20), pick(of)
        hh = min(rng.uniform(0.14, 0.32), h * 0.9)
        for _ in range(int(rng.integers(2, 6))):
            if u + w > u1:
                break
            put(u, u + w * 0.96, 0.03, d - rng.uniform(0.02, 0.07), 0, hh * rng.uniform(0.98, 1.02), c)
            put(u + w * 0.12, u + w * 0.84, d - 0.03, d - 0.018, hh * 0.55, hh * 0.82, np.clip(c * 0.3 + 0.42, 0, 0.8))
            u += w
        u += rng.uniform(0, 0.05) if rng.random() < 0.8 else rng.uniform(0.1, 0.3)


def tins(put, u0, u1, d, h, of=GROCER):
    u = u0 + 0.05
    while u < u1 - 0.05:
        r, c = rng.uniform(0.035, 0.055), pick(of)
        hh = r * rng.uniform(2.1, 3.0)
        for _ in range(int(rng.integers(3, 9))):
            if u + r > u1:
                break
            for k in range(max(1, min(int(rng.integers(1, 4)), int(h * 0.92 / hh)))):
                put.can(u, d - 0.07, k * hh, r, hh * 0.97, c)
            u += 2.08 * r
        u += rng.uniform(0, 0.08)


def bottles(put, u0, u1, d, h, of=((0.05, 0.10, 0.03), (0.16, 0.07, 0.02), (0.35, 0.40, 0.38), (0.03, 0.06, 0.12))):
    u = u0 + 0.05
    while u < u1 - 0.05:
        r, c = rng.uniform(0.028, 0.045), pick(of)
        hh = min(rng.uniform(0.20, 0.32), h * 0.92)
        label = pick(GROCER)
        for _ in range(int(rng.integers(2, 7))):
            if u + r > u1:
                break
            put.turned(u, d - 0.08, [(0, 0), (r, 0), (r, hh * 0.62), (r * 0.35, hh * 0.76), (r * 0.35, hh), (0, hh)], c, 0.12)
            put.turned(u, d - 0.08, [(r * 1.02, hh * 0.18), (r * 1.02, hh * 0.48)], label, 0.6)
            u += 2.2 * r


def books(put, u0, u1, d, h, of=BOOKS):
    u = u0
    while u < u1 - 0.05:
        w, hh = rng.uniform(0.018, 0.055), min(rng.uniform(0.19, 0.29), h * 0.92)
        c = pick(of)
        put(u, u + w * 0.94, 0.05, d - rng.uniform(0.02, 0.06), 0, hh, c)
        if rng.random() < 0.6:
            put(u + w * 0.1, u + w * 0.84, d - 0.05, d - 0.012, hh * 0.72, hh * 0.84, np.clip(c * 0.5 + [0.25, 0.18, 0.06], 0, 0.8))
        u += w
        if rng.random() < 0.05:
            u += rng.uniform(0.05, 0.25)


def shoes(put, u0, u1, d, h, of=((0.05, 0.025, 0.015), (0.015, 0.014, 0.014), (0.22, 0.10, 0.04), (0.45, 0.40, 0.32), (0.20, 0.02, 0.02))):
    u = u0 + 0.10
    while u < u1 - 0.12:
        c = pick(of)
        for k in (0, 0.105):
            put.ball(u + k, d * 0.62, 0.045, 0.044, 0.135, 0.045, c, 0.25)
            put.ball(u + k, d * 0.62 - 0.07, 0.085, 0.038, 0.062, 0.06, c, 0.25)
            put(u + k - 0.04, u + k + 0.04, d * 0.62 - 0.13, d * 0.62 + 0.13, 0, 0.015, BLACK)
        u += rng.uniform(0.27, 0.34)


def folded(put, u0, u1, d, h, of=CLOTH):
    u = u0 + 0.03
    while u < u1 - 0.3:
        z = 0.0
        for _ in range(int(rng.integers(3, 9))):
            t = rng.uniform(0.028, 0.05)
            if z + t > h * 0.9:
                break
            j = rng.normal(0, 0.006, 2)
            put(u + j[0], u + 0.30 + j[0], 0.05, d - 0.04 + j[1], z, z + t * 0.92, pick(of))
            z += t
        u += 0.35


def loaves(put, u0, u1, d, h, of=((0.42, 0.22, 0.08), (0.34, 0.15, 0.05), (0.50, 0.31, 0.13))):
    u = u0 + 0.10
    while u < u1 - 0.1:
        c = pick(of)
        if rng.random() < 0.6:
            put.ball(u, d * 0.55, 0.07, 0.085, 0.15, 0.075, c, 0.7)
        else:
            for k in range(3):
                put.ball(u, d * (0.25 + 0.25 * k), 0.045, 0.06, 0.06, 0.05, c, 0.55)
        u += rng.uniform(0.17, 0.21)


def radios(put, u0, u1, d, h, of=((0.16, 0.07, 0.03), (0.05, 0.05, 0.05), (0.48, 0.42, 0.32), (0.06, 0.16, 0.15), (0.35, 0.05, 0.03))):
    u = u0 + 0.05
    while u < u1 - 0.3:
        w = rng.uniform(0.28, 0.55)
        hh, c = min(w * rng.uniform(0.55, 0.8), h * 0.9), pick(of)
        if u + w > u1:
            break
        put(u, u + w, 0.06, d - 0.05, 0, hh, c, 0.3)
        put(u + w * 0.08, u + w * 0.66, d - 0.05, d - 0.04, hh * 0.16, hh * 0.88, (0.05, 0.05, 0.045) if rng.random() < 0.5 else (0.30, 0.23, 0.13), 0.35)
        for k in (0.3, 0.62):
            put.ball(u + w * 0.83, d - 0.045, hh * k, 0.028, 0.02, 0.028, CREAM, 0.3)
        u += w + rng.uniform(0.05, 0.16)


def tools(put, u0, u1, d, h):
    """Hung on a board: handles down, heads up."""
    u = u0 + 0.06
    while u < u1 - 0.05:
        c, hh = pick(((0.35, 0.18, 0.06), (0.42, 0.04, 0.02), (0.04, 0.10, 0.22))), h * rng.uniform(0.55, 0.9)
        put(u - 0.014, u + 0.014, 0.02, 0.05, h * 0.92 - hh, h * 0.85, c)
        w = rng.uniform(0.04, 0.11)
        put(u - w, u + w * 0.6, 0.02, 0.055, h * 0.84, h * 0.94, STEEL, 0.3)
        u += 2 * w + 0.05


def tubs(put, u0, u1, d, h):
    u = u0 + 0.11
    while u < u1 - 0.1:
        c = pick(((0.55, 0.53, 0.48), (0.40, 0.06, 0.03), (0.04, 0.10, 0.20), (0.40, 0.38, 0.36)))
        put.can(u, d * 0.55, 0, 0.095, min(0.2, h * 0.8), c)
        put.can(u, d * 0.55, 0.06, 0.097, 0.08, pick(GROCER))
        u += 0.205


class Along:
    """A shelf's own directions: along it, out from the wall, up."""

    def __init__(s, at, along, out, z):
        s.at, s.a, s.o, s.z = np.array(at, float), np.array(along, float), np.array(out, float), z

    def spot(s, u, d):
        return s.at + s.a * u + s.o * d

    def __call__(s, u0, u1, d0, d1, z0, z1, c, rough=0.55, emit=0.0):
        p, q = s.spot(u0, d0), s.spot(u1, d1)
        lo, hi = np.minimum(p, q), np.maximum(p, q)
        box(lo[0], hi[0], lo[1], hi[1], s.z + z0, s.z + z1, c, rough, emit)

    def can(s, u, d, z, r, h, c, rough=0.35):
        can(*s.spot(u, d), s.z + z, r, h, c, rough)

    def turned(s, u, d, line, c, rough):
        lathe(*s.spot(u, d), s.z, line, c, rough, n=10)

    def ball(s, u, d, z, ru, rd, rz, c, rough=0.6):
        x, y = s.spot(u, d)
        a = abs(s.a[0]) > 0.5
        ball(x, y, s.z + z, ru if a else rd, rd if a else ru, rz, c, rough)


def case(at, along, out, long, levels, fill, d=0.38, top=2.5, c=WOOD, base=0.35, back=True):
    """A shelf unit against a wall with what's on each shelf."""
    s = Along(at, along, out, 0.0)
    if back:
        s(0, long, 0, 0.02, 0, top, np.array(c) * 0.6)
    s(0, long, 0, d + 0.06, 0, base, c)
    s(-0.03, long + 0.03, 0, d + 0.05, top, top + 0.09, c)
    n = max(1, round(long / 1.2))
    for k in range(n + 1):
        u = long * k / n
        s(u - 0.018, u + 0.018, 0, d, base, top, c)
    step = (top - base) / levels
    for j in range(levels):
        z = base + j * step
        s(0, long, 0, d, z - 0.012, z + 0.014, c)
        for k in range(n):
            t = Along(at, along, out, z + 0.014)
            f = fill[int(rng.integers(len(fill)))]
            f(t, long * k / n + 0.03, long * (k + 1) / n - 0.03, d, step - 0.05)


def left(y0, y1, *a, **k):
    case((-W + 0.02, y0), (0, 1), (1, 0), y1 - y0, *a, **k)


def right(y0, y1, *a, **k):
    case((W - 0.02, y0), (0, 1), (-1, 0), y1 - y0, *a, **k)


def rear(x0, x1, *a, **k):
    case((x0, D - 0.02), (1, 0), (0, -1), x1 - x0, *a, **k)


def counter(x0, x1, y, c=WOOD, top=DARKWOOD, d=0.65, h=1.0, till=True, panels=True):
    box(x0, x1, y, y + d, 0, h, c, 0.45)
    box(x0 - 0.05, x1 + 0.05, y - 0.06, y + d + 0.03, h, h + 0.05, top, 0.18)
    if panels:
        n = max(1, round((x1 - x0) / 0.7))
        for k in range(n):
            a = x0 + (x1 - x0) * k / n
            b = x0 + (x1 - x0) * (k + 1) / n
            box(a + 0.07, b - 0.07, y - 0.015, y, 0.14, h - 0.1, np.array(c) * 1.35, 0.45)
    if till:
        x = x1 - 0.6
        box(x - 0.2, x + 0.2, y + 0.12, y + 0.5, h + 0.05, h + 0.24, (0.10, 0.09, 0.08), 0.3)
        box(x - 0.17, x + 0.17, y + 0.3, y + 0.5, h + 0.24, h + 0.42, (0.10, 0.09, 0.08), 0.3)
        box(x - 0.13, x + 0.13, y + 0.292, y + 0.3, h + 0.30, h + 0.38, (0.02, 0.10, 0.06), 0.2, 0.6)


def lamp(x, y, drop=1.0, r=0.19, power=26, c=(0.06, 0.14, 0.11)):
    z = H - drop
    box(x - 0.006, x + 0.006, y - 0.006, y + 0.006, z + 0.12, H, BLACK)
    lathe(x, y, z, [(r, 0), (r * 0.92, 0.05), (r * 0.35, 0.13), (0.03, 0.17), (0, 0.17)], c, 0.35)
    ball(x, y, z + 0.02, 0.055, 0.055, 0.06, (1, 0.72, 0.42), 0.5, power)


def globe(x, y, drop=0.7, r=0.15, power=5.0):
    z = H - drop
    box(x - 0.01, x + 0.01, y - 0.01, y + 0.01, z + r, H, BRASS, 0.3)
    ball(x, y, z, r, r, r, (1, 0.80, 0.55), 0.5, power, n=16)


def strip(x0, x1, y, z=H - 0.12, power=7.0):
    box(x0, x1, y - 0.09, y + 0.09, z, z + 0.1, (0.6, 0.6, 0.6))
    box(x0 + 0.03, x1 - 0.03, y - 0.05, y + 0.05, z - 0.03, z, (1.0, 0.93, 0.80), 0.5, power)


def stool(x, y, c=(0.35, 0.02, 0.02), h=0.72):
    lathe(x, y, 0, [(0.2, 0), (0.18, 0.02), (0.03, 0.05), (0.03, h - 0.08), (0.17, h - 0.07), (0.17, h), (0, h + 0.02)], STEEL, 0.2)
    lathe(x, y, h - 0.05, [(0.19, 0), (0.195, 0.05), (0.17, 0.09), (0, 0.10)], c, 0.35)


def chair(x, y, turn=0.0, c=DARKWOOD, seat=None):
    k, s = math.cos(turn), math.sin(turn)
    g = lambda a, b: (x + a * k - b * s, y + a * s + b * k)
    for a, b, h in ((-0.18, -0.18, 0.45), (0.18, -0.18, 0.45), (-0.18, 0.18, 0.88), (0.18, 0.18, 0.88)):
        u, w = g(a, b)
        box(u - 0.018, u + 0.018, w - 0.018, w + 0.018, 0, h, c)
    box(x - 0.21, x + 0.21, y - 0.21, y + 0.21, 0.44, 0.48, seat if seat is not None else c, 0.4, turn=turn)
    for z in (0.62, 0.78):
        u, w = g(0, 0.18)
        box(u - 0.18, u + 0.18, w - 0.012, w + 0.012, z, z + 0.07, c, turn=turn)


def table(x, y, w=0.75, d=0.75, c=WOOD, h=0.74, cloth=None):
    box(x - w / 2, x + w / 2, y - d / 2, y + d / 2, h - 0.03, h, c if cloth is None else cloth, 0.3)
    if cloth is not None:
        box(x - w / 2 - 0.004, x + w / 2 + 0.004, y - d / 2 - 0.004, y + d / 2 + 0.004, h - 0.22, h - 0.004, cloth, 0.8)
    for a in (-1, 1):
        for b in (-1, 1):
            u, v = x + a * (w / 2 - 0.05), y + b * (d / 2 - 0.05)
            box(u - 0.022, u + 0.022, v - 0.022, v + 0.022, 0, h, np.array(c) * 0.7)


def frame(at, along, out, u, z, w, h, c=DARKWOOD, of=None):
    s = Along(at, along, out, 0)
    s(u - w / 2, u + w / 2, 0, 0.03, z - h / 2, z + h / 2, c)
    a = pick(((0.35, 0.33, 0.26), (0.14, 0.20, 0.22), (0.30, 0.20, 0.10), (0.42, 0.40, 0.34))) if of is None else of
    s(u - w / 2 + 0.05, u + w / 2 - 0.05, 0.03, 0.034, z - h / 2 + 0.05, z + h / 2 - 0.05, a, 0.3)
    s(u - w * 0.28, u + w * 0.28, 0.034, 0.036, z - h * 0.22, z + h * 0.1, a * 0.45, 0.4)


def words(t, x, y, z, size, c, rough=0.5):
    import glob

    u = bpy.data.curves.new("t", "FONT")
    u.body, u.size, u.extrude, u.align_x, u.align_y, u.resolution_u = t, size, 0.008, "CENTER", "CENTER", 3
    fs = sorted(q for q in glob.glob("/root/dam/fonts/**/*.ttf", recursive=True) if "barlowcondensed" in q.lower())
    if fs:
        u.font = bpy.data.fonts.load(fs[0])
    o = bpy.data.objects.new("t", u)
    bpy.context.scene.collection.objects.link(o)
    bpy.context.view_layer.update()
    m = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    m.calc_loop_triangles()
    v = np.array([q.co[:] for q in m.vertices])
    f = np.array([q.vertices[:] for q in m.loop_triangles])
    bpy.data.objects.remove(o)
    if len(v):
        add(np.stack([v[:, 0] + x, y - v[:, 2], v[:, 1] + z], 1), f, c, rough)


def posy(x, y, z, r=0.17, c=None, n=26, tall=0.3):
    """A bunch of flowers: stalks and leaves with the heads on top."""
    c = pick(BLOOM, 0.1) if c is None else c
    for _ in range(n):
        a, k = rng.uniform(0, 6.28), rng.uniform(0, 1) ** 0.6
        u, v = x + math.cos(a) * k * r, y + math.sin(a) * k * r
        t = z + tall * rng.uniform(0.75, 1.1) * (1.15 - 0.35 * k)
        q = rng.uniform(0.028, 0.045)
        ball(u, v, t, q, q, q * 0.7, np.clip(c * rng.uniform(0.6, 1.25), 0, 0.85), 0.7, n=7)
    for _ in range(n * 2):
        a, k = rng.uniform(0, 6.28), rng.uniform(0.2, 1.15)
        p = np.array([x + math.cos(a) * k * r, y + math.sin(a) * k * r, z + tall * rng.uniform(0.15, 0.95)])
        d, e = rng.normal(0, 1, 3) * 0.05, rng.normal(0, 1, 3) * 0.022
        add([p - d, p + e, p + d * 1.3, p - e], [[0, 1, 2], [0, 2, 3]], np.array((0.05, 0.13, 0.03)) * rng.uniform(0.6, 1.8), 0.5)


def pot(x, y, z=0.0, r=0.16, h=0.3, c=(0.35, 0.13, 0.06)):
    lathe(x, y, z, [(0, 0), (r * 0.72, 0), (r, h * 0.85), (r * 1.08, h * 0.86), (r * 1.08, h), (r * 0.9, h), (r * 0.88, h * 0.9), (0, h * 0.9)], c, 0.7)


def plant(x, y, z=0.0, tall=1.1, n=70):
    pot(x, y, z)
    for _ in range(n):
        a, k = rng.uniform(0, 6.28), rng.uniform(0.1, 1)
        r = 0.42 * tall * k
        s = np.array([x, y, z + 0.28 + tall * 0.35 * rng.random()])
        e = np.array([x + math.cos(a) * r, y + math.sin(a) * r, z + 0.28 + tall * (1.05 - 0.55 * k * k) * rng.uniform(0.7, 1.05)])
        w = np.array([-math.sin(a), math.cos(a), 0]) * rng.uniform(0.025, 0.05)
        m = (s + e) / 2 + [0, 0, 0.12 * tall]
        add([s, m - w, m + w, e], [[0, 1, 2], [1, 3, 2]], np.array((0.035, 0.10, 0.03)) * rng.uniform(0.6, 1.9), 0.4)


def dummy(x, y, z, coat, skirt=False, under=(0.55, 0.53, 0.48)):
    """A shop dummy in a coat or a dress."""
    lathe(x, y, z, [(0.17, 0), (0.17, 0.015), (0.015, 0.03), (0.015, 0.78)], BLACK, 0.4)
    if skirt:
        lathe(x, y, z, [(0.27, 0.42), (0.24, 0.62), (0.16, 0.92), (0.125, 1.03), (0.165, 1.24), (0.15, 1.36), (0.06, 1.43), (0.05, 1.5), (0, 1.5)], coat, 0.8, n=20)
    else:
        lathe(x, y, z, [(0.20, 0.55), (0.185, 0.80), (0.17, 1.0), (0.195, 1.24), (0.19, 1.36), (0.07, 1.45), (0.05, 1.53), (0, 1.53)], coat, 0.85, n=20)
        box(x - 0.035, x + 0.035, y - 0.205, y - 0.16, z + 1.08, z + 1.42, under, 0.8)
    for s in (-1, 1):
        for k in range(6):
            ball(x + s * (0.20 + 0.012 * k), y, z + 1.32 - 0.095 * k, 0.056, 0.062, 0.075, coat, 0.85)


def rail(x0, x1, y, of=CLOTH):
    """Coats and dresses on a rail."""
    for x in (x0, x1):
        box(x - 0.015, x + 0.015, y - 0.015, y + 0.015, 0, 1.55, STEEL, 0.25)
        box(x - 0.02, x + 0.02, y - 0.25, y + 0.25, 0, 0.03, STEEL, 0.25)
    box(x0, x1, y - 0.013, y + 0.013, 1.53, 1.56, STEEL, 0.25)
    x = x0 + 0.06
    while x < x1 - 0.05:
        c, t, h = pick(of), rng.uniform(0.03, 0.06), rng.uniform(0.75, 1.1)
        v = np.array([[-t / 2, -0.04, 0], [t / 2, -0.04, 0], [t / 2, 0.04, 0], [-t / 2, 0.04, 0], [-t / 2, -0.22, -0.11], [t / 2, -0.22, -0.11], [t / 2, 0.22, -0.11], [-t / 2, 0.22, -0.11], [-t / 2, -0.24, -h], [t / 2, -0.24, -h], [t / 2, 0.24, -h], [-t / 2, 0.24, -h]])
        f = [[a + b * 4, (a + 1) % 4 + b * 4, (a + 1) % 4 + 4 + b * 4] for b in (0, 1) for a in range(4)] + [[a + b * 4, (a + 1) % 4 + 4 + b * 4, a + 4 + b * 4] for b in (0, 1) for a in range(4)]
        add(v + [x, y + rng.normal(0, 0.012), 1.5], f, c, 0.85)
        x += t * 1.15 + rng.uniform(0, 0.02)


def gondola(x, y0, y1, fill, h=1.35, c=PAINTED):
    """Shelves down the middle of a shop, with both sides full."""
    for s in (-1, 1):
        case((x, y0), (0, 1), (s, 0), y1 - y0, 3, fill, 0.32, h, c, 0.16)
    # and what's on the end of it, which is what the window sees
    case((x - 0.45, y0), (1, 0), (0, -1), 0.9, 3, fill, 0.3, h, c, 0.16)


def stage(top=0.42, c=WOOD, d=0.95):
    """The step in the window that things are set out on."""
    box(-W, W, 0.05, d, 0, top, c, 0.4)


# ---- the rooms
def diner():
    counter(-3.6, 5.4, 4.3, (0.42, 0.04, 0.03), (0.55, 0.54, 0.50), till=True)
    box(-3.6, 5.4, 4.23, 4.29, 0.88, 1.05, STEEL, 0.15)
    for x in np.arange(-3.2, 5.0, 0.72):
        stool(x + rng.normal(0, 0.02), 3.85)
    rear(-3.4, 5.3, 3, [bottles, tins, packets], 0.34, 2.6, PAINTED, 1.0)
    for x in (-2.2, 0.4, 3.0):
        box(x - 0.9, x + 0.9, D - 0.06, D - 0.03, 2.85, 3.5, (0.02, 0.05, 0.045), 0.6)
        words(("PIE  .35", "HASH  .95", "COFFEE .10")[int((x + 2.2) / 2.6 + 0.1)], x, D - 0.07, 3.17, 0.36, (0.62, 0.60, 0.54))
    for x in np.arange(-4.4, 5.0, 2.2):
        for s in (-1, 1):
            box(x + s * 0.62 - 0.09, x + s * 0.62 + 0.09, 0.35, 1.7, 0.0, 1.12, (0.36, 0.025, 0.02), 0.3)
            box(x + s * 0.36 - 0.17, x + s * 0.36 + 0.17, 0.35, 1.7, 0.0, 0.46, (0.36, 0.025, 0.02), 0.3)
        box(x - 0.33, x + 0.33, 0.35, 1.7, 0.72, 0.76, (0.55, 0.54, 0.50), 0.2)
        box(x - 0.04, x + 0.04, 0.9, 1.1, 0, 0.72, STEEL, 0.2)
        can(x, 0.55, 0.76, 0.03, 0.15, (0.45, 0.03, 0.02))
        can(x + 0.1, 0.57, 0.76, 0.025, 0.10, (0.6, 0.6, 0.6), 0.1)
        box(x - 0.1, x + 0.02, 0.62, 0.72, 0.76, 0.88, STEEL, 0.15)
        lamp(x, 1.0, 1.75, power=22, c=(0.40, 0.03, 0.02))
    for x in (-2.5, 0, 2.5, 4.6):
        globe(x, 4.6)


def hardware():
    left(1.1, 6.6, 5, [tubs, packets, tins, tubs], top=2.9)
    right(1.1, 6.6, 5, [tins, packets, tubs], top=2.9)
    s = Along((-5.0, D - 0.02), (1, 0), (0, -1), 0)
    s(0, 10, 0, 0.02, 0.9, 3.2, (0.30, 0.22, 0.13))
    for z in (1.15, 2.2):
        tools(Along((-5.0, D - 0.04), (1, 0), (0, -1), z), 0.1, 9.9, 0.1, 0.95)
    counter(-2.6, 2.8, 5.2)
    gondola(-2.4, 2.1, 4.3, [tubs, tins, packets])
    gondola(2.4, 2.1, 4.3, [packets, tins])
    stage()
    for x in (-4.7, -4.35, -1.2, 0.1, 3.9):
        z = 0.42
        for k in range(int(rng.integers(2, 4))):
            can(x, 0.55, z, 0.10 - 0.004 * k, 0.21, pick(((0.55, 0.53, 0.48), (0.40, 0.06, 0.03))))
            z += 0.215
    for x in (-3.4, 1.4):
        # a stepladder, and a barrow
        for s_ in (-1, 1):
            box(x + s_ * 0.2 - 0.02, x + s_ * 0.2 + 0.02, 0.45, 0.5, 0.42, 1.9, (0.42, 0.25, 0.10))
        for k in range(5):
            box(x - 0.2, x + 0.2, 0.40, 0.52, 0.65 + 0.27 * k, 0.68 + 0.27 * k, (0.42, 0.25, 0.10))
    for x in np.arange(-0.9, 0.6, 0.16):
        box(x - 0.014, x + 0.014, 0.6, 0.63, 0.5, 1.75, (0.38, 0.22, 0.09), lean=0.05)
        box(x - 0.09, x + 0.09, 0.585, 0.6, 0.45, 0.72, STEEL, 0.3, lean=0.05)
    for x in (2.6, 3.1):
        lathe(x, 0.5, 0.42, [(0, 0), (0.17, 0), (0.21, 0.28), (0.2, 0.28), (0.16, 0.03), (0, 0.03)], (0.45, 0.45, 0.44), 0.25, n=18)
    for x in (-4, -1.4, 1.4, 4):
        lamp(x, 3.2, 0.9, 0.24)
        lamp(x, 5.6, 0.9, 0.24)


def grocer():
    """The drugstore and the five and dime."""
    left(1.1, 6.8, 5, [packets, bottles, tins], top=2.8, c=PAINTED)
    right(1.1, 6.8, 5, [packets, bottles, tins], top=2.8, c=PAINTED)
    rear(-5.3, 5.3, 5, [bottles, packets, bottles], top=2.9, c=PAINTED, base=0.9)
    counter(-4.2, 4.2, 5.3, PAINTED, (0.30, 0.30, 0.28))
    for x in (-3.0, 0.0, 3.0):
        gondola(x, 2.0, 4.2, [packets, tins, bottles])
    stage(c=PAINTED)
    for x in np.arange(-4.7, 5.0, 1.55):
        n, c = int(rng.integers(3, 5)), pick(GROCER)
        for k in range(n):
            for j in range(n - k):
                box(x + (j - (n - k) / 2) * 0.24, x + (j - (n - k) / 2) * 0.24 + 0.225, 0.35, 0.55, 0.42 + 0.25 * k, 0.66 + 0.25 * k, c * rng.uniform(0.9, 1.1))
                box(x + (j - (n - k) / 2) * 0.24 + 0.05, x + (j - (n - k) / 2) * 0.24 + 0.175, 0.342, 0.35, 0.48 + 0.25 * k, 0.60 + 0.25 * k, (0.62, 0.60, 0.52))
    words("PRESCRIPTIONS", 0, D - 0.42, 3.25, 0.42, (0.04, 0.12, 0.08))
    for y in (1.8, 3.6, 5.2):
        for x in (-3.4, 0, 3.4):
            strip(x - 1.1, x + 1.1, y)


def barber():
    s = Along((W - 0.02, 1.0), (0, 1), (-1, 0), 0)
    for k, y in enumerate((1.6, 3.2, 4.8)):
        for side in (-1, 1):
            a = Along((side * (W - 0.02), 0.0), (0, 1), (-side, 0), 0)
            a(y - 0.65, y + 0.65, 0, 0.03, 1.15, 2.6, DARKWOOD)
            a(y - 0.58, y + 0.58, 0.03, 0.035, 1.22, 2.53, (0.55, 0.58, 0.58), 0.03)
            a(y - 0.75, y + 0.75, 0, 0.4, 0.86, 0.92, (0.55, 0.54, 0.50), 0.15)
            a(y - 0.75, y + 0.75, 0, 0.36, 0.1, 0.86, DARKWOOD)
            bottles(Along((side * (W - 0.02), 0.0), (0, 1), (-side, 0), 0.92), y - 0.6, y + 0.6, 0.3, 0.4, ((0.03, 0.20, 0.30), (0.10, 0.30, 0.10), (0.5, 0.4, 0.1)))
            x = side * (W - 1.45)
            c = (0.30, 0.02, 0.02)
            lathe(x, y, 0, [(0.33, 0), (0.33, 0.05), (0.12, 0.09), (0.09, 0.45), (0, 0.45)], STEEL, 0.15, n=20)
            box(x - 0.29, x + 0.29, y - 0.29, y + 0.29, 0.45, 0.62, c, 0.25)
            box(x - side * 0.36 - 0.08, x - side * 0.36 + 0.08, y - 0.28, y + 0.28, 0.6, 1.35, c, 0.25)
            for t in (-1, 1):
                box(x - 0.28, x + 0.26, y + t * 0.31 - 0.04, y + t * 0.31 + 0.04, 0.8, 0.86, STEEL, 0.15)
            box(x + side * 0.42 - 0.12, x + side * 0.42 + 0.12, y - 0.2, y + 0.2, 0.12, 0.2, STEEL, 0.15)
    for x in np.arange(-3.2, 3.3, 0.72):
        chair(x, 6.4, 0, DARKWOOD, (0.30, 0.02, 0.02))
    for x in (-2.6, 0, 2.6):
        frame((0, D - 0.02), (1, 0), (0, -1), x, 2.3, 1.1, 0.8)
    lathe(-4.6, 0.5, 0, [(0.12, 0), (0.12, 1.1), (0.07, 1.12), (0.07, 1.9), (0.12, 1.92), (0.12, 2.0), (0, 2.1)], (0.55, 0.05, 0.04), 0.2)
    plant(4.5, 0.6, 0.42)
    plant(-2.2, 0.55, 0.42, 0.8)
    stage(c=DARKWOOD)
    words("HAIRCUTS  $1.25", 0.4, 0.9, 1.0, 0.24, (0.55, 0.05, 0.03))
    for x in (-3.2, 0, 3.2):
        for y in (2.2, 4.8):
            globe(x, y, 0.8, 0.17)


def bookshop():
    left(0.9, 6.9, 7, [books], top=3.2, c=DARKWOOD, base=0.2)
    right(0.9, 6.9, 7, [books], top=3.2, c=DARKWOOD, base=0.2)
    rear(-5.2, 5.2, 7, [books], top=3.2, c=DARKWOOD, base=0.2)
    for x in (-2.9, 0.2, 3.1):
        table(x, 2.7, 1.7, 1.0, WOOD)
        for u in np.arange(-0.7, 0.71, 0.28):
            for v in (-0.3, 0.05, 0.36):
                z = 0.74
                for _ in range(int(rng.integers(1, 9))):
                    t = rng.uniform(0.02, 0.04)
                    box(x + u - 0.075, x + u + 0.075, 2.7 + v - 0.11, 2.7 + v + 0.11, z, z + t * 0.93, pick(BOOKS), turn=rng.normal(0, 0.12))
                    z += t
    counter(2.0, 4.6, 5.2, DARKWOOD)
    stage(0.42, DARKWOOD)
    for x in np.arange(-5.0, 5.1, 0.38):
        c = pick(BOOKS, 0.4)
        w = rng.uniform(0.10, 0.13)
        for row in range(2):
            y, z = 0.32 + 0.33 * row, 0.42 + 0.2 * row
            v = np.array([[-w, 0, 0], [w, 0, 0], [w, 0.10, 0.31], [-w, 0.10, 0.31]]) + [x + 0.19 * row, y, z]
            c = pick(BOOKS, 0.4)
            add(v, [[0, 1, 2], [0, 2, 3]], c, 0.35)
            add(v * [0.0, 1, 1] + [x + 0.19 * row, -0.004, 0] + (np.array([[-1, 0, 0], [1, 0, 0], [1, 0, 0], [-1, 0, 0]]) * w * 0.7) + [0, 0.05, 0.16] * np.array([[1], [1], [-0.6], [-0.6]]), [[0, 1, 2], [0, 2, 3]], np.clip(c * 0.4 + 0.35, 0, 0.8), 0.5)
    box(-W, W, 0.5, 0.95, 0.42, 0.62, DARKWOOD)
    for x in (-3.4, 0, 3.4):
        lamp(x, 2.7, 1.5, 0.26, c=(0.04, 0.12, 0.07))
        globe(x, 5.0)


def wireless():
    """Radio and TV, cameras, and music."""
    left(1.0, 6.7, 4, [radios], 0.5, 2.6, WOOD, 0.4)
    right(1.0, 6.7, 4, [radios], 0.5, 2.6, WOOD, 0.4)
    rear(-5.2, 5.2, 4, [radios], 0.5, 2.6, WOOD, 0.6)
    counter(-1.8, 1.8, 4.9)
    for x, y in ((-3.0, 2.8), (0.0, 2.6), (3.0, 2.8)):
        # a console set on legs, its screen lit
        box(x - 0.45, x + 0.45, y, y + 0.45, 0.25, 1.15, (0.17, 0.075, 0.03), 0.2)
        box(x - 0.36, x + 0.36, y - 0.02, y, 0.55, 1.05, (0.03, 0.03, 0.03), 0.2)
        box(x - 0.31, x + 0.31, y - 0.03, y - 0.02, 0.59, 1.01, (0.45, 0.62, 0.80), 0.1, 1.6)
        for a in (-0.4, 0.4):
            box(x + a - 0.02, x + a + 0.02, y + 0.05, y + 0.09, 0, 0.25, BLACK)
    stage()
    for x in np.arange(-4.6, 5.0, 1.32):
        w = rng.uniform(0.5, 0.75)
        h = w * 0.72
        c = pick(((0.17, 0.075, 0.03), (0.05, 0.05, 0.05), (0.40, 0.34, 0.25)))
        box(x - w / 2, x + w / 2, 0.35, 0.8, 0.44, 0.44 + h, c, 0.25)
        box(x - w * 0.42, x + w * 0.22, 0.335, 0.35, 0.44 + h * 0.14, 0.44 + h * 0.88, (0.02, 0.02, 0.02), 0.2)
        box(x - w * 0.39, x + w * 0.19, 0.33, 0.335, 0.44 + h * 0.18, 0.44 + h * 0.84, (0.40, 0.55, 0.72) if rng.random() < 0.55 else (0.03, 0.035, 0.035), 0.08, 1.5 if rng.random() < 0.6 else 0.0)
        for k in (0.35, 0.65):
            ball(x + w * 0.36, 0.345, 0.44 + h * k, 0.03, 0.02, 0.03, BRASS, 0.3)
    for x in (-3.4, 0, 3.4):
        for y in (2.2, 4.6):
            strip(x - 1.0, x + 1.0, y)


def shoeshop():
    left(1.0, 6.8, 6, [shoes, shoes, packets], 0.34, 2.7, PAINTED, 0.2)
    right(1.0, 6.8, 6, [shoes, shoes, packets], 0.34, 2.7, PAINTED, 0.2)
    white = lambda p, a, b, d, h: packets(p, a, b, d, h, [(0.55, 0.52, 0.46), (0.42, 0.30, 0.16), (0.50, 0.12, 0.05)])
    rear(-5.2, 5.2, 8, [white], 0.34, 3.2, PAINTED, 0.2)
    for x in (-2.2, 2.2):
        box(x - 1.3, x + 1.3, 3.4, 3.95, 0.2, 0.46, (0.12, 0.16, 0.10), 0.6)
        box(x - 1.3, x + 1.3, 3.62, 3.73, 0.46, 0.9, (0.12, 0.16, 0.10), 0.6)
    counter(-1.2, 1.2, 5.4, PAINTED, WOOD)
    stage(c=PAINTED)
    for row, (y, z) in enumerate(((0.28, 0.42), (0.55, 0.62), (0.82, 0.82))):
        if row:
            box(-W, W, y - 0.14, y + 0.14, 0.42, z, PAINTED)
        shoes(Along((-5.2, y + 0.16), (1, 0), (0, -1), z), 0.05 * row, 10.3, 0.3, 0.3)
    for x in (-3.4, 0, 3.4):
        for y in (2.2, 4.8):
            globe(x, y, 0.8, 0.18)


def bakery():
    rear(-5.2, 5.2, 4, [loaves], 0.45, 2.5, WOOD, 0.9)
    left(3.0, 6.8, 5, [loaves, packets], top=2.5)
    counter(-4.4, 4.4, 4.3, (0.55, 0.54, 0.50), (0.55, 0.54, 0.50))
    for x in (-3.0, -0.6, 1.8):
        box(x - 0.95, x + 0.95, 4.28, 4.34, 1.05, 1.5, (0.30, 0.33, 0.33), 0.05)
        loaves(Along((x - 0.95, 4.9), (1, 0), (0, -1), 1.06), 0.05, 1.85, 0.5, 0.3)
    stage(c=(0.55, 0.54, 0.50))
    for x in np.arange(-4.9, 5.1, 0.62):
        h = 0.42 + rng.choice([0.03, 0.12, 0.2])
        lathe(x, 0.5, 0.42, [(0.09, 0), (0.02, 0.02), (0.02, h - 0.44), (0.2, h - 0.42), (0.2, h - 0.405), (0, h - 0.405)], (0.6, 0.6, 0.58), 0.15, n=18)
        kind = rng.integers(3)
        if kind == 0:
            c = pick(((0.62, 0.58, 0.50), (0.09, 0.035, 0.015), (0.60, 0.30, 0.32)), 0.1)
            can(x, 0.5, h + 0.015, 0.155, 0.13, c, 0.5, 24)
            for k in range(9):
                ball(x + 0.125 * math.cos(k * 0.7), 0.5 + 0.125 * math.sin(k * 0.7), h + 0.155, 0.022, 0.022, 0.022, (0.5, 0.02, 0.02), 0.2)
        elif kind == 1:
            for k in range(7):
                a = k * 0.9
                ball(x + 0.11 * math.cos(a), 0.5 + 0.11 * math.sin(a), h + 0.05, 0.06, 0.06, 0.045, pick(((0.42, 0.22, 0.08), (0.50, 0.31, 0.13))), 0.4)
        else:
            lathe(x, 0.5, h + 0.015, [(0.12, 0), (0.17, 0.05), (0.15, 0.065), (0, 0.085)], (0.45, 0.24, 0.09), 0.5, n=20)
    for x in (-3.6, -1.2, 1.2, 3.6):
        lamp(x, 4.6, 1.3, 0.2, c=(0.55, 0.54, 0.50))
        globe(x, 2.2, 0.8)
    for x in (-3.6, 3.6):
        table(x, 2.3, 0.7, 0.7, cloth=(0.55, 0.50, 0.42))
        chair(x - 0.6, 2.3, math.pi / 2)
        chair(x + 0.6, 2.3, -math.pi / 2)


def bank():
    box(-W, W, 5.0, 5.35, 0, 1.15, (0.30, 0.27, 0.22), 0.25)
    box(-W, W, 4.93, 5.42, 1.15, 1.21, (0.10, 0.09, 0.08), 0.12)
    for x in np.arange(-5.4, 5.5, 0.12):
        box(x - 0.008, x + 0.008, 5.15, 5.17, 1.21, 2.25, BRASS, 0.2)
    for x in np.arange(-5.5, 5.6, 1.83):
        box(x - 0.09, x + 0.09, 5.08, 5.26, 1.21, 2.55, DARKWOOD, 0.3)
    box(-W, W, 5.06, 5.28, 2.25, 2.5, DARKWOOD, 0.3)
    for x in np.arange(-4.6, 5.0, 1.83):
        words("TELLER", x, 5.04, 2.375, 0.17, BRASS, 0.3)
    # the vault's door, round
    a = np.linspace(0, 2 * np.pi, 48, endpoint=False)
    for r, y, c in ((1.15, 6.86, (0.20, 0.20, 0.20)), (0.95, 6.72, (0.38, 0.38, 0.37)), (0.35, 6.62, BRASS)):
        ring = np.stack([r * np.cos(a), np.full(48, y), 1.75 + r * np.sin(a)], 1)
        add(np.concatenate([ring, ring + [0, 0.2, 0], [[0, y, 1.75]]]), [[i, (i + 1) % 48, 96] for i in range(48)] + [[i, i + 48, (i + 1) % 48] for i in range(48)] + [[(i + 1) % 48, i + 48, (i + 1) % 48 + 48] for i in range(48)], c, 0.2)
    for x in (-3.4, 3.4):
        table(x, 2.6, 1.6, 0.8, DARKWOOD)
        chair(x, 3.3, 0, DARKWOOD, (0.06, 0.12, 0.08))
        lathe(x + 0.4, 2.6, 0.74, [(0.09, 0), (0.09, 0.02), (0.015, 0.03), (0.015, 0.28), (0.14, 0.29), (0.10, 0.38), (0, 0.38)], (0.03, 0.16, 0.08), 0.3, 0.0)
        box(x - 0.5, x - 0.15, 2.45, 2.75, 0.74, 0.76, (0.62, 0.60, 0.54))
    for x in (-4.9, -1.6, 1.6, 4.9):
        plant(x, 0.7, 0, 1.3)
    for x in np.arange(-0.9, 1.0, 0.9):
        lathe(x, 3.6, 0, [(0.14, 0), (0.03, 0.03), (0.03, 0.95), (0.05, 1.0), (0, 1.02)], BRASS, 0.2)
    for x in (-3.4, 0, 3.4):
        for y in (2.0, 4.2):
            globe(x, y, 1.0, 0.24, 4.0)


def outfitter():
    left(1.0, 6.8, 5, [folded], 0.42, 2.6, WOOD, 0.3)
    right(1.0, 6.8, 5, [folded], 0.42, 2.6, WOOD, 0.3)
    rear(-5.2, 5.2, 5, [folded, shoes], 0.42, 2.6, WOOD, 0.3)
    for x0, y in ((-3.9, 2.4), (-0.9, 2.7), (2.0, 2.4), (-3.9, 4.0), (2.0, 4.0)):
        rail(x0, x0 + 1.9, y)
    counter(-1.2, 1.4, 5.3)
    stage()
    for k, x in enumerate((-4.7, -3.6, -1.7, -0.6, 1.2, 2.3, 4.0, 4.9)):
        dummy(x, 0.5, 0.42, pick(CLOTH, 0.4), k % 3 == 1)
    for x in (-2.7, 0.3, 3.2):
        folded(Along((x - 0.35, 0.8), (1, 0), (0, -1), 0.42), 0, 0.75, 0.4, 0.4)
    for x in (-3.6, -1.2, 1.2, 3.6):
        lamp(x, 3.2, 1.0, 0.22, c=(0.05, 0.05, 0.05))
        globe(x, 5.4)


def florist():
    for x in np.arange(-5.0, 5.2, 0.52):
        for row, (y, z) in enumerate(((0.35, 0.0), (0.80, 0.42), (1.25, 0.80))):
            if row and abs(x) < 6:
                box(x - 0.26, x + 0.26, y - 0.2, y + 0.24, z - 0.05, z, WOOD)
            if rng.random() < 0.93:
                pot(x, y, z, 0.13, 0.27, pick(((0.40, 0.40, 0.40), (0.35, 0.13, 0.06), (0.10, 0.20, 0.16))))
                posy(x, y, z + 0.24, 0.19, tall=rng.uniform(0.26, 0.42))
    left(2.0, 6.8, 4, [tubs, bottles], top=2.4, c=(0.10, 0.17, 0.12))
    right(2.0, 6.8, 4, [tubs, tubs, bottles], top=2.4, c=(0.10, 0.17, 0.12))
    for side in (-1, 1):
        for y in np.arange(2.2, 6.7, 0.5):
            posy(side * (W - 0.24), y, 2.5, 0.2, tall=0.35)
    counter(-2.2, 2.2, 4.8, (0.10, 0.17, 0.12), WOOD)
    for x in (-1.6, -0.6, 0.4):
        posy(x, 5.0, 1.1, 0.16)
    for x in np.arange(-4.8, 5.0, 0.8):
        plant(x, 6.5, 0.6, rng.uniform(0.9, 1.5))
    box(-5.2, 5.2, 6.2, 6.9, 0, 0.6, (0.10, 0.17, 0.12))
    for x in (-3.8, -1.2, 1.4, 4.0):
        plant(x, 3.4, 0, rng.uniform(1.2, 1.7), 110)
        z = 2.7
        box(x - 0.004, x + 0.004, 2.196, 2.204, z, H, BLACK)
        posy(x, 2.2, z - 0.2, 0.26, n=40, tall=0.3)
    for x in (-3.2, 0, 3.2):
        lamp(x, 4.6, 1.2)
        lamp(x, 1.8, 0.9)


def lobby():
    counter(-2.0, 3.0, 5.0, DARKWOOD, (0.30, 0.27, 0.22), h=1.12)
    s = Along((-1.9, D - 0.02), (1, 0), (0, -1), 0)
    s(0, 4.8, 0, 0.3, 1.3, 2.7, DARKWOOD)
    for i in range(12):
        for j in range(5):
            s(0.1 + i * 0.39, 0.1 + i * 0.39 + 0.33, 0.29, 0.31, 1.36 + j * 0.27, 1.36 + j * 0.27 + 0.22, (0.02, 0.012, 0.008))
            if rng.random() < 0.5:
                s(0.2 + i * 0.39, 0.26 + i * 0.39, 0.31, 0.325, 1.40 + j * 0.27, 1.50 + j * 0.27, BRASS, 0.25)
    # stairs up at the side
    for k in range(12):
        box(-5.3, -3.9, 3.2 + 0.28 * k, 7, 0.17 * k, 0.17 * (k + 1), DARKWOOD, 0.35)
        box(-5.0, -4.2, 3.19 + 0.28 * k, 7, 0.17 * k + 0.01, 0.17 * (k + 1) + 0.012, (0.25, 0.03, 0.03), 0.9)
        box(-3.93, -3.89, 3.3 + 0.28 * k, 3.34 + 0.28 * k, 0.17 * (k + 1), 0.17 * (k + 1) + 0.95, DARKWOOD)
    for x, t in ((-1.9, 0.5), (0.5, -0.4), (2.6, 0.3), (4.4, -0.7)):
        c = (0.24, 0.05, 0.035)
        box(x - 0.42, x + 0.42, 1.5, 2.3, 0.1, 0.45, c, 0.4, turn=t)
        k, q = math.cos(t), math.sin(t)
        box(x - 0.42 - 0.34 * -q * -1, x + 0.42 - 0.34 * -q * -1, 1.9 + 0.34 * k - 0.1, 1.9 + 0.34 * k + 0.1, 0.45, 0.98, c, 0.4, turn=t)
        for a in (-1, 1):
            u, w = x + a * 0.40 * k, 1.9 + a * 0.40 * q
            box(u - 0.09, u + 0.09, w - 0.38, w + 0.38, 0.1, 0.65, c, 0.4, turn=t)
    for x in (-0.7, 3.5):
        lathe(x, 2.2, 0, [(0.16, 0), (0.03, 0.03), (0.03, 0.5), (0.3, 0.52), (0.3, 0.55), (0, 0.55)], DARKWOOD, 0.3)
        lathe(x, 2.2, 0.55, [(0.08, 0), (0.1, 0.12), (0.04, 0.25), (0.02, 0.4)], (0.06, 0.16, 0.14), 0.2)
        lathe(x, 2.2, 0.90, [(0.21, 0), (0.13, 0.26)], (0.80, 0.62, 0.38), 0.7, 3.0, n=20)
    for x in (-4.8, 1.6, 5.0):
        plant(x, 0.7, 0, 1.4)
    for x in (3.9, 4.9):
        frame((0, D - 0.02), (1, 0), (0, -1), x, 2.1, 0.85, 1.1)
    for x in (-2.8, 0.4, 3.6):
        for y in (2.0, 4.4):
            globe(x, y, 1.0, 0.2)


# above the shops: only what shows from the street, which is mostly high up
def flat():
    for x in (-3.6, 3.4):
        frame((0, D - 0.02), (1, 0), (0, -1), x, 2.2, 1.2, 0.9)
    box(-5.4, -4.6, 2.0, 3.4, 0, 2.3, WOOD, 0.4)
    box(-1.6, 0.8, 5.6, 6.6, 0, 0.45, (0.10, 0.16, 0.14), 0.8)
    box(-1.6, 0.8, 6.4, 6.7, 0.4, 0.95, (0.10, 0.16, 0.14), 0.8)
    rear(1.4, 2.8, 5, [books], top=2.2)
    right(2.0, 4.5, 4, [books, packets], top=2.0)
    plant(-2.4, 0.5, 0.75, 0.9)
    plant(4.4, 0.5, 0.75, 0.7)
    table(-2.4, 0.5, 0.6, 0.4)
    table(4.4, 0.5, 0.6, 0.4)
    table(0.6, 2.6, 1.3, 0.9)
    globe(0.6, 2.6, 1.0, 0.2)
    globe(-3.4, 3.4, 0.6, 0.16)
    globe(4.0, 3.4, 0.6, 0.16)


def office():
    for x in (-4.2, -1.4, 1.4, 4.2):
        table(x, 1.9, 1.5, 0.75, (0.25, 0.17, 0.09))
        chair(x, 2.6)
        box(x - 0.5, x - 0.1, 1.7, 2.0, 0.74, 0.98, (0.05, 0.05, 0.05), 0.4)
        box(x + 0.2, x + 0.5, 1.7, 2.0, 0.74, 0.74 + rng.uniform(0.05, 0.3), (0.58, 0.55, 0.48))
        strip(x - 0.9, x + 0.9, 2.0)
        strip(x - 0.9, x + 0.9, 4.8)
    for x in np.arange(-5.3, 5.0, 0.5):
        box(x, x + 0.47, 6.4, 6.95, 0, 1.4 if rng.random() < 0.7 else 1.9, (0.14, 0.17, 0.15), 0.4)
    frame((0, D - 0.02), (1, 0), (0, -1), 0, 2.5, 2.2, 1.1, DARKWOOD, np.array((0.35, 0.42, 0.36)))
    left(1.0, 6.0, 5, [books, packets], top=2.5, c=PAINTED)


def store():
    """A stockroom."""
    for x in np.arange(-5.2, 5.0, 0.75):
        for y in (1.2, 3.6, 6.2):
            z = 0.0
            for _ in range(int(rng.integers(1, 6))):
                w, h = rng.uniform(0.5, 0.72), rng.uniform(0.3, 0.55)
                box(x + 0.35 - w / 2, x + 0.35 + w / 2, y - 0.3, y + 0.3, z, z + h * 0.98, pick(((0.34, 0.22, 0.11), (0.40, 0.27, 0.14), (0.28, 0.17, 0.08)), 0.15), 0.85, turn=rng.normal(0, 0.06))
                z += h
    lamp(-2.5, 2.4, 0.8, power=30)
    lamp(2.8, 2.4, 0.8, power=30)


def bedroom():
    for x in (-3.2, 2.2):
        box(x - 0.8, x + 0.8, 4.4, 6.5, 0.2, 0.62, pick(CLOTH), 0.85)
        box(x - 0.85, x + 0.85, 6.5, 6.6, 0, 1.25, DARKWOOD, 0.3)
        for a in (-0.4, 0.4):
            ball(x + a, 6.1, 0.7, 0.33, 0.2, 0.1, (0.62, 0.60, 0.56), 0.9)
        table(x + 1.2, 6.3, 0.5, 0.5, DARKWOOD, 0.6)
        lathe(x + 1.2, 6.3, 0.95, [(0.19, 0), (0.12, 0.24)], (0.80, 0.62, 0.38), 0.7, 5.0, n=20)
    box(-0.9, 0.4, 6.2, 6.9, 0, 2.3, WOOD, 0.35)
    box(5.0, 5.45, 2.2, 3.6, 0, 1.1, WOOD, 0.35)
    for x in (-3.2, 2.2, 4.4):
        frame((0, D - 0.02), (1, 0), (0, -1), x, 2.1, 0.8, 0.6)
    globe(-3.0, 3.0, 0.55, 0.17)
    globe(2.6, 3.0, 0.55, 0.17)


# each room, its walls (low and high), floor, and how strong its lamps are
ROOMS = [
    (diner, (0.50, 0.49, 0.44), (0.17, 0.33, 0.30), "check", (0.04, 0.55)),
    (hardware, (0.33, 0.28, 0.20), (0.42, 0.38, 0.30), "boards", None),
    (grocer, (0.50, 0.50, 0.44), (0.50, 0.50, 0.44), "check", (0.30, 0.52)),
    (barber, (0.14, 0.22, 0.20), (0.55, 0.52, 0.45), "check", (0.03, 0.50)),
    (bookshop, (0.20, 0.14, 0.09), (0.30, 0.10, 0.07), "boards", None),
    (wireless, (0.36, 0.30, 0.22), (0.46, 0.40, 0.29), "boards", None),
    (shoeshop, (0.46, 0.42, 0.34), (0.30, 0.38, 0.36), "carpet", (0.16, 0.05, 0.04)),
    (bakery, (0.56, 0.55, 0.50), (0.58, 0.44, 0.36), "check", (0.24, 0.55)),
    (bank, (0.24, 0.15, 0.08), (0.44, 0.42, 0.34), "check", (0.12, 0.45)),
    (outfitter, (0.30, 0.20, 0.11), (0.44, 0.40, 0.31), "boards", None),
    (florist, (0.42, 0.44, 0.36), (0.42, 0.44, 0.36), "check", (0.18, 0.30)),
    (lobby, (0.12, 0.06, 0.03), (0.42, 0.33, 0.18), "carpet", (0.20, 0.03, 0.03)),
    (flat, (0.42, 0.40, 0.32), (0.44, 0.40, 0.28), "boards", None),
    (office, (0.30, 0.34, 0.28), (0.48, 0.48, 0.42), "boards", None),
    (store, (0.30, 0.24, 0.18), (0.34, 0.28, 0.21), "boards", None),
    (bedroom, (0.36, 0.40, 0.42), (0.36, 0.42, 0.44), "boards", None),
]


class Nodes:
    def __init__(s, name):
        s.m = bpy.data.materials.new(name)
        s.m.use_nodes = True
        s.t = s.m.node_tree
        s.t.nodes.clear()
        s.out = s("OutputMaterial")

    def __call__(s, kind, to=None, **k):
        n = s.t.nodes.new("ShaderNode" + kind)
        for a, b in k.items():
            if a == "i":
                for q, v in b.items():
                    s.put(n, q, v)
            else:
                setattr(n, a, b)
        return n

    def put(s, n, q, v):
        if hasattr(v, "is_output"):
            s.t.links.new(v, n.inputs[q])
        else:
            n.inputs[q].default_value = (*v, 1) if isinstance(v, tuple) and len(v) == 3 and n.inputs[q].type == "RGBA" else v

    def mul(s, a, b):
        n = s("Mix", data_type="RGBA", blend_type="MULTIPLY")
        n.inputs[0].default_value = 1
        for q, v in ((6, a), (7, b)):
            s.put(n, q, v)
        return n.outputs[2]

    def range(s, v, lo, hi, a=0.0, b=1.0):
        return s("MapRange", i={0: v, 1: lo, 2: hi, 3: a, 4: b}).outputs[0]


def things():
    m = Nodes("things")
    c = m("VertexColor", layer_name="c").outputs[0]
    e = m("Attribute", attribute_name="e").outputs["Fac"]
    r = m("Attribute", attribute_name="r").outputs["Fac"]
    g = m("NewGeometry").outputs["Position"]
    n = m("TexNoise", i={"Vector": g, "Scale": 6.0, "Detail": 6.0, "Roughness": 0.65}).outputs["Fac"]
    f = m("TexNoise", i={"Vector": m("Mapping", i={"Vector": g, "Scale": (30.0, 30.0, 4.0)}).outputs[0], "Scale": 1.0, "Detail": 5.0}).outputs["Fac"]
    worn = m.range(n, 0.3, 0.7, 0.72, 1.18)
    grain = m.range(f, 0.3, 0.7, 0.82, 1.12)
    k = m("Math", operation="MULTIPLY", i={0: worn, 1: grain}).outputs[0]
    col = m.mul(c, m("CombineColor", i={0: k, 1: k, 2: k}).outputs[0])
    b = m("BsdfPrincipled", i={"Base Color": col, "Roughness": r, "Emission Color": c, "Emission Strength": e})
    m.t.links.new(b.outputs[0], m.out.inputs[0])
    return m.m


def surface(kind, c):
    """Floors, walls and the ceiling."""
    m = Nodes(kind)
    g = m("NewGeometry").outputs["Position"]
    n = m("TexNoise", i={"Vector": g, "Scale": 1.6, "Detail": 8.0, "Roughness": 0.7}).outputs["Fac"]
    k = m.range(n, 0.3, 0.7, 0.72, 1.15)
    soil = m("CombineColor", i={0: k, 1: k, 2: k}).outputs[0]
    rough, bump = 0.7, None
    if kind == "check":
        t = m("TexChecker", i={"Vector": m("Mapping", i={"Vector": g, "Location": (0.013, 0.017, 0.31)}).outputs[0], "Scale": 1 / 0.42, 1: (c[1],) * 3, 2: (c[0], c[0] * 0.92, c[0] * 0.85)}).outputs[0]
        rough = 0.22
    elif kind == "boards":
        t0 = m("TexBrick", offset=0.37, i={"Vector": m("Mapping", i={"Vector": g, "Rotation": (0, 0, math.pi / 2)}).outputs[0], "Scale": 1.0, "Brick Width": 2.4, "Row Height": 0.13, "Mortar Size": 0.004, 1: (0.17, 0.085, 0.036), 2: (0.27, 0.145, 0.065), 3: (0.02, 0.01, 0.006)})
        w = m("TexNoise", i={"Vector": m("Mapping", i={"Vector": g, "Scale": (22.0, 1.4, 1.0)}).outputs[0], "Scale": 1.0, "Detail": 7.0}).outputs["Fac"]
        q = m.range(w, 0.3, 0.7, 0.7, 1.2)
        t = m.mul(t0.outputs[0], m("CombineColor", i={0: q, 1: q, 2: q}).outputs[0])
        rough = 0.32
    elif kind == "tin":
        z = m("SeparateXYZ", i={0: g})
        a = m("Math", operation="PINGPONG", i={0: z.outputs[0], 1: 0.30}).outputs[0]
        b = m("Math", operation="PINGPONG", i={0: z.outputs[1], 1: 0.30}).outputs[0]
        lo = m("Math", operation="MINIMUM", i={0: a, 1: b}).outputs[0]
        bump = m.range(lo, 0.0, 0.07)
        t = m("RGB").outputs[0]
        m.t.nodes[-1].outputs[0].default_value = (*c, 1)
        rough = 0.45
    else:
        m("RGB")
        m.t.nodes[-1].outputs[0].default_value = (*c[:3], 1)
        t = m.t.nodes[-1].outputs[0]
        rough = 0.95 if kind == "carpet" else 0.6
    b = m("BsdfPrincipled", i={"Base Color": m.mul(t, soil), "Roughness": rough})
    if bump is not None:
        m.t.links.new(m("Bump", i={"Height": bump, "Distance": 0.03}).outputs[0], b.inputs["Normal"])
    m.t.links.new(b.outputs[0], m.out.inputs[0])
    return m.m


def mesh(name, v, f, mat):
    m = bpy.data.meshes.new(name)
    m.from_pydata(v, [], f)
    m.materials.append(mat)
    o = bpy.data.objects.new(name, m)
    bpy.context.scene.collection.objects.link(o)
    return o


def quad(name, a, b, c, d, mat):
    return mesh(name, [a, b, c, d], [(0, 1, 2, 3)], mat)


def make(i):
    global rng
    fn, low, high, floor, how = ROOMS[i]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    parts.clear()
    rng = np.random.default_rng(i * 13 + 5)
    fn()
    # the trim every room has: skirting, a rail, a door at the back
    if i < 12:
        for a in (Along((-W, 0), (0, 1), (1, 0), 0), Along((W, 0), (0, 1), (-1, 0), 0)):
            a(0, D, 0, 0.02, 0, 0.16, np.array(low) * 0.8)
            a(0, D, 0, 0.025, 1.25, 1.31, np.array(low) * 0.8)
            a(0, D, 0, 0.09, H - 0.12, H, (0.5, 0.48, 0.42))
        b = Along((-W, D), (1, 0), (0, -1), 0)
        b(0, 2 * W, 0, 0.02, 0, 0.16, np.array(low) * 0.8)
        b(0, 2 * W, 0, 0.025, 1.25, 1.31, np.array(low) * 0.8)
        b(0, 2 * W, 0, 0.09, H - 0.12, H, (0.5, 0.48, 0.42))
    n = 0
    V, F, C, R, E = [], [], [], [], []
    for v, f, c, r, e in parts:
        V.append(v)
        F.append(f + n)
        C.append(np.tile([*c, 1], (len(v), 1)))
        R.append(np.full(len(v), r))
        E.append(np.full(len(v), e * 5 if e > 2 else e))
        n += len(v)
    V, F, C, R, E = [np.concatenate(q) for q in (V, F, C, R, E)]
    o = mesh("things", V.tolist(), F.tolist(), things())
    o.data.color_attributes.new("c", "FLOAT_COLOR", "POINT").data.foreach_set("color", C.astype(np.float32).ravel())
    o.data.attributes.new("r", "FLOAT", "POINT").data.foreach_set("value", R.astype(np.float32))
    o.data.attributes.new("e", "FLOAT", "POINT").data.foreach_set("value", E.astype(np.float32))
    f = surface(floor, how)
    lo, hi, tin = surface("wall", low), surface("wall", high), surface("tin", (0.56, 0.53, 0.46))
    quad("floor", (-W, 0, 0), (W, 0, 0), (W, D, 0), (-W, D, 0), f)
    quad("ceiling", (-W, 0, H), (-W, D, H), (W, D, H), (W, 0, H), tin)
    for a, b in (((-W, 0), (-W, D)), ((-W, D), (W, D)), ((W, D), (W, 0))):
        quad("low", (*a, 0), (*b, 0), (*b, 1.28), (*a, 1.28), lo)
        quad("high", (*a, 1.28), (*b, 1.28), (*b, H), (*a, H), hi)
    # the day comes in at the front
    l = bpy.data.lights.new("day", "AREA")
    l.shape, l.size, l.size_y, l.energy, l.color = "RECTANGLE", 2 * W, 2.8, 520, (0.80, 0.90, 1.0)
    d = bpy.data.objects.new("day", l)
    d.location, d.rotation_euler = (0, -0.4, 1.95), (math.pi / 2, 0, 0)
    d.visible_camera = False
    s.collection.objects.link(d)
    w = bpy.data.worlds.new("w")
    s.world = w
    w.color = (0, 0, 0)
    c = bpy.data.cameras.new("c")
    c.lens_unit, c.angle = "FOV", 2 * math.atan(W / BACK)
    c.shift_y = 0.0
    q = bpy.data.objects.new("c", c)
    q.location, q.rotation_euler = (0, -BACK, H / 2), (math.pi / 2, 0, 0)
    s.collection.objects.link(q)
    s.camera = q
    s.render.engine = "CYCLES"
    s.render.resolution_x, s.render.resolution_y = SIZE
    s.render.threads_mode, s.render.threads = "FIXED", 4
    s.cycles.samples = 48
    s.cycles.use_denoising = True
    s.cycles.max_bounces = 5
    s.cycles.sample_clamp_indirect = 4
    s.view_settings.view_transform = "Raw"
    s.render.image_settings.file_format = "OPEN_EXR"
    s.render.image_settings.color_depth = "32"
    s.render.filepath = f"{WORK}/rooms/{fn.__name__}.exr"
    bpy.ops.render.render(write_still=True)
    # how deep each dot is
    m = Nodes("deep")
    z = m("CameraData").outputs["View Z Depth"]
    e = m("Emission", i={"Color": m.range(z, BACK, BACK + D), "Strength": 1.0})
    m.t.links.new(e.outputs[0], m.out.inputs[0])
    s.view_layers[0].material_override = m.m
    s.cycles.samples = 1
    s.cycles.use_denoising = False
    s.cycles.pixel_filter_type = "BOX"
    s.cycles.filter_width = 0.01
    s.render.filepath = f"{WORK}/rooms/{fn.__name__}_deep.exr"
    bpy.ops.render.render(write_still=True)
    print(fn.__name__, len(F), "faces", flush=True)


def read(name):
    im = bpy.data.images.load(f"{WORK}/rooms/{name}.exr")
    w, h = im.size
    a = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(a)
    return a.reshape(h, w, 4)[::-1, :, :3]


if __name__ == "__main__":
    os.makedirs(WORK + "/rooms", exist_ok=True)
    for i, r in enumerate(ROOMS):
        if not ONLY or r[0].__name__ in ONLY:
            make(i)
    from PIL import Image

    # one under another, as tall as they come
    color, deep = [], []
    for r in ROOMS:
        color.append(np.sqrt(np.clip(read(r[0].__name__) / 4.0, 0, 1)))
        deep.append(read(r[0].__name__ + "_deep")[:, :, 0])
    Image.fromarray((np.concatenate(color) * 255 + 0.5).astype(np.uint8)).save(OUT + "/rooms.jpg", quality=92, subsampling=0)
    Image.fromarray((np.clip(np.concatenate(deep), 0, 1) * 255 + 0.5).astype(np.uint8)).save(OUT + "/rooms_deep.png")
