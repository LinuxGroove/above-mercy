"""Prepare Poly Haven (CC0) photo-scanned rocks for Above Mercy.

Run headless (Blender 4.x/5.x), one model per invocation:
  blender -b --factory-startup --python tools/bake/cliffs_prepare.py -- <id> <raw_dir> <out_dir>
  raw_dir/<id>/<id>.gltf is the 4k glTF download from Poly Haven (highest-detail mesh).
Writes <out_dir>/<id>/{<id>.npz, <id>_bake_nor.png (if baked), info.json}.
tools/bake/cliffs_finish.py then makes the JPEG maps (2048 col/nor, 1024 arm).

Conventions of the output: metres, Z up, +Y is the way the visible face looks.
  boulder: origin at the middle of the base (x,y bbox centre, z = bbox min)
  cliff:   origin at the middle of the back (x bbox centre, y = bbox min after
           turning the face to +Y, z bbox centre)
Triangle targets: cliffs 40k/10k/2.5k, boulders 12k/3k/700. The biggest version
is made from the original by decimation (UV-seam preserving); if the original is
>1.5x denser its detail + its normal map are baked into a tangent-space
OpenGL normal map on that version's UVs. Lighter versions are decimated from it.
"""
import bpy, bmesh, sys, os, json, math
import numpy as np
from mathutils import Vector, Matrix

# id -> kind. Poly Haven CC0 models picked from the contact sheet.
MODELS = {
    'namaqualand_cliff_02': 'cliff', 'namaqualand_cliff_01': 'cliff',
    'rock_face_01': 'cliff', 'mountainside': 'cliff', 'rock_face_02': 'cliff',
    'boulder_01': 'boulder', 'namaqualand_boulder_02': 'boulder',
    'namaqualand_boulder_03': 'boulder', 'namaqualand_boulder_04': 'boulder',
    'namaqualand_boulder_06': 'boulder',
}
TARGETS = {'cliff': (40000, 10000, 2500), 'boulder': (12000, 3000, 700)}
BAKE_RES = 2048
LOOSE_FRACTION = 0.005      # drop loose parts smaller than this share of triangles
DENSE_FACTOR = 1.5          # bake when original has > this x the biggest target

