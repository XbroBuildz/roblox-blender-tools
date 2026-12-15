"""
Ocean + background upgrade for the island scene.

  * real rolling waves (Ocean modifier) near the island, refractive water you can see the
    shallows through, depth tint and animated shoreline foam
  * distant islands reshaped, with sandy edges and forests on them
  * a lighthouse with a glowing lamp, two sailboats bobbing, seagulls circling

  blender -b swing_scene_detailed.blend -P ocean_upgrade.py -- <output.blend>
"""

import math
import random
import sys

import bpy
from mathutils import Vector

random.seed(21)
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else ""

scene = bpy.context.scene
pivot = bpy.data.objects["SwingPivot"]
seat_y = pivot.location.y
ground_z = bpy.data.meshes["Lawn"].vertices[0].co.z
SEA = ground_z - 0.9
sun = bpy.data.objects["Sun"]
sun_dir = (sun.matrix_world.to_3x3() @ Vector((0, 0, 1)))
sun_dir = Vector((sun_dir.x, sun_dir.y, 0)).normalized()
side_dir = Vector((-sun_dir.y, sun_dir.x, 0))

bg = bpy.data.collections.new("Background")
scene.collection.children.link(bg)


def drv(owner, path, expr, index=-1):
    fc = owner.driver_add(path, index) if index >= 0 else owner.driver_add(path)
    fc.driver.expression = expr


