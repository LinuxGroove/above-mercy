"""The last minutes of Main Street: the cars as mayhem_cars.py worked them out,
the people running for their lives round them, and what flies off it all, as
one file the game plays back.

    python mayhem.py WORK ../../assets/bake CARS.npz

Needs people.z and people.bin (people.py). Places are as in mayhem_cars.py:
metres from x = 1000, and to the left of the middle of the street."""
import struct
import sys

import numpy as np
import zstandard

from mayhem_cars import T0, T1, parked, street_things
from people import CLIPS, LOOKS, ONCE
from street import triangles

RATE = 30
NAMES = [n + b for n, *_ in CLIPS for b in ("", "_back")] + [n for n, _, _ in ONCE]


# ------------------------------------------------------- the flood's front
# (flood.wesl has the same)
def pcg(v):
    v = np.uint32(v)
    s = v * np.uint32(747796405) + np.uint32(2891336453)
    w = ((s >> ((s >> np.uint32(28)) + np.uint32(4))) ^ s) * np.uint32(277803737)
    return (w >> np.uint32(22)) ^ w


def swell(x, y):
    x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
    ix, iy = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    fx, fy = x - ix, y - iy

    def d(a, b):
        with np.errstate(over="ignore"):
            h = pcg(np.uint32((ix + a) & 0xffffffff) + pcg(np.uint32((iy + b) & 0xffffffff)))
        return ((h & 0xffff) / 32767.5 - 1) * (fx - a) + ((h >> np.uint32(16)) / 32767.5 - 1) * (fy - b)

    e = lambda f: f * f * f * (f * (f * 6 - 15) + 10)
    u, v = e(fx), e(fy)
    a, b, c, dd = d(0, 0), d(1, 0), d(0, 1), d(1, 1)
    return (a + (b - a) * u) * (1 - v) + (c + (dd - c) * u) * v


def foot(z):
    f = np.abs(z + 96 - np.round((z + 96) / 128) * 128)
    k = lambda a, b: (lambda q: q * q * (3 - 2 * q))(np.clip((f - a) / (b - a), 0, 1))
    return 3.8 - 12.3 * k(5, 14) * k(33, 26) - 3 * k(42, 60)


def reaches(x, z):
    """When the water gets to a place in town, as the game has places."""
    k = np.clip((x - 600) / 250, 0, 1)
    k = k * k * (3 - 2 * k)
    a = (z + 96 * k) / 210
    off = swell(z / 70, x / 160) * 34 + swell(z / 24, x / 60) * 9 - a * a * 46 + foot(z)
    return 21.25 + (x - off - 700) / 24


def low(x):
    return -0.004 * x - 0.6


# ------------------------------------------------------------- the people
class Moves:
    """What people.bin knows of each motion."""

    def __init__(self, bake):
        b = zstandard.decompress(open(bake + "/people.bin", "rb").read())
        looks, n, bones, rows, _ = struct.unpack("<5I", b[:20])
        at = 20
        self.table = np.frombuffer(b, "<u4", looks * n * 2, at).reshape(looks, n, 2)
        at += looks * n * 8
        self.legs = np.frombuffer(b, "<f4", looks, at)
        at += looks * 4
        self.clips = np.frombuffer(b, "<f4", n * 2, at).reshape(n, 2)
        at += n * 8
        self.bones = np.frombuffer(b, "<f2", rows * bones * 12, at).reshape(rows, bones, 3, 4)

    def hips(self, look, clip):
        """Where the hips are through a motion, and which way they face."""
        r, n = self.table[look, clip]
        m = self.bones[r : r + n, 0].astype(float)
        p = m[:, :, :3] @ np.array([0, 0.16, -0.07]) + m[:, :, 3]
        return p[:, [0, 2]], np.arctan2(m[:, 0, 2], m[:, 2, 2])


