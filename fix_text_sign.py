"""
Replace a blurry text-sign accessory with a sharp one (real text geometry on a rounded plate).

Roblox Studio's OBJ export shrinks accessory textures to ~50 px, so any accessory that is just text
on a card comes out unreadable. This rebuilds the card in the same place, facing the same way,
with crisp text on both sides, attached to the same bone.

  blender -b <avatar>_rig.blend -P fix_text_sign.py -- <accessory object, e.g. Handle4> "<text>" [font.ttf]
Saves the .blend in place.
"""

import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:]
NAME, TEXT = argv[0], argv[1]
FONT = argv[2] if len(argv) > 2 else r"C:\Windows\Fonts\calibri.ttf"

src = bpy.data.objects[NAME]
me = src.data
mw = src.matrix_world
verts = np.array([tuple(mw @ v.co) for v in me.vertices])
centre = Vector(verts.mean(axis=0))

# text direction from the texture layout: +u reads left->right, +v is up
uv = me.uv_layers.active.data
pos_u, pos_v = {}, {}
for loop in me.loops:
    u, v = uv[loop.index].uv
    pos_u.setdefault(round(u, 3), []).append(mw @ me.vertices[loop.vertex_index].co)
    pos_v.setdefault(round(v, 3), []).append(mw @ me.vertices[loop.vertex_index].co)


def avg(points):
    return sum(points, Vector()) / len(points)


u_dir = (avg(pos_u[max(pos_u)]) - avg(pos_u[min(pos_u)])).normalized()
v_dir = (avg(pos_v[max(pos_v)]) - avg(pos_v[min(pos_v)])).normalized()
normal = u_dir.cross(v_dir).normalized()
v_dir = normal.cross(u_dir).normalized()                 # exact right angle
width = float(np.ptp(verts @ np.array(u_dir)))
height = float(np.ptp(verts @ np.array(v_dir)))
basis = Matrix((u_dir, v_dir, normal)).transposed()      # columns: text right, text up, facing


def frame(offset, flip=False):
    if flip:                                             # back side: turn around the up axis
        rot = Matrix((-u_dir, v_dir, -normal)).transposed()
    else:
        rot = basis
    m = rot.to_4x4()
    m.translation = centre + normal * offset
    return m


col = src.users_collection[0]
plate_m = bpy.data.materials.new("SignPlate")
plate_m.use_nodes = True
pb = plate_m.node_tree.nodes["Principled BSDF"]
pb.inputs["Base Color"].default_value = (0.012, 0.012, 0.014, 1)
pb.inputs["Roughness"].default_value = 0.35
text_m = bpy.data.materials.new("SignText")
text_m.use_nodes = True
tb = text_m.node_tree.nodes["Principled BSDF"]
tb.inputs["Base Color"].default_value = (0.95, 0.95, 0.95, 1)
tb.inputs["Emission Color"].default_value = (1, 1, 1, 1)
tb.inputs["Emission Strength"].default_value = 0.6

# rounded plate
bpy.ops.mesh.primitive_cube_add()
plate = bpy.context.object
plate.name = f"{NAME}_SignPlate"
plate.matrix_world = frame(0.0)
plate.scale = (width / 2, height / 2, 0.012)
bpy.ops.object.transform_apply(scale=True)
bev = plate.modifiers.new("Rounded", "BEVEL")
bev.width = min(width, height) * 0.22
bev.segments = 8
bev.limit_method = "ANGLE"
plate.data.materials.append(plate_m)
bpy.ops.object.shade_smooth()

parts = [plate]
font = bpy.data.fonts.load(FONT) if FONT and __import__("os").path.isfile(FONT) else None
for side, flip in (("Front", False), ("Back", True)):
    bpy.ops.object.text_add()
    t = bpy.context.object
    t.data.body = TEXT
    if font:
        t.data.font = font
    t.data.align_x = "CENTER"
    t.data.align_y = "CENTER"
    t.data.size = 1.0
    t.data.extrude = 0.002
    t.data.resolution_u = 6
    bpy.context.view_layer.update()
    tw = t.dimensions.x
    s = min(width * 0.86 / tw, height * 0.62 / max(t.dimensions.y, 1e-4))
    t.data.size = s
    t.matrix_world = frame(-0.013 if flip else 0.013, flip)      # just outside each face of the plate
    t.data.materials.append(text_m)
    bpy.ops.object.convert(target="MESH")              # no font dependency when the file moves
    t.name = f"{NAME}_SignText{side}"
    parts.append(t)

# attach like the original accessory: same parent, same bone weighting, same armature modifier
arm_mod = next((m for m in src.modifiers if m.type == "ARMATURE"), None)
groups = [g.name for g in src.vertex_groups]
for o in parts:
    for c in list(o.users_collection):
        c.objects.unlink(o)
    col.objects.link(o)
    wm = o.matrix_world.copy()
    o.parent = src.parent
    o.matrix_parent_inverse = src.matrix_parent_inverse.copy()
    o.matrix_world = wm
    if arm_mod and groups:
        vg = o.vertex_groups.new(name=groups[0])
        vg.add(range(len(o.data.vertices)), 1.0, "REPLACE")
        m = o.modifiers.new("Armature", "ARMATURE")
        m.object = arm_mod.object

src.hide_render = True
src.hide_viewport = True
src["replaced_by_sharp_sign"] = True
bpy.ops.wm.save_mainfile()
print(f"SIGN fixed: {NAME} -> '{TEXT}', {width:.2f} x {height:.2f} studs, bone group {groups[:1]}")
