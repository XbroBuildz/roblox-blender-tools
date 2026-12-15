"""
Weapon auras, set per prop in the choreography:

    pr.auras = [("Katana", "glitch"), ("Blade", "shine")]

glitch: black blade with a dark-red edge, dark smoke peeling off it, thin swirls coiling round it, and every so
        often a glitch: red / cyan copies of the blade jump out of line for a frame or two and coloured pixel
        blocks flicker around it.
shine:  bright white-purple edge, purple glow through the steel, a soft halo shell that pulses, white / purple
        sparkles drifting off it, and a purple light that spills onto whoever holds it.
Runs after the props are baked (it needs the real blade positions), from props.effects.
"""
import math
import random

import bpy
from mathutils import Vector


def _emit_mat(name, strength, blend=True):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n, L = m.node_tree.nodes, m.node_tree.links.new
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    info = n.new("ShaderNodeObjectInfo")
    em = n.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = strength
    tr = n.new("ShaderNodeBsdfTransparent")
    mix = n.new("ShaderNodeMixShader")
    L(info.outputs["Color"], em.inputs["Color"])
    L(info.outputs["Alpha"], mix.inputs[0])
    L(tr.outputs[0], mix.inputs[1])
    L(em.outputs[0], mix.inputs[2])
    L(mix.outputs[0], out.inputs["Surface"])
    if blend:
        m.surface_render_method = "BLENDED"
    m.use_backface_culling = False
    return m


def _restyle(p, steel=None, edge=None, edge_emit=None, edge_strength=0.0, steel_emit=None, steel_strength=0.0):
    """Recolour the prop's own blade materials (slot 0 = steel, slot 1 = edge)."""
    for i, (base, emit, st) in enumerate(((steel, steel_emit, steel_strength), (edge, edge_emit, edge_strength))):
        if i >= len(p.obj.material_slots) or p.obj.material_slots[i].material is None:
            continue
        bs = p.obj.material_slots[i].material.node_tree.nodes.get("Principled BSDF")
        if bs is None:
            continue
        if base:
            bs.inputs["Base Color"].default_value = (*base, 1)
        if emit:
            bs.inputs["Emission Color"].default_value = (*emit, 1)
            bs.inputs["Emission Strength"].default_value = st


def _blade_point(p, t, u):
    return p.rec["base"][t].lerp(p.rec["tip"][t], u)


def _helix_mesh(name, y0, y1, radius, turns, width=0.03, phase=0.0, seg=90):
    verts, faces = [], []
    for i in range(seg + 1):
        u = i / seg
        a = phase + 2 * math.pi * turns * u
        r = radius * (0.55 + 0.45 * math.sin(math.pi * u))            # widest mid-blade, tight at both ends
        c = Vector((math.cos(a) * r, y0 + (y1 - y0) * u, math.sin(a) * r))
        w = width * math.sin(math.pi * u) ** 0.5 + 0.004
        verts += [tuple(c + Vector((0, -w, 0))), tuple(c + Vector((0, w, 0)))]
    for i in range(seg):
        faces.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    return me


