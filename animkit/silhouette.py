"""
Silhouette frames: for a stretch of frames the set and its lights vanish and the background turns one solid colour,
so the characters (lit by nothing) read as black cut-outs. Glowing effects and blades stay bright.

    pr.silhouettes.append((f0, f1, (0.9, 0.05, 0.04), (1.0, 1.0, 1.0)))   # red, fading to white by f1
    pr.silhouettes.append((f0, f1, (0.9, 0.05, 0.04), None, {"fx": False}))  # solid red, effects hidden too
"""
import bpy


def _keep(pr):
    keep = set()
    for f in pr.order:
        keep.add(f.rig.name)
        keep.update(o.name for o in f.rig.children_recursive)
    for col_name in ("Props", "FX"):
        col = bpy.data.collections.get(col_name)
        if col:
            keep.update(o.name for o in col.all_objects)
    for o in pr.scene.objects:
        if o.type == "CAMERA" or (o.parent and o.parent.name in keep):
            keep.add(o.name)
    return keep


def _hide_between(o, f0, f1):
    """hide_render on frames f0..f1, whatever it was keyed to around them."""
    fc = None
    if o.animation_data and o.animation_data.action:
        fc = next((c for c in o.animation_data.action.fcurves if c.data_path == "hide_render"), None)
    before = bool(fc.evaluate(f0 - 1)) if fc else o.hide_render
    after = bool(fc.evaluate(f1 + 1)) if fc else o.hide_render
    if fc:                                   # drop the object's own show / hide keys inside the window
        for kp in [kp for kp in fc.keyframe_points if f0 - 1 < kp.co[0] < f1 + 1][::-1]:
            fc.keyframe_points.remove(kp)
    for fr, val in ((f0 - 1, before), (f0, True), (f1, True), (f1 + 1, after)):
        o.hide_render = val
        o.keyframe_insert("hide_render", frame=fr)
    o.hide_render = before
    for c in o.animation_data.action.fcurves:
        if c.data_path == "hide_render":
            for kp in c.keyframe_points:
                kp.interpolation = "CONSTANT"


def run(pr):
    sil = getattr(pr, "silhouettes", [])
    if not sil:
        return
    keep = _keep(pr)
    hidden = [o for o in pr.scene.objects if o.name not in keep]
    world = pr.scene.world
    nt = world.node_tree
    n, L = nt.nodes, nt.links.new
    out = next(x for x in n if x.type == "OUTPUT_WORLD")
    orig = out.inputs["Surface"].links[0].from_socket
    lp = n.new("ShaderNodeLightPath")
    flat = n.new("ShaderNodeBackground")
    black = n.new("ShaderNodeBackground")
    black.inputs["Color"].default_value = (0, 0, 0, 1)
    cam = n.new("ShaderNodeMixShader")
    L(lp.outputs["Is Camera Ray"], cam.inputs[0])
    L(black.outputs[0], cam.inputs[1])
    L(flat.outputs[0], cam.inputs[2])
    sw = n.new("ShaderNodeMixShader")
    L(orig, sw.inputs[1])
    L(cam.outputs[0], sw.inputs[2])
    L(sw.outputs[0], out.inputs["Surface"])
    fac = sw.inputs[0]
    fac.default_value = 0.0
    fac.keyframe_insert("default_value", frame=1)
    fx_col = bpy.data.collections.get("FX")
    fx_objs = [o for o in fx_col.all_objects] if fx_col else []
    for spec in sil:
        f0, f1, col, fade_to = spec[:4]
        opts = spec[4] if len(spec) > 4 else {}
        for fr, v in ((f0 - 1, 0.0), (f0, 1.0), (f1, 1.0), (f1 + 1, 0.0)):
            fac.default_value = v
            fac.keyframe_insert("default_value", frame=fr)
        c = flat.inputs["Color"]
        c.default_value = (*col, 1)
        c.keyframe_insert("default_value", frame=f0)
        c.default_value = (*(fade_to or col), 1)
        c.keyframe_insert("default_value", frame=f1)
        for o in hidden + ([o for o in fx_objs if not o.hide_render or o.animation_data] if not opts.get("fx", True) else []):
            _hide_between(o, f0, f1)
    # the fog: a world volume with no lights left turns the flat colour black, so it goes too
    for vn in [x for x in n if x.bl_idname == "ShaderNodeVolumePrincipled"]:
        dens = vn.inputs["Density"]
        d0 = dens.default_value
        for spec in sil:
            f0, f1 = spec[:2]
            for fr, v in ((f0 - 1, d0), (f0, 0.0), (f1, 0.0), (f1 + 1, d0)):
                dens.default_value = v
                dens.keyframe_insert("default_value", frame=fr)
        dens.default_value = d0
    for fc in nt.animation_data.action.fcurves:
        if ("inputs[0]" in fc.data_path and "Mix" in fc.data_path) or "Density" in fc.data_path or \
                "Volume" in fc.data_path:
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"
    fac.default_value = 0.0
    print("silhouette frames:", [tuple(x[:2]) for x in sil], "-", len(hidden), "set objects hidden")
