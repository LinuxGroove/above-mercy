"""The special cars parked in Mercy, from the models in cars_src (CC BY 4.0;
SOURCES.md there says whose): scaled to the size the real ones are, turned to
face +x, every surface named in cars.py's words, badges and lettering left
off, and saved for cars.py to pick up beside the everyday ones.

    python cars_more.py WORK [name ...]     # WORK/cars/zz_*.npz"""
import os
import sys

import bpy
import numpy as np
import zstandard

SRC = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))
PAINT, GLASS, PLASTIC, CHROME, TIRE, WHEEL, CLEAR, LENS, LAMP, PLATE, MIRROR, WOOD, INSIDE, STRIPE = range(14)
BLACK, RUBBER = (0.012, 0.012, 0.013), (0.018, 0.018, 0.018)
SILVER, RED, AMBER = (0.62, 0.63, 0.64), (0.42, 0.010, 0.008), (0.62, 0.17, 0.010)


def look(kind, c=(0.8, 0.8, 0.8), rough=0.4, metal=0.0, inside=False):
    return (*c, rough, metal, kind, inside)


chrome = look(CHROME, SILVER, 0.07, 1)
satin = look(CHROME, (0.42, 0.42, 0.42), 0.32, 1)
black = look(PLASTIC, BLACK, 0.55)
shiny = look(STRIPE, (0.010, 0.010, 0.011), 0.35)
paint = look(PAINT)
glass, clear = look(GLASS), look(CLEAR)
tire = look(TIRE, RUBBER, 0.8)
wheel = look(WHEEL, SILVER, 0.3, 1)
lamp = look(LAMP)
white = look(STRIPE, (0.66, 0.66, 0.64), 0.35)


def cabin(c, rough=0.6):
    return look(INSIDE, c, rough, 0, True)


def read(name):
    """Every object's triangles: where, facing, where on its picture, and its
    material's name."""
    path = "/tmp/" + name + ".glb"
    with open(f"{HERE}/cars_src/{name}.glb.zst", "rb") as f, open(path, "wb") as o:
        zstandard.ZstdDecompressor().copy_stream(f, o)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path)
    os.remove(path)
    out = {}
    for o in bpy.data.objects:
        if o.type != "MESH":
            continue
        m = o.data
        m.calc_loop_triangles()
        k = len(m.loop_triangles)
        if not k:
            continue

        def get(src, what, size, kind=np.float32):
            a = np.empty(len(src) * size, kind)
            src.foreach_get(what, a)
            return a.reshape(-1, size)

        M = np.array(o.matrix_world)
        vi, li = get(m.loop_triangles, "vertices", 3, np.int32), get(m.loop_triangles, "loops", 3, np.int32)
        v = get(m.vertices, "co", 3)[vi] @ M[:3, :3].T + M[:3, 3]
        n = get(m.corner_normals, "vector", 3)[li] @ np.linalg.inv(M[:3, :3])
        flat = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
        if np.linalg.det(M[:3, :3]) < 0:
            v, n, li, flat = v[:, ::-1], n[:, ::-1], li[:, ::-1], -flat
        n = np.where(np.linalg.norm(n, axis=2, keepdims=True) < 1e-6, flat[:, None], n)
        n /= np.linalg.norm(n, axis=2, keepdims=True) + 1e-12
        uv = get(m.uv_layers[0].data, "uv", 2)[li] if m.uv_layers else np.zeros((k, 3, 2), np.float32)
        out[o.name] = [v.astype(np.float64), n.astype(np.float64), uv, m.materials[0].name if m.materials else ""]
    return out


def picture(name, what="Base Color"):
    """A material's picture as it is, bottom row first."""
    nt = bpy.data.materials[name].node_tree
    for l in nt.links:
        i = getattr(l.from_node, "image", None)
        if i and (l.to_socket.name == what if what == "Base Color" else l.to_node.type == "SEPARATE_COLOR"):
            a = np.empty(i.size[0] * i.size[1] * 4, np.float32)
            i.pixels.foreach_get(a)
            return a.reshape(i.size[1], i.size[0], 4)[:, :, :3]


def at(pic, uv):
    h, w = pic.shape[:2]
    return pic[(np.floor(uv[..., 1] * h).astype(int)) % h, (np.floor(uv[..., 0] * w).astype(int)) % w]


