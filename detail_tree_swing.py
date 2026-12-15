"""
Detail pass on swing_scene.blend:
  * old tree with mossy roots and a rope swing on a branch (replaces the metal set)
  * sunset lake with mirror reflections, tree lines on both shores
  * light shafts (volumetric haze), soft puffy clouds, pastel grade, lens ghosts
  * fireflies / floating dust, butterflies, swaying hanging moss
  * ice cream cone in the right hand; he takes bites and the scoop shrinks

  blender -b swing_scene.blend -P detail_tree_swing.py -- <output.blend>
"""

import math
import random
import sys

import os

import bmesh
import bpy
from mathutils import Matrix, Vector

random.seed(11)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else ""

scene = bpy.context.scene
FRAMES = scene.frame_end
pivot = bpy.data.objects["SwingPivot"]
_order = list(scene.get("rig_order", []))
RIGS = [bpy.data.objects[n] for n in _order] if _order else [o for o in bpy.data.objects if o.type == "ARMATURE"]
COUPLE = len(RIGS) == 2
SHIFT = 3.75 if COUPLE else 0.0      # slide the tree so the wide bench hangs from the level part of the branch
P0 = pivot.location.copy()
bar_z, seat_y = P0.z, P0.y
ground_z = bpy.data.meshes["Lawn"].vertices[0].co.z
old_seat = bpy.data.objects["Seat"]
# the seat mesh holds rest-pose coordinates (its location was applied into the mesh)
seat_top = max(v.co.z for v in old_seat.data.vertices)
half_w = max(v.co.x for v in old_seat.data.vertices) - 0.15
rope_xs = sorted(o.location.x for o in bpy.data.objects if o.name.startswith("Chain"))
SHORE = seat_y + 13

# ------------------------------------------------------------ clear what gets replaced
for o in list(bpy.data.objects):
    if o.name.startswith(("Post", "TopBar", "Chain", "Seat", "DirtPatch", "Plane")):
        bpy.data.objects.remove(o, do_unlink=True)
    elif o.name.startswith(("Trunk", "Icosphere")):
        bpy.data.objects.remove(o, do_unlink=True)   # old low-poly park trees

col = bpy.data.collections.new("TreeSwing")
scene.collection.children.link(col)
fx = bpy.data.collections.new("Atmosphere")
scene.collection.children.link(fx)
land = bpy.data.collections.new("Lake")
scene.collection.children.link(land)


def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, m.node_tree.nodes, m.node_tree.links.new, m.node_tree.nodes["Principled BSDF"]


def put(o, collection):
    for c in list(o.users_collection):
        c.objects.unlink(o)
    collection.objects.link(o)
    return o


def pivot_child(o):
    o.parent = pivot
    o.matrix_parent_inverse = Matrix.Translation(P0).inverted()


def tube(name, pts, radii, material, collection, res=10):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = 1.0
    cu.bevel_resolution = 4
    cu.resolution_u = res
    cu.use_fill_caps = True
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(pts) - 1)
    for bp, p, r in zip(sp.bezier_points, pts, radii):
        bp.co = p
        bp.radius = r
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    o = bpy.data.objects.new(name, cu)
    o.data.materials.append(material)
    collection.objects.link(o)
    return o


def frame_driver(owner, path, expr, index=-1):
    fc = owner.driver_add(path, index) if index >= 0 else owner.driver_add(path)
    fc.driver.expression = expr
    return fc


# ------------------------------------------------------------ materials
bark, n, L, b = new_mat("BarkMoss")
tex = n.new("ShaderNodeTexCoord")
bmap = n.new("ShaderNodeMapping"); bmap.inputs["Scale"].default_value = (2.2, 2.2, 0.35)
L(tex.outputs["Object"], bmap.inputs["Vector"])
noise = n.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = 6.0; noise.inputs["Detail"].default_value = 15
noise.inputs["Roughness"].default_value = 0.65
cracks = n.new("ShaderNodeTexVoronoi"); cracks.feature = "DISTANCE_TO_EDGE"; cracks.inputs["Scale"].default_value = 3.0
L(bmap.outputs[0], noise.inputs["Vector"]); L(bmap.outputs[0], cracks.inputs["Vector"])
crk = n.new("ShaderNodeMapRange"); crk.inputs["From Max"].default_value = 0.12
L(cracks.outputs["Distance"], crk.inputs["Value"])
h = n.new("ShaderNodeMath"); h.operation = "MULTIPLY_ADD"; h.inputs[1].default_value = 0.6
L(crk.outputs["Result"], h.inputs[0]); L(noise.outputs["Fac"], h.inputs[2])
bump = n.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 1.0; bump.inputs["Distance"].default_value = 0.15
L(h.outputs[0], bump.inputs["Height"])
bark_ramp = n.new("ShaderNodeValToRGB")
bark_ramp.color_ramp.elements[0].color = (0.025, 0.02, 0.016, 1)
bark_ramp.color_ramp.elements[1].color = (0.2, 0.17, 0.14, 1)
bark_ramp.color_ramp.elements[0].position = 0.25
L(h.outputs[0], bark_ramp.inputs["Fac"])
geo = n.new("ShaderNodeNewGeometry"); sep = n.new("ShaderNodeSeparateXYZ"); L(geo.outputs["Normal"], sep.inputs[0])
mn = n.new("ShaderNodeTexNoise"); mn.inputs["Scale"].default_value = 6
madd = n.new("ShaderNodeMath"); madd.operation = "ADD"
L(sep.outputs["Z"], madd.inputs[0]); L(mn.outputs["Fac"], madd.inputs[1])
mramp = n.new("ShaderNodeValToRGB")
mramp.color_ramp.elements[0].position = 0.85; mramp.color_ramp.elements[1].position = 1.05
L(madd.outputs[0], mramp.inputs["Fac"])
mix = n.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.inputs[7].default_value = (0.16, 0.3, 0.05, 1)
L(mramp.outputs["Color"], mix.inputs[0]); L(bark_ramp.outputs["Color"], mix.inputs[6])
L(mix.outputs[2], b.inputs["Base Color"]); L(bump.outputs["Normal"], b.inputs["Normal"])
b.inputs["Roughness"].default_value = 0.95

