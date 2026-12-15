"""Render stills for checking: blender -b file.blend -P preview_frames.py -- OUTDIR 100,200,300 [pct] [debug]"""
import bpy, sys, os, math
from mathutils import Vector
argv = sys.argv[sys.argv.index("--") + 1:]
out, frames = argv[0], [int(x) for x in argv[1].split(",")]
pct = int(argv[2]) if len(argv) > 2 else 50
debug = len(argv) > 3 and argv[3]
s = bpy.context.scene
s.render.resolution_percentage = pct
s.eevee.taa_render_samples = 6
s.render.use_motion_blur = False
s.render.image_settings.file_format = "JPEG"
os.makedirs(out, exist_ok=True)
rigs = [bpy.data.objects[n] for n in s["rig_order"]]
if debug:
    s.timeline_markers.clear()
    s.use_nodes = False
    cd = bpy.data.cameras.new("Dbg"); cd.lens = 40
    cam = bpy.data.objects.new("Dbg", cd); s.collection.objects.link(cam); s.camera = cam
for f in frames:
    s.frame_set(f)
    if debug:
        bpy.context.view_layer.update()
        pts = [r.matrix_world @ r.pose.bones["UpperTorso"].head for r in rigs]
        if debug in ("G", "P"):
            mid = pts[0 if debug == "G" else 1]; u = (pts[1] - pts[0]); dist = 9
        else:
            mid = (pts[0] + pts[1]) / 2; u = pts[1] - pts[0]; dist = max(11, u.length * 1.6)
        u.z = 0; u.normalize(); v = Vector((0, 0, 1)).cross(u)
        if debug == "top":
            cam.location = mid + Vector((0, 0, 16)) - v * 0.01
        elif debug == "front":
            cam.location = mid + u * 3 - v * dist * 0.8 + Vector((0, 0, 1.5))
        else:
            cam.location = mid - v * dist + Vector((0, 0, 0.8))
        cam.rotation_euler = (mid - cam.location).to_track_quat("-Z", "Y").to_euler()
    s.render.filepath = os.path.join(out, f"f{f:04d}.jpg")
    bpy.ops.render.render(write_still=True)
print("PREVIEWS DONE")
