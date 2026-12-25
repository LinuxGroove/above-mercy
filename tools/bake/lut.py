"""The film grade the mockups use (AgX, medium high contrast) as a cube the
game looks colours up in: linear light in, by stops round middle grey, and
the screen's own values out."""
import glob
import sys

import numpy as np
import PyOpenColorIO as oc

n = 48
LO, HI = -12.0, 8.0
cfg = oc.Config.CreateFromFile(glob.glob("/root/dam/v/lib/python3.13/site-packages/bpy/*/datafiles/colormanagement/config.ocio")[0])
vp = oc.LegacyViewingPipeline()
vp.setDisplayViewTransform(oc.DisplayViewTransform(src="Linear Rec.709", display="sRGB", view="AgX"))
vp.setLooksOverrideEnabled(True)
vp.setLooksOverride("AgX - Medium High Contrast")
p = vp.getProcessor(cfg).getDefaultCPUProcessor()
s = np.linspace(LO, HI, n)
v = 0.18 * 2.0**s
v[0] = 0
b, g, r = np.meshgrid(v, v, v, indexing="ij")
a = np.ascontiguousarray(np.stack([r, g, b], -1).reshape(-1, 3).astype(np.float32))
p.applyRGB(a)
o = np.ones((n**3, 4), np.uint16)
o[:, :3] = (np.clip(a, 0, 1) * 65535 + 0.5).astype(np.uint16)
o[:, 3] = 65535
# half floats, since those filter everywhere
np.concatenate([np.clip(a, 0, 1), np.ones((n**3, 1), np.float32)], 1).astype(np.float16).tofile(sys.argv[1])
