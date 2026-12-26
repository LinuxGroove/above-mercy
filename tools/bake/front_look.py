"""Turns the water front_sim.py worked out into the front the game draws: one
sheet, seen slantwise from ahead and above, so that a face that leans over and
the flat water behind it are both only a depth from the same slanted plane.

    python front_look.py SIM_FOLDER OUT_FOLDER [cell in metres] [frames in the loop]

Writes OUT/front_shape.z (how far each spot stands off the plane, half floats)
and OUT/front_foam.z (how torn it is, how fast it goes down the valley and up,
and whether there's water there at all), each `frames` pictures of ACROSS by
ALONG, which go round in time and across the valley. Prints where the foot of
it stands across the street and its shape from the side, for flood.wesl."""
import glob
import os
import sys

import numpy as np
import zstandard
from scipy import ndimage

SIM, OUT = sys.argv[1], sys.argv[2]
CELL = float(sys.argv[3]) if len(sys.argv) > 3 else 0.4
LOOP = int(sys.argv[4]) if len(sys.argv) > 4 else 150
os.makedirs(OUT, exist_ok=True)

# the slant: `OUT_` points off the plane, down the valley and up, and `UP`
# along it, up the face and back over the top
SLANT = np.radians(37.0)
OUT_ = np.array([np.cos(SLANT), np.sin(SLANT)])
UP = np.array([-np.sin(SLANT), np.cos(SLANT)])
WIDE = 128.0
FROM, TALL = -8.0, 64.0
ACROSS, ALONG = int(round(WIDE / CELL)), int(round(TALL / CELL))

names = sorted(glob.glob(SIM + "/*.npz"))
FADE = max(min(30, len(names) - LOOP), 0)
print(len(names), "frames, a loop of", LOOP, "with", FADE, "to come round in", ACROSS, "x", ALONG, flush=True)


def sheet(name):
    """The outermost water along every line of sight, its foot and its shape."""
    f = np.load(name)
    dx, x0 = float(f["dx"]), float(f["x0"])
    full = f["full"].astype(np.float32) / 100
    # drops on their own are the spray's to draw
    soft = ndimage.gaussian_filter(full, 0.75, mode=("nearest", "nearest", "wrap"))
    solid = np.unpackbits(f["solid"], count=full.size).reshape(full.shape).astype(bool)
    # what stands in it is wet by what's round it, not a hole in it
    soft[:, 0] = np.maximum(soft[:, 0], soft[:, 1])
    marks, n = ndimage.label(soft > 0.30)
    if n > 1:
        size = np.bincount(marks.ravel())
        size[0] = 0
        soft[(marks != size.argmax()) & (marks > 0)] *= 0.2
    foam = ndimage.gaussian_filter(f["froth"].astype(np.float32) / 255 * full, 1.0) / (ndimage.gaussian_filter(full, 1.0) + 1e-3)
    go = [ndimage.gaussian_filter(f["go"][..., k].astype(np.float32) / 2 * full, 1.0) / (ndimage.gaussian_filter(full, 1.0) + 1e-3) for k in (0, 1)]
    return dx, x0, soft, foam, go, solid


def foot(soft, dx):
    """How far down the street the water is at each place across it."""
    wet = (soft[:, 1:max(int(3 / dx), 2) + 1] > 0.3).any(1)
    far = np.where(wet.any(0), wet.shape[0] - 1 - wet[::-1].argmax(0), 0)
    return (far + 0.5) * dx


loaded = []
feet, times, starts = [], [], []
for name in names[:LOOP + FADE]:
    dx, x0, soft, foam, go, solid = sheet(name)
    line = foot(soft, dx)
    feet.append(line)
    times.append(float(np.load(name)["t"]))
    starts.append(x0)
    loaded.append((soft, foam, go))
feet, times, starts = np.array(feet), np.array(times), np.array(starts)
# it goes down the street steadily; what's left is its shape
mid = np.median(feet + starts[:, None], 1)
speed, begin = np.polyfit(times, mid, 1)
print(f"it goes {speed:.1f} m/s, the foot within {np.abs(mid - speed * times - begin).max():.1f} m of that")
z_sim = (np.arange(feet.shape[1]) + 0.5) * dx - WIDE / 2
line = (feet + (starts - speed * times - begin)[:, None]).mean(0)
print("foot across:", " ".join(f"{z_sim[a]:.0f}:{line[a:a + max(1, int(8 / dx))].mean():.1f}" for a in range(0, len(line), max(1, int(8 / dx)))))