canopy, n, L, b = new_mat("CanopyLeaves")
lt = n.new("ShaderNodeTexCoord")
vor = n.new("ShaderNodeTexVoronoi"); vor.inputs["Scale"].default_value = 7
ln = n.new("ShaderNodeTexNoise"); ln.inputs["Scale"].default_value = 2
L(lt.outputs["Object"], vor.inputs["Vector"]); L(lt.outputs["Object"], ln.inputs["Vector"])
lr = n.new("ShaderNodeValToRGB")
lr.color_ramp.elements[0].color = (0.04, 0.12, 0.02, 1)
lr.color_ramp.elements[1].color = (0.36, 0.42, 0.08, 1)
L(ln.outputs["Fac"], lr.inputs["Fac"]); L(lr.outputs["Color"], b.inputs["Base Color"])
b.inputs["Roughness"].default_value = 0.6
b.inputs["Transmission Weight"].default_value = 0.35
gt = n.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.inputs[1].default_value = 0.62
L(vor.outputs["Distance"], gt.inputs[0])
tr = n.new("ShaderNodeBsdfTransparent"); ms = n.new("ShaderNodeMixShader")
L(gt.outputs[0], ms.inputs[0]); L(b.outputs[0], ms.inputs[1]); L(tr.outputs[0], ms.inputs[2])
L(ms.outputs[0], n["Material Output"].inputs["Surface"])
canopy.surface_render_method = "DITHERED"

rope, n, L, b = new_mat("Rope")
rw = n.new("ShaderNodeTexWave"); rw.wave_type = "BANDS"; rw.bands_direction = "DIAGONAL"; rw.inputs["Scale"].default_value = 18
rt = n.new("ShaderNodeTexCoord"); L(rt.outputs["Object"], rw.inputs["Vector"])
rb = n.new("ShaderNodeBump"); rb.inputs["Strength"].default_value = 0.6
L(rw.outputs["Fac"], rb.inputs["Height"]); L(rb.outputs["Normal"], b.inputs["Normal"])
b.inputs["Base Color"].default_value = (0.5, 0.38, 0.22, 1)
b.inputs["Roughness"].default_value = 0.9

wood, n, L, b = new_mat("Plank")
ww = n.new("ShaderNodeTexWave"); ww.wave_type = "RINGS"
ww.inputs["Scale"].default_value = 2.5; ww.inputs["Distortion"].default_value = 6
wt = n.new("ShaderNodeTexCoord"); mp = n.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (0.25, 1, 1)
L(wt.outputs["Object"], mp.inputs["Vector"]); L(mp.outputs[0], ww.inputs["Vector"])
wr = n.new("ShaderNodeValToRGB")
wr.color_ramp.elements[0].color = (0.22, 0.12, 0.05, 1)
wr.color_ramp.elements[1].color = (0.5, 0.32, 0.16, 1)
L(ww.outputs["Fac"], wr.inputs["Fac"]); L(wr.outputs["Color"], b.inputs["Base Color"])
b.inputs["Roughness"].default_value = 0.7

hang, n, L, b = new_mat("HangingMoss")
b.inputs["Base Color"].default_value = (0.42, 0.5, 0.18, 1)
b.inputs["Roughness"].default_value = 0.8
b.inputs["Transmission Weight"].default_value = 0.4

pine_m, n, L, b = new_mat("PineNeedles")
pn = n.new("ShaderNodeTexNoise"); pn.inputs["Scale"].default_value = 14
pr = n.new("ShaderNodeValToRGB")
pr.color_ramp.elements[0].color = (0.03, 0.07, 0.03, 1)
pr.color_ramp.elements[1].color = (0.12, 0.2, 0.07, 1)
L(pn.outputs["Fac"], pr.inputs["Fac"]); L(pr.outputs["Color"], b.inputs["Base Color"])
b.inputs["Roughness"].default_value = 0.85
pine_bark, *_ = new_mat("PineBark")
pine_bark.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.12, 0.07, 0.04, 1)

# ------------------------------------------------------------ the old tree
TX = 9.5 + SHIFT
tube("Trunk", [(TX + 0.4, seat_y, ground_z - 0.6), (TX, seat_y + 0.2, ground_z + 3.5),
               (TX - 0.6, seat_y - 0.3, bar_z + 1.5), (TX - 0.2, seat_y, bar_z + 4.6)],
     [2.4, 1.45, 1.15, 0.8], bark, col)
# long, nearly level branch: room for a second swing at SECOND_SWING_X
SECOND_SWING_X = -7.5 + SHIFT
tube("SwingBranch", [(TX - 0.5, seat_y, bar_z - 0.8), (TX - 4, seat_y + 0.1, bar_z + 0.5),
                     (SHIFT, seat_y, bar_z + 0.42), (-4 + SHIFT, seat_y + 0.15, bar_z + 0.45),
                     (SECOND_SWING_X, seat_y, bar_z + 0.42), (-11 + SHIFT, seat_y + 0.4, bar_z + 0.95),
                     (-13.5 + SHIFT, seat_y + 1.0, bar_z + 2.2)],
     [1.05, 0.72, 0.52, 0.45, 0.38, 0.25, 0.08], bark, col)
