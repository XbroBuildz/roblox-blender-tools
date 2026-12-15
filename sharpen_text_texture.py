"""
Keep a text accessory exactly as it was (its own card mesh and UV layout), but swap its blurry
Studio-exported texture for a sharp 1024 px redraw with the same text in the same place.

  blender -b <avatar>_rig.blend -P sharpen_text_texture.py -- <accessory, e.g. Handle4> "<text>" [font.ttf]

It measures where the text sits on the original texture, renders the text crisply into a new
image at that spot (same colours), packs it into the material, and saves the .blend in place.
Undoes fix_text_sign.py's replacement plate if it is there.
"""

import os
import sys
import tempfile

import bpy
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]
NAME, TEXT = argv[0], argv[1]
FONT = argv[2] if len(argv) > 2 else r"C:\Windows\Fonts\segoeui.ttf"
RES = 1024

obj = bpy.data.objects[NAME]
mat = obj.data.materials[0]
tex = next(n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image)
old = tex.image

# --- where is the text on the original, and what colours?
w, h = old.size
px = np.array(old.pixels[:]).reshape(h, w, 4)
lum = px[:, :, :3].mean(axis=2)
mask = lum > max(0.12, lum.max() * 0.3)
ys, xs = np.where(mask)
u0, u1 = xs.min() / w, (xs.max() + 1) / w
v0, v1 = ys.min() / h, (ys.max() + 1) / h
bg = px[~mask][:, :3].mean(axis=0) if (~mask).any() else np.zeros(3)
# blur at ~50 px dims the strokes; real text was much brighter than the blurred peak
fg = np.clip(px[mask][:, :3].max(axis=0) / max(lum.max(), 1e-3) * 0.93, 0, 1)
print(f"TEXT box u {u0:.3f}-{u1:.3f} v {v0:.3f}-{v1:.3f}, bg {np.round(bg, 3)}, fg {np.round(fg, 3)}")

# --- render the text crisply in a throwaway scene
main = bpy.context.window.scene if bpy.context.window else bpy.context.scene
sc = bpy.data.scenes.new("SignTexture")
sc.render.engine = "BLENDER_EEVEE_NEXT"
sc.render.resolution_x = sc.render.resolution_y = RES
sc.render.resolution_percentage = 100
sc.render.filter_size = 0.7
sc.view_settings.view_transform = "Standard"
sc.eevee.taa_render_samples = 32
world = bpy.data.worlds.new("SignBg")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (*bg, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0
sc.world = world

txt_data = bpy.data.curves.new("SignText", "FONT")
txt_data.body = TEXT
if os.path.isfile(FONT):
    txt_data.font = bpy.data.fonts.load(FONT)
txt_data.align_x = "CENTER"
txt_data.align_y = "CENTER"
txt_data.resolution_u = 24
t = bpy.data.objects.new("SignText", txt_data)
sc.collection.objects.link(t)
m = bpy.data.materials.new("SignInk")
m.use_nodes = True
nt = m.node_tree
nt.nodes.remove(nt.nodes["Principled BSDF"])
em = nt.nodes.new("ShaderNodeEmission")
em.inputs["Color"].default_value = (*fg, 1)
nt.links.new(em.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
txt_data.materials.append(m)
bpy.context.window.scene = sc if bpy.context.window else sc
bpy.context.view_layer.update()
deps = bpy.context.evaluated_depsgraph_get()
# fit the text's width to the measured box (height follows the font's proportions)
txt_data.size = 1.0
sc.frame_set(1)
dims = t.evaluated_get(sc.view_layers[0].depsgraph if hasattr(sc.view_layers[0], "depsgraph") else deps).dimensions
txt_data.size = (u1 - u0) / max(t.dimensions.x, 1e-4) if t.dimensions.x > 0 else 0.1
t.location = ((u0 + u1) / 2, (v0 + v1) / 2 + 0.004, 0)
cd = bpy.data.cameras.new("SignCam")
cd.type = "ORTHO"
cd.ortho_scale = 1.0
cam = bpy.data.objects.new("SignCam", cd)
cam.location = (0.5, 0.5, 2)
sc.collection.objects.link(cam)
sc.camera = cam
out_path = os.path.join(tempfile.gettempdir(), f"{NAME}_sharp_text.png")
sc.render.filepath = out_path
bpy.ops.render.render(write_still=True, scene=sc.name)

# --- swap it onto the original card
new = bpy.data.images.load(out_path)
new.name = f"{NAME}_sharp_text"
new.pack()
tex.image = new
tex.interpolation = "Cubic"
obj.hide_render = obj.hide_viewport = False
if "replaced_by_sharp_sign" in obj:
    del obj["replaced_by_sharp_sign"]
for o in [o for o in bpy.data.objects if o.name.startswith(f"{NAME}_Sign")]:
    bpy.data.objects.remove(o, do_unlink=True)
if bpy.context.window:
    bpy.context.window.scene = main
bpy.data.scenes.remove(sc)
for o in (t, cam):
    if o.name in bpy.data.objects:
        bpy.data.objects.remove(o, do_unlink=True)
os.remove(out_path)
bpy.ops.wm.save_mainfile()
print(f"SHARPENED {NAME}: '{TEXT}' redrawn at {RES}px on the original card")
