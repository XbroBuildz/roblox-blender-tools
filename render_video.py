"""
Render an already set-up swing video .blend (cameras and cuts in place) to PNG frames.

  blender -b "<scene>.blend" -P render_video.py -- <percent> <frames_dir>

mode "720" or "1080" renders final quality (16 samples); a number like "40" is a fast preview at that % of 1080p.
"""

import os
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
mode = argv[0]                      # "720", "1080", or a preview percent of 1080p like "40"
frames_dir = argv[1]
percent = 100 if mode in ("720", "1080") else int(mode)
os.makedirs(frames_dir, exist_ok=True)

scene = bpy.context.scene
scene.render.resolution_x, scene.render.resolution_y = (1280, 720) if mode == "720" else (1920, 1080)
scene.render.resolution_percentage = percent
scene.eevee.taa_render_samples = 16 if percent >= 100 else 8
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = os.path.join(frames_dir, "frame_")
scene.frame_start, scene.frame_end = 1, 480
bpy.ops.render.render(animation=True)
print("Rendered frames to", frames_dir)
