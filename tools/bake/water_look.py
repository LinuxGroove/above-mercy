"""Pictures of torn water for the spray to be made of, taken of what
water_sim.py simulated: how much of it covers (red), how bright it is under
the sky alone (green) and in the sun (blue). Down the picture is the way it
falls. The first twenty go from whole to torn, two of each; the rest are loose
drops.

    blender -b --python-exit-code 1 -P water_look.py -- WORK/water OUT [SAMPLES]"""
import glob
import os
import sys

import bpy
import numpy as np

ARGS = sys.argv[sys.argv.index("--") + 1 :]
SRC, OUT = os.path.abspath(ARGS[0]), os.path.abspath(ARGS[1])
SAMPLES = int(ARGS[2]) if len(ARGS) > 2 else 96
W, H = 256, 512
WIDE = 1.15
rng = np.random.default_rng(3)
files = sorted(glob.glob(SRC + "/[0-9][0-9].npz"))
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
c = scene.cycles
c.samples, c.use_denoising, c.max_bounces, c.transmission_bounces = SAMPLES, False, 10, 8
c.film_transparent_glass = True
c.caustics_reflective = c.caustics_refractive = True
r = scene.render
r.film_transparent, r.resolution_x, r.resolution_y, r.resolution_percentage = True, W * 2, H * 2, 100
r.image_settings.file_format, r.image_settings.color_depth, r.image_settings.color_mode = "OPEN_EXR", "32", "RGBA"
scene.view_settings.view_transform = "Raw" if "Raw" in [i.identifier for i in type(scene.view_settings).bl_rna.properties["view_transform"].enum_items] else "Standard"

# clear water with a lot of air beaten into it
mat = bpy.data.materials.new("water")
mat.use_nodes = True
t = mat.node_tree
t.nodes.clear()
new = t.nodes.new
out, mix, clear, white, thin, both, noise, ramp = [new("ShaderNode" + k) for k in ("OutputMaterial", "MixShader", "BsdfGlass", "BsdfDiffuse", "BsdfTranslucent", "MixShader", "TexNoise", "MapRange")]
clear.inputs["IOR"].default_value, clear.inputs["Roughness"].default_value = 1.33, 0.03
for n in (white, thin):
    n.inputs["Color"].default_value = (0.93, 0.95, 0.96, 1)
both.inputs[0].default_value = 0.45
noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = 7.0, 5.0
ramp.inputs["From Min"].default_value, ramp.inputs["From Max"].default_value = 0.36, 0.60
ramp.inputs["To Min"].default_value, ramp.inputs["To Max"].default_value = 0.20, 0.92
link = t.links.new
link(noise.outputs[0], ramp.inputs["Value"])
link(ramp.outputs[0], mix.inputs[0])
link(white.outputs[0], both.inputs[1])
link(thin.outputs[0], both.inputs[2])
link(clear.outputs[0], mix.inputs[1])
link(both.outputs[0], mix.inputs[2])
link(mix.outputs[0], out.inputs["Surface"])

# the sky: bright over, dim under
world = bpy.data.worlds.new("sky")
scene.world = world
world.use_nodes = True
w = world.node_tree
back = next(n for n in w.nodes if n.type == "BACKGROUND")
where, apart, fade = [w.nodes.new("ShaderNode" + k) for k in ("TexCoord", "SeparateXYZ", "MapRange")]
fade.inputs["From Min"].default_value, fade.inputs["From Max"].default_value = -0.7, 0.8
fade.inputs["To Min"].default_value, fade.inputs["To Max"].default_value = 0.12, 1.0
w.links.new(where.outputs["Generated"], apart.inputs[0])
w.links.new(apart.outputs["Z"], fade.inputs["Value"])
w.links.new(fade.outputs[0], back.inputs["Color"])

lamp = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
lamp.data.angle = 0.03
scene.collection.objects.link(lamp)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
cam.data.type, cam.data.ortho_scale = "ORTHO", WIDE * 2
scene.collection.objects.link(cam)
scene.camera = cam


def aim(o, a, up):
    from mathutils import Vector

    o.rotation_euler = Vector((np.cos(a) * np.cos(up), np.sin(a) * np.cos(up), np.sin(up))).to_track_quat("Z", "Y").to_euler()


def shoot():
    f = bpy.app.tempdir + "/water.exr"
    r.filepath = f
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(f)
    a = np.zeros(W * H * 16, np.float32)
    im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    return a.reshape(H * 2, W * 2, 4)[::-1]


def smear(a, s):
    """The shutter, down the picture only."""
    k = np.exp(-0.5 * (np.arange(-s * 3, s * 3 + 1) / s) ** 2)
    p = np.pad(a, ((s * 3, s * 3), (0, 0), (0, 0)))
    return sum(p[i : i + len(a)] * v for i, v in enumerate(k / k.sum()))


