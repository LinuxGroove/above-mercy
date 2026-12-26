"""Everyone in Mercy with a car tries to get out down Main Street at once.
MuJoCo works out what happens (Apache 2.0, only used here, not by the game):
real weights, tires that let go, brakes that lock, and bodywork that gives.

    python mayhem_cars.py WORK BAKE OUT.npz [seed]     # WORK has street_block.npy (street.py)

Places here are metres down the street from x = 1000, metres to the left of
its middle, and up from the road. Times are seconds since the dam gave way."""
import pickle
import struct
import sys

import mujoco
import numpy as np

RATE = 30
T0, T1 = 24.0, 47.0
STEP = 1 / 480
# how far a body gives under a car's own weight times ten or so
SOFT = 'solref="0.045 0.9" solimp="0.6 0.95 0.35"'


# who's driving: the model, its paint, where and when they set off, how fast
# they'd like to go, and how well they're keeping their head (1 is calm)
def D(model, paint, x, y, v, want, calm=0.3, at=T0, plan=(), turn=0.0):
    return dict(model=model, paint=paint, x=x, y=y, v=v, want=want, calm=calm, at=at, plan=list(plan), turn=turn)


WHITE, SILVER, GRAY, BLACK = (.62, .62, .60), (.36, .37, .38), (.12, .125, .13), (.014, .014, .016)
RED, BLUE, GREEN, TAN, MAROON, TEAL = (.36, .02, .018), (.03, .07, .22), (.03, .09, .05), (.40, .33, .22), (.12, .012, .016), (.03, .16, .17)
DRIVERS = [
    # the first few through, and the one who loses it
    D("generic_sedan_1999", SILVER, 1000, -1.9, 16, 19, .5),
    D("generic_sedan_1994", RED, 973, 1.7, 20, 23, .1, plan=[(1052, "swerve", -3.2), (1068, "swerve", 2.6)]),
    D("generic_van_1992", WHITE, 957, -2.0, 17, 19, .2),
    D("generic_sedan_1998", BLACK, 940, 1.9, 18, 21, .1),
    D("generic_hatchback_2011", BLUE, 928, -1.7, 18, 22, .15),
    D("generic_wagon_1980", TAN, 908, 1.8, 17, 20, .3),
    D("generic_suv_1965", GREEN, 898, -2.1, 17, 20, .2, at=24.2),
    D("generic_sedan_2003", GRAY, 898, 1.2, 20, 24, .1, at=24.9),
    D("generic_compact_2007", TEAL, 898, -1.6, 20, 24, .1, at=25.7),
    # further down, ahead of it all
    D("generic_sedan_1995", MAROON, 1112, -1.8, 9, 14, .6),
    D("generic_hatchback_2007", WHITE, 1140, 1.6, 8, 13, .5),
    D("generic_sedan_1990", GRAY, 1168, -1.9, 7, 12, .6),
    # out of the side streets
    D("generic_van_1992", BLUE, 1094.5, 34, 0, 12, .2, at=26.2, plan=[(0, "across", 0)], turn=-np.pi / 2),
    D("generic_sedan_1991", MAROON, 1211, -34, 0, 14, .1, at=36.2, plan=[(0, "across", 0)], turn=np.pi / 2),
    # someone who only now got to their car
    D("generic_wagon_1980", WHITE, 1149, 3.2, 0, 22, .1, at=34.6),
    D("generic_sedan_1998", TEAL, 1163, -2.6, 0, 21, .1, at=35.6),
]


def parked(bake):
    b = open(bake + "/cars.bin", "rb").read()
    out = []
    for k in range(struct.unpack("<I", b[:4])[0]):
        r = struct.unpack("<2I26f", b[4 + k * 112 : 116 + k * 112])
        out.append(dict(model=r[0], x=r[2], y=-r[4] - 96, turn=r[5]))
    return out


