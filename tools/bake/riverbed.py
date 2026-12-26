"""Gives the river a bed. The bakes see the river as a flat lid, so the maps of
the canyon and the valley from above have no bottom under it; this slopes one
down from the banks and carries their stones and mud down with it.

    python riverbed.py ../../assets/bake      (after maps.py and town_light.py)"""
import sys

import numpy as np
from scipy import ndimage

OUT = sys.argv[1]
TOP = -7.5
for name, w, h, dot, x0 in (("above", 1024, 1024, 2200 / 1024, -1700), ("valley_above", 1024, 640, 1.25, 480)):
    path = f"{OUT}/{name}.rgba16f"
    a = np.fromfile(path, "<f2").reshape(h, w, 4).astype(np.float32)
    x = x0 + (np.arange(w) + 0.5) * dot
    river = (a[..., 3] < TOP + 0.02) & (x > 95)[None]
    # what sticks out of it is the water tower's foot and the like
    river = ndimage.binary_closing(river, iterations=2) & (a[..., 3] < TOP + 1.5) | river
    far, (j, i) = ndimage.distance_transform_edt(~ndimage.binary_dilation(~river, iterations=1) | False, return_indices=True)
    far *= dot
    rng = np.random.default_rng(4)
    lumps = sum(ndimage.zoom(rng.normal(0, 1, (h // k + 3, w // k + 3)), k, order=3)[:h, :w] * s for k, s in ((32, 0.5), (12, 0.35), (4, 0.2)))
    # bars and pools: some banks shelve gently, some drop straight off
    steep = 0.16 * np.exp(0.55 * lumps)
    deep = 3.4 * (1 - np.exp(-far * steep / 3.4)) * np.clip(1 + 0.25 * lumps, 0.4, 1.6)
    a[..., 3] = np.where(river, TOP - 0.05 - deep, a[..., 3])
    color = a[j, i, :3]
    # further out it's what came down with the water
    mud = np.median(color[river], 0)
    soft = np.stack([ndimage.gaussian_filter(color[..., k], 3) for k in range(3)], -1)
    t = np.clip(far / 14, 0, 1)[..., None]
    a[..., :3] = np.where(river[..., None], (soft * (1 - t) + mud * t), a[..., :3])
    a.astype("<f2").tofile(path)
    print(name, river.sum(), "dots of river,", np.round(np.percentile(TOP - a[river, 3], (10, 50, 90)), 2), "m deep, mud", np.round(mud, 2))
