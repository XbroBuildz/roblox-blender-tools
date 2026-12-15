"""
Low-res scenery stills of a fight set around its fight spot (0, 0, ring top):

    blender -b set.blend -P tools/map_stills.py -- <out dir> [--w 640] [--tag name]

Five views: side-on at fighter height (how the fight cameras see it), reverse, low wide, high, far overview.
"""
import math
import os
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
OUT = argv[0]
opt = {argv[i][2:]: argv[i + 1] for i in range(1, len(argv) - 1, 2)}
os.makedirs(OUT, exist_ok=True)
scene = bpy.context.scene
TOP = float(scene["ring_top"])
tag = opt.get("tag", scene.get("map", "map"))
w = int(opt.get("w", 640))
scene.render.resolution_x, scene.render.resolution_y = w, w * 9 // 16
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
if scene.render.engine.startswith("BLENDER_EEVEE"):
    scene.eevee.taa_render_samples = 24
    if hasattr(scene.eevee, "use_volumetric_shadows"):
        scene.eevee.use_volumetric_shadows = True
scene.render.use_motion_blur = False

cd = bpy.data.cameras.new("StillCam")
cam = bpy.data.objects.new("StillCam", cd)
scene.collection.objects.link(cam)
scene.camera = cam
cd.clip_end = 3000
look = Vector((0, 0, TOP + 2.6))
views = [("1_side", (0, -17, TOP + 3.2), 30), ("2_reverse", (0, 17, TOP + 3.2), 30),
         ("3_lowwide", (-11, -19, TOP + 1.4), 18), ("4_high", (24, -38, TOP + 20), 24),
         ("5_overview", (90, -150, TOP + 85), 28)]
for name, loc, lens in views:
    cam.location = loc
    cam.rotation_euler = (look - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cd.lens = lens
    scene.render.filepath = os.path.join(OUT, f"{tag}_{name}.png")
    bpy.ops.render.render(write_still=True)
    print("STILL", scene.render.filepath)
print("STILLS DONE", tag)
