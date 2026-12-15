"""
Props: things characters hold. Swords first, but anything with a grip works the same way.

A prop's local frame: origin = where the main hand grips it, +Y = out of the fist (the blade),
-Z = the cutting edge (the way the knuckles point), +X = the flat of the blade.

    katana = pr.prop("Katana", "katana", glow=pr.tint["G"])
    katana.hold(1, G, "R")                  # in Kindred's right hand from frame 1
    G.K(b(4), "in", Rg=V((0, 0.3, 1)), Rgk=1, twoh=1)    # point the blade up, both hands on the hilt
    katana.drop(b(20), b(20) + 30, at=Vector((2, 1, 0)))  # knocked out of her hand, lands on the canvas
    ... pr.finish(END)                      # props are baked from the real hand bones after the bodies

The pose channels that aim a held prop live in core.py: Lg / Rg (grip direction, chest frame), Lgk / Rgk
(weight), Lgr / Rgr (roll of the hand around the grip, turns the edge) and twoh (two-handed grip).
"""
import math
import random

import bpy
from mathutils import Matrix, Quaternion, Vector

SIDE = {"L": "Left", "R": "Right"}


# ================================================================ models
def _mat(name, color, metallic=0.0, rough=0.5, emit=None, strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bs = m.node_tree.nodes["Principled BSDF"]
    bs.inputs["Base Color"].default_value = (*color, 1)
    bs.inputs["Metallic"].default_value = metallic
    bs.inputs["Roughness"].default_value = rough
    if emit:
        bs.inputs["Emission Color"].default_value = (*emit, 1)
        bs.inputs["Emission Strength"].default_value = strength
    return m


def _loft(sections, mat_of=None, cap0=True, cap1=True):
    """sections: [(y, [(x, z), ...]), ...] rings with the same point count -> verts, faces, face materials.
    mat_of(i_ring, j_side) -> material slot of the quad between ring i and i+1 starting at point j."""
    verts, faces, mats = [], [], []
    n = len(sections[0][1])
    for y, ring in sections:
        verts += [(x, y, z) for x, z in ring]
    for i in range(len(sections) - 1):
        for j in range(n):
            a, b_ = i * n + j, i * n + (j + 1) % n
            faces.append((a, b_, b_ + n, a + n))
            mats.append(mat_of(i, j) if mat_of else 0)
    if cap0:
        faces.append(tuple(reversed(range(n))))
        mats.append(mat_of(-1, -1) if mat_of else 0)
    if cap1:
        k = (len(sections) - 1) * n
        faces.append(tuple(range(k, k + n)))
        mats.append(mat_of(-1, -1) if mat_of else 0)
    return verts, faces, mats


def _ellipse(rx, rz, n=10, cz=0.0):
    return [(rx * math.cos(2 * math.pi * k / n), cz + rz * math.sin(2 * math.pi * k / n)) for k in range(n)]


def _object(name, parts, materials):
    """parts: [(verts, faces, mats), ...] -> one mesh object with the given material slots."""
    V_, F_, M_ = [], [], []
    for v, f, m in parts:
        o = len(V_)
        V_ += v
        F_ += [tuple(i + o for i in fc) for fc in f]
        M_ += m
    me = bpy.data.meshes.new(name)
    me.from_pydata(V_, [], F_)
    for mt in materials:
        me.materials.append(mt)
    me.polygons.foreach_set("material_index", M_)
    for p in me.polygons:
        p.use_smooth = False
    me.update()
    return bpy.data.objects.new(name, me)


def katana(name="Katana", glow=None, length=3.6):
    """Curved single-edged blade, round guard, long two-handed grip. Returns (object, tip_y, base_y)."""
    steel = _mat(name + "_Steel", (0.62, 0.64, 0.68), 1.0, 0.22)
    edge = _mat(name + "_Edge", (0.95, 0.96, 1.0), 1.0, 0.06, glow, 4.0 if glow else 0.0)
    wrap = _mat(name + "_Wrap", (0.06, 0.04, 0.04), 0.0, 0.85)
    fit = _mat(name + "_Fittings", (0.42, 0.32, 0.12), 1.0, 0.35)
    parts = []
    # grip: two hands (main at 0, the other at -1), cap at the end
    grip = [(y, _ellipse(0.17, 0.22)) for y in (-1.55, -0.5, 0.5)]
    parts.append(_loft(grip, lambda i, j: 2))
    parts.append(_loft([(y, _ellipse(0.2, 0.25)) for y in (-1.72, -1.55)], lambda i, j: 3))
    parts.append(_loft([(y, _ellipse(0.4, 0.48, 16)) for y in (0.5, 0.58)], lambda i, j: 3))       # tsuba
    parts.append(_loft([(y, _ellipse(0.1, 0.2)) for y in (0.58, 0.74)], lambda i, j: 3))           # habaki
    # blade: spine at +Z, edge at -Z, curving back toward the spine near the tip
    y0, y1, secs = 0.74, 0.74 + length, []
    for k in range(13):
        u = k / 12
        y = y0 + (y1 - y0) * u
        w = 0.27 - 0.06 * u
        t = 0.075 - 0.025 * u
        cz = 0.28 * u * u
        if k == 12:                                   # the kissaki: closes to a point near the spine
            w, t, cz = 0.02, 0.008, 0.28 + 0.06
        secs.append((y, [(-t / 2, cz + w / 2), (t / 2, cz + w / 2), (t * 0.42, cz), (0.0, cz - w / 2),
                         (-t * 0.42, cz)]))
    parts.append(_loft(secs, lambda i, j: 1 if j in (2, 3) else 0, cap0=True, cap1=True))
    o = _object(name, parts, [steel, edge, wrap, fit])
    return o, y1, y0


def greatsword(name="Greatsword", glow=None, length=4.0):
    """Straight double-edged broad blade, bar crossguard, long grip. Returns (object, tip_y, base_y)."""
    steel = _mat(name + "_Steel", (0.55, 0.56, 0.6), 1.0, 0.28)
    edge = _mat(name + "_Edge", (0.92, 0.93, 0.98), 1.0, 0.08, glow, 4.0 if glow else 0.0)
    grip = _mat(name + "_Grip", (0.16, 0.08, 0.05), 0.0, 0.7)
    fit = _mat(name + "_Fittings", (0.18, 0.18, 0.2), 1.0, 0.3)
    parts = [_loft([(y, _ellipse(0.14, 0.16)) for y in (-1.55, 0.5)], lambda i, j: 2),
             _loft([(y, _ellipse(0.24, 0.24, 8)) for y in (-1.85, -1.72, -1.55)], lambda i, j: 3)]
    parts.append(_loft([(0.5, [(-0.16, -0.8), (0.16, -0.8), (0.16, 0.8), (-0.16, 0.8)]),
                        (0.72, [(-0.16, -0.8), (0.16, -0.8), (0.16, 0.8), (-0.16, 0.8)])], lambda i, j: 3))
    y0, y1, secs = 0.72, 0.72 + length, []
    for k in range(9):
        u = k / 8
        y = y0 + (y1 - y0) * u
        w = 0.56 - 0.14 * u
        t = 0.13 - 0.03 * u
        if k == 8:
            w, t = 0.02, 0.01
        secs.append((y, [(0.0, w / 2), (t * 0.4, w * 0.3), (t / 2, 0.0), (t * 0.4, -w * 0.3), (0.0, -w / 2),
                         (-t * 0.4, -w * 0.3), (-t / 2, 0.0), (-t * 0.4, w * 0.3)]))
    parts.append(_loft(secs, lambda i, j: 1 if j in (0, 3, 4, 7) else 0))
    o = _object(name, parts, [steel, edge, grip, fit])
    return o, y1, y0


MODELS = {"katana": katana, "greatsword": greatsword}


# ---------------------------------------------------------------- high-detail swords (fight B and later)
def _sweep(path, sec, mat, closed=False):
    """Sweep a cross-section along a 3D path. path: [(Vector point, rx, rz)], the path lies in the prop's
    Y/Z plane (so the section's first axis is +X, the flat of the blade). sec(rx, rz) -> [(a, b), ...]."""
    verts, faces, mats = [], [], []
    n = None
    for i, (c, rx, rz) in enumerate(path):
        a = path[min(i + 1, len(path) - 1)][0] - path[max(i - 1, 0)][0]
        a = a.normalized() if a.length > 1e-6 else Vector((0, 1, 0))
        ax = Vector((1, 0, 0))
        nz = a.cross(ax).normalized()
        ring = sec(rx, rz)
        n = len(ring)
        verts += [tuple(c + ax * u + nz * v) for u, v in ring]
    for i in range(len(path) - 1):
        for j in range(n):
            a_, b_ = i * n + j, i * n + (j + 1) % n
            faces.append((a_, b_, b_ + n, a_ + n))
            mats.append(mat)
    if not closed:
        faces.append(tuple(reversed(range(n))))
        k = (len(path) - 1) * n
        faces.append(tuple(range(k, k + n)))
        mats += [mat, mat]
    return verts, faces, mats


def _tube_helix(y0, y1, rx, rz, turns, r, mat, phase=0.0, seg=160, hand=1):
    """A thin round wire wound round an elliptical grip."""
    verts, faces, mats = [], [], []
    m = 6
    prev = None
    for i in range(seg + 1):
        u = i / seg
        a = phase + hand * 2 * math.pi * turns * u
        c = Vector((math.cos(a) * rx, y0 + (y1 - y0) * u, math.sin(a) * rz))
        out = Vector((math.cos(a), 0, math.sin(a)))
        tan = Vector((-math.sin(a) * rx * hand * 2 * math.pi * turns, (y1 - y0), math.cos(a) * rz * hand * 2 * math.pi * turns)).normalized()
        b = tan.cross(out).normalized()
        for k in range(m):
            th = 2 * math.pi * k / m
            verts.append(tuple(c + out * (r * math.cos(th)) + b * (r * math.sin(th))))
    for i in range(seg):
        for k in range(m):
            a_, b_ = i * m + k, i * m + (k + 1) % m
            faces.append((a_, b_, b_ + m, a_ + m))
            mats.append(mat)
    return verts, faces, mats


def _ribbon_helix(y0, y1, rx, rz, turns, width, mat, phase=0.0, seg=140, hand=1, lift=0.014):
    """A flat ribbon wound round an elliptical grip (the crossing wraps of a katana handle)."""
    verts, faces, mats = [], [], []
    for i in range(seg + 1):
        u = i / seg
        a = phase + hand * 2 * math.pi * turns * u
        y = y0 + (y1 - y0) * u
        for dy in (-width / 2, width / 2):
            verts.append(((rx + lift) * math.cos(a), y + dy, (rz + lift) * math.sin(a)))
    for i in range(seg):
        faces.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
        mats.append(mat)
    return verts, faces, mats


def _gem(c, r, mat, n=8):
    """A small faceted gem (octahedral bipyramid) centred at c."""
    verts = [tuple(c + Vector((0, r * 1.25, 0))), tuple(c + Vector((0, -r * 1.25, 0)))]
    for k in range(n):
        a = 2 * math.pi * k / n
        verts.append(tuple(c + Vector((math.cos(a) * r, 0, math.sin(a) * r))))
    faces, mats = [], []
    for k in range(n):
        a_, b_ = 2 + k, 2 + (k + 1) % n
        faces += [(0, b_, a_), (1, a_, b_)]
        mats += [mat, mat]
    return verts, faces, mats


def _finish_hq(o):
    """Smooth the rounded parts, keep the blade's ground facets crisp."""
    me = o.data
    for p in me.polygons:
        p.use_smooth = True
    try:
        me.set_sharp_from_angle(angle=math.radians(32))
    except Exception:
        pass
    me.update()
    return o


def katana_hq(name="Katana", glow=None, length=3.6):
    """Studio-detail katana: shinogi-zukuri blade with a ridge line and a polished hamon edge, a kissaki that sweeps
    up to the spine, brass habaki, seppa washers, a rimmed tsuba, crossing silk wraps over ray skin, menuki and a
    kashira cap. Same prop frame and slot order as katana() (0 steel, 1 edge) so auras restyle it."""
    steel = _mat(name + "_Steel", (0.56, 0.58, 0.62), 1.0, 0.16)
    edge = _mat(name + "_Edge", (0.93, 0.95, 1.0), 1.0, 0.05, glow, 4.0 if glow else 0.0)
    wrap = _mat(name + "_Wrap", (0.05, 0.035, 0.04), 0.0, 0.7)
    fit = _mat(name + "_Fittings", (0.55, 0.42, 0.16), 1.0, 0.28)
    same = _mat(name + "_Same", (0.78, 0.76, 0.7), 0.0, 0.55)
    lacq = _mat(name + "_Lacquer", (0.03, 0.025, 0.03), 0.3, 0.25)
    parts = []
    # ---- tsuka (handle): ray skin core, two crossing silk wraps, menuki, kashira
    gy0, gy1 = -1.55, 0.46
    parts.append(_loft([(y, _ellipse(0.165, 0.215, 16)) for y in (gy0, gy0 + 0.3, gy1 - 0.3, gy1)], lambda i, j: 4))
    turns = (gy1 - gy0) / 0.36
    for hnd, ph in ((1, 0.0), (-1, math.pi)):
        parts.append(_ribbon_helix(gy0 + 0.06, gy1 - 0.05, 0.165, 0.215, turns, 0.085, 2, phase=ph, hand=hnd))
    for sz in (1, -1):
        parts.append(_gem(Vector((0.0, -0.45, sz * 0.24)), 0.06, 3, n=6))                       # menuki
    parts.append(_loft([(-1.74, _ellipse(0.15, 0.2, 16)), (-1.7, _ellipse(0.2, 0.25, 16)),
                        (-1.58, _ellipse(0.2, 0.25, 16)), (gy0, _ellipse(0.175, 0.225, 16))], lambda i, j: 3))
    parts.append(_loft([(y, _ellipse(r * 0.19, r * 0.24, 16)) for y, r in ((gy1, 1.0), (gy1 + 0.04, 1.05))],
                       lambda i, j: 3))                                                          # fuchi collar
    # ---- seppa + tsuba (rimmed, lacquered centre) + seppa
    parts.append(_loft([(y, _ellipse(0.23, 0.29, 20)) for y in (0.5, 0.52)], lambda i, j: 3))
    parts.append(_loft([(0.52, _ellipse(0.4, 0.48, 32)), (0.53, _ellipse(0.43, 0.51, 32)),
                        (0.585, _ellipse(0.43, 0.51, 32)), (0.595, _ellipse(0.4, 0.48, 32))], lambda i, j: 3))
    for y in (0.515, 0.6):
        parts.append(_loft([(y, _ellipse(0.34, 0.42, 32)), (y + 0.006, _ellipse(0.34, 0.42, 32))],
                           lambda i, j: 5))
    parts.append(_loft([(y, _ellipse(0.23, 0.29, 20)) for y in (0.595, 0.615)], lambda i, j: 3))
    # ---- habaki (brass collar)
    parts.append(_loft([(0.615, _ellipse(0.075, 0.2, 12, 0.02)), (0.7, _ellipse(0.065, 0.19, 12, 0.03)),
                        (0.78, _ellipse(0.055, 0.175, 12, 0.04))], lambda i, j: 3))
    # ---- blade: spine ridge (mune), shinogi ridges, polished edge; curves back toward the spine at the tip
    y0, y1 = 0.74, 0.74 + length
    secs = []
    K = 44
    for k in range(K + 1):
        u = k / K
        y = y0 + (y1 - y0) * u
        w = 0.27 - 0.06 * u
        t = 0.078 - 0.03 * u
        spine = 0.28 * u * u + w / 2 + 0.01                  # sori: the whole blade bows back toward the spine
        if u > 0.88:                                         # kissaki: the edge sweeps up to meet the spine
            v = (u - 0.88) / 0.12
            w = w * math.sqrt(max(0.0, 1 - v * v)) + 0.004
            t = t * (1 - 0.85 * v) + 0.004
        edge_z = spine - w
        ridge = spine - 0.3 * w
        secs.append((y, [(0.0, spine + 0.012), (t * 0.32, spine), (t * 0.5, ridge), (0.0, edge_z),
                         (-t * 0.5, ridge), (-t * 0.32, spine)]))
    parts.append(_loft(secs, lambda i, j: 1 if j in (2, 3) else 0))
    o = _object(name, parts, [steel, edge, wrap, fit, same, lacq])
    return _finish_hq(o), y1, y0


def longsword_hq(name="Longsword", glow=None, length=3.4):
    """Studio-detail straight sword: hollow-ground double edge with a fuller down 70 % of the blade and a sharpened
    point, a ricasso, curved quillons with gem finials, a gem set in the guard, a leather grip with riser rings and a
    crossed gold wire, and a faceted wheel pommel with a gem. Slots: 0 steel, 1 edge, 2 grip, 3 fittings, 4 gem."""
    steel = _mat(name + "_Steel", (0.5, 0.52, 0.57), 1.0, 0.18)
    edge = _mat(name + "_Edge", (0.92, 0.94, 0.99), 1.0, 0.05, glow, 4.0 if glow else 0.0)
    grip = _mat(name + "_Grip", (0.07, 0.045, 0.06), 0.0, 0.62)
    fit = _mat(name + "_Fittings", (0.2, 0.19, 0.23), 1.0, 0.22)
    gem = _mat(name + "_Gem", (0.6, 0.35, 1.0), 0.0, 0.05, glow or (0.7, 0.45, 1.0), 6.0)
    parts = []
    # ---- grip: barrel-shaped leather with risers, wire wound both ways
    gy0, gy1 = -1.42, 0.46
    rings = []
    for k in range(13):
        u = k / 12
        y = gy0 + (gy1 - gy0) * u
        r = 1.0 + 0.1 * math.sin(math.pi * u)
        rings.append((y, _ellipse(0.13 * r, 0.155 * r, 16)))
    parts.append(_loft(rings, lambda i, j: 2))
    for k in range(1, 6):
        y = gy0 + (gy1 - gy0) * k / 6
        r = 1.0 + 0.1 * math.sin(math.pi * k / 6)
        parts.append(_loft([(y - 0.02, _ellipse(0.13 * r + 0.012, 0.155 * r + 0.012, 16)),
                            (y + 0.02, _ellipse(0.13 * r + 0.012, 0.155 * r + 0.012, 16))], lambda i, j: 3))
    for hnd in (1, -1):
        parts.append(_tube_helix(gy0 + 0.05, gy1 - 0.05, 0.148, 0.172, 4.5, 0.011, 3, hand=hnd))
    # ---- pommel: faceted wheel with a gem on each face
    oct_ = lambda s: [(s * 0.2 * math.cos(math.pi * (k + 0.5) / 4), s * 0.2 * math.sin(math.pi * (k + 0.5) / 4)) for k in range(8)]
    parts.append(_loft([(-1.44, _ellipse(0.12, 0.14, 16)), (-1.5, oct_(0.8)), (-1.56, oct_(1.15)),
                        (-1.7, oct_(1.15)), (-1.76, oct_(0.8)), (-1.8, oct_(0.4))], lambda i, j: 3))
    for sx in (1, -1):
        parts.append(_gem(Vector((sx * 0.105, -1.63, 0.0)), 0.07, 4, n=8))
    # ---- crossguard: curved quillons sweeping toward the blade, block in the middle with a gem
    path = []
    for k in range(25):
        z = -1.0 + 2.0 * k / 24
        a = abs(z)
        path.append((Vector((0.0, 0.58 + 0.24 * a ** 2.4, z)), 0.075 - 0.025 * a, 0.075 - 0.025 * a))
    parts.append(_sweep(path, lambda rx, rz: _ellipse(rx, rz, 10), 3))
    for sz in (1, -1):
        parts.append(_gem(Vector((0.0, 0.82, sz * 1.04)), 0.075, 4, n=8))
    parts.append(_loft([(0.47, [(-0.12, -0.2), (0.12, -0.2), (0.12, 0.2), (-0.12, 0.2)]),
                        (0.52, [(-0.15, -0.26), (0.15, -0.26), (0.15, 0.26), (-0.15, 0.26)]),
                        (0.66, [(-0.15, -0.26), (0.15, -0.26), (0.15, 0.26), (-0.15, 0.26)]),
                        (0.72, [(-0.1, -0.2), (0.1, -0.2), (0.1, 0.2), (-0.1, 0.2)])], lambda i, j: 3))
    for sx in (1, -1):
        parts.append(_gem(Vector((sx * 0.16, 0.59, 0.0)), 0.075, 4, n=8))
    # ---- blade: ricasso, fuller, hollow-ground bevels, spear point
    y0, y1 = 0.72, 0.72 + length
    secs = []
    K = 36
    for k in range(K + 1):
        u = k / K
        y = y0 + (y1 - y0) * u
        w = 0.5 - 0.12 * u
        t = 0.11 - 0.03 * u
        if u > 0.82:                                          # the point
            v = (u - 0.82) / 0.18
            w = w * (1 - v ** 1.35) + 0.006
            t = t * (1 - 0.8 * v) + 0.004
        fd = t * 0.28 if 0.06 < u < 0.7 else t * 0.5         # fuller depth (flat where there is none)
        bev = 0.3 if u > 0.05 else 0.42                       # ricasso: narrower bevel
        R = [(0.0, w / 2), (t * 0.32, w * bev), (t * 0.5, w * 0.14), (fd, w * 0.07), (fd, -w * 0.07),
             (t * 0.5, -w * 0.14), (t * 0.32, -w * bev), (0.0, -w / 2)]
        L_ = [(-x, z) for x, z in reversed(R[1:-1])]
        secs.append((y, R + L_))
    parts.append(_loft(secs, lambda i, j: 1 if j in (0, 6, 7, 13) else 0))
    o = _object(name, parts, [steel, edge, grip, fit, gem])
    return _finish_hq(o), y1, y0


MODELS.update({"katana_hq": katana_hq, "longsword_hq": longsword_hq})


def load_model(path, name, tip_y, base_y):
    """Use your own model: an object `name` in a .blend file, modelled in the prop frame described at the top."""
    with bpy.data.libraries.load(path) as (src, dst):
        dst.objects = [name]
    return dst.objects[0], tip_y, base_y


# ================================================================ a held / placed prop
class Prop:
    def __init__(self, pr, name, obj, tip_y, base_y):
        self.pr, self.name, self.obj = pr, name, obj
        self.tip, self.base = Vector((0, tip_y, 0)), Vector((0, base_y, 0))
        self.timeline = []          # (frame, "hold", (tag, hand, at)) | (frame, "free", Matrix or None)
        self.vis = []               # (frame, visible)
        self.rec = {}
        col = bpy.data.collections.get("Props") or bpy.data.collections.new("Props")
        if col.name not in pr.scene.collection.children:
            pr.scene.collection.children.link(col)
        col.objects.link(obj)
        obj.rotation_mode = "QUATERNION"

    # ---- authoring
    def hold(self, frame, char, hand="R", at=0.0):
        """From `frame` on, held in char's hand ("L"/"R"), gripped `at` studs along the handle from its origin."""
        self.timeline.append((int(frame), "hold", (char.tag, hand, at)))
        return self

    def place(self, frame, loc, rot=(0.0, 0.0, 0.0)):
        """A free key: the prop sits at loc with rotation (degrees, XYZ Euler) at `frame`."""
        m = Matrix.Translation(Vector(loc)) @ _euler_q(rot).to_matrix().to_4x4()
        self.timeline.append((int(frame), "free", m))
        return self

    def release(self, frame):
        """Let go at `frame`: a free key where the hand had it (add place() keys after this one)."""
        self.timeline.append((int(frame), "free", None))
        return self

    def drop(self, frame, land, at, yaw=0.0, spin=1.0):
        """Knocked loose at `frame`: tumbles and lands flat on the floor at `at` by frame `land`."""
        self.release(frame)
        floor = self.pr.top + 0.09
        mid = (frame + land) // 2
        self._tumble = getattr(self, "_tumble", [])
        self._tumble.append((frame, mid, land, Vector((at[0], at[1], floor)), yaw, spin))
        self.place(land, (at[0], at[1], floor), (0.0, 90.0, yaw))
        return self

    def show(self, frame):
        self.vis.append((int(frame), True))
        return self

    def hide(self, frame):
        self.vis.append((int(frame), False))
        return self

    def visible_at(self, t):
        """Shown at frame t (by the authored show / hide keys; shown if there are none)."""
        cur = True
        for fr, v in sorted(self.vis):
            if fr > t:
                break
            cur = v
        return cur

    def held_by(self, tag, t):
        """Is this prop in tag's hand at frame t (by the authored timeline)?"""
        cur = None
        for fr, kind, data in sorted(self.timeline, key=lambda k: k[0]):
            if fr > t:
                break
            cur = data[0] if kind == "hold" else None
        return cur == tag

    # ---- after baking
    def tip_at(self, t):
        return self.rec["tip"][t]

    def base_at(self, t):
        return self.rec["base"][t]


def _euler_q(rot):
    from mathutils import Euler
    return Euler([math.radians(a) for a in rot], "XYZ").to_quaternion()


# ================================================================ pipeline stages
def bake(pr):
    """Every frame: put each prop where its holder's hand bone really is (after squash, separation...),
    or where its free keys say. Records blade tip / base positions for the effects."""
    if not pr.props:
        return
    scene, N = pr.scene, pr.N
    need = {(tag, hand) for p in pr.props for _, kind, d in p.timeline if kind == "hold" for tag, hand in [d[:2]]}
    hands = {k: [None] * (N + 2) for k in need}
    rest_inv = {}
    for tag, hand in need:
        rig = pr[tag].rig
        bone = rig.data.bones[SIDE[hand] + "Hand"]
        rest_inv[(tag, hand)] = (bone.matrix_local.to_3x3().inverted(), bone.length)
    for t in range(1, N + 1):
        scene.frame_set(t)
        for (tag, hand) in need:
            rig = pr[tag].rig
            Wb = rig.matrix_world @ rig.pose.bones[SIDE[hand] + "Hand"].matrix
            ri, ln = rest_inv[(tag, hand)]
            R = Wb.to_3x3().normalized() @ ri                # the canonical hand frame (+Y out of the fist)
            hands[(tag, hand)][t] = (Wb @ Vector((0, ln * 0.5, 0)), R)
    scene.frame_set(1)

    for p in pr.props:
        tl = sorted(p.timeline, key=lambda e: e[0])
        if not tl:
            tl = [(1, "free", p.obj.matrix_world.copy())]
        mats = [None] * (N + 2)

        def held(t, d):
            tag, hand, at = d
            pos, R = hands[(tag, hand)][t]
            return Matrix.Translation(pos - R @ Vector((0, at, 0))) @ R.to_4x4()

        # resolve "where the hand had it" free keys
        keys = []
        for i, (fr, kind, d) in enumerate(tl):
            if kind == "free" and d is None:
                prev = [e for e in tl[:i] if e[1] == "hold"]
                d = held(max(1, min(N, fr)), prev[-1][2]) if prev else p.obj.matrix_world.copy()
            keys.append((fr, kind, d))
        for t in range(1, N + 1):
            i = max([k for k, e in enumerate(keys) if e[0] <= t], default=0)
            fr, kind, d = keys[i]
            if kind == "hold":
                m = held(t, d)
                tip = m @ p.tip
                grip = hands[(d[0], d[1])][t][0]
                lo = pr.top + 0.08
                if tip.z < lo and grip.z > lo + 0.2:        # the wrist turns the blade up just enough to clear the floor
                    v = tip - grip
                    L = v.length
                    hz = Vector((v.x, v.y, 0))
                    hz = hz.normalized() if hz.length > 1e-4 else Vector((1, 0, 0))
                    sz = max(-1.0, (lo - grip.z) / L)
                    v2 = hz * (1 - sz * sz) ** 0.5 * L + Vector((0, 0, sz * L))
                    q = v.rotation_difference(v2).to_matrix().to_4x4()
                    m = Matrix.Translation(grip) @ q @ Matrix.Translation(-grip) @ m
                mats[t] = m
                continue
            nxt = keys[i + 1] if i + 1 < len(keys) else None
            if nxt and nxt[1] == "free" and t >= fr:
                u = (t - fr) / max(1, nxt[0] - fr)
                mats[t] = _tumble_at(p, t, d, nxt[2], fr, nxt[0], u)
            else:
                mats[t] = d.copy()
        mats[0], mats[N + 1] = mats[1], mats[N]
        p.rec = {"mat": mats, "tip": [m @ p.tip for m in mats], "base": [m @ p.base for m in mats]}
        under = [t for t in range(1, N + 1) if min(p.rec["tip"][t].z, p.rec["base"][t].z) < pr.top - 0.05]
        if under:
            print(f"  WARNING {p.name}: blade under the floor on {len(under)} frames, e.g. {_ranges(under)}")
        _bake_object(p.obj, mats, N)
        if p.vis:
            for fr, on in sorted(p.vis):
                p.obj.hide_render = p.obj.hide_viewport = not on
                p.obj.keyframe_insert("hide_render", frame=fr)
                p.obj.keyframe_insert("hide_viewport", frame=fr)
            _constant(p.obj, ("hide_render", "hide_viewport"))
    _contacts(pr)
    print("props:", ", ".join(f"{p.name} ({len(p.timeline)} keys)" for p in pr.props))


def _ranges(fr):
    out, s = [], fr[0]
    for a, b in zip(fr, fr[1:] + [None]):
        if b != a + 1:
            out.append(f"{s}-{a}" if a > s else f"{a}")
            if b is not None:
                s = b
    return ", ".join(out[:6])


def _seg_closest(a0, a1, b0, b1):
    """Closest points between segments a0-a1 and b0-b1."""
    from mathutils.geometry import intersect_line_line
    r = intersect_line_line(a0, a1, b0, b1)
    if r is None:
        return a0, b0

    def clamp_on(p, s0, s1):
        d = s1 - s0
        u = max(0.0, min(1.0, (p - s0).dot(d) / max(d.length_squared, 1e-9)))
        return s0 + d * u
    pa = clamp_on(r[0], a0, a1)
    pb = clamp_on(pa, b0, b1)
    return clamp_on(pb, a0, a1), pb


def _contacts(pr):
    """Snap blade events to where the steel really is: clashes to the closest point between the two blades,
    blade hits to the point of the blade nearest the target. Warns when blades that should meet don't."""
    byname = {p.name: p for p in pr.props}
    for e in pr.events:
        hand = e.get("hand", "")
        if not hand.startswith("blade:") or hand[6:] not in byname or "delayed" in e.get("tags", []):
            continue
        p, t = byname[hand[6:]], max(1, min(pr.N, e["frame"]))
        a0, a1 = p.rec["base"][t], p.rec["tip"][t]
        others = [q for q in pr.props if q is not p and not q.held_by(e["attacker"], t)  # never your own 2nd blade
                  and q.visible_at(t)]                                                    # nor a hidden one
        if e["kind"] == "bladeclash" and "spin" in e.get("tags", []):     # struck a spinning-blade disc
            q = next(iter(others), None)
            if q:
                d = a1 - a0
                hub = q.rec["base"][t]
                u = max(0.0, min(1.0, (hub - a0).dot(d) / max(d.length_squared, 1e-9)))
                e["pos"] = a0 + d * u
            continue
        if e["kind"] == "bladeclash":
            best = None
            for q in others:
                ca, cb = _seg_closest(a0, a1, q.rec["base"][t], q.rec["tip"][t])
                if best is None or (ca - cb).length < best[0]:
                    best = ((ca - cb).length, (ca + cb) / 2)
            if best:
                if best[0] > 0.45:
                    print(f"  WARNING clash at frame {t}: the blades are {best[0]:.2f} studs apart")
                e["pos"] = best[1]
        elif e["kind"] not in ("miss", "slowmiss"):
            d = a1 - a0
            u = max(0.0, min(1.0, (e["pos"] - a0).dot(d) / max(d.length_squared, 1e-9)))
            c = a0 + d * u
            if (c - e["pos"]).length > 0.8:
                print(f"  WARNING blade hit at frame {t}: the blade passes {(c - e['pos']).length:.2f} studs from the target")
            e["pos"] = c


def _tumble_at(p, t, m0, m1, f0, f1, u):
    """Between two free keys: ease across; if this stretch is a drop, arc up a little and spin on the way
    (lifted so no part of it dips under the floor)."""
    m = _tumble_raw(p, m0, m1, f0, f1, u)
    floor = p.pr.top + 0.05
    low = min((m @ Vector((0, y, z))).z for y in (p.base.y - 2.6, 0.0, p.tip.y) for z in (-0.3, 0.3))
    if low < floor:
        m = Matrix.Translation((0, 0, floor - low)) @ m
    return m


def _tumble_raw(p, m0, m1, f0, f1, u):
    l0, q0, _ = m0.decompose()
    l1, q1, _ = m1.decompose()
    for a, mid, b, at, yaw, spin in getattr(p, "_tumble", []):
        if a == f0 and b == f1:
            w = u * u * (3 - 2 * u)
            loc = l0.lerp(l1, u) + Vector((0, 0, 1.4 * math.sin(math.pi * u) * (1 - u)))
            q = q0.slerp(q1, w) @ Quaternion((1, 0, 0), math.radians(360 * round(spin) * w))   # whole turns
            return Matrix.Translation(loc) @ q.to_matrix().to_4x4()
    w = u * u * (3 - 2 * u)
    return Matrix.Translation(l0.lerp(l1, w)) @ q0.slerp(q1, w).to_matrix().to_4x4()


def _bake_object(o, mats, N):
    import numpy as np
    o.animation_data_create()
    act = bpy.data.actions.new(o.name + "Act")
    o.animation_data.action = act
    frames = np.arange(1, N + 1, dtype=np.float32)
    loc = np.zeros((N, 3), dtype=np.float32)
    rot = np.zeros((N, 4), dtype=np.float32)
    prev = None
    for t in range(1, N + 1):
        l, q, _ = mats[t].decompose()
        if prev is not None and prev.dot(q) < 0:
            q.negate()
        prev = q
        loc[t - 1], rot[t - 1] = l, (q.w, q.x, q.y, q.z)
    for path, arr in (("location", loc), ("rotation_quaternion", rot)):
        for k in range(arr.shape[1]):
            fc = act.fcurves.new(path, index=k, action_group="Prop")
            fc.keyframe_points.add(N)
            co = np.empty(N * 2, dtype=np.float32)
            co[0::2] = frames
            co[1::2] = arr[:, k]
            fc.keyframe_points.foreach_set("co", co)
            fc.keyframe_points.foreach_set("interpolation", [1] * N)
            fc.update()


def _constant(o, paths):
    for fc in o.animation_data.action.fcurves:
        if fc.data_path in paths:
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"


def effects(pr):
    """Blade trails on every swing that hit, was blocked or missed, sparks where blades meet."""
    if not pr.props:
        return
    k = pr.fxkit
    byname = {p.name: p for p in pr.props}
    n0 = len(k.fx.objects)
    for e in pr.events:
        hand = e.get("hand", "")
        if hand.startswith("blade:") and hand[6:] in byname and "delayed" not in e.get("tags", []):
            p = byname[hand[6:]]
            col = pr.tint[e["attacker"]]
            back = e.get("back", 7)
            if getattr(pr, "smear", "ribbon") != "crescent":       # crescents are drawn by sword_fx instead
                blade_trail(pr, p, e["frame"], e["hs"], col, back=back, width=e.get("trail_w", 0.8))
            if e["kind"] in ("face", "body", "big", "launch", "ko"):
                k.sparks(e["pos"], e["dir"] * 0.5 + e["thru"] * 0.5, e["frame"], 6, 0.6, 2.4, col=col, hold=e["hs"])
        if e["kind"] == "bladeclash":
            t, pos, d = e["frame"], e["pos"], e["dir"]
            k.burst(pos, t, 0.9 + 0.3 * e["power"], life=6 + e["hs"])
            k.ring(pos, d, t, 1.6 + 0.6 * e["power"], life=12 + e["hs"])
            up = Vector((0, 0, 1))
            for i in range(int(14 + 8 * e["power"])):         # a fan of hot sparks off the blades
                a_ = random.uniform(-1.3, 1.3)
                dd = (up * math.cos(a_) + d.cross(up).normalized() * math.sin(a_)) * 0.8 + d * random.uniform(-0.4, 0.4)
                k.sparks(pos, dd, t, 1, 0.1, random.uniform(2.6, 4.6), col=(1.0, 0.75, 0.35), hold=e["hs"], life=14)
    for p, f0, f1, tag in pr.blade_trails:                       # explicit swings (feints, flourishes)
        blade_trail(pr, p, f1, 0, pr.tint[tag], back=f1 - f0)
    print("prop effects:", len(k.fx.objects) - n0, "objects")
    if getattr(pr, "smear", "ribbon") == "crescent":
        from . import sword_fx
        sword_fx.run(pr)
    if getattr(pr, "auras", None):
        from . import auras
        auras.run(pr)


def blade_trail(pr, p, t, hs, col, back=7, width=0.8):
    """A smear ribbon swept by the blade over the last `back` frames, fading after the hit."""
    k = pr.fxkit
    t = max(2, min(pr.N, t))
    fr = [max(1, t - back + i) for i in range(back + 1)]
    tip = [p.rec["tip"][f] for f in fr]
    if (tip[-1] - tip[0]).length < 0.8:
        return
    verts, faces = [], []
    for i, f in enumerate(fr):
        a, b_ = p.rec["base"][f], p.rec["tip"][f]
        w = width * math.sin(math.pi * (i + 0.5) / (back + 1)) ** 0.6     # thin at both ends of the sweep
        inner = b_.lerp(a, min(0.95, w))
        verts += [tuple(inner), tuple(b_ + (b_ - a).normalized() * 0.08)]
    for i in range(back):
        faces.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
    me = bpy.data.meshes.new("FXBlade")
    me.from_pydata(verts, [], faces)
    o = k.new_obj("BladeTrail", me, k.M_TRAIL)
    mod = o.modifiers.new("Smooth", "SUBSURF")
    mod.levels = mod.render_levels = 2
    k.keys(o, "color", [(t - back, (*col, 0.0)), (t - back + 2, (*col, 0.85)), (t + hs + 2, (*col, 0.7)),
                        (t + hs + 9, (*col, 0.0))])
    k.show(o, t - back, t + hs + 9)