def car_xml(name, lo, hi, tires, x, y, turn, stopped):
    """A body that gives, a cabin on it, and four sprung wheels."""
    l, w, h = (hi[0] - lo[0]) / 2, (hi[1] - lo[1]) / 2, hi[2]
    base, hub, r = tires
    mid = (lo[0] + hi[0]) / 2
    mass = 260 * l * w * h
    s = f'<body name="{name}" pos="{x - 1000:.3f} {y:.3f} 0.02" euler="0 0 {np.degrees(turn):.2f}"><freejoint name="{name}"/>'
    s += f'<inertial pos="{mid:.3f} 0 0.52" mass="{mass:.0f}" diaginertia="{mass * .32:.0f} {mass * 1.35:.0f} {mass * 1.45:.0f}"/>'
    # rounded at the corners, as cars are
    s += f'<geom name="{name}_body" type="box" class="shell" pos="{mid:.3f} 0 {0.24 + h * .19:.3f}" size="{l - .10:.3f} {w - .02:.3f} {h * .19:.3f}"/>'
    s += f'<geom name="{name}_nose" type="box" class="shell" pos="{mid:.3f} 0 {0.27 + h * .16:.3f}" size="{l:.3f} {w - .22:.3f} {h * .14:.3f}"/>'
    s += f'<geom name="{name}_top" type="box" class="shell" pos="{mid - .12 * l:.3f} 0 {h * .78:.3f}" size="{l * .46:.3f} {w - .20:.3f} {h * .20:.3f}"/>'
    k = mass / 4 * 95
    for i, (sx, sy) in enumerate(((1, 1), (1, -1), (-1, 1), (-1, -1))):
        n = f"{name}_w{i}"
        s += f'<body name="{n}" pos="{(base[0] if sx > 0 else base[1]):.3f} {sy * hub:.3f} {r:.3f}"><joint name="{n}_up" type="slide" axis="0 0 1" range="-.10 .09" limited="true" stiffness="{k:.0f}" damping="{k * .075:.0f}" springref="{mass / 4 * 9.81 / k:.4f}"/>'
        if sx > 0:
            s += f'<joint name="{n}_steer" type="hinge" axis="0 0 1" range="-34 34" limited="true" damping="60" armature="2"/>'
        s += f'<joint name="{n}_spin" type="hinge" axis="0 1 0" damping="1.5" armature="1.1"/>'
        s += f'<geom name="{n}" type="ellipsoid" class="tire" size="{r:.3f} {.16:.3f} {r:.3f}" mass="26"/></body>'
    return s + "</body>"


def world(cars, blocks, trees):
    s = """<mujoco><option timestep="0.0020833333" integrator="implicitfast" cone="elliptic" impratio="3"/><size memory="400M"/>
<default><default class="shell"><geom contype="2" conaffinity="7" friction="0.35 0.01 0.001" %s mass="0"/></default>
<default class="tire"><geom contype="4" conaffinity="1" condim="4" friction="0.95 0.02 0.002" solref="0.01 1"/></default>
<default class="fixed"><geom contype="1" conaffinity="6" friction="0.5 0.01 0.001" solref="0.03 1"/></default></default><worldbody>
<geom name="road" type="plane" size="400 60 1" contype="1" conaffinity="6" friction="1 .01 .001"/>""" % SOFT
    # paving and curbs, but for the side streets
    x0 = -110.0
    for a, b in ((-110, -18.5), (-8.5, 91), (100.5, 206.5), (216.5, 330)):
        for y in (1, -1):
            s += f'<geom type="box" class="fixed" pos="{(a + b) / 2} {y * 9.4} -0.18" size="{(b - a) / 2} 3.35 0.32" friction="1 .01 .001"/>'
            s += f'<geom name="shops{a}{y}" type="box" class="fixed" pos="{(a + b) / 2} {y * 12.3} 3" size="{(b - a) / 2} 1.5 3.4"/>'
    for i, (x, y, w, d) in enumerate(blocks):
        s += f'<geom name="thing{i}" type="box" class="fixed" pos="{x - 1000:.2f} {y:.2f} .6" size="{w / 2:.2f} {d / 2:.2f} .6"/>'
    for i, (x, y) in enumerate(trees):
        s += f'<geom name="tree{i}" type="cylinder" class="fixed" pos="{x - 1000:.2f} {y:.2f} 1.5" size=".16 1.6"/>'
    s += "".join(cars) + "</worldbody><actuator>"
    return s