def halves(v, n, uv):
    """Each triangle cut in two across its longest side."""
    e = np.linalg.norm(v - np.roll(v, -1, 1), axis=2).argmax(1)
    r = np.arange(len(v))
    out = []
    for a in (v, n, uv):
        p, q, s = a[r, e], a[r, (e + 1) % 3], a[r, (e + 2) % 3]
        m = (p + q) / 2
        out.append(np.concatenate([np.stack([p, m, s], 1), np.stack([m, q, s], 1)]))
    return out


def sort(v, n, uv, what, fine):
    """Which class every triangle is by its picture, cut finely enough that
    the edge between two classes is no rougher than this."""
    dots = np.array([[1, 1, 1], [4, 1, 1], [1, 4, 1], [1, 1, 4], [1, 3, 3], [3, 1, 3], [3, 3, 1]], float)
    dots /= dots.sum(1, keepdims=True)
    done = []
    for _ in range(24):
        k = what(np.einsum("dk,tkc->tdc", dots, uv))
        long = np.linalg.norm(v - np.roll(v, -1, 1), axis=2).max(1)
        g = (k != k[:, :1]).any(1) & (long > fine)
        done.append((v[~g], n[~g], k[~g, 0]))
        if not g.any():
            break
        v, n, uv = halves(v[g], n[g], uv[g])
    return [np.concatenate(q) for q in zip(*done)]


def split(v, n, axis, where, *more):
    """Every triangle that crosses this level cut along it."""
    d = v[:, :, axis] - where
    d[np.abs(d) < 1e-5] = 0
    g = (d.min(1) < 0) & (d.max(1) > 0)
    if not g.any():
        return (v, n, *more)
    a, b, d = v[g], n[g], d[g]
    # turned so the first corner is the one on its own
    s = np.sign(d)
    lone = np.where((s == 0).any(1), (s == 0).argmax(1), np.argmax(s != np.sign(s.sum(1, keepdims=True) + 1e-9), axis=1))
    r = np.arange(len(a))
    o = [(lone + q) % 3 for q in range(3)]
    A, B, D = [[q[r, k] for k in o] for q in (a, b, d)]
    zero = D[0] == 0
    cut = lambda i, j, q: q[i] + (q[j] - q[i]) * (D[i] / np.where(D[i] == D[j], 1, D[i] - D[j]))[:, None]
    p1, m1 = cut(0, 1, A), cut(0, 1, B)
    p2, m2 = cut(0, 2, A), cut(0, 2, B)
    p3, m3 = cut(1, 2, A), cut(1, 2, B)
    z, h = zero, ~zero
    V = [np.stack([A[0], p1, p2], 1)[h], np.stack([p1, A[1], A[2]], 1)[h], np.stack([p1, A[2], p2], 1)[h], np.stack([A[0], A[1], p3], 1)[z], np.stack([A[0], p3, A[2]], 1)[z]]
    N = [np.stack([B[0], m1, m2], 1)[h], np.stack([m1, B[1], B[2]], 1)[h], np.stack([m1, B[2], m2], 1)[h], np.stack([B[0], B[1], m3], 1)[z], np.stack([B[0], m3, B[2]], 1)[z]]
    i = np.where(g)[0]
    k = np.concatenate([np.where(~g)[0], i[h], i[h], i[h], i[z], i[z]])
    return (np.concatenate([v[~g], *V]), np.concatenate([n[~g], *N]), *(q[k] for q in more))


def thin(v, n, want):
    """The same shape in about this many triangles, its edges kept sharp."""
    if len(v) <= want:
        return v, n
    q, i = np.unique(np.round(v.reshape(-1, 3), 5), axis=0, return_inverse=True)
    m = bpy.data.meshes.new("m")
    m.from_pydata(q.tolist(), [], i.reshape(-1, 3).tolist())
    m.validate()
    o = bpy.data.objects.new("m", m)
    bpy.context.scene.collection.objects.link(o)
    d = o.modifiers.new("d", "DECIMATE")
    d.ratio = want / len(v)
    e = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    e.shade_smooth()
    e.set_sharp_from_angle(angle=np.radians(38))
    e.calc_loop_triangles()
    k = len(e.loop_triangles)
    vi, li = np.empty(k * 3, np.int32), np.empty(k * 3, np.int32)
    e.loop_triangles.foreach_get("vertices", vi)
    e.loop_triangles.foreach_get("loops", li)
    p, c = np.empty(len(e.vertices) * 3, np.float32), np.empty(len(e.loops) * 3, np.float32)
    e.vertices.foreach_get("co", p)
    e.corner_normals.foreach_get("vector", c)
    bpy.data.objects.remove(o)
    return p.reshape(-1, 3)[vi].reshape(-1, 3, 3).astype(np.float64), c.reshape(-1, 3)[li].reshape(-1, 3, 3).astype(np.float64)


