"""Old concrete close up: three panels of the dam's face, one pour wide
(15.2 m) and five lifts tall (7.62 m), at 4 mm a dot. Each is worked out as
real relief first (boards, lift lines, chips down to the stones, bubbles, tie
holes, lime) and its colour and shade follow from that. The panels meet at
real joints, so any one can stand beside any other, either way round.

    python concrete.py ../../assets/bake/"""
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter as gf

from nz import F, fbm, ss, worley

OUT = sys.argv[1]
W, H = 4096, 2048
WIDE, TALL, LIFT = 15.2, 7.62, 1.524
PX = WIDE / W


def noise(x, z, sx, sz, octaves, seed, gain=0.5):
    return F(fbm, x, 0.5, z, (sx, 1, sz), octaves, 2.03, gain, seed)


def cells(x, z, size, seed):
    return F(worley, x, 0.5, z, (size, 1e6, size), seed)


def dots(shape, rng, count, lo, hi, power=2.0):
    """Round pits, how deep each dot of the picture is into one (0 to 1)."""
    o = np.zeros(shape, np.float32)
    x, y = rng.uniform(0, shape[1], count), rng.uniform(0, shape[0], count)
    r = (lo + (hi - lo) * rng.random(count) ** power) / PX
    flat = rng.uniform(0.6, 1.0, count)
    for a, b, c, f in zip(x, y, r, flat):
        k = int(c + 2)
        i0, j0 = max(int(b) - k, 0), max(int(a) - k, 0)
        i1, j1 = min(int(b) + k + 1, shape[0]), min(int(a) + k + 1, shape[1])
        Y, X = np.mgrid[i0:i1, j0:j1]
        d = np.hypot((X - a) * f, Y - b) / c
        o[i0:i1, j0:j1] = np.maximum(o[i0:i1, j0:j1], np.sqrt(np.clip(1 - d * d, 0, 1)))
    return o


def drip(a, reach):
    """Whatever's in `a`, run down the wall and fading as it goes."""
    # `reach` is how far it gets, one for all of it or one for each column
    keep = np.exp(-PX / reach)
    o = np.empty_like(a)
    row = np.zeros(a.shape[1], a.dtype)
    for i in range(len(a)):
        row = np.maximum(row * keep, a[i])
        o[i] = row
    return o


def relief(h):
    """Which way each dot leans, and how much sky it sees over its own relief."""
    ao = np.ones_like(h)
    for r, k in ((1.5, 0.9), (4, 0.8), (11, 0.7), (30, 0.5)):
        ao *= 1 - np.clip(k * (gf(h, r) - h) / (r * PX) * 1.3, 0, 0.75)
    gz, gx = np.gradient(gf(h, 0.5), TALL / H, PX)
    return np.stack([gx, -gz], -1), ao


def broken():
    """The inside of the wall, where it's cracked open: river stones in mortar,
    some split across and some pulled out whole."""
    x, z = np.meshgrid((np.arange(W) + 0.5) * PX, TALL - (np.arange(H) + 0.5) * TALL / H)
    fine = noise(x, z, 0.03, 0.03, 4, 9002)
    mid = noise(x, z, 0.30, 0.30, 5, 9003, 0.55)
    # the break itself steps from face to face
    q1, q2, qid = cells(x + mid * 0.12, z + noise(x, z, 0.4, 0.4, 3, 9004) * 0.12, 0.55, 9005)
    h = noise(x, z, 1.3, 1.0, 5, 9006, 0.5) * 0.10 + (qid - 0.5) * 0.05 * ss(0, 0.12, q2 - q1) + mid * 0.022 + fine * 0.004
    col = np.ones((H, W, 3)) * (np.array([1.02, 0.99, 0.94]) * (1 + mid * 0.10 + fine * 0.16)[..., None])
    for size, seed, much in ((0.16, 9011, 0.55), (0.075, 9012, 0.7), (0.034, 9013, 0.8)):
        a, b, i = cells(x + fine * size * 0.25, z + mid * size * 0.4, size, seed)
        r = 0.34 + 0.30 * ((i * 17.3) % 1)
        inside = ss(r, r - 0.06, a) * ((i * 5.7) % 1 < much)
        kind = (i * 31.1) % 1
        dome = np.sqrt(np.clip(1 - (a / r) ** 2, 0, 1)) * size
        # a third split flat, some left their hole behind
        shape = np.where(kind < 0.35, 0.10 * size + fine * 0.001, np.where(kind < 0.75, dome * 0.38, -dome * 0.42))
        h = h * (1 - 0.6 * inside) + gf(h, 6) * 0.6 * inside + shape * inside
        ring = np.exp(-((a - r) / 0.05) ** 2) * ((i * 5.7) % 1 < much)
        h -= ring * size * 0.05
        hue = np.stack([1 + (i - 0.45) * 0.34, 1 + (i - 0.5) * 0.20, 1 - (i - 0.55) * 0.18], -1) * (0.62 + 0.75 * ((i * 7.3) % 1))[..., None]
        c = (inside * (kind < 0.75))[..., None]
        col = col * (1 - c) + hue * (1 + fine * 0.25)[..., None] * c
    g, ao = relief(h)
    return g, ao, col, dict(high=h.std())