id_, raw, out = sys.argv[sys.argv.index('--')+1:][:3]
kind = MODELS[id_]
odir = f'{out}/{id_}'; os.makedirs(odir, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.unit_settings.system = 'METRIC'
bpy.ops.import_scene.gltf(filepath=f'{raw}/{id_}/{id_}.gltf', import_shading='NORMALS', merge_vertices=True)
objs = [o for o in sc.objects if o.type == 'MESH']
for o in sc.objects: o.select_set(o.type == 'MESH')
bpy.context.view_layer.objects.active = objs[0]
for o in objs: o.parent = None; 
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
if len(objs) > 1: bpy.ops.object.join()
high = bpy.context.view_layer.objects.active
high.name = 'high'
orig_tris = sum(len(p.vertices) - 2 for p in high.data.polygons)

# --- remove loose bits (small disconnected pieces) ---
bm = bmesh.new(); bm.from_mesh(high.data)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
bm.faces.ensure_lookup_table()
seen = set(); comps = []
for f in bm.faces:
    if f.index in seen: continue
    stack = [f]; seen.add(f.index); comp = [f]
    while stack:
        cur = stack.pop()
        for e in cur.edges:
            for n in e.link_faces:
                if n.index not in seen: seen.add(n.index); stack.append(n); comp.append(n)
    comps.append(comp)
tot = sum(len(c) for c in comps)
drop = [f for c in comps if len(c) < LOOSE_FRACTION * tot for f in c]
bmesh.ops.delete(bm, geom=drop, context='FACES')
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
bmesh.ops.triangulate(bm, faces=bm.faces)
bm.to_mesh(high.data); bm.free()
removed = len(drop)

# --- orientation / origin ---
rot_z = 0.0
def arr_verts(o):
    a = np.empty(len(o.data.vertices) * 3, np.float32); o.data.vertices.foreach_get('co', a); return a.reshape(-1, 3)
if kind == 'cliff':
    # visible face = area-weighted mean horizontal normal -> turn to +Y
    pn = np.empty(len(high.data.polygons) * 3, np.float32); high.data.polygons.foreach_get('normal', pn); pn = pn.reshape(-1, 3)
    pa = np.empty(len(high.data.polygons), np.float32); high.data.polygons.foreach_get('area', pa)
    m = (pn * pa[:, None]).sum(0); ang = math.atan2(m[1], m[0])   # direction the face looks
    rot = Matrix.Rotation(math.pi / 2 - ang, 4, 'Z'); rot_z = math.pi / 2 - ang
    high.data.transform(rot)
v = arr_verts(high); mn, mx = v.min(0), v.max(0)
if kind == 'boulder': origin = Vector(((mn[0]+mx[0])/2, (mn[1]+mx[1])/2, mn[2]))
else: origin = Vector(((mn[0]+mx[0])/2, mn[1], (mn[2]+mx[2])/2))
high.data.transform(Matrix.Translation(-origin))
high.data.update()
v = arr_verts(high); dim = v.max(0) - v.min(0)

# --- biggest version ---
t0, t1, t2 = TARGETS[kind]
def copy_obj(src, name):
    o = src.copy(); o.data = src.data.copy(); o.name = name; sc.collection.objects.link(o); return o
def decimate(o, target):
    n = sum(len(p.vertices) - 2 for p in o.data.polygons)
    if n <= target * 1.05: return
    md = o.modifiers.new('d', 'DECIMATE'); md.decimate_type = 'COLLAPSE'
    md.ratio = target / n; md.delimit = {'UV'}; md.use_collapse_triangulate = True
    bpy.context.view_layer.objects.active = o
    for x in sc.objects: x.select_set(x is o)
    bpy.ops.object.modifier_apply(modifier='d')
    # one more nudge if the seam constraint left us well above target
    n2 = sum(len(p.vertices) - 2 for p in o.data.polygons)
    if n2 > target * 1.2:
        md = o.modifiers.new('d', 'DECIMATE'); md.decimate_type = 'COLLAPSE'; md.ratio = max(0.05, target / n2 * 0.97)
        md.delimit = set(); md.use_collapse_triangulate = True; bpy.ops.object.modifier_apply(modifier='d')
def tri(o): return sum(len(p.vertices) - 2 for p in o.data.polygons)
# stage by stage so very dense meshes stay stable
lod0 = copy_obj(high, 'lod0')
while tri(lod0) > t0 * 4 and tri(lod0) > 200000: decimate(lod0, int(tri(lod0) / 3))
decimate(lod0, t0)
for p in lod0.data.polygons: p.use_smooth = True
lod1 = copy_obj(lod0, 'lod1'); decimate(lod1, t1)
lod2 = copy_obj(lod1, 'lod2'); decimate(lod2, t2)
for o in (lod1, lod2):
    for p in o.data.polygons: p.use_smooth = True

# --- bake detail + the model's own normal map onto lod0's UVs ---
baked = orig_tris > DENSE_FACTOR * t0
if baked:
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 4
    sc.render.bake.use_selected_to_active = True
    sc.render.bake.margin = 16; sc.render.bake.margin_type = 'EXTEND'
    ext = max(dim) * 0.004
    sc.render.bake.cage_extrusion = ext
    sc.render.bake.max_ray_distance = max(dim) * 0.02
    sc.render.bake.normal_space = 'TANGENT'
    sc.render.bake.normal_r, sc.render.bake.normal_g, sc.render.bake.normal_b = 'POS_X', 'POS_Y', 'POS_Z'  # OpenGL (+Y)
    img = bpy.data.images.new('bake', BAKE_RES, BAKE_RES, alpha=False)
    img.colorspace_settings.name = 'Non-Color'
    img.generated_color = (0.5, 0.5, 1.0, 1.0)
    mat = bpy.data.materials.new('bakemat'); mat.use_nodes = True
    tex = mat.node_tree.nodes.new('ShaderNodeTexImage'); tex.image = img
    mat.node_tree.nodes.active = tex
    lod0.data.materials.clear(); lod0.data.materials.append(mat)
    for x in sc.objects: x.select_set(x is high)
    lod0.select_set(True); bpy.context.view_layer.objects.active = lod0
    # high's material must keep its normal map; make sure it exists
    bpy.ops.object.bake(type='NORMAL')
    img.filepath_raw = f'{odir}/{id_}_bake_nor.png'; img.file_format = 'PNG'; img.save()

# --- export npz (corners split where UVs or normals split) ---
def export(o):
    me = o.data
    me.calc_loop_triangles()
    nl = len(me.loops)
    vi = np.empty(nl, np.int32); me.loops.foreach_get('vertex_index', vi)
    uvl = me.uv_layers.active
    uv = np.empty(nl * 2, np.float32); uvl.data.foreach_get('uv', uv); uv = uv.reshape(-1, 2)
    nrm = np.array([c.vector for c in me.corner_normals], np.float32).reshape(-1, 3)
    co = arr_verts(o)
    key = np.concatenate([vi[:, None].astype(np.float64), np.round(uv, 6), np.round(nrm, 5)], 1)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    inv = inv.reshape(-1)
    p = co[vi[first]].astype(np.float32); u = uv[first].astype(np.float32)
    n = nrm[first]; n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    lt = np.empty(len(me.loop_triangles) * 3, np.int32); me.loop_triangles.foreach_get('loops', lt)
    f = inv[lt].reshape(-1, 3).astype(np.int32)
    return p, u, n.astype(np.float32), f
arrays = {}
counts = []
for i, o in enumerate((lod0, lod1, lod2)):
    p, u, n, f = export(o)
    arrays[f'p{i}'], arrays[f'uv{i}'], arrays[f'n{i}'], arrays[f'f{i}'] = p, u, n, f
    counts.append(int(len(f)))
np.savez_compressed(f'{odir}/{id_}.npz', **arrays)
info = dict(id=id_, kind=kind, orig_tris=int(orig_tris), removed_loose_tris=int(removed), tris=counts,
            dim=[float(x) for x in dim], baked=bool(baked), rot_z=rot_z, origin=[float(x) for x in origin], corners=[int(len(arrays[f'p{i}'])) for i in range(3)])
json.dump(info, open(f'{odir}/info.json', 'w'))
print('INFO', json.dumps(info))
