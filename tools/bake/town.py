"""The town of Mercy out of the Blender scene, as plain triangles: what each
is made of, and which piece it goes with when the water comes."""
import os
import pickle
import sys

sys.path.insert(0, "/root/dam")
import S
from S import *
import bmesh

import town_scene as T
from awnings import close_ends
from tri import cut

# what the shaders do with a surface (town.wesl has the same numbers)
PLAIN, BRICK, PAINTED, PLASTER, BOARDS, SHINGLE, WINDOW, GLASS, SHOPFRONT, ROAD, GRASS, WALK = range(12)
# kind, colour, roughness
LOOK = {
    "b0": (BRICK, (0.25, 0.085, 0.05), 0.88),
    "b1": (BRICK, (0.33, 0.15, 0.085), 0.88),
    "b2": (BRICK, (0.19, 0.075, 0.055), 0.88),
    "b3": (BRICK, (0.40, 0.28, 0.18), 0.88),
    "b4": (PAINTED, (0.62, 0.58, 0.50), 0.88),
    "b5": (PAINTED, (0.20, 0.30, 0.30), 0.88),
    "st": (PLASTER, (0.52, 0.47, 0.39), 0.85),
    "trim": (PLASTER, (0.72, 0.70, 0.66), 0.55),
    "s0": (BOARDS, (0.66, 0.64, 0.58), 0.6),
    "s1": (BOARDS, (0.42, 0.50, 0.50), 0.6),
    "s2": (BOARDS, (0.62, 0.52, 0.33), 0.6),
    "s3": (BOARDS, (0.36, 0.20, 0.16), 0.6),
    "s4": (BOARDS, (0.70, 0.70, 0.70), 0.6),
    "h0": (SHINGLE, (0.065, 0.058, 0.058), 0.9),
    "h1": (SHINGLE, (0.125, 0.075, 0.056), 0.9),
    "h2": (SHINGLE, (0.069, 0.081, 0.075), 0.9),
    "glassFalse": (WINDOW, (0.018, 0.022, 0.026), 0.05),
    "carglass": (GLASS, (0.012, 0.014, 0.016), 0.06),
    "warm": (SHOPFRONT, (0.05, 0.04, 0.03), 0.4),
    "road": (ROAD, (0.052, 0.051, 0.050), 0.75),
    "grass": (GRASS, (0.075, 0.082, 0.028), 0.95),
    "walk": (WALK, (0.42, 0.40, 0.36), 0.85),
}
PAINT = [(0.10, 0.02, 0.015), (0.02, 0.04, 0.09), (0.45, 0.44, 0.42), (0.03, 0.03, 0.03), (0.30, 0.30, 0.31), (0.03, 0.07, 0.045), (0.42, 0.30, 0.10)]
for i, c in enumerate(PAINT):
    LOOK[f"paint{i}"] = (PLAIN, c, 0.32)

# the ground falls away more gently here than in the pictures, so the river
# stays below it
T.gz = lambda x: -0.004 * np.asarray(x, float) - 0.6
S.reset()

# a piece is what goes together when it goes: a shop with all that's on it, a
# house, a car. Each has a name for what sort of thing it is.
piece = {}
kinds = ["ground"]


def whole(sort, make):
    def made(*a, **k):
        had = set(bpy.data.objects)
        out = make(*a, **k)
        new = [o for o in bpy.data.objects if o not in had]
        kinds.append(sort)
        for o in new:
            piece[o.name_full] = len(kinds) - 1
        return out

    return made


T.shop = whole("shop", T.shop)
trees = []
# the game has its own cars too (cars.py): which piece each is, and where
cars = []
plain_put = T.put


def put(M, *a, **k):
    o = plain_put(M, *a, **k)
    if M.name.startswith("tree"):
        trees.append((int((M.name.split(".") + ["0"])[1]), np.array(o.matrix_world)))
        bpy.data.objects.remove(o)
        return None
    if M.name.startswith("street/planter"):
        trees.append((4, np.array(o.matrix_world) @ np.diag([1, 1, 1, 1.0])))
    sort = "house" if M.name.startswith("house") else M.name.split("/")[0]
    if sort in ("house", "vehicles", "street", "landmark"):
        kinds.append(sort)
        if sort == "vehicles":
            cars.append((len(kinds) - 1, np.array(o.matrix_world)))
            bpy.data.objects.remove(o)
            return None
        piece[o.name_full] = len(kinds) - 1
    return o


