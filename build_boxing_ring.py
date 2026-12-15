"""
Quiet boxing gym: ring with ropes and corner posts in an empty concrete gym (heavy bags, benches,
high windows), lit by warm pendant lamps and cool window daylight through light dust.

  blender -b fighters_rigs.blend -P build_boxing_ring.py -- <out.blend>
Fighters come from scene["rig_order"]: first = red corner (left), second = blue corner (right).
"""

import math
import random
import sys

import bmesh
import bpy
from mathutils import Vector

random.seed(4)
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else ""
scene = bpy.context.scene
FPS = 30
DUR_S = 30
RING = 13.0           # half-width of the ring floor (26 x 26 studs)
TOP = 3.0             # ring floor height
GAP = 2.4             # each fighter's distance from centre at the start

_order = list(scene.get("rig_order", []))
RIGS = [bpy.data.objects[n] for n in _order] if _order else [o for o in bpy.data.objects if o.type == "ARMATURE"]


def mat(name, color, rough=0.5, metal=0.0, emit=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*color, 1)
        b.inputs["Emission Strength"].default_value = emit
    return m


def coll(name):
    c = bpy.data.collections.new(name)
    scene.collection.children.link(c)
    return c


def put(o, c):
    for x in list(o.users_collection):
        x.objects.unlink(o)
    c.objects.link(o)
    return o


def box(name, loc, size, material, c, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(location=loc)
    o = put(bpy.context.object, c)
    o.name = name
    o.scale = (size[0] / 2, size[1] / 2, size[2] / 2)
    bpy.ops.object.transform_apply(scale=True, location=False)
    if bevel:
        m = o.modifiers.new("Bevel", "BEVEL")
        m.width = bevel
        m.segments = 3
    o.data.materials.append(material)
    return o


def tube(name, a, b, r, material, c, verts=16):
    a, b = Vector(a), Vector(b)
    d = b - a
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=d.length, location=(a + b) / 2)
    o = put(bpy.context.object, c)
    o.name = name
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d.normalized())
    o.data.materials.append(material)
    bpy.ops.object.shade_smooth()
    return o


# ------------------------------------------------------------ fighters: face off, on the canvas
for a in RIGS:
    for b in a.pose.bones:
        b.rotation_mode = "XYZ"
        b.rotation_euler = (0, 0, 0)
for a, x, rot in zip(RIGS, (-GAP, GAP), (-90, 90)):       # red faces +X, blue faces -X
    a.rotation_euler.z = math.radians(rot)
    bpy.context.view_layer.update()
    root = a.matrix_world @ a.pose.bones["Root"].head
    hip = a.matrix_world @ a.pose.bones["LowerTorso"].head
    a.location += Vector((x - hip.x, -hip.y, TOP - root.z))
bpy.context.view_layer.update()

# ------------------------------------------------------------ the ring
ring_c = coll("Ring")
canvas = bpy.data.materials.new("Canvas")
canvas.use_nodes = True
n, L = canvas.node_tree.nodes, canvas.node_tree.links.new
cb = n["Principled BSDF"]
tc = n.new("ShaderNodeTexCoord")
sep = n.new("ShaderNodeSeparateXYZ"); L(tc.outputs["Object"], sep.inputs[0])
rad = n.new("ShaderNodeVectorMath"); rad.operation = "LENGTH"
mp = n.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1, 1, 0)
L(tc.outputs["Object"], mp.inputs["Vector"]); L(mp.outputs[0], rad.inputs[0])
ring_logo = n.new("ShaderNodeValToRGB")
e = ring_logo.color_ramp.elements
e[0].color = (0.05, 0.12, 0.35, 1); e[0].position = 0.0
e[1].color = (0.72, 0.75, 0.8, 1); e[1].position = 0.6
mid = e.new(0.55); mid.color = (0.05, 0.12, 0.35, 1)
gold = e.new(0.5); gold.color = (0.85, 0.65, 0.15, 1)
inner = e.new(0.47); inner.color = (0.05, 0.12, 0.35, 1)
ring_logo.color_ramp.interpolation = "CONSTANT"
scl = n.new("ShaderNodeMath"); scl.operation = "MULTIPLY"; scl.inputs[1].default_value = 1 / 4.0
L(rad.outputs["Value"], scl.inputs[0]); L(scl.outputs[0], ring_logo.inputs["Fac"])
nz = n.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 40
bump = n.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.08
L(nz.outputs["Fac"], bump.inputs["Height"]); L(bump.outputs["Normal"], cb.inputs["Normal"])
L(ring_logo.outputs["Color"], cb.inputs["Base Color"])
cb.inputs["Roughness"].default_value = 0.75

