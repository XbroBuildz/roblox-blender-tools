"""
Put an imported Roblox map (OBJ / FBX exported from Studio) around the two avatars of an existing set:

    blender -b "Blender Project/fight/boxing_ring_v2.blend" -P sets/import_map.py -- <map file> <out.blend>
            [--scale 100] [--spot x,y] [--clear 9] [--sun 3.0] [--name glasshouses]

- removes the gym, ring and old lights (the avatars stay);
- imports the map (OBJ is Y-up; FBX from the Roblox converter is in centimetres: --scale 100 makes it studs);
- finds the ground height (the most common upward-facing surface height) and a flat open spot with at least
  --clear studs of free space around it (raycasts on a 2-stud grid), or uses --spot (map coordinates, studs);
- moves the map so that spot sits at (0, 0) on the ring-top height the choreography expects;
- gives materials without colours (an OBJ whose .mtl is missing) a colour guessed from the part name;
- adds a sun, a sky and soft fill light. Per-map mood goes in animkit/looks/.
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT = argv[0], argv[1]
opt = {argv[i][2:]: argv[i + 1] for i in range(2, len(argv) - 1, 2)}
scene = bpy.context.scene
TOP = float(scene["ring_top"])

# ---------------------------------------------------------------- clear the gym, keep the avatars
for cname in ("Gym", "Ring", "Lights", "Map"):
    c = bpy.data.collections.get(cname)
    if c:
        for o in list(c.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(c)
bpy.ops.outliner.orphans_purge(do_recursive=True)
col = bpy.data.collections.new("Map")
scene.collection.children.link(col)
lights = bpy.data.collections.new("Lights")
scene.collection.children.link(lights)

# ---------------------------------------------------------------- import
before = set(bpy.data.objects)
if SRC.lower().endswith(".obj"):
    bpy.ops.wm.obj_import(filepath=SRC)
else:
    bpy.ops.import_scene.fbx(filepath=SRC)
new = [o for o in bpy.data.objects if o not in before]
for o in new:
    for c in list(o.users_collection):
        c.objects.unlink(o)
    col.objects.link(o)
roots = [o for o in new if o.parent is None]
k = float(opt.get("scale", 1.0))
for o in roots:
    o.scale = tuple(s * k for s in o.scale)
bpy.context.view_layer.update()
meshes = [o for o in new if o.type == "MESH"]
print("MAP imported", len(meshes), "meshes from", os.path.basename(SRC))

# ---------------------------------------------------------------- one BVH of the whole map (world space)
verts, polys, areas = [], [], []
for o in meshes:
    m = o.matrix_world
    base = len(verts)
    me = o.data
    verts += [m @ v.co for v in me.vertices]
    for p in me.polygons:
        polys.append([base + i for i in p.vertices])
bvh = BVHTree.FromPolygons(verts, polys)
V = np.array([tuple(v) for v in verts])
lo, hi = V.min(0), V.max(0)
print("MAP bounds", lo.round(1), hi.round(1))

# ground: the most common height of upward-facing surfaces, weighted by area
hs, ws = [], []
for poly in polys:
    if len(poly) < 3:
        continue
    a, b, c = (V[i] for i in poly[:3])
    n = np.cross(b - a, c - a)
    ar = np.linalg.norm(n)
    if ar < 1e-9 or n[2] / ar < 0.95:
        continue
    hs.append((a[2] + b[2] + c[2]) / 3)
    ws.append(ar)
hist, edges = np.histogram(hs, bins=np.arange(lo[2], hi[2] + 0.5, 0.5), weights=ws)
ground = float(edges[hist.argmax()] + 0.25)
print("MAP ground height", round(ground, 2))

# open spot: raycast down on a grid; a cell is floor if the first hit below ground+8 is the ground itself
if "spot" in opt:
    sx, sy = map(float, opt["spot"].split(","))
else:
    step = 2.0
    xs = np.arange(lo[0] + 4, hi[0] - 4, step)
    ys = np.arange(lo[1] + 4, hi[1] - 4, step)
    free = np.zeros((len(xs), len(ys)), bool)
    for i, x in enumerate(xs):
        for j, y in enumerate(ys):
            hit = bvh.ray_cast(Vector((x, y, ground + 8)), Vector((0, 0, -1)), 9.0)
            free[i, j] = hit[0] is not None and abs(hit[0].z - ground) < 0.35
    # clearance = distance to the nearest blocked cell (brute force on the blocked list)
    bi, bj = np.nonzero(~free)
    blocked = np.stack([xs[bi], ys[bj]], 1) if len(bi) else np.zeros((0, 2))
    fi, fj = np.nonzero(free)
    best, sx, sy = -1, 0.0, 0.0
    cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    for i, j in zip(fi, fj):
        x, y = xs[i], ys[j]
        clr = np.sqrt(((blocked - (x, y)) ** 2).sum(1)).min() if len(blocked) else 99.0
        clr = min(clr, x - lo[0], hi[0] - x, y - lo[1], hi[1] - y)
        score = min(clr, float(opt.get("clear", 10))) - 0.03 * math.hypot(x - cx, y - cy)    # prefer central
        if score > best:
            best, sx, sy = score, x, y
    print("MAP open spot", round(sx, 1), round(sy, 1), "clearance score", round(best, 1))

for o in roots:
    o.location += Vector((-sx, -sy, TOP - ground))
bpy.context.view_layer.update()
scene["map_spot"] = (sx, sy, ground)

# ---------------------------------------------------------------- colours for materials that have none
GUESS = [(("bush", "leaf", "leaves", "tree", "hedge", "grass", "vine", "flora", "plant"), (0.16, 0.36, 0.12)),
         (("wood", "trunk", "log", "plank", "handle", "crate", "fence", "bench"), (0.36, 0.22, 0.12)),
         (("floor", "bottom", "base", "ground", "path", "dirt"), (0.42, 0.4, 0.34)),
         (("rock", "stone", "cliff", "boulder"), (0.45, 0.44, 0.43)),
         (("cone", "orange"), (0.9, 0.35, 0.05)), (("red",), (0.6, 0.06, 0.05)), (("blue",), (0.1, 0.2, 0.6)),
         (("water",), (0.1, 0.25, 0.35)), (("metal", "truss", "pole", "lamp"), (0.35, 0.36, 0.38))]
fixed = 0
for m in {s.material for o in meshes for s in o.material_slots if s.material}:
    bs = m.node_tree.nodes.get("Principled BSDF") if m.use_nodes else None
    if bs is None or bs.inputs["Base Color"].links:
        continue
    c = tuple(bs.inputs["Base Color"].default_value)[:3]
    if max(abs(x - 0.8) for x in c) > 0.01:
        continue                                                     # it has a real colour
    nm = m.name.lower()
    col_ = next((g for keys, g in GUESS if any(kw in nm for kw in keys)), (0.6, 0.6, 0.62))
    bs.inputs["Base Color"].default_value = (*col_, 1)
    bs.inputs["Roughness"].default_value = 0.8
    fixed += 1
for m in bpy.data.materials:                     # Roblox parts are matte plastic: tame the importer's shine
    bs = m.node_tree.nodes.get("Principled BSDF") if m.use_nodes else None
    if bs is not None:
        bs.inputs["Roughness"].default_value = max(bs.inputs["Roughness"].default_value, 0.6)
        bs.inputs["Specular IOR Level"].default_value = min(bs.inputs["Specular IOR Level"].default_value, 0.4)
print("MAP colours guessed for", fixed, "materials")

# ---------------------------------------------------------------- light: sun, sky, fill
def light(name, kind, loc, energy, color, aim=None, size=1.0):
    ld = bpy.data.lights.new(name, kind)
    ld.energy, ld.color = energy, color
    if kind == "SUN":
        ld.angle = math.radians(size)
    elif kind == "AREA":
        ld.size = size
    o = bpy.data.objects.new(name, ld)
    lights.objects.link(o)
    o.location = loc
    if aim is not None:
        o.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


light("Sun", "SUN", (0, 0, 60), float(opt.get("sun", 3.0)), (1.0, 0.92, 0.82), aim=(-20, 30, 0), size=2.0)
light("Fill", "AREA", (0, -20, TOP + 12), 2500, (0.75, 0.82, 1.0), aim=(0, 0, TOP + 2), size=20)
w = bpy.data.worlds.new("MapSky")
w.use_nodes = True
bg = w.node_tree.nodes["Background"]
sky = w.node_tree.nodes.new("ShaderNodeTexSky")
sky.sky_type = "NISHITA"
sky.sun_elevation = math.radians(35)
sky.sun_rotation = math.radians(150)
w.node_tree.links.new(sky.outputs[0], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 0.35
scene.world = w

cd = bpy.data.cameras.new("PreviewCam")
cam = bpy.data.objects.new("PreviewCam", cd)
lights.objects.link(cam)
cam.location = (0, -14, TOP + 3)
cam.rotation_euler = (math.radians(84), 0, 0)
scene.camera = cam
scene["map"] = opt.get("name", os.path.splitext(os.path.basename(SRC))[0])
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(OUT))
print("MAP SAVED", OUT)
