"""
Build a calm park scene with a swing set and animate the rigged avatar swinging.

  blender -b <avatar>_rig.blend -P build_swing_scene.py -- <output.blend>

The rig file itself is not changed; the scene is saved as a new .blend.
Loop: 4 swings x 60 frames at 24 fps (10 s), seamless.
"""

import math
import random
import sys

import bpy
from mathutils import Vector

CYCLE = 60          # frames per full swing (back and forth)
SWINGS = 8          # 20 s at 24 fps
AMPLITUDE = 28      # degrees each way
random.seed(7)

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else ""

scene = bpy.context.scene
_order = list(scene.get("rig_order", []))
RIGS = [bpy.data.objects[n] for n in _order] if _order else [o for o in bpy.data.objects if o.type == "ARMATURE"]
COUPLE = len(RIGS) == 2          # two riders share one wide bench, holding hands
avatar_meshes = [o for o in bpy.data.objects if o.type == "MESH" and o.parent in RIGS]


# ---------------------------------------------------------------- helpers
def mat(name, color, rough=0.6, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    return m


def collection(name):
    c = bpy.data.collections.new(name)
    scene.collection.children.link(c)
    return c


def link(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)
    return obj


def cylinder_between(a, b, radius, material, col, name, verts=12):
    a, b = Vector(a), Vector(b)
    d = b - a
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=d.length,
                                        location=(a + b) / 2)
    o = bpy.context.object
    o.name = name
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d.normalized())
    o.data.materials.append(material)
    bpy.ops.object.shade_smooth()
    return link(o, col)