def box_far(p, at, yaw, half):
    """How far spots are from boxes, and the way out: spots by boxes."""
    d = p[:, None] - at[None]
    c, s = np.cos(yaw), np.sin(yaw)
    q = np.stack([d[..., 0] * c + d[..., 1] * s, -d[..., 0] * s + d[..., 1] * c], -1)
    e = np.abs(q) - half
    o = np.maximum(e, 0)
    far = np.hypot(o[..., 0], o[..., 1]) + np.minimum(e.max(-1), 0)
    n = np.where(e.max(-1, keepdims=True) > 0, o, (e >= e.max(-1, keepdims=True)) * 1.0) * np.sign(q)
    n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-9
    return far, np.stack([n[..., 0] * c - n[..., 1] * s, n[..., 0] * s + n[..., 1] * c], -1)


# where the game watches some of it from (story.rs's Run), in seconds since the
# break: people part round it rather than fill the picture
def eye(t):
    k = np.clip((t - 33.4) / 7.0, 0, 1)
    return np.array([198 + 7 * k, 1.2 - 1.0 * k]), 32.0 < t < 40.6


def crowd(moves, cars, blocks, trees, seed=4, many=440):
    rng = np.random.default_rng(seed)
    names = [l["name"] for l in LOOKS]
    slow = {"walt": .72, "ruth": .66, "amos": .82, "gus": .88, "nora": .85, "mei": .95, "ana": .95}
    look = np.concatenate([rng.permutation(len(LOOKS)) for _ in range(many // len(LOOKS) + 1)])[:many]
    # nobody next to their own double
    x = np.sort(rng.uniform(945, 1322, many)) - 1000
    side = np.where(rng.random(many) < .52, 1, 0) * rng.choice([-1, 1], many)
    y = np.where(side == 0, rng.uniform(-3.4, 3.4, many), side * rng.uniform(6.7, 9.3, many))
    want = rng.uniform(4.2, 6.4, many) * np.array([slow.get(names[k], 1.0) for k in look])
    # the motion that suits the speed
    clip = np.zeros(many, int)
    for i in range(many):
        v = [moves.clips[c, 0] * moves.legs[look[i]] for c in range(0, 12, 2)]
        near = np.argsort(np.abs(np.log(want[i] / np.array(v))))[:3]
        clip[i] = 2 * rng.choice(near)
    own = np.array([moves.clips[clip[i], 0] * moves.legs[look[i]] for i in range(many)])
    frames = np.array([moves.table[look[i], clip[i], 1] - 1 for i in range(many)])
    phase = rng.random(many) * frames
    p = np.stack([x, y], 1)
    v = np.stack([want * .8, np.zeros(many)], 1)
    yaw = np.zeros(many)
    lane = y.copy()
    back = rng.uniform(T0, T0 + 7, many)
    slip_c = NAMES.index("slip")
    slips = {i: rng.uniform(T0 + 2.5, T0 + 16) for i in range(many) if moves.table[look[i], slip_c, 1] and rng.random() < .38}
    down = np.full(many, -1.0)
    begun = {}
    solid = np.array([(b[0] - 1000, b[1], 0, b[2] / 2, b[3] / 2) for b in blocks] + [(t[0] - 1000, t[1], 0, .22, .22) for t in trees])
    # shops stand all along but for the side streets
    walls = np.array([((a + b) / 2, s * 11.6, 0, (b - a) / 2, 1.6) for a, b in ((-110, -18.5), (-8.5, 91), (100.5, 206.5), (216.5, 330)) for s in (1, -1)])
    solid = np.concatenate([solid, walls])
    steps = len(cars["track"])
    out = np.zeros((many, steps, 8), np.float32)
    gone = np.full(many, 1e9)
    hurt = np.zeros(many, bool)
    n = len(cars["half"])
    tr = cars["track"]
    dt = 1 / 60
    for f in range(steps):
        t = T0 + f / RATE
        w, i_, j_, k_ = tr[f, :, 3], tr[f, :, 4], tr[f, :, 5], tr[f, :, 6]
        cyaw = np.arctan2(2 * (w * k_ + i_ * j_), 1 - 2 * (j_ * j_ + k_ * k_))
        cat = tr[f, :, :2]
        g = min(f + 3, steps - 1)
        cv = (tr[g, :, :2] - cat) / max((g - f) / RATE, 1e-6)
        cv = np.where(np.abs(cv) > 40, 0, cv)
        half = cars["half"][:, :2]
        for _ in range(2):
            a = np.zeros((many, 2))
            go = np.stack([want, np.clip((lane - p[:, 1]) * .5, -1.4, 1.4)], 1)
            # one another
            d = p[:, None] - p[None]
            r = np.hypot(d[..., 0], d[..., 1]) + np.eye(many) * 99
            push = np.clip(1.25 - r, 0, 1) * 9
            a += (d / r[..., None] * push[..., None]).sum(1)
            # whoever is slower ahead is gone round
            ahead = (d[..., 0] < 0) & (d[..., 0] > -3.2) & (np.abs(d[..., 1]) < .75) & (v[None, :, 0] < v[:, None, 0] - .2)
            a[:, 1] += np.clip((np.where(d[..., 1] >= 0, 1, -1) * ahead).sum(1), -1, 1) * 4
            # what stands there
            far, way = box_far(p, solid[:, :2], solid[:, 2], solid[:, 3:])
            a += (way * (np.clip(.95 - far, 0, 1.2) * 16)[..., None]).sum(1)
            toward = (solid[None, :, 0] - p[:, None, 0] > 0) & (solid[None, :, 0] - solid[None, :, 3] - p[:, None, 0] < 3) & (np.abs(p[:, None, 1] - solid[None, :, 1]) < solid[None, :, 4] + .45)
            a[:, 1] += np.clip((np.where(p[:, None, 1] >= solid[None, :, 1], 1, -1) * toward).sum(1), -1, 1) * 7
            at, there = eye(t)
            if there:
                o = p - at
                close = np.clip(1 - np.maximum(-o[:, 0] - 5, 0) / 9, 0, 1) * (o[:, 0] < 1.5) * np.clip((2.3 - np.abs(o[:, 1])) / 1.2, 0, 1)
                a[:, 1] += np.where(o[:, 1] >= 0, 1, -1) * close * 14
            # cars, where they are and where they're about to be
            for ahead_, k in ((0, 26), (.45, 20), (.9, 13), (1.4, 8)):
                moving = np.hypot(*cv.T) > .7
                far, way = box_far(p + v * ahead_ * .8, cat + cv * ahead_, cyaw, half + (.0 if ahead_ == 0 else .25))
                k_ = k * np.clip(1.3 - far, 0, 2) * (moving if ahead_ else 1)
                # out of its way rather than along it
                if ahead_:
                    s = np.stack([-np.sin(cyaw), np.cos(cyaw)], 1)
                    off = np.sign(((p[:, None] - cat[None]) * s[None]).sum(-1))
                    way = way * .35 + s[None] * off[..., None] * .8
                a += (way * k_[..., None]).sum(1)
            # round a wreck, whichever side is nearer
            still = np.hypot(*cv.T) < 2
            dx, dy = cat[None, :, 0] - p[:, None, 0], p[:, None, 1] - cat[None, :, 1]
            wide = np.abs(half[:, 0] * np.sin(cyaw)) + np.abs(half[:, 1] * np.cos(cyaw)) + .5
            inway = still & (dx > 0) & (dx < 6.5) & (np.abs(dy) < wide)
            a[:, 1] += np.clip((np.where(dy >= 0, 1, -1) * inway).sum(1), -1, 1) * 9
            a += (go - v) * 1.8
            l = np.hypot(*a.T)
            a *= np.minimum(1, 13 / (l + 1e-9))[:, None]
            v += a * dt
            s = np.hypot(*v.T)
            v *= np.minimum(1, np.minimum(want * 1.18, 7) / (s + 1e-9))[:, None]
            v[:, 0] = np.maximum(v[:, 0], np.where(s > .3, -.6, -.2))
            v[down >= 0] = 0
            p += v * dt
            # never through anything
            for at, yw, hf, room in ((solid[:, :2], solid[:, 2], solid[:, 3:], .24), (cat, cyaw, half, .26)):
                far, way = box_far(p, at, yw, hf)
                p += (way * np.clip(room - far, 0, .06)[..., None]).sum(1) * (down < 0)[:, None]
            s = np.hypot(*v.T)
            turn = np.where(s > .8, np.arctan2(v[:, 1], v[:, 0]), yaw)
            e = (turn - yaw + np.pi) % (2 * np.pi) - np.pi
            yaw += np.clip(e, -5 * dt, 5 * dt) * (down < 0)
            phase = (phase + np.clip(s / own, .55, 1.35) * RATE * dt) % frames
        # those hit by something before the water gets to them are left out
        far = box_far(p, cat, cyaw, half)[0].min(1)
        z = -p[:, 1] - 96
        when = reaches(p[:, 0] + 1000 - 6.5, z)
        gone = np.where((t > when) & (gone > 1e8), t, gone)
        hurt |= (far < .06) & (t < gone)
        # a look back now and then
        look_ = np.clip(np.minimum(t - back, back + 1.35 - t) / .28, 0, 1)
        back = np.where(t > back + 1.4, t + rng.uniform(1.2, 5, many), back)
        for i in range(many):
            first = moves.table[look[i], clip[i], 0]
            a_, b_, mix = first + phase[i], first + moves.table[look[i], clip[i], 1] + phase[i], look_[i]
            at, yw = p[i].copy(), yaw[i]
            if down[i] < 0 and i in slips and t > slips[i]:
                sl = slips.pop(i)
                clear = np.hypot(*(p - p[i]).T)
                clear[i] = 9
                if far[i] > 2.5 and clear.min() > .8 and gone[i] > 1e8 and abs(p[i, 1]) < 9:
                    begun[i] = (t, p[i].copy(), yaw[i], v[i].copy(), phase[i])
                    down[i] = 0
            if down[i] >= 0:
                t_, p0, y0, v0, ph = begun[i]
                row, n_ = moves.table[look[i], slip_c]
                k = (t - t_) * RATE
                hp, face = moves.hips(look[i], slip_c)
                ease = .3
                roll = v0 * (min(t - t_, ease) - min(t - t_, ease) ** 2 / (2 * ease))
                at = p0 + roll
                if k >= n_ - 2:
                    # up again, and off
                    e, fc = hp[-1] - hp[0], face[-1] - face[0]
                    # the person's own ahead is the way they were going
                    p[i] = at + e[1] * np.array([np.cos(y0), np.sin(y0)]) + e[0] * np.array([-np.sin(y0), np.cos(y0)])
                    yaw[i] = y0 + fc
                    v[i] = np.array([np.cos(yaw[i]), np.sin(yaw[i])]) * 1.5
                    down[i] = -1
                    at, yw = p[i].copy(), yaw[i]
                    begun[i] = (t, None, None, None, None)
                else:
                    a_ = first + (ph + min(k, 9) * .8) % frames[i]
                    b_ = row + k
                    mix = min(1.0, k / 7)
            elif i in begun and t - begun[i][0] < .35:
                # from standing back up into the run
                row, n_ = moves.table[look[i], slip_c]
                b_, mix = row + n_ - 1.01, 1 - (t - begun[i][0]) / .35
            x_ = at[0] + 1000
            up = low(x_) + .012 + (.14 if abs(at[1]) > 6.0 and not any(a <= at[0] <= b for a, b in ((-18.5, -8.5), (91, 100.5), (206.5, 216.5))) else 0)
            # +z ahead for them; a turn from there to the way they're going
            out[i, f] = (x_, up, -at[1] - 96, yw + np.pi / 2, a_, b_, mix, 0)
    keep = ~hurt
    print("people", many, "left out", hurt.sum(), "fell", len(begun))
    return look[keep], out[keep], gone[keep]


# ----------------------------------------------------- what flies off it all
def dents(cars):
    """Where each body gave way, how deep and when."""
    out = {}
    h = cars["hits"]
    for o in np.unique(h[:, 1]).astype(int):
        mine = h[h[:, 1] == o]
        got = []
        for r in mine:
            t, at, n, deep, hard, where, other = r[0], r[2:5], r[5:8], r[8], r[9], r[10:13], r[13]
            for g in got:
                if t - g["last"] < .3 and np.linalg.norm(at[:2] - g["at"][:2]) < 1.0 and n @ g["n"] > .6:
                    g["last"] = t
                    if deep > g["deep"]:
                        g["deep"], g["at"], g["n"] = deep, at, n
                    g["hard"] = max(g["hard"], hard)
                    g["share"] += 1
                    break
            else:
                got.append(dict(t=t, last=t, at=at, n=n, deep=deep, hard=hard, where=where, other=other, share=1))
        out[o] = got
    return out


def turned(p):
    """The bake's z-up as the game's y-up."""
    p = np.asarray(p, float)
    return np.stack([p[..., 0], p[..., 2], -p[..., 1]], -1)


SMOKE, STEAM, DUST, GLASS, SPARK, SKID = range(6)


def flung(cars, given):
    """Smoke, steam, dust, broken glass, sparks and rubber on the road:
    when, for how long, where, how fast, which and how big."""
    rng = np.random.default_rng(9)
    out = []
    tr, names, half = cars["track"], cars["names"], cars["half"]
    steps = len(tr)

    def put(t, life, at, v, kind, size, more=0.0):
        out.append((t, life, *turned([at[0] + 1000, at[1] + 96, at[2] + low(at[0] + 1000)]), *turned(v), kind, size, rng.random(), more))

    def where(f, o):
        w, i, j, k = tr[f, o, 3:7]
        R = np.array([[1 - 2 * (j * j + k * k), 2 * (i * j - w * k), 2 * (i * k + w * j)], [2 * (i * j + w * k), 1 - 2 * (i * i + k * k), 2 * (j * k - w * i)], [2 * (i * k - w * j), 2 * (j * k + w * i), 1 - 2 * (i * i + j * j)]])
        g = min(f + 1, steps - 1)
        return tr[f, o, :3].astype(float), R, (tr[g, o, :3] - tr[f, o, :3]).astype(float) * RATE

    for o, n in enumerate(names):
        since = cars["since"][o]
        over = reaches(tr[:, o, 0] + 1000 - 6, -tr[:, o, 1] - 96)
        for f in range(0, steps - 1):
            t = T0 + f / RATE
            if t < since + .1 or t > over[f]:
                continue
            at, R, v = where(f, o)
            if np.abs(v).max() > 45:
                continue
            side = abs(v[:2] @ R[:2, 1])
            fast = np.hypot(*v[:2])
            locked = tr[f, o, 10] > .55 and fast > 3
            if (side > 2.2 or locked) and R[2, 2] > .8:
                g = min(f + 2, steps - 1)
                at2, R2, _ = where(g, o)
                for sx in (.62, -.62):
                    for sy in (1, -1):
                        q = np.array([sx * half[o, 0], sy * (half[o, 1] - .13), 0])
                        a, b = at + R @ q, at2 + R2 @ q
                        if f % 2 == 0:
                            put(t, 99, [a[0], a[1], .014 + .14 * (abs(a[1]) > 6)], [b[0] - a[0], b[1] - a[1], 0], SKID, .19)
                        if f % 4 == (0 if sy > 0 else 2) and rng.random() < .8:
                            put(t, rng.uniform(1.6, 3.0), [a[0], a[1], .15], v * .22 + [0, 0, .5], SMOKE, rng.uniform(.8, 1.5) * min(1, fast / 9))
        hot = [g for g in given.get(o, []) if g["deep"] > .15 and g["n"][0] < -.6]
        if hot:
            for t in np.arange(hot[0]["t"] + .4, T1, .11):
                f = min(int((t - T0) * RATE), steps - 1)
                if t > over[f]:
                    break
                at, R, v = where(f, o)
                put(t, rng.uniform(2.2, 3.6), at + R @ [half[o, 0] * .8, rng.uniform(-.4, .4), .95], v * .5 + [rng.normal(0, .15), rng.normal(0, .15), rng.uniform(.9, 1.7)], STEAM, rng.uniform(.8, 1.4))
        for g in given.get(o, []):
            if g["hard"] < 55000 or g["deep"] < .07 and g["hard"] < 110000:
                continue
            f = min(int((g["t"] - T0) * RATE), steps - 1)
            if g["t"] > over[f]:
                continue
            _, _, v = where(max(f - 1, 0), o)
            much = min(g["deep"] / .3 + g["hard"] / 4e5, 1.3)
            for _ in range(int(70 * much)):
                put(g["t"] + rng.uniform(0, .05), rng.uniform(1.0, 9.0), g["where"] + rng.normal(0, .3, 3) * [1, 1, .4] + [0, 0, .35], v * rng.uniform(.2, .9) + rng.normal(0, 1.9, 3) + [0, 0, rng.uniform(1, 3.6)], GLASS, rng.uniform(.012, .05) if rng.random() < .9 else rng.uniform(.07, .2))
            for _ in range(int(9 * much)):
                put(g["t"] + rng.uniform(0, .1), rng.uniform(1.0, 2.6), g["where"] + rng.normal(0, .3, 3), v * .25 + rng.normal(0, 1.1, 3) + [0, 0, .7], DUST, rng.uniform(.9, 2.0) * much)
            for _ in range(int(26 * much)):
                put(g["t"] + rng.uniform(0, .06), rng.uniform(.25, .8), g["where"], v * .7 + rng.normal(0, 3.4, 3) + [0, 0, 2.2], SPARK, rng.uniform(.008, .018))
    out.sort(key=lambda q: q[0])
    return np.array(out, np.float32)


# those who got up on the tall roofs, and stand looking up the valley at what's
# left: who, doing what, where, and how far they're turned from straight at it
WATCH = [
    ("mei", "cries", 1246.9, -110.4, 25), ("dom", "waits", 1246.4, -111.05, -20), ("nora", "shaken", 1243.1, -108.3, 48), ("ana", "stares", 1243.25, -108.95, -40),
    ("walt", "waits", 1242.7, -111.6, 6), ("ruth", "waits", 1243.15, -112.3, -38), ("ray", "stares", 1245.3, -113.7, -12), ("tess", "waits", 1244.8, -116.0, 20),
    ("amos", "waits", 1242.9, -107.2, -14), ("hal", "waits", 1243.4, -118.4, 12), ("gus", "stares", 1242.8, -119.8, 2),
    ("tess", "waits", 1219.6, -107.2, -10), ("hal", "waits", 1219.8, -108.3, 5), ("amos", "stares", 1220.2, -111.4, 0), ("nora", "waits", 1222.6, -109.0, 170), ("dom", "stares", 1223.4, -107.4, 150),
    ("walt", "stares", 1186.4, -107.4, 160), ("ana", "stares", 1187.6, -108.6, 150), ("gus", "waits", 1192.4, -107.4, 170), ("ray", "waits", 1176.6, -108.8, 20),
]


def watchers(moves, bake):
    from embreex import mesh_construction, rtcore_scene
    tris = [p for p in triangles(f"{bake}/town.mesh")]
    s = rtcore_scene.EmbreeScene()
    mesh_construction.TriangleMesh(s, np.concatenate(tris).astype(np.float32))

    def high(x, z):
        r = s.run(np.array([[x, 60, z]], np.float32), np.array([[0, -1, 0]], np.float32), output=1)
        return 60 - float(r["tfar"][0])

    names = [l["name"] for l in LOOKS]
    out = []
    for who, what, x, z, turn in WATCH:
        k, c = names.index(who), NAMES.index(what)
        if not moves.table[k, c, 1]:
            c = next(NAMES.index(w) for w in ("stares", "waits", "shaken") if moves.table[k, NAMES.index(w), 1])
        row, n = moves.table[k, c]
        way = moves.hips(k, c)[1]
        way = np.arctan2(np.sin(way).mean(), np.cos(way).mean())
        around = [high(x + i, z + j) for i in (-.4, 0, .4) for j in (-.4, 0, .4)]
        out.append((k, row, n, x, high(x, z), z, -np.pi / 2 + np.radians(turn) - way, 0, 0))
        print(who, np.round(out[-1][3:7], 1), "" if max(around) - min(around) < .2 else f"NOT CLEAR {np.round(around, 1)}")
    return np.array(out, np.float32)


def main():
    work, bake, src = sys.argv[1:4]
    cars = dict(np.load(src))
    blocks, trees = street_things(bake, work)
    moves = Moves(bake)
    look, tracks, gone = crowd(moves, cars, blocks, trees)
    given = dents(cars)
    tr = cars["track"].astype(float)
    steps, n = tr.shape[:2]
    # held where the water gets to each, which it then takes
    when = reaches(tr[..., 0] + 1000 - 6, -tr[..., 1] - 96)
    t = T0 + np.arange(steps) / RATE
    for o in range(n):
        late = np.nonzero(t > when[:, o])[0]
        if len(late):
            tr[late[0] :, o] = tr[late[0], o]
    things = flung(cars, given)
    print("flung", len(things), np.bincount(things[:, 8].astype(int)))
    stood = np.median(tr[30:60, [i for i, k in enumerate(cars["names"]) if k.startswith("at")], 2])
    which = [o for o, k in enumerate(cars["names"]) if k.startswith("go") or np.abs(tr[:, o, :2] - tr[0, o, :2]).max() > .03]
    body = struct.pack("<3I2f", steps, len(which), len(look), T0, RATE)
    rng = np.random.default_rng(3)
    for o in which:
        name = str(cars["names"][o])
        body += struct.pack("<iI5f", int(name[2:]) if name.startswith("at") else -1, int(cars["model"][o]), *cars["paint"][o], float(cars["since"][o]), rng.random())
        deep = sorted(given.get(o, []), key=lambda g: -g["deep"])[:6]
        for g in deep + [None] * (6 - len(deep)):
            d = [99, 0, 0, 0, 0, 0, 0, 0] if g is None or g["deep"] < .03 else [g["t"], *turned(g["at"]), g["deep"] * 1.15, *turned(g["n"])]
            body += struct.pack("<8f", *d)
    x = tr[:, which, 0] + 1000
    q = tr[:, which, 3:7]
    pose = np.stack([x, tr[:, which, 2] - stood + low(x) + .012, -tr[:, which, 1] - 96, q[..., 1], q[..., 3], -q[..., 2], q[..., 0], tr[:, which, 7], tr[:, which, 9], tr[:, which, 10]], -1)
    body += pose.transpose(1, 0, 2).astype("<f4").tobytes()
    for k, g in zip(look, gone):
        body += struct.pack("<If", k, min(g, 999))
    body += tracks[..., :7].astype("<f4").tobytes()
    seen = watchers(moves, bake)
    body += struct.pack("<I", len(seen)) + seen.astype("<f4").tobytes()
    body += struct.pack("<I", len(things)) + things.astype("<f4").tobytes()
    open(bake + "/mayhem.z", "wb").write(zstandard.compress(body, 19))
    print("cars", len(which), "people", len(look), "MB", len(body) / 1e6)


if __name__ == "__main__":
    main()