class Car:
    """Gathers what's been named."""

    def __init__(self):
        self.v, self.n, self.c, self.i = [], [], [], []

    def add(self, v, n, l):
        self.v.append(v), self.n.append(n)
        self.c.append(np.tile(np.array([*l[:6], 0, 0], np.float32), (len(v), 1)))
        self.i.append(np.full(len(v), bool(l[6])))

    def save(self, name, turn, length, plates, drop=0.0, see=True, stripe=None, cuts=(), fix=None, extra=(), nose=None):
        v, n, c, i = [np.concatenate(q) for q in (self.v, self.n, self.c, self.i)]
        a = np.radians(turn)
        R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
        v, n = v @ R.T, n @ R.T
        body = v[np.isin(c[:, 5], (PAINT, CHROME))].reshape(-1, 3)
        s = length / np.ptp(body[:, 0])
        lo, hi = body.min(0), body.max(0)
        v = (v - [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, v[c[:, 5] == TIRE][:, :, 2].min()]) * s
        if nose:
            v, n, c, i, more = nose(v, n, c, i)
            extra = [*extra, *more]
        for a, b, l in extra:
            v, n = np.concatenate([v, a]), np.concatenate([n, b])
            c = np.concatenate([c, np.tile(np.array([*l[:6], 0, 0], np.float32), (len(a), 1))])
            i = np.concatenate([i, np.full(len(a), bool(l[6]))])
        if stripe:
            # painted down the middle, cut to a clean edge
            half, gap, low, l, *behind = stripe
            g = (c[:, 5] == PAINT) & (v[:, :, 0].min(1) > (behind or [-9])[0]) & (v[:, :, 2].min(1) > low) & (n[:, :, 2].mean(1) > (-1 if behind else 0.12))
            a, b = v[g], n[g]
            for y in (gap / 2, gap / 2 + half):
                a, b = split(*split(a, b, 1, y), 1, -y)
            y = np.abs(a[:, :, 1].mean(1))
            d = np.tile(np.array([*paint[:6], 0, 0], np.float32), (len(a), 1))
            d[(y > gap / 2) & (y < gap / 2 + half)] = [*l[:6], 0, 0]
            v, n, c, i = np.concatenate([v[~g], a]), np.concatenate([n[~g], b]), np.concatenate([c[~g], d]), np.concatenate([i[~g], np.zeros(len(a), bool)])
        for axis, where in cuts:
            v, n, c, i = split(v, n, axis, where, c, i)
        if fix:
            keep = np.ones(len(v), bool)
            for g, l in fix(v.mean(1), n.mean(1), c[:, 5]):
                if l is None:
                    keep &= ~g
                else:
                    c[g] = [*l[:6], 0, 0]
                    i[g] = l[6]
            v, n, c, i = v[keep], n[keep], c[keep], i[keep]
        # each wheel's middle and size, for the tread and the rubber's rings
        turns = np.isin(c[:, 5], (TIRE, WHEEL))
        mid = v.mean(1)
        for front in (False, True):
            t = (c[:, 5] == TIRE) & ((mid[:, 0] > 0) == front)
            q = v[t].reshape(-1, 3)
            r = np.ptp(q[:, 2]) / 2
            x = (q[:, 0].min() + q[:, 0].max()) / 2
            g = turns & ((mid[:, 0] > 0) == front)
            c[g, 6], c[g, 7] = x, r
            print("  wheel", front, round(x, 2), round(r, 3), "across", np.round(np.ptp(q[:, 1]), 2))
        # sat down on its springs
        near = np.abs(mid[:, 0:1] - np.unique(c[turns, 6])[None]).min(1) < 0.42
        rolls = turns | (near & (c[:, 5] != PAINT) & (mid[:, 2] < 0.5) & (np.abs(mid[:, 1]) > 0.45) & self.brakes(c))
        v[~rolls, :, 2] -= drop
        plates = [np.array(p) for p in plates]
        print(name, len(v), "size", np.round(np.ptp(v.reshape(-1, 3), axis=0), 2), {int(k): int((c[:, 5] == k).sum()) for k in np.unique(c[:, 5])}, flush=True)
        np.savez_compressed(f"{SRC}/cars/zz_{name}.npz", v=v.astype(np.float32), n=n.astype(np.float32), c=c, i=i, plates=np.array(plates, np.float32), see=see)

    def brakes(self, c):
        return c[:, 5] == CHROME