def world_bounds(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    return (Vector([min(p[i] for p in pts) for i in range(3)]),
            Vector([max(p[i] for p in pts) for i in range(3)]))


# ---------------------------------------------------------------- pose
def zero_pose(a):
    for b in a.pose.bones:
        b.rotation_mode = "XYZ"
        b.rotation_euler = (0, 0, 0)


def wpt(a, bone, attr="tail"):
    return a.matrix_world @ getattr(a.pose.bones[bone], attr)


for a in RIGS:
    zero_pose(a)
bpy.context.view_layer.update()

# couple: side by side, hips level and in line, before posing
SEAT_GAP = 2.1                   # hip centre distance from the bench middle
if COUPLE:
    ref = wpt(RIGS[0], "LowerTorso", "head")
    for a, x in zip(RIGS, (-SEAT_GAP, SEAT_GAP)):
        hip = wpt(a, "LowerTorso", "head")
        a.location += Vector((x - hip.x, ref.y - hip.y, ref.z - hip.z))
    bpy.context.view_layer.update()

# stand everyone on the same ground level (z = -3) whatever height they were exported at
_drop = -3.0 - min(wpt(a, "Root", "head").z for a in RIGS)
for a in RIGS:
    a.location.z += _drop
bpy.context.view_layer.update()

# find which X-rotation sign swings each bone toward the front (+Y)
FWD = {}
for a in RIGS:
    f = {}
    for name in ["LeftUpperLeg", "RightUpperLeg", "LeftLowerLeg", "RightLowerLeg",
                 "LeftUpperArm", "RightUpperArm", "LeftLowerArm", "RightLowerArm", "UpperTorso", "Head"]:
        a.pose.bones[name].rotation_euler.x = math.radians(10)
        bpy.context.view_layer.update()
        y_plus = wpt(a, name).y
        a.pose.bones[name].rotation_euler.x = math.radians(-10)
        bpy.context.view_layer.update()
        f[name] = 1 if y_plus > wpt(a, name).y else -1
        a.pose.bones[name].rotation_euler.x = 0
    FWD[a.name] = f
bpy.context.view_layer.update()

# couple: the arm on the partner's side holds hands; the other arm is free (ice cream later)
INNER = {RIGS[0].name: "Right", RIGS[1].name: "Left"} if COUPLE else {}
HOLD_HANDS = {}                  # rig name -> (upper fwd deg, side axis, side deg, lower fwd deg)


def swing(a, name, degrees):
    """Rotate a bone forward (+deg) or backward (-deg) in the character's side view."""
    a.pose.bones[name].rotation_euler.x = math.radians(degrees) * FWD[a.name][name]


def set_inner_arm(a, side, up, axis, ang, lo):
    e = [math.radians(up) * FWD[a.name][side + "UpperArm"], 0.0, 0.0]
    e[axis] = math.radians(ang)
    a.pose.bones[side + "UpperArm"].rotation_euler = e
    a.pose.bones[side + "LowerArm"].rotation_euler = (math.radians(lo) * FWD[a.name][side + "LowerArm"], 0, 0)


def sit_pose(knee=90, lean=0, arms=0):
    for a in RIGS:
        for s in ("Left", "Right"):
            swing(a, s + "UpperLeg", 90)            # thighs level on the seat
            swing(a, s + "LowerLeg", -knee)         # shins hang down from the knee
            if s == INNER.get(a.name):
                set_inner_arm(a, s, *HOLD_HANDS.get(a.name, (0, 1, 0, 0)))
            else:
                swing(a, s + "UpperArm", -20 + arms)    # elbows back...
                swing(a, s + "LowerArm", 80 - arms)     # ...hands forward on the chains
        swing(a, "UpperTorso", lean)
        swing(a, "Head", -lean * 0.5)


sit_pose()
bpy.context.view_layer.update()

if COUPLE:
    # hands meet between them, resting just above their thighs
    hips = [wpt(a, "LowerTorso", "head") for a in RIGS]
    meet = (hips[0] + hips[1]) / 2 + Vector((0, 0.75, 0.55))
    for a, dx in zip(RIGS, (-0.14, 0.14)):
        side = INNER[a.name]
        goal = meet + Vector((dx, 0, 0))
        best = None
        for up in range(-30, 91, 6):
            for axis in (1, 2):
                for ang in range(-66, 67, 6):
                    for lo in range(0, 121, 8):
                        set_inner_arm(a, side, up, axis, ang, lo)
                        bpy.context.view_layer.update()
                        d = (wpt(a, side + "Hand") - goal).length
                        if best is None or d < best[0]:
                            best = (d, up, axis, ang, lo)
        HOLD_HANDS[a.name] = best[1:]
        print(f"holding hands: {a.name} {side} arm {best[1:]}, miss {best[0]:.2f}")
    sit_pose()
    bpy.context.view_layer.update()
    hip_z = wpt(RIGS[0], "LeftUpperLeg", "head").z
    grip_y = hips[0].y + 0.55
    rope = SEAT_GAP + 2.0
    hand_l, hand_r = Vector((-rope, grip_y, 0)), Vector((rope, grip_y, 0))
    ground_z = min(wpt(a, "Root", "head").z for a in RIGS)
else:
    arm = RIGS[0]
    hip_z = wpt(arm, "LeftUpperLeg", "head").z
    hand_l = wpt(arm, "LeftHand")
    hand_r = wpt(arm, "RightHand")
    grip_y = (hand_l.y + hand_r.y) / 2
    ground_z = wpt(arm, "Root", "head").z
print(f"hip z {hip_z:.2f}, hands y {grip_y:.2f}, ground z {ground_z:.2f}")

# ---------------------------------------------------------------- swing set
swing_col = collection("SwingSet")
metal = mat("SwingFrame", (0.12, 0.32, 0.55), rough=0.35, metal=0.6)
chain_m = mat("Chain", (0.55, 0.55, 0.58), rough=0.3, metal=1.0)
seat_m = mat("Seat", (0.75, 0.18, 0.12), rough=0.5)

thigh_half = 0.5
seat_top = hip_z - thigh_half
bar_z = seat_top + 6.5
seat_y = grip_y
half_w = max(abs(hand_l.x), abs(hand_r.x)) + 0.05

# A-frame legs and top bar
for x in (-half_w - 1.6, half_w + 1.6):
    for dy in (-2.4, 2.4):
        cylinder_between((x, seat_y + dy, ground_z), (x, seat_y, bar_z + 0.15), 0.12, metal, swing_col, "Post")
cylinder_between((-half_w - 1.9, seat_y, bar_z + 0.15), (half_w + 1.9, seat_y, bar_z + 0.15), 0.14, metal,
                 swing_col, "TopBar")

# swinging part: pivot empty on the bar, chains + seat + avatar under it
pivot = bpy.data.objects.new("SwingPivot", None)
pivot.location = (0, seat_y, bar_z)
pivot.empty_display_type = "ARROWS"
link(pivot, swing_col) if pivot.users_collection else swing_col.objects.link(pivot)


def child_of_pivot(o):
    o.parent = pivot
    o.matrix_parent_inverse = pivot.matrix_world.inverted()


for x, hand in ((hand_l.x, hand_l), (hand_r.x, hand_r)):
    child_of_pivot(cylinder_between((x, seat_y, bar_z), (x, seat_y, seat_top - 0.1), 0.045, chain_m,
                                    swing_col, "Chain", verts=8))
bpy.ops.mesh.primitive_cube_add(location=(0, seat_y, seat_top - 0.1))
seat = bpy.context.object
seat.name = "Seat"
seat.scale = (half_w + 0.15, 0.7, 0.1)
seat.data.materials.append(seat_m)
bpy.ops.object.transform_apply(scale=True)
bev = seat.modifiers.new("Bevel", "BEVEL")
bev.width = 0.06
bev.segments = 3
link(seat, swing_col)
child_of_pivot(seat)

# the avatar(s) ride the seat
for a in RIGS:
    a.parent = pivot
    a.matrix_parent_inverse = pivot.matrix_world.inverted()

# ---------------------------------------------------------------- environment
env = collection("Park")
grass = mat("Grass", (0.16, 0.38, 0.1), rough=0.9)
dirt = mat("Dirt", (0.36, 0.27, 0.18), rough=1.0)
bark = mat("Bark", (0.25, 0.16, 0.09), rough=0.9)
leaf = [mat("Leaves", (0.13, 0.36, 0.11), rough=0.8), mat("LeavesLight", (0.27, 0.48, 0.14), rough=0.8)]
hill_m = mat("Hills", (0.22, 0.42, 0.18), rough=1.0)

bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, ground_z))
link(bpy.context.object, env).data.materials.append(grass)
# worn patch under the swing
bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=3.4, depth=0.02, location=(0, seat_y, ground_z + 0.01))
patch = link(bpy.context.object, env)
patch.name = "DirtPatch"
patch.scale.y = 1.8
patch.data.materials.append(dirt)