def wheels(about):
    """Where each model's wheels are and how big, from its own tires."""
    out = []
    for name, lo, hi, v, c, kind in about:
        t = v[kind == 4].reshape(-1, 3)
        front, back = t[t[:, 0] > 0], t[t[:, 0] < 0]
        r = np.ptp(front[:, 2]) / 2
        mid = lambda q: (np.percentile(q[:, 0], 1) + np.percentile(q[:, 0], 99)) / 2
        y = np.abs(front[:, 1])
        out.append(((mid(front), mid(back)), (y.min() + y.max()) / 2 if y.min() > .2 else y.max() - .12, min(r, .36)))
    return out


def run(work, bake, seed=0, said=print):
    about = pickle.load(open(work + "/cars.pkl", "rb"))
    names = [a[0] for a in about]
    tires = wheels(about)
    stood = parked(bake)
    blocks, trees = street_things(bake, work)
    rng = np.random.default_rng(seed)
    xml, cars = [], []
    for i, d in enumerate(DRIVERS):
        k = names.index(d["model"])
        lo, hi = about[k][1:3]
        n = f"go{i}"
        xml.append(car_xml(n, lo, hi, tires[k], d["x"], d["y"], d["turn"], False))
        cars.append(dict(d, name=n, model=k, r=tires[k][2], base=tires[k][0][0] - tires[k][0][1], half=(hi - lo) / 2, stuck=0.0, seen=0.0, lane=d["y"], slow=0.0))
    near = [(i, p) for i, p in enumerate(stood) if 1000 < p["x"] < 1330]
    for i, p in near:
        lo, hi = about[p["model"]][1:3]
        xml.append(car_xml(f"at{i}", lo, hi, tires[p["model"]], p["x"], p["y"], p["turn"], True))
    s = world(xml, blocks, trees)
    all_ = [c["name"] for c in cars] + [f"at{i}" for i, _ in near]
    for n in all_:
        for w in range(4):
            s += f'<motor name="{n}_w{w}" joint="{n}_w{w}_spin"/>'
            if w < 2:
                s += f'<position name="{n}_s{w}" joint="{n}_w{w}_steer" kp="9000" kv="500" forcerange="-2500 2500"/>'
    m = mujoco.MjModel.from_xml_string(s + "</actuator></mujoco>")
    d = mujoco.MjData(m)
    q = {n: m.jnt_qposadr[mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, n)] for n in all_}
    dof = {n: m.jnt_dofadr[mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, n)] for n in all_}
    spin = {n: [m.jnt_dofadr[mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, f"{n}_w{w}_spin")] for w in range(4)] for n in all_}
    spinq = {n: [m.jnt_qposadr[mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, f"{n}_w{w}_spin")] for w in range(4)] for n in all_}
    steerq = {n: m.jnt_qposadr[mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, f"{n}_w0_steer")] for n in all_}
    act = {n: [mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_ACTUATOR, f"{n}_w{w}") for w in range(4)] for n in all_}
    steer = {n: [mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_ACTUATOR, f"{n}_s{w}") for w in range(2)] for n in all_}
    owner = np.full(m.ngeom, -1)
    shell = np.zeros(m.ngeom, bool)
    for g in range(m.ngeom):
        n = mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_GEOM, g) or ""
        b = n.split("_")[0]
        if b in all_:
            owner[g] = all_.index(b)
            shell[g] = n.split("_")[1] in ("body", "nose", "top")
    for c in cars:
        a = dof[c["name"]]
        if c["v"] and c["at"] > T0:
            # kept out of the way until it comes into the street
            d.qpos[q[c["name"]]], d.qpos[q[c["name"]] + 1] = -300 + 9 * cars.index(c), 40
            c["held"] = True
            continue
        d.qvel[a] = c["v"] * np.cos(c["turn"])
        d.qvel[a + 1] = c["v"] * np.sin(c["turn"])
        for w in spin[c["name"]]:
            d.qvel[w] = c["v"] / c["r"]
    radius = {c["name"]: c["r"] for c in cars} | {f"at{i}": tires[p["model"]][2] for i, p in near}
    steps = round((T1 - T0) / STEP)
    each = round(1 / RATE / STEP)
    keep, hits = [], []
    ctl = {n: (0.0, 0.0, 1.0) for n in all_}
    force = np.zeros(6)
    for k in range(steps):
        t = T0 + k * STEP
        if k % 10 == 0:
            for i, c in enumerate(cars):
                if c.get("held") and t >= c["at"]:
                    c["held"] = False
                    d.qpos[q[c["name"]] : q[c["name"]] + 2] = c["x"] - 1000, c["y"]
                    d.qvel[dof[c["name"]]] = c["v"]
                    d.qvel[spin[c["name"]]] = c["v"] / c["r"]
                ctl[c["name"]] = drive(c, cars, d, q, dof, t, rng, 10 * STEP)
        for n in all_:
            turn, want, brake = ctl[n]
            r = radius[n]
            for w in range(4):
                o = d.qvel[spin[n][w]]
                # brakes lock if they're stood on; the engine can only do so much
                f = -np.clip(o * 90, -1, 1) * 2600 * brake if brake > 0 else np.clip((want / r - o) * 60, -350, 520)
                d.ctrl[act[n][w]] = f
            d.ctrl[steer[n][0]] = d.ctrl[steer[n][1]] = turn
        mujoco.mj_step(m, d)
        for j in range(d.ncon):
            c = d.contact[j]
            a, b = owner[c.geom1], owner[c.geom2]
            if a == b or not (shell[c.geom1] or shell[c.geom2]):
                continue
            mujoco.mj_contactForce(m, d, j, force)
            if force[0] < 25000:
                continue
            for side, o, g in ((1, a, c.geom1), (-1, b, c.geom2)):
                if o < 0 or not shell[g]:
                    continue
                at = q[all_[o]]
                R = np.zeros(9)
                mujoco.mju_quat2Mat(R, d.qpos[at + 3 : at + 7])
                R = R.reshape(3, 3)
                # into the car
                n = R.T @ (c.frame[:3] * -side)
                hits.append((t, o, *(R.T @ (c.pos - d.qpos[at : at + 3])), *n, -c.dist, force[0], *c.pos, a if side < 0 else b))
        if k % each == 0:
            row = []
            for n in all_:
                a = q[n]
                row.append([*d.qpos[a : a + 7], d.qpos[spinq[n][0]], d.qpos[spinq[n][2]], d.qpos[steerq[n]], ctl[n][2], np.hypot(*d.qvel[dof[n] : dof[n] + 2])])
            keep.append(row)
    keep = np.array(keep, np.float32)
    said("cars", keep.shape, "hits", len(hits))
    return dict(names=np.array(all_), track=keep, hits=np.array(hits, np.float32), model=np.array([c["model"] for c in cars] + [p["model"] for _, p in near]), paint=np.array([c["paint"] for c in cars] + [(0, 0, 0)] * len(near)), since=np.array([c["at"] if c["v"] else T0 for c in cars] + [T0] * len(near)), half=np.array([(about[k][2] - about[k][1]) / 2 for k in [c["model"] for c in cars] + [p["model"] for _, p in near]]))