def board(x, z, lean=0.0):
    """Where a number plate goes, facing out of whichever end this is."""
    up = np.array([-np.sign(x) * np.sin(lean), 0, np.cos(lean)])
    m = np.array([x, 0, z])
    e = [m + [0, a * 0.1525, 0] + up * b * 0.076 for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    return [np.stack([e[0], e[1], e[2]]), np.stack([e[0], e[2], e[3]])]


def turned(path, at, seg=48, sx=1.0):
    """A shape spun round the way ahead, from (how far ahead, how wide) pairs
    and the look of each band between them."""
    a = np.linspace(0, 2 * np.pi, seg + 1)
    out = []
    for (x0, r0), (x1, r1), l in path:
        ring = lambda x, r: np.stack([np.full(seg + 1, x), r * np.cos(a), r * np.sin(a)], 1) * [sx, 1, 1] + at
        p, q = ring(x0, r0), ring(x1, r1)
        t = np.concatenate([np.stack([p[:-1], q[:-1], q[1:]], 1), np.stack([p[:-1], q[1:], p[1:]], 1)])
        t = t[np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) > 1e-10]
        # facing out along the band
        d = np.array([-(r1 - r0) * sx, x1 - x0])
        d = d / np.linalg.norm(d)
        o = t - at
        w = np.hypot(o[..., 1], o[..., 2])[..., None] + 1e-9
        n = np.concatenate([np.full(o.shape[:2] + (1,), d[0]), d[1] * o[..., 1:2] / w, d[1] * o[..., 2:3] / w], 2)
        if d[0] * sx < 0:
            n = -n
        wrong = (np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) * n.sum(1)).sum(1) < 0
        t[wrong], n[wrong] = t[wrong][:, ::-1], n[wrong][:, ::-1]
        out.append((t, n, l))
    return out


def dome(x, r, high, l, k=6):
    """A lens, as bands for turned()."""
    q = np.linspace(0, 1, k + 1)
    return [((x + high * (1 - a * a), r * a), (x + high * (1 - b * b), r * b), l) for a, b in zip(q[:-1], q[1:])]


def cobra():
    p = read("cobra_dmitry04")
    leather = cabin((0.020, 0.018, 0.017))
    kinds = {
        ".001": tire, ".002": tire, "material": tire, "Material.023": tire, "Material.029": wheel, ".004": chrome, "Material": lamp, "Material.001": paint,
        "Material.002": chrome, "Material.003": black, "Material.004": satin, "Material.005": black, "Material.006": look(LENS, RED), "Material.007": look(LENS, AMBER),
        "Material.009": look(PLASTIC, (0.03, 0.03, 0.032), 0.6), "Material.010": chrome, "Material.011": look(INSIDE, (0.031, 0.030, 0.030), 0.8), "Material.012": look(PLASTIC, BLACK), "Material.013": satin,
        "Material.014": black, "Material.015": chrome, "Material.016": lamp, "Material.017": look(WOOD), "Material.018": black, "Material.019": chrome, "Material.020": chrome, "Material.021": black,
        "Material.022": clear, "Material.024": chrome, "Material.025": look(INSIDE, (0.032, 0.029, 0.027), 0.55), "Material.026": chrome, "Material.027": chrome, "Material.028": None,
        "Material.030": look(STRIPE, (0.012, 0.012, 0.012), 0.3), "Material.032": black, "material_33": black, "material_35": black, "material_36": look(PLASTIC, (0.5, 0.5, 0.48), 0.5), "material_37": look(PLASTIC, (0.5, 0.5, 0.48), 0.5),
    }
    car = Car()
    for name, (v, n, uv, m) in p.items():
        l = kinds[m]
        if l is None:
            continue
        if m == "Material.029":
            v, n = thin(v, n, len(v) * 0.42)
        car.add(v, n, l)
    car.save("cobra", 180, 3.96, [], stripe=(0.20, 0.13, 0.5, white))


