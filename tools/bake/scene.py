"""The dam, its towers and the powerhouse out of the Blender scene, as plain
triangles small enough to hold light at their corners."""
import pickle
import sys

sys.path.insert(0, "/root/dam")
import S
from S import *

# albedo, roughness, metal, glow, detail (which scan breaks up the surface)
LOOK = {
    "conc_plain": ((0.42, 0.385, 0.335), 0.85, 0, 0, 1),
    "cp": ((0.42, 0.385, 0.335), 0.85, 0, 0, 1),
    "conc_ph": ((0.47, 0.43, 0.37), 0.85, 0, 0, 1),
    "asphalt": ((0.045, 0.045, 0.047), 0.8, 0, 0, 2),
    "iron": ((0.05, 0.05, 0.05), 0.45, 0, 0, 0),
    "lampglow": ((1.0, 0.72, 0.38), 0.5, 0, 14.0, 0),
    "glassdark": ((0.02, 0.025, 0.03), 0.12, 0, 0, 0),
    "winlit": ((1.0, 0.66, 0.33), 0.2, 0, 1.6, 0),
    "roofph": ((0.20, 0.19, 0.18), 0.9, 0, 0, 1),
}


def cut(v, uv, longest):
    """Halve the longest edges until none is longer than `longest`."""
    v, uv = v.copy(), uv.copy()
    for _ in range(24):
        e = np.linalg.norm(v - np.roll(v, -1, 1), axis=2)
        k = e.argmax(1)
        big = e.max(1) > longest
        if not big.any():
            break
        keep, kuv = v[~big], uv[~big]
        q, quv, kb = v[big], uv[big], k[big]
        i = np.arange(len(q))
        a, b, c = q[i, kb], q[i, (kb + 1) % 3], q[i, (kb + 2) % 3]
        ua, ub, uc = quv[i, kb], quv[i, (kb + 1) % 3], quv[i, (kb + 2) % 3]
        m, um = (a + b) / 2, (ua + ub) / 2
        v = np.concatenate([keep, np.stack([a, m, c], 1), np.stack([m, b, c], 1)])
        uv = np.concatenate([kuv, np.stack([ua, um, uc], 1), np.stack([um, ub, uc], 1)])
    return v, uv


S.reset()
dam(conc_mat(), concrete())
powerhouse(concrete("cp"))
bpy.context.view_layer.update()
out = []
for o in list(bpy.data.objects):
    if o.type != "MESH":
        continue
    m = o.data
    m.calc_loop_triangles()
    n = len(m.loop_triangles)
    lt = np.empty(n * 3, np.int32)
    m.loop_triangles.foreach_get("loops", lt)
    li = np.empty(len(m.loops), np.int32)
    m.loops.foreach_get("vertex_index", li)
    co = np.empty(len(m.vertices) * 3, np.float32)
    m.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    uv = np.zeros((len(m.loops), 2), np.float32)
    if m.uv_layers:
        m.uv_layers[0].data.foreach_get("uv", uv.ravel())
        u = np.empty(len(m.loops) * 2, np.float32)
        m.uv_layers[0].data.foreach_get("uv", u)
        uv = u.reshape(-1, 2)
    t = co[li[lt]].reshape(-1, 3, 3).astype(np.float64)
    tu = uv[lt].reshape(-1, 3, 2).astype(np.float64)
    name = m.materials[0].name if m.materials else "conc_plain"
    name = name.split(".")[0]
    # the lake hides the wet side but for its top
    if o.name == "dam_up":
        t, tu = t[t[:, :, 2].min(1) > 190], tu[t[:, :, 2].min(1) > 190]
    longest = {"dam_face": 2.6, "dam_up": 6, "heads": 9, "posts": 3}.get(o.name.split(".")[0], 1.6 if o.name.startswith(("tower", "win", "dentil", "par", "cap", "kerb")) else 3.0)
    if o.name != "dam_face":
        t, tu = cut(t, tu, longest)
    out.append((o.name, name, t, tu))
    print(o.name, name, len(t))
pickle.dump((out, LOOK), open(sys.argv[1], "wb"), 4)
