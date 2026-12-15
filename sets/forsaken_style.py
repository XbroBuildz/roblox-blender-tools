"""
Build an original fight map in the style of the two reference videos, around the two avatars of an existing set:

    blender -b "Blender Project/fight/boxing_ring_v2.blend" -P sets/forsaken_style.py -- canyon "<out.blend>"
    blender -b "Blender Project/fight/boxing_ring_v2.blend" -P sets/forsaken_style.py -- ruins  "<out.blend>"

canyon (video A style): dusty orange-red ground, huge grainy rock slabs, grey stone steps, a giant blood moon,
                        warm low sun, red haze.
ruins  (video B style): a studded grey baseplate, broken grey block walls, pillars and fallen debris, a dark night,
                        cold moonlight, a little fog; coloured rim lights come from the fighters' auras.
Everything here is built from scratch (no game assets). The ground sits at scene["ring_top"] so the existing
choreography height still works. Animated bits (drifting particles, flicker) live in animkit/looks/<name>.py.
"""
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Euler, Vector

KIND, OUT = sys.argv[sys.argv.index("--") + 1:][:2]
rng = random.Random(23)
scene = bpy.context.scene
TOP = float(scene["ring_top"])

# ---------------------------------------------------------------- clear the gym, keep the avatars
for cname in ("Gym", "Ring", "Lights"):
    c = bpy.data.collections.get(cname)
    if c:
        for o in list(c.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(c)
for o in list(bpy.data.objects):
    if o.type in ("LIGHT", "CAMERA") and not o.users_collection:
        bpy.data.objects.remove(o, do_unlink=True)
bpy.ops.outliner.orphans_purge(do_recursive=True)

col = bpy.data.collections.new("Map")
scene.collection.children.link(col)
lights = bpy.data.collections.new("Lights")
scene.collection.children.link(lights)


# ---------------------------------------------------------------- helpers
def mat_grain(name, c0, c1, rough=0.9, scale=0.25, grain=35.0, bump=0.35, spec=0.3, metal=0.0, coords="Object"):
    """Two-tone mottled material with fine grain bump (rock, dirt, concrete)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    n, L = nt.nodes, nt.links.new
    bs = n["Principled BSDF"]
    tc = n.new("ShaderNodeTexCoord")
    big = n.new("ShaderNodeTexNoise")
    big.inputs["Scale"].default_value = scale
    big.inputs["Detail"].default_value = 6
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (*c0, 1)
    ramp.color_ramp.elements[1].color = (*c1, 1)
    ramp.color_ramp.elements[0].position = 0.35
    ramp.color_ramp.elements[1].position = 0.65
    fine = n.new("ShaderNodeTexNoise")
    fine.inputs["Scale"].default_value = grain
    fine.inputs["Detail"].default_value = 10
    fine.inputs["Roughness"].default_value = 0.7
    mul = n.new("ShaderNodeMixRGB")
    mul.blend_type = "MULTIPLY"
    mul.inputs[0].default_value = 0.35
    bp = n.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = bump
    L(tc.outputs[coords], big.inputs["Vector"])
    L(tc.outputs[coords], fine.inputs["Vector"])
    L(big.outputs["Fac"], ramp.inputs["Fac"])
    L(ramp.outputs["Color"], mul.inputs[1])
    L(fine.outputs["Color"], mul.inputs[2])
    L(mul.outputs[0], bs.inputs["Base Color"])
    L(fine.outputs["Fac"], bp.inputs["Height"])
    L(bp.outputs["Normal"], bs.inputs["Normal"])
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Metallic"].default_value = metal
    bs.inputs["Specular IOR Level"].default_value = spec
    return m


def mat_emit(name, col, strength):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n = m.node_tree.nodes
    n.remove(n["Principled BSDF"])
    em = n.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*col, 1)
    em.inputs["Strength"].default_value = strength
    m.node_tree.links.new(em.outputs[0], n["Material Output"].inputs["Surface"])
    return m


def box(name, loc, size, mat, rot=(0, 0, 0), bevel=0.06):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        m = o.modifiers.new("Bevel", "BEVEL")
        m.width, m.segments = bevel, 2
    o.data.materials.append(mat)
    for c in o.users_collection:
        c.objects.unlink(o)
    col.objects.link(o)
    return o


def rock(name, loc, size, mat, rot=(0, 0, 0), detail=0.35, seed=0):
    """A big slab with uneven, chipped faces (subdivided box + displacement)."""
    o = box(name, loc, size, mat, rot, bevel=0)
    sub = o.modifiers.new("Sub", "SUBSURF")
    sub.levels = sub.render_levels = 3
    sub.subdivision_type = "SIMPLE"
    tex = bpy.data.textures.new(name + "_tex", "CLOUDS")
    tex.noise_scale = max(size) * 0.18
    tex.noise_depth = 3
    d = o.modifiers.new("Disp", "DISPLACE")
    d.texture = tex
    d.strength = detail
    d.texture_coords = "OBJECT"
    return o


def light(name, kind, loc, energy, color, aim=None, size=1.0, spot=None):
    ld = bpy.data.lights.new(name, kind)
    ld.energy, ld.color = energy, color
    if kind == "AREA":
        ld.size = size
    elif kind == "SPOT":
        ld.spot_size = math.radians(spot or 45)
        ld.spot_blend = 0.6
        ld.shadow_soft_size = size
    elif kind == "SUN":
        ld.angle = math.radians(size)
    else:
        ld.shadow_soft_size = size
    o = bpy.data.objects.new(name, ld)
    lights.objects.link(o)
    o.location = loc
    if aim is not None:
        d = Vector(aim) - Vector(loc)
        o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return o


def world(top, horizon, strength, fog_col, fog_density, aniso=0.2):
    w = bpy.data.worlds.new("MapWorld")
    w.use_nodes = True
    n, L = w.node_tree.nodes, w.node_tree.links.new
    n.clear()
    out = n.new("ShaderNodeOutputWorld")
    bg = n.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = strength
    tc = n.new("ShaderNodeTexCoord")
    sep = n.new("ShaderNodeSeparateXYZ")
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (*horizon, 1)
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[1].color = (*top, 1)
    ramp.color_ramp.elements[1].position = 0.45
    L(tc.outputs["Generated"], sep.inputs[0])
    L(sep.outputs["Z"], ramp.inputs["Fac"])
    L(ramp.outputs["Color"], bg.inputs["Color"])
    L(bg.outputs[0], out.inputs["Surface"])
    if fog_density > 0:
        vs = n.new("ShaderNodeVolumePrincipled")
        vs.inputs["Color"].default_value = (*fog_col, 1)
        vs.inputs["Density"].default_value = fog_density
        vs.inputs["Anisotropy"].default_value = aniso
        L(vs.outputs[0], out.inputs["Volume"])
    scene.world = w
    return w


def ground(mat, size=220):
    bpy.ops.mesh.primitive_plane_add(size=size, location=(0, 0, TOP))
    o = bpy.context.active_object
    o.name = "MapGround"
    o.data.materials.append(mat)
    for c in o.users_collection:
        c.objects.unlink(o)
    col.objects.link(o)
    return o


def keep_clear(x, y, r=11.0):
    """True if (x, y) is outside the fighting circle."""
    return math.hypot(x, y) > r


# ================================================================ CANYON (video A style)
def build_canyon():
    rock_m = mat_grain("CanyonRock", (0.34, 0.11, 0.06), (0.55, 0.22, 0.11), rough=0.85, scale=0.12, grain=22,
                       bump=0.5)
    dirt_m = mat_grain("CanyonDirt", (0.36, 0.15, 0.07), (0.55, 0.27, 0.12), rough=0.95, scale=0.06, grain=60,
                       bump=0.25)
    step_m = mat_grain("CanyonSteps", (0.42, 0.42, 0.44), (0.62, 0.62, 0.64), rough=0.8, scale=0.3, grain=30,
                       bump=0.3)
    ground(dirt_m)
    # huge slabs: a wall of them behind the side-on camera's view (+y), more around for reverse shots
    slabs = [(-6, 22, 16, 5, 26, 4), (12, 25, 14, 6, 32, -8), (30, 18, 12, 5, 22, 25), (-26, 20, 13, 6, 30, -20),
             (2, 40, 24, 8, 44, 3), (-40, 5, 8, 14, 26, 70), (42, -4, 8, 16, 28, -75), (-18, -30, 18, 6, 24, 12),
             (20, -32, 16, 6, 30, -10), (0, -48, 30, 8, 40, 0), (-34, -18, 10, 6, 20, 40), (36, 30, 12, 6, 36, -35)]
    for i, (x, y, w, d, h, rz) in enumerate(slabs):
        rock(f"Slab{i}", (x, y, TOP + h / 2 - 1.0), (w, d, h), rock_m, rot=(math.radians(rng.uniform(-3, 3)), 0,
             math.radians(rz)), detail=0.6)
    # boulders and pebbles
    for i in range(26):
        a, r = rng.uniform(0, 2 * math.pi), rng.uniform(13, 34)
        s = rng.uniform(0.8, 3.2)
        rock(f"Boulder{i}", (math.cos(a) * r, math.sin(a) * r, TOP + s * 0.3),
             (s * rng.uniform(0.8, 1.6), s * rng.uniform(0.8, 1.4), s), rock_m,
             rot=tuple(math.radians(rng.uniform(-20, 20)) for _ in range(3)), detail=0.25 * s)
    for i in range(140):
        a, r = rng.uniform(0, 2 * math.pi), rng.uniform(5.5, 30)
        s = rng.uniform(0.08, 0.3)
        box(f"Pebble{i}", (math.cos(a) * r, math.sin(a) * r, TOP + s * 0.3), (s, s * rng.uniform(0.6, 1.3), s * 0.6),
            rock_m, rot=(0, 0, rng.uniform(0, 6.28)), bevel=s * 0.3)
    # grey stone steps up to a ledge (left of the fight, like the reference's stairs)
    for k in range(7):
        box(f"Step{k}", (-12 + k * -1.1, 9.5, TOP + 0.35 * (k + 1)), (1.2, 7.0, 0.7 * (k + 1)), step_m, bevel=0.05)
    box("Ledge", (-25, 9.5, TOP + 2.5), (12, 9, 5), step_m, bevel=0.1)
    # blood moon
    moon_m = bpy.data.materials.new("BloodMoon")
    moon_m.use_nodes = True
    n, L = moon_m.node_tree.nodes, moon_m.node_tree.links.new
    n.remove(n["Principled BSDF"])
    em = n.new("ShaderNodeEmission")
    nz = n.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 3.0
    nz.inputs["Detail"].default_value = 8
    rp = n.new("ShaderNodeValToRGB")
    rp.color_ramp.elements[0].color = (0.55, 0.12, 0.03, 1)
    rp.color_ramp.elements[1].color = (1.0, 0.42, 0.14, 1)
    L(nz.outputs["Fac"], rp.inputs["Fac"])
    L(rp.outputs["Color"], em.inputs["Color"])
    em.inputs["Strength"].default_value = 2.2
    L(em.outputs[0], n["Material Output"].inputs["Surface"])
    bpy.ops.mesh.primitive_uv_sphere_add(radius=11, segments=48, ring_count=24, location=(14, 120, TOP + 38))
    mo = bpy.context.active_object
    mo.name = "BloodMoon"
    mo.data.materials.append(moon_m)
    mo.visible_shadow = False
    for c in mo.users_collection:
        c.objects.unlink(mo)
    col.objects.link(mo)
    # light: low warm sun, red rim from behind, the moon's glow
    light("Sun", "SUN", (0, 0, 40), 3.2, (1.0, 0.6, 0.38), aim=(-12, 18, 0), size=3)
    light("RimRed", "AREA", (4, 24, TOP + 14), 9000, (1.0, 0.18, 0.08), aim=(0, 0, TOP + 2), size=18)
    light("MoonGlow", "POINT", (14, 100, TOP + 30), 600000, (1.0, 0.35, 0.12), size=10)
    light("FillCool", "AREA", (0, -22, TOP + 10), 2200, (0.55, 0.6, 1.0), aim=(0, 0, TOP + 2), size=20)
    world(top=(0.06, 0.012, 0.01), horizon=(0.32, 0.08, 0.03), strength=0.8, fog_col=(1.0, 0.5, 0.35),
          fog_density=0.006, aniso=0.35)


# ================================================================ RUINS (video B style)
def stud_image(n=128):
    """One baseplate stud on its square: flat grey plate, round stud with a lit top and a soft shadow."""
    y, x = np.mgrid[0:n, 0:n] / n - 0.5
    r = np.hypot(x, y)
    base = np.full((n, n), 0.55)
    shadow = np.clip((r - 0.26) / 0.12, 0, 1) * 0.15 + 0.85
    shadow = np.where((x > 0) & (y < 0), shadow, np.where(r > 0.3, 1.0, shadow))
    stud = r < 0.27
    lit = 0.62 + 0.18 * np.clip(-(x - y) * 2.5, -1, 1)
    edge = np.clip((0.27 - r) / 0.03, 0, 1)
    val = np.where(stud, base * (1 - edge) + lit * edge, base * shadow)
    grout = (np.abs(x) > 0.485) | (np.abs(y) > 0.485)
    val = np.where(grout, val * 0.9, val)
    img = bpy.data.images.new("StudTile", n, n)
    rgba = np.stack([val, val, val, np.ones_like(val)], -1).astype(np.float32)
    img.pixels = rgba.ravel()
    img.pack()
    h = np.where(stud, 1.0, 0.0) * edge + np.where(stud, 0, 0)
    hi = bpy.data.images.new("StudHeight", n, n)
    hi.pixels = np.stack([h, h, h, np.ones_like(h)], -1).astype(np.float32).ravel()
    hi.pack()
    return img, hi


def build_ruins():
    img, him = stud_image()
    base = bpy.data.materials.new("Baseplate")
    base.use_nodes = True
    n, L = base.node_tree.nodes, base.node_tree.links.new
    bs = n["Principled BSDF"]
    tc = n.new("ShaderNodeTexCoord")
    mp = n.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 1.0, 1.0)
    t1 = n.new("ShaderNodeTexImage")
    t1.image = img
    t1.interpolation = "Cubic"
    t2 = n.new("ShaderNodeTexImage")
    t2.image = him
    t2.interpolation = "Cubic"
    t2.image.colorspace_settings.name = "Non-Color"
    tint = n.new("ShaderNodeMixRGB")
    tint.blend_type = "MULTIPLY"
    tint.inputs[0].default_value = 1.0
    tint.inputs[2].default_value = (0.62, 0.64, 0.66, 1)
    bp = n.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.6
    bp.inputs["Distance"].default_value = 0.08
    L(tc.outputs["Object"], mp.inputs["Vector"])
    L(mp.outputs[0], t1.inputs["Vector"])
    L(mp.outputs[0], t2.inputs["Vector"])
    L(t1.outputs["Color"], tint.inputs[1])
    L(tint.outputs[0], bs.inputs["Base Color"])
    L(t2.outputs["Color"], bp.inputs["Height"])
    L(bp.outputs["Normal"], bs.inputs["Normal"])
    bs.inputs["Roughness"].default_value = 0.55
    bs.inputs["Specular IOR Level"].default_value = 0.45
    g = ground(base, size=200)
    g.location.z = TOP
    concrete = mat_grain("RuinConcrete", (0.46, 0.47, 0.5), (0.66, 0.67, 0.7), rough=0.75, scale=0.4, grain=18,
                         bump=0.25)
    dark = mat_grain("RuinDark", (0.18, 0.19, 0.21), (0.3, 0.31, 0.33), rough=0.8, scale=0.4, grain=20, bump=0.3)

    def broken_wall(tag, cx, cy, length, height, yaw, thick=1.2, mat=concrete):
        """A wall built from 1-2 stud wide columns with a jagged, broken top, and its rubble at the foot."""
        u = Vector((math.cos(yaw), math.sin(yaw), 0))
        x = -length / 2
        i = 0
        while x < length / 2:
            w = rng.choice((1.0, 1.5, 2.0))
            h = height * (0.35 + 0.65 * abs(math.sin(i * 1.7 + cx))) * rng.uniform(0.7, 1.0)
            if rng.random() < 0.15:
                x += w
                i += 1
                continue                                                      # a gap where it fell
            p = Vector((cx, cy, 0)) + u * (x + w / 2)
            box(f"{tag}_c{i}", (p.x, p.y, TOP + h / 2), (w * 0.98, thick, h), mat, rot=(0, 0, yaw), bevel=0.04)
            x += w
            i += 1
        for j in range(rng.randint(3, 6)):                                    # rubble in front
            s = rng.uniform(0.4, 1.4)
            p = Vector((cx, cy, 0)) + u * rng.uniform(-length / 2, length / 2) + \
                Vector((-u.y, u.x, 0)) * rng.uniform(-2.5, 2.5)
            if keep_clear(p.x, p.y, 9):
                box(f"{tag}_r{j}", (p.x, p.y, TOP + s * 0.4), (s, s * rng.uniform(0.7, 1.5), s * 0.8), mat,
                    rot=tuple(math.radians(rng.uniform(-25, 25)) for _ in range(2)) + (rng.uniform(0, 6.28),),
                    bevel=0.05)

    walls = [(-4, 16, 18, 9, 0.05), (16, 13, 10, 7, -0.6), (-20, 12, 12, 8, 0.7), (6, -17, 16, 7, -0.1),
             (-16, -15, 12, 6, 0.5), (22, -10, 10, 8, -1.2), (-26, -2, 10, 10, 1.45), (28, 4, 12, 9, 1.6)]
    for i, (x, y, L_, H, yaw) in enumerate(walls):
        broken_wall(f"Wall{i}", x, y, L_, H, yaw)
    for i in range(7):                                                        # pillars, some snapped
        a, r = rng.uniform(0, 2 * math.pi), rng.uniform(12, 24)
        h = rng.choice((4, 7, 11, 14))
        box(f"Pillar{i}", (math.cos(a) * r, math.sin(a) * r, TOP + h / 2), (1.6, 1.6, h), concrete, bevel=0.05)
    for i in range(10):                                                       # fallen slabs leaning on the ground
        a, r = rng.uniform(0, 2 * math.pi), rng.uniform(10, 26)
        box(f"Fallen{i}", (math.cos(a) * r, math.sin(a) * r, TOP + 0.6), (rng.uniform(2, 5), 1.0, rng.uniform(3, 6)),
            concrete, rot=(math.radians(rng.uniform(55, 80)), 0, rng.uniform(0, 6.28)), bevel=0.05)
    for i in range(16):                                                       # dark blocky skyline far away
        a = 2 * math.pi * i / 16 + rng.uniform(-0.1, 0.1)
        r = rng.uniform(55, 75)
        h = rng.uniform(14, 40)
        box(f"Tower{i}", (math.cos(a) * r, math.sin(a) * r, TOP + h / 2), (rng.uniform(6, 12), rng.uniform(6, 12), h),
            dark, rot=(0, 0, a), bevel=0.1)
    light("Moon", "SUN", (0, 0, 40), 1.4, (0.7, 0.78, 1.0), aim=(10, 25, 0), size=1.5)
    light("TopSoft", "AREA", (0, 0, TOP + 18), 2400, (0.85, 0.9, 1.0), aim=(0, 0, TOP), size=24)
    light("RimL", "AREA", (-16, 10, TOP + 6), 5000, (1.0, 0.15, 0.18), aim=(0, 0, TOP + 2), size=8)
    light("RimR", "AREA", (16, 10, TOP + 6), 5000, (0.6, 0.3, 1.0), aim=(0, 0, TOP + 2), size=8)
    world(top=(0.004, 0.004, 0.008), horizon=(0.03, 0.035, 0.05), strength=1.0, fog_col=(0.75, 0.8, 0.9),
          fog_density=0.008, aniso=0.2)


{"canyon": build_canyon, "ruins": build_ruins}[KIND]()

# preview camera (the build replaces it with real cuts)
cd = bpy.data.cameras.new("PreviewCam")
cam = bpy.data.objects.new("PreviewCam", cd)
lights.objects.link(cam)
cam.location = (0, -14, TOP + 3)
cam.rotation_euler = (math.radians(84), 0, 0)
scene.camera = cam
scene["map"] = KIND
scene.eevee.use_bloom = True if hasattr(scene.eevee, "use_bloom") else False
os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(OUT))
print("MAP SAVED", KIND, OUT, len(col.objects), "objects")
