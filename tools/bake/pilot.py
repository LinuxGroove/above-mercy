"""The pilot out of the mockups' Blender file: one mesh, with everything its
materials do baked into three pictures (colour and roughness; the way it faces,
in its own space, and metal; glow and how open it is).
python pilot.py pilot_hover.blend OUT NAME [size]"""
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
root = bpy.data.objects["pilot_root"]
root.matrix_world.identity()
bpy.context.view_layer.update()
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
co = co.reshape(-1, 3)
v = np.concatenate([np.stack([-co[:, 0], co[:, 2], co[:, 1]], -1)[vi], np.stack([uv[0::2], 1 - uv[1::2]], -1)], 1).astype(np.float32)
u, inv = np.unique(v.view(np.int32), axis=0, return_inverse=True)
u, f = u.view(np.float32), inv.ravel()[li].astype("<u4")
print("corners", len(u), "faces", len(f) // 3, u[:, :3].min(0), u[:, :3].max(0))
raw = struct.pack("<II", len(u), len(f)) + u.tobytes() + f.tobytes()
open(f"{OUT}/{NAME}.pmesh", "wb").write(zstandard.ZstdCompressor(level=12).compress(raw))
say("done")
