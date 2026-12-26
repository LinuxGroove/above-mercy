"""The cars parked in Mercy, from Daniel Zhabotinsky's everyday cars (CC BY
4.0, as tidied up in vevalabs/openx-assets; SOURCES.md has where each comes
from): what each surface is, how open every corner is to the light round it,
three sizes of each, and the shadow each throws on itself facing either way.

    python cars.py WORK ../../assets/bake/     # WORK/cars/*.blend, zz_*.npz (cars_more.py)"""
import glob
import os
import pickle
import struct
import sys

import bpy
import numpy as np
import zstandard
from embreex import rtcore_scene as rs
from embreex.mesh_construction import TriangleMesh
from PIL import Image, ImageDraw, ImageFont

from tri import cut

SRC, OUT = sys.argv[1], sys.argv[2]
# the shaders' numbers for what a surface is (car.wesl)
PAINT, GLASS, PLASTIC, CHROME, TIRE, WHEEL, CLEAR, LENS, LAMP, PLATE, MIRROR, WOOD, INSIDE, STRIPE = range(14)
KIND = {
    "Body": PAINT, "Paint_White": PLASTIC, "Body_Glass": GLASS, "Chrome": CHROME, "Chrome_Satin": CHROME, "Steel": CHROME,
    "Tire": TIRE, "Steel_Wheel": WHEEL, "Rim_Black": WHEEL, "Lens_Clear": CLEAR, "Lens_Red": LENS, "Lens_Amber": LENS,
    "Lamp_Red": LENS, "Lamp_Amber": LENS, "Lamp_White": LAMP, "Mirror_Glass": MIRROR, "Wood_Trim": WOOD,
}
# which way the sun is, as light.py has it
AZ, EL = np.radians(62), np.radians(31)
# how far the shadow pictures reach, across and up, and how many dots
WIDE, HIGH, DOTS = 7.0, 4.6, (768, 512)
# the side view: how many dots, and how many metres they take in
SIDE, LONG, TALL = (256, 96), 6.0, 2.25
VT = np.dtype([("p", "<f4", 3), ("n", "<i2", 4), ("c", "u1", 4), ("l", "u1", 4), ("b", "i1", 4), ("a", "u1", 4)])


def load(path):
    """Every triangle: corners, facings, kind, colour, roughness, metal, the
    wheel it's on, and what it's part of."""
    bpy.ops.wm.open_mainfile(filepath=path, use_scripts=False)
    bpy.context.view_layer.update()
    parts, plates = [], []
    for o in bpy.data.objects:
        if o.type != "MESH":
            continue
        m = o.data
        m.calc_loop_triangles()
        n = len(m.loop_triangles)
        if not n:
            continue

        def get(src, what, size, kind):
            a = np.empty(len(src) * size, kind)
            src.foreach_get(what, a)
            return a.reshape(-1, size) if size > 1 else a

        M = np.array(o.matrix_world)
        v = get(m.vertices, "co", 3, np.float32)[get(m.loop_triangles, "vertices", 3, np.int32)] @ M[:3, :3].T + M[:3, 3]
        f = get(m.corner_normals, "vector", 3, np.float32)[get(m.loop_triangles, "loops", 3, np.int32)] @ np.linalg.inv(M[:3, :3])
        flat = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])[:, None] + 1e-9
        f = np.where(np.linalg.norm(f, axis=2, keepdims=True) < 0.1, flat, f)
        f /= np.linalg.norm(f, axis=2, keepdims=True)
        if o.name.startswith("License_Plate"):
            plates.append(v)
            continue
        mi = get(m.loop_triangles, "material_index", 1, np.int32)
        wheel = np.zeros(2)
        if o.name.startswith("Wheel"):
            q = v.reshape(-1, 3)
            wheel = np.array([(q[:, 0].min() + q[:, 0].max()) / 2, (q[:, 2].max() - q[:, 2].min()) / 2])
        for k, x in enumerate(m.materials):
            g = mi == k
            if not g.any():
                continue
            b = next(q for q in x.node_tree.nodes if q.type == "BSDF_PRINCIPLED").inputs
            kind = KIND.get(x.name.split(".")[0], PLASTIC)
            inside = o.name.startswith(("Interior", "Steering"))
            if inside and kind == PLASTIC:
                kind = INSIDE
            c = np.array(b["Base Color"].default_value)[:3]
            look = np.array([*c, b["Roughness"].default_value, b["Metallic"].default_value, kind, *wheel], np.float32)
            parts.append((v[g], f[g], look, inside, o.name))
    return parts, plates


