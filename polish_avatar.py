"""
Polish a rigged Roblox avatar's look (works on any rig made by rig_roblox_avatar.py).

  * smoother texture sampling (Studio exports accessory textures at ~32-90 px)
  * body parts: softly rounded edges that catch light, gentle fabric sheen on clothing
  * accessories sorted by look: gold / silver metal, glowing galaxy pieces, glossy hair,
    fabric and leather, everything else a clean semi-gloss plastic
  * smooth shading with sharp creases kept

  blender -b <avatar>_rig.blend -P polish_avatar.py            (saves in place)
"""

import colorsys
import math

import bpy
import numpy as np
from mathutils import Vector

BODY = {"Head", "UpperTorso", "LowerTorso", "LeftUpperArm", "LeftLowerArm", "LeftHand", "RightUpperArm",
        "RightLowerArm", "RightHand", "LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "RightUpperLeg",
        "RightLowerLeg", "RightFoot"}


def image_of(m):
    if not (m and m.use_nodes):
        return None, None
    for n in m.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image:
            return n, n.image
    return None, None


def look(img):
    px = np.array(img.pixels[:]).reshape(-1, 4)
    solid = px[px[:, 3] > 0.5]
    px = solid if len(solid) else px
    avg = px[:, :3].mean(axis=0)
    h, s, v = colorsys.rgb_to_hsv(*avg)
    return h * 360, s, v, float(px[:, :3].std(axis=0).mean())


def size_of(o):
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return max(max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3))


def classify(o, hue, sat, val, var):
    bone = o.vertex_groups[0].name if o.vertex_groups else ""
    big = size_of(o)
    clothing = len(o.vertex_groups) > 1
    if 30 <= hue <= 62 and 0.22 <= sat <= 0.8 and val > 0.42 and big < 2.5:
        return "gold"
    if sat < 0.12 and 0.3 <= val <= 0.9 and var > 0.18 and big < 2.5:
        return "silver"
    if sat > 0.55 and val > 0.45 and 180 <= hue <= 330:
        return "glow_strong" if val > 0.68 else "glow_soft"
    if bone == "Head" and val < 0.08 and big < 3.2 and not clothing:
        return "hair"
    if val < 0.16 and (big > 2.2 or clothing):
        return "fabric" if bone in ("UpperTorso", "LowerTorso") and not clothing else "leather"
    return "plastic"


def bsdf(m):
    return m.node_tree.nodes.get("Principled BSDF")


def setup(m, kind, tex_node):
    b = bsdf(m)
    if not b:
        return
    put = lambda k, v: b.inputs[k].__setattr__("default_value", v) if k in b.inputs else None
    if kind == "gold":
        put("Metallic", 1.0); put("Roughness", 0.26)
    elif kind == "silver":
        put("Metallic", 1.0); put("Roughness", 0.3)
    elif kind in ("glow_strong", "glow_soft"):
        put("Roughness", 0.35)
        if tex_node:
            m.node_tree.links.new(tex_node.outputs["Color"], b.inputs["Emission Color"])
        put("Emission Strength", 0.9 if kind == "glow_strong" else 0.22)
        put("Sheen Weight", 0.4)
    elif kind == "hair":
        put("Roughness", 0.42); put("Coat Weight", 0.35); put("Coat Roughness", 0.25)
    elif kind == "fabric":
        put("Roughness", 0.78); put("Sheen Weight", 0.45); put("Sheen Roughness", 0.4)
    elif kind == "leather":
        put("Roughness", 0.45); put("Coat Weight", 0.15)
    elif kind == "body":
        put("Roughness", 0.62); put("Sheen Weight", 0.25); put("Sheen Roughness", 0.5)
        put("Specular IOR Level", 0.4)
    else:
        put("Roughness", 0.48); put("Coat Weight", 0.1)


def smooth_shading(o, angle=40):
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    try:
        bpy.ops.object.shade_auto_smooth(angle=math.radians(angle))
    except Exception:
        bpy.ops.object.shade_smooth()


report = {}
done_mats = set()
for o in [o for o in bpy.data.objects if o.type == "MESH" and not o.hide_render]:
    m = o.data.materials[0] if o.data.materials else None
    tex_node, img = image_of(m)
    if tex_node:
        tex_node.interpolation = "Cubic"
    is_body = o.name.split(".")[0] in BODY
    if is_body:
        kind = "body"
        if not any(md.type == "BEVEL" for md in o.modifiers):
            bev = o.modifiers.new("SoftEdges", "BEVEL")
            bev.width = 0.04
            bev.segments = 3
            bev.limit_method = "ANGLE"
            bev.angle_limit = math.radians(35)
            # keep the bevel ahead of the armature deform so it bends with the part
            while o.modifiers.find("SoftEdges") > 0:
                bpy.context.view_layer.objects.active = o
                bpy.ops.object.modifier_move_up(modifier="SoftEdges")
        smooth_shading(o, 35)
    elif img is None:
        report[o.name] = "kept (no texture)"
        continue
    else:
        kind = classify(o, *look(img))
        smooth_shading(o, 45)
    if m and m.name not in done_mats:
        setup(m, kind, tex_node)
        done_mats.add(m.name)
    report[o.name] = kind

for name, kind in sorted(report.items()):
    if name.split(".")[0] not in BODY:
        print(f"POLISH {name:26s} -> {kind}")
print(f"POLISH body parts: {sum(1 for n in report if n.split('.')[0] in BODY)} rounded + fabric sheen")
bpy.ops.wm.save_mainfile()