apron = mat("Apron", (0.04, 0.07, 0.25), 0.6)
stripe = mat("ApronStripe", (0.85, 0.65, 0.15), 0.4, metal=0.6)
post_m = mat("Post", (0.85, 0.86, 0.9), 0.2, metal=1.0)
red = mat("CornerRed", (0.75, 0.04, 0.04), 0.45)
blue = mat("CornerBlue", (0.03, 0.12, 0.7), 0.45)
white = mat("CornerWhite", (0.85, 0.85, 0.85), 0.45)
rope_cols = [mat("RopeRed", (0.8, 0.05, 0.05), 0.35), mat("RopeWhite", (0.9, 0.9, 0.9), 0.35),
             mat("RopeBlue", (0.05, 0.15, 0.8), 0.35)]

floor = box("RingFloor", (0, 0, TOP - 0.15), (2 * RING + 1.2, 2 * RING + 1.2, 0.3), canvas, ring_c, bevel=0.08)
box("RingBase", (0, 0, (TOP - 0.3) / 2), (2 * RING + 1.0, 2 * RING + 1.0, TOP - 0.3), apron, ring_c)
for s in (-1, 1):
    box("ApronStripeX", (0, s * (RING + 0.51), TOP - 0.55), (2 * RING + 1.0, 0.03, 0.18), stripe, ring_c)
    box("ApronStripeY", (s * (RING + 0.51), 0, TOP - 0.55), (0.03, 2 * RING + 1.0, 0.18), stripe, ring_c)
corners = [(-RING, -RING, red), (RING, RING, blue), (-RING, RING, white), (RING, -RING, white)]
for cx, cy, pad in corners:
    tube("Post", (cx, cy, 0), (cx, cy, TOP + 4.4), 0.22, post_m, ring_c)
    box("CornerPad", (cx - math.copysign(0.25, cx), cy - math.copysign(0.25, cy), TOP + 2.2),
        (0.7, 0.7, 3.6), pad, ring_c, bevel=0.15)
for k, h in enumerate((1.2, 2.3, 3.4)):
    for (x0, y0), (x1, y1) in (((-RING, -RING), (RING, -RING)), ((RING, -RING), (RING, RING)),
                               ((RING, RING), (-RING, RING)), ((-RING, RING), (-RING, -RING))):
        tube("Rope", (x0, y0, TOP + h), (x1, y1, TOP + h), 0.09, rope_cols[k], ring_c, verts=10)
# steps up to the red corner
for i in range(4):
    box("Step", (-RING - 1.6 - i * 0.7, -RING + 1.8, (i + 0.5) * 0.0 + (4 - i) * TOP / 8),
        (0.7, 2.4, (4 - i) * TOP / 4), apron, ring_c)

# ------------------------------------------------------------ quiet, empty boxing gym around the ring
gym = coll("Gym")
W, D, H = 46.0, 42.0, 20.0          # half-width, half-depth, ceiling height
concrete = bpy.data.materials.new("Concrete")
concrete.use_nodes = True
n, L = concrete.node_tree.nodes, concrete.node_tree.links.new
cbsdf = n["Principled BSDF"]
cn1 = n.new("ShaderNodeTexNoise"); cn1.inputs["Scale"].default_value = 0.35; cn1.inputs["Detail"].default_value = 10
cr = n.new("ShaderNodeValToRGB")
cr.color_ramp.elements[0].color = (0.11, 0.105, 0.1, 1)
cr.color_ramp.elements[1].color = (0.3, 0.29, 0.27, 1)
L(cn1.outputs["Fac"], cr.inputs["Fac"]); L(cr.outputs["Color"], cbsdf.inputs["Base Color"])
cn2 = n.new("ShaderNodeTexNoise"); cn2.inputs["Scale"].default_value = 30
rough = n.new("ShaderNodeMapRange"); rough.inputs["To Min"].default_value = 0.55; rough.inputs["To Max"].default_value = 0.9
L(cn2.outputs["Fac"], rough.inputs["Value"]); L(rough.outputs["Result"], cbsdf.inputs["Roughness"])
cbmp = n.new("ShaderNodeBump"); cbmp.inputs["Strength"].default_value = 0.15
L(cn2.outputs["Fac"], cbmp.inputs["Height"]); L(cbmp.outputs["Normal"], cbsdf.inputs["Normal"])
brick = mat("PaintedBrick", (0.16, 0.17, 0.19), 0.85)
bn = brick.node_tree.nodes
bt = bn.new("ShaderNodeTexBrick")
bt.inputs["Scale"].default_value = 0.6
bt.inputs["Color1"].default_value = (0.17, 0.18, 0.2, 1)
bt.inputs["Color2"].default_value = (0.14, 0.15, 0.17, 1)
bt.inputs["Mortar"].default_value = (0.08, 0.08, 0.09, 1)
brick.node_tree.links.new(bt.outputs["Color"], bn["Principled BSDF"].inputs["Base Color"])
bb = bn.new("ShaderNodeBump"); bb.inputs["Strength"].default_value = 0.4
brick.node_tree.links.new(bt.outputs["Fac"], bb.inputs["Height"])
brick.node_tree.links.new(bb.outputs["Normal"], bn["Principled BSDF"].inputs["Normal"])
ceiling_m = mat("Ceiling", (0.05, 0.05, 0.055), 0.9)
steel = mat("Steel", (0.25, 0.25, 0.27), 0.45, metal=0.9)
leather_r = mat("BagLeatherRed", (0.35, 0.03, 0.03), 0.45)
leather_k = mat("BagLeatherBlack", (0.03, 0.03, 0.03), 0.4)
wood = mat("BenchWood", (0.3, 0.18, 0.09), 0.6)
glass = mat("WindowGlow", (0.75, 0.85, 1.0), 0.2, emit=3.5)