def more(path):
    """The same from cars_more.py, whether you see in through its windows, and
    whether it has a roof to hide its seats."""
    d = np.load(path)
    v, n, c, i = d["v"], d["n"], d["c"], d["i"]
    _, one, k = np.unique(np.column_stack([np.round(c, 4), i]), axis=0, return_index=True, return_inverse=True)
    k = k.ravel()
    return [(v[k == j], n[k == j], c[a], bool(i[a]), "") for j, a in enumerate(one)], list(d["plates"]), bool(d["see"]), "cobra" not in path


def board(t):
    """A plate that's ready made: two triangles, seen the right way round."""
    n = np.cross(t[0, 1] - t[0, 0], t[0, 2] - t[0, 0])
    n *= np.sign(n[0] * t[..., 0].mean()) / np.linalg.norm(n)
    q = t.reshape(-1, 3)
    lo, hi = q.min(0), q.max(0)
    across = (q[:, 1] - lo[1]) / (hi[1] - lo[1])
    uv = np.stack([across if n[0] > 0 else 1 - across, 1 - (q[:, 2] - lo[2]) / (hi[2] - lo[2])], 1)
    return t, np.tile(n, (2, 3, 1)).astype(np.float32), uv.reshape(2, 3, 2).astype(np.float32)


def plate(v):
    """An American plate in the middle of where a long one was."""
    q = v.reshape(-1, 3)
    mid = (q.min(0) + q.max(0)) / 2
    n = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]).sum(0)
    ahead = np.sign(mid[0])
    # how it leans, from the plate itself
    c = q - q.mean(0)
    _, _, ax = np.linalg.svd(c - c * [0, 1, 0], full_matrices=False)
    up = ax[0] * np.sign(ax[0][2] + 1e-9)
    side = np.array([0, ahead, 0.0])
    n = np.cross(side, up)
    n *= np.sign(n[0] * ahead)
    out = mid + n * 0.012
    e = [out + side * a * 0.1525 + up * b * 0.076 for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    t = np.array([[e[0], e[1], e[2]], [e[0], e[2], e[3]]], np.float32)
    uv = np.array([[[0, 1], [1, 1], [1, 0]], [[0, 1], [1, 0], [0, 0]]], np.float32)
    return t, np.tile(n, (2, 3, 1)).astype(np.float32), uv


def scene(tris):
    s = rs.EmbreeScene()
    v = tris.reshape(-1, 3).astype(np.float32)
    TriangleMesh(s, v, np.arange(len(v), dtype=np.int32).reshape(-1, 3))
    return s


def openness(sc, p, n, solid, rays=96):
    """How much of the light round it a corner gets, and mostly from where."""
    rng = np.random.default_rng(5)
    a = np.where(np.abs(n[:, 2:3]) < 0.9, [[0, 0, 1.0]], [[1.0, 0, 0]])
    t = np.cross(a, n)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    b = np.cross(n, t)
    lo, hi = solid.reshape(-1, 3).min(0), solid.reshape(-1, 3).max(0)
    got, way = np.zeros(len(p)), np.zeros((len(p), 3))
    r1, r2 = rng.random(len(p)), rng.random(len(p))
    o = p + n * 0.006
    for q in range(rays):
        u, w = (r1 + q * 0.7548776662466927) % 1, (r2 + q * 0.5698402909980532) % 1
        r, f = np.sqrt(u), 2 * np.pi * w
        d = t * (r * np.cos(f))[:, None] + b * (r * np.sin(f))[:, None] + n * np.sqrt(1 - u)[:, None]
        free = (sc.run(o.astype(np.float32), d.astype(np.float32)) < 0).astype(float)
        # the road under the car is in its own shade
        down = d[:, 2] < -1e-3
        k = np.where(down, -np.maximum(o[:, 2], 0) / np.minimum(d[:, 2], -1e-3), 0)
        g = o + d * k[:, None]
        away = np.maximum(np.maximum(lo[0] - g[:, 0], g[:, 0] - hi[0]), np.maximum(lo[1] - g[:, 1], g[:, 1] - hi[1]))
        free *= np.where(down, 0.12 + 0.88 * np.clip((away + 0.25) / 0.9, 0, 1), 1)
        got += free
        way += d * free[:, None]
    way += n * 0.02
    return got / rays, way / np.linalg.norm(way, axis=1, keepdims=True)


def turn(a):
    return np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1)


