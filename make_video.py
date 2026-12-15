"""
Set up the 4-shot edit on the detailed swing scene and render it.

  blender -b swing_scene_detailed.blend -P make_video.py -- <scene_out.blend> [render] [percent]

Shots (5 s each, cut on the music's chord changes):
  1  1-120    wide, front: warm sunset light on him and the tree, slow push-in
  2  121-240  side profile: the swing arc with the lake and sun behind, slow drift
  3  241-360  ride-along: camera rides the swing, close on his face and the ice cream
  4  361-480  behind, low: silhouette against the sunset, crane up
Frames go to renders/frames/; assemble_video.py adds the music.
"""

import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else ""
DO_RENDER = len(argv) > 1 and argv[1] == "render"
PERCENT = int(argv[2]) if len(argv) > 2 else 100

scene = bpy.context.scene
pivot = bpy.data.objects["SwingPivot"]
_order = list(scene.get("rig_order", []))
RIGS = [bpy.data.objects[n] for n in _order] if _order else [o for o in bpy.data.objects if o.type == "ARMATURE"]
COUPLE = len(RIGS) == 2
P0 = pivot.location.copy()
bar_z, seat_y = P0.z, P0.y
ground_z = bpy.data.meshes["Lawn"].vertices[0].co.z
seat_top = max(v.co.z for v in bpy.data.objects["Plank"].data.vertices) + 0.1
scene.frame_set(1)
# head in the swing's rest space (undo the pivot's current swing angle)
_heads = [a.matrix_world @ a.pose.bones["Head"].tail.lerp(a.pose.bones["Head"].head, 0.6) for a in RIGS]
head_rest = (Matrix.Translation(P0) @ pivot.matrix_world.inverted() @ (sum(_heads, Vector()) / len(_heads)))
sun = bpy.data.objects["Sun"]
sun_dir = (sun.matrix_world.to_3x3() @ Vector((0, 0, 1))).normalized()   # toward the sun

cams_col = bpy.data.collections.new("Cameras")
scene.collection.children.link(cams_col)
for o in ("Camera", "CameraTarget"):
    if o in bpy.data.objects:
        bpy.data.objects[o].hide_render = True


def make_cam(name, lens, fstop, focus):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.dof.use_dof = True
    cd.dof.aperture_fstop = fstop
    cd.dof.focus_object = focus
    c = bpy.data.objects.new(name, cd)
    cams_col.objects.link(c)
    return c


def target(name, loc, parent=None):
    t = bpy.data.objects.new(name, None)
    t.location = loc
    cams_col.objects.link(t)
    if parent:
        t.parent = parent
        t.matrix_parent_inverse = Matrix.Translation(P0).inverted()
    return t


def track(cam, tgt):
    c = cam.constraints.new("TRACK_TO")
    c.target = tgt
    c.track_axis = "TRACK_NEGATIVE_Z"
    c.up_axis = "UP_Y"


def key_loc(obj, frame, loc):
    obj.location = loc
    obj.keyframe_insert("location", frame=frame)


face = target("FocusFace", head_rest, parent=pivot)         # rides the swing

# 1: wide front, sun behind the camera
c1 = make_cam("Shot1_Wide", 26, 5.6, face)
t1 = target("Aim1", (3.0, seat_y, seat_top + 4.2))
track(c1, t1)
key_loc(c1, 1, (8, seat_y + 27, ground_z + 2.0))
key_loc(c1, 120, (6, seat_y + 21, ground_z + 1.6))

# 2: side profile, sun and lake in the background
c2 = make_cam("Shot2_Side", 40, 4.0, face)
t2 = target("Aim2", (0, seat_y + 2.5, seat_top + 2.3))
track(c2, t2)
key_loc(c2, 121, (-22, seat_y - 11, ground_z + 2.6))
key_loc(c2, 240, (-20, seat_y - 6.5, ground_z + 3.2))

# 3: ride-along close-up, in front of him and slightly below
c3 = make_cam("Shot3_Ride", 24, 2.8, face)
c3.parent = pivot
c3.matrix_parent_inverse = Matrix.Translation(P0).inverted()
t3 = target("Aim3", head_rest + Vector((0.3, 0, -0.9)), parent=pivot)
track(c3, t3)
if COUPLE:      # both faces in frame
    key_loc(c3, 241, head_rest + Vector((2.0, 10.0, 0.4)))
    key_loc(c3, 360, head_rest + Vector((0.8, 8.6, 0.6)))
else:
    key_loc(c3, 241, head_rest + Vector((2.6, 7.0, 0.2)))
    key_loc(c3, 360, head_rest + Vector((1.4, 6.0, 0.4)))

# 4: behind and low, into the sunset, crane up
c4 = make_cam("Shot4_Sunset", 26, 6.0, face)
t4 = target("Aim4", (0, seat_y + 24, bar_z - 2.5))
track(c4, t4)
key_loc(c4, 361, (-10, seat_y - 11, ground_z + 4.5))
key_loc(c4, 480, (-7, seat_y - 15, ground_z + 7.5))

for c in (c1, c2, c3, c4):
    for fc in c.animation_data.action.fcurves:
        for k in fc.keyframe_points:
            k.interpolation = "BEZIER"
            k.easing = "EASE_IN_OUT"

scene.timeline_markers.clear()
for f, c in ((1, c1), (121, c2), (241, c3), (361, c4)):
    m = scene.timeline_markers.new(c.name, frame=f)
    m.camera = c
scene.camera = c1

# ------------------------------------------------------------ render settings
proj = os.path.dirname(bpy.data.filepath)
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
scene.render.resolution_percentage = PERCENT
PREVIEW = PERCENT < 100
scene.eevee.taa_render_samples = 8 if PREVIEW else 16
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = os.path.join(proj, "renders", "frames_preview" if PREVIEW else "frames", "frame_")
scene.render.use_overwrite = True
scene.frame_start, scene.frame_end = 1, 480
scene.frame_set(1)

if OUT:
    bpy.ops.wm.save_as_mainfile(filepath=OUT)
    print("Saved", OUT)
if DO_RENDER:
    bpy.ops.render.render(animation=True)
    print("Rendered frames to", scene.render.filepath)