shape = np.zeros((LOOP + FADE, ALONG, ACROSS), np.float32)
look = np.zeros((LOOP + FADE, ALONG, ACROSS, 4), np.float32)
a = FROM + (np.arange(ALONG) + 0.5) * CELL
z = (np.arange(ACROSS) + 0.5) * CELL / dx - 0.5
profile = 0.0
for n, (soft, foam, go) in enumerate(loaded):
    start = starts[n] - speed * times[n] - begin
    step = dx / 2
    off = np.arange(62.0, -62.0, -step)
    px = (a[:, None] * UP[0] + off[None] * OUT_[0] - start) / dx - 0.5
    # cells start a cell under the ground
    py = (a[:, None] * UP[1] + off[None] * OUT_[1]) / dx + 0.5
    # every slice across the valley is looked at along the same lines
    got = np.stack([ndimage.map_coordinates(soft[:, :, k], (px, py), order=1, mode="constant") for k in range(soft.shape[2])], -1)
    # nothing is known behind the box, but there's water there up to its top
    back = px < 1.0
    if back.any():
        col = soft[2:6].mean(0)
        got[back] = np.stack([np.interp(py[back], np.arange(col.shape[0]), col[:, k]) for k in range(col.shape[1])], -1)
    under = py < 0.5
    hit = (got > 0.38) | under[..., None]
    first = hit.argmax(1)
    f1 = np.take_along_axis(got, first[:, None], 1)[:, 0]
    f0 = np.take_along_axis(got, np.maximum(first - 1, 0)[:, None], 1)[:, 0]
    part = np.clip((0.38 - f0) / np.maximum(f1 - f0, 1e-3), 0, 1)
    wet = ~np.take_along_axis(under[..., None] & (got <= 0.38), first[:, None], 1)[:, 0]
    part = np.where(wet, part, 1.0)
    d = 62.0 - (first - 1 + part) * step
    # to the game's cells across, going round
    zi = np.floor(z).astype(int)
    zf = (z - zi).astype(np.float32)
    n_z = d.shape[1]
    across = lambda v: v[:, zi % n_z] * (1 - zf) + v[:, (zi + 1) % n_z] * zf
    shape[n] = across(d)
    # what it's like a little under its skin
    ix = (a[:, None] * UP[0] + (d - dx) * OUT_[0] - start) / dx - 0.5
    iy = (a[:, None] * UP[1] + (d - dx) * OUT_[1]) / dx + 0.5
    iz = np.broadcast_to(np.arange(n_z), d.shape)
    for c, v in enumerate((foam, go[0], go[1])):
        look[n, ..., c] = across(ndimage.map_coordinates(v, (np.clip(ix, 2, None), iy, iz), order=1, mode="nearest"))
    look[n, ..., 3] = across(wet.astype(np.float32))
    profile = profile + d.mean(1)
    if n % 20 == 0:
        print(n, flush=True)
profile /= len(loaded)

for k in range(FADE):
    # the end of it turns into the beginning
    f = (k + 1) / (FADE + 1)
    f = f * f * (3 - 2 * f)
    shape[k] = shape[k] * f + shape[LOOP + k] * (1 - f)
    look[k] = look[k] * f + look[LOOP + k] * (1 - f)
shape, look = shape[:LOOP], look[:LOOP]
print("foam", np.percentile(look[..., 0][look[..., 3] > 0.5], (5, 25, 50, 75, 95)).round(2))
look[..., 1] = (look[..., 1] - 8.0) / 40.0
look[..., 2] = (look[..., 2] + 20.0) / 40.0
pack = zstandard.ZstdCompressor(level=19, threads=-1)
open(OUT + "/front_shape.z", "wb").write(pack.compress(shape.astype(np.float16).tobytes()))
open(OUT + "/front_foam.z", "wb").write(pack.compress(np.clip(np.round(look * 255), 0, 255).astype(np.uint8).tobytes()))
for name in ("front_shape.z", "front_foam.z"):
    print(name, os.path.getsize(f"{OUT}/{name}") / 1e6, "MB")
# its shape from the side
print("side:", " ".join(f"({a[i] * UP[0] + profile[i] * OUT_[0]:.1f}, {a[i] * UP[1] + profile[i] * OUT_[1]:.1f})" for i in range(0, ALONG, max(1, int(3 / CELL)))))
