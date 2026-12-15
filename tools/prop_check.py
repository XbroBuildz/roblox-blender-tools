"""Check held props against the real hand bones on every frame, and dump stick-figure segments.
blender -b built.blend -P prop_check.py -- out.json [frame,frame,...]"""
import bpy, sys, json, math
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]
out = a[0]
snap = [int(x) for x in a[1].split(",")] if len(a) > 1 else []
sc = bpy.context.scene
rigs = [bpy.data.objects[n] for n in sc["rig_order"]]
col = bpy.data.collections.get("Props")
props = list(col.objects) if col else []
hands = []
for r in rigs:
    for s in ("Left", "Right"):
        b = r.data.bones[s + "Hand"]
        hands.append((r, s, b.matrix_local.to_3x3().inverted(), b.length))
stats = {p.name: dict(held=0, free=0, worst_d=0.0, worst_ang=0.0, glitch=[]) for p in props}
gaps, segs, low = {}, {}, {p.name: [] for p in props}
for f in range(sc.frame_start, sc.frame_end + 1):
    sc.frame_set(f)
    hp = []
    for r, s, ri, ln in hands:
        Wb = r.matrix_world @ r.pose.bones[s + "Hand"].matrix
        hp.append((r.name, s, Wb @ Vector((0, ln * 0.5, 0)), (Wb.to_3x3().normalized() @ ri).col[1]))
    for r in rigs:
        fl = [h for h in hp if h[0] == r.name]
        gaps.setdefault(r.name, []).append(round((fl[0][2] - fl[1][2]).length, 3))
    for p in props:
        M = p.matrix_world
        o, y = M.translation, M.to_3x3().normalized().col[1]
        d, h = min(((o - h[2]).length, h) for h in hp)
        st = stats[p.name]
        if d < 0.05:
            st["held"] += 1
            ang = math.degrees(y.angle(h[3]))
            st["worst_d"] = max(st["worst_d"], round(d, 4))
            st["worst_ang"] = max(st["worst_ang"], round(ang, 3))
        else:
            st["free"] += 1
            if d < 0.6:
                st["glitch"].append(f)
        lowest = min((M @ Vector((0, yy, 0))).z for yy in (-1.8, 0.0, 2.0, 4.3))
        low[p.name].append(round(lowest - sc["ring_top"], 3))
    if f in snap:
        S = []
        for r in rigs:
            for pb in r.pose.bones:
                if pb.name in ("HumanoidRootPart", "Root"):
                    continue
                S.append([r.name, list(r.matrix_world @ pb.head), list(r.matrix_world @ pb.tail)])
        for p in props:
            M = p.matrix_world
            S.append(["prop:" + p.name, list(M @ Vector((0, -1.7, 0))), list(M @ Vector((0, 4.3, 0)))])
        segs[f] = S
json.dump(dict(stats=stats, gaps=gaps, segs=segs, low=low, top=sc["ring_top"]), open(out, "w"))
for k, v in stats.items():
    print("PROP", k, "held frames", v["held"], "free", v["free"], "max grip offset", v["worst_d"],
          "max blade-vs-hand angle", v["worst_ang"], "near-miss frames", v["glitch"][:10])
print("PROP lowest point above canvas at end:", {k: v[-1] for k, v in low.items()},
      "min while held:", {k: min(v[:240]) for k, v in low.items()})
