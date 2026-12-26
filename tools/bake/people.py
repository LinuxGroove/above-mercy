"""The people of Mercy: bodies, clothes and hair from MakeHuman's data (CC0),
dressed, posed on 22 bones, and moved by motion captured from real people
(CMU's motion capture database, free to use).

    python people.py DATA BVH OUT

DATA is the assets folder of the npm package ara3d-data 1.4.0 (MakeHuman's data,
CC0), BVH a folder of CMU's motions as BVH files (una-dinosauria/cmu-mocap).
Needs numpy, scipy, Pillow, embreex, zstandard, and bpy for the lighter sizes.

Writes OUT/people.z (the meshes, three sizes of each), OUT/people.bin (every
bone of everyone at each moment of each motion, and where their joints are as
they stand) and OUT/people/*.jpg|png."""
import gzip
import json
import os
import struct
import sys

import numpy as np
import zstandard
from PIL import Image

# --------------------------------------------------------------- who they are
# what they're made of: sex, age (0 young, 1 old), where their people came
# from, how heavy and how strong (0..1), how tall, their skin, clothes, hair,
# shoes, brows, eyes, and how frightened they look
C, A, S = "caucasian", "african", "asian"
LOOKS = [
    dict(name="ray", sex="male", age=0.15, race={C: 1}, weight=.55, muscle=.55, tall=.55, skin="young_caucasian_male", wears="male_casualsuit01", hair="short02", shoes="shoes01"),
    dict(name="dom", sex="male", age=0.35, race={A: 1}, weight=.62, muscle=.65, tall=.35, skin="middleage_african_male", wears="male_casualsuit02", hair="short01", shoes="shoes04"),
    dict(name="hal", sex="male", age=0.1, race={S: 1}, weight=.42, muscle=.45, tall=.42, skin="young_asian_male", wears="male_casualsuit03", hair="short02", shoes="shoes01"),
    dict(name="walt", sex="male", age=0.95, race={C: 1}, weight=.68, muscle=.4, tall=.45, skin="old_caucasian_male", wears="male_casualsuit04", hair="short04", shoes="shoes04"),
    dict(name="gus", sex="male", age=0.5, race={C: 1}, weight=.75, muscle=.7, tall=.45, skin="middleage_caucasian_male", wears="male_worksuit01", hair="short04", shoes="shoes03"),
    dict(name="amos", sex="male", age=0.6, race={A: 1}, weight=.6, muscle=.5, tall=.42, skin="old_african_male", wears="toigo_suit_with_dinner_jacket", hair="short04", shoes="shoes02"),
    dict(name="luis", sex="male", age=0.25, race={C: .6, S: .4}, weight=.7, muscle=.55, tall=.4, skin="young_caucasian_male2", wears="male_casualsuit05", hair="short01", shoes="shoes01"),
    dict(name="pete", sex="male", age=0.3, race={C: 1}, weight=.35, muscle=.5, tall=.38, skin="middleage_caucasian_male", wears="male_casualsuit06", hair="short02", shoes="shoes04"),
    dict(name="jo", sex="female", age=0.15, race={C: 1}, weight=.45, muscle=.5, tall=.5, skin="young_caucasian_female", wears="female_casualsuit01", hair="ponytail01", shoes="shoes01"),
    dict(name="tess", sex="female", age=0.3, race={A: 1}, weight=.55, muscle=.5, tall=.5, skin="middleage_african_female", wears="female_casualsuit02", hair="afro01", shoes="shoes04"),
    dict(name="mei", sex="female", age=0.1, race={S: 1}, weight=.4, muscle=.5, tall=.62, skin="young_asian_female", wears="female_casualsuit01", hair="braid01", shoes="shoes01"),
    dict(name="nora", sex="female", age=0.45, race={C: 1}, weight=.5, muscle=.45, tall=.5, skin="middleage_caucasian_female", wears="toigo_female_suit", hair="bob02", shoes="shoes02"),
    dict(name="ana", sex="female", age=0.15, race={C: .7, S: .3}, weight=.45, muscle=.45, tall=.45, skin="young_caucasian_female2", wears="toigo_halter_dress_midi", hair="elvs_french_braid_variation", shoes="shoes04"),
    dict(name="ruth", sex="female", age=0.9, race={C: 1}, weight=.62, muscle=.35, tall=.45, skin="old_caucasian_female", wears="female_elegantsuit01", hair="elvs_reverse_french_braid_bun", shoes="shoes02"),
]
SKIRTS = {"toigo_female_suit", "toigo_halter_dress_midi", "female_elegantsuit01"}
SHORTS = {"female_casualsuit02"}
BROWS = ["eyebrow001", "eyebrow006", "eyebrow009", "eyebrow011"]
EYES = ["brown", "darkbrown", "blue", "green"]

# ---------------------------------------------------------------- the bones
BONES = ["hips", "belly", "waist", "chest", "neck", "head",
         "collar.L", "arm.L", "forearm.L", "hand.L", "collar.R", "arm.R", "forearm.R", "hand.R",
         "thigh.L", "shin.L", "foot.L", "toes.L", "thigh.R", "shin.R", "foot.R", "toes.R"]
PARENT = [-1, 0, 1, 2, 3, 4, 3, 6, 7, 8, 3, 10, 11, 12, 0, 14, 15, 16, 0, 18, 19, 20]
# MakeHuman's bone at the start of each of ours, and the one it points at
STARTS = ["root", "spine05", "spine03", "spine01", "neck01", "head"]
POINTS = ["spine05", "spine03", "spine01", "neck01", "head", None]
for side in "LR":
    STARTS += [f"clavicle.{side}", f"upperarm01.{side}", f"lowerarm01.{side}", f"wrist.{side}"]
    POINTS += [f"upperarm01.{side}", f"lowerarm01.{side}", f"wrist.{side}", f"finger3-1.{side}"]
for side in "LR":
    STARTS += [f"upperleg01.{side}", f"lowerleg01.{side}", f"foot.{side}", f"toe2-1.{side}"]
    POINTS += [f"lowerleg01.{side}", f"foot.{side}", f"toe2-1.{side}", f"toe2-3.{side}"]
# CMU's joints, the same way
JOINTS = ["Hips", "LowerBack", "Spine", "Spine1", "Neck1", "Head"]
for side in ("Left", "Right"):
    JOINTS += [f"{side}Shoulder", f"{side}Arm", f"{side}ForeArm", f"{side}Hand"]