box("GymFloor", (0, 0, -0.1), (2 * W, 2 * D, 0.2), concrete, gym)
box("Ceiling", (0, 0, H + 0.2), (2 * W, 2 * D, 0.4), ceiling_m, gym)
for s in (-1, 1):
    box("WallX", (0, s * D, H / 2), (2 * W, 0.6, H), brick, gym)
    box("WallY", (s * W, 0, H / 2), (0.6, 2 * D, H), brick, gym)
# high windows along the back wall (the cool daylight source)
for k in range(5):
    x = -32 + k * 16
    box("Window", (x, D - 0.32, 14.0), (8.0, 0.05, 3.8), glass, gym)
    box("WindowBar", (x, D - 0.36, 14.0), (0.12, 0.06, 3.8), steel, gym)
# ceiling trusses
for x in range(-40, 41, 10):
    box("Truss", (x, 0, H - 0.6), (0.4, 2 * D, 0.6), steel, gym)
# heavy bags hanging along the side walls, benches below
for k, (x, y) in enumerate(((-36, -20), (-36, -8), (-36, 4), (-36, 16), (36, -16), (36, -2), (36, 12))):
    tube("BagChain", (x, y, H - 0.9), (x, y, 8.8), 0.04, steel, gym, verts=6)
    tube("HeavyBag", (x, y, 3.6), (x, y, 8.8), 0.9, leather_r if k % 2 else leather_k, gym, verts=24)
for x, y in ((-30, 26), (30, -28), (-30, -30), (24, 30)):
    box("BenchTop", (x, y, 1.6), (6, 1.4, 0.25), wood, gym, bevel=0.04)
    for dx in (-2.5, 2.5):
        box("BenchLeg", (x + dx, y, 0.75), (0.25, 1.1, 1.5), steel, gym)

# ------------------------------------------------------------ realistic lighting: practical lamps + window daylight
lights = coll("Lights")
world = bpy.data.worlds.new("GymDark")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.012, 0.014, 0.02, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0
shade_m = mat("LampShade", (0.05, 0.06, 0.05), 0.4, metal=0.7)
bulb_m = mat("LampBulb", (1.0, 0.78, 0.5), 0.2, emit=25.0)

# three industrial pendant lamps over the ring: warm, a bit uneven like real practicals
for k, (x, y, e) in enumerate(((-7.5, -4.0, 3000), (0.5, 1.5, 3400), (7.5, -3.5, 2800), (-6.0, 6.5, 2600), (6.5, 6.0, 2700))):
    z = TOP + 13.5
    tube("LampCord", (x, y, z), (x, y, H), 0.03, steel, lights, verts=6)
    bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=1.4, radius2=0.25, depth=1.0, location=(x, y, z - 0.5))
    shade = put(bpy.context.object, lights)
    shade.name = "LampShade"
    shade.data.materials.append(shade_m)
    bpy.ops.object.shade_smooth()
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.28, location=(x, y, z - 0.95))
    bulb = put(bpy.context.object, lights)
    bulb.name = "Bulb"
    bulb.data.materials.append(bulb_m)
    bulb.visible_shadow = False
    sd = bpy.data.lights.new(f"Pendant{k}", "SPOT")
    sd.energy = e
    sd.color = (1.0, 0.8, 0.58)
    sd.spot_size = math.radians(95)
    sd.spot_blend = 0.6
    sd.shadow_soft_size = 0.35
    so = bpy.data.objects.new(f"Pendant{k}", sd)
    so.location = (x, y, z - 1.1)
    so.rotation_euler = (0, 0, 0)            # spots point down -Z by default
    lights.objects.link(so)