def mat(name, color, rough=0.5, emit=None, strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = strength
    return m


def box(name, loc, scale, material, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = scale
    if bevel:
        m = o.modifiers.new("Bevel", "BEVEL")
        m.width = bevel
        m.segments = 2
    o.data.materials.append(material)
    for c in list(o.users_collection):
        c.objects.unlink(o)
    bg.objects.link(o)
    return o


# ------------------------------------------------------------ water material: refractive, glossy
water = bpy.data.materials["Ocean"]
nt = water.node_tree
b = nt.nodes["Principled BSDF"]
b.inputs["Base Color"].default_value = (0.02, 0.12, 0.13, 1)
b.inputs["Roughness"].default_value = 0.025
b.inputs["Transmission Weight"].default_value = 0.88
b.inputs["IOR"].default_value = 1.333
for node in nt.nodes:                       # big waves come from geometry now; keep fine ripples only
    if node.type == "BUMP":
        node.inputs["Strength"].default_value *= 0.35
water.use_raytrace_refraction = True
water.surface_render_method = "DITHERED"
try:
    water.thickness_mode = "SLAB"
except AttributeError:
    pass
scene.eevee.use_raytracing = True
try:
    scene.eevee.ray_tracing_options.resolution_scale = "2"
    scene.eevee.ray_tracing_options.screen_trace_quality = 0.5
except AttributeError:
    pass

# ------------------------------------------------------------ rolling waves near the island
far_plane = bpy.data.objects["Ocean"]
far_plane.location.z = SEA - 0.12            # flat far sea sits just under the wave mesh
bpy.ops.mesh.primitive_plane_add(size=2, location=(0, 0, SEA))
waves = bpy.context.object
waves.name = "OceanWaves"
for c in list(waves.users_collection):
    c.objects.unlink(waves)
bg.objects.link(waves)
oc = waves.modifiers.new("Ocean", "OCEAN")
oc.geometry_mode = "GENERATE"
oc.resolution = 10
oc.spatial_size = 160
oc.repeat_x = oc.repeat_y = 3
oc.wave_scale = 0.55
oc.wind_velocity = 7
oc.choppiness = 1.1
oc.wave_alignment = 0.35
oc.wave_direction = math.atan2(-sun_dir.y, -sun_dir.x)     # swells roll in from the sunset side
oc.depth = 60
oc.random_seed = 3
drv(oc, "time", "frame / 24")
waves.data.materials.append(water)
bpy.context.view_layer.update()
pts = [waves.matrix_world @ Vector(c) for c in waves.evaluated_get(bpy.context.evaluated_depsgraph_get()).bound_box]
cx = (min(p.x for p in pts) + max(p.x for p in pts)) / 2
cy = (min(p.y for p in pts) + max(p.y for p in pts)) / 2
waves.location.x -= cx
waves.location.y -= cy - seat_y
for p in waves.data.polygons:
    p.use_smooth = True

# ------------------------------------------------------------ island ground: depth tint + lapping foam
soil = bpy.data.materials["IslandGround"]
n, L = soil.node_tree.nodes, soil.node_tree.links.new
sb = n["Principled BSDF"]
base_link = sb.inputs["Base Color"].links[0]
base_col = base_link.from_socket
geo = n.new("ShaderNodeNewGeometry")
sep = n.new("ShaderNodeSeparateXYZ"); L(geo.outputs["Position"], sep.inputs[0])
depth = n.new("ShaderNodeMapRange")
depth.inputs["From Min"].default_value = SEA - 0.2
depth.inputs["From Max"].default_value = SEA - 2.6
L(sep.outputs["Z"], depth.inputs["Value"])
deep = n.new("ShaderNodeMix"); deep.data_type = "RGBA"
deep.inputs[7].default_value = (0.03, 0.14, 0.15, 1)
L(depth.outputs["Result"], deep.inputs[0]); L(base_col, deep.inputs[6])
# foam band around the waterline, broken up by moving noise
off = n.new("ShaderNodeMath"); off.operation = "SUBTRACT"; off.inputs[1].default_value = SEA + 0.08
L(sep.outputs["Z"], off.inputs[0])
ab = n.new("ShaderNodeMath"); ab.operation = "ABSOLUTE"; L(off.outputs[0], ab.inputs[0])
band = n.new("ShaderNodeMapRange")
band.inputs["From Min"].default_value = 0.0; band.inputs["From Max"].default_value = 0.35
band.inputs["To Min"].default_value = 1.0; band.inputs["To Max"].default_value = 0.0
L(ab.outputs[0], band.inputs["Value"])
tval = n.new("ShaderNodeValue"); drv(tval.outputs[0], "default_value", "frame/30")
fn = n.new("ShaderNodeTexNoise"); fn.noise_dimensions = "4D"
fn.inputs["Scale"].default_value = 2.5; fn.inputs["Detail"].default_value = 6
L(geo.outputs["Position"], fn.inputs["Vector"]); L(tval.outputs[0], fn.inputs["W"])
foam_mask = n.new("ShaderNodeMath"); foam_mask.operation = "MULTIPLY"
L(band.outputs["Result"], foam_mask.inputs[0]); L(fn.outputs["Fac"], foam_mask.inputs[1])
foam = n.new("ShaderNodeMapRange")
foam.inputs["From Min"].default_value = 0.42; foam.inputs["From Max"].default_value = 0.55
L(foam_mask.outputs[0], foam.inputs["Value"])
mixf = n.new("ShaderNodeMix"); mixf.data_type = "RGBA"
mixf.inputs[7].default_value = (0.92, 0.93, 0.9, 1)
L(foam.outputs["Result"], mixf.inputs[0]); L(deep.outputs[2], mixf.inputs[6])
L(mixf.outputs[2], sb.inputs["Base Color"])

# ------------------------------------------------------------ distant islands: shape, beaches, forests
hills = [o for o in bpy.data.objects if o.type == "MESH" and o.data.materials and o.data.materials[0].name == "Hills"]
conifer_src = bpy.data.collections.new("ConiferSources")
bg.children.link(conifer_src)
# far away a cheap solid silhouette reads the same as a full conifer (and renders ~15x faster)
far_tree_m = mat("FarConifer", (0.03, 0.07, 0.035), 0.9)
for i in range(4):
    bpy.ops.mesh.primitive_cone_add(vertices=7, radius1=0.05, depth=0.5, location=(0, 0, 0.25))
    parts = [bpy.context.object]
    tiers = random.randint(3, 4)
    for k in range(tiers):
        f = k / tiers
        bpy.ops.mesh.primitive_cone_add(vertices=7, radius1=0.34 * (1 - f * 0.7) * random.uniform(0.85, 1.1),
                                        depth=0.45, location=(0, 0, 0.35 + f * 0.62))
        parts.append(bpy.context.object)
    for o in parts:
        o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    o = bpy.context.object
    o.name = f"FarConifer{i}"
    o.data.materials.clear()
    o.data.materials.append(far_tree_m)
    for c in list(o.users_collection):
        c.objects.unlink(o)
    conifer_src.objects.link(o)
    o.hide_render = o.hide_viewport = True
    bpy.ops.object.select_all(action="DESELECT")


def forest_nodes(name, density):
    g = bpy.data.node_groups.new(name, "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, LL = g.nodes, g.links.new
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    pos = N.new("GeometryNodeInputPosition")
    sepz = N.new("ShaderNodeSeparateXYZ"); LL(pos.outputs[0], sepz.inputs[0])
    high = N.new("FunctionNodeCompare"); high.data_type = "FLOAT"; high.operation = "GREATER_THAN"
    high.inputs[1].default_value = ground_z + 1.5
    LL(sepz.outputs["Z"], high.inputs[0])
    dist = N.new("GeometryNodeDistributePointsOnFaces"); dist.inputs["Density"].default_value = density
    LL(gi.outputs[0], dist.inputs["Mesh"]); LL(high.outputs[0], dist.inputs["Selection"])
    ins = N.new("GeometryNodeInstanceOnPoints")
    ci = N.new("GeometryNodeCollectionInfo"); ci.inputs["Collection"].default_value = conifer_src
    ci.inputs["Separate Children"].default_value = True; ci.inputs["Reset Children"].default_value = True
    ins.inputs["Pick Instance"].default_value = True
    pick = N.new("FunctionNodeRandomValue"); pick.data_type = "INT"
    pick.inputs[4].default_value = 0; pick.inputs[5].default_value = 3
    rot = N.new("FunctionNodeRandomValue"); rot.data_type = "FLOAT_VECTOR"
    rot.inputs["Max"].default_value = (0, 0, math.tau)
    scl = N.new("FunctionNodeRandomValue"); scl.data_type = "FLOAT"
    scl.inputs[2].default_value = 7; scl.inputs[3].default_value = 15
    LL(dist.outputs["Points"], ins.inputs["Points"]); LL(ci.outputs["Instances"], ins.inputs["Instance"])
    LL(pick.outputs[2], ins.inputs["Instance Index"]); LL(rot.outputs["Value"], ins.inputs["Rotation"])
    LL(scl.outputs[1], ins.inputs["Scale"])
    real = N.new("GeometryNodeRealizeInstances")
    join = N.new("GeometryNodeJoinGeometry")
    LL(gi.outputs[0], join.inputs[0]); LL(ins.outputs[0], join.inputs[0])
    LL(join.outputs[0], go.inputs[0])
    return g


forest = forest_nodes("DistantForest", 0.008)
for h in hills:
    h.scale = (h.scale.x * 0.62, h.scale.y * 0.62, h.scale.z * 0.75)
    h.location.z = SEA - h.dimensions.z * 0.3
    h.data.materials[0] = soil
    sub = h.modifiers.new("Smooth", "SUBSURF"); sub.levels = sub.render_levels = 1
    dm = h.modifiers.new("Terrain", "DISPLACE")
    tx = bpy.data.textures.new("IslandTerrain", "CLOUDS"); tx.noise_scale = 0.35; tx.noise_depth = 3
    dm.texture = tx
    dm.strength = 0.18
    dm.texture_coords = "LOCAL"
    h.modifiers.new("Forest", "NODES").node_group = forest

# ------------------------------------------------------------ lighthouse on the island nearest the sunset
lh_hill = max(hills, key=lambda o: (o.location - Vector((0, seat_y, o.location.z))).normalized().dot(sun_dir)
              - abs((o.location - Vector((0, seat_y, 0))).length - 150) / 400)
to_island = (lh_hill.location - Vector((0, seat_y, lh_hill.location.z)))
lh_pos = lh_hill.location - to_island.normalized() * (lh_hill.dimensions.x * 0.33) + side_dir * 12
lh_pos.z = ground_z + 1.0
white = mat("LighthouseWhite", (0.85, 0.83, 0.78), 0.5)
red = mat("LighthouseRed", (0.6, 0.06, 0.04), 0.5)
lamp = mat("LighthouseLamp", (1, 0.9, 0.6), 0.2, emit=(1.0, 0.85, 0.5), strength=0.0)
drv(lamp.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"], "default_value",
    "40 * max(0, sin(frame / 9)) ** 6 + 6")
for k in range(5):
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=1.6 - k * 0.18, depth=2.8,
                                        location=lh_pos + Vector((0, 0, 1.4 + k * 2.8)))
    seg = bpy.context.object
    seg.name = "Lighthouse"
    seg.data.materials.append(red if k % 2 else white)
    for c in list(seg.users_collection):
        c.objects.unlink(seg)
    bg.objects.link(seg)
bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=1.0, depth=1.6, location=lh_pos + Vector((0, 0, 15.0)))
lamp_o = bpy.context.object
lamp_o.name = "LighthouseLamp"
lamp_o.data.materials.append(lamp)
for c in list(lamp_o.users_collection):
    c.objects.unlink(lamp_o)
bg.objects.link(lamp_o)
bpy.ops.mesh.primitive_cone_add(vertices=16, radius1=1.3, depth=1.4, location=lh_pos + Vector((0, 0, 16.5)))
cap = bpy.context.object
cap.data.materials.append(red)
for c in list(cap.users_collection):
    c.objects.unlink(cap)
bg.objects.link(cap)
ll = bpy.data.lights.new("LighthouseGlow", "POINT")
ll.energy = 4000
ll.color = (1, 0.8, 0.5)
llo = bpy.data.objects.new("LighthouseGlow", ll)
llo.location = lh_pos + Vector((0, 0, 15.0))
bg.objects.link(llo)

# rocky outcrop under the lighthouse
for k in range(7):
    ang = k * math.tau / 7 + random.uniform(-0.3, 0.3)
    r = random.uniform(0.5, 2.6)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1,
                                          location=lh_pos + Vector((math.cos(ang) * r, math.sin(ang) * r, -1.6)))
    rk = bpy.context.object
    rk.name = "LighthouseRock"
    s_ = random.uniform(1.6, 3.0)
    rk.scale = (s_ * random.uniform(0.9, 1.3), s_ * random.uniform(0.9, 1.3), s_ * random.uniform(0.7, 1.0))
    rk.rotation_euler = (random.uniform(0, 3), random.uniform(0, 3), random.uniform(0, 3))
    dm_ = rk.modifiers.new("Rough", "DISPLACE")
    tx_ = bpy.data.textures.new("RockNoise", "VORONOI"); tx_.noise_scale = 0.8
    dm_.texture = tx_; dm_.strength = 0.35
    rk.data.materials.append(bpy.data.materials["Rock"])
    for c in list(rk.users_collection):
        c.objects.unlink(rk)
    bg.objects.link(rk)