def tree(x, y, s):
    trunk_h = 3.0 * s
    cylinder_between((x, y, ground_z), (x, y, ground_z + trunk_h), 0.35 * s, bark, env, "Trunk", verts=8)
    for i in range(3):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=(2.3 - i * 0.45) * s,
                                              location=(x + random.uniform(-0.4, 0.4) * s,
                                                        y + random.uniform(-0.4, 0.4) * s,
                                                        ground_z + trunk_h + (0.8 + i * 1.3) * s))
        c = link(bpy.context.object, env)
        c.data.materials.append(random.choice(leaf))

for _ in range(26):
    ang = random.uniform(0, math.tau)
    r = random.uniform(16, 60)
    x, y = math.cos(ang) * r, seat_y + math.sin(ang) * r
    if abs(x) < 20 and 0 < y < 40:   # keep the view from the camera clear
        continue
    tree(x, y, random.uniform(0.8, 1.5))

# rolling hills on the horizon, all the way around
for i in range(14):
    ang = math.radians(i * 360 / 14 + random.uniform(-8, 8))
    r = random.uniform(40, 70)
    dist = random.uniform(130, 170)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=r,
                                         location=(math.cos(ang) * dist, seat_y + math.sin(ang) * dist,
                                                   ground_z - r * 0.32 * 0.75))
    h = link(bpy.context.object, env)
    h.scale.z = 0.32
    h.data.materials.append(hill_m)
    bpy.ops.object.shade_smooth()