def glitch(pr, p, seed=7):
    rng = random.Random(seed)
    k, N = pr.fxkit, pr.N
    _restyle(p, steel=(0.025, 0.025, 0.03), edge=(0.08, 0.02, 0.03), edge_emit=(0.9, 0.05, 0.12), edge_strength=2.5)
    m_dark = _emit_mat("Aura_GlitchSwirl", 2.0)
    m_rgb = _emit_mat("Aura_GlitchRGB", 6.0)
    m_pix = _emit_mat("Aura_GlitchPixel", 3.0)
    y0, y1 = p.base.y, p.tip.y
    n0 = len(k.fx.objects)
    cube = bpy.data.meshes.new("FXPixel")
    cube.from_pydata([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], [],
                     [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    # ---- swirls coiling round the blade, turning the whole time
    for i, (rad, turns, col) in enumerate(((0.26, 3.0, (0.55, 0.0, 0.08)), (0.34, 2.2, (0.12, 0.0, 0.02)),
                                           (0.2, 4.0, (0.85, 0.1, 0.18)))):
        o = k.new_obj("GlitchSwirl", _helix_mesh(f"FXSwirl{i}", y0 + 0.1, y1 + 0.15, rad, turns, phase=i * 2.1),
                      m_dark)
        o.parent = p.obj
        o.rotation_mode = "XYZ"
        sp = (1 if i % 2 == 0 else -1) * rng.uniform(5.0, 8.0)            # turns per second
        o.rotation_euler = (0, 0, 0)
        o.keyframe_insert("rotation_euler", frame=1)
        o.rotation_euler = (0, sp * 2 * math.pi * N / pr.fps, 0)
        o.keyframe_insert("rotation_euler", frame=N)
        for fc in o.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
        k.keys(o, "color", [(t, (*col, 0.55 + 0.35 * rng.random())) for t in range(1, N + 1, 15)], "BEZIER")
    # ---- dark smoke peeling off the blade
    for t in range(1, N - 2, 3):
        u = rng.uniform(0.1, 1.0)
        pos = _blade_point(p, t, u) + Vector((rng.uniform(-0.12, 0.12), rng.uniform(-0.12, 0.12), rng.uniform(-0.1, 0.1)))
        back = _blade_point(p, max(1, t - 1), u) - _blade_point(p, t, u)          # left behind as the blade moves
        drift = back * 3.0 + Vector((rng.uniform(-0.25, 0.25), rng.uniform(-0.25, 0.25), rng.uniform(0.35, 0.8)))
        life = rng.randint(12, 20)
        o = k.new_obj("GlitchSmoke", k.PUFF, k.M_DUST)
        s = rng.uniform(0.12, 0.22)
        k.keys(o, "location", [(t, tuple(pos)), (t + life, tuple(pos + drift))])
        k.keys(o, "scale", [(t, (s * 0.5,) * 3), (t + life // 3, (s,) * 3), (t + life, (s * 2.2,) * 3)])
        g = rng.uniform(0.0, 0.03)
        k.keys(o, "color", [(t, (g, g, g * 1.2, 0.85)), (t + life, (g, g, g * 1.2, 0.0))])
        k.show(o, t, t + life)
    # ---- glitches: RGB-split copies of the blade that flicker out of line, then ease back into it and fade,
    #      plus a few pixel blocks that drift off and shrink away (smooth, not single-frame pops)
    ghosts = []
    for col in ((1.0, 0.05, 0.1), (0.1, 0.95, 1.0)):
        o = bpy.data.objects.new("GlitchGhost", p.obj.data)
        k.fx.objects.link(o)
        o.parent = p.obj
        for slot in o.material_slots:
            slot.link = "OBJECT"
            slot.material = m_rgb
        o.visible_shadow = False
        ghosts.append((o, col))
    times = []
    t = rng.randint(10, 24)
    while t < N - 16:
        times.append(t)
        t += rng.randint(18, 40)
    for gi, (o, col) in enumerate(ghosts):
        locs, cols = [(1, (0.0, 0.0, 0.0))], [(1, (*col, 0.0))]
        for t in times:
            dur = rng.randint(8, 14)
            off = Vector((rng.uniform(0.06, 0.14) * rng.choice((-1, 1)), rng.uniform(-0.02, 0.2),
                          rng.uniform(-0.08, 0.08))) * (1 if gi == 0 else -1)
            peak = rng.uniform(0.5, 0.7)
            locs += [(t - 1, (0.0, 0.0, 0.0)), (t + 1, tuple(off)), (t + 3, tuple(off * 0.55)),
                     (t + dur, (0.0, 0.0, 0.0))]
            cols += [(t - 1, (*col, 0.0)), (t + 1, (*col, peak)), (t + 3, (*col, peak * 0.6)),
                     (t + dur, (*col, 0.0))]
        k.keys(o, "location", locs, "BEZIER")
        k.keys(o, "color", cols, "BEZIER")
    for t in times:
        for _ in range(rng.randint(2, 4)):                                    # pixel blocks
            u = rng.uniform(0.1, 1.05)
            pos = _blade_point(p, t, u) + Vector((rng.uniform(-0.35, 0.35), rng.uniform(-0.35, 0.35), rng.uniform(-0.25, 0.35)))
            drift = Vector((rng.uniform(-0.15, 0.15), rng.uniform(-0.15, 0.15), rng.uniform(0.05, 0.25)))
            o = k.new_obj("GlitchPixel", cube, m_pix)
            sz = rng.uniform(0.04, 0.12)
            sc = (sz, sz * rng.uniform(0.6, 1.6), sz)
            life = rng.randint(6, 10)
            c = rng.choice(((0, 0, 0), (1, 0.05, 0.1), (0.1, 0.95, 1.0), (1, 1, 1), (0.02, 0.02, 0.02)))
            k.keys(o, "location", [(t, tuple(pos)), (t + life, tuple(pos + drift))], "BEZIER")
            k.keys(o, "scale", [(t, tuple(v * 0.4 for v in sc)), (t + 2, sc), (t + life, (0.0, 0.0, 0.0))], "BEZIER")
            k.keys(o, "color", [(t, (*c, 0.0)), (t + 2, (*c, 0.9)), (t + life, (*c, 0.0))], "BEZIER")
            k.show(o, t, t + life)
    print(f"aura glitch on {p.name}: {len(k.fx.objects) - n0} objects, {len(times)} glitches")


def shine(pr, p, col=(0.72, 0.45, 1.0), seed=5):
    rng = random.Random(seed)
    k, N = pr.fxkit, pr.N
    # solid purple steel (opaque, a little glow of its own) with a white-hot purple edge; no see-through shell
    steel = tuple(c * 0.55 for c in col)
    _restyle(p, steel=steel, edge=(1, 1, 1), edge_emit=(0.95, 0.88, 1.0), edge_strength=12.0,
             steel_emit=col, steel_strength=0.45)
    for slot in p.obj.material_slots[:1]:
        bs = slot.material.node_tree.nodes.get("Principled BSDF") if slot.material else None
        if bs is not None:
            bs.inputs["Metallic"].default_value = 0.85
            bs.inputs["Roughness"].default_value = 0.28
            if "Alpha" in bs.inputs:
                bs.inputs["Alpha"].default_value = 1.0
    n0 = len(k.fx.objects)
    # ---- a purple light riding the blade, so the glow spills onto the hand, face and canvas
    ld = bpy.data.lights.new("ShineLight", "POINT")
    ld.color = col
    ld.energy = 140
    ld.shadow_soft_size = 0.4
    lo = bpy.data.objects.new("ShineLight", ld)
    k.fx.objects.link(lo)
    lo.parent = p.obj
    lo.location = (0, (p.base.y + p.tip.y) / 2, 0)
    if p.vis:                                       # a blade that appears later: its light comes with it
        k.keys(ld, "energy", [(t, 140.0 if p.visible_at(t) else 0.0) for t in range(1, N + 1)
                              if t == 1 or p.visible_at(t) != p.visible_at(t - 1) or t == N], "CONSTANT")
    # ---- sparkles drifting off the steel
    for t in range(1, N - 2, 3):
        if not p.visible_at(t):
            continue
        u = rng.uniform(0.15, 1.0)
        pos = _blade_point(p, t, u)
        back = _blade_point(p, max(1, t - 1), u) - pos
        drift = back * 2.0 + Vector((rng.uniform(-0.35, 0.35), rng.uniform(-0.35, 0.35), rng.uniform(0.1, 0.5)))
        life = rng.randint(10, 18)
        o = k.new_obj("ShineSparkle", k.STAR[rng.randint(0, 3)], k.M_GLOW)
        s = rng.uniform(0.05, 0.11)
        k.keys(o, "location", [(t, tuple(pos)), (t + life, tuple(pos + drift))])
        k.keys(o, "scale", [(t, (s * 0.3,) * 3), (t + life // 3, (s,) * 3), (t + life, (0.01,) * 3)])
        c = (1, 1, 1) if rng.random() < 0.5 else col
        k.keys(o, "color", [(t, (*c, 1.0)), (t + life, (*c, 0.0))])
        k.show(o, t, t + life)
    print(f"aura shine on {p.name}: {len(k.fx.objects) - n0} objects")


def run(pr):
    byname = {p.name: p for p in pr.props}
    n_glitch = 0
    for name, kind in getattr(pr, "auras", []):
        p = byname.get(name)
        if p is None:
            print("  WARNING aura: no prop called", name)
            continue
        if kind == "glitch":
            glitch(pr, p, seed=7 + 31 * n_glitch)          # two glitch blades never twitch in sync
            n_glitch += 1
        elif kind == "shine":
            owner = next((tag for tag in pr.tint if p.held_by(tag, 1)), None)
            shine(pr, p, pr.tint.get(owner, (0.72, 0.45, 1.0)))