def u8(a):
    return np.round(np.clip(a, 0, 1) * 255)


def pack(sc, solid, v, n, look, uv):
    """Corners welded, lit and packed."""
    p, f, c = v.reshape(-1, 3), n.reshape(-1, 3), np.repeat(look, 3, 0)
    w = uv.reshape(-1, 2)
    key = np.concatenate([np.round(p * 4000), np.round(f * 50), np.round(c * 200), np.round(w * 200)], 1).astype(np.int32)
    key = np.ascontiguousarray(key).view(np.dtype((np.void, key.dtype.itemsize * key.shape[1]))).ravel()
    _, one, inv = np.unique(key, return_index=True, return_inverse=True)
    p, f, c, w = p[one], f[one], c[one], w[one]
    ao, way = openness(sc, p, f, solid)
    o = np.zeros(len(p), VT)
    o["p"] = turn(p)
    o["n"][:, :3] = np.round(turn(f) * 32767)
    o["n"][:, 3] = np.round(c[:, 6] / 4 * 32767)
    o["c"] = u8(np.concatenate([np.sqrt(c[:, :3]), c[:, 3:4]], 1))
    o["l"][:, 0] = u8(ao)
    o["b"][:, :3] = np.round(turn(way) * 127)
    o["a"][:, 0] = c[:, 5]
    o["a"][:, 1] = u8(c[:, 4])
    on = c[:, 5] == PLATE
    o["a"][:, 2] = np.where(on, u8(w[:, 0]), u8(c[:, 7]))
    o["a"][:, 3] = u8(w[:, 1])
    return o, inv.reshape(-1, 3)


