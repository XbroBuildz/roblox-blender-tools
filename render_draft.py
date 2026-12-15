"""Fast low-res draft of a fight scene:
   blender -b scene.blend -P render_draft.py -- FRAMES_DIR [percent_of_720p] [first_frame last_frame]
Give a frame range to re-render only part of an existing draft (the other frames are left as they are)."""
import os
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
out = argv[0]
pct = int(argv[1]) if len(argv) > 1 else 50
os.makedirs(out, exist_ok=True)
s = bpy.context.scene
s.render.resolution_x, s.render.resolution_y = 1280, 720
s.render.resolution_percentage = pct
s.eevee.taa_render_samples = 6
s.render.use_motion_blur = False
s.render.image_settings.file_format = "JPEG"
s.render.image_settings.quality = 88
s.render.filepath = os.path.join(out, "f_")
if len(argv) > 3:
    s.frame_start, s.frame_end = int(argv[2]), int(argv[3])
print("DRAFT frames", s.frame_start, "-", s.frame_end, "fps", s.render.fps)
bpy.ops.render.render(animation=True)
print("DRAFT DONE")
