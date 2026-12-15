"""
Give an imported map set the dark look of the reference videos:

    blender -b "Blender Project/fight/set_ravenrock.blend" -P sets/map_mood.py -- <out.blend> --mood blood
    blender -b "Blender Project/fight/set_thetempest.blend" -P sets/map_mood.py -- <out.blend> --mood night

blood (video A): dusky red sky, red-orange fog, a big blood moon behind the fight, low warm key, red rim.
night (video B): near-black sky, cold moonlight, grey-green fog, green and red rim lights.

The map's own (bright, daytime Roblox) colours are pulled toward the mood: less saturation, darker, tinted.
The fighters' materials are left alone. The camera faces +Y in the fight builds, so the moon and rims sit at +Y.
"""
import math
import os
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
OUT = argv[0]
opt = {argv[i][2:]: argv[i + 1] for i in range(1, len(argv) - 1, 2)}
MOOD = opt.get("mood", "blood")
scene = bpy.context.scene
TOP = float(scene["ring_top"])

MOODS = {
    "blood": dict(sat=0.55, val=0.62, tint=(1.0, 0.55, 0.42), tint_fac=0.55,
                  sky_top=(0.035, 0.006, 0.005), sky_horizon=(0.30, 0.06, 0.025), sky_strength=0.7,
                  fog=(1.0, 0.42, 0.28), fog_density=0.010, aniso=0.4),
    "night": dict(sat=0.45, val=0.55, tint=(0.70, 0.82, 0.78), tint_fac=0.45,
                  sky_top=(0.002, 0.003, 0.004), sky_horizon=(0.018, 0.03, 0.028), sky_strength=1.0,
                  fog=(0.62, 0.78, 0.70), fog_density=0.012, aniso=0.25),
    # white / purple: matches the two avatars (Kindred's white kimono, your purple) - pale lavender haze, violet sky
    "violet": dict(sat=0.35, val=0.62, tint=(0.86, 0.8, 1.0), tint_fac=0.5,
                   sky_top=(0.012, 0.004, 0.03), sky_horizon=(0.16, 0.1, 0.3), sky_strength=0.9,
                   fog=(0.86, 0.8, 1.0), fog_density=0.011, aniso=0.3),
}
M = MOODS[MOOD]

# ---------------------------------------------------------------- old lights out (keep the preview camera)
lights = bpy.data.collections.get("Lights") or bpy.data.collections.new("Lights")
if lights.name not in scene.collection.children:
    scene.collection.children.link(lights)
for o in list(lights.objects):
    if o.type == "LIGHT":
        bpy.data.objects.remove(o, do_unlink=True)

# ---------------------------------------------------------------- drop sky domes / sky boxes, optionally move the fight spot
mapcol = bpy.data.collections["Map"]
import bmesh
from mathutils.bvhtree import BVHTree


def is_sky(m):
    if m is None:
        return False
    if "sky" in m.name.lower():
        return True
    return m.use_nodes and any(n.type == "TEX_IMAGE" and n.image and "sky" in n.image.name.lower()
                               for n in m.node_tree.nodes)


if opt.get("drop_sky", "1") == "1":
    gone = 0
    for o in [o for o in mapcol.all_objects if o.type == "MESH"]:
        sky_idx = {i for i, s in enumerate(o.material_slots) if is_sky(s.material)}
        if not sky_idx:
            continue
        bm = bmesh.new()
        bm.from_mesh(o.data)
        dead = [f for f in bm.faces if f.material_index in sky_idx]
        gone += len(dead)
        bmesh.ops.delete(bm, geom=dead, context="FACES")
        bm.to_mesh(o.data)
        bm.free()
    print("MOOD dropped", gone, "sky faces")