def calm(k, size=7):
    """The commonest class round each dot, so scuffs and specks go."""
    from scipy.ndimage import uniform_filter

    votes = np.stack([uniform_filter((k == q).astype(np.float32), size) for q in range(k.max() + 1)])
    return votes.argmax(0)


def camaro():
    p = read("camaro69_pixeluvw")
    c, m = picture("material"), picture("material", "rough")
    lit, grey = c.max(2), np.ptp(c, axis=2) < 0.03
    k = np.zeros(lit.shape, int)
    k[(m[:, :, 1] > 0.85) & (m[:, :, 2] < 0.4)] = 1
    k[(m[:, :, 1] > 0.85) & (m[:, :, 2] >= 0.4) & (lit < 0.4)] = 2
    k[(m[:, :, 2] > 0.6) & (lit > 0.86)] = 3
    k[(lit < 0.17) & (c[:, :, 0] < 0.03)] = 4
    k[grey & (lit > 0.58) & (lit < 0.66) & (m[:, :, 1] < 0.12) & (m[:, :, 2] < 0.2)] = 5
    k[grey & (lit > 0.68) & (lit < 0.86) & (m[:, :, 2] < 0.3)] = 6
    k[(c[:, :, 0] > 0.6) & (c[:, :, 2] < 0.5) & (m[:, :, 2] > 0.5)] = 7
    k = calm(k, 5)
    # what's written on it, as parts of the picture from its top left
    h, w = k.shape
    for x0, x1, y0, y1, q in ((0.50, 0.68, 0.0, 0.07, 0), (0.34, 0.45, 0.02, 0.19, 0), (0.0, 0.27, 0.03, 0.18, 0), (0.0, 0.28, 0.26, 0.45, 0), (0.16, 0.20, 0.50, 0.56, 0), (0.89, 0.93, 0.56, 0.72, 2)):
        a = k[h - int(y1 * h) : h - int(y0 * h), int(x0 * w) : int(x1 * w)]
        a[(a != 3) & (a != 4)] = q
    k[k == 5] = 0
    kinds = [paint, tire, black, chrome, glass, look(STRIPE, (0.012, 0.012, 0.012), 0.35), lamp, None]
    car = Car()
    for name, (v, n, uv, _) in p.items():
        v, n, g = sort(v, n, uv, lambda u: at(k, u), 0.0002)
        for q, l in enumerate(kinds):
            if l and (g == q).any():
                car.add(v[g == q], n[g == q], l)

    def fix(p, n, k):
        x, y, z = p[:, 0], np.abs(p[:, 1]), p[:, 2]
        ahead = x > 2.0
        yield ahead & (y < 0.20) & (z > 0.50) & (z < 0.70) & (k == CHROME), None
        yield ahead & (np.hypot(y - 0.548, z - 0.567) < 0.125) & (k == PAINT), chrome
        yield ahead & (np.hypot(y - 0.467, z - 0.33) < 0.07) & (k == PAINT), chrome
        yield ahead & (y < 0.3) & (z < 0.40) & (n[:, 0] > 0.4) & (k == PAINT), None
        yield (z < 0.55) & (np.minimum(np.abs(x - 1.53), np.abs(x + 1.3)) < 0.3) & (k == LAMP), chrome
        yield (x > 1.7) & (y > 0.8) & (z < 0.7) & (k == LAMP), look(LENS, AMBER)
        yield (x < -1.7) & (z < 0.8) & (k == LAMP) & (y > 0.546), look(LENS, RED)

    car.save("camaro", 90, 4.72, [board(2.33, 0.335), board(-2.30, 0.33)], see=False, stripe=(0.27, 0.13, 0.62, shiny), cuts=((1, 0.546), (1, -0.546)), fix=fix)