# ---- grass and flowers (instanced with geometry nodes)
library = collection("ScatterSources")
grass_m = bpy.data.materials.new("GrassBlade")
grass_m.use_nodes = True
gnt = grass_m.node_tree
gb = gnt.nodes["Principled BSDF"]
rnd = gnt.nodes.new("ShaderNodeObjectInfo")
ramp = gnt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].color = (0.10, 0.30, 0.06, 1)
ramp.color_ramp.elements[1].color = (0.42, 0.55, 0.15, 1)
gnt.links.new(rnd.outputs["Random"], ramp.inputs["Fac"])
gnt.links.new(ramp.outputs["Color"], gb.inputs["Base Color"])
gb.inputs["Roughness"].default_value = 0.7


def make_mesh_obj(name, verts, faces, material, col):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.materials.append(material)
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    o.hide_render = o.hide_viewport = True
    return o


blade = make_mesh_obj("GrassBlade",
                      [(-0.04, 0, 0), (0.04, 0, 0), (0.025, 0.02, 0.3), (-0.025, 0.02, 0.3), (0, 0.06, 0.6)],
                      [(0, 1, 2, 3), (3, 2, 4)], grass_m, library)
flower_cols = [(1, 1, 0.95), (1, 0.85, 0.2), (1, 0.55, 0.7), (0.75, 0.6, 1)]
flowers = []
for i, c in enumerate(flower_cols):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.09, location=(0, 0, 0.32))
    f = bpy.context.object
    f.name = f"Flower{i}"
    f.scale.z = 0.5
    bpy.ops.object.transform_apply(scale=True, location=False)
    f.data.materials.append(mat(f"Petal{i}", c, rough=0.5))
    link(f, library)
    f.hide_render = f.hide_viewport = True
    flowers.append(f)
flower_col = bpy.data.collections.new("Flowers")
library.children.link(flower_col)
for f in flowers:
    library.objects.unlink(f)
    flower_col.objects.link(f)
    f.location = (0, 0, 0)


def scatter(name, instance_node_setup, density, ground_obj, scale_range):
    tree_ = bpy.data.node_groups.new(name, "GeometryNodeTree")
    tree_.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    tree_.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n = tree_.nodes
    gin, gout = n.new("NodeGroupInput"), n.new("NodeGroupOutput")
    dist = n.new("GeometryNodeDistributePointsOnFaces")
    dist.inputs["Density"].default_value = density
    inst = n.new("GeometryNodeInstanceOnPoints")
    rot = n.new("FunctionNodeRandomValue")
    rot.data_type = "FLOAT_VECTOR"
    rot.inputs["Min"].default_value = (-0.15, -0.15, 0)
    rot.inputs["Max"].default_value = (0.15, 0.15, math.tau)
    scl = n.new("FunctionNodeRandomValue")
    scl.data_type = "FLOAT"
    scl.inputs[2].default_value = scale_range[0]
    scl.inputs[3].default_value = scale_range[1]
    L = tree_.links.new
    L(gin.outputs[0], dist.inputs["Mesh"])
    L(dist.outputs["Points"], inst.inputs["Points"])
    L(rot.outputs["Value"], inst.inputs["Rotation"])
    L(scl.outputs[1], inst.inputs["Scale"])
    instance_node_setup(n, L, inst)
    L(inst.outputs["Instances"], gout.inputs[0])
    mod = ground_obj.modifiers.new(name, "NODES")
    mod.node_group = tree_


def grass_instance(n, L, inst):
    info = n.new("GeometryNodeObjectInfo")
    info.inputs["Object"].default_value = blade
    L(info.outputs["Geometry"], inst.inputs["Instance"])


def flower_instance(n, L, inst):
    info = n.new("GeometryNodeCollectionInfo")
    info.inputs["Collection"].default_value = flower_col
    info.inputs["Separate Children"].default_value = True
    info.inputs["Reset Children"].default_value = True
    inst.inputs["Pick Instance"].default_value = True
    pick = n.new("FunctionNodeRandomValue")
    pick.data_type = "INT"
    pick.inputs[4].default_value = 0
    pick.inputs[5].default_value = len(flowers) - 1
    L(info.outputs["Instances"], inst.inputs["Instance"])
    L(pick.outputs[2], inst.inputs["Instance Index"])


