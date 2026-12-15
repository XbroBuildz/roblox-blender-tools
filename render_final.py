"""Final 720p render of a fight scene to JPEG frames (resumable: finished frames are skipped).
blender -b scene.blend -P render_final.py -- FRAMES_DIR"""
import os
import sys

import bpy

out = sys.argv[sys.argv.index("--") + 1]
os.makedirs(out, exist_ok=True)
s = bpy.context.scene
s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = 1280, 720, 100
s.eevee.taa_render_samples = 16
s.render.use_motion_blur = True
s.render.image_settings.file_format = "JPEG"
s.render.image_settings.quality = 95
s.render.use_overwrite = False
s.render.use_placeholder = True
s.render.filepath = os.path.join(out, "f_")
print("FINAL frames", s.frame_start, "-", s.frame_end, "fps", s.render.fps)
bpy.ops.render.render(animation=True)
print("FINAL DONE")
