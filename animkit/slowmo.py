"""Slow-motion lead-ins: time eases down before each key hit. Every action is re-timed, and
pr.Fm(story_frame) -> output frame is published for the later stages."""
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
    # ================================================================ SLOW-MO: ease into the key hits
    SLOWMO = pr.slowmo
    speed = np.ones(N + 2)
    for hit in SLOWMO:
        for x_ in range(hit - 26, hit + 1):
            if 1 <= x_ <= N:
                u_ = x_ - hit                                   # -26 .. 0
                if u_ < -18:
                    sp = 1 - 0.7 * smooth((u_ + 26) / 8)
                elif u_ < -3:
                    sp = 0.3
                else:
                    sp = 0.3 + 0.7 * smooth((u_ + 3) / 3)
                speed[x_] = min(speed[x_], sp)
    # SPEED RAMPS (pr.ramps): the swing rushes in, slows right before contact, snaps back on the hit. The time it
    # loses slowing down it already gained rushing in, so the hit lands on the same output frame (music stays synced)
    for hit in getattr(pr, "ramps", []):
        nf, ns = 20, 10
        if hit - nf - ns < 1 or hit > N:
            continue
        slow = np.array([1 - 0.52 * smooth(min(1.0, k / 4)) for k in range(ns)])
        extra = float((1 / slow - 1).sum())
        bump = np.sin(np.pi * (np.arange(nf) + 0.5) / nf) ** 2
        lo_, hi_ = 0.0, 5.0
        for _ in range(60):                                     # solve the rush so the window keeps its length
            A_ = (lo_ + hi_) / 2
            if float((1 - 1 / (1 + A_ * bump)).sum()) < extra:
                lo_ = A_
            else:
                hi_ = A_
        speed[hit - ns - nf:hit - ns] = 1 + A_ * bump
        speed[hit - ns:hit] = slow
    outF = np.zeros(N + 2)
    outF[1] = 1.0
    for x_ in range(2, N + 2):
        outF[x_] = outF[x_ - 1] + 1.0 / speed[x_ - 1]
    XS = np.arange(N + 2, dtype=np.float64)


    def Fv(x):
        x = np.asarray(x, dtype=np.float64)
        y = np.interp(x, XS, outF)
        y = np.where(x > N + 1, outF[-1] + (x - (N + 1)), y)
        return np.where(x < 0, x, y)


    def Fm(x):
        return float(Fv(x))


    for act in bpy.data.actions:
        for fc in act.fcurves:
            n_ = len(fc.keyframe_points)
            if not n_:
                continue
            for attr in ("co", "handle_left", "handle_right"):
                arr = np.empty(2 * n_, dtype=np.float32)
                fc.keyframe_points.foreach_get(attr, arr)
                arr[0::2] = Fv(arr[0::2])
                fc.keyframe_points.foreach_set(attr, arr)
            fc.update()
    for m in scene.timeline_markers:
        m.frame = int(round(Fm(m.frame)))
    N_OUT = int(round(Fm(N)))
    scene.frame_end = N_OUT
    print(f"slow-mo: {len(SLOWMO)} lead-ins, {N} story frames -> {N_OUT} output frames ({N_OUT / FPS:.1f} s)")
    pr.Fv, pr.Fm, pr.N_OUT = Fv, Fm, N_OUT