def panel(seed):
    rng = np.random.default_rng(seed)
    s = seed * 1000
    x, z = np.meshgrid((np.arange(W) + 0.5) * PX, TALL - (np.arange(H) + 0.5) * TALL / H)
    # nothing's quite straight
    wob = noise(x, z, 1.1, 0.5, 3, s + 1)
    fine = noise(x, z, 0.05, 0.05, 3, s + 2)
    mid = noise(x, z, 0.35, 0.35, 4, s + 3)
    big = noise(x, z, 2.6, 1.7, 4, s + 4)

    # ---- as it came out of the forms: boards, each set a hair in or out
    row = np.floor((z + wob * 0.004) / 0.1524).astype(int)
    shift = rng.uniform(0, 4, 64)[row % 64]
    board = np.floor((x + shift) / 3.66).astype(int) + row * 16
    set_ = rng.normal(0, 1, 4096)
    tip = rng.normal(0, 1, 4096)
    up = np.mod(z + wob * 0.004, 0.1524) / 0.1524
    along = np.mod(x + shift, 3.66)
    h = set_[board % 4096] * 0.0011 + (up - 0.5) * tip[board % 4096] * 0.0016
    grain = F(fbm, x + set_[board % 4096] * 9, row * 7.7, z, (0.9, 1, 0.006), 3, 2.1, 0.55, s + 5)
    h += grain * 0.0007
    seam = np.exp(-((np.minimum(up, 1 - up) * 0.1524) / 0.0032) ** 2) + np.exp(-(np.minimum(along, 3.66 - along) / 0.003) ** 2)
    seam = np.minimum(seam, 1) * ss(-0.15, 0.3, noise(x, z, 0.7, 0.2, 3, s + 6))
    h += seam * 0.0024
    tone = 1 + set_[(board * 7 + 3) % 4096] * 0.030 + grain * 0.045
    # the forms went up a lift at a time, never quite where the last ones were
    lift = np.clip(np.floor(z / LIFT).astype(int), 0, 4)
    h += rng.normal(0, 0.0035, 5)[lift]
    tone *= (1 + rng.normal(0, 0.035, 5))[lift]
    h += mid * 0.0016 + big * 0.004

    # ---- ninety years of weather: the skin's gone and the sand shows
    worn = ss(-0.10, 0.42, big * 0.8 + mid * 0.45 + 0.10)
    f1, f2, id_ = cells(x, z, 0.011, s + 11)
    sand = np.clip(0.62 - f1, 0, 1)
    h = h * (1 - 0.6 * worn) + worn * (sand * 0.0030 - 0.0022 + fine * 0.0008)
    tone *= 1 + worn * ((id_ - 0.5) * 0.24 - 0.03 + sand * 0.10)

    # ---- the lines between lifts, and where the pour came out full of holes
    d = np.abs(np.mod(z + LIFT / 2 + wob * 0.012 + mid * 0.006, LIFT) - LIFT / 2)
    ragged = ss(-0.35, 0.35, noise(x, z, 0.55, 0.3, 4, s + 21))
    line = np.exp(-(d / (0.005 + 0.012 * ragged)) ** 2)
    h -= line * (0.004 + 0.011 * ragged)
    tone *= 1 - line * 0.30
    above = np.mod(z, LIFT)
    comb = ss(0.30, 0.52, noise(x, z, 1.5, 0.35, 5, s + 22) + fine * 0.25) * ss(0.55, 0.02, np.minimum(above, LIFT - above) / 0.6)
    g1, g2, gid = cells(x + mid * 0.05 + fine * 0.012, z + fine * 0.016 - mid * 0.03, 0.040, s + 23)
    # stones of every size, some still under the paste
    stone = np.sqrt(np.clip(1 - (g1 / (0.34 + 0.42 * ((gid * 13.7) % 1))) ** 2, 0, 1)) * ((gid * 5.3) % 1 > 0.25)
    stone = np.minimum(stone, 0.8) * (0.9 + fine * 0.3)
    h -= comb * (0.013 - stone * 0.012 + fine * 0.006)
    tone *= 1 - comb * (0.34 - stone * 0.36)

    # ---- chips: broken back to the big stones, mostly along the edges
    edge = np.minimum(x, WIDE - x)
    near = np.exp(-edge / 0.10) * 0.55 + np.exp(-d / 0.06) * 0.20
    # some stretches have come away badly and most hardly at all
    weak = ss(-0.35, 0.55, noise(x, z, 3.4, 2.1, 3, s + 33))
    chip = noise(x, z, 0.62, 0.45, 5, s + 31, 0.55) + near * (0.4 + weak) - 1.02 + weak * 0.42 + mid * 0.18
    depth = np.clip(chip / 0.16, 0, 1) ** 0.6
    b1, b2, bid = cells(x + wob * 0.05, z + mid * 0.05, 0.105, s + 32)
    cobble = np.sqrt(np.clip(1 - (b1 / 0.60) ** 2, 0, 1)) * (bid > 0.35)
    broke = depth * (0.030 + 0.012 * mid) - ss(0.3, 0.9, depth) * (cobble * 0.020 + stone * 0.006 + fine * 0.004)
    h = h * (1 - ss(0, 0.2, depth)) - broke
    raw = ss(0.0, 0.25, depth)

    # ---- bubbles against the forms, and the holes the ties left
    pits = dots(x.shape, rng, 9000, 0.0016, 0.011, 3.0) * (1 - raw)
    h -= pits * 0.006
    ties = np.zeros(x.shape, np.float32)
    plug = np.zeros(x.shape, np.float32)
    for k in range(5):
        for i in range(10):
            a, b = (i + 0.5) * 1.52 + rng.normal(0, 0.01), (k + 0.24) * LIFT + rng.normal(0, 0.008)
            if rng.random() < 0.15:
                continue
            r = np.hypot(x - a, z - b)
            c = np.clip(1 - r / 0.021, 0, 1) > 0
            open_ = rng.random() < 0.45
            h[c] -= 0.016 if open_ else 0.004
            ties += c * (1.0 if open_ else 0.25)
            plug = np.maximum(plug, np.exp(-((r - 0.021) / 0.006) ** 2))
    tone *= 1 - 0.18 * plug

    # ---- hairlines: a net of them where it dried too fast, and a few long
    n1, n2, _ = cells(x + mid * 0.09 + fine * 0.02, z + wob * 0.05 + fine * 0.02, 0.34, s + 41)
    net = np.exp(-((n2 - n1) / 0.018) ** 2) * ss(0.0, 0.35, noise(x, z, 1.9, 1.3, 3, s + 42))
    long_ = noise(x, z, 2.4, 1.6, 6, s + 43, 0.56)
    hair = np.exp(-(long_ / 0.0032) ** 2) * ss(-0.05, 0.25, noise(x, z, 3.0, 2.2, 2, s + 44))
    crack = np.maximum(net * 0.6, hair)
    h -= crack * 0.004

    # ---- colour: what's in it, then what the weather's done to it
    col = np.ones((H, W, 3), np.float32) * tone[..., None]
    hue = np.stack([1 + (gid - 0.5) * 0.30, 1 + (gid - 0.5) * 0.10, 1 - (gid - 0.5) * 0.22], -1)
    big_hue = np.stack([1 + (bid - 0.5) * 0.36, 1 + (bid - 0.62) * 0.18, 1 - (bid - 0.5) * 0.24], -1) * (0.72 + 0.62 * ((bid * 7.3) % 1))[..., None]
    c = (stone * comb * 0.8)[..., None]
    col = col * (1 - c) + col * hue * c
    # fresh breaks are paler and warmer than the weathered skin
    inside = np.array([1.04, 1.00, 0.94]) * (0.98 + fine * 0.5 + mid * 0.15)[..., None]
    inside = inside * (1 - cobble[..., None]) + inside * big_hue * cobble[..., None]
    col = col * (1 - raw[..., None]) + inside * raw[..., None]
    low = np.clip((gf(h, 5) - h) / 0.004, 0, 1) * 0.6 + np.clip((gf(h, 22) - h) / 0.012, 0, 1) * 0.6
    col *= 1 - np.minimum(low, 1)[..., None] * np.array([0.42, 0.45, 0.50])
    col *= 1 - (np.maximum(pits * 0.55, np.minimum(ties, 1) * 0.70) + crack * 0.45)[..., None].clip(0, 0.9)
    # soot and rain, held up by every edge and let go below it
    from_ = np.maximum(line * ragged, raw * 0.8) * ss(-0.2, 0.5, noise(x, z, 0.09, 3.0, 3, s + 51))
    run = drip(from_.astype(np.float32), 0.75) * ss(-0.35, 0.35, noise(x, z, 0.045, 1.4, 4, s + 52))
    col *= 1 - run[..., None] * np.array([0.20, 0.21, 0.22])
    # lime that seeped out of the lift lines and set as it ran
    out = line * ss(0.12, 0.42, noise(x, z, 0.8, 9.0, 3, s + 53)) + hair * 0.8 * ss(0.05, 0.3, noise(x, z, 1.1, 1.1, 2, s + 54))
    reach = 0.10 + 0.5 * ss(-0.3, 0.5, noise(x, 0 * z, 0.05, 1.0, 3, s + 59))[0]
    lime = drip(np.minimum(out, 1).astype(np.float32), reach) * ss(-0.22, 0.28, noise(x, z, 0.055, 1.1, 4, s + 55))
    lime = ss(0.10, 0.75, lime)
    col = col * (1 - 0.62 * lime[..., None]) + np.array([1.55, 1.56, 1.54]) * 0.62 * lime[..., None] * (0.92 + fine * 0.4)[..., None]
    h += lime * (0.0022 + 0.0022 * noise(x, z, 0.03, 0.06, 3, s + 56))
    # rust below the ties that were left in
    rust = drip((np.minimum(ties, 1) * (noise(x, z, 1.4, 1.4, 1, s + 57) > 0.02)).astype(np.float32), 0.38) * ss(-0.4, 0.2, noise(x, z, 0.02, 0.9, 3, s + 58))
    rust = gf(rust, (0, 1.2))
    col = col * (1 - 0.55 * rust[..., None]) + col * np.array([1.05, 0.62, 0.34]) * 0.55 * rust[..., None]
    # a patch or two from when someone last looked after it
    for _ in range(rng.integers(1, 3)):
        a, b, w, t = rng.uniform(1, 13), rng.uniform(0.6, 6.4), rng.uniform(0.25, 0.8), rng.uniform(0.2, 0.55)
        m = ss(0, 0.012, np.minimum(w - np.abs(x - a), t - np.abs(z - b)) + mid * 0.012)
        trowel = noise(x + z * 0.4, z, 0.35, 0.03, 3, s + 61)
        h = h * (1 - m) + m * (0.004 + trowel * 0.0016)
        col = col * (1 - 0.55 * m[..., None]) + 0.55 * m[..., None] * np.array([1.12, 1.13, 1.12]) * (1 + trowel * 0.10)[..., None]

    # ---- the joint down either side: a bevel, chipped, into the dark
    e = edge + mid * 0.006 + fine * 0.003
    bevel = np.clip(1 - e / 0.028, 0, 1)
    h -= bevel * 0.022 + (e < 0.007) * 0.05
    col *= 1 - ((e < 0.008) * 0.85 + bevel * 0.22)[..., None]

    g, ao = relief(h)
    return g, ao, col, dict(worn=worn.mean(), chip=raw.mean(), comb=comb.mean(), lime=lime.mean())


if __name__ == "__main__":
    for k in range(4):
        # the last is what's under the skin
        g, ao, col, about = panel(k + 1) if k < 3 else broken()
        print(k, {a: round(float(b), 3) for a, b in about.items()}, "slope", np.abs(g).mean().round(3), "tone", col.mean((0, 1)).round(3), flush=True)
        # colour is kept as how it differs from the wall's own, square rooted
        # with half the middle; slopes from -1.25 to 1.25
        a = np.sqrt(np.clip(col * 0.5, 0, 1))
        b = np.concatenate([0.5 + g * 0.4, ao[..., None]], -1)
        save = lambda v, n: Image.fromarray((np.clip(v, 0, 1) * 255 + 0.5).astype(np.uint8)).save(OUT + n, quality=86, subsampling=0)
        save(a, f"panel{k}_col.jpg")
        save(b, f"panel{k}_shape.jpg")