def street_things(bake, work):
    from scipy.ndimage import find_objects, label
    h = np.load(work + "/street_block.npy")
    lab, n = label(h[:, :] > 0.4)
    out = []
    for s in find_objects(lab):
        z0, z1, x0, x1 = s[0].start / 4 - 12, s[0].stop / 4 - 12, 900 + s[1].start / 4, 900 + s[1].stop / 4
        # (the shop fronts are a wall already)
        if -9.8 < z0 and z1 < 9.8 and x1 - x0 < 5:
            out.append(((x0 + x1) / 2, -(z0 + z1) / 2, x1 - x0, z1 - z0))
    _, _, stand, _ = pickle.load(open(work + "/town.pkl", "rb"))
    t = np.array([M[:3, 3] for kind, M in stand if kind < 4])
    return out, [(a[0], a[1] - 96) for a in t if abs(a[1] - 96) < 11 and a[0] < 1330]


def drive(c, cars, d, q, dof, t, rng, dt):
    """Where someone turns the wheel, and how fast they mean to go."""
    n = c["name"]
    if t < c["at"]:
        return 0.0, 0.0, 1.0
    a, v = q[n], dof[n]
    x, y = d.qpos[a] + 1000, d.qpos[a + 1]
    w, i, j, k = d.qpos[a + 3 : a + 7]
    yaw = np.arctan2(2 * (w * k + i * j), 1 - 2 * (j * j + k * k))
    up = 1 - 2 * (i * i + j * j)
    vel = d.qvel[v : v + 2]
    speed = vel @ [np.cos(yaw), np.sin(yaw)]
    if up < 0.5 or c["stuck"] > 1.6:
        return c.get("turned", 0.0), 0.0, 1.0
    # out of the race once it's hardly moving and facing something
    c["stuck"] = c["stuck"] + dt if abs(speed) < 0.7 and t > c["at"] + 1.5 else max(0, c["stuck"] - dt)
    for at, what, much in c["plan"]:
        if what == "swerve" and x > at:
            c["lane"] = much
    want = c["want"]
    across = any(p[1] == "across" for p in c["plan"])
    if across and abs(y) > 3.6 + 2.2 * (abs(speed) / 12):
        # straight out into the street without looking
        there = np.array([c["x"], 0.0])
        look = max(4.0, abs(speed) * .5)
        goal = there[0] - x, np.sign(c["turn"]) * look
        others = []
    else:
        if across:
            c["lane"] = -1.8 if c["turn"] > 0 else 1.8
        ahead = max(6.0, speed * (.45 + .4 * c["calm"]))
        # what's in the way: whoever's in this lane, and is the other any better
        gap = {}
        for lane in (c["lane"], -2.0 if c["lane"] > 0 else 2.0):
            g = 99.0
            for o in cars:
                if o is c or t < o["at"]:
                    continue
                b = q[o["name"]]
                ox, oy = d.qpos[b] + 1000, d.qpos[b + 1]
                long = o["half"][0] + c["half"][0]
                if ox > x and abs(oy - lane) < o["half"][1] + c["half"][1] + .1:
                    ov = d.qvel[dof[o["name"]]]
                    g = min(g, ox - x - long + max(ov, 0) * .8)
            gap[lane] = g
        need = speed * (.5 + 1.0 * c["calm"]) + 3
        lanes = list(gap)
        if gap[lanes[0]] < need * 1.6 and gap[lanes[1]] > gap[lanes[0]] + 6 and t > c.get("wait", 0):
            c["lane"], c["wait"] = lanes[1], t + 1.2
        g = max(gap[lanes[0]], gap[lanes[1]] if c["lane"] == lanes[1] else 0)
        if g < need:
            c["seen"] += dt
            # it takes a moment to see it, longer in a panic
            if c["seen"] > .25 + .5 * (1 - c["calm"]):
                turn = np.clip((c["lane"] - y) * .06 - yaw * .6, -.4, .4)
                c["turned"] = turn
                return turn, 0.0, float(np.clip(1.4 - g / need, .25, 1.0))
        else:
            c["seen"] = 0
        goal = ahead, c["lane"] - y
    to = np.arctan2(goal[1], goal[0]) - yaw
    to = (to + np.pi) % (2 * np.pi) - np.pi
    turn = np.clip(np.arctan2(2 * c["base"] * np.sin(to), np.hypot(*goal)) * (1.5 - .3 * c["calm"]), -.55, .55)
    c["turned"] = turn
    return turn, want, 0.0


if __name__ == "__main__":
    out = run(sys.argv[1], sys.argv[2], int(sys.argv[4]) if len(sys.argv) > 4 else 0)
    np.savez_compressed(sys.argv[3], **out)
