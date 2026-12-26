"""The pilot out of the mockups' Blender file: one mesh, with everything its
materials do baked into three pictures (colour and roughness; the way it faces,
in its own space, and metal; glow and how open it is). The jetpack's moving
parts are kept apart, and some are made here: air brakes, fins and little side
jets. pilot_hover.npz beside the file says where the pack sits.
python pilot.py pilot_hover.blend OUT NAME [size]"""
import math
import os
import struct
import sys
import time

import bpy
import numpy as np
import zstandard

SRC, OUT, NAME = sys.argv[1:4]
SIZE = int(sys.argv[4]) if len(sys.argv) > 4 else 4096
t0 = time.time()
say = lambda *a: print(*a, round(time.time() - t0, 1), "s", flush=True)


def outward(me):
    """Turns each loose piece's faces to the side more of the open air is on:
    cloth isn't closed, so Blender can't tell its outside."""
    import bmesh
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    bm = bmesh.new()
    bm.from_mesh(me)
    tree = BVHTree.FromBMesh(bm)
    rng = np.random.default_rng(1)
    seen, turned = set(), 0
    for first in bm.faces:
        if first.index in seen:
            continue
        seen.add(first.index)
        piece, todo = [], [first]
        while todo:
            f = todo.pop()
            piece.append(f)
            for e in f.edges:
                for g in e.link_faces:
                    if g.index not in seen:
                        seen.add(g.index)
                        todo.append(g)
        some = piece if len(piece) <= 60 else [piece[i] for i in rng.choice(len(piece), 60, replace=False)]
        vote = 0.0
        for f in some:
            c, n, a = f.calc_center_median(), f.normal, f.calc_area()
            for side in (1, -1):
                for _ in range(3):
                    d = (n * side + Vector(rng.normal(size=3)).normalized() * 0.8).normalized()
                    hit = tree.ray_cast(c + n * side * 1e-4, d, 3.0)[0]
                    vote += side * a * (hit is None)
        if vote < 0:
            bmesh.ops.reverse_faces(bm, faces=piece)
            turned += len(piece)
    bm.to_mesh(me)
    bm.free()
    say("turned", turned)


bpy.ops.wm.open_mainfile(filepath=SRC)
# a font that isn't found is drawn as empty boxes, with no word said
lost = [f.filepath for f in bpy.data.fonts if f.filepath != "<builtin>" and not os.path.exists(bpy.path.abspath(f.filepath))]
assert not lost, f"{SRC} wants {lost}"
root = bpy.data.objects["pilot_root"]
root.matrix_world.identity()
bpy.context.view_layer.update()

# The parts, in the order the game knows them: the body, the head, and then for
# the right side and the left the inner fan and nozzle, the outer engine with
# its fan and nozzle, the air brake and the fin.
PARTS = ["body", "head"] + [f"{p}{s}" for p in ("fan", "nozzle", "outer", "outer_fan", "outer_nozzle", "brake", "fin") for s in "rl"]
seat = np.load(SRC.replace(".blend", ".npz"))
RT, BK, UP, AT = (np.array(seat[k], float) for k in ("rt", "bk", "up", "O"))
PACK = np.stack([RT, BK, UP], 1)
# middle, radius and length of the engines on one side, across, back and up
INNER, OUTER = ((0.275, 0.150, -0.03), 0.096, 0.60), ((0.455, 0.105, -0.13), 0.066, 0.42)
there = lambda p: PACK @ np.asarray(p, float) + AT


def made(name, v, f, mat, part, bevel=0.0):
    """A new piece of the pack, given in the pack's own directions."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(there(p)) for p in v], [], [tuple(int(i) for i in q) for q in f])
    me.materials.append(bpy.data.materials[mat])
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(35))
    if bevel:
        b = o.modifiers.new("b", "BEVEL")
        b.width, b.segments, b.limit_method, b.angle_limit, b.harden_normals = bevel, 2, "ANGLE", 0.6, True
    o["part"] = part
    return o


def curved(at, r0, r1, half, z0, z1, n=18):
    """A piece of a cylinder's wall about an upright line, middle to the back."""
    a = np.linspace(-half, half, n)
    v = [(at[0] + r * math.sin(t), at[1] + r * math.cos(t), at[2] + z) for z in (z0, z1) for r in (r0, r1) for t in a]
    q = lambda row, i: row * n + i
    f = []
    for i in range(n - 1):
        f += [(q(1, i), q(1, i + 1), q(3, i + 1), q(3, i)), (q(0, i + 1), q(0, i), q(2, i), q(2, i + 1)), (q(0, i), q(0, i + 1), q(1, i + 1), q(1, i)), (q(3, i), q(3, i + 1), q(2, i + 1), q(2, i))]
    return v, f + [(q(0, 0), q(1, 0), q(3, 0), q(2, 0)), (q(1, n - 1), q(0, n - 1), q(2, n - 1), q(3, n - 1))]