T.put = put
# the kit's shop doors are plain slabs and its planters hold two green balls:
# a shop's door has glass in it, and trees.py grows what's in the planters
plain_kit = T.K
DOORS = [(0.030, 0.075, 0.050), (0.115, 0.020, 0.016), (0.020, 0.035, 0.080), (0.045, 0.028, 0.018), (0.38, 0.35, 0.28), (0.030, 0.030, 0.032), (0.10, 0.17, 0.16)]
fitted = {}


def kit(path, wall=None, gl=True):
    M = plain_kit(path, wall, gl)
    if path not in ("facade/door.glb", "street/planter.glb"):
        return M
    key = (path, wall.name if wall else None)
    if key in fitted:
        return fitted[key]
    M = M.copy()
    b = bmesh.new()
    b.from_mesh(M)
    if path == "street/planter.glb":
        bmesh.ops.delete(b, geom=[f for f in b.faces if min(v.co.z for v in f.verts) > 0.44 and max(v.co.z for v in f.verts) > 0.58], context="FACES")
        b.to_mesh(M)
    else:
        # everything that was the leaf goes, and the light over it is a pane
        gone = lambda f: abs(f.calc_center_median().x) < 0.501 and all(0.18 < v.co.y < 0.276 and 0.14 < v.co.z < 2.151 for v in f.verts)
        bmesh.ops.delete(b, geom=[f for f in b.faces if gone(f)], context="FACES")
        b.to_mesh(M)
        for i, x in enumerate(M.materials):
            if x and x.name.startswith("warm"):
                M.materials[i] = T.MG
        k = len(M.materials)
        paint = T.pbr("leaf" + str(len(fitted)), DOORS[len(fitted) % len(DOORS)], 0.42)
        brass = T.pbr("pull", (0.42, 0.27, 0.09), 0.3)
        for x in (paint, T.MG, brass):
            M.materials.append(x)
        V, F, mi = [], [], []
        for x0, x1, y0, y1, z0, z1, m in (
            (-0.5, -0.37, 0.19, 0.25, 0.15, 2.15, 0), (0.37, 0.5, 0.19, 0.25, 0.15, 2.15, 0), (-0.37, 0.37, 0.19, 0.25, 0.15, 0.46, 0), (-0.37, 0.37, 0.19, 0.25, 2.04, 2.15, 0),
            (-0.37, 0.37, 0.196, 0.244, 0.93, 0.98, 0), (-0.37, 0.37, 0.215, 0.225, 0.46, 2.04, 1),
            (-0.34, 0.34, 0.184, 0.19, 0.18, 0.31, 2), (0.41, 0.44, 0.135, 0.155, 0.84, 1.16, 2), (0.41, 0.44, 0.155, 0.19, 0.85, 0.87, 2), (0.41, 0.44, 0.155, 0.19, 1.13, 1.15, 2),
        ):
            n = len(V)
            V += [(a, c, d) for a in (x0, x1) for c in (y0, y1) for d in (z0, z1)]
            F += [[n + q for q in f] for f in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (1, 5, 7, 3), (0, 2, 6, 4))]
            mi += [k + m] * 6
        q = bpy.data.meshes.new("leaf")
        q.from_pydata(V, [], F)
        for x in M.materials:
            q.materials.append(x)
        q.polygons.foreach_set("material_index", mi)
        b.from_mesh(q)
        b.to_mesh(M)
    fitted[key] = M
    return M


T.K = kit
# the game grows its own trees (trees.py); only where they stand matters here
_seen = [0]


def tree(*a, **k):
    m = bpy.data.meshes.new("tree." + str(_seen[0]))
    _seen[0] += 1
    return m


T.tree = tree
make_sign = T.sign


def sign(*a, **k):
    o = make_sign(*a, **k)
    o.data.resolution_u = 3
    return o


T.sign = sign
T.build()
bpy.context.view_layer.update()


