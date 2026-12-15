"""
Put rendered frames + music together into an MP4 (H.264 + AAC) using Blender's video editor.

  blender -b --python assemble_video.py -- <frames_dir> <music.wav> <out.mp4> [fps]
"""

import os
import sys

import bpy

frames_dir, music, out = sys.argv[sys.argv.index("--") + 1:][:3]
fps = int(sys.argv[sys.argv.index("--") + 4]) if len(sys.argv) > sys.argv.index("--") + 4 else 24

files = sorted(f for f in os.listdir(frames_dir) if f.lower().endswith(".png"))
if not files:
    raise SystemExit("No frames in " + frames_dir)

scene = bpy.context.scene
scene.render.fps = fps
scene.sequence_editor_create()
seq = scene.sequence_editor.sequences
strip = seq.new_image("Frames", os.path.join(frames_dir, files[0]), channel=1, frame_start=1)
for f in files[1:]:
    strip.elements.append(f)
snd = seq.new_sound("Music", music, channel=2, frame_start=1)
scene.frame_start = 1
scene.frame_end = len(files)

first = bpy.data.images.load(os.path.join(frames_dir, files[0]))
scene.render.resolution_x, scene.render.resolution_y = first.size
scene.render.resolution_percentage = 100
r = scene.render
r.image_settings.file_format = "FFMPEG"
r.ffmpeg.format = "MPEG4"
r.ffmpeg.codec = "H264"
r.ffmpeg.constant_rate_factor = "HIGH"
r.ffmpeg.ffmpeg_preset = "GOOD"
r.ffmpeg.audio_codec = "AAC"
r.ffmpeg.audio_bitrate = 192
r.ffmpeg.audio_channels = "STEREO"
r.ffmpeg.audio_mixrate = 44100
r.filepath = out
r.use_file_extension = False
bpy.ops.render.render(animation=True)
print(f"Wrote {out}: {len(files)} frames, {len(files) / fps:.1f}s, {first.size[0]}x{first.size[1]}")
