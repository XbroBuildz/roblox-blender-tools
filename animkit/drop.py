"""
Something big falling out of the sky (a nuke from the moon, a meteor...): an imported model flown from `frm` to `to`,
nose first, speeding up all the way, spinning slowly, with a burning tail light and glow. Cameras can follow it:
look="obj:<name>" / anchor="obj:<name>" in a shot.

    from animkit import drop
    drop.falling(pr, "path/to/nuke.obj", frm=(20, 200, top + 70), to=(0, 0, top), t0=..., t1=..., length=16)
"""
import math

import bpy
from mathutils import Vector


def _import(path, name):
    before = set(bpy.data.objects)
    if path.lower().endswith(".obj"):
        bpy.ops.wm.obj_import(filepath=path)
    elif path.lower().endswith(".fbx"):
        bpy.ops.import_scene.fbx(filepath=path)
    else:
        raise ValueError("drop: .obj or .fbx only: " + path)
    new = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in new:
        o.select_set(True)
    bpy.context.view_layer.objects.active = new[0]
    if len(new) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = name
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return o


def falling(pr, path, frm, to, t0, t1, length=16.0, name="Nuke", spin=120.0, body=(0.1, 0.11, 0.1),
            stripe=(0.9, 0.75, 0.1), fire=(1.0, 0.45, 0.12)):
    o = _import(path, name)
    me = o.data
    # long axis and which end is the nose (the thin end; the fins make the tail wide)
    vs = [v.co.copy() for v in me.vertices]
    lo = Vector([min(v[i] for v in vs) for i in range(3)])
    hi = Vector([max(v[i] for v in vs) for i in range(3)])
    ax = max(range(3), key=lambda i: hi[i] - lo[i])
    c = (lo + hi) / 2

    def width(sel):
        pts = [v for v in vs if sel(v[ax])]
        o_ = [i for i in range(3) if i != ax]
        return max(math.hypot(v[o_[0]] - c[o_[0]], v[o_[1]] - c[o_[1]]) for v in pts) if pts else 0

    span = hi[ax] - lo[ax]
    w_lo = width(lambda z: z < lo[ax] + 0.12 * span)
    w_hi = width(lambda z: z > hi[ax] - 0.12 * span)
    nose = Vector([0, 0, 0])
    nose[ax] = 1.0 if w_hi < w_lo else -1.0
    s = length / span
    for v in me.vertices:                                   # centre it and scale it to `length` studs
        v.co = (v.co - c) * s
    me.update()
    # materials: dark steel with a yellow band near the nose
    m = bpy.data.materials.new(name + "Steel")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*body, 1)
    b.inputs["Metallic"].default_value = 0.7
    b.inputs["Roughness"].default_value = 0.38
    me.materials.clear()
    me.materials.append(m)
    o.visible_shadow = True
    # fly: nose along the path, slow spin around it, accelerating (it falls)
    frm, to = Vector(frm), Vector(to)
    path_dir = (to - frm).normalized()
    q0 = nose.rotation_difference(path_dir)
    o.rotation_mode = "QUATERNION"
    N = max(2, t1 - t0)
    for i in range(N + 1):
        u = i / N
        e = u * u * (0.35 + 0.65 * u)                       # creeps out of the moon, then screams down
        o.location = frm.lerp(to, e)
        roll = math.radians(spin * u * N / pr.fps)
        from mathutils import Quaternion
        o.rotation_quaternion = Quaternion(path_dir, roll) @ q0
        o.keyframe_insert("location", frame=t0 + i)
        o.keyframe_insert("rotation_quaternion", frame=t0 + i)
    for fr, hide in ((t0 - 1, True), (t0, False), (t1 + 1, True)):
        o.hide_render = o.hide_viewport = hide
        o.keyframe_insert("hide_render", frame=fr)
        o.keyframe_insert("hide_viewport", frame=fr)
    for fc in o.animation_data.action.fcurves:
        if fc.data_path.startswith("hide"):
            for k in fc.keyframe_points:
                k.interpolation = "CONSTANT"
    # burning tail: a hot light and a glowing ball riding behind it
    ld = bpy.data.lights.new(name + "Fire", "POINT")
    ld.color = fire
    ld.energy = 2.5e5
    ld.shadow_soft_size = length * 0.15
    lo_ = bpy.data.objects.new(name + "Fire", ld)
    pr.scene.collection.objects.link(lo_)
    lo_.parent = o
    lo_.location = -nose * (length * 0.62)
    gm = bpy.data.materials.new(name + "Glow")
    gm.use_nodes = True
    nd = gm.node_tree.nodes
    nd.remove(nd["Principled BSDF"])
    em = nd.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*fire, 1)
    em.inputs["Strength"].default_value = 40.0
    gm.node_tree.links.new(em.outputs[0], nd["Material Output"].inputs["Surface"])
    bpy.ops.mesh.primitive_uv_sphere_add(radius=length * 0.14, segments=16, ring_count=8)
    g = bpy.context.active_object
    g.name = name + "Exhaust"
    g.data.materials.append(gm)
    g.parent = o
    g.location = -nose * (length * 0.58)
    g.scale = (1.0, 1.0, 1.0)
    g.visible_shadow = False
    for ob in (g, lo_):
        for fr, hide in ((t0 - 1, True), (t0, False), (t1 + 1, True)):
            ob.hide_render = hide
            ob.keyframe_insert("hide_render", frame=fr)
    print(f"drop {name}: {length:.0f} studs long, frames {t0}-{t1}, from {tuple(round(x) for x in frm)}")
    return o


def position(name, t):
    """Where the object is at frame t (from its keys)."""
    o = bpy.data.objects[name]
    ad = o.animation_data
    if ad is None or ad.action is None:
        return o.matrix_world.translation.copy()
    fc = [ad.action.fcurves.find("location", index=i) for i in range(3)]
    return Vector([c.evaluate(t) if c else o.location[i] for i, c in enumerate(fc)])