if "spot" in opt:
    sx, sy = map(float, opt["spot"].split(","))
    verts, polys = [], []
    for o in [o for o in mapcol.all_objects if o.type == "MESH"]:
        m, b0 = o.matrix_world, len(verts)
        verts += [m @ v.co for v in o.data.vertices]
        polys += [[b0 + i for i in p.vertices] for p in o.data.polygons]
    bvh = BVHTree.FromPolygons(verts, polys)
    hit = bvh.ray_cast(Vector((sx, sy, 2000)), Vector((0, 0, -1)), 5000)
    gz = hit[0].z if hit[0] is not None else TOP
    for o in [o for o in mapcol.objects if o.parent is None]:
        o.location += Vector((-sx, -sy, TOP - gz))
    bpy.context.view_layer.update()
    print("MOOD moved spot", sx, sy, "ground", round(gz, 2))

# ---------------------------------------------------------------- pull the map's colours toward the mood
mats = {s.material for o in mapcol.all_objects if o.type == "MESH" for s in o.material_slots if s.material}


def grade(c):
    r, g, b = c[:3]
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    out = []
    for ch, t in zip((r, g, b), M["tint"]):
        ch = lum + (ch - lum) * M["sat"]
        ch *= M["val"]
        ch = ch * (1 - M["tint_fac"]) + ch * t * M["tint_fac"]
        out.append(max(0.0, ch))
    return (*out, c[3] if len(c) > 3 else 1.0)


for m in mats:
    if not m.use_nodes:
        m.diffuse_color = grade(m.diffuse_color)
        continue
    nt = m.node_tree
    for p in [n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"]:
        inp = p.inputs["Base Color"]
        if inp.is_linked:
            src = inp.links[0].from_socket
            hs = nt.nodes.new("ShaderNodeHueSaturation")
            hs.inputs["Saturation"].default_value = M["sat"]
            hs.inputs["Value"].default_value = M["val"]
            mix = nt.nodes.new("ShaderNodeMixRGB")
            mix.blend_type = "MULTIPLY"
            mix.inputs["Fac"].default_value = M["tint_fac"]
            mix.inputs["Color2"].default_value = (*M["tint"], 1)
            nt.links.new(src, hs.inputs["Color"])
            nt.links.new(hs.outputs["Color"], mix.inputs["Color1"])
            nt.links.new(mix.outputs["Color"], inp)
        else:
            inp.default_value = grade(inp.default_value)
        p.inputs["Roughness"].default_value = max(0.65, p.inputs["Roughness"].default_value)
print("MOOD graded", len(mats), "map materials")


# ---------------------------------------------------------------- lights
def light(name, kind, loc, energy, color, aim=None, size=1.0):
    ld = bpy.data.lights.new(name, kind)
    ld.energy, ld.color = energy, color
    if kind == "AREA":
        ld.size = size
    elif kind == "SUN":
        ld.angle = math.radians(size)
    else:
        ld.shadow_soft_size = size
    o = bpy.data.objects.new(name, ld)
    lights.objects.link(o)
    o.location = loc
    if aim is not None:
        o.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


def world():
    w = bpy.data.worlds.new("MoodWorld")
    w.use_nodes = True
    n, L = w.node_tree.nodes, w.node_tree.links.new
    n.clear()
    out = n.new("ShaderNodeOutputWorld")
    bg = n.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = M["sky_strength"]
    tc = n.new("ShaderNodeTexCoord")
    sep = n.new("ShaderNodeSeparateXYZ")
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (*M["sky_horizon"], 1)
    ramp.color_ramp.elements[1].color = (*M["sky_top"], 1)
    ramp.color_ramp.elements[1].position = 0.45
    L(tc.outputs["Generated"], sep.inputs[0])
    L(sep.outputs["Z"], ramp.inputs["Fac"])
    L(ramp.outputs["Color"], bg.inputs["Color"])
    L(bg.outputs[0], out.inputs["Surface"])
    vs = n.new("ShaderNodeVolumePrincipled")
    vs.inputs["Color"].default_value = (*M["fog"], 1)
    vs.inputs["Density"].default_value = M["fog_density"]
    vs.inputs["Anisotropy"].default_value = M["aniso"]
    L(vs.outputs[0], out.inputs["Volume"])
    scene.world = w


def moon(radius, loc, c0, c1, strength):
    mm = bpy.data.materials.new("MoodMoon")
    mm.use_nodes = True
    n, L = mm.node_tree.nodes, mm.node_tree.links.new
    n.remove(n["Principled BSDF"])
    em = n.new("ShaderNodeEmission")
    nz = n.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 3.0
    nz.inputs["Detail"].default_value = 8
    rp = n.new("ShaderNodeValToRGB")
    rp.color_ramp.elements[0].color = (*c0, 1)
    rp.color_ramp.elements[1].color = (*c1, 1)
    L(nz.outputs["Fac"], rp.inputs["Fac"])
    L(rp.outputs["Color"], em.inputs["Color"])
    em.inputs["Strength"].default_value = strength
    L(em.outputs[0], n["Material Output"].inputs["Surface"])
    me = bpy.data.meshes.new("MoodMoon")
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=radius)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    mo = bpy.data.objects.new("MoodMoon", me)
    mo.data.materials.append(mm)
    mo.location = loc
    mo.visible_shadow = False
    lights.objects.link(mo)
    return mo


