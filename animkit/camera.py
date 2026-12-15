"""Cameras: every cut is a `shot` (anchor, look target, azimuth, distance, lens...) that follows
the characters, with handheld drift, shake on hits and crash zooms.

Cuts come from the project: pr.cuts = [(frame, dict(az=..., dist=..., ...)), ...]"""
import math
import os
import random
import wave

import bpy
import numpy as np
from mathutils import Quaternion, Vector

from .core import clamp, copy_pose, smooth

SIDE = dict(dist=11.5, lens=25, lookz=0.2)       # the fighting is shot wide and side-on: both fighters head to toe


def run(pr):
    G, P = pr.order
    events, TOP, N, FPS, scene = pr.events, pr.top, pr.N, pr.fps, pr.scene
    # ================================================================ CAMERAS
    cams_col = bpy.data.collections.new("FightCameras")
    scene.collection.children.link(cams_col)
    scene.timeline_markers.clear()
    rng = random.Random(9)
    BOUND = pr.cfg.get("camera_bounds", 11.9)          # null for open maps (no ropes to stay inside)
    tA = events and {e["kind"]: e["frame"] for e in events}
    SHAKE = {"face": 0.06, "body": 0.06, "big": 0.13, "block": 0.03, "bigblock": 0.11, "clash": 0.3, "launch": 0.2,
             "ko": 0.38, "land": 0.22, "land2": 0.1, "stomp": 0.04, "miss": 0.0, "slowmiss": 0.0, "throwland": 0.22,
             "slam": 0.4, "power": 0.2, "shove": 0.15, "bladeclash": 0.16}
    ZOOM = {"face": 0.05, "body": 0.05, "big": 0.12, "block": 0.02, "bigblock": 0.08, "clash": 0.2, "launch": 0.16,
            "ko": 0.24, "land": 0.05, "throwland": 0.06, "slam": 0.2, "power": 0.1, "shove": 0.1, "bladeclash": 0.1}


    def anchor_pos(name, t):
        t = int(clamp(t, 1, N))
        if name == "G":
            return G.rec["chest"][t]
        if name == "P":
            return P.rec["chest"][t]
        if name == "Ghead":
            return G.rec["head"][t]
        if name == "Phead":
            return P.rec["head"][t]
        if isinstance(name, str) and name.startswith("obj:"):      # follow a scene object (a falling nuke...)
            from .drop import position
            return position(name[4:], t)
        return (G.rec["chest"][t] + P.rec["chest"][t]) / 2


    def shot(t0, t1, anchor="mid", look="mid", az=0.0, dist=10.0, z=3.0, lookz=0.0, lens=30.0, roll=0.0, follow=0.12,
             fstop=4.0, static=False, at=None, calm=False, lookat=None):
        """One camera for frames t0..t1. az/dist/z/lens/roll may be (start, end) pairs.
        az: 0 = side-on, -90 = behind FighterA, +90 = behind fighter_b (always from the same side of the ring)."""
        t0, t1 = int(t0), int(min(t1, N))
        if t1 <= t0:
            return

        def pair(v):
            return v if isinstance(v, tuple) else (v, v)

        drift = not static and at is None and not calm and not isinstance(az, tuple) and not isinstance(dist, tuple)
        BIG = ("big", "ko", "launch", "clash")
        whip = 0.0 if calm else next((1.0 if (int(ev["frame"]) - t0) % 2 else -1.0) for ev in events
                                     if (ev["kind"] in BIG or (ev["kind"] == "bladeclash" and ev["power"] >= 1.8))
                                     and -3 <= ev["frame"] - t0 <= 8) if any(
            (ev["kind"] in BIG or (ev["kind"] == "bladeclash" and ev["power"] >= 1.8)) and -3 <= ev["frame"] - t0 <= 8
            for ev in events) else 0.0
        az, dist, z, lens, roll, lookz = map(pair, (az, dist, z, lens, roll, lookz))
        g, p = G.rec["pel"][t0], P.rec["pel"][t0]
        u = Vector((p.x - g.x, p.y - g.y, 0))
        u = u.normalized() if u.length > 0.2 else Vector((1, 0, 0))
        v = Vector((0, 0, 1)).cross(u)
        cd = bpy.data.cameras.new(f"Cam_{t0}")
        cd.dof.use_dof = True
        cd.dof.aperture_fstop = fstop
        cd.sensor_width = 36
        cd.clip_start, cd.clip_end = 0.1, 1500.0              # far sky objects (the moon, things falling from it)
        cam = bpy.data.objects.new(f"Cam_{t0}", cd)
        cams_col.objects.link(cam)
        cam.rotation_mode = "QUATERNION"
        n = t1 - t0 + 1
        loc = np.zeros((n, 3), dtype=np.float32)
        rot = np.zeros((n, 4), dtype=np.float32)
        lz = np.zeros(n, dtype=np.float32)
        fd = np.zeros(n, dtype=np.float32)
        A = anchor_pos(anchor, t0).copy()
        Lk = anchor_pos(look, t0).copy()
        prevq = None
        ph = [rng.uniform(0, 6.28) for _ in range(6)]
        for i in range(n):
            t = t0 + i
            w = i / max(1, n - 1)
            e = smooth(w)
            if not static:
                A = A.lerp(anchor_pos(anchor, t), follow)
            Lk = Lk.lerp(anchor_pos(look, t), min(1.0, follow * 1.6))
            a = math.radians(az[0] + (az[1] - az[0]) * e)
            d = dist[0] + (dist[1] - dist[0]) * e
            if drift:                                              # the camera keeps creeping after the cut
                a += math.radians(3.5 * e)
                d *= 1 - 0.05 * e
            pos = Vector((A.x, A.y, TOP + z[0] + (z[1] - z[0]) * e)) + (u * math.sin(a) - v * math.cos(a)) * d
            if at is not None:                                     # a fixed spot in the world
                pos = Vector(at[0]).lerp(Vector(at[1]), e) if isinstance(at[0], (tuple, list)) else Vector(at)
            if BOUND and pos.z < TOP + 4.6:                        # stay inside the ropes (boxing ring)
                pos.x, pos.y = clamp(pos.x, -BOUND, BOUND), clamp(pos.y, -BOUND, BOUND)
            tgt = Lk + Vector((0, 0, lookz[0] + (lookz[1] - lookz[0]) * e))
            if lookat is not None:                                 # a fixed point in the world to aim at
                tgt = Vector(lookat)
            if whip and i < 7:                                     # whip-pan in: it swings onto them and lands
                wk = (1 - smooth(i / 7.0)) ** 2
                tgt = tgt + v * (whip * wk * 0.55 * max(4.0, (tgt - pos).length))
            ln = lens[0] + (lens[1] - lens[0]) * e
            # handheld drift
            s = t / FPS
            pos += Vector((math.sin(s * 1.7 + ph[0]), math.sin(s * 1.3 + ph[1]), math.sin(s * 2.1 + ph[2]))) * 0.03
            tgt += Vector((math.sin(s * 2.3 + ph[3]), math.sin(s * 1.9 + ph[4]), math.sin(s * 2.9 + ph[5]))) * 0.025
            for ev in (() if calm else events):                   # calm: a held freeze frame, no shake/zoom
                dt = t - ev["frame"]
                if 0 <= dt < 40:
                    amp = SHAKE.get(ev["kind"], 0.0) * math.exp(-dt / 7.0)
                    if amp > 1e-3:
                        r2 = random.Random(ev["frame"] * 131 + dt)
                        tgt += Vector((r2.uniform(-1, 1), r2.uniform(-1, 1), r2.uniform(-1, 1))) * amp
                        pos += Vector((r2.uniform(-1, 1), r2.uniform(-1, 1), r2.uniform(-1, 1))) * amp * 0.5
                    zk = ZOOM.get(ev["kind"], 0.0)
                    hsz = ev["hs"]
                    if zk:
                        ln *= 1 + zk * (min(1.0, (dt + 1) / 2) if dt <= hsz else math.exp(-(dt - hsz) / 9.0))
            q = (tgt - pos).to_track_quat("-Z", "Y") @ Quaternion((0, 0, 1), math.radians(roll[0] + (roll[1] - roll[0]) * e))
            if prevq is not None and prevq.dot(q) < 0:
                q.negate()
            prevq = q
            loc[i] = pos
            rot[i] = (q.w, q.x, q.y, q.z)
            lz[i] = ln
            fd[i] = (tgt - pos).length
        frames = np.arange(t0, t1 + 1, dtype=np.float32)

        def bake_curves(idblock, path, arr, group=""):
            idblock.animation_data_create()
            if idblock.animation_data.action is None:
                idblock.animation_data.action = bpy.data.actions.new(idblock.name + "Act")
            act = idblock.animation_data.action
            arr2 = arr.reshape(n, -1)
            for k in range(arr2.shape[1]):
                fc = act.fcurves.new(path, index=k)
                fc.keyframe_points.add(n)
                co = np.empty(n * 2, dtype=np.float32)
                co[0::2] = frames
                co[1::2] = arr2[:, k]
                fc.keyframe_points.foreach_set("co", co)
                fc.keyframe_points.foreach_set("interpolation", [1] * n)
                fc.update()

        bake_curves(cam, "location", loc)
        bake_curves(cam, "rotation_quaternion", rot)
        bake_curves(cd, "lens", lz)
        bake_curves(cd, "dof.focus_distance", fd)
        m = scene.timeline_markers.new(cam.name, frame=t0)
        m.camera = cam
        return cam


    cuts = pr.cuts
    for i, (t0, kw) in enumerate(cuts):
        t1 = cuts[i + 1][0] - 1 if i + 1 < len(cuts) else N
        shot(t0, t1, **kw)
    old_cam = bpy.data.objects.get("PreviewCam")
    scene.camera = next(o for o in cams_col.objects if o.type == "CAMERA")
    print("cameras:", len(cuts))
