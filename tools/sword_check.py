"""
Measure how a built sword fight looks up close, without rendering:

    blender -b "Blender Project/sword_a/sword_a.blend" -P tools/sword_check.py

- body spacing: distance between the two upper torsos (min / median while both stand);
- blade overlap: frames where two blades from different fighters cut through each other (segments closer than the
  blade thickness), grouped into runs; a run longer than a hit-stop is "phasing";
- blade in body: frames where a blade passes through the opponent's torso or head outside a hit.
"""
import bpy
import numpy as np
from mathutils import Vector
from mathutils.geometry import intersect_line_line

sc = bpy.context.scene
rigs = [bpy.data.objects[n] for n in sc["rig_order"]]
props = [o for o in bpy.data.collections["Props"].objects if o.type == "MESH"] if "Props" in bpy.data.collections else []


def seg_dist(a0, a1, b0, b1):
    d1, d2, r = a1 - a0, b1 - b0, a0 - b0
    a, e, f = d1.dot(d1), d2.dot(d2), d2.dot(r)
    c, b = d1.dot(r), d1.dot(d2)
    den = a * e - b * b
    s = min(1, max(0, (b * f - c * e) / den)) if den > 1e-9 else 0.0
    t = (b * s + f) / e if e > 1e-9 else 0.0
    if t < 0:
        t, s = 0.0, min(1, max(0, -c / a))
    elif t > 1:
        t, s = 1.0, min(1, max(0, (b - c) / a))
    return ((a0 + d1 * s) - (b0 + d2 * t)).length, s, t


ext = {}
for p in props:
    ys = [v.co.y for v in p.data.vertices]
    ext[p.name] = (0.75, max(ys))


def owner(p, f):
    """Which rig's hand is this blade in at this frame (nearest hand)."""
    m = p.matrix_world
    base = m @ Vector((0, 0, 0))
    best = None
    for r in rigs:
        for hb in ("LeftHand", "RightHand"):
            b = r.pose.bones.get(hb)
            if b is None:
                continue
            d = ((r.matrix_world @ b.head) - base).length
            if best is None or d < best[0]:
                best = (d, r.name)
    return best[1] if best and best[0] < 1.2 else None


import json
import os

hits = set()                       # frames where a blade is meant to be in a body (hits, launches, knockouts)
clash = set()                      # frames where blades are meant to touch
hp = os.path.splitext(bpy.data.filepath)[0] + "_hud.json"
if os.path.exists(hp):
    for e in json.load(open(hp))["events"]:
        if e["kind"] in ("face", "body", "big", "launch", "ko"):
            hits.update(range(e["f"] - 4, e["f"] + 16))
        if e["kind"] == "bladeclash":
            clash.update(range(e["f"] - 2, e["f"] + 12))
N0, N1 = sc.frame_start, sc.frame_end
seps, overlap, inbody = [], [], []
for f in range(N0, N1 + 1):
    sc.frame_set(f)
    tor = []
    for r in rigs:
        b = r.pose.bones.get("UpperTorso")
        tor.append(r.matrix_world @ b.head)
    seps.append((tor[0] - tor[1]).xy.length)
    segs = []
    for p in props:
        if p.hide_render:
            continue
        own = owner(p, f)
        if own is None:
            continue
        m = p.matrix_world
        y0, y1 = ext[p.name]
        segs.append((own, p.name, m @ Vector((0, y0, 0)), m @ Vector((0, y1, 0))))
    for i in range(len(segs)):
        for j in range(i + 1, len(segs)):
            if segs[i][0] == segs[j][0]:
                continue
            d, s, t = seg_dist(segs[i][2], segs[i][3], segs[j][2], segs[j][3])
            if d < 0.14:
                overlap.append((f, segs[i][1], segs[j][1], round(s, 2), round(t, 2)))
    for own, name, a0, a1 in segs:
        for r in rigs:
            if r.name == own:
                continue
            for bn in ("UpperTorso", "Head"):
                b = r.pose.bones.get(bn)
                h, tl = r.matrix_world @ b.head, r.matrix_world @ b.tail
                d, _, _ = seg_dist(a0, a1, h, tl)
                if d < (0.45 if bn == "UpperTorso" else 0.35) and f not in hits:
                    inbody.append((f, name, bn))


def runs(frames):
    out, cur = [], None
    for f in sorted(set(frames)):
        if cur and f == cur[1] + 1:
            cur[1] = f
        else:
            cur = [f, f]
            out.append(cur)
    return out


seps = np.array(seps)
overlap = [o for o in overlap if o[0] not in clash]          # touching at a clash is the point
ov = runs([o[0] for o in overlap])
long_ov = [r for r in ov if r[1] - r[0] + 1 > 6]
ib = runs([o[0] for o in inbody])
print("SWORDCHECK frames", N1 - N0 + 1)
print("SWORDCHECK torso spacing min %.2f  10%% %.2f  median %.2f studs" % (seps.min(), np.percentile(seps, 10),
                                                                          np.median(seps)))
print("SWORDCHECK blade-through-blade frames %d in %d runs; runs longer than 6 frames: %d %s" % (
    len(set(o[0] for o in overlap)), len(ov), len(long_ov), long_ov[:8]))
for r in long_ov:
    o = next(o for o in overlap if o[0] == r[0])
    print("SWORDCHECK   overlap run %s: %s x %s (at %.2f / %.2f along the blades)" % (r, o[1], o[2], o[3], o[4]))
from collections import Counter
print("SWORDCHECK in-body by blade/bone:", dict(Counter((o[1], o[2]) for o in inbody)))
for r in ib[:12]:
    o = next(o for o in inbody if o[0] == r[0])
    print("SWORDCHECK   in-body run %s: %s in %s" % (r, o[1], o[2]))
print("SWORDCHECK blade-in-body frames %d in %d runs %s" % (len(set(o[0] for o in inbody)), len(ib), ib[:10]))