def rod(a, b, r0, r1, n=20):
    a, b = np.array(a, float), np.array(b, float)
    d = (b - a) / np.linalg.norm(b - a)
    e = np.cross(d, [0, 0, 1] if abs(d[2]) < 0.9 else [1, 0, 0])
    e /= np.linalg.norm(e)
    g = np.cross(d, e)
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    ring = lambda c, r: [tuple(c + r * (math.cos(k) * e + math.sin(k) * g)) for k in t]
    return ring(a, r0) + ring(b, r1), [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)] + [tuple(range(n))[::-1], tuple(range(n, 2 * n))]


def slab(pts, thick):
    """A flat shape across and up, given a thickness front to back."""
    k = len(pts)
    v = [(x, y + t, z) for t in (-thick / 2, thick / 2) for x, y, z in pts]
    return v, [tuple(range(k)), tuple(range(2 * k - 1, k - 1, -1))] + [(i, k + i, k + (i + 1) % k, (i + 1) % k) for i in range(k)]


HINGE = {}
# (the pilot's right is -x in Blender, which is +x in the game)
for s, side in ((-1, "r"), (1, "l")):
    (x, y, z), r, L = INNER
    at = (s * x, y, z)
    made("recess", *curved(at, r * 1.035, r * 1.042, 0.60, -0.112, 0.010), "rub", "body")
    made("brake", *curved(at, r * 1.055, r * 1.10, 0.62, -0.116, 0.014), "shell", "brake" + side, 0.0015)
    made("brake", *curved(at, r * 1.10, r * 1.107, 0.56, -0.110, -0.096), "org", "brake" + side)
    HINGE["brake" + side] = there((s * x, y + r * 1.08, z + 0.014))
    for k in (-1, 1):
        a = k * 0.40
        p = lambda q, h: (s * x + q * math.sin(a), y + q * math.cos(a), z + h)
        made("ram", *rod(p(r * 1.02, -0.02), p(r * 1.05, -0.09), 0.004, 0.004), "steel", "brake" + side)
    (x, y, z), r, L = OUTER
    e = s * (x + r * 1.03 + 0.006)
    HINGE["fin" + side] = there((e, y, z))
    out = lambda pts: [(e + s * a, y, z + h) for a, h in pts]
    made("fin", *slab(out([(0.004, 0.085), (0.115, -0.030), (0.115, -0.125), (0.004, -0.085)]), 0.008), "shell", "fin" + side, 0.0025)
    made("fin", *slab(out([(0.117, -0.032), (0.165, -0.082), (0.165, -0.147), (0.117, -0.126)]), 0.008), "org", "fin" + side, 0.0025)
    made("fin", *rod((e, y, z - 0.095), (e, y, z + 0.095), 0.0085, 0.0085), "steel", "fin" + side)
    # the side jets: back, front and out
    for d in ((0, 1, 0), (0, -1, 0)):
        a = np.array([s * x, y, z + 0.075]) + np.array(d) * r * 1.0
        made("puff", *rod(a, a + np.array(d) * 0.016, 0.014, 0.012), "dark", "outer" + side)
        made("puff", *rod(a + np.array(d) * 0.012, a + np.array(d) * 0.030, 0.006, 0.0105), "steel", "outer" + side)
for o in bpy.data.objects:
    # all nine lights of the grout gauge light up; the game says how many do
    if o.name in ("box.145", "box.146", "box.147"):
        o.data.materials.clear()
        o.data.materials.append(bpy.data.materials["ledg"])
bpy.context.view_layer.update()


