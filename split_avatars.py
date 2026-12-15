"""
Split a Studio OBJ that contains several avatars into one OBJ per avatar.

Body parts are named after their avatar (e.g. Xxitscofee1..15); accessories ("Handle<N>")
go to whichever avatar's body they sit closest to.

  blender -b --python split_avatars.py -- <combined.obj> <out_dir>
Writes <out_dir>/<Prefix>/<Prefix>.obj (+ .mtl and textures) for each avatar.
"""

import os
import re
import sys

import bpy
from mathutils import Vector

src, out_dir = sys.argv[sys.argv.index("--") + 1:][:2]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.obj_import(filepath=src, use_split_objects=True, use_split_groups=True)
meshes = [o for o in bpy.data.objects if o.type == "MESH"]


def centre(o):
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return sum(pts, Vector()) / 8


# each avatar's body parts share one texture material, e.g. "FighterBgamer251Mtl"
groups = {}
for o in meshes:
    if o.name.startswith("Handle") or not o.data.materials:
        continue
    mname = re.sub(r"\.\d+$", "", o.data.materials[0].name)
    prefix = re.sub(r"1?Mtl$", "", mname)
    groups.setdefault(prefix, []).append(o)
groups = {k: v for k, v in groups.items() if len(v) >= 15}
if len(groups) < 2:
    raise SystemExit(f"Expected 2+ avatars, found body groups: { {k: len(v) for k, v in groups.items()} }")

body_centre = {k: sum((centre(o) for o in v), Vector()) / len(v) for k, v in groups.items()}
for o in meshes:
    if any(o in v for v in groups.values()):
        continue
    c = centre(o)
    owner = min(body_centre, key=lambda k: (Vector((c.x, c.y)) - Vector((body_centre[k].x, body_centre[k].y))).length)
    groups[owner].append(o)

for name, objs in groups.items():
    d = os.path.join(out_dir, name)
    os.makedirs(d, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    path = os.path.join(d, name + ".obj")
    bpy.ops.wm.obj_export(filepath=path, export_selected_objects=True, export_materials=True,
                          path_mode="COPY", export_uv=True, export_normals=True)
    print(f"AVATAR {name}: {len(objs)} meshes ({len(objs) - 15} accessories) x={body_centre[name].x:.2f} -> {path}")