for side in ("Left", "Right"):
    JOINTS += [f"{side}UpLeg", f"{side}Leg", f"{side}Foot", f"{side}ToeBase"]


def pack(path):
    b = open(path, "rb").read()
    if b[:2] == b"\x1f\x8b":
        b = gzip.decompress(b)
    n = struct.unpack("<I", b[4:8])[0]
    h = json.loads(b[8:8 + n].decode().strip("\0 "))
    at = (8 + n + 3) // 4 * 4
    kinds = {"Uint32Array": "<u4", "Float32Array": "<f4", "Uint16Array": "<u2", "Int16Array": "<i2", "Uint8Array": "u1"}
    return h["meta"], {a["name"]: np.frombuffer(b, kinds[a["type"]], a["length"], at + a["offset"]) for a in h["arrays"]}


def between(a, b):
    """The smallest turn from one way to another."""
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    v, c = np.cross(a, b), a @ b
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k / (1 + c)


def about(axis, a):
    axis = np.asarray(axis, float) / np.linalg.norm(axis)
    k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + np.sin(a) * k + (1 - np.cos(a)) * k @ k


SHOULDER = 0.7


class Human:
    """MakeHuman's body, and everything fitted to it."""

    def __init__(self, data):
        self.data = data
        self.meta, self.a = pack(f"{data}/base.pack")
        self.tmeta, self.t = pack(f"{data}/targets.pack")
        off, bone, val = self.a["wOff"], self.a["wBone"], self.a["wVal"]
        names = [b["name"] for b in self.meta["bones"]]
        up = {b["name"]: b["parent"] for b in self.meta["bones"]}
        ours = {}
        for n in names:
            at = n
            while at not in STARTS:
                at = up[at]
            ours[n] = STARTS.index(at)
        self.fine = np.zeros((self.meta["vertexCount"], len(names)), np.float32)
        self.fine[np.repeat(np.arange(len(off) - 1), np.diff(off)), bone] = val
        self.names, self.up = names, up
        self.merge = np.zeros((len(names), len(BONES)), np.float32)
        for i, n in enumerate(names):
            self.merge[i, ours[n]] = 1
            # the round of the shoulder goes most of the way with the arm
            if n.startswith("shoulder01"):
                self.merge[i, ours[n]], self.merge[i, ours[n] + 1] = 1 - SHOULDER, SHOULDER

    def target(self, name, w, v):
        if name not in self.tmeta["targets"]:
            return
        at, n, k = self.tmeta["targets"][name]
        s = slice(at, at + n)
        # kept as steps from one to the next, low bytes and high bytes apart
        idx = np.cumsum(self.t["idx"][s].astype(np.int64)) & 0xffff
        for j, c in enumerate("xyz"):
            d = (self.t[c + "lo"][s].astype(np.uint16) | self.t[c + "hi"][s].astype(np.uint16) << 8).astype(np.int64)
            d = np.cumsum(d) & 0xffff
            d = np.where(d > 32767, d - 65536, d)
            v[idx, j] += d * k * w

    def shape(self, look):
        v = self.a["positions"].reshape(-1, 3).astype(np.float64).copy()
        sex = look["sex"]
        ages = {"young": 1 - look["age"], "old": look["age"]}
        ends = lambda x, lo, mid, hi: {lo: max(0, 1 - 2 * x), mid: 1 - abs(2 * x - 1), hi: max(0, 2 * x - 1)}
        ms = ends(look["muscle"], "minmuscle", "averagemuscle", "maxmuscle")
        ws = ends(look["weight"], "minweight", "averageweight", "maxweight")
        for age, a in ages.items():
            for race, r in look["race"].items():
                self.target(f"macrodetails/{race}-{sex}-{age}", a * r, v)
            for m, mw in ms.items():
                for w, ww in ws.items():
                    k = a * mw * ww
                    if k <= 0:
                        continue
                    self.target(f"macrodetails/universal-{sex}-{age}-{m}-{w}", k, v)
                    t = look["tall"] * 2 - 1
                    self.target(f"macrodetails/height/{sex}-{age}-{m}-{w}-{'max' if t > 0 else 'min'}height", k * abs(t), v)
                    self.target(f"macrodetails/proportions/{sex}-{age}-{m}-{w}-idealproportions", k * .4, v)
                    if sex == "female":
                        self.target(f"breast/female-{age}-{m}-{w}-averagecup-averagefirmness", k, v)
        # afraid, and out of breath
        for race, r in look["race"].items():
            u = f"expression/units/{race}/"
            for name, k in [("mouth-open", .26), ("neck-platysma", .5), 
                            ("eye-left-opened-up", .55), ("eye-right-opened-up", .55), ("eyebrows-left-inner-up", .9), ("eyebrows-right-inner-up", .9)]:
                self.target(u + name, k * r * look.get("afraid", 1), v)
        return v

    def joints(self, v):
        j = self.meta["joints"]
        return {k: v[np.array(i)].mean(0) for k, i in j.items()}

    def worn(self, file, v):
        """A piece fitted to this body: where its corners go, and their bones."""
        m, a = pack(f"{self.data}/{file}")
        refs, w = a["refs"].reshape(-1, 3), a["weights"].reshape(-1, 3)
        scale = np.array([1.0 if s is None else abs(v[s[0], i] - v[s[1], i]) / s[2] for i, s in enumerate(m["scale"])])
        p = (v[refs] * w[..., None]).sum(1) + a["offsets"].reshape(-1, 3) * scale
        return m, a, p, (self.fine[refs] * np.clip(w, 0, None)[..., None]).sum(1)


def triangles(sizes, verts, uvs):
    """Three and four sided faces as triangles, each with its corner's uv."""
    at = np.concatenate([[0], np.cumsum(sizes)[:-1]]).astype(np.int64)
    out = [np.stack([at, at + 1, at + 2], 1)]
    q = sizes == 4
    out.append(np.stack([at[q], at[q] + 2, at[q] + 3], 1))
    face = np.concatenate([np.arange(len(sizes)), np.nonzero(q)[0]])
    t = np.concatenate(out)
    return verts[t].astype(np.int64), uvs[t].astype(np.int64), face