def fewer(v, look, want, weld=0.001):
    """The same shape in about this many triangles, for far off."""
    out = []
    for c in np.unique(look, axis=0):
        g = (look == c).all(1)
        t = v[g]
        q, i = np.unique(np.round(t.reshape(-1, 3) / weld), axis=0, return_inverse=True)
        q, i = q * weld, i.reshape(-1, 3)
        i = i[(i[:, 0] != i[:, 1]) & (i[:, 1] != i[:, 2]) & (i[:, 2] != i[:, 0])]
        if not len(i):
            continue
        m = bpy.data.meshes.new("m")
        m.from_pydata(q.tolist(), [], i.reshape(-1, 3).tolist())
        m.validate()
        o = bpy.data.objects.new("m", m)
        bpy.context.scene.collection.objects.link(o)
        d = o.modifiers.new("d", "DECIMATE")
        d.ratio = min(1.0, want / len(v) * (1.5 if c[5] == PAINT else 1.0))
        e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
        e.calc_loop_triangles()
        k = len(e.loop_triangles)
        if k:
            a, b, r = np.empty(k * 3, np.int32), np.empty(len(e.vertices) * 3, np.float32), np.empty(k * 3, np.int32)
            e.loop_triangles.foreach_get("vertices", a)
            e.vertices.foreach_get("co", b)
            t = b.reshape(-1, 3)[a].reshape(-1, 3, 3)
            n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
            vn = np.zeros((len(b) // 3, 3))
            for j in range(3):
                np.add.at(vn, a.reshape(-1, 3)[:, j], n)
            vn = (vn + 1e-9)[a] / (np.linalg.norm((vn + 1e-9)[a], axis=1, keepdims=True))
            out.append((t, vn.reshape(-1, 3, 3).astype(np.float32), np.tile(c, (k, 1))))
        bpy.data.objects.remove(o)
    return [np.concatenate(q) for q in zip(*out)]


def shadow(sc, heading):
    """How far the sun's light gets before the car itself stops it."""
    s = np.array([np.cos(EL) * np.cos(AZ - heading), np.cos(EL) * np.sin(AZ - heading), np.sin(EL)])
    r = np.cross([0, 0, 1.0], s)
    r /= np.linalg.norm(r)
    u = np.cross(s, r)
    w, h = DOTS
    X, Y = np.meshgrid(((np.arange(w) + 0.5) / w - 0.5) * WIDE, ((np.arange(h) + 0.5) / h - 0.5) * HIGH)
    o = np.array([0, 0, 0.75]) + X.ravel()[:, None] * r + Y.ravel()[:, None] * u + s * 4
    hit = sc.run(o.astype(np.float32), np.tile(-s, (len(o), 1)).astype(np.float32), output=True)
    far = np.where(hit["primID"] < 0, 8.0, hit["tfar"]) / 8
    return np.round(np.clip(far, 0, 1) * 65535).astype("<u2").reshape(h, w)


def side(sc, tris, c):
    """A car from its side, for puddles: what isn't paint, then how light the
    paint is and where there's any car at all."""
    w, h = SIDE
    X, Z = np.meshgrid(((np.arange(w) + 0.5) / w - 0.5) * LONG, (1 - (np.arange(h) + 0.5) / h) * TALL)
    o = np.stack([X.ravel(), np.full(X.size, 4.0), Z.ravel()], 1)
    g = sc.run(o.astype(np.float32), np.tile([0, -1.0, 0], (len(o), 1)).astype(np.float32))
    t = tris[np.maximum(g, 0)]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
    n *= np.sign(n[:, 1:2] + 1e-9)
    light = (0.55 + 0.45 * n[:, 2]) * np.clip(0.35 + Z.ravel(), 0.35, 1)
    k = c[np.maximum(g, 0)]
    paint = k[:, 5] == PAINT
    see = (g >= 0)[:, None]
    col = np.where(np.isin(k[:, 5], (CHROME, WHEEL))[:, None], 0.45 * k[:, :3], k[:, :3])
    col = np.where(np.isin(k[:, 5], (GLASS, CLEAR))[:, None], 0.03, col)
    rest = np.sqrt(np.clip(col * light[:, None], 0, 1)) * ~paint[:, None] * see
    cover = np.stack([np.sqrt(light) * paint * see[:, 0], see[:, 0], see[:, 0] * 0], 1)
    return u8(np.concatenate([rest.reshape(h, w, 3), cover.reshape(h, w, 3)], 1)).astype(np.uint8)


def plates(path):
    """Sixteen made-up plates."""
    rng = np.random.default_rng(3)
    W, H = 512, 256
    a = Image.new("RGB", (W * 4, H * 4))
    font = lambda n: ImageFont.truetype(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../assets/fonts/Barlow-SemiBold.ttf"), n)
    for k in range(16):
        im = Image.new("RGB", (W, H), (214, 216, 210))
        d = ImageDraw.Draw(im)
        for y in range(H):
            f = y / H
            d.line([(0, y), (W, y)], fill=tuple(int(p + (q - p) * f) for p, q in zip((190, 205, 222), (228, 222, 204))))
        # the canyon, faintly
        x = np.linspace(0, W, 24)
        y = 150 + 18 * np.sin(x / 60) + rng.normal(0, 7, 24)
        d.polygon([(0, H), *zip(x, y), (W, H)], fill=(212, 196, 172))
        text = "".join(rng.choice(list("ABCDEFGHJKLMNPRSTVWXYZ"), 3)) + " " + "".join(rng.choice(list("0123456789"), 3))
        d.text((W / 2, 24), "SILVER RIVER STATE", font=font(38), fill=(40, 60, 110), anchor="mt")
        d.text((W / 2, 142), text, font=font(118), fill=(24, 36, 78), anchor="mm")
        d.text((W / 2, 246), "MERCY COUNTY", font=font(26), fill=(60, 70, 100), anchor="mb")
        for q in (60, W - 60):
            for r in (16, H - 14):
                d.ellipse([q - 9, r - 6, q + 9, r + 6], fill=(70, 70, 70))
        d.rounded_rectangle([3, 3, W - 4, H - 4], 22, outline=(60, 74, 118), width=4)
        a.paste(im, (k % 4 * W, k // 4 * H))
    a.resize((1024, 512), Image.LANCZOS).save(path)


if __name__ == "__main__":
    meshes, dark, about, sides = [], [], [], []
    for path in sorted(glob.glob(SRC + "/cars/*.blend")) + sorted(glob.glob(SRC + "/cars/zz_*.npz")):
        name = os.path.splitext(os.path.basename(path))[0]
        fine = path.endswith(".npz")
        parts, was, clear, roof = more(path) if fine else (*load(path), True, True)
        solid = np.concatenate([v for v, _, c, _, _ in parts if c[5] != CLEAR and not (c[5] == GLASS and clear)])
        sc = scene(solid)
        V, N, C, U, T, I = [], [], [], [], [], []
        for v, n, c, inside, _ in parts:
            plain = np.zeros((len(v), 3, 2), np.float32)
            V.append(v), N.append(n), C.append(np.tile(c, (len(v), 1))), U.append(plain), I.append(np.full(len(v), inside))
        for v in was:
            t, n, uv = board(v) if fine else plate(v)
            V.append(t), N.append(n), U.append(uv), I.append(np.zeros(2, bool))
            C.append(np.tile(np.array([0.8, 0.8, 0.8, 0.35, 0, PLATE, 0, 0], np.float32), (2, 1)))
        V, N, C, U, I = [np.concatenate(q) for q in (V, N, C, U, I)]
        see = np.isin(C[:, 5], (GLASS, CLEAR) if clear else (CLEAR,))
        # up close: panels cut fine enough to hold the light at their corners
        big = (np.linalg.norm(V - np.roll(V, -1, 1), axis=2).max(1) > 0.14) & ~see & ~I & (C[:, 5] != PLATE)
        near = [(V[~big & ~see], N[~big & ~see], C[~big & ~see], U[~big & ~see])]
        for c in np.unique(C[big], axis=0):
            g = big & (C == c).all(1)
            a, b = cut(V[g], N[g], 0.14)
            b /= np.linalg.norm(b, axis=2, keepdims=True) + 1e-12
            near.append((a, b, np.tile(c, (len(a), 1)), np.zeros((len(a), 3, 2), np.float32)))
        near = [np.concatenate(q) for q in zip(*near)]
        glass = (V[see], N[see], C[see], U[see])
        # further off the windows are only dark, with nothing behind them
        out = ~(I & roof) & (C[:, 5] != CLEAR)
        mid = (V[out], N[out], C[out], U[out])
        if fine:
            g = out & (C[:, 5] != PLATE)
            f = fewer(V[g], C[g], 40000, 0.002)
            g = out & ~g
            mid = tuple(np.concatenate(q) for q in zip((*f, np.zeros((len(f[0]), 3, 2), np.float32)), (V[g], N[g], C[g], U[g])))
        g = out & (C[:, 5] != PLATE)
        f = fewer(V[g], C[g], 2600, 0.012 if fine else 0.001)
        far = (*f, np.zeros((len(f[0]), 3, 2), np.float32))
        got = [pack(sc, solid, *q) for q in (near, glass, mid, far)]
        meshes += got
        dark += [shadow(sc, 0.0), shadow(sc, np.pi)]
        g = C[:, 5] != CLEAR
        sides.append(side(scene(V[g]), V[g], C[g]))
        q = V.reshape(-1, 3)
        about.append((name, q.min(0), q.max(0), V[out], C[out][:, :3], C[out][:, 5]))
        print(name, [len(i) for _, i in got], np.round(q.max(0) - q.min(0), 2), flush=True)
    raw = [struct.pack("<I", len(meshes))]
    for o, i in meshes:
        raw += [struct.pack("<II", len(o), i.size), o.tobytes(), i.astype("<u4").tobytes()]
    z = zstandard.ZstdCompressor(level=12, threads=4)
    open(OUT + "/cars.mesh", "wb").write(z.compress(b"".join(raw)))
    a = np.stack(dark)
    d = a.copy()
    d[:, :, 1:] -= a[:, :, :-1]
    b = d.view(np.uint8).reshape(-1, 2)
    open(OUT + "/cars_sun.z", "wb").write(z.compress(struct.pack("<4I", len(a), *DOTS, 0) + b[:, 0].tobytes() + b[:, 1].tobytes()))
    Image.fromarray(np.concatenate(sides)).save(OUT + "/cars_side.png")
    plates(OUT + "/plates.png")
    # half as long and half as wide as each is
    np.array([np.maximum(-lo, hi)[:2] for _, lo, hi, *_ in about], "<f4").tofile(OUT + "/cars_size.bin")
    pickle.dump(about, open(SRC + "/cars.pkl", "wb"), 4)
    Image.fromarray((np.concatenate(a[:4]) >> 8).astype(np.uint8)).save(SRC + "/cars_sun.png")
    print(len(about), "cars", [round(os.path.getsize(OUT + "/" + n) / 1e6, 2) for n in ("cars.mesh", "cars_sun.z", "plates.png")], "MB")