def shade(m):
    """A material's kind, colour, roughness, metal, glow and picture."""
    name = m.name.split(".")[0] if m else ""
    if name in LOOK:
        k, c, r = LOOK[name]
        return k, c, r, 0.0, 0.0, None
    c, r, me, g, im = (0.5, 0.5, 0.5), 0.6, 0.0, 0.0, None
    if m and m.node_tree:
        for n in m.node_tree.nodes:
            if n.type == "BSDF_PRINCIPLED":
                c = tuple(n.inputs["Base Color"].default_value)[:3]
                r, me = n.inputs["Roughness"].default_value, n.inputs["Metallic"].default_value
                g = n.inputs["Emission Strength"].default_value
            if n.type == "TEX_IMAGE" and n.image:
                w, h = n.image.size
                p = np.empty(w * h * 4, np.float32)
                n.image.pixels.foreach_get(p)
                p = p.reshape(h, w, 4)[:, :, :3]
                im = np.where(p <= 0.04045, p / 12.92, ((p + 0.055) / 1.055) ** 2.4)
    return PLAIN, c, r, me, g, im


looks = {}
dg = bpy.context.evaluated_depsgraph_get()
rng = np.random.default_rng(4)
out = []
for o in bpy.data.objects:
    if o.type not in ("MESH", "CURVE", "FONT"):
        continue
    e = o.evaluated_get(dg)
    m = e.to_mesh()
    m.calc_loop_triangles()
    n = len(m.loop_triangles)
    if not n:
        continue

    def get(src, what, size, kind):
        a = np.empty(len(src) * size, kind)
        src.foreach_get(what, a)
        return a.reshape(-1, size) if size > 1 else a

    li = get(m.loop_triangles, "loops", 3, np.int32)
    vi = get(m.loop_triangles, "vertices", 3, np.int32)
    mi = get(m.loop_triangles, "material_index", 1, np.int32)
    M = np.array(o.matrix_world)
    v = get(m.vertices, "co", 3, np.float32)[vi] @ M[:3, :3].T + M[:3, 3]
    nr = get(m.corner_normals, "vector", 3, np.float32)[li] @ np.linalg.inv(M[:3, :3])
    nr /= np.linalg.norm(nr, axis=2, keepdims=True) + 1e-12
    uv = get(m.uv_layers[0].data, "uv", 2, np.float32)[li] if m.uv_layers else np.zeros((n, 3, 2))
    mats = list(m.materials) or [None]
    C = np.zeros((n, 8), np.float32)  # colour, roughness, metal, glow, kind, dice
    dice = rng.random()
    for k, x in enumerate(mats):
        g = mi == k
        if not g.any():
            continue
        key = x.name if x else ""
        if key not in looks:
            looks[key] = shade(x)
        kd, c, r, me, gl, im = looks[key]
        C[g, :3] = c
        if im is not None:
            q = uv[g].mean(1) % 1
            C[g, :3] = im[(q[:, 1] * im.shape[0]).astype(int), (q[:, 0] * im.shape[1]).astype(int)]
        C[g, 3:] = r, me, gl, kd, dice
    base = o.name.split(".")[0]
    longest = {"ground": 9.0, "groundS": 9.0, "road": 2.5, "walk": 2.0, "cross": 2.5, "t": 9.0, "w": 99.0, "banner": 1.0, "body": 2.4, "roof": 3.0, "par": 2.2, "parb": 2.2, "sb": 3.0, "curb": 4.0}.get(base, 2.4 if o.data.name.startswith("house") else 3.7)
    # the corners' own facings ride along with the cutting, then what it's made of
    big = np.linalg.norm(v - np.roll(v, -1, 1), axis=2).max(1) > longest
    parts = [(v[~big], nr[~big], C[~big])]
    for k in np.unique(C[big], axis=0) if big.any() else []:
        g = big & (C == k).all(1)
        a, b = cut(v[g], nr[g], longest)
        parts.append((a, b, np.tile(k, (len(a), 1))))
    v, nr, C = [np.concatenate(q) for q in zip(*parts)]
    out.append((base, piece.get(o.name_full, 0), v.astype(np.float32), nr.astype(np.float32), C))
    e.to_mesh_clear()
close_ends(out)
pickle.dump((out, kinds, trees, cars), open(sys.argv[1], "wb"), 4)
from collections import Counter

c = Counter()
for b, _, v, _, _ in out:
    c[b] += len(v)
print(c, sum(c.values()), "triangles", Counter(kinds), len(trees), "trees", len(cars), "cars")