def dress(human, look):
    """Everything someone is made of, standing as MakeHuman stands them."""
    v = human.shape(look)
    j = human.joints(v)
    parts, hidden = [], np.zeros(len(v), bool)

    def add(kind, file, tex):
        m, a, p, w = human.worn(file, v)
        if kind == "teeth":
            p = (p - p.mean(0)) * [0.86, 1, 1] + p.mean(0) - [0, 0, 0.05]
        t, uv, _ = triangles(a["faceSizes"], a["faceVerts"], a["faceUVs"])
        parts.append(dict(kind=kind, p=p, w=w, t=t, uvt=uv, uv=a["uvs"].reshape(-1, 2), tex=tex))
        if "deleteVerts" in a:
            hidden[a["deleteVerts"]] = True
    n = LOOKS.index(look)
    add("cloth", f"proxies/outfit_{look['wears']}.pack", f"outfit_{look['wears']}")
    add("shoe", f"proxies/shoes_{look['shoes']}.pack", f"outfit_{look['shoes']}")
    add("hair", f"proxies/hair_{look['hair']}.pack", f"hair_{look['hair']}")
    add("brow", f"proxies/eyebrows_{BROWS[n % 4]}.pack", f"eyebrows_{BROWS[n % 4]}")
    add("eye", "proxies/eyes_low-poly.pack", f"eyes_{EYES[(n * 3 + (0 if C in look['race'] else 1)) % 4] if C in look['race'] else 'darkbrown'}")
    add("teeth", "proxies/teeth_teeth_base.pack", "teeth_teeth_base")
    add("lash", f"proxies/eyelashes_eyelashes0{1 + n % 2 if look['sex'] == 'male' else 3}.pack", f"eyelashes_eyelashes0{1 + n % 2 if look['sex'] == 'male' else 3}")
    if look["wears"] in SKIRTS:
        # a skirt hangs clear of the legs, the more the lower
        c = parts[0]
        hip, hem_ = j_of(human, j, "upperleg01.L")[1], np.percentile(c["p"][:, 1], 1)
        k = np.clip((hip - c["p"][:, 1]) / (hip - hem_), 0, 1)
        flat = c["p"][:, [0, 2]] - c["p"][k > 0.5][:, [0, 2]].mean(0)
        c["p"] = c["p"].copy()
        c["p"][:, [0, 2]] += flat / (np.linalg.norm(flat, axis=1, keepdims=True) + 1e-6) * 0.16 * k[:, None]
        # and each side of it goes with its own leg, or a knee comes through
        w = np.zeros_like(c["w"])
        name = human.names.index
        knee = j_of(human, j, "lowerleg01.L")[1]
        low = np.clip((knee + 0.5 - c["p"][:, 1]) / 2.0, 0, 1) * 0.45
        left = np.clip(0.5 + c["p"][:, 0] / 1.3, 0, 1)
        for side, share in (("L", left), ("R", 1 - left)):
            w[:, name(f"upperleg01.{side}")] = share * (1 - low)
            w[:, name(f"lowerleg01.{side}")] = share * low
        go = np.clip(k * 2.2, 0, 1)[:, None]
        go = go * go * (3 - 2 * go)
        c["w"] = (c["w"] * (1 - go) + w * go).astype(c["w"].dtype)
    a = human.a
    t, uv, _ = triangles(np.full(len(a["faceVerts"]) // 4, 4, np.uint8), a["faceVerts"], a["faceUVs"])
    keep = ~hidden[t].all(1)
    # the inside of the mouth and the helpers round the body stay out
    keep &= (a["regions"][t] != 255).all(1)
    worn, shoe = parts[0]["p"], parts[1]
    if look["wears"] in SKIRTS:
        # legs only start where the skirt ends, or they come through it
        hem = np.percentile(worn[:, 1], 2) + 0.15
        waist = j_of(human, j, "upperleg01.L")[1]
        y = v[t][..., 1]
        keep &= ~((y > hem).all(1) & (y < waist + 1.0).all(1) & (np.abs(v[t][..., 0]) < 2.6).all(1))
    elif look["wears"] not in SHORTS:
        # and socks stay inside trousers
        ankle = j_of(human, j, "foot.L")[1]
        shoe["t"], shoe["uvt"] = (shoe[k][(shoe["p"][shoe["t"]][..., 1] < ankle + 0.15).any(1)] for k in ("t", "uvt"))
    t, uv = t[keep], uv[keep]
    spot = a["uvs"].reshape(-1, 2)
    # which are the inside of the mouth: two pieces of the picture of their own
    lab = pieces(uv, len(spot))
    mid = np.array([spot[lab == k].mean(0) if (lab == k).any() else (0, 0) for k in range(lab.max() + 1)])
    inside = np.zeros(len(v), bool)
    for x, y in MOUTH:
        k = np.argmin(np.abs(mid - [x, y]).sum(1))
        assert np.abs(mid[k] - [x, y]).sum() < 0.08, "where the inside of the mouth is on the picture"
        inside[t[lab[uv[:, 0]] == k]] = True
    # its rim is the lips', and what's behind them keeps clear of the cheeks
    rim = np.zeros(len(v), bool)
    rim[t[~inside[t].all(1)]] = True
    deep = inside & ~rim
    face = v.copy()
    c = v[inside].mean(0)
    face[deep] = c + (v[deep] - c) * [0.85, 0.85, 1.0] - [0, 0, 0.12]
    spots = on_sheet(uv, spot)
    parts.append(dict(kind="skin", p=face, w=human.fine, t=t, uvt=np.arange(len(t) * 3).reshape(-1, 3), uv=spots.reshape(-1, 2), tex=f"skin_{look['skin']}", dark=deep))
    return parts, j


# The middle of the two pieces that are the inside of the mouth, on
# MakeHuman's picture of skin; and how ours is laid out: the head on its own
# down one side, big, and all the rest small beside it.
MOUTH = [(0.078, 0.593), (0.845, 0.078)]
HEAD = (0.62, 0.13, 1.0, 0.83)
WIDE = 0.60


def on_sheet(uv, spot):
    """Where each corner is on our own picture of skin."""
    lab = pieces(uv, len(spot))
    head = np.zeros(lab.max() + 1, bool)
    for k in range(lab.max() + 1):
        q = spot[lab == k]
        head[k] = len(q) > 200 and q[:, 0].min() > HEAD[0] and q[:, 1].min() > HEAD[1] - 0.02 and q[:, 1].max() < HEAD[3] + 0.02
    assert head.sum() == 1, "one head"
    q = spot[uv]
    big = head[lab[uv[:, 0]]][:, None]
    x = np.where(big, 1 - WIDE + (q[..., 0] - HEAD[0]) / (HEAD[2] - HEAD[0]) * WIDE, q[..., 0] * (1 - WIDE))
    y = np.where(big, (q[..., 1] - HEAD[1]) / (HEAD[3] - HEAD[1]), q[..., 1])
    return np.stack([x, y], -1)


def curl(human, j, parts, by=0.75):
    """Hands half closed, as anyone's are when they run."""
    for side, s in (("L", 1), ("R", -1)):
        palm = np.cross(j_of(human, j, f"finger2-1.{side}") - j_of(human, j, f"wrist.{side}"), j_of(human, j, f"finger5-1.{side}") - j_of(human, j, f"wrist.{side}"))
        turn = {}
        for f in range(1, 6):
            here = np.eye(4)
            for k in range(1, 4):
                n = f"finger{f}-{k}.{side}"
                at = j_of(human, j, n)
                along = j_of(human, j, n, "tail") - at
                axis = np.cross(along, palm * s)
                r = about(axis, (by if f > 1 else by * .5) * (0.8 if k == 1 else 1.1))
                m = np.eye(4)
                m[:3, :3], m[:3, 3] = r, at - r @ at
                here = here @ m
                turn[human.names.index(n)] = here.copy()
        for p in parts:
            q = np.concatenate([p["p"], np.ones((len(p["p"]), 1))], 1)
            out = p["p"].copy()
            for b, m in turn.items():
                w = p["w"][:, b:b + 1]
                out += w * ((q @ m.T)[:, :3] - p["p"])
            p["p"] = out


def j_of(human, j, bone, end="head"):
    b = human.meta["bones"][human.names.index(bone)]
    return j[b[end]]


# ------------------------------------------------------------- the motions
class Motion:
    def __init__(self, path):
        words = open(path).read().split()
        self.names, self.up, self.off, chans, stack = [], [], [], [], []
        i = 0
        end = False
        while words[i] != "MOTION":
            w = words[i]
            if w in ("ROOT", "JOINT"):
                self.names.append(words[i + 1])
                self.up.append(stack[-1] if stack else -1)
                self.off.append(None)
                chans.append(0)
                end = False
                i += 2
            elif w == "End":
                end = True
                i += 2
            elif w == "{":
                stack.append(-9 if end else len(self.names) - 1)
                i += 1
            elif w == "}":
                stack.pop()
                end = False
                i += 1
            elif w == "OFFSET":
                if not end:
                    self.off[-1] = np.array([float(x) for x in words[i + 1:i + 4]])
                i += 4
            elif w == "CHANNELS":
                chans[-1] = int(words[i + 1])
                i += 2 + chans[-1]
            else:
                i += 1
        n = int(words[i + 2])
        self.step = float(words[i + 5])
        d = np.array(words[i + 6:], float).reshape(n, -1)
        g, p, at = [], [], 0
        for k in range(len(self.names)):
            c = d[:, at:at + chans[k]]
            at += chans[k]
            z, y, x = np.radians(c[:, -3:]).T
            r = turns("z", z) @ turns("y", y) @ turns("x", x)
            if self.up[k] < 0:
                g.append(r)
                p.append(c[:, :3])
            else:
                u = self.up[k]
                g.append(g[u] @ r)
                p.append(p[u] + (g[u] @ self.off[k]))
        self.g, self.p = np.stack(g, 1), np.stack(p, 1)


def turns(axis, a):
    c, s, o, l = np.cos(a), np.sin(a), np.zeros_like(a), np.ones_like(a)
    m = {"x": [l, o, o, o, c, -s, o, s, c], "y": [c, o, s, o, l, o, -s, o, c], "z": [c, -s, o, s, c, o, o, o, l]}[axis]
    return np.stack(m, -1).reshape(-1, 3, 3)


def nearest(m):
    u, _, v = np.linalg.svd(m)
    return u @ v


RATE = 30


def clip(path, begin=None, end=None, loop=True, turn=None):
    """How each of our bones is turned from CMU's first, straight stance, 30
    times a second, facing +z and going that way."""
    m = Motion(path)
    k = [m.names.index(n) for n in JOINTS]
    g = m.g[:, k] @ np.transpose(m.g[0, k], (0, 2, 1))[None]
    first = m.p[0, k]
    p = m.p[:, 0]
    legs = np.linalg.norm(m.p[0, m.names.index("LeftUpLeg")] - m.p[0, m.names.index("LeftFoot")])
    fps = 1 / m.step
    lo, hi = int((begin or 0.05) * fps), len(g) if end is None else int(end * fps)
    g, p = g[max(lo, 1):hi], p[max(lo, 1):hi]
    if loop:
        # one stride and its other foot: where the pose comes round again
        feet = g[:, [14, 15, 18, 19, 7, 11]].reshape(len(g), -1)
        best = None
        for s in range(0, len(g) // 2, 2):
            for l in range(int(0.45 * fps), int(1.3 * fps)):
                if s + l + 2 >= len(g):
                    break
                e = np.abs(feet[s] - feet[s + l]).mean() + 2 * np.abs((feet[s + 2] - feet[s]) - (feet[s + l + 2] - feet[s + l])).mean()
                e += 0.10 * abs(p[s, 1] - p[s + l, 1]) / legs
                if best is None or e < best[0]:
                    best = (e, s, l)
        e, s, l = best
        # ease the end into the beginning
        n = l
        f = (np.arange(n + 1) / n)[:, None, None, None]
        a, b = g[s:s + n + 1], None
        back = g[s] @ np.transpose(g[s + n], (0, 2, 1))
        fix = np.stack([slerp(back, float(x)) for x in np.arange(n + 1) / n])
        g = fix @ a
        p = p[s:s + n + 1]
        go = p[-1] - p[0]
        go[1] = 0
        rise = p[-1, 1] - p[0, 1]
        p = p - p[0] - go * f[:, 0, 0] - np.array([0, rise, 0]) * f[:, 0, 0] + np.array([0, p[0, 1], 0])
        # sway about the middle
        p[:, [0, 2]] -= p[:-1, [0, 2]].mean(0)
        way = np.arctan2(go[0], go[2])
        speed = np.linalg.norm(go) / (n / fps) / legs
        print(f"  {os.path.basename(path)}: stride {n / fps:.2f} s, seam {e:.3f}, {speed * 0.86:.1f} m/s")
    else:
        way = 0.0
        speed = 0.0
        p = p - np.array([1, 0, 1]) * p[0]
    if turn is not None:
        way = turn
    r = turns("y", np.array([-way]))[0]
    g, p = r @ g, p @ r.T
    if not loop:
        p = p - np.array([1, 0, 1]) * p[0]
    n = max(2, round((len(g) - 1) / fps * RATE))
    at = np.linspace(0, len(g) - 1, n + 1)
    i = np.minimum(at.astype(int), len(g) - 2)
    f = (at - i)[:, None]
    g = nearest(g[i] * (1 - f[..., None, None]) + g[i + 1] * f[..., None, None])
    p = p[i] * (1 - f) + p[i + 1] * f
    return dict(g=g, p=p / legs, first=first / legs, long=(len(at) - 1) / RATE, speed=speed, loop=loop)


def slerp(r, f):
    """This share of a turn, bone by bone."""
    from scipy.spatial.transform import Rotation
    return Rotation.from_rotvec(Rotation.from_matrix(r).as_rotvec() * f).as_matrix()


# Where a captured motion becomes ours: file, from and to in seconds, whether
# it goes round, and how far to tip the head down. Everyone gets the ones that
# go round; the rest only those named.
CLIPS = [
    ("run_a", "09_01", None, None, True, 14), ("run_b", "09_05", None, None, True, 14), ("run_c", "16_55", None, None, True, 0),
    ("run_d", "78_06", None, None, True, 0), ("jog_a", "35_22", None, None, True, 6), ("jog_b", "16_35", None, None, True, 0),
]
ONCE = [
    # what it is, the pieces it's put together from (file, from, to, how much faster), and who does it
    ("slip", [("90_17", 2.25, 3.75, 1.15), ("111_06", 1.6, 9.6, 1.9)], ["luis", "nora", "pete", "jo"]),
    ("cries", [("79_72", 0.7, 6.9, 0.8)], ["mei"]),
    ("shaken", [("80_45", 1.2, 11.6, 0.9)], ["nora"]),
    ("stares", [("77_02", 0.6, 7.2, 0.7)], ["ray", "gus", "ana", "walt"]),
    ("waits", [("40_10", 0.5, 6.0, 0.7)], ["amos", "tess", "hal", "ruth", "walt", "dom"]),
    ("drives", None, None),
]


def clips(folder):
    """Every motion, in the order the game knows them by: each run, then the
    same looking back over a shoulder; then the ones that happen once."""
    out = []
    for n, (name, f, lo, hi, _, nod) in enumerate(CLIPS):
        c = clip(f"{folder}/{f}.bvh", lo, hi)
        for b in (4, 5):
            c["g"][:, b] = about([1, 0, 0], np.radians(nod * (0.5 if b == 4 else 1))) @ c["g"][:, b]
        out.append((name, c, None))
        # the shoulders go some of the way, the head the rest
        back = dict(c, g=c["g"].copy())
        s = 1 if n % 2 else -1
        for b, a in ((2, 10), (3, 24), (4, 52), (5, 82)):
            back["g"][:, b] = about([0, 1, 0], s * np.radians(a)) @ c["g"][:, b]
        for b in list(range(6, 14)):
            back["g"][:, b] = about([0, 1, 0], s * np.radians(20)) @ c["g"][:, b]
        out.append((name + "_back", back, None))
    for name, parts, who in ONCE:
        if parts is None:
            out.append((name, driving(out[0][1]["first"]), None))
            continue
        c = None
        for f, lo, hi, fast in parts:
            d = clip(f"{folder}/{f}.bvh", lo, hi, False)
            n = max(2, round(d["long"] * RATE / fast))
            at = np.linspace(0, len(d["g"]) - 1, n + 1)
            i = np.minimum(at.astype(int), len(d["g"]) - 2)
            k = (at - i)[:, None]
            d["g"] = nearest(d["g"][i] * (1 - k[..., None, None]) + d["g"][i + 1] * k[..., None, None])
            d["p"] = d["p"][i] * (1 - k) + d["p"][i + 1] * k
            c = d if c is None else after(c, d)
        c["long"] = (len(c["g"]) - 1) / RATE
        out.append((name, c, who))
    return out


def after(a, b, over=8):
    """One motion after another: turned to lie the same way, and eased across."""
    face = lambda g: np.arctan2(*(g[0] @ [0, 0, 1])[[0, 2]])
    r = turns("y", np.array([face(a["g"][-1]) - face(b["g"][0])]))[0]
    g, p = r @ b["g"], b["p"] @ r.T
    p = p + (a["p"][-over] - p[0]) * [1, 0, 1]
    k = np.linspace(0, 1, over)
    k = (k * k * (3 - 2 * k))
    gm = nearest(a["g"][-over:] * (1 - k)[:, None, None, None] + g[:over] * k[:, None, None, None])
    pm = a["p"][-over:] * (1 - k)[:, None] + p[:over] * k[:, None]
    return dict(a, g=np.concatenate([a["g"][:-over], gm, g[over:]]), p=np.concatenate([a["p"][:-over], pm, p[over:]]))


def driving(first):
    """Hands on the wheel. Nobody was captured doing this, so it's made up."""
    kids = {b: [k for k in range(len(BONES)) if PARENT[k] == b][:1] for b in range(len(BONES))}
    g = np.tile(np.eye(3), (3, len(BONES), 1, 1))
    lie = {0: None, 7: (.22, -.62, .75), 8: (-.18, .30, .93), 9: (-.35, .25, .9), 14: (.14, .16, 1), 15: (.0, -.72, .69), 16: (.1, -.1, 1), 17: (.1, .1, 1)}
    for b, way in lie.items():
        if way is None:
            continue
        for k, s in ((b, 1), (b + 4, -1)):
            there = first[kids[k][0]] - first[k] if kids[k] else first[k] - first[PARENT[k]]
            g[:, k] = between(there, np.array([way[0] * s, way[1], way[2]]))
    for b, a in ((0, -16), (1, -14), (2, -8), (3, -2), (4, 8), (5, 6)):
        g[:, b] = about([1, 0, 0], np.radians(a))
    return dict(g=g, p=np.zeros((3, 3)), first=first, long=2 / RATE, speed=0.0, loop=False)


PALMS = -1.0


def posed(c, j, human):
    """A motion on one body: a turn and a move for every bone, each moment."""
    at = np.array([j_of(human, j, s) for s in STARTS]) * 0.1
    n = len(BONES)
    align = []
    for b in range(n):
        # collars lie their own way in every body
        if b <= 5 or b in (6, 10):
            align.append(about([0, 0, 1], {6: -.12, 10: .12}.get(b, 0.0)))
            continue
        # which way it lies here, and which way it did as CMU stood
        here = j_of(human, j, POINTS[b]) * 0.1 - at[b] if POINTS[b] else np.array([0, 1, 0])
        kids = [k for k in range(n) if PARENT[k] == b]
        there = c["first"][kids[0]] - c["first"][b] if kids else None
        align.append(between(here, there) if there is not None else align[-1])
    # CMU stands with palms down; ours turn in as they come up from the side
    for b, a in ((8, .5), (9, 1.0), (12, -.5), (13, -1.0)):
        along = align[b] @ (j_of(human, j, POINTS[b]) * 0.1 - at[b])
        align[b] = about(along, PALMS * a) @ align[b]
    align = np.array(align)
    legs = np.linalg.norm(at[14] - at[15]) + np.linalg.norm(at[15] - at[16])
    r = c["g"] @ align[None]
    p = np.zeros((len(r), n, 3))
    p[:, 0] = c["p"] * legs
    for b in range(1, n):
        u = PARENT[b]
        p[:, b] = p[:, u] + r[:, u] @ (at[b] - at[u])
    return r, p - np.einsum("tbij,bj->tbi", r, at)


def stand(parts, r, t):
    """The corners of someone at one moment."""
    out = []
    for p in parts:
        q = p["p"] * 0.1
        out.append(np.einsum("vb,vbj->vj", p["b"], np.einsum("bij,vj->vbi", r, q) + t[None]))
    return out


def ready(human, look):
    parts, j = dress(human, look)
    curl(human, j, parts)
    for p in parts:
        w = p["w"] @ human.merge
        # four bones at most
        cut = np.sort(w, 1)[:, -4:-3]
        w = np.where(w >= cut, w, 0)
        p["b"] = w / w.sum(1, keepdims=True)
    return parts, j


# ----------------------------------------------------------- how they look
CELL = 256


def picture(data, name, size=None):
    for e in (".png", ".jpg"):
        if os.path.exists(f"{data}/textures/{name}{e}"):
            im = Image.open(f"{data}/textures/{name}{e}").convert("RGBA")
            return im if size is None else im.resize((size, size), Image.LANCZOS)
    return None


def pieces(t, n):
    """Which joined-up piece each corner belongs to."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    e = np.concatenate([t[:, [0, 1]], t[:, [1, 2]]])
    return connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (n, n)), False)[1]


# what isn't to be dyed: suits and dark things only come in dark colours
DARK = {"toigo_suit_with_dinner_jacket", "toigo_female_suit"}
# where the shirt under a suit's jacket is on its picture: left, top, right, bottom
SHIRTS = {"toigo_suit_with_dinner_jacket": (0.38, 0.37, 0.70, 0.67), "toigo_female_suit": (0.60, 0.0, 1.0, 0.30)}
PRINTED = {"male_casualsuit02", "male_casualsuit04", "male_casualsuit06", "female_casualsuit01", "female_casualsuit02"}


def cloth(data, look, part, size=1024):
    """The cloth with its shirt (or all of it, for a dress) gone gray to be
    dyed, any maker's badge taken off; and its weave with where to dye."""
    from PIL import ImageDraw
    n = part["tex"]
    was = np.asarray(picture(data, n, size).convert("RGB")).astype(float) / 255
    w = look["wears"]
    gray = np.asarray(picture(data, n + ("_solid" if w in PRINTED or w in DARK else "_dye"), size).convert("RGB")).astype(float).mean(-1, keepdims=True) / 255
    gray = np.repeat(np.clip(gray / np.median(gray) * 0.86, 0, 1), 3, -1)
    lab = pieces(part["t"], len(part["p"]))
    y = part["p"][:, 1]
    low = np.full(lab.max() + 1, 1e9)
    high = -low
    np.minimum.at(low, lab, y)
    np.maximum.at(high, lab, y)
    top = part["p"][:, 1].max()
    knee = top - 9.5
    # trousers and shorts stay as they are: they start at the waist and go down
    legs = (high < top - 3.2) & (high > top - 7.5) & (low < top - 6.0)
    dye = ~legs if w not in DARK else np.ones_like(legs)
    if w in SHIRTS:
        # the shirt under a jacket stays white
        x0, y0, x1, y1 = SHIRTS[w]
        for k in range(len(low)):
            c = part["uv"][part["uvt"][lab[part["t"][:, 0]] == k]].reshape(-1, 2)
            if len(c) and x0 < c[:, 0].mean() < x1 and y0 < 1 - c[:, 1].mean() < y1:
                dye[k] = False
    if w == "male_worksuit01":
        # only the shirt under the overalls
        c = np.array([was[np.clip(((1 - part["uv"][part["uvt"][lab[part["t"][:, 0]] == k]][:, 0, 1]) * size).astype(int), 0, size - 1), np.clip((part["uv"][part["uvt"][lab[part["t"][:, 0]] == k]][:, 0, 0] * size).astype(int), 0, size - 1)].mean(0) if (lab[part["t"][:, 0]] == k).any() else np.zeros(3) for k in range(len(low))])
        dye = c.min(1) > 0.62
    m = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(m)
    value = 128 if w in DARK else 255
    tris = part["uv"][part["uvt"][dye[lab[part["t"][:, 0]]]]]
    if w == "male_casualsuit01":
        # all in one piece: only the shirt's parts of the picture
        c = tris.mean(1)
        tris = tris[((c[:, 0] < 0.355) & (c[:, 1] < 0.72)) | ((c[:, 0] > 0.715) & (c[:, 1] < 0.81))]
    for tri in tris:
        xy = [(u * size, (1 - v) * size) for u, v in tri]
        d.polygon(xy, fill=value, outline=value)
        d.line(xy + xy[:1], fill=value, width=5)
    mask = np.asarray(m).astype(float) / 255
    on = (mask > 0.1)[..., None]
    color = np.where(on, gray, was)
    weave = picture(data, n + "_normal", 1024)
    weave = np.full((size, size, 3), [.5, .5, 0.0]) if weave is None else np.asarray(weave.convert("RGB").resize((size, size), Image.LANCZOS)).astype(float) / 255
    weave[..., 2] = mask
    return color, weave


def skin(data, name, size=1024):
    im = picture(data, name).convert("RGB")
    n = im.width
    a = round(size * WIDE)
    sheet = Image.new("RGB", (size, size))
    sheet.paste(im.resize((size - a, size), Image.LANCZOS), (0, 0))
    sheet.paste(im.resize((a, size), Image.LANCZOS, (HEAD[0] * n, (1 - HEAD[3]) * n, HEAD[2] * n, (1 - HEAD[1]) * n)), (size - a, 0))
    im = np.asarray(sheet).astype(float) / 255
    # inside the mouth it's dark
    red = np.clip((im[..., 0] - 1.55 * np.maximum(im[..., 1], im[..., 2]) - 0.08) * 12, 0, 1)[..., None]
    from scipy.ndimage import gaussian_filter
    red = gaussian_filter(red, (3, 3, 0))
    red = np.where(gaussian_filter((red > .5).astype(float), (14, 14, 0)) > .5, 1.0, 0.0)
    return im * (1 - 0.86 * gaussian_filter(red, (2, 2, 0)))


def strands(g):
    """Which way the hair lies at each spot of its picture: twice the angle,
    as a cosine and a sine, so that either way along it is the same."""
    from scipy.ndimage import gaussian_filter
    h = g - gaussian_filter(g, 5)
    y, x = np.gradient(gaussian_filter(h, 0.8))
    xx, yy, xy = (gaussian_filter(a, 7) for a in (x * x, y * y, x * y))
    # across them is where it changes most
    c, s = yy - xx, -2 * xy
    n = np.hypot(c, s) + 1e-9
    return np.stack([c / n, s / n], -1) * 0.5 + 0.5


def bits(data):
    """Shoes, brows and eyes on one sheet, sixteen squares."""
    out = Image.new("RGBA", (CELL * 4, CELL * 4))
    names = [f"outfit_shoes0{i}" for i in range(1, 5)] + [f"eyebrows_{b}" for b in BROWS] + [f"eyes_{e}" for e in EYES] + ["teeth_teeth_base"] + [f"eyelashes_eyelashes0{i}" for i in (1, 2, 3)]
    for i, n in enumerate(names):
        im = picture(data, n, CELL)
        if n.startswith(("eyebrows", "eyelashes")):
            a = np.asarray(im).copy()
            a[..., :3] = 0
            im = Image.fromarray(a)
        else:
            im.putalpha(255)
        out.paste(im, (i % 4 * CELL, i // 4 * CELL))
    return out, names


# ------------------------------------------------------------- the meshes
SKIN, CLOTH, HAIR, BITS = 0, 1, 2, 3
# how many triangles each part may have, near, further off, and far down the street
SIZES = {"cloth": (9000, 1700, 420), "skin": (6500, 900, 160), "hair": (4200, 1100, 260), "shoe": (1300, 300, 60), "brow": (200, 0, 0), "eye": (180, 60, 0), "teeth": (700, 0, 0), "lash": (300, 0, 0)}


def normals(p, t):
    n = np.zeros_like(p)
    f = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    for i in range(3):
        np.add.at(n, t[:, i], f)
    return n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-12)


def lighter(p, t, uv, most):
    """Fewer triangles, by Blender's Decimate, keeping where the picture goes."""
    import bpy
    m = bpy.data.meshes.new("m")
    m.from_pydata(p.tolist(), [], t.tolist())
    m.uv_layers.new(name="uv").data.foreach_set("uv", uv.reshape(-1, 2).astype(np.float32).ravel())
    m.validate()
    o = bpy.data.objects.new("o", m)
    bpy.context.scene.collection.objects.link(o)
    d = o.modifiers.new("d", "DECIMATE")
    d.ratio = most / len(t)
    d.use_collapse_triangulate = True
    e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    q = np.zeros(len(e.vertices) * 3, np.float32)
    e.vertices.foreach_get("co", q)
    tri = np.zeros(len(e.polygons) * 3, np.int32)
    e.loops.foreach_get("vertex_index", tri)
    u = np.zeros(len(e.loops) * 2, np.float32)
    e.uv_layers[0].data.foreach_get("uv", u)
    o.to_mesh_clear()
    bpy.data.objects.remove(o)
    bpy.data.meshes.remove(m)
    return q.reshape(-1, 3).astype(float), tri.reshape(-1, 3), u.reshape(-1, 3, 2).astype(float)


def shade(parts, poses):
    """How open each corner is, over a few moments of a run."""
    from embreex import mesh_construction, rtcore_scene
    n = 40
    i = np.arange(n) + 0.5
    z, a = np.sqrt(i / n), i * 2.39996
    way = np.stack([np.sqrt(1 - z * z) * np.cos(a), np.sqrt(1 - z * z) * np.sin(a), z], 1)
    got = 0
    for r, t in poses:
        at = stand(parts, r, t)
        v, tri, o = np.concatenate(at), [], 0
        for p, q in zip(parts, at):
            if p["kind"] not in ("brow", "lash"):
                tri.append(p["t"] + o)
            o += len(q)
        s = rtcore_scene.EmbreeScene()
        mesh_construction.TriangleMesh(s, v[np.concatenate(tri)].astype(np.float32))
        nn = np.concatenate([normals(q, p["t"]) for p, q in zip(parts, at)])
        side = np.cross(nn, np.where(np.abs(nn[:, :1]) > .8, [[0, 1, 0]], [[1, 0, 0]]))
        side /= np.linalg.norm(side, axis=1, keepdims=True) + 1e-9
        d = side[:, None] * way[None, :, :1] + np.cross(nn, side)[:, None] * way[None, :, 1:2] + nn[:, None] * way[None, :, 2:]
        o = np.repeat(v + nn * 0.004, n, 0).astype(np.float32)
        hit = s.run(o, d.reshape(-1, 3).astype(np.float32), dists=np.full(len(o), 0.7, np.float32), output=1)
        open_ = np.where(hit["primID"] >= 0, np.clip(hit["tfar"] / 0.7, 0, 1) ** 2, 1.0).reshape(-1, n).mean(1)
        got = got + open_
    got /= len(poses)
    return np.split(got, np.cumsum([len(p["p"]) for p in parts])[:-1])


def packed(p, n, ao, uv, b, w, kind, layer):
    """36 bytes a corner."""
    out = np.zeros(len(p), np.dtype([("p", "<f4", 3), ("n", "<i2", 4), ("uv", "<u2", 2), ("b", "u1", 4), ("w", "u1", 4), ("k", "u1", 4)]))
    out["p"] = p
    out["n"][:, :3] = np.round(n * 32767)
    out["n"][:, 3] = np.round(np.clip(ao, -1, 1) * 32767)
    out["uv"] = np.round(np.clip(uv, 0, 1) * 65535)
    out["b"], out["w"] = b, w
    out["k"] = [kind, layer, 0, 0]
    return out


def built(parts, sheets, size):
    """One size of someone as one mesh."""
    from scipy.spatial import cKDTree
    corners, tris, at = [], [], 0
    for p in parts:
        most = SIZES[p["kind"]][size]
        if most == 0:
            continue
        q, t = p["p"] * 0.1, p["t"]
        uv = p["uv"][p["uvt"]]
        n = normals(q, t)
        if len(t) > most:
            q2, t, uv = lighter(q, t, uv, most)
            near = cKDTree(q).query(q2)[1]
            q, n2 = q2, normals(q2, t)
            n = np.where((n2 * n[near]).sum(1, keepdims=True) > 0.3, n[near], n2)
        else:
            near = np.arange(len(q))
        kind, layer, cell = sheets[p["tex"]]
        uv = np.stack([uv[..., 0], 1 - uv[..., 1]], -1) % 1.0000001
        if cell is not None:
            uv = (np.clip(uv, .01, .99) + [cell % 4, cell // 4]) / 4
        key = np.concatenate([t.reshape(-1, 1), np.round(uv.reshape(-1, 2) * 16384)], 1).astype(np.int64)
        _, first, back = np.unique(key, axis=0, return_index=True, return_inverse=True)
        v = t.reshape(-1)[first]
        w = p["b"][near][v]
        b = np.argsort(-w, 1)[:, :4]
        w = np.take_along_axis(w, b, 1)
        w = np.round(w / w.sum(1, keepdims=True) * 255)
        w[:, 0] += 255 - w.sum(1)
        corners.append(packed(q[v], n[v], p["ao"][near][v], uv.reshape(-1, 2)[first], b, w, kind, layer))
        tris.append(back.reshape(-1, 3) + at)
        at += len(v)
    return np.concatenate(corners), np.concatenate(tris).astype(np.uint32)


def main():
    data, bvh, out = sys.argv[1:4]
    os.makedirs(f"{out}/people", exist_ok=True)
    human = Human(data)
    moves = clips(bvh)
    sheets = {}
    sheet, names = bits(data)
    sheet.save(f"{out}/people/bits.png", optimize=True)
    for i, n in enumerate(names):
        sheets[n] = (BITS, 0, i)
    count = {SKIN: 0, CLOTH: 0, HAIR: 0}
    everyone = []
    for look in LOOKS:
        parts, j = ready(human, look)
        for p in parts:
            if p["tex"] in sheets:
                continue
            kind = {"skin": SKIN, "cloth": CLOTH, "hair": HAIR}[p["kind"]]
            layer = count[kind]
            count[kind] += 1
            sheets[p["tex"]] = (kind, layer, None)
            as8 = lambda a: Image.fromarray(np.round(np.clip(a, 0, 1) * 255).astype(np.uint8))
            if kind == SKIN:
                as8(skin(data, p["tex"])).save(f"{out}/people/skin_{layer:02}.jpg", quality=90)
            elif kind == CLOTH:
                color, weave = cloth(data, look, p)
                as8(color).save(f"{out}/people/cloth_{layer:02}.jpg", quality=88)
                as8(weave).save(f"{out}/people/weave_{layer:02}.jpg", quality=86, subsampling=0)
            else:
                a = np.asarray(picture(data, p["tex"] + "_dye", 1024)).astype(float) / 255
                g = a[..., :3].mean(-1)
                g = g / max(np.percentile(g[a[..., 3] > .5], 90), .01)
                as8(np.concatenate([g[..., None], strands(g), a[..., 3:]], -1)).save(f"{out}/people/hair_{layer:02}.png")
        everyone.append((look, parts, j))
    # every bone of everyone, each moment
    rows, table = [], []
    for look, parts, j in everyone:
        legs = None
        for name, c, who in moves:
            if who and look["name"] not in who:
                table.append((0, 0))
                continue
            r, t = posed(c, j, human)
            if name == "run_a":
                sh = shade(parts, [(r[k], t[k]) for k in (0, 7, 14)])
                for p, s in zip(parts, sh):
                    p["ao"] = np.where(p["dark"], -1, s) if "dark" in p else s
            m = np.concatenate([r, t[..., None]], -1).reshape(len(r), -1)
            table.append((sum(len(x) for x in rows), len(r)))
            rows.append(m)
    at = [[j_of(human, j, s) * 0.1 for s in STARTS] for _, _, j in everyone]
    legs = [np.linalg.norm(a[14] - a[15]) + np.linalg.norm(a[15] - a[16]) for a in at]
    rows = np.concatenate(rows).astype(np.float16)
    head = struct.pack("<5I", len(LOOKS), len(moves), len(BONES), len(rows), RATE)
    head += np.array(table, "<u4").tobytes() + np.array(legs, "<f4").tobytes()
    head += np.array([[c["speed"], float(c["loop"])] for _, c, _ in moves], "<f4").tobytes()
    open(f"{out}/people.bin", "wb").write(zstandard.compress(head + rows.tobytes() + np.array(at, "<f4").tobytes(), 19))
    print("clips", [n for n, _, _ in moves], "rows", len(rows))
    body = struct.pack("<I", len(everyone) * 3)
    for look, parts, _ in everyone:
        said = []
        for s in range(3):
            v, t = built(parts, sheets, s)
            said.append((len(v), len(t)))
            body += struct.pack("<2I", len(v), len(t)) + v.tobytes() + t.tobytes()
        print(look["name"], said)
    open(f"{out}/people.z", "wb").write(zstandard.compress(body, 19))
    print("skins, cloths, hairs:", count)


if __name__ == "__main__":
    main()