# Each picture is a crowd of torn water rather than one piece: small copies of
# the simulation, from about the same moment, strung down a rope that wanders.
# How far along they are, how many, how small, and how far they stray.
jobs = [(t, int(16 + 26 * t), 0.16 - 0.07 * t, 0.07 + 0.15 * t) for _ in range(2) for t in np.linspace(0.1, 0.8, 10)]
jobs += [(1.0, n, z, 0.27) for n, z in ((5, 0.09), (8, 0.08), (12, 0.07), (16, 0.065), (22, 0.06), (30, 0.055))]
water = []
for f in files:
    q = np.load(f)
    mesh = bpy.data.meshes.new("water")
    mesh.from_pydata(q["p"] - np.median(q["p"], 0), [], q["f"])
    mesh.shade_smooth()
    mesh.materials.append(mat)
    water.append(mesh)
bpy.ops.mesh.primitive_ico_sphere_add(radius=1, subdivisions=2)
ball = bpy.context.object.data
bpy.data.objects.remove(bpy.context.object)
ball.shade_smooth()
ball.materials.append(mat)
aim(cam, 0, 0)
cam.location = (6, 0, 0)
aim(lamp, 0.9, 0.75)
X, Y = np.meshgrid(np.linspace(-1, 1, W * 2), np.linspace(-1, 1, H * 2))
edge = np.clip((1 - np.abs(X) ** 3) * 3, 0, 1) * np.clip((1 - Y**4) * 3, 0, 1)
layers = []
for n, (when, many, small, stray) in enumerate(jobs):
    made = []

    def put(mesh, at, turn, scale):
        o = bpy.data.objects.new("bit", mesh)
        o.location, o.rotation_euler, o.scale = at, turn, scale
        scene.collection.objects.link(o)
        made.append(o)

    bend, lean = rng.uniform(0, 6.3, 2), rng.normal(0, 0.10)
    rope = lambda z: lean * z + 0.10 * np.sin(1.9 * z + bend[0]) + 0.05 * np.sin(4.3 * z + bend[1])
    tall = 1.7
    while len(made) < many:
        size = small * np.exp(rng.normal(0, 0.30))
        z = rng.uniform(-1, 1) * (WIDE - 1.3 * size)
        y = rope(z) + stray * rng.standard_t(4)
        # nothing is cut off by the picture's side
        if abs(y) > WIDE / 2 - 0.9 * size:
            continue
        k = int(np.clip(round((when + rng.normal(0, 0.08)) * (len(water) - 1)), 0, len(water) - 1))
        flip = 1 if rng.random() < 0.5 else -1
        put(water[k], (rng.normal(0, 0.12), y, z), (rng.normal(0, 0.12), rng.normal(0, 0.12), rng.uniform(0, 6.3)), (size, size, size * tall * flip))
    # and the drops that flew off it, drawn out by the fall
    drops = int(60 + 260 * when)
    while len(made) < many + drops:
        z = rng.uniform(-1, 1) * WIDE * 0.94
        y = rope(z) + (stray + 0.10) * 1.2 * rng.standard_t(3)
        if abs(y) > WIDE * 0.46:
            continue
        size = 0.0035 * np.exp(rng.normal(0, 0.55))
        put(ball, (rng.normal(0, 0.2), y, z), (rng.normal(0, 0.1), rng.normal(0, 0.1), 0), (size, size, size * rng.uniform(1.2, 4.0)))
    pics = []
    for sun, sky in ((0.0, 1.0), (3.0, 0.0)):
        lamp.data.energy, back.inputs["Strength"].default_value = sun, sky
        pics.append(shoot())
    much, sky, sun = pics[0][..., 3], pics[0][..., :3].mean(-1), pics[1][..., :3].mean(-1)
    b = smear(np.stack([much, sky, np.minimum(sun, 3.0)], -1) * edge[..., None], 3)
    b = b.reshape(H, 2, W, 2, 3).mean((1, 3))
    layers.append(b)
    for o in made:
        bpy.data.objects.remove(o)
    print(n, "covers", round(float(much.mean()), 3), "sky", round(float(sky.sum() / much.sum()), 3), "sun", round(float(sun.sum() / much.sum()), 3), flush=True)
L = np.stack(layers)
# brightness is kept as it is where there's water, not faded with it, and so
# that its middling is a half
cover = L[..., 0]
lit = L[..., 1:] / np.maximum(cover, 0.02)[..., None]
lit = lit / (lit * cover[..., None]).sum((0, 1, 2)) * cover.sum() * 0.5
L = np.concatenate([cover[..., None], np.clip(lit, 0, 1), np.ones_like(cover)[..., None]], -1)
(np.clip(L, 0, 1) * 255 + 0.5).astype(np.uint8).tofile(OUT + "/drops.rgba8")
# and a sheet to look at
rows = [np.concatenate([np.concatenate([np.repeat(l[..., :1], 3, -1), l[..., 1:2] * l[..., :1] * [1, 1, 1], l[..., 2:3] * l[..., :1] * [1, 1, 1]], 0) for l in L[k : k + 13]], 1) for k in (0, 13)]
v = np.concatenate(rows, 0)
im = bpy.data.images.new("sheet", v.shape[1], v.shape[0])
im.pixels.foreach_set(np.concatenate([np.clip(v, 0, 1), np.ones_like(v[..., :1])], -1)[::-1].astype(np.float32).ravel())
im.filepath_raw, im.file_format = SRC + "/sheet.jpg", "JPEG"
im.save()