def belongs(o, me):
    """Which part it is, and how each corner moves as the nozzles open."""
    p = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", p)
    p = p.reshape(-1, 3)
    flare = np.zeros_like(p)
    if "part" in o.keys():
        return PARTS.index(o["part"]), flare
    kind = o.name.split(".")[0]
    mat = me.materials[0].name.split(".")[0] if len(me.materials) else ""
    if kind in ("helm", "band") or o.name in ("lathe.081", "lathe.082", "box.151", "box.152", "box.153"):
        return 1, flare
    q = (p - AT) @ PACK
    lo, hi = q.min(0), q.max(0)
    c = (lo + hi) / 2
    side = "r" if c[0] < 0 else "l"
    s = -1 if c[0] < 0 else 1
    if kind not in ("lathe", "box", "tube", "txt") or c[1] < 0.0 or abs(c[0]) < 0.17:
        return 0, flare
    big = abs(c[0]) < 0.355
    (x, y, z), r, L = INNER if big else OUTER
    if big and np.hypot(q[:, 0] - s * x, q[:, 1] - y).max() > r * 1.25:
        return 0, flare
    h = L / 2
    name = "" if big else "outer_"
    if (mat == "steel" and kind == "box" and lo[2] > z + h - 0.16 and hi[2] < z + h) or (mat == "dark" and kind == "lathe" and hi[0] - lo[0] < r):
        return PARTS.index(name + "fan" + side), flare
    if mat in ("heat", "hot") or (mat == "steel" and kind == "box" and hi[2] < z - h * 0.35 and lo[2] > z - h):
        way = q[:, :2] - [s * x, y]
        far = np.linalg.norm(way, axis=1)
        if far.max() > r * 0.4:
            open_ = np.clip((z - h * 0.48 - q[:, 2]) / (h * 0.52), 0, 1)[:, None] * way / (r * 0.72)
            flare = (open_ @ PACK[:, :2].T * r * 0.20).astype(np.float32)
        return PARTS.index(name + "nozzle" + side), flare
    return (0 if big else PARTS.index("outer" + side)), flare


dg = bpy.context.evaluated_depsgraph_get()
new = []
for o in list(bpy.data.objects):
    if o.type not in ("MESH", "CURVE", "FONT"):
        continue
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    me.transform(o.matrix_world)
    while len(me.uv_layers):
        me.uv_layers.remove(me.uv_layers[0])
    q = bpy.data.objects.new("p", me)
    part, flare = belongs(o, me)
    me.attributes.new("part", "INT", "POINT").data.foreach_set("value", np.full(len(me.vertices), part, np.int32))
    me.attributes.new("flare", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", flare.ravel())
    # generated texture places go by each part's own box, so keep them
    new.append((q, o))
for q, o in new:
    bpy.context.scene.collection.objects.link(q)
for q, o in new:
    bpy.data.objects.remove(o)
bpy.ops.object.select_all(action="DESELECT")
for q, _ in new:
    q.select_set(True)
bpy.context.view_layer.objects.active = new[0][0]
bpy.ops.object.join()
ob = bpy.context.view_layer.objects.active
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.mesh.normals_make_consistent(inside=False)
bpy.ops.mesh.quads_convert_to_tris()
bpy.ops.object.mode_set(mode="OBJECT")
outward(ob.data)
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.0008, area_weight=0.0)
bpy.ops.object.mode_set(mode="OBJECT")
say("one mesh", len(ob.data.polygons))
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.use_denoising = False
sc.render.bake.margin = 6
mats = [s.material for s in ob.material_slots]


def bake(name, kind, samples, emit=None, size=SIZE):
    """`emit` names an input to bake in place of the light."""
    im = bpy.data.images.new(name, size, size, float_buffer=True)
    im.colorspace_settings.name = "Non-Color"
    undo = []
    done = set()
    for m in mats:
        if m.name in done:
            continue
        done.add(m.name)
        t = m.node_tree
        n = t.nodes.new("ShaderNodeTexImage")
        n.image = im
        t.nodes.active = n
        undo.append((t, [n], None))
        if emit:
            out = next(x for x in t.nodes if x.type == "OUTPUT_MATERIAL")
            was = out.inputs["Surface"].links[0].from_socket
            b = was.node
            e = t.nodes.new("ShaderNodeEmission")
            glows = b.type == "EMISSION"
            src = None
            if emit == "Glow":
                if glows:
                    s = b.inputs["Strength"]
                    e.inputs["Strength"].default_value = s.default_value
                    src = b.inputs["Color"]
                else:
                    e.inputs["Strength"].default_value = 0
            elif glows:
                e.inputs["Color"].default_value = (0, 0, 0, 1)
            else:
                src = b.inputs[emit]
            if src is not None:
                if src.links:
                    t.links.new(src.links[0].from_socket, e.inputs["Color"])
                else:
                    v = src.default_value
                    e.inputs["Color"].default_value = tuple(v) if hasattr(v, "__len__") else (v, v, v, 1)
            t.links.new(e.outputs[0], out.inputs["Surface"])
            undo[-1] = (t, [n, e], (was, out.inputs["Surface"]))
    sc.cycles.samples = samples
    kw = dict(normal_space="OBJECT") if kind == "NORMAL" else {}
    bpy.ops.object.bake(type=kind, **kw)
    a = np.empty(size * size * 4, np.float32)
    im.pixels.foreach_get(a)
    for t, ns, back in undo:
        if back:
            t.links.new(*back)
        for n in ns:
            t.nodes.remove(n)
    bpy.data.images.remove(im)
    say(name)
    return a.reshape(size, size, 4)[::-1, :, :3]