from tree_gen import grow_oak_crown, make_conifers
grow_oak_crown(top=Vector((TX - 0.2, seat_y, bar_z + 4.0)), trunk_radius=0.7, bark=bark, collection=col,
               swing_branch=bpy.data.objects["SwingBranch"], seed=5)
# hanging moss: clumps of thin wavy strands rooted on the underside of the swing branch
hang.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.3, 0.36, 0.2, 1)
bpy.context.view_layer.update()
_sb = bpy.data.objects["SwingBranch"]
_sb_mesh = _sb.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
_sb_verts = [_sb.matrix_world @ v.co for v in _sb_mesh.vertices]
_sb.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh_clear()


def branch_underside(x):
    near = [v for v in _sb_verts if abs(v.x - x) < 0.15]
    return min(near, key=lambda v: v.z) if near else None


for i in range(48):
    x = random.uniform(-12.8 + SHIFT, TX - 2.0)
    over_riders = abs(x) < half_w + 0.6 if COUPLE else (abs(x) < 1.8 or abs(x - SECOND_SWING_X) < 1.8)
    if any(abs(x - rx) < 0.7 for rx in rope_xs) or over_riders:
        continue
    root = branch_underside(x)
    if root is None:
        continue
    root = root + Vector((0, 0, 0.06))                 # tuck the top into the bark
    for k in range(random.randint(3, 6)):
        length = random.uniform(0.5, 2.4)
        wig = [Vector((random.uniform(-0.08, 0.08), random.uniform(-0.08, 0.08), 0)) for _ in range(4)]
        pts = [(0, 0, 0)] + [tuple(w + Vector((0, 0, -length * f))) for w, f in zip(wig, (0.25, 0.5, 0.75, 1.0))]
        s = tube(f"Moss{i}_{k}", pts, [0.035, 0.028, 0.02, 0.012, 0.004], hang, col, res=5)
        s.location = root + Vector((random.uniform(-0.15, 0.15), random.uniform(-0.15, 0.15), 0))
        s.rotation_mode = "XYZ"
        frame_driver(s, "rotation_euler", f"sin(frame/19 + {i * 0.7 + k * 0.3:.2f}) * 0.06", 0)
        frame_driver(s, "rotation_euler", f"sin(frame/27 + {i * 1.3:.2f}) * 0.04", 1)

# ------------------------------------------------------------ rope swing
for x in rope_xs:
    pivot_child(tube("Rope", [(x, seat_y, bar_z + 0.2), (x, seat_y, (bar_z + seat_top) / 2),
                              (x, seat_y, seat_top - 0.05)], [0.07, 0.065, 0.07], rope, col, res=16))
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.14, location=(x, seat_y, seat_top - 0.02))
    knot = put(bpy.context.object, col); knot.name = "RopeKnot"; knot.data.materials.append(rope)
    pivot_child(knot)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.48, minor_radius=0.07, location=(x, seat_y, bar_z + 0.42),
                                     rotation=(0, math.radians(90), 0))
    loop = put(bpy.context.object, col); loop.name = "RopeLoop"; loop.data.materials.append(rope)
bpy.ops.mesh.primitive_cube_add(location=(0, seat_y, seat_top - 0.1))
plank = put(bpy.context.object, col)
plank.name = "Plank"
plank.scale = (half_w + 0.45, 0.65, 0.09)
bpy.ops.object.transform_apply(scale=True)
bv = plank.modifiers.new("Bevel", "BEVEL"); bv.width = 0.05; bv.segments = 3
plank.data.materials.append(wood)
pivot_child(plank)

# ------------------------------------------------------------ island + ocean
SEA = ground_z - 0.9
ICX, ICY = 1.0, seat_y


def island_radius(theta):
    return 34 + 3.0 * math.sin(3 * theta + 1.0) + 2.0 * math.sin(5 * theta + 2.3) + 1.2 * math.sin(9 * theta)