# ground patch to grow on: a 70x70 grid with a hole under the swing
import bmesh
bm = bmesh.new()
bmesh.ops.create_grid(bm, x_segments=70, y_segments=70, size=35)
gone = [f for f in bm.faces
        if (f.calc_center_median().x / 3.4) ** 2 + (f.calc_center_median().y / 6.1) ** 2 < 1.0]
bmesh.ops.delete(bm, geom=gone, context="FACES")
for v in bm.verts:
    v.co.y += seat_y
    v.co.z = ground_z
lawn_me = bpy.data.meshes.new("Lawn")
bm.to_mesh(lawn_me)
bm.free()
for label, dens, setup, rng in (("Grass", 14.0, grass_instance, (0.6, 1.5)),
                                ("FlowerScatter", 0.5, flower_instance, (0.7, 1.3))):
    o = bpy.data.objects.new(label, lawn_me)
    env.objects.link(o)
    scatter(label, setup, dens, o, rng)

# sky + low golden-hour sun behind the swing (sun dir matches the Nishita sky)
SUN_ELEV, SUN_ROT = 9, 160
world = bpy.data.worlds.new("CalmSky")
scene.world = world
world.use_nodes = True
nt = world.node_tree
sky = nt.nodes.new("ShaderNodeTexSky")
sky.sky_type = "NISHITA"
sky.sun_elevation = math.radians(SUN_ELEV)
sky.sun_rotation = math.radians(SUN_ROT)
sky.sun_size = math.radians(1.2)
sky.air_density = 1.4
sky.dust_density = 2.5
sky.ozone_density = 1.5
bg = nt.nodes["Background"]
bg.inputs["Strength"].default_value = 0.28
nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
world.mist_settings.start = 12
world.mist_settings.depth = 140
world.mist_settings.falloff = "QUADRATIC"

sun_data = bpy.data.lights.new("Sun", "SUN")
sun_data.energy = 4.5
sun_data.color = (1.0, 0.78, 0.55)
sun_data.angle = math.radians(2.5)
sun = bpy.data.objects.new("Sun", sun_data)
sun.rotation_euler = (math.radians(90 - SUN_ELEV), 0, math.radians(SUN_ROT + 180))
env.objects.link(sun)
# soft cool fill from the sky side so shadows aren't black
fill_data = bpy.data.lights.new("SkyFill", "SUN")
fill_data.energy = 0.6
fill_data.color = (0.65, 0.75, 1.0)
fill_data.angle = math.radians(30)
fill = bpy.data.objects.new("SkyFill", fill_data)
fill.rotation_euler = (math.radians(40), 0, math.radians(SUN_ROT))
env.objects.link(fill)

# ---- compositor: atmospheric haze, glow, warm grade, vignette
scene.view_layers[0].use_pass_mist = True
scene.use_nodes = True
cn = scene.node_tree.nodes
cl = scene.node_tree.links
for node in list(cn):
    cn.remove(node)
