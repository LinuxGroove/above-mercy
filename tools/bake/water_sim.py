"""Water tearing apart, simulated in Blender: lumps of it thrown together with
nothing holding them, as a fall looks to someone falling with it. They flatten
into sheets, the sheets tear to threads and the threads to drops.
water_look.py makes the spray's pictures from it.

The bpy wheel's fluids don't run, so this needs Blender itself:

    blender -b --factory-startup --python-exit-code 1 -P water_sim.py -- WORK/water [RESOLUTION]

Made with resolution 288 (about 2 minutes on 32 cores). LUMPS, RAD, SPREAD,
PULL, ZVEL and TALL in the environment change the lumps (see the defaults)."""
import os
import shutil
import sys
import time

import bpy
import numpy as np

ARGS = sys.argv[sys.argv.index("--") + 1 :]
OUT = os.path.abspath(ARGS[0])
RES = int(ARGS[1]) if len(ARGS) > 1 else 192
FRAMES = 30
# tuning, from the environment so tries are quick
LUMPS = int(os.environ.get("LUMPS", 14))
RAD = float(os.environ.get("RAD", -2.65))
SPREAD = float(os.environ.get("SPREAD", 0.85))
PULL = float(os.environ.get("PULL", 1.0))
ZVEL = float(os.environ.get("ZVEL", 3.5))
TALL = float(os.environ.get("TALL", 2.5))
SIZE = (2.4, 2.4, 4.8)
rng = np.random.default_rng(11)
os.makedirs(OUT, exist_ok=True)
shutil.rmtree(OUT + "/cache", ignore_errors=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.gravity = (0, 0, 0)
scene.render.fps = 30
scene.frame_start, scene.frame_end = 1, FRAMES


def fluid(o, kind):
    m = o.modifiers.new("Fluid", "FLUID")
    m.fluid_type = kind
    return m


bpy.ops.mesh.primitive_cube_add(size=1)
box = bpy.context.object
box.scale = SIZE
bpy.ops.object.transform_apply(scale=True)
d = fluid(box, "DOMAIN").domain_settings
d.domain_type = "LIQUID"
d.resolution_max = RES
d.cache_directory = OUT + "/cache"
d.cache_type = "ALL"
d.cache_frame_start, d.cache_frame_end = 1, FRAMES
d.use_mesh = True
d.mesh_scale = 2
d.mesh_particle_radius = 1.4
d.mesh_concave_upper, d.mesh_concave_lower = 3.0, 0.4
d.mesh_smoothen_pos, d.mesh_smoothen_neg = 1, 1
d.flip_ratio = 0.97
d.particle_radius = 1.1
d.particle_number = 2
d.use_flip_particles = True
d.use_adaptive_timesteps = True
d.cfl_condition = 3
d.timesteps_max = 6
d.use_diffusion = True
d.surface_tension = 0.05
for side in ("front", "back", "left", "right", "top", "bottom"):
    setattr(d, f"use_collision_border_{side}", False)

# lumps of every size down a wandering rope, each with its own way to go
for k in range(LUMPS):
    z = rng.uniform(-2.0, 2.0)
    r = np.exp(rng.normal(RAD, 0.45))
    c = np.array([0.30 * np.sin(z * 1.3 + 1) + rng.normal(0, 0.24), 0.30 * np.cos(z * 1.7) + rng.normal(0, 0.24), z])
    bpy.ops.mesh.primitive_ico_sphere_add(radius=1, subdivisions=3, location=c)
    o = bpy.context.object
    o.scale = r * np.exp(rng.normal(0, 0.35, 3)) * [1, 1, TALL]
    o.rotation_euler = rng.uniform(0, 0.8, 3)
    f = fluid(o, "FLOW").flow_settings
    f.flow_type, f.flow_behavior = "LIQUID", "GEOMETRY"
    f.use_initial_velocity = True
    f.velocity_factor = 0
    # together at first, and pulled out along the way it falls
    f.velocity_coord = (-PULL * c[0] + rng.normal(0, SPREAD), -PULL * c[1] + rng.normal(0, SPREAD), 0.5 * z + rng.normal(0, ZVEL))
t0 = time.time()
bpy.context.view_layer.objects.active = box
box.select_set(True)
bpy.ops.fluid.bake_all()
print("simulated", round(time.time() - t0))
# out as plain arrays: the skin, and the loose water it's made of
for n in range(2, FRAMES + 1):
    scene.frame_set(n)
    e = box.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m = e.to_mesh()
    m.calc_loop_triangles()
    p, f = np.zeros(len(m.vertices) * 3, np.float32), np.zeros(len(m.loop_triangles) * 3, np.int32)
    m.vertices.foreach_get("co", p)
    m.loop_triangles.foreach_get("vertices", f)
    np.savez(f"{OUT}/{n:02d}.npz", p=p.reshape(-1, 3), f=f.reshape(-1, 3))
    if n % 7 == 0:
        print(n, len(p) // 3, "corners", flush=True)
    e.to_mesh_clear()