if MOOD == "blood":
    light("Sun", "SUN", (0, 0, 60), 2.2, (1.0, 0.55, 0.32), aim=(-14, 20, 0), size=3)
    light("RimRed", "AREA", (4, 24, TOP + 14), 9000, (1.0, 0.16, 0.07), aim=(0, 0, TOP + 2), size=18)
    light("FillCool", "AREA", (0, -22, TOP + 10), 1400, (0.55, 0.6, 1.0), aim=(0, 0, TOP + 2), size=20)
    light("MoonGlow", "POINT", (20, 190, TOP + 70), 2.5e6, (1.0, 0.32, 0.1), size=20)
    moon(22, (20, 200, TOP + 70), (0.55, 0.12, 0.03), (1.0, 0.42, 0.14), 2.6)
elif MOOD == "violet":
    light("Moon", "SUN", (0, 0, 60), 1.1, (0.88, 0.85, 1.0), aim=(10, 25, 0), size=1.5)
    light("TopSoft", "AREA", (0, 0, TOP + 18), 2200, (0.92, 0.9, 1.0), aim=(0, 0, TOP), size=24)
    light("RimWhite", "AREA", (-16, 12, TOP + 6), 5500, (1.0, 0.97, 1.0), aim=(0, 0, TOP + 2), size=8)
    light("RimPurple", "AREA", (16, 12, TOP + 6), 7000, (0.62, 0.3, 1.0), aim=(0, 0, TOP + 2), size=8)
    light("PurpleGlow", "POINT", (-30, 60, TOP + 14), 70000, (0.7, 0.4, 1.0), size=6)
    moon(10, (-60, 260, TOP + 110), (0.7, 0.62, 0.85), (0.95, 0.9, 1.0), 2.0)
else:
    light("Moon", "SUN", (0, 0, 60), 0.9, (0.65, 0.75, 1.0), aim=(10, 25, 0), size=1.5)
    light("TopSoft", "AREA", (0, 0, TOP + 18), 1800, (0.8, 0.9, 1.0), aim=(0, 0, TOP), size=24)
    light("RimGreen", "AREA", (-16, 12, TOP + 6), 6000, (0.25, 1.0, 0.45), aim=(0, 0, TOP + 2), size=8)
    light("RimRed", "AREA", (16, 12, TOP + 6), 4500, (1.0, 0.15, 0.18), aim=(0, 0, TOP + 2), size=8)
    light("GreenGlow", "POINT", (-30, 60, TOP + 14), 60000, (0.3, 1.0, 0.5), size=6)
    moon(10, (-60, 260, TOP + 110), (0.55, 0.62, 0.7), (0.85, 0.9, 1.0), 1.8)
world()
scene["mood"] = MOOD
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(OUT))
print("MOOD SAVED", MOOD, OUT)