rl = cn.new("CompositorNodeRLayers")
haze = cn.new("CompositorNodeMixRGB")
haze.inputs[2].default_value = (1.0, 0.80, 0.62, 1)
mist_curve = cn.new("CompositorNodeMath")
mist_curve.operation = "MULTIPLY"
mist_curve.inputs[1].default_value = 0.55
glare = cn.new("CompositorNodeGlare")
glare.glare_type = "FOG_GLOW"
glare.quality = "HIGH"
glare.threshold = 0.7
glare.mix = -0.75
grade = cn.new("CompositorNodeColorBalance")
grade.correction_method = "LIFT_GAMMA_GAIN"
grade.lift = (1.0, 0.98, 1.03)
grade.gain = (1.06, 1.0, 0.92)
vign_mask = cn.new("CompositorNodeEllipseMask")
vign_mask.width, vign_mask.height = 1.15, 1.05
vign_blur = cn.new("CompositorNodeBlur")
vign_blur.size_x = vign_blur.size_y = 220
vign = cn.new("CompositorNodeMixRGB")
vign.blend_type = "MULTIPLY"
vign.inputs[1].default_value = (1, 1, 1, 1)
vign_shade = cn.new("CompositorNodeMixRGB")
vign_shade.inputs[1].default_value = (0.55, 0.5, 0.5, 1)
vign_shade.inputs[2].default_value = (1, 1, 1, 1)
comp = cn.new("CompositorNodeComposite")
cl.new(rl.outputs["Mist"], mist_curve.inputs[0])
cl.new(mist_curve.outputs[0], haze.inputs[0])
cl.new(rl.outputs["Image"], haze.inputs[1])
cl.new(haze.outputs[0], glare.inputs[0])
cl.new(glare.outputs[0], grade.inputs["Image"])
cl.new(vign_mask.outputs[0], vign_blur.inputs[0])
cl.new(vign_blur.outputs[0], vign_shade.inputs[0])
cl.new(grade.outputs[0], vign.inputs[1])
cl.new(vign_shade.outputs[0], vign.inputs[2])
vign.inputs[0].default_value = 1.0
cl.new(vign.outputs[0], comp.inputs[0])

# ---------------------------------------------------------------- animation
scene.render.fps = 24
scene.frame_start = 1
scene.frame_end = CYCLE * SWINGS


def key_pivot(frame, deg):
    pivot.rotation_euler = (math.radians(deg), 0, 0)
    pivot.keyframe_insert("rotation_euler", index=0, frame=frame)


def key_pose(frame, **kw):
    sit_pose(**kw)
    for a in RIGS:
        pb = a.pose.bones
        for s in ("Left", "Right"):
            for part in ("UpperLeg", "LowerLeg", "UpperArm", "LowerArm"):
                pb[s + part].keyframe_insert("rotation_euler", frame=frame)
        pb["UpperTorso"].keyframe_insert("rotation_euler", frame=frame)
        pb["Head"].keyframe_insert("rotation_euler", frame=frame)


q = CYCLE // 4
# forward peak: legs out straight, lean back. back peak: legs tucked, lean forward.
key_pivot(1, AMPLITUDE);            key_pose(1, knee=15, lean=-14, arms=8)
key_pivot(1 + 2 * q, -AMPLITUDE);   key_pose(1 + 2 * q, knee=125, lean=10, arms=-6)
key_pivot(1 + CYCLE, AMPLITUDE);    key_pose(1 + CYCLE, knee=15, lean=-14, arms=8)

for obj in [pivot] + RIGS:
    for fc in obj.animation_data.action.fcurves:
        fc.modifiers.new("CYCLES")
        for k in fc.keyframe_points:
            k.interpolation = "BEZIER"
            k.handle_left_type = k.handle_right_type = "AUTO_CLAMPED"

# ---------------------------------------------------------------- camera
target = bpy.data.objects.new("CameraTarget", None)
target.location = (0, seat_y, seat_top + 0.8)
env.objects.link(target)
cam_data = bpy.data.cameras.new("Camera")
cam_data.lens = 32
cam_data.dof.use_dof = True
cam_data.dof.focus_object = target
cam_data.dof.aperture_fstop = 4.0
cam = bpy.data.objects.new("Camera", cam_data)
cam.location = (15.5, seat_y + 9.5, seat_top + 2.2)
con = cam.constraints.new("TRACK_TO")
con.target = target
env.objects.link(cam)
scene.camera = cam

# ---------------------------------------------------------------- render settings
scene.render.engine = "BLENDER_EEVEE_NEXT"
scene.eevee.use_shadows = True
scene.eevee.use_raytracing = True
scene.eevee.taa_render_samples = 32
scene.render.resolution_x, scene.render.resolution_y = 1280, 720
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Base Contrast"

scene.frame_set(1)
if OUT:
    bpy.ops.wm.save_as_mainfile(filepath=OUT)
    print("Saved", OUT)
