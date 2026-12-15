"""
Swap the tiny Studio-exported accessory textures for full-resolution originals.

  blender -b <avatar>_rig.blend -P apply_hires_textures.py -- <folder of downloaded PNGs>

Each downloaded image is matched to the accessory whose exported texture it most resembles
(both shrunk to the same size and compared pixel by pixel), then swapped in and packed.
Materials keep their other settings. Saves the .blend in place.
"""

import glob
import os
import sys

import bpy
import numpy as np

folder = sys.argv[sys.argv.index("--") + 1]
MAX_DIFF = 0.045         # mean colour difference (0-1) below which a match is trusted


def pixels(img, w, h):
    tmp = img.copy()
    tmp.scale(w, h)
    a = np.array(tmp.pixels[:], dtype=np.float32).reshape(h, w, 4)
    bpy.data.images.remove(tmp)
    rgb = a[:, :, :3]
    alpha = a[:, :, 3:4]
    return rgb * alpha + (1 - alpha) * 0.0       # flatten transparency onto black, like the export


hires = []
for path in sorted(glob.glob(os.path.join(folder, "*.png"))):
    img = bpy.data.images.load(path)
    if min(img.size) < 8:
        bpy.data.images.remove(img)
        continue
    hires.append(img)

targets = []
for o in bpy.data.objects:
    if o.type != "MESH" or not o.name.startswith("Handle") or not o.data.materials:
        continue
    m = o.data.materials[0]
    node = next((n for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image), None) if m.use_nodes else None
    if node and max(node.image.size) <= 256:                 # only the shrunk exports
        targets.append((o, m, node))

# score every (accessory, download) pair, then hand out matches best-first so each download
# goes only to the accessory it fits best (accessories sharing one texture share the download)
pairs = []
for o, m, node in targets:
    small = node.image
    w, h = small.size
    ref = pixels(small, w, h)
    for img in hires:
        pairs.append((float(np.abs(pixels(img, w, h) - ref).mean()), o, m, node, img))
pairs.sort(key=lambda p: p[0])
owner = {}            # download -> the exported image it replaced
done = set()
swapped = {}
for diff, o, m, node, img in pairs:
    if o.name in done:
        continue
    small = node.image if m.name not in swapped else None
    key = (swapped.get(m.name) and m.name) or node.image.name
    if diff >= MAX_DIFF or (img.name in owner and owner[img.name] != key):
        continue
    owner[img.name] = key
    done.add(o.name)
    print(f"MATCH {o.name:10s} -> {os.path.basename(img.filepath):18s} {img.size[0]}x{img.size[1]} diff {diff:.3f}")
    if m.name not in swapped:
        node.image = img
        swapped[m.name] = img.name
for o, m, node in targets:
    if o.name not in done:
        print(f"KEEP  {o.name:10s} (no download matches it closely)")
for img in hires:
    if img.users:
        img.pack()
    else:
        bpy.data.images.remove(img)
bpy.ops.wm.save_mainfile()
print(f"SWAPPED {len(swapped)} materials to full-resolution textures")