# ------------------------------------------------------------ sailboats
hull_m = mat("Hull", (0.2, 0.12, 0.07), 0.6)
sail_m = mat("Sail", (0.95, 0.92, 0.85), 0.7)
sail_m.node_tree.nodes["Principled BSDF"].inputs["Transmission Weight"].default_value = 0.3
for i, (dist, lat) in enumerate(((70, -24), (105, 30))):
    base = Vector((0, seat_y, SEA)) + sun_dir * dist + side_dir * lat
    boat = bpy.data.objects.new(f"Sailboat{i}", None)
    boat.location = base + Vector((0, 0, 0.2))
    bg.objects.link(boat)
    hull = box(f"Hull{i}", (0, 0, 0), (2.6, 0.8, 0.45), hull_m, bevel=0.3)
    hull.parent = boat
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.07, depth=7, location=(0.3, 0, 3.8))
    mast = bpy.context.object
    mast.data.materials.append(hull_m)
    for c in list(mast.users_collection):
        c.objects.unlink(mast)
    bg.objects.link(mast)
    mast.parent = boat
    me = bpy.data.meshes.new("Sail")
    me.from_pydata([(0.4, 0, 0.8), (3.0, 0, 0.8), (0.4, 0, 7.2)], [], [(0, 1, 2)])
    me.materials.append(sail_m)
    sail = bpy.data.objects.new(f"Sail{i}", me)
    bg.objects.link(sail)
    sail.parent = boat
    boat.rotation_mode = "XYZ"
    boat.rotation_euler.z = math.atan2(side_dir.y, side_dir.x) + (0.4 if i else -0.3)
    drv(boat, "rotation_euler", f"sin(frame/22 + {i * 2}) * 0.06", 0)
    drv(boat, "rotation_euler", f"sin(frame/31 + {i}) * 0.04", 1)
    drv(boat, "location", f"{boat.location.z:.3f} + sin(frame/18 + {i * 3}) * 0.18", 2)
    drv(boat, "location", f"{boat.location.x:.3f} + frame * {0.012 if i else -0.01}", 0)