def smooth(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


bm = bmesh.new()
bmesh.ops.create_grid(bm, x_segments=170, y_segments=170, size=52)
for v in bm.verts:
    v.co.x += ICX
    v.co.y += ICY
    dx, dy = v.co.x - ICX, v.co.y - ICY
    r, th = math.hypot(dx, dy), math.atan2(dy, dx)
    t = (r - (island_radius(th) - 5)) / 9
    v.co.z = ground_z - smooth(t) * 3.4 + (random.uniform(-0.04, 0.04) if t > 0 else 0.0)
drop = [f for f in bm.faces if all(
    math.hypot(v.co.x - ICX, v.co.y - ICY) > island_radius(math.atan2(v.co.y - ICY, v.co.x - ICX)) + 6 for v in f.verts)]
bmesh.ops.delete(bm, geom=drop, context="FACES")
island_me = bpy.data.meshes.new("Island")
bm.to_mesh(island_me)
bm.free()
island = bpy.data.objects.new("Island", island_me)
land.objects.link(island)
island_me.polygons.foreach_set("use_smooth", [True] * len(island_me.polygons))

soil, n, L, b = new_mat("IslandGround")
gp = n.new("ShaderNodeNewGeometry")
sz = n.new("ShaderNodeSeparateXYZ"); L(gp.outputs["Position"], sz.inputs[0])
hmap = n.new("ShaderNodeMapRange")
hmap.inputs["From Min"].default_value = SEA - 0.5
hmap.inputs["From Max"].default_value = ground_z - 0.05
L(sz.outputs["Z"], hmap.inputs["Value"])
sn_ = n.new("ShaderNodeTexNoise"); sn_.inputs["Scale"].default_value = 4; sn_.inputs["Detail"].default_value = 8
jit = n.new("ShaderNodeMath"); jit.operation = "MULTIPLY_ADD"; jit.inputs[1].default_value = 0.15
L(sn_.outputs["Fac"], jit.inputs[0]); L(hmap.outputs["Result"], jit.inputs[2])
gr = n.new("ShaderNodeValToRGB")
e = gr.color_ramp.elements
e[0].color = (0.25, 0.2, 0.13, 1); e[0].position = 0.12          # wet sand
e[1].color = (0.13, 0.3, 0.07, 1); e[1].position = 0.97          # grass soil
e2 = e.new(0.3); e2.color = (0.78, 0.67, 0.48, 1)               # dry sand
e3 = e.new(0.82); e3.color = (0.74, 0.64, 0.45, 1)
L(jit.outputs[0], gr.inputs["Fac"])
L(gr.outputs["Color"], b.inputs["Base Color"])
sbump = n.new("ShaderNodeBump"); sbump.inputs["Strength"].default_value = 0.25
L(sn_.outputs["Fac"], sbump.inputs["Height"]); L(sbump.outputs["Normal"], b.inputs["Normal"])
b.inputs["Roughness"].default_value = 0.9
island.data.materials.append(soil)

# grass only on the island top
lawn = bpy.data.meshes["Lawn"]
bm = bmesh.new()
bm.from_mesh(lawn)
off = []
for f in bm.faces:
    c = f.calc_center_median()
    if math.hypot(c.x - ICX, c.y - ICY) > island_radius(math.atan2(c.y - ICY, c.x - ICX)) - 5.5:
        off.append(f)
bmesh.ops.delete(bm, geom=off, context="FACES")
bm.to_mesh(lawn)
bm.free()

# ocean: glossy water with two layers of moving ripples
ocean_m, n, L, b = new_mat("Ocean")
b.inputs["Base Color"].default_value = (0.01, 0.07, 0.09, 1)
b.inputs["Roughness"].default_value = 0.07
b.inputs["IOR"].default_value = 1.33
otime = n.new("ShaderNodeValue"); frame_driver(otime.outputs[0], "default_value", "frame/90")
oc = n.new("ShaderNodeTexCoord")
bumps = []
for scale, stretch, strength in ((0.35, (0.5, 1.4, 1), 0.25), (2.2, (0.7, 1.2, 1), 0.08)):
    om = n.new("ShaderNodeMapping"); om.inputs["Scale"].default_value = stretch
    L(oc.outputs["Object"], om.inputs["Vector"])
    on_ = n.new("ShaderNodeTexNoise"); on_.noise_dimensions = "4D"
    on_.inputs["Scale"].default_value = scale; on_.inputs["Detail"].default_value = 3
    L(om.outputs[0], on_.inputs["Vector"]); L(otime.outputs[0], on_.inputs["W"])
    ob = n.new("ShaderNodeBump"); ob.inputs["Strength"].default_value = strength
    L(on_.outputs["Fac"], ob.inputs["Height"])
    bumps.append(ob)
L(bumps[0].outputs["Normal"], bumps[1].inputs["Normal"])
L(bumps[1].outputs["Normal"], b.inputs["Normal"])
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, seat_y, SEA))
ocean = put(bpy.context.object, land)
ocean.name = "Ocean"
ocean.scale = (3000, 3000, 1)
ocean.data.materials.append(ocean_m)

# hills become distant islands: sandy feet in the water
for o in bpy.data.objects:
    if o.type == "MESH" and o.data.materials and o.data.materials[0].name == "Hills":
        o.location.z = SEA - o.dimensions.z * 0.35

# beach rocks
rock_m, n, L, b = new_mat("Rock")
rn = n.new("ShaderNodeTexNoise"); rn.inputs["Scale"].default_value = 3; rn.inputs["Detail"].default_value = 10
rr = n.new("ShaderNodeValToRGB")
rr.color_ramp.elements[0].color = (0.12, 0.11, 0.1, 1); rr.color_ramp.elements[1].color = (0.42, 0.4, 0.36, 1)
L(rn.outputs["Fac"], rr.inputs["Fac"]); L(rr.outputs["Color"], b.inputs["Base Color"])
rb2 = n.new("ShaderNodeBump"); rb2.inputs["Strength"].default_value = 0.6
L(rn.outputs["Fac"], rb2.inputs["Height"]); L(rb2.outputs["Normal"], b.inputs["Normal"])
b.inputs["Roughness"].default_value = 0.85
for i in range(30):
    th = random.uniform(0, math.tau)
    r = island_radius(th) + random.uniform(-2.5, 1.5)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1,
                                          location=(ICX + math.cos(th) * r, ICY + math.sin(th) * r, SEA + 0.1))
    rk = put(bpy.context.object, land); rk.name = "Rock"
    s_ = random.uniform(0.4, 1.7)
    rk.scale = (s_ * random.uniform(0.8, 1.4), s_ * random.uniform(0.8, 1.4), s_ * random.uniform(0.5, 0.9))
    rk.rotation_euler = (random.uniform(0, 3), random.uniform(0, 3), random.uniform(0, 3))
    dm = rk.modifiers.new("Rough", "DISPLACE")
    tx_ = bpy.data.textures.new("RockNoise", "VORONOI"); tx_.noise_scale = 0.8
    dm.texture = tx_; dm.strength = 0.35
    rk.data.materials.append(rock_m)
    bpy.ops.object.shade_smooth()

# conifers around the island's edge, kept out of the camera views
CAMS = [(8, seat_y + 27), (6, seat_y + 21), (-23, seat_y - 4), (-21, seat_y + 1.5), (-10, seat_y - 11), (-7, seat_y - 15)]
spots = []
tries = 0
while len(spots) < 8 and tries < 4000:
    tries += 1
    th = random.uniform(0, math.tau)
    r = random.uniform(19, island_radius(th) - 6.5)
    x, y = ICX + math.cos(th) * r, ICY + math.sin(th) * r
    if x < 14:                                               # keep the sea open in every shot
        continue
    if math.hypot(x - TX, y - seat_y) < 13 or math.hypot(x, y - seat_y) < 11:
        continue
    if any(math.hypot(x - cx, y - cy) < 8 for cx, cy in CAMS):
        continue
    if any(math.hypot(x - sx, y - sy) < 5 for sx, sy, _ in spots):
        continue
    spots.append((x, y, random.uniform(10, 19)))
