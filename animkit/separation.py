"""Bake the characters, then keep their bodies from passing through each other (except in grapples)."""
import math
import os
import random
import wave

import bpy
import numpy as np
from mathutils import Quaternion, Vector

from .core import clamp, copy_pose, smooth


def bake_apart(pr):
    G, P = pr.order
    events, TOP, N, FPS, scene = pr.events, pr.top, pr.N, pr.fps, pr.scene
    for f, nm in ((G, "KeyedFight_" + G.tag), (P, "KeyedFight_" + P.tag)):
        f.bake(nm)
    # bodies overlapping? push both apart along the line between them (smoothed), then bake again
    PAIRS = (("head", "head", 1.6), ("head", "chest", 1.65), ("chest", "head", 1.65), ("chest", "chest", 2.2),
             ("pel", "pel", 2.0), ("head", "pel", 1.45), ("pel", "head", 1.45), ("ut", "ut", 2.0))
    GRAPPLE = pr.grapple                                                     # contact is the point here
    push = np.zeros(N + 2, dtype=np.float32)
    dirs = np.zeros((N + 2, 2), dtype=np.float32)
    grounded = lambda f, t: f.rec["pel"][t].z - TOP > 0.9                 # skip frames where someone is down
    for t in range(1, N + 1):
        if any(g0 <= t <= g1 for g0, g1 in GRAPPLE) or not (grounded(G, t) and grounded(P, t)):
            continue
        need = 0.0
        for pa_, pb2, mn in PAIRS:
            need = max(need, mn - (P.rec[pb2][t] - G.rec[pa_][t]).length)
        if need > 0:
            gp_, pp_ = G.rec["pel"][t], P.rec["pel"][t]
            v = Vector((pp_.x - gp_.x, pp_.y - gp_.y))
            v = v.normalized() if v.length > 1e-3 else Vector((1, 0))
            push[t] = need
            dirs[t] = (v.x, v.y)
    k = np.exp(-np.linspace(-2.2, 2.2, 21) ** 2)
    k /= k.max()
    sm = np.zeros(N + 2, dtype=np.float32)
    for t in np.nonzero(push)[0]:                                          # grow every push into a soft bump
        for j, w in enumerate(k):
            tt_ = t + j - 10
            if 1 <= tt_ <= N:
                sm[tt_] = max(sm[tt_], push[t] * w)
    for t in range(1, N + 1):                                              # carry directions into the soft edges
        if not push[t] and sm[t] > 0:
            near = [t + o for o in range(-10, 11) if 1 <= t + o <= N and push[t + o]]
            dirs[t] = dirs[min(near, key=lambda q: abs(q - t))]
    G.offset = np.zeros((N + 2, 2), dtype=np.float32)
    P.offset = np.zeros((N + 2, 2), dtype=np.float32)
    G.offset[:] = -dirs * (sm[:, None] * 0.55)
    P.offset[:] = dirs * (sm[:, None] * 0.55)
    print(f"separation pass: {int((push > 0).sum())} frames overlapped, worst {push.max():.2f} studs")
    hit = [int(t) for t in np.nonzero(push)[0]]
    if hit:
        runs, r0 = [], hit[0]
        for a_, b_ in zip(hit, hit[1:] + [None]):
            if b_ != a_ + 1:
                runs.append(f"{r0}-{a_}" if a_ > r0 else f"{r0}")
                r0 = b_
        print("  overlapping frames: " + ", ".join(runs[:12]))
    for f, nm in ((G, "KeyedFight_" + G.tag), (P, "KeyedFight_" + P.tag)):
        f.bake(nm)
    for e in events:                                                       # effects follow the pushed bodies
        tq = min(N, max(1, e["frame"]))
        df = P if e["attacker"] == G.tag else G
        e["pos"] = e["pos"] + Vector((df.offset[tq][0], df.offset[tq][1], 0))
    print(f"keyed fight: {N} frames ({N / FPS:.1f} s), {len(events)} events, keys G={len(G.keys)} P={len(P.keys)}")
    for e in events:
        print(f"  EVENT f{e['frame']:5d} {e['kind']:9s} by {e['attacker']} power {e['power']}")