def corvette():
    """The mid-engined one."""
    p = read("vette_c8_hyap")
    car = Car()
    pics = {m: picture(m) for m in ("Rim_Group", "Body_Group", "Glass_Group_2k", "Other_Group_4k")}
    for name, (v, n, uv, m) in p.items():
        c = pics[m]
        c = calm((c.max(2) > 0.25).astype(int) + (c.max(2) > 0.55) + 3 * ((c[:, :, 0] > 0.5) & (c[:, :, 1] < 0.4)), 3)
        v, n, g = sort(v, n, uv, lambda u: at(c, u), 0.004)
        for q in np.unique(g):
            if name.startswith("Rear_headlight"):
                l = [shiny, look(LENS, RED), look(LENS, RED)][q]
            elif name.startswith("Front_headlight..001"):
                l = lamp
            elif name.startswith("Mirror_back"):
                l = look(MIRROR, SILVER, 0.02, 1)
            elif name.startswith("Body_mirror"):
                l = [black, shiny, paint][q]
            elif m == "Body_Group":
                l = [shiny, satin, paint, look(LENS, RED), look(LENS, RED), look(LENS, RED)][q]
            elif m == "Rim_Group":
                l = tire if name.startswith("Tire") else [black, look(WHEEL, (0.10, 0.10, 0.105), 0.35, 1), satin, look(STRIPE, (0.35, 0.012, 0.010), 0.4), look(STRIPE, (0.35, 0.012, 0.010), 0.4), look(STRIPE, (0.35, 0.012, 0.010), 0.4)][q]
            elif m == "Glass_Group_2k":
                l = clear if "headlight" in name else glass
            else:
                l = black
            car.add(v[g == q], n[g == q], l)
    car.save("corvette", 90, 4.63, [board(-2.215, 0.63, 0.12)], see=False)


def scoop(at_, side):
    """Half a teardrop lying on the car's side, open at the front."""
    a, b = np.meshgrid(np.linspace(0, 1, 17), np.linspace(0, np.pi, 13), indexing="ij")
    x = -0.24 * a
    w = 0.060 * np.sqrt(np.clip(1 - a**2.2, 0, 1)) + 0.002
    d = 0.034 * (1 - a**1.6)
    p = np.stack([x, side * (d * np.sin(b) ** 0.7 - 0.012), w * np.cos(b)], 2) + at_
    n = np.cross(np.gradient(p, axis=0), np.gradient(p, axis=1))
    n /= np.linalg.norm(n, axis=2, keepdims=True) + 1e-9
    n *= np.sign((n[..., 1:2] * side).mean() + 1e-9)
    f = lambda q: np.concatenate([np.stack([q[:-1, :-1], q[1:, :-1], q[1:, 1:]], 2), np.stack([q[:-1, :-1], q[1:, 1:], q[:-1, 1:]], 2)]).reshape(-1, 3, 3)
    t, m = f(p), f(n)
    wrong = (np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) * m.sum(1)).sum(1) < 0
    t[wrong], m[wrong] = t[wrong][:, ::-1], m[wrong][:, ::-1]
    lip = p[0] * 1.0
    c = lip.mean(0) + [-0.02, 0, 0]
    mouth = np.stack([lip[:-1], lip[1:], np.tile(c, (12, 1))], 1)
    k = np.tile([1.0, 0, 0], (12, 3, 1))
    g = np.cross(mouth[:, 1] - mouth[:, 0], mouth[:, 2] - mouth[:, 0])[:, 0] < 0
    mouth[g] = mouth[g][:, ::-1]
    return [(t, m, paint), (mouth, k, black)]


