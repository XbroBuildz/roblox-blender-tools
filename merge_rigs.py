"""
Combine rigged avatars into one file for a shared swing (left-to-right as given).

  blender -b <first>_rig.blend -P merge_rigs.py -- <second>_rig.blend <out.blend>
The first avatar sits on the left of the bench (as seen from the front camera: on the right).
"""

import sys

import bpy

second, out = sys.argv[sys.argv.index("--") + 1:][:2]
first_arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
before = set(bpy.data.objects)
with bpy.data.libraries.load(second, link=False) as (src, dst):
    dst.collections = [c for c in src.collections if c.startswith("Avatar")]
for c in dst.collections:
    bpy.context.scene.collection.children.link(c)
second_arm = next(o for o in bpy.data.objects if o.type == "ARMATURE" and o not in before)
bpy.context.scene["rig_order"] = [first_arm.name, second_arm.name]
# pack textures so the merged file works from any folder
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=out)
print("RIGS", list(bpy.context.scene["rig_order"]), "->", out)