make_conifers(spots, ground_z, land, seed=9)

# ------------------------------------------------------------ ground detail: tufts, clover, flowers, pebbles, leaves
detail = bpy.data.collections.new("GroundDetail")
scene.collection.children.link(detail)
src = bpy.data.collections.new("GroundDetailSources")
detail.children.link(src)


def src_obj(name, me):
    o = bpy.data.objects.new(name, me)
    src.objects.link(o)
    o.hide_render = o.hide_viewport = True
    return o


def mesh_from(name, verts, faces, mats, face_mats=None, uvs=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    if uvs:
        uvl = me.uv_layers.new(name="UVMap")
        for li, loop in enumerate(me.loops):
            uvl.data[li].uv = uvs[loop.vertex_index]
    for m in mats:
        me.materials.append(m)
    if face_mats:
        for poly, mi in zip(me.polygons, face_mats):
            poly.material_index = mi
    return me


def plain(name, color, rough=0.6):
    m, *_ = new_mat(name)
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*color, 1)
    m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = rough
    return m


blade_m = bpy.data.materials["GrassBlade"]
stem_m = plain("Stem", (0.12, 0.3, 0.06))
clover_m = plain("Clover", (0.06, 0.2, 0.04), 0.5)
petal_w = plain("DaisyPetal", (0.95, 0.94, 0.9), 0.5)
petal_y = plain("Dandelion", (1.0, 0.72, 0.05), 0.6)
disc_y = plain("DaisyHeart", (0.95, 0.6, 0.05), 0.6)
pebble_m = plain("Pebble", (0.32, 0.3, 0.27), 0.8)

# tall grass tuft: 7 arching blades
vs, fs = [], []
for k in range(7):
    a = k * math.tau / 7 + random.uniform(-0.3, 0.3)
    d = Vector((math.cos(a), math.sin(a), 0))
    side = Vector((-d.y, d.x, 0)) * 0.035
    h = random.uniform(0.8, 1.2)
    lean = random.uniform(0.15, 0.35)
    pts = [d * lean * h * (f * f) + Vector((0, 0, h * f)) for f in (0, 0.35, 0.7, 1.0)]
    for s_ in range(3):
        i = len(vs)
        w0, w1 = 1 - s_ / 3, 1 - (s_ + 1) / 3
        vs += [pts[s_] - side * w0, pts[s_] + side * w0, pts[s_ + 1] + side * w1, pts[s_ + 1] - side * w1]
        fs.append((i, i + 1, i + 2, i + 3))
tuft = src_obj("TuftSrc", mesh_from("Tuft", vs, fs, [blade_m]))

# clover: three round leaves on a short stalk
vs, fs = [], []
for k in range(3):
    a = k * math.tau / 3
    c = Vector((math.cos(a) * 0.07, math.sin(a) * 0.07, 0.12))
    i = len(vs)
    for j in range(8):
        aa = j * math.tau / 8
        vs.append(c + Vector((math.cos(aa) * 0.065, math.sin(aa) * 0.065, 0.01 * math.cos(aa))))
    fs.append(tuple(range(i, i + 8)))
clover = src_obj("CloverSrc", mesh_from("Clover", vs, fs, [clover_m]))


def flower(name, head_mat, petals, petal_len, height):
    vs, fs, fm = [], [], []
    w = 0.012
    for side in (Vector((w, 0, 0)), Vector((0, w, 0))):                 # crossed stem cards
        i = len(vs)
        vs += [-side, side, side + Vector((0, 0, height)), -side + Vector((0, 0, height))]
        fs.append((i, i + 1, i + 2, i + 3)); fm.append(0)
    top = Vector((0, 0, height))
    for k in range(petals):
        a = k * math.tau / petals
        d = Vector((math.cos(a), math.sin(a), 0.15))
        sd_ = Vector((-math.sin(a), math.cos(a), 0)) * 0.022
        i = len(vs)
        vs += [top - sd_, top + sd_, top + d * petal_len + sd_ * 0.6, top + d * petal_len - sd_ * 0.6]
        fs.append((i, i + 1, i + 2, i + 3)); fm.append(1)
    i = len(vs)
    for j in range(6):
        aa = j * math.tau / 6
        vs.append(top + Vector((math.cos(aa) * 0.035, math.sin(aa) * 0.035, 0.012)))
    fs.append(tuple(range(i, i + 6))); fm.append(2)
    return src_obj(name, mesh_from(name, vs, fs, [stem_m, head_mat, disc_y], fm))


daisy = flower("DaisySrc", petal_w, 12, 0.07, 0.5)
dandelion = flower("DandelionSrc", petal_y, 18, 0.045, 0.38)
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.06, location=(0, 0, 0.02))
peb = bpy.context.object
peb.scale = (1.3, 1.0, 0.6)
bpy.ops.object.transform_apply(scale=True)
peb.data.materials.append(pebble_m)
pebble = src_obj("PebbleSrc", peb.data)
bpy.data.objects.remove(peb, do_unlink=True)
leaf_flat = src_obj("FallenLeafSrc", mesh_from("FallenLeaf", [(-0.17, -0.06, 0.01), (-0.17, 0.06, 0.01),
                                                               (0.17, 0.06, 0.01), (0.17, -0.06, 0.01)],
                                                [(0, 1, 2, 3)], [bpy.data.materials["OakLeaf"]],
                                                uvs=[(0, 0), (0, 1), (1, 1), (1, 0)]))