def nose69(v, n, c, i):
    """Where a 1970 Mustang has two slots in the end of each fender, a 1969 has
    its outer lamps: cut the slots out, and close the metal round a lamp."""
    from embreex import rtcore_scene as rs
    from embreex.mesh_construction import TriangleMesh

    y0, y1, z0, z1 = 0.805, 0.940, 0.531, 0.684
    cy, cz, r = 0.870, 0.611, 0.0600
    near = (v[:, :, 0].min(1) > 2.0) & (c[:, 5] != CHROME) & (np.abs(v[:, :, 1]).max(1) > 0.75)
    a = (v[near], n[near], c[near], i[near])
    for axis, w in ((1, y0), (1, -y0), (1, y1), (1, -y1), (2, z0), (2, z1)):
        a = split(a[0], a[1], axis, w, a[2], a[3])
    m = a[0].mean(1)
    g = (np.abs(m[:, 1]) > y0) & (np.abs(m[:, 1]) < y1) & (m[:, 2] > z0) & (m[:, 2] < z1)
    skin = np.concatenate([a[0][~g & (a[2][:, 5] == PAINT)]]).reshape(-1, 3).astype(np.float32)
    s = rs.EmbreeScene()
    TriangleMesh(s, skin, np.arange(len(skin), dtype=np.int32).reshape(-1, 3))
    v, n, c, i = [np.concatenate([p[~near], q[~g]]) for p, q in zip((v, n, c, i), a)]
    more = []
    t = np.linspace(0, 2 * np.pi, 97)
    d = np.stack([np.cos(t), np.sin(t)], 1)
    for side in (1, -1):
        # out from the middle to the edge of the cut, and the metal there
        far = np.minimum(np.where(d[:, 0] > 0, y1 - cy, cy - y0) / (np.abs(d[:, 0]) + 1e-9), np.where(d[:, 1] > 0, z1 - cz, cz - z0) / (np.abs(d[:, 1]) + 1e-9))
        edge = np.array([cy, cz]) + d * far[:, None]
        out = np.array([cy, cz]) + d * (far[:, None] + 0.0015)
        o = np.stack([np.full(97, 3.0), side * out[:, 0], out[:, 1]], 1).astype(np.float32)
        x = 3 - s.run(o, np.tile(np.array([[-1, 0, 0]], np.float32), (97, 1)), query="DISTANCE")
        good = (x > 2.0) & (x < 2.35)
        x = np.interp(t, t[good], x[good])
        # one smooth sheet through the edge, for the metal inside it
        f = lambda p: np.stack([np.ones(len(p)), p[:, 0] - cy, p[:, 1] - cz, (p[:, 0] - cy) ** 2, (p[:, 1] - cz) ** 2, (p[:, 0] - cy) * (p[:, 1] - cz)], 1)
        k = np.linalg.lstsq(f(edge), x, rcond=None)[0]
        rows = []
        for q in np.linspace(0, 1, 9):
            p = edge * (1 - q) + (np.array([cy, cz]) + d * (r + 0.012)) * q
            own = (x - f(edge) @ k) * (1 - q) ** 2
            rows.append(np.column_stack([f(p) @ k + own + 0.004 * q * q, p]))
        low = f(np.array([cy, cz]) + d * r) @ k
        flat = low.min() - 0.012
        for w, back in ((0.006, 0.002), (0.0, -0.008)):
            p = np.array([cy, cz]) + d * (r + w)
            rows.append(np.column_stack([f(p) @ k + back, p]))
        p = np.array([cy, cz]) + d * (r - 0.002)
        rows.append(np.column_stack([np.full(97, flat), p]))
        g_ = np.array(rows)
        g_[..., 1] *= side
        m = np.cross(np.gradient(g_, axis=0), np.gradient(g_, axis=1))
        m[:, 0] = m[:, -1] = m[:, 0] + m[:, -1]
        m /= np.linalg.norm(m, axis=2, keepdims=True) + 1e-12
        m *= np.sign(m[3, :, 0].mean())
        sq = lambda q: np.concatenate([np.stack([q[:-1, :-1], q[1:, :-1], q[1:, 1:]], 2), np.stack([q[:-1, :-1], q[1:, 1:], q[:-1, 1:]], 2)]).reshape(-1, 3, 3)
        w, u = sq(g_), sq(m)
        wrong = (np.cross(w[:, 1] - w[:, 0], w[:, 2] - w[:, 0]) * u.sum(1)).sum(1) < 0
        w[wrong], u[wrong] = w[wrong][:, ::-1], u[wrong][:, ::-1]
        more.append((w, u, paint))
        R = r - 0.002
        more += turned([((0, R), (0.004, R - 0.004), chrome), ((0.004, R - 0.004), (-0.002, R - 0.008), chrome), *dome(-0.002, R - 0.008, 0.016, lamp)], np.array([flat, side * cy, cz]))
    return v, n, c, i, more