# ------------------------------------------------------------ seagulls
gull_m = mat("Gull", (0.85, 0.85, 0.83), 0.6)
tip_m = mat("GullTip", (0.08, 0.08, 0.09), 0.6)
for i in range(6):
    root = bpy.data.objects.new(f"Gull{i}", None)
    bg.objects.link(root)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6, radius=0.25)
    body = bpy.context.object
    body.scale = (0.45, 1.4, 0.45)
    body.data.materials.append(gull_m)
    for c in list(body.users_collection):
        c.objects.unlink(body)
    bg.objects.link(body)
    body.parent = root
    for s in (1, -1):
        me = bpy.data.meshes.new("GullWing")
        me.from_pydata([(0, 0.25, 0), (s * 0.9, 0.1, 0.05), (s * 1.6, -0.25, 0.0), (s * 0.8, -0.3, 0), (0, -0.15, 0)],
                       [], [(0, 1, 3, 4), (1, 2, 3)])
        me.materials.append(gull_m)
        me.materials.append(tip_m)
        me.polygons[1].material_index = 1
        w = bpy.data.objects.new("GullWing", me)
        bg.objects.link(w)
        w.parent = root
        w.rotation_mode = "XYZ"
        drv(w, "rotation_euler", f"{-s} * (0.15 + 0.45 * sin(frame * 0.32 + {i * 1.1:.2f}) * (sin(frame/40 + {i}) > -0.3))", 1)
    cu = bpy.data.curves.new(f"GullPath{i}", "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("NURBS")
    sp.points.add(7)
    centre = Vector((0, seat_y, 0)) + sun_dir * random.uniform(20, 70) + side_dir * random.uniform(-30, 30)
    rad = random.uniform(14, 30)
    for j, pt in enumerate(sp.points):
        a = j * math.tau / 8
        pt.co = (centre.x + math.cos(a) * rad, centre.y + math.sin(a) * rad * 0.6,
                 ground_z + random.uniform(12, 22), 1)
    sp.use_cyclic_u = True
    sp.order_u = 4
    path = bpy.data.objects.new(f"GullPath{i}", cu)
    path.hide_render = True
    bg.objects.link(path)
    con = root.constraints.new("FOLLOW_PATH")
    con.target = path
    con.use_curve_follow = True
    con.use_fixed_location = True
    con.forward_axis = "FORWARD_Y"
    con.up_axis = "UP_Z"
    drv(con, "offset_factor", f"(frame / {random.randint(500, 800)} + {random.random():.2f}) % 1")
    root.scale = (1.4, 1.4, 1.4)

scene.frame_set(16)
if OUT:
    bpy.ops.wm.save_as_mainfile(filepath=OUT)
    print("Saved", OUT)