def scatter_detail(name, inst, density, scale=(0.7, 1.3), tilt=0.15):
    o = bpy.data.objects.new(name, bpy.data.meshes["Lawn"])
    detail.objects.link(o)
    g = bpy.data.node_groups.new(name, "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, LL = g.nodes, g.links.new
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    dist = N.new("GeometryNodeDistributePointsOnFaces"); dist.inputs["Density"].default_value = density
    dist.inputs["Seed"].default_value = abs(hash(name)) % 1000
    ins = N.new("GeometryNodeInstanceOnPoints")
    info = N.new("GeometryNodeObjectInfo"); info.inputs["Object"].default_value = inst
    rot = N.new("FunctionNodeRandomValue"); rot.data_type = "FLOAT_VECTOR"
    rot.inputs["Min"].default_value = (-tilt, -tilt, 0); rot.inputs["Max"].default_value = (tilt, tilt, math.tau)
    scl = N.new("FunctionNodeRandomValue"); scl.data_type = "FLOAT"
    scl.inputs[2].default_value, scl.inputs[3].default_value = scale
    LL(gi.outputs[0], dist.inputs["Mesh"]); LL(dist.outputs["Points"], ins.inputs["Points"])
    LL(info.outputs["Geometry"], ins.inputs["Instance"])
    LL(rot.outputs["Value"], ins.inputs["Rotation"]); LL(scl.outputs[1], ins.inputs["Scale"])
    LL(ins.outputs[0], go.inputs[0])
    o.modifiers.new(name, "NODES").node_group = g


scatter_detail("TallGrassTufts", tuft, 1.4, (0.6, 1.4))
scatter_detail("Clover", clover, 5.0, (0.7, 1.4), 0.05)
scatter_detail("Daisies", daisy, 0.9, (0.8, 1.3))
scatter_detail("Dandelions", dandelion, 0.6, (0.8, 1.3))
scatter_detail("Pebbles", pebble, 0.25, (0.5, 1.8), 0.6)
scatter_detail("FallenLeaves", leaf_flat, 0.9, (0.7, 1.3), 0.25)

# ferns around the oak's roots
fern_m = plain("Fern", (0.07, 0.22, 0.04), 0.55)
for i in range(10):
    vs, fs = [], []
    for k in range(7):
        a = k * math.tau / 7 + random.uniform(-0.2, 0.2)
        d = Vector((math.cos(a), math.sin(a), 0))
        sd_ = Vector((-d.y, d.x, 0))
        ln_ = random.uniform(0.9, 1.4)
        pts = [d * ln_ * f + Vector((0, 0, 0.9 * ln_ * f - 0.75 * ln_ * f * f)) for f in (0, 0.25, 0.5, 0.75, 1.0)]
        for s_ in range(4):
            w0 = 0.16 * math.sin(math.pi * (s_ / 4) * 0.9 + 0.15)
            w1 = 0.16 * math.sin(math.pi * ((s_ + 1) / 4) * 0.9 + 0.15) * (0.2 if s_ == 3 else 1)
            j = len(vs)
            vs += [pts[s_] - sd_ * w0, pts[s_] + sd_ * w0, pts[s_ + 1] + sd_ * w1, pts[s_ + 1] - sd_ * w1]
            fs.append((j, j + 1, j + 2, j + 3))
    fe = bpy.data.objects.new(f"Fern{i}", mesh_from("Fern", vs, fs, [fern_m]))
    detail.objects.link(fe)
    a = random.uniform(0, math.tau)
    rr_ = random.uniform(2.6, 4.5)
    fe.location = (TX + math.cos(a) * rr_, seat_y + math.sin(a) * rr_, ground_z)
    fe.scale = [random.uniform(0.8, 1.3)] * 3
    fe.rotation_euler.z = random.uniform(0, math.tau)

# ------------------------------------------------------------ sunset sky, light shafts
SUN_ELEV, SUN_ROT = 5, -12
sky = next(nd for nd in scene.world.node_tree.nodes if nd.type == "TEX_SKY")
sky.sun_elevation = math.radians(SUN_ELEV)
sky.sun_rotation = math.radians(SUN_ROT)
sky.sun_size = math.radians(2.4)
sky.sun_intensity = 0.7
sky.dust_density = 3.5
sky.ozone_density = 3.0          # pushes the upper sky toward pastel purple
wnt = scene.world.node_tree
wnt.nodes["Background"].inputs["Strength"].default_value = 0.55
vol = wnt.nodes.new("ShaderNodeVolumePrincipled")
vol.inputs["Density"].default_value = 0.0011
vol.inputs["Anisotropy"].default_value = 0.6
vol.inputs["Color"].default_value = (1.0, 0.9, 0.82, 1)
# (a world volume blacks out the sky in EEVEE; light shafts come from the compositor instead)
wnt.nodes.remove(vol)
ee = scene.eevee
for attr, val in (("volumetric_end", 260.0), ("volumetric_tile_size", "4"), ("volumetric_samples", 96),
                  ("volumetric_shadow_samples", 32), ("use_volumetric_shadows", True)):
    try:
        setattr(ee, attr, val)
    except (AttributeError, TypeError):
        pass
sun = bpy.data.objects["Sun"]
sun.rotation_euler = (math.radians(90 - SUN_ELEV), 0, math.radians(SUN_ROT + 180))
sun.data.energy = 7.0
sun.data.color = (1.0, 0.68, 0.4)
try:
    sun.data.volume_factor = 3.0
except AttributeError:
    pass
bpy.data.objects["SkyFill"].data.energy = 0.45
bpy.data.objects["SkyFill"].data.color = (0.62, 0.58, 1.0)
scene.world.mist_settings.start = 20
scene.world.mist_settings.depth = 200
sun_dir = Vector((-math.sin(math.radians(SUN_ROT)), math.cos(math.radians(SUN_ROT)), 0))

# soft puffy clouds
cloud, n, L, b = new_mat("PuffCloud")
b.inputs["Base Color"].default_value = (1.0, 0.9, 0.92, 1)
b.inputs["Roughness"].default_value = 1.0
b.inputs["Emission Color"].default_value = (1.0, 0.74, 0.7, 1)
b.inputs["Emission Strength"].default_value = 0.45
b.inputs["Transmission Weight"].default_value = 0.0
for i in range(26):
    c0 = Vector((random.uniform(-220, 220), seat_y + random.uniform(-60, 320), random.uniform(45, 80)))
    for k in range(random.randint(2, 5)):
        bpy.ops.mesh.primitive_cube_add(location=c0 + Vector((random.uniform(-14, 14), random.uniform(-8, 8),
                                                              random.uniform(-1.5, 1.5))))
        cb = put(bpy.context.object, fx); cb.name = "Cloud"
        cb.scale = (random.uniform(6, 14), random.uniform(4, 8), random.uniform(1.8, 3.2))
        bvc = cb.modifiers.new("Soft", "BEVEL"); bvc.width = 1.6; bvc.segments = 5
        cb.data.materials.append(cloud)
        cb.visible_shadow = False
        bpy.ops.object.shade_smooth()

# ------------------------------------------------------------ fireflies + dust
glow, n, L, b = new_mat("Firefly")
n.remove(b)
oi = n.new("ShaderNodeObjectInfo")
tv = n.new("ShaderNodeValue"); frame_driver(tv.outputs[0], "default_value", "frame/24")
m1 = n.new("ShaderNodeMath"); m1.operation = "MULTIPLY"; m1.inputs[1].default_value = 40
L(oi.outputs["Random"], m1.inputs[0])
m2 = n.new("ShaderNodeMath"); m2.operation = "MULTIPLY_ADD"; m2.inputs[1].default_value = 2.2
L(tv.outputs[0], m2.inputs[0]); L(m1.outputs[0], m2.inputs[2])
sn = n.new("ShaderNodeMath"); sn.operation = "SINE"; L(m2.outputs[0], sn.inputs[0])
mr = n.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = -1
mr.inputs["To Min"].default_value = 0.0; mr.inputs["To Max"].default_value = 9
L(sn.outputs[0], mr.inputs["Value"])
em = n.new("ShaderNodeEmission"); em.inputs["Color"].default_value = (1.0, 0.75, 0.3, 1)
L(mr.outputs["Result"], em.inputs["Strength"]); L(em.outputs[0], n["Material Output"].inputs["Surface"])
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.045, location=(0, 0, -50))
dot = put(bpy.context.object, fx); dot.name = "FireflyDot"
dot.data.materials.append(glow)
dot.hide_render = dot.hide_viewport = True