# cool daylight from the high windows, raking across the gym
for k in range(5):
    x = -32 + k * 16
    ad = bpy.data.lights.new(f"WindowLight{k}", "AREA")
    ad.shape = "RECTANGLE"
    ad.size, ad.size_y = 8.0, 3.8
    ad.energy = 900
    ad.color = (0.72, 0.82, 1.0)
    ao = bpy.data.objects.new(f"WindowLight{k}", ad)
    ao.location = (x, D - 0.8, 14.0)
    ao.rotation_euler = (math.radians(-62), 0, 0)      # aim down into the room
    lights.objects.link(ao)
# faint warm bounce off the canvas
bd = bpy.data.lights.new("CanvasBounce", "AREA")
bd.size = 22
bd.energy = 220
bd.color = (1.0, 0.85, 0.7)
bo = bpy.data.objects.new("CanvasBounce", bd)
bo.location = (0, 0, TOP + 0.4)
bo.rotation_euler = (math.radians(180), 0, 0)
lights.objects.link(bo)

# light dust in the air so the window light and lamps show soft beams
haze_m = bpy.data.materials.new("Dust")
haze_m.use_nodes = True
hn = haze_m.node_tree.nodes
hn.remove(hn["Principled BSDF"])
vol = hn.new("ShaderNodeVolumePrincipled")
vol.inputs["Density"].default_value = 0.006
vol.inputs["Anisotropy"].default_value = 0.55
haze_m.node_tree.links.new(vol.outputs[0], hn["Material Output"].inputs["Volume"])
haze = box("Dust", (0, 0, H / 2), (2 * W - 1, 2 * D - 1, H - 0.5), haze_m, lights)
haze.visible_shadow = False
for attr, val in (("volumetric_tile_size", "8"), ("volumetric_samples", 48), ("volumetric_end", 90.0)):
    try:
        setattr(scene.eevee, attr, val)
    except (AttributeError, TypeError):
        pass

# ------------------------------------------------------------ render setup + grade
scene.render.engine = "BLENDER_EEVEE_NEXT"
scene.eevee.use_raytracing = True
scene.eevee.taa_render_samples = 16
scene.render.fps = FPS
scene.frame_start, scene.frame_end = 1, FPS * DUR_S
scene.render.resolution_x, scene.render.resolution_y = 1280, 720
scene.render.use_motion_blur = True
scene.render.motion_blur_shutter = 0.5
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.use_nodes = True
cn, cl = scene.node_tree.nodes, scene.node_tree.links
for nd in list(cn):
    cn.remove(nd)
rl = cn.new("CompositorNodeRLayers")
glare = cn.new("CompositorNodeGlare"); glare.glare_type = "FOG_GLOW"; glare.threshold = 1.2; glare.mix = -0.75
streak = cn.new("CompositorNodeGlare"); streak.glare_type = "STREAKS"; streak.threshold = 3.0; streak.mix = -0.85
streak.streaks = 6
cbal = cn.new("CompositorNodeColorBalance"); cbal.correction_method = "LIFT_GAMMA_GAIN"
cbal.lift = (0.99, 0.99, 1.03); cbal.gain = (1.06, 1.0, 0.96)
comp = cn.new("CompositorNodeComposite")
cl.new(rl.outputs["Image"], glare.inputs[0]); cl.new(glare.outputs[0], streak.inputs[0])
cl.new(streak.outputs[0], cbal.inputs["Image"]); cl.new(cbal.outputs[0], comp.inputs[0])

# preview camera: ringside, low, both fighters in frame
cd = bpy.data.cameras.new("Preview")
cd.lens = 28
cam = bpy.data.objects.new("PreviewCam", cd)
lights.objects.link(cam)
cam.location = (0, -17.0, TOP + 3.0)
cam.rotation_euler = (Vector((0, 0, TOP + 3.0)) - cam.location).to_track_quat("-Z", "Y").to_euler()
scene.camera = cam
scene["ring_top"] = TOP
scene["fighter_gap"] = GAP
print("gym: built")

if OUT:
    bpy.ops.wm.save_as_mainfile(filepath=OUT)
    print("Saved", OUT)
