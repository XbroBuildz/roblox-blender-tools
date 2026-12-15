"""Effects driven by the story events: bursts, rings, sparks, trails, arcs, dust, cracks,
sweat, afterimages, auras. Each event kind maps to a recipe (see the event loop)."""
import math
import os
import random
import wave

import bpy
import numpy as np
from mathutils import Quaternion, Vector

from .core import clamp, copy_pose, smooth


def run(pr):
    G, P = pr.order
    events, TOP, N, FPS, scene = pr.events, pr.top, pr.N, pr.fps, pr.scene
    # ================================================================ EFFECTS
    fx = bpy.data.collections.new("FX")
    scene.collection.children.link(fx)


    def fx_mat(name, strength):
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
        m.surface_render_method = "BLENDED"
        m.use_backface_culling = False
        return m


    def soft_mat(name):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        n, L = m.node_tree.nodes, m.node_tree.links.new
        bs = n["Principled BSDF"]
        info = n.new("ShaderNodeObjectInfo")
        bs.inputs["Roughness"].default_value = 1.0
        L(info.outputs["Color"], bs.inputs["Base Color"])
        L(info.outputs["Alpha"], bs.inputs["Alpha"])
        m.surface_render_method = "BLENDED"
        return m


    M_GLOW = fx_mat("FX_Glow", 14.0)
    M_TRAIL = fx_mat("FX_Trail", 5.0)
    M_DUST = soft_mat("FX_Dust")
    M_SPEED = fx_mat("FX_Speed", 3.0)
    M_GHOST = fx_mat("FX_Ghost", 1.1)
    TINT = pr.tint


    def keys(obj, path, pts, interp="LINEAR"):
        for fr, val in pts:
            setattr(obj, path, val)
            obj.keyframe_insert(path, frame=fr)
        for fc in obj.animation_data.action.fcurves:
            if fc.data_path == path:
                for kp in fc.keyframe_points:
                    kp.interpolation = interp


    def show(obj, f0, f1):
        """Visible only on frames f0..f1."""
        for fr, hide in ((f0 - 1, True), (f0, False), (f1 + 1, True)):
            obj.hide_render = obj.hide_viewport = hide
            obj.keyframe_insert("hide_render", frame=fr)
            obj.keyframe_insert("hide_viewport", frame=fr)


    def new_obj(name, mesh, mat):
        o = bpy.data.objects.new(name, mesh)
        o.data.materials.append(mat)
        fx.objects.link(o)
        o.visible_shadow = False
        return o


    def star_mesh(name, spikes=14, seed=0):
        rng = random.Random(seed)
        verts, faces = [(0, 0, 0)], []
        for i in range(spikes):
            d = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))).normalized()
            ln = rng.uniform(0.6, 1.3)
            a = d.orthogonal().normalized() * 0.12
            c = d.cross(a)
            base = len(verts)
            verts += [tuple(d * 0.12 + a), tuple(d * 0.12 + c), tuple(d * 0.12 - a), tuple(d * 0.12 - c), tuple(d * ln)]
            for k in range(4):
                faces.append((base + k, base + (k + 1) % 4, base + 4))
                faces.append((0, base + (k + 1) % 4, base + k))
        me = bpy.data.meshes.new(name)
        me.from_pydata(verts, [], faces)
        return me


    def ring_mesh(name, minor=0.045, seg=40):
        verts, faces = [], []
        for i in range(seg):
            a = 2 * math.pi * i / seg
            for k in range(4):
                bang = math.pi / 2 * k
                r = 1 + minor * math.cos(bang)
                verts.append((r * math.cos(a), r * math.sin(a), minor * math.sin(bang)))
        for i in range(seg):
            for k in range(4):
                a0, a1 = i * 4 + k, i * 4 + (k + 1) % 4
                b0, b1 = ((i + 1) % seg) * 4 + k, ((i + 1) % seg) * 4 + (k + 1) % 4
                faces.append((a0, b0, b1, a1))
        me = bpy.data.meshes.new(name)
        me.from_pydata(verts, [], faces)
        return me


    def shard_mesh(name):
        me = bpy.data.meshes.new(name)
        me.from_pydata([(0, 0, 0), (0.05, 0, 0.3), (-0.05, 0, 0.3), (0, 0.05, 0.3), (0, -0.05, 0.3), (0, 0, 1)], [],
                       [(0, 1, 3), (0, 3, 2), (0, 2, 4), (0, 4, 1), (5, 3, 1), (5, 2, 3), (5, 4, 2), (5, 1, 4)])
        return me


    def puff_mesh(name):
        import bmesh
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        for p in me.polygons:
            p.use_smooth = True
        return me


    STAR = [star_mesh(f"FXStar{i}", seed=i) for i in range(4)]
    RING, SHARD, PUFF = ring_mesh("FXRing"), shard_mesh("FXShard"), puff_mesh("FXPuff")


    def burst(pos, t, size, col=(1, 1, 1), life=5):
        o = new_obj("Burst", STAR[t % 4], M_GLOW)
        o.location = pos
        o.rotation_euler = (random.uniform(0, 6), random.uniform(0, 6), random.uniform(0, 6))
        keys(o, "scale", [(t, (size * 0.9,) * 3), (t + 1, (size * 1.25,) * 3), (t + life, (size * 0.25,) * 3)])
        keys(o, "color", [(t, (*col, 1.0)), (t + life, (*col, 0.0))])
        show(o, t, t + life)


    RS = float(pr.cfg.get("ring_scale", 1.0))          # < 1: smaller, shorter shock rings that don't hide the fight

    def ring(pos, direction, t, size, col=(1, 1, 1), life=12, delay=0, tilt=True):
        if RS < 1.0 and delay > 4:                       # the late, biggest echo ring is the one that covers things
            return
        size, life = size * RS, max(5, int(life * (0.5 + 0.5 * RS)))
        o = new_obj("Shock", RING, M_GLOW)
        o.location = pos
        if tilt and abs(direction.z) < 0.7:
            sv = Vector((-direction.y, direction.x, 0))
            if sv.length > 1e-3:
                direction = (direction.normalized() * 0.45 + sv.normalized() * 0.9).normalized()
        o.rotation_euler = direction.to_track_quat("Z", "Y").to_euler()
        t += delay
        keys(o, "scale", [(t, (size * 0.15,) * 3), (t + 3, (size * 0.75,) * 3), (t + life, (size * 1.25,) * 3)])
        keys(o, "color", [(t, (*col, 1.0)), (t + 3, (*col, 0.7)), (t + life, (*col, 0.0))])
        show(o, t, t + life)


    def sparks(pos, direction, t, n, spread, speed, col=(1, 0.9, 0.6), life=11, hold=0):
        for i in range(n):
            d = (direction + Vector((random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(-0.6, 1))) * spread)
            d.normalize()
            o = new_obj("Spark", SHARD, M_GLOW)
            o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
            dist = speed * random.uniform(0.5, 1.2)
            ln = random.uniform(0.5, 1.1)
            t1 = t + hold
            keys(o, "location", [(t, tuple(pos + d * 0.15)), (t1, tuple(pos + d * 0.3)),
                                 (t1 + 3, tuple(pos + d * dist * 0.6)),
                                 (t1 + life, tuple(pos + d * dist + Vector((0, 0, -0.5))))])
            keys(o, "scale", [(t, (1, 1, ln * 0.6)), (t1 + 3, (1, 1, ln * 1.3)), (t1 + life, (0.3, 0.3, 0.1))])
            keys(o, "color", [(t, (*col, 1.0)), (t1 + life, (*col, 0.0))])
            show(o, t, t1 + life)


    def dust(pos, t, n, radius, size=0.5, life=26, away=None):
        for i in range(n):
            a = random.uniform(0, 2 * math.pi)
            d = Vector((math.cos(a), math.sin(a), 0))
            if away is not None:
                d = (d * 0.6 + away).normalized()
            o = new_obj("Dust", PUFF, M_DUST)
            s = size * random.uniform(0.6, 1.3)
            p0 = pos + d * radius * 0.2 + Vector((0, 0, 0.1))
            p1 = pos + d * radius * random.uniform(0.6, 1.2) + Vector((0, 0, random.uniform(0.25, 0.8)))
            keys(o, "location", [(t, tuple(p0)), (t + life // 3, tuple(p0.lerp(p1, 0.7))), (t + life, tuple(p1))])
            keys(o, "scale", [(t, (s * 0.3,) * 3), (t + life // 3, (s,) * 3), (t + life, (s * 1.5,) * 3)])
            g = random.uniform(0.55, 0.75)
            keys(o, "color", [(t, (g, g * 0.95, g * 0.88, 0.5)), (t + life, (g, g * 0.95, g * 0.88, 0.0))])
            show(o, t, t + life)


    def trail(f, hand, t, hs, col, back=6, width=0.3):
        """A tapered streak along the path the fist just travelled."""
        if hand.startswith("blade"):                     # held weapons get blade trails from props.py instead
            return
        pts = [f.rec[hand if hand.startswith("foot") else "fist" + hand][max(1, t - back + i)] for i in range(back + 1)]
        if (pts[-1] - pts[0]).length < 0.6:
            return
        verts, faces, seg = [], [], 6
        for i, p in enumerate(pts):
            tan = (pts[min(i + 1, back)] - pts[max(i - 1, 0)]).normalized()
            a = tan.orthogonal().normalized()
            c = tan.cross(a)
            r = width * (i / back) ** 1.4 + 0.004
            for k in range(seg):
                ang = 2 * math.pi * k / seg
                verts.append(tuple(p + (a * math.cos(ang) + c * math.sin(ang)) * r))
        for i in range(back):
            for k in range(seg):
                faces.append((i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k))
        me = bpy.data.meshes.new("FXTrail")
        me.from_pydata(verts, [], faces)
        for p in me.polygons:
            p.use_smooth = True
        o = new_obj("Trail", me, M_TRAIL)
        keys(o, "color", [(t - 1, (*col, 0.0)), (t, (*col, 0.85)), (t + hs + 2, (*col, 0.6)), (t + hs + 7, (*col, 0.0))])
        show(o, t - 1, t + hs + 7)


    def arc(f, hand, t, hs, col, back=7, width=1.1):
        """A big crescent smear swept out by a swinging fist (hooks, uppercuts, overhands)."""
        if hand.startswith("blade"):                     # held weapons get blade trails from props.py instead
            return
        pts = [f.rec[hand if hand.startswith("foot") else "fist" + hand][max(1, t - back + i)] for i in range(back + 1)]
        if (pts[-1] - pts[0]).length < 0.8:
            return
        c = f.rec["chest"][t]
        verts, faces = [], []
        for i, p in enumerate(pts):
            r = p - c
            r = r.normalized() if r.length > 1e-3 else Vector((0, 0, 1))
            w = width * math.sin(math.pi * (i + 0.3) / (back + 0.6)) ** 0.8
            verts += [tuple(p - r * 0.12), tuple(p + r * w)]
        for i in range(back):
            faces.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
        me = bpy.data.meshes.new("FXArc")
        me.from_pydata(verts, [], faces)
        o = new_obj("Arc", me, M_TRAIL)
        mod = o.modifiers.new("Smooth", "SUBSURF")
        mod.levels = mod.render_levels = 2
        keys(o, "color", [(t - 2, (*col, 0.0)), (t - 1, (*col, 0.9)), (t + hs + 2, (*col, 0.75)), (t + hs + 8, (*col, 0.0))])
        show(o, t - 2, t + hs + 8)


    def speedlines(f, t, d, n=12, life=7, col=(1, 1, 1)):
        """Streaks rushing past a lunging fighter."""
        c = f.rec["chest"][max(1, t - life // 2)]
        side = Vector((-d.y, d.x, 0))
        side = side.normalized() if side.length > 1e-3 else Vector((1, 0, 0))
        for i in range(n):
            p0 = c + side * random.uniform(-1.7, 1.7) + Vector((0, 0, random.uniform(-2.2, 1.6))) + d * random.uniform(0.3, 2.2)
            o = new_obj("Speed", SHARD, M_SPEED)
            o.rotation_euler = (-d).to_track_quat("Z", "Y").to_euler()
            ln = random.uniform(1.4, 3.0)
            keys(o, "location", [(t - life, tuple(p0)), (t, tuple(p0 - d * ln * 1.6))])
            keys(o, "scale", [(t - life, (0.22, 0.22, ln)), (t, (0.12, 0.12, ln * 1.3))])
            keys(o, "color", [(t - life, (*col, 0.0)), (t - life + 2, (*col, 0.55)), (t, (*col, 0.0))])
            show(o, t - life, t)


    def crack(pos, t, size, col):
        """Cracks in the canvas: a glowing flash that cools to dark lines that stay."""
        rnd = random.Random(t * 7 + 1)
        verts, faces = [], []
        for _ in range(9):
            ang = rnd.uniform(0, 2 * math.pi)
            q0, w = Vector((0, 0, 0)), 0.07 * size
            for _s in range(rnd.randint(3, 5)):
                ang += rnd.uniform(-0.6, 0.6)
                q1 = q0 + Vector((math.cos(ang), math.sin(ang), 0)) * rnd.uniform(0.25, 0.55) * size
                dv = (q1 - q0).normalized()
                nv = Vector((-dv.y, dv.x, 0)) * w
                i = len(verts)
                verts += [tuple(q0 + nv), tuple(q0 - nv), tuple(q1 - nv * 0.6), tuple(q1 + nv * 0.6)]
                faces.append((i, i + 1, i + 2, i + 3))
                q0, w = q1, w * 0.7
        me = bpy.data.meshes.new("FXCrack")
        me.from_pydata(verts, [], faces)
        dark = new_obj("Crack", me, M_DUST)
        dark.location = pos + Vector((0, 0, 0.012))
        keys(dark, "color", [(t, (0.015, 0.015, 0.02, 0.92))])
        show(dark, t, N)
        glow = new_obj("CrackGlow", me, M_GLOW)
        glow.location = pos + Vector((0, 0, 0.016))
        keys(glow, "color", [(t, (*col, 1.0)), (t + 22, (*col, 0.0))])
        show(glow, t, t + 22)


    def rising(f, t0, t1, col, every=3):
        """Aura embers drifting up around a powered-up fighter."""
        for t in range(t0, t1, every):
            c = f.rec["pel"][min(N, t)]
            for _ in range(2):
                a = random.uniform(0, 2 * math.pi)
                p0 = c + Vector((math.cos(a), math.sin(a), 0)) * random.uniform(0.8, 1.5) + Vector((0, 0, random.uniform(-1.6, 0.5)))
                o = new_obj("Ember", SHARD, M_GLOW)
                o.rotation_euler = (0, 0, 0)
                ln = random.uniform(0.25, 0.5)
                keys(o, "location", [(t, tuple(p0)), (t + 16, tuple(p0 + Vector((0, 0, random.uniform(1.6, 2.8)))))])
                keys(o, "scale", [(t, (0.35, 0.35, ln)), (t + 16, (0.1, 0.1, ln * 0.4))])
                keys(o, "color", [(t, (*col, 0.0)), (t + 3, (*col, 0.8)), (t + 16, (*col, 0.0))])
                show(o, t, t + 16)


    rope_off = {}


    def shake_ropes(pos, t, power):
        """Ropes near an impact wobble and settle."""
        for o in bpy.data.objects:
            if o.type != "MESH" or not o.name.startswith("Rope"):
                continue
            bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
            cx, cy = sum(v.x for v in bb) / 8, sum(v.y for v in bb) / 8
            ext_x = max(v.x for v in bb) - min(v.x for v in bb)
            along_x = ext_x > 5
            dist = abs(pos.y - cy) if along_x else abs(pos.x - cx)
            if dist > 7:
                continue
            out = Vector((0, math.copysign(1, cy), 0)) if along_x else Vector((math.copysign(1, cx), 0, 0))
            amp = 0.32 * power * (1 - dist / 7)
            arr = rope_off.setdefault(o.name, np.zeros(N + 2, dtype=np.float32))
            for k in range(0, 70):
                if t + k <= N:
                    arr[t + k] += amp * math.exp(-k / 11.0) * math.sin(k * 0.85)
            o["rope_out"] = tuple(out)


    for e in events:
        e.setdefault("tags", [])
    for e in events:
        t, k, pos, d, pw = e["frame"], e["kind"], e["pos"], e["dir"], e["power"]
        A = pr[e["attacker"]]
        tint = TINT[e["attacker"]]
        if k in ("clash",):
            for f, sg in ((G, 1), (P, -1)):
                speedlines(f, t, d * sg, n=10, col=TINT[f.tag])
        elif k in ("launch", "ko", "shove", "big") or "spin" in e["tags"]:
            speedlines(A, t, d, n=14 if k in ("ko", "launch") else 9, col=tint)
        if k == "throwland":
            dust(pos, t, 12, 2.2, 0.7, life=32)
            ring(pos + Vector((0, 0, 0.08)), Vector((0, 0, 1)), t, 2.6, col=(0.9, 0.9, 0.9), life=16)
            crack(pos, t, 1.6, tint)
            shake_ropes(pos, t, 1.0)
        elif k == "slam":
            burst(pos + Vector((0, 0, 0.3)), t, 1.3, col=tint, life=8)
            ring(pos + Vector((0, 0, 0.08)), Vector((0, 0, 1)), t, 3.6, life=18)
            ring(pos + Vector((0, 0, 0.1)), Vector((0, 0, 1)), t, 5.2, col=tint, life=26, delay=3)
            sparks(pos, Vector((0, 0, 1)), t, 22, 1.4, 3.4, col=tint, hold=e["hs"], life=16)
            dust(pos, t, 16, 3.0, 0.8, life=36)
            crack(pos, t, 2.8, tint)
            shake_ropes(pos, t, 1.6)
        elif k == "power":
            ring(pos + Vector((0, 0, 0.08)), Vector((0, 0, 1)), t, 4.4, col=tint, life=22)
            ring(pos + Vector((0, 0, 1.6)), Vector((0, 0, 1)), t, 3.0, col=(1, 1, 1), life=16, delay=2)
            sparks(pos + Vector((0, 0, 1.0)), Vector((0, 0, 1)), t, 30, 1.6, 3.6, col=tint, life=20)
            dust(pos, t, 14, 2.8, 0.6, life=30)
            shake_ropes(pos, t, 0.6)
        elif k == "shove":
            burst(pos, t, 0.9, life=4 + e["hs"])
            ring(pos, d, t, 2.0, col=tint, life=14)
            sparks(pos, d, t, 10, 1.0, 2.4, col=tint, hold=e["hs"])
            foot = A.opp.rec["pel"][min(N, t + 18)].copy()
            foot.z = TOP
            dust(foot, t + 8, 8, 1.2, 0.5, away=d)
            shake_ropes(A.opp.rec["pel"][min(N, t + 24)], t + 22, 1.2)
        elif k == "land":
            crack(pos, t, 2.0, tint)
            shake_ropes(pos, t, 1.0)
    for t0, t1, tag in pr.rising:                                       # aura embers (project hook)
        rising(pr[tag], t0, t1, TINT[tag])
    for name, arr in rope_off.items():
        o = bpy.data.objects[name]
        base = o.location.copy()
        out = Vector(o["rope_out"])
        prev = 0.0
        for fr in range(1, N + 1):
            v = float(arr[fr])
            if abs(v) > 0.003 or abs(prev) > 0.003:
                o.location = base + out * v
                o.keyframe_insert("location", frame=fr)
            prev = v
        o.location = base
    print("rope shakes:", len(rope_off))

    for e in events:
        t, k, pos, d, pw = e["frame"], e["kind"], e["pos"], e["dir"], e["power"]
        if k not in ("stomp", "land", "land2", "clash", "throwland", "slam", "power") and (abs(e["thru"].dot(d)) < 0.5
                                                                                           or "kick" in e["tags"]):
            _A = pr[e["attacker"]]
            arc(_A, e["hand"], t, e["hs"], TINT[e["attacker"]])
        A = pr[e["attacker"]]
        tint = TINT[e["attacker"]]
        if k in ("face", "body", "big", "launch", "ko"):
            strong = k in ("big", "launch", "ko")
            burst(pos, t, 0.55 + 0.35 * pw, life=4 + e["hs"])
            ring(pos, d, t, 0.9 + 0.7 * pw, life=10 + e["hs"])
            sparks(pos, d * 0.4 + e["thru"] * 0.6, t, int(5 + 4 * pw), 0.9, 1.6 + 0.8 * pw, hold=e["hs"])
            if strong:
                ring(pos, d, t, 1.6 + 0.9 * pw, col=tint, life=16 + e["hs"], delay=2)
                sparks(pos, d, t, 10, 1.3, 3.2, col=tint, hold=e["hs"], life=14)
            trail(A, e["hand"], t, e["hs"], tint)
        elif k in ("block", "bigblock"):
            burst(pos, t, 0.35 + 0.15 * pw, life=4)
            sparks(pos, -d, t, 4 if k == "block" else 9, 1.2, 1.4, hold=e["hs"])
            if k == "bigblock":
                ring(pos, d, t, 1.6, life=12)
                foot = A.opp.rec["pel"][t + 6].copy()
                foot.z = TOP
                dust(foot, t + 3, 7, 1.0, 0.45, away=d)
            trail(A, e["hand"], t, e["hs"], tint)
        elif k in ("miss", "slowmiss"):
            trail(A, e["hand"], t, 2, tint, width=0.15)
        elif k == "clash":
            cs = Vector((-d.y, d.x, 0)).normalized()
            face = (d * 0.9 + cs * 0.42).normalized()       # shock discs sit across the punch line
            burst(pos, t, 1.3, life=13)
            ring(pos, face, t, 2.4, life=22, tilt=False)
            ring(pos, face, t, 3.5, col=(1, 0.85, 0.6), life=24, delay=3, tilt=False)
            ring(pos, face, t, 4.8, col=(0.7, 0.85, 1.0), life=28, delay=6, tilt=False)
            for i in range(30):                              # spray bursts out sideways, across the punch line
                a_ = 2 * math.pi * i / 30
                sparks(pos, cs * math.cos(a_) + Vector((0, 0, 1)) * math.sin(a_), t, 1, 0.12,
                       random.uniform(3.0, 5.2), hold=9, life=16)
            sparks(pos, -d, t, 9, 0.15, 3.2, col=TINT["G"], hold=9, life=12)     # recoil streaks back up each arm
            sparks(pos, d, t, 9, 0.15, 3.2, col=TINT["P"], hold=9, life=12)
            for f in (G, P):
                trail(f, "R", t, 9, TINT[f.tag], back=7, width=0.26)
                foot = f.rec["pel"][t + 14].copy()
                foot.z = TOP
                dust(foot, t + 10, 9, 1.3, 0.55, away=(d if f is P else -d))
            dust(Vector((pos.x, pos.y, TOP)), t + 2, 12, 2.6, 0.6)
        elif k == "stomp":
            for f in (G, P):
                foot = f.rec["pel"][t].copy()
                foot.z = TOP
                dust(foot, t, 6, 0.9, 0.35, life=20)
        elif k in ("land", "land2"):
            dust(pos, t, int(10 * pw), 2.0 * pw, 0.7 * pw, life=34)
            ring(pos + Vector((0, 0, 0.08)), Vector((0, 0, 1)), t, 2.4 * pw, col=(0.9, 0.9, 0.9), life=16)
        if k == "ko":
            lo = pr.fighters[e["attacker"]].opp if "finish" in e.get("tags", []) else G     # the one who goes down
            dust(Vector((lo.rec["pel"][t].x, lo.rec["pel"][t].y, TOP)), t + e["hs"], 8, 1.4, 0.5, away=-d)
            ring(pos, d, t, 5.5, col=(1, 1, 1), life=30, delay=e["hs"])
    # ---- sweat / spit off the big face hits, dust shaken out of clothes on the heavy body shots (only the chosen few)
    M_SWEAT = fx_mat("FX_Sweat", 1.6)


    def arc_keys(o, p0, vel, t, hold, life, grav=9.0):
        """Fly from p0 with velocity vel (studs/s) after a freeze of `hold` frames, falling under gravity."""
        pts = [(t, tuple(p0))]
        if hold:
            pts.append((t + hold, tuple(p0 + vel * 0.012)))
        for i in range(1, 6):
            dt = life * i / 5 / FPS
            q = p0 + vel * dt + Vector((0, 0, -0.5 * grav * dt * dt))
            q.z = max(q.z, TOP + 0.03)
            pts.append((t + hold + int(life * i / 5), tuple(q)))
        keys(o, "location", pts)


    def spray(pos, d, thru, t, hold, power):
        out = (d * 0.75 + thru * 0.45 + Vector((0, 0, 0.35))).normalized()
        side = Vector((-out.y, out.x, 0))
        side = side.normalized() if side.length > 1e-3 else Vector((1, 0, 0))
        up = out.cross(side)
        n = int(10 + 6 * power)
        for i in range(n):
            dirn = (out + side * random.uniform(-0.55, 0.55) + up * random.uniform(-0.35, 0.5)).normalized()
            o = new_obj("Sweat", PUFF, M_SWEAT)
            sz = random.uniform(0.035, 0.08)
            o.scale = (sz, sz, sz)
            life = random.randint(16, 26)
            arc_keys(o, pos + dirn * 0.15, dirn * random.uniform(5.0, 9.5) * (0.8 + 0.2 * power), t, hold, life)
            c = (0.82, 0.9, 1.0)
            keys(o, "color", [(t, (*c, 0.95)), (t + hold + life - 4, (*c, 0.7)), (t + hold + life, (*c, 0.0))])
            show(o, t, t + hold + life)
        for i in range(4):                                     # a few stretched spit streaks
            dirn = (out + side * random.uniform(-0.3, 0.3) + up * random.uniform(-0.15, 0.3)).normalized()
            o = new_obj("Spit", SHARD, M_SWEAT)
            o.rotation_euler = dirn.to_track_quat("Z", "Y").to_euler()
            ln = random.uniform(0.25, 0.45)
            o.scale = (0.5, 0.5, ln)
            life = random.randint(10, 16)
            arc_keys(o, pos + dirn * 0.1, dirn * random.uniform(7.0, 11.0), t, hold, life, grav=5.0)
            c = (0.9, 0.95, 1.0)
            keys(o, "color", [(t, (*c, 0.9)), (t + hold + life, (*c, 0.0))])
            show(o, t, t + hold + life)


    def cloth_dust(f, d, t, hold, power):
        """Dust knocked out of the clothes: puffs off the front and out of the back of the torso."""
        c = f.rec["chest"][min(N, t)]
        side = Vector((-d.y, d.x, 0))
        side = side.normalized() if side.length > 1e-3 else Vector((1, 0, 0))
        for i in range(int(6 + 4 * power)):
            back = random.random() < 0.6
            dirn = ((d if back else -d) * 0.8 + side * random.uniform(-0.8, 0.8)
                    + Vector((0, 0, random.uniform(-0.4, 0.6)))).normalized()
            p0 = c + dirn * 0.55 + Vector((0, 0, random.uniform(-0.9, 0.4)))
            o = new_obj("ClothDust", PUFF, M_DUST)
            s0 = random.uniform(0.18, 0.32) * (0.8 + 0.25 * power)
            life = random.randint(20, 30)
            p1 = p0 + dirn * random.uniform(0.8, 1.6) * (1.2 if back else 0.6)
            keys(o, "location", [(t, tuple(p0)), (t + hold, tuple(p0 + dirn * 0.05)),
                                 (t + hold + life // 3, tuple(p0.lerp(p1, 0.75))), (t + hold + life, tuple(p1 + Vector((0, 0, 0.3))))])
            keys(o, "scale", [(t, (s0 * 0.4,) * 3), (t + hold + life // 3, (s0,) * 3), (t + hold + life, (s0 * 1.7,) * 3)])
            g = random.uniform(0.58, 0.72)
            keys(o, "color", [(t, (g, g * 0.94, g * 0.86, 0.55)), (t + hold + life, (g, g * 0.94, g * 0.86, 0.0))])
            show(o, t, t + hold + life)


    n_spray = n_dust = 0
    for e in events:
        k, t = e["kind"], e["frame"]
        if k not in ("face", "big", "launch", "body", "shove", "ko"):
            continue
        df = P if e["attacker"] == "G" else G
        near_head = (e["pos"] - df.rec["head"][min(N, t)]).length < 1.3
        if near_head and k in ("face", "big", "launch") and e["power"] >= 1.15:
            spray(e["pos"], e["dir"] if abs(e["dir"].z) < 0.7 else e["thru"], e["thru"], t, e["hs"], e["power"])
            n_spray += 1
        elif not near_head and (k in ("shove", "ko") or (k in ("body", "big") and e["power"] >= 0.9)):
            dd = e["dir"] if abs(e["dir"].z) < 0.7 else e["thru"]
            cloth_dust(df, dd, t, e["hs"], e["power"])
            n_dust += 1
    print("sweat/spit sprays:", n_spray, " cloth dust:", n_dust)

    import bmesh


    def ghost(f, fr, col, life=8, alpha=0.24):
        """A see-through copy of the fighter left behind on the fastest moves."""
        scene.frame_set(fr)
        dg = bpy.context.evaluated_depsgraph_get()
        bm = bmesh.new()
        for o in f.rig.children:
            if o.type != "MESH" or o.hide_render:
                continue
            eo = o.evaluated_get(dg)
            me = eo.to_mesh()
            me.transform(eo.matrix_world)
            bm.from_mesh(me)
            eo.to_mesh_clear()
        me2 = bpy.data.meshes.new("FXGhost")
        bm.to_mesh(me2)
        bm.free()
        o = new_obj("Ghost", me2, M_GHOST)
        keys(o, "color", [(fr + 1, (*col, alpha)), (fr + life, (*col, 0.0))])
        show(o, fr + 1, fr + life)


    ghost_plan = []
    for e in events:
        A = pr[e["attacker"]]
        if "spin" in e["tags"]:
            ghost_plan += [(A, e["frame"] - o_) for o_ in (8, 5, 2)]
        elif e["kind"] in ("launch", "shove"):
            ghost_plan += [(A, e["frame"] - o_) for o_ in (4, 2)]

    ghost_plan += [(pr[tag], fr) for tag, fr in pr.extra_ghosts]          # project's own afterimages
    for f, fr in ghost_plan:
        ghost(f, fr, TINT[f.tag])
    print("afterimages:", len(ghost_plan))

    aura_keys = {k: list(v) for k, v in pr.aura_keys.items()}      # project hook
    for e in events:                                                    # quick pulses on the showy moves
        if "spin" in e["tags"] or e["kind"] == "slam":
            tag = e["attacker"]
            busy = [fr for fr, _ in aura_keys[tag] if abs(fr - e["frame"]) < 30]
            if not busy:
                aura_keys[tag] += [(e["frame"] - 6, 0.0), (e["frame"], 1.8), (e["frame"] + 16, 0.0)]


    def add_aura(f, col, pts):
        mats = {s_.material for o in f.rig.children if o.type == "MESH" for s_ in o.material_slots if s_.material}
        n_ok = 0
        for m in mats:
            if not m.use_nodes or "AuraAmount" in m.node_tree.nodes:
                continue
            nt = m.node_tree
            bs = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bs is None or bs.inputs["Emission Strength"].is_linked:
                continue
            lw = nt.nodes.new("ShaderNodeLayerWeight")
            lw.inputs["Blend"].default_value = 0.2
            pw_ = nt.nodes.new("ShaderNodeMath")
            pw_.operation = "POWER"
            pw_.inputs[1].default_value = 3.0
            val = nt.nodes.new("ShaderNodeValue")
            val.name = "AuraAmount"
            mul = nt.nodes.new("ShaderNodeMath")
            mul.operation = "MULTIPLY"
            add = nt.nodes.new("ShaderNodeMath")
            add.operation = "ADD"
            add.inputs[1].default_value = bs.inputs["Emission Strength"].default_value
            nt.links.new(lw.outputs["Facing"], pw_.inputs[0])
            nt.links.new(pw_.outputs[0], mul.inputs[0])
            nt.links.new(val.outputs[0], mul.inputs[1])
            nt.links.new(mul.outputs[0], add.inputs[0])
            nt.links.new(add.outputs[0], bs.inputs["Emission Strength"])
            if bs.inputs["Emission Strength"].default_value <= 0 and not bs.inputs["Emission Color"].is_linked:
                bs.inputs["Emission Color"].default_value = (*col, 1.0)
            for fr, v in sorted(pts):
                val.outputs[0].default_value = v
                val.outputs[0].keyframe_insert("default_value", frame=fr)
            n_ok += 1
        return n_ok


    for f in (G, P):
        print("aura materials", f.tag, add_aura(f, TINT[f.tag], aura_keys[f.tag]))
    print("effects:", len(fx.objects), "objects")
    from types import SimpleNamespace                                 # the helpers, for later stages (props...)
    pr.fxkit = SimpleNamespace(fx=fx, keys=keys, show=show, new_obj=new_obj, burst=burst, ring=ring, sparks=sparks,
                               dust=dust, M_TRAIL=M_TRAIL, M_GLOW=M_GLOW, M_DUST=M_DUST, PUFF=PUFF, STAR=STAR,
                               SHARD=SHARD)