ff = bpy.data.objects.new("Fireflies", bpy.data.meshes.new("FirefliesBase"))
fx.objects.link(ff)
g = bpy.data.node_groups.new("Fireflies", "GeometryNodeTree")
g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
N, LL = g.nodes, g.links.new
N.new("NodeGroupInput")
gout = N.new("NodeGroupOutput")
pts = N.new("GeometryNodePoints"); pts.inputs["Count"].default_value = 170
rp = N.new("FunctionNodeRandomValue"); rp.data_type = "FLOAT_VECTOR"
rp.inputs["Min"].default_value = (-14, seat_y - 16, ground_z + 0.2)
rp.inputs["Max"].default_value = (16, seat_y + 18, bar_z + 7)
LL(rp.outputs["Value"], pts.inputs["Position"])
st = N.new("GeometryNodeInputSceneTime")
tn = N.new("ShaderNodeTexNoise"); tn.noise_dimensions = "4D"; tn.inputs["Scale"].default_value = 0.25
pos = N.new("GeometryNodeInputPosition")
wm = N.new("ShaderNodeMath"); wm.operation = "MULTIPLY"; wm.inputs[1].default_value = 0.12
LL(st.outputs["Seconds"], wm.inputs[0]); LL(wm.outputs[0], tn.inputs["W"]); LL(pos.outputs[0], tn.inputs["Vector"])
off = N.new("ShaderNodeVectorMath"); off.operation = "MULTIPLY_ADD"
off.inputs[1].default_value = (3.0, 3.0, 2.0); off.inputs[2].default_value = (-1.5, -1.5, -1.0)
LL(tn.outputs["Color"], off.inputs[0])
sp_ = N.new("GeometryNodeSetPosition")
LL(pts.outputs[0], sp_.inputs["Geometry"]); LL(off.outputs[0], sp_.inputs["Offset"])
ins = N.new("GeometryNodeInstanceOnPoints")
di = N.new("GeometryNodeObjectInfo"); di.inputs["Object"].default_value = dot
rs = N.new("FunctionNodeRandomValue"); rs.data_type = "FLOAT"; rs.inputs[2].default_value = 0.3; rs.inputs[3].default_value = 1.1
LL(sp_.outputs[0], ins.inputs["Points"]); LL(di.outputs["Geometry"], ins.inputs["Instance"])
LL(rs.outputs[1], ins.inputs["Scale"]); LL(ins.outputs[0], gout.inputs[0])
ff.modifiers.new("Fireflies", "NODES").node_group = g