def mustang():
    """A Mach 1: its door shut, and the nose a 1969 has in place of a 1970's."""
    p = read("mustang69_baldguy")
    car = Car()
    skip = ("Mustang_Logo", "Mach_1", "Logo_Cylinder", "Exaust_Filter", "Gas_Tank", "Torque", "Gearbox", "Reim", "Oil_Filter", "Cassette", "Frame_Motor")
    tan = look(INSIDE, (0.33, 0.24, 0.155), 0.6, 0, True)
    kinds = {
        "Black_Matte_Plastic": black, "Black_Shiny": satin, "Bottom": black, "Chrome_Material": chrome, "Floor_Mat": look(INSIDE, (0.032, 0.03, 0.03), 0.9, 0, True), "Leather": tan,
        "Matte_Metal": satin, "Tires_Wood_Mat": tire, "Glass": glass, "Glass_Side": glass, "Dark_glass": glass, "Glass_Font": lamp, "Red_Plastic_transparent": look(LENS, RED),
        "White_Plastic": lamp, "Red_Shiny": look(LENS, RED), "Reflective_orange": look(LENS, AMBER),
    }
    inner = ("Dashboard", "Automatic", "Gear", "Radio", "Steering", "Pedals", "Underneath_Center", "Rear_Mirror", "Blinkers", "Inside", "Indoor", "Door_Frame", "Center_Air", "Torus", "Window_Crank", "Seat", "Back_seat", "Backseat", "Ignition", "Roof_Inside")
    c = picture("Metal_Finish_Mat")
    c = calm((c.max(2) < 0.2).astype(int), 3)
    # the one door that's shut, for both sides
    mid = np.mean([p[k][0].reshape(-1, 3)[:, 1].mean() for k in p if k.startswith(("Bumper", "Front_Window", "Dashboard_", "Grill_high"))][:1])
    door = ("Door", "Underneath_door", "Window_Crank", "Inside_Door", "Mirror", "Keyhole")
    for name in [k for k in p if k.startswith(door)]:
        v, n, uv, m = p[name]
        if name.startswith("Keyhole") and v[:, :, 0].mean() < 73.5:
            continue
        if v[:, :, 1].mean() < mid:
            del p[name]
        else:
            q = [1, -1, 1]
            p[name + "_too"] = [(v * q + [0, 2 * mid, 0])[:, ::-1], (n * q)[:, ::-1], uv[:, ::-1], m]
    print("  middle", mid, len(p))
    for name, (v, n, uv, m) in p.items():
        if name.startswith(skip):
            continue
        if m == "Metal_Finish_Mat" and name.startswith("Hood"):
            car.add(v, n, paint)
            continue
        if m == "Metal_Finish_Mat":
            v, n, g = sort(v, n, uv, lambda u: at(c, u), 0.006)
            for q, l in enumerate((paint, shiny)):
                car.add(v[g == q], n[g == q], l)
            continue
        l = kinds[m]
        if m == "Tires_Wood_Mat" and not name.startswith("Tire"):
            l = look(WOOD)
        if m == "Chrome_Material" and name.startswith(("Rim", "Outer_Rims")):
            l = wheel
        if name.startswith("Mirror."):
            l = look(MIRROR, SILVER, 0.02, 1)
        if name.startswith(inner):
            l = (*l[:6], True)
        if len(v) > 700 and not name.startswith(("Grill", "Headlight", "Bumper")):
            v, n = thin(v, n, max(500, len(v) * (0.22 if l[6] or l[5] in (PLASTIC, CHROME) else 0.4)))
        car.add(v, n, l)
    more = []
    for y in (1, -1):
        # a small scoop behind each window
        more += scoop(np.array([-0.80, y * 0.915, 0.905]), y)
    car.save("mustang", 0, 4.76, [board(-2.34, 0.5)], see=True, drop=0.035, stripe=(0.36, 0.0, 0.7, look(STRIPE, (0.012, 0.012, 0.012), 0.6), 0.72), extra=more, nose=nose69)


if __name__ == "__main__":
    ALL = {"cobra": cobra, "camaro": camaro, "corvette": corvette, "mustang": mustang}
    for k in sys.argv[2:] or ALL:
        ALL[k]()