from PIL import Image

b8 = lambda a: (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)
save = lambda n, a: Image.fromarray(b8(a)).save(f"{OUT}/{NAME}_{n}.png")
col, rough = bake("color", "EMIT", 1, "Base Color"), bake("rough", "EMIT", 1, "Roughness")
save("color", np.concatenate([np.sqrt(np.clip(col, 0, 1)), rough[..., :1]], -1))
# (x, y, z) up z here; the game's up is y and the pilot looks down -z
nor, metal = bake("normal", "NORMAL", 1) * 2 - 1, bake("metal", "EMIT", 1, "Metallic")
save("shape", np.concatenate([np.stack([-nor[..., 0], nor[..., 2], nor[..., 1]], -1) * 0.5 + 0.5, metal[..., :1]], -1))
glow, ao = bake("glow", "EMIT", 1, "Glow", SIZE // 4), bake("open", "AO", 24, None, SIZE // 4)
save("glow", np.concatenate([np.sqrt(np.clip(glow / 16, 0, 1)), ao[..., :1]], -1))
me = ob.data
me.calc_loop_triangles()
n = len(me.loops)
vi, uv, li = np.empty(n, np.int32), np.empty(n * 2, np.float32), np.empty(len(me.loop_triangles) * 3, np.int32)
me.loops.foreach_get("vertex_index", vi)
me.uv_layers[0].data.foreach_get("uv", uv)
me.loop_triangles.foreach_get("loops", li)
co = np.empty(len(me.vertices) * 3, np.float32)
me.vertices.foreach_get("co", co)
flare = np.empty(len(me.vertices) * 3, np.float32)
me.attributes["flare"].data.foreach_get("vector", flare)
part = np.empty(len(me.vertices), np.int32)
me.attributes["part"].data.foreach_get("value", part)
game = lambda p: np.stack([-p[..., 0], p[..., 2], p[..., 1]], -1)
v = np.concatenate([game(co.reshape(-1, 3))[vi], np.stack([uv[0::2], 1 - uv[1::2]], -1), game(flare.reshape(-1, 3))[vi]], 1).astype(np.float32)
part = part[vi]
tri = li.reshape(-1, 3)
raw = [struct.pack("<I", len(PARTS))]
for k, name in enumerate(PARTS):
    # what it turns about: a point, and which way up the pack is
    s = -1 if name.endswith("r") else 1
    if name in ("body", "head"):
        at = np.array([0, 0.02, 1.585]) if name == "head" else np.zeros(3)
    elif name in HINGE:
        at = HINGE[name]
    elif name.startswith("outer") and "_" not in name:
        at = there((s * INNER[0][0], *INNER[0][1:]))
    else:
        (x, y, z), r, L = OUTER if name.startswith("outer") else INNER
        at = there((s * x, y, z - (L * 0.24 if "nozzle" in name else 0)))
    mine = tri[part[tri[:, 0]] == k]
    u, inv = np.unique(v[mine.ravel()].view(np.int32), axis=0, return_inverse=True)
    raw.append(struct.pack("<6fII", *game(at), *game(UP), len(u), len(mine) * 3) + u.tobytes() + inv.ravel().astype("<u4").tobytes())
    u = u.view(np.float32)
    print(name, "corners", len(u), "faces", len(mine), u[:, :3].min(0).round(2) if len(u) else "", u[:, :3].max(0).round(2) if len(u) else "", "about", game(at).round(3), flush=True)
open(f"{OUT}/{NAME}.pmesh", "wb").write(zstandard.ZstdCompressor(level=12).compress(b"".join(raw)))
say("done")