# ------------------------------------------------------------ butterflies
wing_m, n, L, b = new_mat("ButterflyWing")
wtc = n.new("ShaderNodeTexCoord"); wsep = n.new("ShaderNodeSeparateXYZ"); L(wtc.outputs["Generated"], wsep.inputs[0])
wgr = n.new("ShaderNodeValToRGB")
wgr.color_ramp.elements[0].color = (1.0, 0.5, 0.05, 1); wgr.color_ramp.elements[0].position = 0.7
wgr.color_ramp.elements[1].color = (0.02, 0.01, 0.0, 1); wgr.color_ramp.elements[1].position = 0.85
L(wsep.outputs["X"], wgr.inputs["Fac"])
L(wgr.outputs["Color"], b.inputs["Base Color"]); L(wgr.outputs["Color"], b.inputs["Emission Color"])
b.inputs["Emission Strength"].default_value = 0.6
b.inputs["Transmission Weight"].default_value = 0.4
for i in range(6):
    root = bpy.data.objects.new(f"Butterfly{i}", None)
    root.empty_display_size = 0.2
    fx.objects.link(root)
    for s in (1, -1):
        me = bpy.data.meshes.new("Wing")
        me.from_pydata([(0, 0.08, 0), (s * 0.34, 0.22, 0.02), (s * 0.42, 0.0, 0.03), (s * 0.28, -0.2, 0.0),
                        (0, -0.05, 0)], [], [(0, 1, 2, 3, 4)])
        me.materials.append(wing_m)
        w = bpy.data.objects.new("Wing", me)
        fx.objects.link(w)
        w.parent = root
        w.rotation_mode = "XYZ"
        frame_driver(w, "rotation_euler", f"{-s} * (0.25 + 0.95 * abs(sin(frame * 0.55 + {i * 1.7:.2f})))", 1)
    cu = bpy.data.curves.new(f"FlightPath{i}", "CURVE")
    cu.dimensions = "3D"
    spl = cu.splines.new("NURBS")
    spl.points.add(7)
    cx, cy, rad = random.uniform(-5, 6), seat_y + random.uniform(-4, 8), random.uniform(2.5, 5.5)
    for j, pt in enumerate(spl.points):
        a = j * math.tau / 8
        pt.co = (cx + math.cos(a) * rad * random.uniform(0.7, 1.2), cy + math.sin(a) * rad * random.uniform(0.7, 1.2),
                 ground_z + random.uniform(1.0, 5.0), 1)
    spl.use_cyclic_u = True
    spl.order_u = 4
    path = bpy.data.objects.new(f"FlightPath{i}", cu)
    path.hide_render = True
    fx.objects.link(path)
    con = root.constraints.new("FOLLOW_PATH")
    con.target = path
    con.use_curve_follow = True
    con.use_fixed_location = True
    con.forward_axis = "FORWARD_Y"
    con.up_axis = "UP_Z"
    frame_driver(con, "offset_factor", f"(frame / {random.randint(260, 420)} + {random.random():.2f}) % 1")
    root.scale = (1.3, 1.3, 1.3)

# ------------------------------------------------------------ ice cream, body motion, glances
from characters import give_ice_cream, liven_body, glance
if COUPLE:
    her, him = RIGS
    give_ice_cream(her, "Left", [38, 182, 246, 372], FRAMES, pivot, col, new_mat, put,
                   flavor="Strawberry", color=(1.0, 0.62, 0.7), tag="Her")
    give_ice_cream(him, "Right", [70, 200, 268, 400], FRAMES, pivot, col, new_mat, put,
                   flavor="Chocolate", color=(0.3, 0.16, 0.08), tag="Him")
    liven_body(her, lead=6, skip=("LeftUpperArm", "LeftLowerArm"))
    liven_body(him, lead=4, skip=("RightUpperArm", "RightLowerArm"))
    LOOKS = [(100, 152), (288, 338), (420, 472)]          # they look at each other
    glance(her, him, LOOKS)
    glance(him, her, [(a + 4, b - 2) for a, b in LOOKS])
else:
    give_ice_cream(RIGS[0], "Right", [34, 92, 152, 214, 270, 334, 392, 446], FRAMES, pivot, col, new_mat, put)
    liven_body(RIGS[0], lead=6, skip=("RightUpperArm", "RightLowerArm"))

# ------------------------------------------------------------ compositor: lighter haze, lens ghosts, pastel lift
cn = scene.node_tree.nodes
for node in cn:
    if node.type == "MATH":
        node.inputs[1].default_value = 0.3
    if node.type == "COLORBALANCE":
        node.lift = (1.02, 0.98, 1.06)
glare = next(nd for nd in cn if nd.type == "GLARE")
ghosts = cn.new("CompositorNodeGlare")
ghosts.glare_type = "GHOSTS"
ghosts.threshold = 1.2
ghosts.mix = -0.88
cn.remove(ghosts)   # ghosts smeared an orange blob mid-frame; sun beams are added per shot instead

# ------------------------------------------------------------ preview camera (video cameras come next)
cam = scene.camera
tgt = bpy.data.objects["CameraTarget"]
tgt.location = (1.5, seat_y + 6, seat_top + 3.2)
cam.location = (-5.5, seat_y - 21, ground_z + 2.6)
cam.data.lens = 28
cam.data.dof.aperture_fstop = 5.6
for m in bpy.data.materials:                      # old background trees sit back in the haze
    if m.name in ("Leaves", "LeavesLight"):
        m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.08, 0.17, 0.06, 1)

scene.view_settings.exposure = 0.75
scene.view_settings.look = "AgX - Medium High Contrast"
for node in scene.node_tree.nodes:
    if node.type == "MATH":
        node.inputs[1].default_value = 0.16
    if node.type == "COLORBALANCE":
        node.gain = (1.1, 1.0, 0.86)
scene.render.use_motion_blur = True
scene.render.motion_blur_shutter = 0.5
scene.frame_set(16)
if OUT:
    bpy.ops.wm.save_as_mainfile(filepath=OUT)
    print("Saved", OUT)
