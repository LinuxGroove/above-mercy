"""The sky as the light sees it: the storm sky over the canyon as one wide
picture of radiance (longitude across from +x toward +y, height up), without
the sun's disc."""
import sys

sys.path.insert(0, "/root/dam")
import S
from S import *

S.reset()
sky("s", 62, 31, cloud="skyC", rot=0, dustI=1.6)
bpy.data.objects.remove(bpy.data.objects["sun"])
c = bpy.data.cameras.new("c")
c.type = "PANO"
c.panorama_type = "EQUIRECTANGULAR"
o = link(bpy.data.objects.new("c", c))
o.location = (0, 0, 250)
# looks along +x with z up
o.rotation_euler = (math.pi / 2, 0, -math.pi / 2)
S.sc.camera = o
r = S.sc.render
w = int(sys.argv[2])
r.resolution_x, r.resolution_y = w, w // 2
r.resolution_percentage = 100
r.use_border = r.use_crop_to_border = True
r.border_min_x, r.border_max_x, r.border_min_y, r.border_max_y = 0, 1, 0.48, 1
S.sc.cycles.samples = 4
S.sc.cycles.use_denoising = False
r.image_settings.file_format = "OPEN_EXR"
r.image_settings.color_depth = "16"
r.image_settings.color_mode = "RGB"
r.filepath = sys.argv[1]
bpy.ops.render.render(write_still=True)
