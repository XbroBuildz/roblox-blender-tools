"""
Procedural, realistic-looking trees for the swing scene (no add-ons needed).

grow_oak_crown(...)  recursive branches (one curve object) + ~30k leaves instanced with geometry nodes
make_conifers(...)   a few conifer meshes (trunk + whorls of drooping needle branches), instanced
"""

import math
import random

import bpy
from mathutils import Matrix, Quaternion, Vector


# ------------------------------------------------------------------ helpers
def _link(obj, collection):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    collection.objects.link(obj)
    return obj


def _rand_perp(d):
    """Random unit vector perpendicular to d."""
    a = Vector((random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(-1, 1)))
    p = a - d * a.dot(d)
    return p.normalized() if p.length > 1e-4 else Vector((1, 0, 0))


def _sample(pts, radii, t):
    """Point and radius at fraction t along a polyline."""
    seg = t * (len(pts) - 1)
    i = min(int(seg), len(pts) - 2)
    f = seg - i
    return pts[i].lerp(pts[i + 1], f), radii[i] + (radii[i + 1] - radii[i]) * f


def _leaf_material():
    m = bpy.data.materials.get("OakLeaf")
    if m:
        return m
    m = bpy.data.materials.new("OakLeaf")
    m.use_nodes = True
    m.surface_render_method = "DITHERED"
    m.use_backface_culling = False
    n, L = m.node_tree.nodes, m.node_tree.links.new
    bsdf = n["Principled BSDF"]
    uv = n.new("ShaderNodeUVMap")
    sep = n.new("ShaderNodeSeparateXYZ")
    L(uv.outputs[0], sep.inputs[0])
    # leaf outline: half-width = 0.48 * sin(pi*u)^0.7, compared with |v - 0.5|
    pu = n.new("ShaderNodeMath"); pu.operation = "MULTIPLY"; pu.inputs[1].default_value = math.pi
    L(sep.outputs["X"], pu.inputs[0])
    sn = n.new("ShaderNodeMath"); sn.operation = "SINE"; L(pu.outputs[0], sn.inputs[0])
    pw = n.new("ShaderNodeMath"); pw.operation = "POWER"; pw.inputs[1].default_value = 0.7; L(sn.outputs[0], pw.inputs[0])
    hw = n.new("ShaderNodeMath"); hw.operation = "MULTIPLY"; hw.inputs[1].default_value = 0.48; L(pw.outputs[0], hw.inputs[0])
    dv = n.new("ShaderNodeMath"); dv.operation = "SUBTRACT"; dv.inputs[1].default_value = 0.5; L(sep.outputs["Y"], dv.inputs[0])
    ab = n.new("ShaderNodeMath"); ab.operation = "ABSOLUTE"; L(dv.outputs[0], ab.inputs[0])
    inside = n.new("ShaderNodeMath"); inside.operation = "LESS_THAN"
    L(ab.outputs[0], inside.inputs[0]); L(hw.outputs[0], inside.inputs[1])
    # per-leaf colour: mostly greens, a few sun-yellowed
    oi = n.new("ShaderNodeObjectInfo")
    ramp = n.new("ShaderNodeValToRGB")
    els = ramp.color_ramp.elements
    els[0].color = (0.035, 0.11, 0.02, 1)
    els[1].color = (0.2, 0.32, 0.05, 1)
    els[1].position = 0.85
    e3 = els.new(0.97)
    e3.color = (0.55, 0.42, 0.08, 1)
    L(oi.outputs["Random"], ramp.inputs["Fac"])
    L(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.55
    trans = n.new("ShaderNodeBsdfTranslucent")
    bright = n.new("ShaderNodeMix"); bright.data_type = "RGBA"; bright.blend_type = "MULTIPLY"
    bright.inputs[0].default_value = 1.0; bright.inputs[7].default_value = (1.6, 1.5, 0.8, 1)
    L(ramp.outputs["Color"], bright.inputs[6]); L(bright.outputs[2], trans.inputs["Color"])
    mix_lt = n.new("ShaderNodeMixShader"); mix_lt.inputs[0].default_value = 0.4
    L(bsdf.outputs[0], mix_lt.inputs[1]); L(trans.outputs[0], mix_lt.inputs[2])
    transp = n.new("ShaderNodeBsdfTransparent")
    cut = n.new("ShaderNodeMixShader")
    L(inside.outputs[0], cut.inputs[0]); L(transp.outputs[0], cut.inputs[1]); L(mix_lt.outputs[0], cut.inputs[2])
    L(cut.outputs[0], n["Material Output"].inputs["Surface"])
    return m


def _leaf_cluster(material, leaves=14, spread=0.7, size=0.5):
    """A small spray of leaf quads (UV 0..1 along each leaf) used as one instance."""
    verts, faces, uvs = [], [], []
    for k in range(leaves):
        base = Vector((random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(-0.6, 0.6))) * spread
        d = Vector((random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(-0.3, 0.7))).normalized()
        side = _rand_perp(d) * size * 0.32
        tip = base + d * size
        i = len(verts)
        verts += [base - side, base + side, tip + side, tip - side]
        faces.append((i, i + 1, i + 2, i + 3))
        uvs += [(0, 0), (0, 1), (1, 1), (1, 0)]
    me = bpy.data.meshes.new("LeafCluster")
    me.from_pydata([tuple(v) for v in verts], [], faces)
    uvl = me.uv_layers.new(name="UVMap")
    for li, loop in enumerate(me.loops):
        uvl.data[li].uv = uvs[loop.vertex_index]
    me.materials.append(material)
    return me


def _instance_on_vertices(name, points, instance_obj, collection, scale=(0.7, 1.3)):
    me = bpy.data.meshes.new(name + "Points")
    me.from_pydata([tuple(p) for p in points], [], [])
    holder = bpy.data.objects.new(name, me)
    collection.objects.link(holder)
    g = bpy.data.node_groups.new(name, "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = g.nodes, g.links.new
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    m2p = N.new("GeometryNodeMeshToPoints")
    inst = N.new("GeometryNodeInstanceOnPoints")
    info = N.new("GeometryNodeObjectInfo")
    info.inputs["Object"].default_value = instance_obj
    rot = N.new("FunctionNodeRandomValue"); rot.data_type = "FLOAT_VECTOR"
    rot.inputs["Max"].default_value = (math.tau, math.tau, math.tau)
    scl = N.new("FunctionNodeRandomValue"); scl.data_type = "FLOAT"
    scl.inputs[2].default_value, scl.inputs[3].default_value = scale
    L(gi.outputs[0], m2p.inputs[0]); L(m2p.outputs[0], inst.inputs["Points"])
    L(info.outputs["Geometry"], inst.inputs["Instance"])
    L(rot.outputs["Value"], inst.inputs["Rotation"]); L(scl.outputs[1], inst.inputs["Scale"])
    L(inst.outputs[0], go.inputs[0])
    holder.modifiers.new(name, "NODES").node_group = g
    return holder


# ------------------------------------------------------------------ oak
def grow_oak_crown(top, trunk_radius, bark, collection, swing_branch=None, seed=1):
    random.seed(seed)
    cu = bpy.data.curves.new("OakBranches", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = 1.0
    cu.bevel_resolution = 3
    cu.resolution_u = 6
    cu.use_fill_caps = True
    leaf_pts = []

    def add_spline(pts, radii):
        sp = cu.splines.new("BEZIER")
        sp.bezier_points.add(len(pts) - 1)
        for bp, p, r in zip(sp.bezier_points, pts, radii):
            bp.co = p
            bp.radius = r
            bp.handle_left_type = bp.handle_right_type = "AUTO"

    def grow(start, direction, length, radius, depth):
        pts, radii = [start.copy()], [radius]
        d = direction.normalized()
        p = start.copy()
        steps = 4
        for k in range(1, steps + 1):
            d = (d + _rand_perp(d) * 0.35 + Vector((0, 0, 0.12 if depth < 2 else -0.05))).normalized()
            p = p + d * length / steps
            pts.append(p.copy())
            radii.append(radius * (1 - 0.62 * k / steps))
        add_spline(pts, radii)
        if depth >= 2:
            for _ in range(24):
                q, _r = _sample(pts, radii, random.uniform(0.25, 1.0))
                leaf_pts.append(q + Vector((random.uniform(-1, 1), random.uniform(-1, 1),
                                            random.uniform(-0.5, 1))) * 0.9)
            return
        for _ in range((5, 4)[depth]):
            t = random.uniform(0.3, 0.95)
            q, r = _sample(pts, radii, t)
            seg_dir = (pts[min(int(t * steps) + 1, steps)] - pts[int(t * steps)]).normalized()
            nd = (seg_dir + _rand_perp(seg_dir) * random.uniform(0.7, 1.3)).normalized()
            grow(q, nd, length * random.uniform(0.45, 0.6), r * 0.7, depth + 1)

    # main limbs radiating from the top of the trunk
    limbs = 7
    for k in range(limbs):
        a = k * math.tau / limbs + random.uniform(-0.3, 0.3)
        d = Vector((math.cos(a), math.sin(a), random.uniform(0.15, 0.6)))
        start = top + Vector((0, 0, random.uniform(-2.5, 0.5)))
        grow(start, d, random.uniform(8.5, 12.0), trunk_radius * 0.72, 0)
    grow(top, Vector((0, 0, 1)), 6.0, trunk_radius * 0.6, 1)       # leader

    # leafy twigs along the swing branch's outer half (keeps the swing itself clear)
    if swing_branch:
        sbp = swing_branch.data.splines[0].bezier_points
        sp_pts = [swing_branch.matrix_world @ b.co for b in sbp]
        sp_r = [b.radius for b in sbp]
        for _ in range(6):
            t = random.uniform(0.15, 0.95)
            q, r = _sample(sp_pts, sp_r, t)
            grow(q, Vector((random.uniform(-0.5, 0.5), random.uniform(-1, 1), 1.1)), random.uniform(3.0, 4.5), r * 0.6, 1)

    branches = bpy.data.objects.new("OakBranches", cu)
    cu.materials.append(bark)
    collection.objects.link(branches)

    leaf_mat = _leaf_material()
    cluster = bpy.data.objects.new("OakLeafCluster", _leaf_cluster(leaf_mat))
    collection.objects.link(cluster)
    cluster.hide_render = cluster.hide_viewport = True
    _instance_on_vertices("OakLeaves", leaf_pts, cluster, collection)
    print(f"oak: {len(cu.splines)} branches, {len(leaf_pts)} leaf clusters")
    return branches


# ------------------------------------------------------------------ conifers
def _needle_material():
    m = bpy.data.materials.get("Needles")
    if m:
        return m
    m = bpy.data.materials.new("Needles")
    m.use_nodes = True
    m.surface_render_method = "DITHERED"
    m.use_backface_culling = False
    n, L = m.node_tree.nodes, m.node_tree.links.new
    bsdf = n["Principled BSDF"]
    uv = n.new("ShaderNodeUVMap")
    sep = n.new("ShaderNodeSeparateXYZ"); L(uv.outputs[0], sep.inputs[0])
    mp = n.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (26, 7, 1)
    L(uv.outputs[0], mp.inputs["Vector"])
    nz = n.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 1.0; nz.inputs["Detail"].default_value = 3
    L(mp.outputs[0], nz.inputs["Vector"])
    # card outline narrows toward the tip
    taper = n.new("ShaderNodeMath"); taper.operation = "MULTIPLY_ADD"
    taper.inputs[1].default_value = -0.38; taper.inputs[2].default_value = 0.5
    L(sep.outputs["X"], taper.inputs[0])
    dv = n.new("ShaderNodeMath"); dv.operation = "SUBTRACT"; dv.inputs[1].default_value = 0.5; L(sep.outputs["Y"], dv.inputs[0])
    ab = n.new("ShaderNodeMath"); ab.operation = "ABSOLUTE"; L(dv.outputs[0], ab.inputs[0])
    edge = n.new("ShaderNodeMath"); edge.operation = "SUBTRACT"
    L(taper.outputs[0], edge.inputs[0]); L(ab.outputs[0], edge.inputs[1])
    ragged = n.new("ShaderNodeMath"); ragged.operation = "MULTIPLY_ADD"; ragged.inputs[1].default_value = 0.35
    L(nz.outputs["Fac"], ragged.inputs[0]); L(edge.outputs[0], ragged.inputs[2])
    keep = n.new("ShaderNodeMath"); keep.operation = "GREATER_THAN"; keep.inputs[1].default_value = 0.2
    L(ragged.outputs[0], keep.inputs[0])
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.015, 0.045, 0.02, 1)
    ramp.color_ramp.elements[1].color = (0.07, 0.15, 0.05, 1)
    L(nz.outputs["Fac"], ramp.inputs["Fac"])
    L(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.7
    trans = n.new("ShaderNodeBsdfTranslucent"); trans.inputs["Color"].default_value = (0.12, 0.2, 0.05, 1)
    mlt = n.new("ShaderNodeMixShader"); mlt.inputs[0].default_value = 0.25
    L(bsdf.outputs[0], mlt.inputs[1]); L(trans.outputs[0], mlt.inputs[2])
    transp = n.new("ShaderNodeBsdfTransparent")
    cut = n.new("ShaderNodeMixShader")
    L(keep.outputs[0], cut.inputs[0]); L(transp.outputs[0], cut.inputs[1]); L(mlt.outputs[0], cut.inputs[2])
    L(cut.outputs[0], n["Material Output"].inputs["Surface"])
    return m


def _conifer_mesh(name, needles, bark):
    """Height-1 conifer: tapered trunk + whorls of drooping crossed needle cards."""
    verts, faces, uvs, mats = [], [], [], []

    def quad(a, b, c, d, uv4, mi):
        i = len(verts)
        verts.extend([a, b, c, d])
        faces.append((i, i + 1, i + 2, i + 3))
        uvs.extend(uv4)
        mats.append(mi)

    # trunk: 8-sided tapered tube
    segs = 8
    for k in range(segs):
        a0, a1 = k * math.tau / segs, (k + 1) * math.tau / segs
        r0, r1 = 0.022, 0.004
        p = lambda a, r, z: Vector((math.cos(a) * r, math.sin(a) * r, z))
        quad(p(a0, r0, 0), p(a1, r0, 0), p(a1, r1, 1.0), p(a0, r1, 1.0), [(0, 0), (1, 0), (1, 1), (0, 1)], 1)

    whorls = 22
    for w in range(whorls):
        h = 0.18 + 0.8 * w / whorls + random.uniform(-0.01, 0.01)
        rel = (h - 0.18) / 0.82
        length = 0.04 + 0.26 * (1 - rel) ** 0.9
        count = random.randint(5, 7)
        for k in range(count):
            a = k * math.tau / count + random.uniform(-0.3, 0.3) + w * 0.7
            out = Vector((math.cos(a), math.sin(a), 0))
            droop = random.uniform(0.25, 0.5)
            pts = []
            for s in range(5):
                f = s / 4
                pts.append(Vector((0, 0, h)) + out * length * f + Vector((0, 0, -droop * length * f * f + 0.04 * f)))
            width = length * 0.55
            side = out.cross(Vector((0, 0, 1))).normalized()
            for card in (side, (side * 0.3 + Vector((0, 0, 1))).normalized()):
                for s in range(4):
                    u0, u1 = s / 4, (s + 1) / 4
                    w0, w1 = width * (1 - 0.6 * u0), width * (1 - 0.6 * u1)
                    quad(pts[s] - card * w0 / 2, pts[s] + card * w0 / 2, pts[s + 1] + card * w1 / 2,
                         pts[s + 1] - card * w1 / 2, [(u0, 0), (u0, 1), (u1, 1), (u1, 0)], 0)
    # pointed top
    for k in range(3):
        a = k * math.pi / 3
        side = Vector((math.cos(a), math.sin(a), 0)) * 0.035
        quad(Vector((0, 0, 0.93)) - side, Vector((0, 0, 0.93)) + side, Vector((0, 0, 1.04)) + side * 0.2,
             Vector((0, 0, 1.04)) - side * 0.2, [(0, 0), (0, 1), (1, 1), (1, 0)], 0)

    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    uvl = me.uv_layers.new(name="UVMap")
    for li, loop in enumerate(me.loops):
        uvl.data[li].uv = uvs[loop.vertex_index]
    me.materials.append(needles)
    me.materials.append(bark)
    for poly, mi in zip(me.polygons, mats):
        poly.material_index = mi
    return me


def make_conifers(spots, ground_z, collection, seed=1, variants=4):
    """spots: list of (x, y, height)."""
    random.seed(seed)
    needles = _needle_material()
    bark = bpy.data.materials.get("PineBark") or bpy.data.materials.new("PineBark")
    meshes = [_conifer_mesh(f"Conifer{v}", needles, bark) for v in range(variants)]
    for i, (x, y, hgt) in enumerate(spots):
        o = bpy.data.objects.new(f"Conifer{i}", random.choice(meshes))
        o.location = (x, y, ground_z - 0.2)
        s = hgt * random.uniform(0.9, 1.1)
        o.scale = (s * random.uniform(0.85, 1.1), s * random.uniform(0.85, 1.1), s)
        o.rotation_euler.z = random.uniform(0, math.tau)
        collection.objects.link(o)
    print(f"conifers: {len(spots)} trees from {variants} variants")
