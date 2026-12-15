"""
Hand-keyed (pose-to-pose) boxing fight: FighterA vs fighter_b, FighterA wins.

  blender -b boxing_ring.blend -P keyed_fight.py -- <out.blend> <out_audio.wav>

No mocap. Every move is a few authored poses (anticipation -> impact -> hit-stop -> follow-through
-> recover) with snappy easing; fists land on the opponent's real position; feet stay planted.
On top: hit-stop, impact frames, shockwaves / sparks / fist trails / dust, crash zooms, camera
shake, cuts on the hits, and a slow-motion finisher.
"""
import math
import os
import random
import sys
import wave

import bpy
import numpy as np
from mathutils import Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from keyed_core import GUARD, GUARD_BODY, Fighter, V, clamp, copy_pose, smooth  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:]
OUT, OUT_WAV = argv[0], argv[1]
HERE = os.path.dirname(os.path.abspath(bpy.data.filepath))
MUSIC = os.path.join(HERE, "music_tryme.wav")         # "Try me!" (CC0, OpenGameArt), 87 BPM

scene = bpy.context.scene
FPS = 60
BEAT = FPS * 60 / 128
TOP = scene["ring_top"]
MAXF = 3000
random.seed(4)
scene.render.fps = FPS


SLOW = 1.4                                    # pacing: spacing between moves after the opening


def warp(k):
    return k if k <= 3 else 3 + (k - 3) * SLOW


def b(k):
    return int(round(warp(k) * BEAT)) + 1


def binv(fr):
    w = (fr - 1) / BEAT
    return w if w <= 3 else 3 + (w - 3) / SLOW


RIGS = [bpy.data.objects[n] for n in scene["rig_order"]]
G = Fighter("G", RIGS[0], TOP, MAXF)
P = Fighter("P", RIGS[1], TOP, MAXF)
G.opp, P.opp = P, G
events = []          # dicts: frame, kind, pos, dir, attacker, power, hs, hand


def xy(p):
    return Vector((p["x"], p["y"], 0))


def aim_dir(a, t):
    v = xy(a.opp.pose_at(t)) - xy(a.pose_at(t))
    return v.normalized() if v.length > 1e-4 else Vector((1, 0, 0))


# ---------------------------------------------------------------- pose library
RELAX = dict(h=0.99, lean=0, roll=0, ptw=-8, clean=2, croll=0, ctw=0, hpitch=0, hyaw=0, hroll=0, look=1,
             Lh=V((0.06, 0.10, -0.86)), Rh=V((-0.06, 0.08, -0.86)), Le=V((-0.3, -1, -0.3)), Re=V((0.3, -1, -0.3)),
             Lf=V((-0.2, 0.06, 0)), Rf=V((0.2, -0.06, 0)), Lfy=6, Rfy=-14, Lwk=0, Rwk=0, free=0, air=0, fz=0)

STRIKES = {
    "jab": dict(hand="L", lead=5, wind=4, target="face", reach=0.95, thru="fwd", recoil="face",
                antic=dict(ptw=-24, ctw=0, lean=5, Lh=V((0.36, 0.36, 0.12))),
                hit=dict(ptw=-44, ctw=-26, lean=13, clean=8, h=0.90),
                ext=V((0.1, 0.95, 0.1)), pole=V((-0.5, -0.2, -1))),
    "cross": dict(hand="R", lead=6, wind=5, target="face", reach=0.95, thru="fwd", recoil="face",
                  antic=dict(ptw=-46, ctw=-20, lean=3, h=0.91, Rh=V((-0.5, 0.12, 0.08)), Re=V((0.8, -0.4, -0.6))),
                  hit=dict(ptw=6, ctw=36, lean=18, clean=10, h=0.86, Lh=V((0.5, 0.3, 0.14))),
                  ext=V((-0.1, 0.95, 0.08)), pole=V((0.6, -0.2, -0.8))),
    "hookL": dict(hand="L", lead=6, wind=6, target="cheekR", reach=0.64, thru="right", recoil="hookL",
                  antic=dict(ptw=-50, ctw=-22, h=0.88, lean=8, Lh=V((0.05, 0.42, 0.02)), Le=V((-1, -0.2, -0.2))),
                  hit=dict(ptw=0, ctw=30, h=0.90, lean=10),
                  ext=V((0.55, 0.55, 0.12)), pole=V((-1, -0.1, 0.1))),
    "hookR": dict(hand="R", lead=6, wind=6, target="cheekL", reach=0.64, thru="left", recoil="hookR",
                  antic=dict(ptw=-48, ctw=-24, h=0.90, lean=6, Rh=V((-0.1, 0.3, 0.02)), Re=V((1, -0.3, -0.1))),
                  hit=dict(ptw=14, ctw=46, lean=14, h=0.87, Lh=V((0.5, 0.3, 0.14))),
                  ext=V((-0.6, 0.5, 0.1)), pole=V((1, -0.1, 0.1))),
    "upperR": dict(hand="R", lead=6, wind=7, target="chin", reach=0.68, thru="up", recoil="upper",
                   antic=dict(h=0.76, lean=20, croll=12, ptw=-38, ctw=-14, Rh=V((-0.15, 0.28, -0.5)),
                              Re=V((0.4, -1, -0.2))),
                   hit=dict(h=1.0, lean=-2, croll=-4, ptw=4, ctw=30, clean=2, Lh=V((0.5, 0.3, 0.14))),
                   ext=V((-0.45, 0.5, 0.25)), pole=V((0.5, -1, -0.6))),
    "bodyL": dict(hand="L", lead=6, wind=6, target="liver", reach=0.66, thru="right", recoil="body",
                  antic=dict(h=0.80, lean=16, ptw=-50, ctw=-20, croll=-10, Lh=V((0.0, 0.35, -0.35)),
                             Le=V((-1, -0.3, -0.2))),
                  hit=dict(h=0.78, lean=18, ptw=-4, ctw=26, croll=-6),
                  ext=V((0.5, 0.5, -0.3)), pole=V((-1, -0.3, -0.1))),
    "bodyR": dict(hand="R", lead=6, wind=5, target="belly", reach=0.93, thru="fwd", recoil="body",
                  antic=dict(h=0.82, ptw=-46, ctw=-20, lean=8, Rh=V((-0.45, 0.1, -0.25)), Re=V((0.8, -0.5, -0.4))),
                  hit=dict(h=0.76, lean=24, ptw=6, ctw=34, clean=12, Lh=V((0.5, 0.3, 0.14))),
                  ext=V((-0.1, 0.93, -0.25)), pole=V((0.7, -0.2, -0.6))),
    "overR": dict(hand="R", lead=8, wind=9, target="cheekL", reach=0.86, thru="left", recoil="hookR",
                  antic=dict(ptw=-54, ctw=-30, lean=-4, h=0.95, Rh=V((-0.2, -0.25, 0.45)), Re=V((1, -0.5, 0.3)),
                             Lh=V((0.5, 0.45, 0.05))),
                  hit=dict(ptw=16, ctw=44, lean=24, h=0.84, croll=-8, Lh=V((0.4, 0.2, -0.1))),
                  ext=V((-0.3, 0.85, 0.0)), pole=V((1, 0, 0.4))),
    "spinR": dict(hand="R", lead=8, wind=10, target="face", reach=0.9, thru="right", recoil="hookL",
                  antic=dict(ptw=-10, ctw=-30, lean=4, h=0.86, Rh=V((-0.55, 0.1, 0.1)), Re=V((1, -0.3, 0))),
                  hit=dict(ptw=10, ctw=20, lean=12, h=0.88, Lh=V((0.4, 0.3, 0.1))),
                  ext=V((0.15, 0.92, 0.15)), pole=V((1, -0.2, 0.3))),
    "shove": dict(hand="R", both=True, lead=5, wind=6, target="chest", reach=0.62, thru="fwd", recoil="shove",
                  antic=dict(h=0.82, lean=16, clean=8, ptw=-10, ctw=0, Lh=V((0.25, 0.2, 0.0)), Rh=V((-0.25, 0.2, 0.0)),
                             Le=V((-1, -0.6, -0.3)), Re=V((1, -0.6, -0.3))),
                  hit=dict(h=0.84, lean=28, clean=10, ptw=-4, ctw=0),
                  ext=V((-0.12, 0.7, 0.0)), pole=V((1, -0.4, -0.5))),
}
LOOSE = dict(Lh=V((0.25, 0.36, -0.12)), Rh=V((-0.32, 0.28, -0.16)))
RECOIL = {
    "face": dict(hpitch=-34, clean=-14, lean=-9, h=0.96, **LOOSE),
    "hookL": dict(hyaw=52, hroll=-14, ctw=14, croll=-10, clean=-4, lean=-4, h=0.94, **LOOSE),
    "hookR": dict(hyaw=-52, hroll=14, ctw=-30, croll=10, clean=-4, lean=-4, h=0.94, **LOOSE),
    "upper": dict(hpitch=-58, clean=-22, lean=-12, h=1.03, air=0.22, fz=0.22,
                  Lh=V((0.1, 0.3, -0.3)), Rh=V((-0.15, 0.28, -0.32))),
    "body": dict(clean=34, lean=14, hpitch=22, h=0.82, Lh=V((0.5, 0.28, -0.42)), Rh=V((-0.55, 0.26, -0.42))),
    "shove": dict(clean=-20, lean=-16, hpitch=-14, h=0.92, Lh=V((0.4, 0.5, 0.1)), Rh=V((-0.45, 0.5, 0.1))),
}
STAGGER = dict(h=0.94, lean=0, clean=4, croll=0, roll=0, hpitch=-6, hyaw=0, hroll=0, air=0, fz=0,
               ptw=-30, ctw=-6, Lh=V((0.35, 0.40, 0.0)), Rh=V((-0.45, 0.30, -0.02)))
DODGE = {
    "slipL": dict(roll=-8, croll=-24, h=0.86, lean=12, clean=14),
    "slipR": dict(roll=8, croll=24, h=0.86, lean=12, clean=14),
    "duck": dict(h=0.64, lean=22, clean=26, hpitch=-22),
    "sway": dict(lean=-22, clean=-16, h=0.95, hpitch=12),
}
BLOCK = {
    "high": dict(Lh=V((0.52, 0.40, 0.24)), Rh=V((-0.62, 0.36, 0.24)), Le=V((-0.1, -0.2, -1)), Re=V((0.1, -0.2, -1)),
                 clean=16, lean=9, h=0.89, ptw=-14, ctw=-2, hpitch=14),
    "low": dict(Lh=V((0.48, 0.34, -0.22)), Rh=V((-0.58, 0.30, -0.22)), Le=V((-0.3, -0.6, -1)), Re=V((0.3, -0.6, -1)),
                clean=22, lean=12, h=0.84, ptw=-14, ctw=-2, hpitch=16),
}


# push every pose further from the neutral guard: bigger twists, leans and dips, and a wide planted stance on hits
BIG = 1.3
ANGLES = ("ptw", "ctw", "lean", "clean", "croll", "roll", "hpitch", "hyaw", "hroll", "h")


def _big(d):
    for k in ANGLES:
        if k in d:
            d[k] = GUARD[k] + (d[k] - GUARD[k]) * BIG


for _S in STRIKES.values():
    _big(_S["antic"])
    _big(_S["hit"])
    _S["hit"].update(Lf=V((-0.25, 0.50, 0)), Rf=V((0.32, -0.52, 0)))
for _d in list(DODGE.values()) + list(RECOIL.values()):
    _big(_d)


def place(a, pose, hand, tgt, reach, along):
    """Slide the attacker's hips along `along` until the striking shoulder is `reach` arms from tgt."""
    for _ in range(8):
        sh = a.points(pose)["sh" + hand]
        v = tgt - sh
        want = math.sqrt(max(0.04, (reach * a.ARM) ** 2 - v.z ** 2))
        shift = Vector((v.x, v.y, 0)).dot(along) - want
        pose["x"] += along.x * shift
        pose["y"] += along.y * shift
    return pose


def strike(a, t, name, result="hit", dodge="slipL", power=1.0, lead=None, wind=None, hs=None, kb=None,
           recover=14, ease="in", target=None, dodge_lead=9, big=False, spin=False):
    """a throws `name`, landing at frame t. The opponent is hit, blocks, or dodges."""
    d = a.opp
    S = STRIKES[name]
    hand = S["hand"]
    lead = lead or S["lead"]
    wind = S["wind"] if wind is None else wind
    target = target or S["target"]
    if hs is None:
        hs = {"hit": int(round(3 + 3 * power)), "block": 2, "dodge": 0}[result]
    t0 = max(a.lock + 1, t - lead - wind)
    ta = max(t0 + 1, t - lead)
    along = aim_dir(a, t0)
    side = Vector((along.y, -along.x, 0))                 # the attacker's right
    thru = {"fwd": along, "up": Vector((0, 0, 1)), "right": side, "left": -side}[S["thru"]]

    # ---- defender gets ready (or doesn't)
    low = target in ("belly", "liver", "spleen")
    if result == "dodge":
        ds = max(d.lock + 1, t - dodge_lead)
        tgt = d.points(d.pose_at(ds))[target] + along * 0.45        # where the head was: punch through it
        d.K(ds, "io")
        shift = {"slipL": -0.28, "slipR": 0.28}.get(dodge, 0.0)     # own left / right
        dp = d.pose_at(ds)
        dside = Vector((-along.y, along.x, 0))                      # the defender's right
        d.K(max(ds + 1, t - 2), "out", x=dp["x"] + dside.x * shift, y=dp["y"] + dside.y * shift, **DODGE[dodge])
        d.K(t + 5, "lin")
        d.guard(t + 17, "io")
    elif result == "block":
        ds = max(d.lock + 1, t - 8)
        d.K(ds, "io")
        pb = d.K(max(ds + 1, t - 1), "out", **BLOCK["low" if low else "high"])
        pt = d.points(pb)
        tgt = (pt["fistL"] + pt["fistR"]) / 2 - along * 0.32
        d.K(t + hs, "lin")
        push = (0.35 if kb is None else kb) * power
        d.K(t + hs + 4, "out", meta={"slide": push > 0.8}, x=pb["x"] + along.x * push, y=pb["y"] + along.y * push,
            lean=3, clean=8)
        d.guard(t + hs + 17, "io")
        d.lock = t + hs
        d.jitter.append((t, t + hs, 0.02 * power))
    else:
        dp = d.K(max(d.lock + 1, t), "lin")
        tgt = d.points(dp)[target] - along * 0.28 - (thru * 0.1 if S["thru"] in ("up",) else Vector())
        R = RECOIL[S["recoil"]]
        d.K(t + hs, "lin", **{k: dp[k] + (v - dp[k]) * 0.3 for k, v in R.items()})
        push = (kb if kb is not None else {"face": 1.4, "hookL": 1.25, "hookR": 1.25, "upper": 1.5,
                                           "body": 0.8}[S["recoil"]]) * power
        knock = along + (thru * 0.5 if S["thru"] in ("left", "right") else Vector())
        d.K(t + hs + 3, "out", meta={"slide": True}, x=dp["x"] + knock.x * push * 0.5,
            y=dp["y"] + knock.y * push * 0.5, **{k: dp[k] + (v - dp[k]) * min(1.25, 0.8 + 0.3 * power)
                                                 for k, v in R.items()})
        d.K(t + hs + 14, "out", x=dp["x"] + knock.x * push, y=dp["y"] + knock.y * push, **STAGGER)
        d.guard(t + hs + 28, "io")
        d.lock = t + hs
        d.jitter.append((t, t + hs, 0.03 * power))
        d.bump("Head" if not low else "UpperTorso", t, True, 0.1 * power, decay=12)
        d.bump("UpperTorso", t, True, 0.05 * power, decay=12)

    # ---- attacker: anticipation -> impact -> hold -> follow-through -> recover
    a.K(t0, "io")
    pa = a.pose_at(t0)
    y0 = pa["yaw"]
    antic = dict(S["antic"])
    if spin:                                                  # a full turn: back to the opponent, then the backfist
        antic["yaw"] = y0 + 150
    a.K(ta, "out", x=pa["x"] - along.x * 0.18, y=pa["y"] - along.y * 0.18, **antic)
    if spin:
        a.K((ta + t) // 2, "lin", yaw=y0 + 262)
    pi = copy_pose(a.pose_at(ta))
    pi.update({k: (v.copy() if isinstance(v, Vector) else v) for k, v in S["hit"].items()})
    if spin:
        pi["yaw"] = y0 + 360
    place(a, pi, hand, tgt, S["reach"], along)
    ch = dict(S["hit"])
    ch.update({hand + "h": S["ext"], hand + "w": tgt, hand + "wk": 1.0, hand + "e": S["pole"]})
    if S.get("both"):                                         # two-handed: one palm either side of the target
        ch.update(Rw=tgt + side * 0.32, Lh=V((-S["ext"].x, S["ext"].y, S["ext"].z)), Lw=tgt - side * 0.32, Lwk=1.0,
                  Le=V((-S["pole"].x, S["pole"].y, S["pole"].z)))
    if spin:
        ch["yaw"] = y0 + 360
    a.K(t, ease, x=pi["x"], y=pi["y"], **ch)
    if hs:
        a.K(t + hs, "lin")
    if result == "hit":
        ft = {hand + "w": tgt + thru * 0.4 + along * 0.1}
        if S.get("both"):
            ft = dict(Rw=tgt + side * 0.32 + along * 0.6, Lw=tgt - side * 0.32 + along * 0.6)
        a.K(t + hs + 3, "out", **ft)
    elif result == "dodge":
        a.K(t + 4, "out", **{hand + "w": tgt + thru * 0.45, "lean": pi["lean"] + 6})
    a.K(t + hs + 7, "lin")                                   # hold the finished pose...
    a.guard(t + hs + 7 + max(6, recover - 7), "out")         # ...then snap back to the guard
    a.lock = t + hs
    a.bump(("Left" if hand == "L" else "Right") + "LowerArm", t - 1, True, -0.25, attack=3, decay=3)
    kind = {"hit": "body" if low else "face", "block": "block", "dodge": "miss"}[result]
    if result == "hit" and (big or power >= 1.25):
        kind = "big"
    events.append(dict(frame=t, kind=kind, pos=tgt.copy(), dir=along.copy(), attacker=a.tag, power=power,
                       hs=hs, hand=hand, thru=thru.copy(), tags=(["spin"] if spin else [])))
    return tgt


def _leg(a, p, s_, A):
    """Free-leg channel that puts side s_'s ankle at world point A in pose p; also the reach in leg lengths."""
    t_ = a.torso(p)
    hj = t_["pel"] + t_["Qp"] @ a.o_hip[s_]
    v = A - hj
    return t_["Qp"].inverted() @ v / a.LEG, v.length / a.LEG


def _stand(a, p, s_, A, reach=0.95):
    """Set p's hip height so the standing leg (s_) is nearly straight down to A; returns its channel."""
    lo, hi = 0.45, 1.05
    for _ in range(22):
        p["h"] = (lo + hi) / 2
        _, r = _leg(a, p, s_, A)
        if r > reach:
            hi = p["h"]
        else:
            lo = p["h"]
    return _leg(a, p, s_, A)[0]


def spin_kick(a, t, power=1.4, kb=1.6, hs=None, kick="R", target="belly"):
    """Spinning back kick: turn the back on the opponent, then drive the heel straight back into his gut."""
    d = a.opp
    st = "L" if kick == "R" else "R"
    hs = int(round(3 + 3 * power)) if hs is None else hs
    t0 = max(a.lock + 1, t - 26)
    a.K(t0, "io")
    along = aim_dir(a, t0)
    side = Vector((along.y, -along.x, 0))
    y0 = a.pose_at(t0)["yaw"]
    # ---- the defender eats it
    dp = d.K(max(d.lock + 1, t), "lin")
    tgt = d.points(dp)[target] - along * 0.22
    R = RECOIL["body"]
    d.K(t + hs, "lin", **{k: dp[k] + (v - dp[k]) * 0.3 for k, v in R.items()})
    push = kb * power
    d.K(t + hs + 3, "out", meta={"slide": True}, x=dp["x"] + along.x * push * 0.5, y=dp["y"] + along.y * push * 0.5,
        **{k: dp[k] + (v - dp[k]) * 1.25 for k, v in R.items()})
    d.K(t + hs + 16, "out", x=dp["x"] + along.x * push, y=dp["y"] + along.y * push, **STAGGER)
    d.guard(t + hs + 30, "io")
    d.lock = t + hs
    d.jitter.append((t, t + hs, 0.03 * power))
    d.bump("UpperTorso", t, True, 0.12 * power, decay=12)
    # ---- impact pose: back to him, chest low, the heel in his belly
    ARMS = dict(Lh=V((0.35, 0.55, 0.05)), Rh=V((0.05, 0.35, 0.35)), Le=V((-1, -0.3, -0.3)), Re=V((1, -0.5, 0.0)))
    pi = copy_pose(a.pose_at(t0))
    pi.update(yaw=y0 + 180, lean=40, clean=10, ptw=0, ctw=0, roll=0, croll=8, look=0.0, hyaw=-72, hpitch=10, hroll=-8,
              free=1.0, air=0.0, fz=0.0, Lwk=0.0, Rwk=0.0, **ARMS)
    dist = 1.6
    for _ in range(6):                                   # slide in until the kick lands with the leg straight
        pi["x"], pi["y"] = tgt.x - along.x * dist, tgt.y - along.y * dist
        plant = Vector((pi["x"], pi["y"], a.ground + a.footh)) - along * 0.12
        pi[st + "k"] = _stand(a, pi, st, plant)
        kk, r = _leg(a, pi, kick, tgt)
        dist -= (r - 0.97) * a.LEG * 0.8
    pi[kick + "k"] = kk
    # ---- anticipation: step in and start the turn (feet still planted)
    ta = t0 + max(4, (t - t0) * 2 // 5)
    a.K(ta, "out", x=pi["x"] + along.x * 0.25, y=pi["y"] + along.y * 0.25, yaw=y0 + 95, h=0.84, lean=12, clean=8,
        ptw=0, ctw=-10, look=1.0, hyaw=0, Lh=V((0.3, 0.4, 0.15)), Rh=V((-0.3, 0.4, 0.2)))
    # ---- chamber: knee up, back nearly on him, head over the shoulder
    tc_ = t - 6
    pc = copy_pose(pi)
    pc.update(yaw=y0 + 158, lean=18, clean=8, hyaw=-60)
    pc[st + "k"] = _stand(a, pc, st, plant)
    pc[kick + "k"] = V((0.16 if kick == "R" else -0.16, 0.12, -0.42))
    a.K(tc_, "in2", **{k: pc[k] for k in ("x", "y", "yaw", "h", "lean", "clean", "ptw", "ctw", "roll", "croll", "look",
                                         "hyaw", "hpitch", "hroll", "free", st + "k", kick + "k", "Lh", "Rh", "Le", "Re")})
    # ---- the kick
    a.K(t, "snap", **{k: pi[k] for k in ("x", "y", "yaw", "h", "lean", "clean", "croll", "hyaw", "hpitch", "hroll",
                                        st + "k", kick + "k")})
    a.K(t + hs, "lin")
    # ---- re-chamber, then land and keep turning to face him again
    pr = copy_pose(a.pose_at(t + hs))
    pr.update(yaw=y0 + 205, lean=12, clean=6, hyaw=-40)
    pr[st + "k"] = _stand(a, pr, st, plant)
    a.K(t + hs + 6, "out", yaw=pr["yaw"], lean=pr["lean"], clean=pr["clean"], hyaw=pr["hyaw"], h=pr["h"],
        **{st + "k": pr[st + "k"], kick + "k": V((0.16 if kick == "R" else -0.16, 0.05, -0.5))})
    a.K(t + hs + 14, "in2", meta={"replant": True}, yaw=y0 + 300, free=0.0, h=0.88, lean=6, clean=6, look=1.0, hyaw=0,
        hpitch=6, hroll=0, croll=0, Lk=GUARD["Lk"], Rk=GUARD["Rk"])
    a.guard(t + hs + 24, "out")
    a.lock = t + hs + 14
    a.bump("UpperTorso", t - 1, True, -0.12, attack=3, decay=4)
    events.append(dict(frame=t, kind="big", pos=tgt.copy(), dir=along.copy(), attacker=a.tag, power=power,
                       hs=hs, hand="footR" if kick == "R" else "footL", thru=side.copy(),
                       tags=["spin", "kick"]))
    return tgt


def lying(f, **ch):
    """Flat on the back on the canvas."""
    d = dict(free=1.0, look=0.0, lean=-88, clean=-2, croll=0, ctw=0, ptw=0, roll=0, hpitch=-6, hyaw=0, hroll=0,
             h=0.52 / f.pelH, air=0.0, fz=0.0, Lwk=0.0, Rwk=0.0,
             Lh=V((-0.72, -0.05, 0.25)), Rh=V((0.62, -0.05, -0.2)), Le=V((-1, -0.4, 0)), Re=V((1, -0.4, 0)),
             Lk=V((-0.24, 0.03, -0.97)), Rk=V((0.3, 0.12, -0.9)))
    d.update(ch)
    return d


def grab_throw(a, tg, arc_deg=150.0, radius=2.6):
    """a grabs the opponent by the shoulders, swings him round his hip and slams him onto his back."""
    d = a.opp
    t0 = max(a.lock + 1, d.lock + 1, tg - 12)
    a.K(t0, "io")
    d.K(t0, "io")
    along = aim_dir(a, t0)
    dpos = xy(d.pose_at(t0))
    apos = dpos - along * 1.75
    d.K(tg, "lin", hpitch=-16, clean=-8, h=0.9, **LOOSE)
    dpt = d.points(d.pose_at(tg))
    a.K(tg, "in", meta={"slide": True}, x=apos.x, y=apos.y, h=0.84, lean=16, clean=10, ptw=-6, ctw=0,
        Lh=V((0.3, 0.6, 0.25)), Rh=V((-0.3, 0.6, 0.25)), Lw=dpt["shR"], Rw=dpt["shL"], Lwk=1.0, Rwk=1.0,
        Le=V((-1, -0.4, -0.4)), Re=V((1, -0.4, -0.4)))
    a.K(tg + 4, "lin")
    d.K(tg + 4, "lin")
    a0 = math.atan2(dpos.y - apos.y, dpos.x - apos.x)
    tland = tg + 22
    stages = ((tg + 10, 0.45, dict(air=1.0, lean=-30, clean=-10, h=0.95, free=1.0, look=0.0, hpitch=-20,
                                   Lh=V((-0.3, 0.3, 0.6)), Rh=V((0.3, 0.3, 0.6)), Lk=V((-0.2, 0.5, -0.8)),
                                   Rk=V((0.2, 0.3, -0.9)))),
              (tg + 16, 0.8, dict(air=0.85, lean=-72, clean=-6, Lk=V((-0.2, 0.7, -0.6)), Rk=V((0.2, 0.6, -0.7)))),
              (tland, 1.0, lying(d)))
    for fr, u, ch in stages:
        ang = a0 + math.radians(arc_deg) * u
        pos = apos + Vector((math.cos(ang), math.sin(ang), 0)) * (1.75 + (radius - 1.75) * u)
        d.K(fr, "io" if u < 1 else "in2", yaw=math.degrees(ang) + 180, x=pos.x, y=pos.y, **ch)
    for fr, u, lean in ((tg + 10, 0.45, -6), (tg + 16, 0.8, 18), (tland, 1.0, 34)):
        ang = a0 + math.radians(arc_deg) * u
        pt = d.points(d.pose_at(fr))
        a.K(fr, "io", yaw=math.degrees(ang), lean=lean, clean=lean * 0.6, h=0.8, ptw=0,
            Lw=pt["shR"] if u < 1 else pt["chest"] + Vector((0, 0, 0.2)),
            Rw=pt["shL"] if u < 1 else pt["chest"] + Vector((0, 0, 0.2)))
    a.K(tland + 4, "lin", meta={"keep_yaw": True})
    a.K(tland + 10, "out", meta={"keep_yaw": True}, Lwk=0.0, Rwk=0.0, lean=10, clean=6, h=0.88)
    a.lock = d.lock = tland
    land = xy(d.pose_at(tland))
    events.append(dict(frame=tland, kind="throwland", pos=Vector((land.x, land.y, TOP)), dir=along.copy(),
                       attacker=a.tag, power=1.4, hs=4, hand="R", thru=Vector((0, 0, -1)), tags=[]))
    return tland, land


def ground_slam(a, ts, target, roll_dir):
    """a leaps and hammers both fists into the canvas where the opponent lies; he rolls away just in time."""
    d = a.opp
    along = Vector((target.x, target.y, 0)) - xy(a.pose_at(a.lock + 1))
    along = along.normalized() if along.length > 1e-3 else aim_dir(a, ts)
    side = Vector((along.y, -along.x, 0))
    spot = target - along * 1.05
    a.K(max(a.lock + 1, ts - 30), "out", meta={"keep_yaw": True})
    a.K(ts - 16, "io", meta={"keep_yaw": True}, x=spot.x - along.x * 0.4, y=spot.y - along.y * 0.4, h=0.72,
        lean=18, clean=10, Lwk=0.0, Rwk=0.0, Lh=V((0.2, 0.3, -0.5)), Rh=V((-0.2, 0.3, -0.5)))
    a.K(ts - 7, "out", meta={"keep_yaw": True}, x=spot.x - along.x * 0.15, y=spot.y - along.y * 0.15, air=1.1,
        fz=1.1, h=1.0, lean=-12, clean=-14, hpitch=-10, Lh=V((0.25, 0.15, 0.95)), Rh=V((-0.25, 0.15, 0.95)),
        Le=V((-1, -0.2, 0.3)), Re=V((1, -0.2, 0.3)))
    slam_pt = Vector((target.x, target.y, TOP + 0.18))
    a.K(ts, "in", meta={"keep_yaw": True}, x=spot.x, y=spot.y, air=0.0, fz=0.0, h=0.7, lean=44, clean=30,
        hpitch=22, Lw=slam_pt - side * 0.16, Rw=slam_pt + side * 0.16, Lwk=1.0, Rwk=1.0,
        Lh=V((0.15, 0.6, -0.6)), Rh=V((-0.15, 0.6, -0.6)))
    a.K(ts + 6, "lin", meta={"keep_yaw": True})
    a.K(ts + 12, "out", meta={"keep_yaw": True}, Lwk=0.0, Rwk=0.0, lean=24, clean=14, h=0.78)
    a.lock = ts + 6
    a.jitter.append((ts, ts + 6, 0.025))
    # the opponent: lies there, rolls aside at the last moment, stays down, then drags himself up
    d.K(ts - 10, "lin", meta={"keep_yaw": True})
    rp = target + roll_dir * 0.9
    d.K(ts - 5, "out", meta={"keep_yaw": True}, x=rp.x, y=rp.y, roll=70, lean=-60)
    rp = target + roll_dir * 1.9
    d.K(ts + 2, "io", meta={"keep_yaw": True}, x=rp.x, y=rp.y, **lying(d))
    d.K(ts + 30, "io", meta={"keep_yaw": True}, **lying(d, hpitch=-14, roll=8))           # winded
    d.K(ts + 50, "io", meta={"keep_yaw": True}, **lying(d, hpitch=4, roll=-6, clean=8))
    # up onto an elbow
    d.K(ts + 72, "io", meta={"keep_yaw": True}, free=1.0, h=0.5 / d.pelH, lean=-52, clean=14, roll=-14, hpitch=14,
        Lh=V((-0.55, -0.35, -0.35)), Rh=V((0.4, 0.1, 0.1)), Lk=V((-0.2, 0.55, -0.6)), Rk=V((0.25, 0.75, -0.45)))
    # sitting, hand on the canvas
    d.K(ts + 92, "io", meta={"keep_yaw": True}, free=1.0, h=0.62 / d.pelH, lean=-14, clean=16, roll=0, hpitch=26,
        Lh=V((-0.45, -0.1, -0.75)), Rh=V((0.35, 0.3, -0.45)), Lk=V((-0.25, 0.75, -0.25)), Rk=V((0.25, 0.6, -0.5)))
    # onto one knee
    d.K(ts + 114, "io", meta={"keep_yaw": True}, free=1.0, h=0.62, lean=22, clean=18, hpitch=24,
        Lh=V((0.05, 0.45, -0.5)), Rh=V((-0.2, 0.2, -0.75)), Lk=V((-0.22, 0.42, -0.82)), Rk=V((0.25, -0.62, -0.5)))
    d.K(ts + 132, "io", meta={"keep_yaw": True}, free=1.0, h=0.66, lean=16, clean=14, hpitch=12,
        Lh=V((0.05, 0.42, -0.45)), Rh=V((-0.15, 0.25, -0.7)), Lk=V((-0.22, 0.4, -0.84)), Rk=V((0.25, -0.6, -0.52)))
    # pushes up, unsteady
    d.K(ts + 152, "out", meta={"replant": True}, free=0.0, h=0.86, lean=18, clean=12, hpitch=20, roll=4,
        Lh=V((0.25, 0.25, -0.6)), Rh=V((-0.25, 0.25, -0.65)), Lk=GUARD["Lk"], Rk=GUARD["Rk"])
    d.K(ts + 170, "io", h=0.9, lean=8, clean=6, hpitch=12, roll=-3)
    d.lock = ts + 172
    # Kindred gets up off the canvas, backs off and waits for him
    side_ = Vector((along.y, -along.x, 0))
    back = spot - along * 1.6 - side_ * 0.6
    a.K(ts + 30, "io", meta={"keep_yaw": True}, lean=10, clean=6, h=0.86, Lwk=0.0, Rwk=0.0,
        Lh=V((0.2, 0.25, -0.6)), Rh=V((-0.2, 0.25, -0.6)))
    a.K(ts + 62, "io", x=back.x, y=back.y, h=0.97, lean=0, clean=-4, hpitch=-6, ptw=-10, **LOOSE)
    back2 = back - along * 1.4
    a.K(ts + 96, "io", x=back2.x, y=back2.y, h=0.98, hroll=8, hyaw=-6)
    a.K(ts + 130, "io", hroll=-6, hyaw=4, h=0.97)
    a.guard(ts + 160, "io")
    a.lock = ts + 160
    events.append(dict(frame=ts, kind="slam", pos=Vector((target.x, target.y, TOP)), dir=along.copy(),
                       attacker=a.tag, power=2.0, hs=6, hand="R", thru=Vector((0, 0, -1)), tags=[]))
    return ts + 170


def stage(t):
    g, p = xy(G.pose_at(t)), xy(P.pose_at(t))
    v = p - g
    return (g + p) / 2, math.atan2(v.y, v.x), v.length


def bounce(t0, t1, sep=None, rot=0.0, shift=(0, 0), every=30, amp=0.022, center=None):
    """Both hold their guard, bouncing on their toes, while they circle / close / open the distance."""
    t0 = max(t0, G.lock + 1, P.lock + 1)
    mid0, a0, s0 = stage(t0)
    sep = s0 if sep is None else sep
    t1 = max(t1, t0 + 4)
    ts = list(range(t0, t1, every)) + [t1]
    for i, t in enumerate(ts):
        u = smooth((t - t0) / max(1, t1 - t0))
        ang = a0 + math.radians(rot) * u
        if center is None:                                   # drift back toward the middle of the ring
            goal = mid0 * 0.35 + Vector((shift[0], shift[1], 0))
        else:
            a1 = a0 + math.radians(rot)
            goal = Vector((math.cos(a1), math.sin(a1), 0)) * center
        mid = mid0.lerp(goal, u)
        s = s0 + (sep - s0) * u
        ax = Vector((math.cos(ang), math.sin(ang), 0))
        for f, sg in ((G, -1), (P, 1)):
            pos = mid + ax * (sg * s / 2)
            up = (i + (0 if f is G else 1)) % 2
            f.guard(t, "io", x=pos.x, y=pos.y, h=0.93 + (amp if up else -amp * 0.7),
                    Lh=GUARD["Lh"] + V((0, 0, 0.02 if up else -0.02)),
                    Rh=GUARD["Rh"] + V((0, 0, 0.02 if up else -0.015)))


# ================================================================ THE FIGHT
# -- opening: stare-down, snap into guard, close the distance
G.K(1, **RELAX, x=-5.4, y=0.4)
P.K(1, **RELAX, x=5.4, y=-0.4)
G.K(b(1.2), "io")
G.K(b(1.7), "io", hroll=20, hyaw=-8)                     # FighterA cracks his neck
G.K(b(2.2), "out", hroll=-16, hyaw=6)
G.K(b(2.7), "io", hroll=0, hyaw=0)
P.K(b(1.0), "io")
for i in range(4):                                         # fighter_b bounces on his toes, shakes out his arms
    P.K(b(1.0) + 12 + i * 14, "io", h=0.955 + 0.03 * (i % 2), Lh=V((0.08, 0.14, -0.80 - 0.04 * (i % 2))),
        Rh=V((-0.08, 0.12, -0.84 + 0.04 * (i % 2))))
for f in (G, P):
    f.K(b(3) - 9, "io")
    f.K(b(3) - 4, "out", h=0.84, lean=10)                  # dip...
    f.guard(b(3) + 3, "back", meta={"replant": True})      # ...and snap up into the guard
events.append(dict(frame=b(3) + 1, kind="stomp", pos=Vector((0, 0, TOP)), dir=Vector((1, 0, 0)), attacker="G",
                   power=0.5, hs=0, hand="L", thru=Vector((0, 0, 1))))
bounce(b(3) + 10, b(5.6), sep=5.6, rot=24, shift=(0.3, -0.5))

# -- first chain: no pauses, every half beat something lands, misses or gets blocked
strike(P, b(6), "jab", "dodge", dodge="slipL")
strike(P, b(6.5), "cross", "block", power=1.0)
strike(G, b(7), "bodyL", "hit", power=0.8)
strike(G, b(7.5), "cross", "hit", power=1.3, kb=1.5)
strike(G, b(8), "jab", "hit", power=0.6)
strike(G, b(8.5), "hookR", "dodge", dodge="duck")
strike(P, b(9), "upperR", "hit", power=1.2)
strike(P, b(9.5), "hookL", "hit", power=1.0)
strike(P, b(10.25), "overR", "block", power=1.5, kb=1.4)
events[-1]["kind"] = "bigblock"
bounce(b(10.25) + 22, b(11.6), sep=6.6, rot=40, shift=(0.5, 0.4))

# -- the clash: both lunge with a cross, fists meet in the middle
tc = b(12.25)
mid, ang, sep = stage(tc - 16)
ax = Vector((math.cos(ang), math.sin(ang), 0))
for f, sg in ((G, -1), (P, 1)):
    S = STRIKES["cross"]
    along = ax * (-sg)
    f.K(tc - 16, "io")
    p0 = f.pose_at(tc - 16)
    f.K(tc - 8, "out", x=p0["x"] - along.x * 0.4, y=p0["y"] - along.y * 0.4, **{**S["antic"], "h": 0.78, "lean": 14})
    tgt = Vector((mid.x, mid.y, TOP + 3.85)) - along * 0.24
    pi = copy_pose(f.pose_at(tc - 8))
    pi.update(S["hit"])
    place(f, pi, "R", tgt, 0.95, along)
    f.K(tc, "in", meta={"slide": True}, x=pi["x"], y=pi["y"], **S["hit"], Rh=S["ext"], Rw=tgt, Rwk=1.0,
        Re=S["pole"])
    f.K(tc + 9, "lin")
    f.K(tc + 12, "out", meta={"slide": True}, x=pi["x"] - along.x * 0.9, y=pi["y"] - along.y * 0.9, Rwk=0.0,
        Rh=V((-0.2, -0.2, 0.35)), Re=V((1, -0.6, 0.2)), lean=-8, clean=-12, ptw=-20, ctw=-10, h=0.9, hpitch=-14)
    f.K(tc + 30, "out", meta={"slide": True}, x=pi["x"] - along.x * 2.7, y=pi["y"] - along.y * 2.7,
        h=0.74, lean=18, clean=14, hpitch=-12, ptw=-34, ctw=-6, Lh=V((0.3, 0.42, -0.25)), Rh=V((-0.3, 0.1, -0.6)),
        Re=V((0.6, -1, -0.2)), Lf=V((-0.24, 0.42, 0)), Rf=V((0.26, -0.5, 0)))
    if f is G:      # Kindred: drops the hand, flicks it loose, rolls her neck
        f.K(tc + 38, "out", h=0.9, lean=6, clean=4, hpitch=20, hyaw=-16, ptw=-14, ctw=-4,
            Rh=V((0.05, 0.25, -0.7)), Re=V((1, -0.3, -0.3)), **{"Lh": V((0.25, 0.36, -0.12))})
        for i in range(5):
            f.K(tc + 42 + i * 4, "io", Rh=V((0.12 - 0.1 * (i % 2), 0.2, -0.55 - 0.25 * (i % 2))), hpitch=14,
                hyaw=-20)
        f.K(tc + 64, "io", hroll=18, hyaw=0, hpitch=-4)
        f.K(tc + 70, "io", hroll=-10)
        f.guard(tc + 80, "io")
    else:           # you: grab the wrist, blow on the knuckles, roll the shoulder out
        f.K(tc + 40, "out", h=0.88, lean=10, clean=12, hpitch=26, hyaw=10, ptw=-16, ctw=0,
            Rh=V((-0.3, 0.45, 0.02)), Lh=V((0.62, 0.42, -0.06)), Re=V((1, -0.5, -0.4)), Le=V((-1, -0.5, -0.4)))
        f.K(tc + 50, "io", hpitch=32, Rh=V((-0.3, 0.4, 0.14)), Lh=V((0.6, 0.38, 0.06)))
        f.K(tc + 58, "io", hpitch=6, croll=-12, ctw=-20, Rh=V((0.05, 0.15, -0.55)), Lh=V((0.3, 0.36, -0.2)))
        f.K(tc + 66, "io", croll=10, ctw=14, hroll=-12)
        f.K(tc + 72, "io", croll=0, ctw=0, hroll=0)
        f.guard(tc + 82, "io")
    f.lock = tc + 9
    f.jitter.append((tc, tc + 9, 0.035))
    f.bump("RightLowerArm", tc - 1, True, -0.3, attack=3, decay=3)
    f.bump("UpperTorso", tc, True, 0.1, decay=14)
events.append(dict(frame=tc, kind="clash", pos=Vector((mid.x, mid.y, TOP + 3.85)), dir=ax.copy(), attacker="G",
                   power=2.0, hs=9, hand="R", thru=ax.copy()))
bounce(tc + 84, tc + 88, sep=5.2, rot=-10)

# -- the flurry: trading on every half beat; Kindred ends it with a spinning backfist
t_fl = b(14.75)
strike(G, t_fl, "jab", "block", power=0.7)
strike(P, b(15.25), "jab", "dodge", dodge="slipL")
strike(G, b(15.75), "cross", "dodge", dodge="slipR")
strike(P, b(16.25), "hookL", "dodge", dodge="duck")
strike(G, b(16.75), "upperR", "dodge", dodge="sway")
strike(P, b(17.25), "cross", "block", power=1.0)
strike(G, b(17.75), "bodyR", "hit", power=0.8)
strike(P, b(18.25), "hookR", "hit", power=0.9)
t_spin1 = b(18.75)
strike(G, t_spin1, "spinR", "hit", power=1.35, kb=1.2, spin=True)
bounce(t_spin1 + 34, b(20.0), sep=4.4, rot=-18, center=-1.5)

# -- Kindred presses, grabs and throws, then tries to finish it on the ground
strike(G, b(20.25), "jab", "block", power=0.7)
strike(G, b(20.75), "bodyR", "hit", power=0.9)
strike(P, b(21.25), "hookL", "dodge", dodge="duck")
strike(G, b(21.75), "upperR", "hit", power=1.1, kb=0.5)
tg = b(22.5)
tland, land_xy = grab_throw(G, tg)
_al = (land_xy - xy(G.pose_at(tland))).normalized()
ts = b(24.25)
t_up = ground_slam(G, ts, land_xy, Vector((-_al.y, _al.x, 0)))

# -- second wind: fighterb's replacement (you) gets up, and the aura flares
tw = t_up + 4
P.K(tw, "io", h=0.88, hpitch=24, clean=14, lean=8, Lh=V((0.15, 0.25, -0.6)), Rh=V((-0.15, 0.25, -0.6)))
P.K(tw + 18, "out", h=0.97, hpitch=-26, clean=-12, lean=-4, Lh=V((0.5, 0.05, -0.5)), Rh=V((-0.5, 0.05, -0.5)),
    Le=V((-1, -0.2, 0)), Re=V((1, -0.2, 0)))
P.K(tw + 34, "lin")
P.guard(tw + 42, "back")
P.lock = tw + 42
G.guard(max(G.lock + 1, tw + 4), "io")
gw = G.pose_at(tw + 18)
_away = (xy(gw) - xy(P.pose_at(tw + 18))).normalized()
G.K(tw + 21, "out", meta={"slide": True}, x=gw["x"] + _away.x * 0.9, y=gw["y"] + _away.y * 0.9, lean=-10, clean=-12,
    hpitch=-8, Lh=V((0.45, 0.35, 0.3)), Rh=V((-0.5, 0.3, 0.3)))
G.guard(tw + 36, "io")
G.lock = tw + 36
t_power = tw + 18
events.append(dict(frame=t_power, kind="power", pos=Vector((xy(P.pose_at(t_power)).x, xy(P.pose_at(t_power)).y, TOP)),
                   dir=_away.copy(), attacker="P", power=2.0, hs=0, hand="R", thru=Vector((0, 0, 1)), tags=[]))

# -- the comeback chain
kc = math.ceil(binv(tw + 50) * 2) / 2
strike(P, b(kc), "jab", "hit", power=0.7)
strike(P, b(kc + 0.5), "cross", "hit", power=1.0)
strike(P, b(kc + 1), "bodyL", "hit", power=0.9)
strike(G, b(kc + 1.5), "hookR", "dodge", dodge="duck")
strike(P, b(kc + 2), "upperR", "hit", power=1.15, kb=0.6)
t_spin2 = b(kc + 2.8)
spin_kick(P, t_spin2, power=1.45, kb=1.3)
t_shove = b(kc + 3.65)
strike(P, t_shove, "shove", "hit", power=1.0, kb=3.0, recover=18)
events[-1]["kind"] = "shove"
bounce(t_shove + 40, b(kc + 4.85), sep=5.0, rot=20, center=-1.2)
kf = kc + 5.35

# -- the finish: slow-motion slip, liver shot, launcher, and the last cross
th = b(kf)
strike(P, th, "overR", "dodge", dodge="slipL", lead=20, wind=10, ease="in2", dodge_lead=20, recover=20)
events[-1]["kind"] = "slowmiss"
strike(G, b(kf + 0.9), "bodyL", "hit", power=1.2, kb=0.3)
t_body = b(kf + 0.9)
tu = b(kf + 1.8)
strike(G, tu, "upperR", "hit", power=1.6, hs=9, kb=0.5, big=True)
events[-1]["kind"] = "launch"
# fighter_b leaves the canvas
hs_u = 9
pp = P.pose_at(tu + hs_u + 3)
al = aim_dir(G, tu)
P.K(tu + hs_u + 4, "lin")
FLOAT = dict(free=1.0, look=0.0, hpitch=-30, hyaw=0, hroll=0, clean=-18, croll=0, ctw=0, ptw=0, roll=0, fz=0,
             Lh=V((-0.35, 0.3, 0.55)), Rh=V((0.35, 0.3, 0.55)), Le=V((-1, -0.5, 0)), Re=V((1, -0.5, 0)),
             Lk=V((-0.2, 0.42, -0.82)), Rk=V((0.2, 0.2, -0.93)))
tf = tu + 48                                              # the hammer lands here
P.K(tu + hs_u + 16, "out", meta={"keep_yaw": True}, x=pp["x"] + al.x * 0.7, y=pp["y"] + al.y * 0.7,
    air=1.5, lean=-26, h=1.0, **FLOAT)
P.K(tf, "io", meta={"keep_yaw": True}, x=pp["x"] + al.x * 0.95, y=pp["y"] + al.y * 0.95, air=2.0, lean=-40,
    Lk=V((-0.2, 0.3, -0.9)), Rk=V((0.2, 0.45, -0.8)))
P.lock = tf - 1
# Kindred crouches, leaps above him and hammers him into the canvas with both fists
side_f = Vector((al.y, -al.x, 0))
G.K(tu + hs_u + 4, "out")
gp = G.pose_at(tu + hs_u + 4)
pb_ = xy(P.pose_at(tf))
jx = pb_ - al * 1.3
JUMP = dict(free=1.0, Lk=V((-0.22, 0.45, -0.6)), Rk=V((0.22, 0.2, -0.75)))
G.K(tf - 28, "io", x=gp["x"] + (jx.x - gp["x"]) * 0.6, y=gp["y"] + (jx.y - gp["y"]) * 0.6, h=0.66, lean=22,
    clean=16, hpitch=-24, Lh=V((0.3, 0.1, -0.55)), Rh=V((-0.3, 0.1, -0.55)), Le=V((-1, -0.3, 0)), Re=V((1, -0.3, 0)))
G.K(tf - 9, "out", x=jx.x, y=jx.y, air=3.4, h=1.0, lean=-20, clean=-24, hpitch=-26,
    Lh=V((0.28, 0.0, 1.0)), Rh=V((-0.28, 0.0, 1.0)), Le=V((-1, -0.2, 0.4)), Re=V((1, -0.2, 0.4)), **JUMP)
hit_pt = P.points(P.pose_at(tf))["chest"] + Vector((0, 0, 0.25))
G.K(tf, "in", x=jx.x + al.x * 0.25, y=jx.y + al.y * 0.25, air=2.8, h=1.0, lean=42, clean=34, hpitch=20,
    Lw=hit_pt - side_f * 0.16, Rw=hit_pt + side_f * 0.16, Lwk=1.0, Rwk=1.0, Lh=V((0.2, 0.8, 0.1)),
    Rh=V((-0.2, 0.8, 0.1)), Le=V((-1, -0.3, 0.2)), Re=V((1, -0.3, 0.2)), **JUMP)
HS_F = 12
G.K(tf + HS_F, "lin")
G.lock = tf + HS_F
G.jitter.append((tf, tf + HS_F, 0.02))
G.bump("RightLowerArm", tf - 1, True, -0.3, attack=3, decay=3)
G.bump("LeftLowerArm", tf - 1, True, -0.3, attack=3, decay=3)
events.append(dict(frame=tf, kind="ko", pos=hit_pt.copy(), dir=Vector((0, 0, -1)), attacker="G", power=2.5, hs=HS_F,
                   hand="R", thru=al.copy(), tags=[]))
# he is driven straight down into the canvas
P.K(tf + HS_F, "lin", meta={"keep_yaw": True}, clean=10, hpitch=26, Lh=V((-0.2, 0.6, 0.5)), Rh=V((0.2, 0.6, 0.5)),
    Lk=V((-0.2, 0.55, -0.75)), Rk=V((0.2, 0.6, -0.7)))
P.jitter.append((tf, tf + HS_F, 0.045))
P.bump("UpperTorso", tf, True, 0.16, decay=14)
LYING = dict(free=1.0, look=0.0, lean=-88, clean=-2, croll=0, ctw=0, ptw=0, roll=0, hpitch=-6, hyaw=24, hroll=8,
             Lh=V((-0.72, -0.05, 0.25)), Rh=V((0.62, -0.05, -0.2)), Le=V((-1, -0.4, 0)), Re=V((1, -0.4, 0)),
             Lk=V((-0.24, 0.03, -0.97)), Rk=V((0.3, 0.12, -0.9)))
hl = 0.52 / P.pelH
down = pb_ + al * 0.7
tl = tf + HS_F + 6                                           # crashes onto the canvas
P.K(tl, "in2", meta={"keep_yaw": True}, x=down.x, y=down.y, air=0.0, h=hl, **LYING)
P.K(tl + 8, "out", meta={"keep_yaw": True}, x=down.x + al.x * 0.25, y=down.y + al.y * 0.25, air=0.38, lean=-78,
    Lk=V((-0.24, 0.3, -0.9)), Rk=V((0.3, 0.36, -0.85)), Lh=V((-0.6, 0.3, 0.3)), Rh=V((0.5, 0.3, 0.0)))
P.K(tl + 16, "in2", meta={"keep_yaw": True}, x=down.x + al.x * 0.35, y=down.y + al.y * 0.35, air=0.0, **LYING)
P.K(tl + 44, "out", meta={"keep_yaw": True})
P.K(tl + 80, "io", meta={"keep_yaw": True}, hyaw=30, hroll=12, Rh=V((0.6, -0.08, -0.3)))    # goes limp
events.append(dict(frame=tl, kind="land", pos=Vector((down.x, down.y, TOP)), dir=al.copy(), attacker="G", power=1.9,
                   hs=0, hand="R", thru=al.copy(), tags=[]))
events.append(dict(frame=tl + 16, kind="land2", pos=Vector((down.x, down.y, TOP)), dir=al.copy(), attacker="G",
                   power=0.8, hs=0, hand="R", thru=al.copy(), tags=[]))
# Kindred follows through and drops back to the canvas, fists down
gland = down - al * 2.6
G.K(tf + HS_F + 4, "out", air=2.3, lean=46, clean=36, Lw=hit_pt - side_f * 0.16 - Vector((0, 0, 0.8)),
    Rw=hit_pt + side_f * 0.16 - Vector((0, 0, 0.8)))
G.K(tl + 4, "in2", meta={"replant": True}, x=gland.x, y=gland.y, air=0.0, free=0.0, h=0.64, lean=28, clean=20,
    hpitch=10, Lwk=0.0, Rwk=0.0, Lh=V((0.25, 0.55, -0.65)), Rh=V((-0.25, 0.55, -0.65)), Lk=GUARD["Lk"],
    Rk=GUARD["Rk"])
events.append(dict(frame=tl + 4, kind="stomp", pos=Vector((gland.x, gland.y, TOP)), dir=al.copy(), attacker="G",
                   power=0.8, hs=0, hand="R", thru=al.copy(), tags=[]))
G.K(tl + 22, "out", h=0.8, lean=14, clean=10, hpitch=4)
# victory: stands, turns away from him... and dances
te = tl + 36
G.K(te, "io", **RELAX)
gy = G.pose_at(te)["yaw"]
ge = xy(G.pose_at(te))
G.K(te + 18, "io", meta={"keep_yaw": True}, hpitch=10, clean=6)               # breath out
away = Vector((math.cos(math.radians(gy + 180)), math.sin(math.radians(gy + 180)), 0))
G.K(te + 44, "io", yaw=gy + 175, x=ge.x + away.x * 0.6, y=ge.y + away.y * 0.6, hpitch=0, clean=2)
G.K(te + 70, "io", yaw=gy + 180, x=ge.x + away.x * 1.7, y=ge.y + away.y * 1.7, h=0.97)
DY = gy + 180
dth = math.radians(DY)
rgt = Vector((math.sin(dth), -math.cos(dth), 0))
dbase = ge + away * 1.7
HB = BEAT / 2
td = te + 84                                                  # the dance starts on this frame
G.K(td - 6, "io", yaw=DY, x=dbase.x, y=dbase.y, **{**RELAX, "h": 0.95})


# ---- the real default dance: retargeted from the motion file (fight/default_dance_motion.json)
import json as _json
from mathutils import Matrix as _Mx
DANCE = _json.load(open(os.path.join(HERE, "default_dance_motion.json"), encoding="utf-8"))
_Z180 = _Mx.Rotation(math.pi, 3, "Z")              # the motion faces -Y; ours faces +Y


def _cv(v):
    return _Z180 @ Vector(v)


_rp = DANCE["restpos"]
_drest = {k: _Mx(v) for k, v in DANCE["rest"].items()}
_darm = {s_: (Vector(_rp["el" + s_]) - Vector(_rp["sh" + s_])).length
         + (Vector(_rp["mid" + s_]) - Vector(_rp["el" + s_])).length for s_ in "LR"}
_dleg = {s_: (Vector(_rp["kn" + s_]) - Vector(_rp["hip" + s_])).length
         + (Vector(_rp["an" + s_]) - Vector(_rp["kn" + s_])).length for s_ in "LR"}
_rest_ank = min(_rp["anL"][2], _rp["anR"][2])
D0, D1 = 41, len(DANCE["frames"]) - 1               # first moving sample .. last sample (30 fps)


def _delta(fr, k):
    d = _Mx(fr["R" + k]) @ _drest[k].inverted()
    return _Z180 @ d @ _Z180.transposed()


def _eul(m):
    e = m.to_euler("XYZ")
    return math.degrees(e.x), math.degrees(e.y), math.degrees(e.z)


def dance_pose(fr):
    """One motion sample -> Kindred's pose channels."""
    Rp, Rc, Rh = _delta(fr, "P"), _delta(fr, "C"), _delta(fr, "H")
    ex, ey, ez = _eul(Rp)
    cx, cy, cz = _eul(Rp.inverted() @ Rc)
    hx, hy, hz = _eul(Rc.inverted() @ Rh)
    ch = dict(lean=-ex, roll=ey, ptw=ez, clean=-cx, croll=cy, ctw=cz, hpitch=-hx, hroll=hy, hyaw=hz, look=0,
              free=1.0, air=0.0, fz=0.0, Lwk=0.0, Rwk=0.0)
    Rci, Rpi = Rc.inverted(), Rp.inverted()
    zmin = 1e9
    lift = 1e9
    for s_ in "LR":
        sh, el, mid = Vector(fr["sh" + s_]), Vector(fr["el" + s_]), Vector(fr["mid" + s_])
        ch[s_ + "h"] = Rci @ _cv(mid - sh) / _darm[s_]
        e_ = Rci @ _cv(el - (sh + mid) * 0.5)
        ch[s_ + "e"] = e_.normalized() if e_.length > 1e-4 else GUARD[s_ + "e"]
        k_ = Rpi @ _cv(Vector(fr["an" + s_]) - Vector(fr["hip" + s_])) / _dleg[s_]
        ch[s_ + "k"] = k_
        zmin = min(zmin, (Rp @ G.o_hip[s_]).z + (Rp @ (k_ * G.LEG)).z)
        lift = min(lift, fr["an" + s_][2] - _rest_ank)
    # stand the lower foot on the canvas (the dance never leaves the floor)
    ch["h"] = (G.footh - zmin) / G.pelH          # tiptoe lifts in the motion would only float a flat foot
    return ch


for i in range(D0, D1 + 1):
    G.K(td + (i - D0) * 2, "io" if i == D0 else "lin", yaw=DY, x=dbase.x, y=dbase.y, **dance_pose(DANCE["frames"][i]))
tdance_end = td + (D1 - D0) * 2
tpose = tdance_end + 16
G.K(tpose, "back", meta={"replant": True}, yaw=DY, x=dbase.x, y=dbase.y, free=0.0, h=1.0, lean=-8, clean=-10,
    roll=0, ptw=0, ctw=0, croll=0, hpitch=-14, hroll=0, hyaw=0, Lh=V((-0.35, 0.1, 0.95)), Rh=V((0.35, 0.1, 0.95)),
    Le=V((-1, -0.2, 0.3)), Re=V((1, -0.2, 0.3)), Lk=GUARD["Lk"], Rk=GUARD["Rk"])     # ...and the V to finish
END = tpose + 70
G.K(END, "io", meta={"keep_yaw": True})
P.K(END, "io", meta={"keep_yaw": True})
N = END
assert N <= MAXF, N
for f in (G, P):
    f.N = N
scene.frame_start, scene.frame_end = 1, N

for f, nm in ((G, "KeyedFight_G"), (P, "KeyedFight_P")):
    f.bake(nm)
# bodies overlapping? push both apart along the line between them (smoothed), then bake again
PAIRS = (("head", "head", 1.6), ("head", "chest", 1.65), ("chest", "head", 1.65), ("chest", "chest", 2.2),
         ("pel", "pel", 2.0), ("head", "pel", 1.45), ("pel", "head", 1.45), ("ut", "ut", 2.0))
GRAPPLE = [(tg - 14, tland + 6), (ts - 30, ts + 12), (tu - 10, tl + 24)]   # contact is the point here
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
for f, nm in ((G, "KeyedFight_G"), (P, "KeyedFight_P")):
    f.bake(nm)
for e in events:                                                       # effects follow the pushed bodies
    tq = min(N, max(1, e["frame"]))
    df = P if e["attacker"] == "G" else G
    e["pos"] = e["pos"] + Vector((df.offset[tq][0], df.offset[tq][1], 0))
print(f"keyed fight: {N} frames ({N / FPS:.1f} s), {len(events)} events, keys G={len(G.keys)} P={len(P.keys)}")
for e in events:
    print(f"  EVENT f{e['frame']:5d} {e['kind']:9s} by {e['attacker']} power {e['power']}")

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
TINT = {"G": (1.0, 0.62, 0.35), "P": (0.72, 0.45, 1.0)}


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


def ring(pos, direction, t, size, col=(1, 1, 1), life=12, delay=0, tilt=True):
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
    A = G if e["attacker"] == "G" else P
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
for t0, t1, f in ((t_power, t_shove + 30, P), (th - 10, tf + HS_F + 30, G)):
    rising(f, t0, t1, TINT[f.tag])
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
        _A = G if e["attacker"] == "G" else P
        arc(_A, e["hand"], t, e["hs"], TINT[e["attacker"]])
    A = G if e["attacker"] == "G" else P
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
        dust(Vector((G.rec["pel"][t].x, G.rec["pel"][t].y, TOP)), t + e["hs"], 8, 1.4, 0.5, away=-d)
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
    A = G if e["attacker"] == "G" else P
    if "spin" in e["tags"]:
        ghost_plan += [(A, e["frame"] - o_) for o_ in (8, 5, 2)]
    elif e["kind"] in ("launch", "shove"):
        ghost_plan += [(A, e["frame"] - o_) for o_ in (4, 2)]

ghost_plan += [(P, tg + o_) for o_ in (8, 12, 16)]                 # the thrown fighter's arc
for f, fr in ghost_plan:
    ghost(f, fr, TINT[f.tag])
print("afterimages:", len(ghost_plan))

aura_keys = {"G": [(1, 0.0)], "P": [(1, 0.0)]}
aura_keys["P"] += [(t_power - 2, 0.0), (t_power + 1, 3.2), (t_power + 16, 1.1), (t_shove + 16, 1.1), (t_shove + 44, 0.0)]
aura_keys["G"] += [(th - 24, 0.0), (th - 8, 0.9), (tf - 1, 0.9), (tf + 1, 3.2), (tf + HS_F + 20, 0.9),
                   (te + 40, 0.6), (te + 80, 0.0)]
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

# ================================================================ CAMERAS
cams_col = bpy.data.collections.new("FightCameras")
scene.collection.children.link(cams_col)
scene.timeline_markers.clear()
rng = random.Random(9)
tA = events and {e["kind"]: e["frame"] for e in events}
t_clash, t_ko, t_launch = tc, tf, tu
SHAKE = {"face": 0.06, "body": 0.06, "big": 0.13, "block": 0.03, "bigblock": 0.11, "clash": 0.3, "launch": 0.2,
         "ko": 0.38, "land": 0.22, "land2": 0.1, "stomp": 0.04, "miss": 0.0, "slowmiss": 0.0, "throwland": 0.22,
         "slam": 0.4, "power": 0.2, "shove": 0.15}
ZOOM = {"face": 0.05, "body": 0.05, "big": 0.12, "block": 0.02, "bigblock": 0.08, "clash": 0.2, "launch": 0.16,
        "ko": 0.24, "land": 0.05, "throwland": 0.06, "slam": 0.2, "power": 0.1, "shove": 0.1}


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
    return (G.rec["chest"][t] + P.rec["chest"][t]) / 2


def shot(t0, t1, anchor="mid", look="mid", az=0.0, dist=10.0, z=3.0, lookz=0.0, lens=30.0, roll=0.0, follow=0.12,
         fstop=4.0, static=False):
    """One camera for frames t0..t1. az/dist/z/lens/roll may be (start, end) pairs.
    az: 0 = side-on, -90 = behind FighterA, +90 = behind fighter_b (always from the same side of the ring)."""
    t0, t1 = int(t0), int(min(t1, N))
    if t1 <= t0:
        return

    def pair(v):
        return v if isinstance(v, tuple) else (v, v)

    az, dist, z, lens, roll, lookz = map(pair, (az, dist, z, lens, roll, lookz))
    g, p = G.rec["pel"][t0], P.rec["pel"][t0]
    u = Vector((p.x - g.x, p.y - g.y, 0))
    u = u.normalized() if u.length > 0.2 else Vector((1, 0, 0))
    v = Vector((0, 0, 1)).cross(u)
    cd = bpy.data.cameras.new(f"Cam_{t0}")
    cd.dof.use_dof = True
    cd.dof.aperture_fstop = fstop
    cd.sensor_width = 36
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
        pos = Vector((A.x, A.y, TOP + z[0] + (z[1] - z[0]) * e)) + (u * math.sin(a) - v * math.cos(a)) * d
        if pos.z < TOP + 4.6:                                  # stay inside the ropes
            pos.x, pos.y = clamp(pos.x, -11.9, 11.9), clamp(pos.y, -11.9, 11.9)
        tgt = Lk + Vector((0, 0, lookz[0] + (lookz[1] - lookz[0]) * e))
        ln = lens[0] + (lens[1] - lens[0]) * e
        # handheld drift
        s = t / FPS
        pos += Vector((math.sin(s * 1.7 + ph[0]), math.sin(s * 1.3 + ph[1]), math.sin(s * 2.1 + ph[2]))) * 0.03
        tgt += Vector((math.sin(s * 2.3 + ph[3]), math.sin(s * 1.9 + ph[4]), math.sin(s * 2.9 + ph[5]))) * 0.025
        for ev in events:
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


SIDE = dict(dist=11.5, lens=25, lookz=0.2)       # the fighting is shot wide and side-on: both fighters head to toe
cuts = [
    (1, dict(az=(-10, 2), dist=(11.5, 10.5), z=1.6, lookz=0.6, lens=24, follow=0.05)),
    (b(1.2), dict(anchor="G", look="Ghead", az=42, dist=(7.6, 6.8), z=4.4, lens=42, fstop=2.8)),
    (b(2.2), dict(anchor="P", look="Phead", az=-42, dist=(7.6, 6.8), z=4.4, lens=42, fstop=2.8)),
    (b(3) - 10, dict(az=0, dist=(11.5, 10.5), z=1.6, lookz=0.4, lens=24)),
    (b(4.4), dict(az=(14, -6), z=2.6, **SIDE)),
    (b(8.5) - 6, dict(az=(-16, -4), z=1.7, roll=3, **SIDE)),
    (b(10.25) + 16, dict(az=(22, 8), z=4.6, dist=11.5, lens=24, lookz=-0.2)),
    (t_clash - 18, dict(az=0, dist=(11.5, 10.5), z=1.7, lookz=0.5, lens=24)),
    (t_clash + 12, dict(az=(8, 14), dist=11.5, z=9.0, lookz=-0.8, lens=22)),
    (t_fl - 8, dict(az=(-20, 20), z=(2.8, 2.2), **SIDE)),
    (t_spin1 - 14, dict(az=(12, 6), dist=9.8, z=1.2, lookz=0.8, lens=24)),
    (t_spin1 + 16, dict(anchor="P", look="Phead", az=-46, dist=8.6, z=4.5, lens=36, fstop=2.8)),
    (b(20.0), dict(az=(-14, -4), z=2.4, **SIDE)),
    (tg - 8, dict(az=(30, 58), dist=12.5, z=6.5, lookz=-0.6, lens=22, follow=0.08)),
    (tland + 4, dict(az=(-24, -14), dist=10.5, z=0.9, lookz=1.4, lens=22, follow=0.1)),
    (ts + 10, dict(az=(30, 20), dist=12.5, z=(6.8, 6.0), lookz=-0.6, lens=24, follow=0.12)),
    (ts + 84, dict(anchor="P", look="P", az=(-2, 6), dist=(11.0, 12.0), z=1.1, lookz=0.4, lens=24, follow=0.1)),
    (t_power - 8, dict(az=(0, 8), dist=(10.5, 11.5), z=1.2, lookz=0.9, lens=24, follow=0.12)),
    (b(kc) - 8, dict(az=(20, -10), z=(2.6, 2.0), **SIDE)),
    (t_spin2 - 14, dict(az=(-12, -6), dist=9.8, z=1.2, lookz=0.8, lens=24)),
    (t_shove - 6, dict(az=(4, 0), dist=12.0, z=2.0, lookz=0.4, lens=23, follow=0.18)),
    (t_shove + 26, dict(anchor="G", look="Ghead", az=40, dist=8.6, z=4.6, lens=36, roll=6, fstop=2.8)),
    (th - 24, dict(az=(10, 16), dist=(10.5, 9.5), z=3.2, lookz=0.6, lens=30, roll=6)),
    (t_body - 9, dict(az=(-10, -4), dist=10.5, z=2.2, lookz=0.0, lens=27)),
    (t_launch - 9, dict(az=(14, 20), dist=9.5, z=0.8, lookz=(0.8, 2.2), lens=22)),
    (t_ko - 30, dict(az=(-6, 2), dist=(13.0, 12.5), z=(3.0, 4.2), lookz=(2.6, 2.0), lens=24, follow=0.15)),
    (t_ko + HS_F + 1, dict(look="P", az=24, dist=12.0, z=2.0, lookz=0.0, lens=22, static=True, follow=0.35)),
    (tl + 24, dict(anchor="P", look="G", az=58, dist=7.5, z=1.4, lookz=0.3, lens=22, static=True, fstop=5.6)),
    (td - 24, dict(anchor="G", look="G", az=(-62, -76), dist=(10.0, 9.0), z=2.0, lookz=0.9, lens=28, follow=0.2)),
]
for i, (t0, kw) in enumerate(cuts):
    t1 = cuts[i + 1][0] - 1 if i + 1 < len(cuts) else N
    shot(t0, t1, **kw)
old_cam = bpy.data.objects.get("PreviewCam")
scene.camera = next(o for o in cams_col.objects if o.type == "CAMERA")
print("cameras:", len(cuts))

# ================================================================ ARENA LOOK: dark hall, teal spotlights through haze
def scale_mat(name, k, tint=(1, 1, 1)):
    m = bpy.data.materials.get(name)
    if not m or not m.use_nodes:
        return
    for nd in m.node_tree.nodes:
        if nd.type == "VALTORGB":
            for el in nd.color_ramp.elements:
                c = el.color
                el.color = (c[0] * k * tint[0], c[1] * k * tint[1], c[2] * k * tint[2], 1)
        elif nd.type == "BSDF_PRINCIPLED" and not nd.inputs["Base Color"].links:
            c = nd.inputs["Base Color"].default_value
            nd.inputs["Base Color"].default_value = (c[0] * k * tint[0], c[1] * k * tint[1], c[2] * k * tint[2], 1)


floor_obj = bpy.data.objects.get("RingFloor")
if floor_obj and floor_obj.data.materials:
    scale_mat(floor_obj.data.materials[0].name, 0.16, (0.8, 1.0, 0.95))      # dark canvas, faint logo
for nm, k in (("Apron", 0.25), ("ApronStripe", 0.25), ("CornerRed", 0.35), ("CornerBlue", 0.3), ("CornerWhite", 0.12),
              ("RopeRed", 0.3), ("RopeWhite", 0.1), ("RopeBlue", 0.25), ("Post", 0.25), ("PaintedBrick", 0.25),
              ("BenchWood", 0.3), ("BagLeatherRed", 0.4)):
    scale_mat(nm, k)
gym_floor = bpy.data.objects.get("GymFloor")
if gym_floor and gym_floor.data.materials:
    scale_mat(gym_floor.data.materials[0].name, 0.3)
for nm, strength, col in (("WindowGlow", 0.0, None), ("LampBulb", 30.0, (0.75, 1.0, 0.95, 1))):
    m = bpy.data.materials.get(nm)
    if m:
        bs = m.node_tree.nodes["Principled BSDF"]
        bs.inputs["Emission Strength"].default_value = strength
        if col:
            bs.inputs["Emission Color"].default_value = col
world = scene.world
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.002, 0.004, 0.005, 1)
TEAL = (0.42, 1.0, 0.86)
for o in bpy.data.objects:
    if o.type != "LIGHT":
        continue
    if o.name.startswith("WindowLight") or o.name.startswith("CanvasBounce"):
        o.data.energy = 0.0
    elif o.name.startswith("Pendant"):
        o.data.energy *= 0.3
        o.data.color = (0.7, 1.0, 0.93)
lc = bpy.data.collections.get("Lights")


def add_light(name, kind, loc, aim, energy, color, size=1.0, spot=None, size_y=None):
    d = bpy.data.lights.new(name, kind)
    d.energy, d.color = energy, color
    if kind == "AREA":
        d.size = size
        if size_y:
            d.shape, d.size_y = "RECTANGLE", size_y
    else:
        d.shadow_soft_size = size
        if spot:
            d.spot_size, d.spot_blend = math.radians(spot), 0.35
    o = bpy.data.objects.new(name, d)
    o.location = loc
    o.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    lc.objects.link(o)
    return o


# the two big beams from the upper corners (what you see cutting through the haze)
add_light("BeamLeft", "SPOT", (-21, 13, TOP + 15), (-1.5, 0, TOP + 1), 9000, TEAL, size=0.6, spot=40)
add_light("BeamRight", "SPOT", (21, 13, TOP + 15), (1.5, 0, TOP + 1), 9000, TEAL, size=0.6, spot=40)
# what actually lights the fighters: soft teal-white from above, a neutral fill from the camera side, warm rims
add_light("RingSoftbox", "AREA", (0, 0, TOP + 12.5), (0, 0, TOP), 1500, (0.8, 1.0, 0.95), size=7, size_y=7)
add_light("KeyFront", "AREA", (0, -15, TOP + 7.5), (0, 0, TOP + 3), 1100, (1.0, 0.97, 0.92), size=10, size_y=5)
add_light("RimRed", "AREA", (-11, 9, TOP + 7), (0, 0, TOP + 3), 700, (1.0, 0.8, 0.62), size=4)
add_light("RimBlue", "AREA", (11, 9, TOP + 7), (0, 0, TOP + 3), 700, (0.55, 0.9, 1.0), size=4)
# thicker haze so the beams read, plus a low fog bank drifting over the canvas
dust_o = bpy.data.objects.get("Dust")
if dust_o and dust_o.data.materials:
    for nd in dust_o.data.materials[0].node_tree.nodes:
        if nd.type == "PRINCIPLED_VOLUME":
            nd.inputs["Density"].default_value = 0.007
            nd.inputs["Color"].default_value = (0.75, 0.95, 0.9, 1)
fog_m = bpy.data.materials.new("FloorFog")
fog_m.use_nodes = True
fn, fl_ = fog_m.node_tree.nodes, fog_m.node_tree.links.new
fn.clear()
fo = fn.new("ShaderNodeOutputMaterial")
fv = fn.new("ShaderNodeVolumePrincipled")
ftex = fn.new("ShaderNodeTexNoise")
ftex.inputs["Scale"].default_value = 0.35
framp = fn.new("ShaderNodeValToRGB")
framp.color_ramp.elements[0].position, framp.color_ramp.elements[1].position = 0.45, 0.75
fmul = fn.new("ShaderNodeMath")
fmul.operation = "MULTIPLY"
fmul.inputs[1].default_value = 0.02
fl_(ftex.outputs["Fac"], framp.inputs[0])
fl_(framp.outputs[0], fmul.inputs[0])
fl_(fmul.outputs[0], fv.inputs["Density"])
fv.inputs["Color"].default_value = (0.7, 0.95, 0.9, 1)
fl_(fv.outputs[0], fo.inputs["Volume"])
import bmesh as _bm
_b = _bm.new()
_bm.ops.create_cube(_b, size=1.0)
fog_me = bpy.data.meshes.new("FloorFog")
_b.to_mesh(fog_me)
_b.free()
fog_o = bpy.data.objects.new("FloorFog", fog_me)
fog_o.scale = (30, 30, 1.6)
fog_o.location = (0, 0, TOP + 0.8)
fog_o.data.materials.append(fog_m)
fog_o.visible_shadow = False
lc.objects.link(fog_o)
scene.view_settings.exposure = 0.35
scene.render.use_motion_blur = True
scene.render.motion_blur_shutter = 0.5
scene.render.resolution_x, scene.render.resolution_y = 1280, 720
scene.eevee.taa_render_samples = 16

# ================================================================ COMPOSITOR: impact frames, flashes, colour fringe
nt = scene.node_tree
cn, cl = nt.nodes, nt.links
comp = next(n for n in cn if n.type == "COMPOSITE")
src = comp.inputs[0].links[0].from_socket
lensd = cn.new("CompositorNodeLensdist")
lensd.use_fit = True
bw = cn.new("CompositorNodeRGBToBW")
ramp = cn.new("CompositorNodeValToRGB")
ramp.color_ramp.elements[0].position = 0.04
ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.004, 1)    # impact frame: everything dark goes black...
ramp.color_ramp.elements[1].position = 0.2
ramp.color_ramp.elements[1].color = (3, 3, 3, 1)            # ...and whatever the light catches goes pure white
ramp2 = cn.new("CompositorNodeValToRGB")
ramp2.color_ramp.interpolation = "CONSTANT"
ramp2.color_ramp.elements[0].position = 0.0
ramp2.color_ramp.elements[0].color = (0.03, 0.0, 0.0, 1)
ramp2.color_ramp.elements[1].position = 0.2
ramp2.color_ramp.elements[1].color = (1.0, 0.93, 0.85, 1)
mix_inv = cn.new("CompositorNodeMixRGB")
mix_pos = cn.new("CompositorNodeMixRGB")
mix_white = cn.new("CompositorNodeMixRGB")
mix_white.inputs[2].default_value = (1, 1, 1, 1)
cl.new(src, lensd.inputs["Image"])
cl.new(lensd.outputs[0], bw.inputs[0])
cl.new(bw.outputs[0], ramp.inputs[0])
cl.new(bw.outputs[0], ramp2.inputs[0])
cl.new(lensd.outputs[0], mix_inv.inputs[1])
cl.new(ramp.outputs[0], mix_inv.inputs[2])
cl.new(mix_inv.outputs[0], mix_pos.inputs[1])
cl.new(ramp2.outputs[0], mix_pos.inputs[2])
cl.new(mix_pos.outputs[0], mix_white.inputs[1])
mix_tint = cn.new("CompositorNodeMixRGB")
mix_tint.blend_type = "MULTIPLY"
cl.new(mix_white.outputs[0], mix_tint.inputs[1])
cl.new(mix_tint.outputs[0], comp.inputs[0])
WASH = {"G": (1.0, 0.25, 0.18, 1), "P": (0.62, 0.3, 1.0, 1)}
tint_k = [(1, 0.0)]
for e in sorted(events, key=lambda e: e["frame"]):
    if e["kind"] in ("big", "bigblock", "launch", "ko", "clash", "slam", "power", "shove"):
        t = e["frame"]
        mix_tint.inputs[2].default_value = WASH[e["attacker"]] if e["kind"] != "clash" else (1.0, 0.8, 0.5, 1)
        mix_tint.inputs[2].keyframe_insert("default_value", frame=t - 1)
        mix_tint.inputs[2].keyframe_insert("default_value", frame=t + 12 + e["hs"])
        tint_k += [(t - 1, 0.0), (t + 1, 0.8), (t + 2 + e["hs"], 0.7), (t + 12 + e["hs"], 0.0)]


def nkey(sock, pts):
    for fr, val in pts:
        sock.default_value = val
        sock.keyframe_insert("default_value", frame=fr)


inv_k, pos_k, white_k, disp_k = [(1, 0.0)], [(1, 0.0)], [(1, 0.0)], [(1, 0.0)]
for e in sorted(events, key=lambda e: e["frame"]):
    t, k = e["frame"], e["kind"]
    if k in ("clash", "ko", "launch", "slam"):
        inv_k += [(t - 1, 0.0), (t, 1.0), (t + 1, 0.0)]
        if k == "ko":
            inv_k += [(t + 5, 0.0), (t + 6, 1.0), (t + 7, 0.0)]
    elif k in ("big", "bigblock"):
        inv_k += [(t - 1, 0.0), (t, 1.0), (t + 1, 0.0)]
    if k in ("face", "body", "big", "clash", "ko", "launch", "bigblock", "land"):
        amp = {"face": 0.012, "body": 0.012}.get(k, 0.04)
        white_k += [(t - 1, 0.0), (t + 3 if k in ("clash", "ko", "launch") else t, amp), (t + 7, 0.0)]
        d = {"face": 0.03, "body": 0.03}.get(k, 0.07)
        disp_k += [(t - 1, 0.0), (t, d), (t + 10 + e["hs"], 0.0)]
nkey(mix_inv.inputs[0], inv_k)
nkey(mix_pos.inputs[0], pos_k)
nkey(mix_white.inputs[0], sorted(white_k))
nkey(mix_tint.inputs[0], sorted(tint_k))
nkey(lensd.inputs["Dispersion"], sorted(disp_k))
for fc in nt.animation_data.action.fcurves:
    const = "mix_inv" if False else None
    for kp in fc.keyframe_points:
        kp.interpolation = "LINEAR"
for node in (mix_inv, mix_pos):                                # impact frames switch on and off instantly
    path = node.inputs[0].path_from_id("default_value")
    for fc in nt.animation_data.action.fcurves:
        if fc.data_path == path:
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"

# ================================================================ SLOW-MO: ease into the key hits
SLOWMO = [t_spin1, tc, tg, ts, t_power, t_spin2, t_shove, tu, tf]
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

# ================================================================ SOUND
SR = 44100
nrng = np.random.default_rng(5)


def tt(sec):
    return np.arange(int(SR * sec)) / SR


def thump(f0, dec, sec=0.4):
    t = tt(sec)
    return np.sin(2 * np.pi * np.cumsum(f0 + f0 * 1.5 * np.exp(-t * 40)) / SR) * np.exp(-t * dec)


def noise_burst(sec, dec, hp=True):
    n = nrng.normal(size=int(SR * sec))
    if hp:
        n = np.diff(np.concatenate([[0], n]))
    return n * np.exp(-tt(sec) * dec)


def whoosh(sec=0.22, k=25):
    n = nrng.normal(size=int(SR * sec))
    n = np.convolve(n, np.ones(k) / k, "same")
    return n * np.sin(np.linspace(0, np.pi, len(n))) ** 2


def ringing(f, sec, dec):
    t = tt(sec)
    return (np.sin(2 * np.pi * f * t) + 0.5 * np.sin(2 * np.pi * f * 2.76 * t)) * np.exp(-t * dec)


def layer(*parts):
    n = max(len(x) for x, _ in parts)
    out = np.zeros(n)
    for x, g in parts:
        out[: len(x)] += x * g
    return out


SFXDIR = os.path.join(HERE, "sfx")
_LIB = {}


def samp(prefix, rate=1.0):
    """A random take of a recorded sound (CC0 packs in fight/sfx), optionally pitched by `rate`."""
    names = sorted(f_[:-4] for f_ in os.listdir(SFXDIR) if f_.startswith(prefix) and f_.endswith(".wav"))
    name = names[int(nrng.integers(len(names)))]
    if name not in _LIB:
        with wave.open(os.path.join(SFXDIR, name + ".wav")) as w_:
            x = np.frombuffer(w_.readframes(w_.getnframes()), dtype="<i2").astype(np.float32) / 32768
            if w_.getnchannels() == 2:
                x = x.reshape(-1, 2).mean(1)
        _LIB[name] = x / (np.abs(x).max() + 1e-6)
    x = _LIB[name]
    rate *= float(nrng.uniform(0.96, 1.04))
    return np.interp(np.arange(0, len(x) - 1, rate), np.arange(len(x)), x)


def rise(sec=0.7):
    n = nrng.normal(size=int(SR * sec))
    n = np.convolve(n, np.ones(40) / 40, "same")
    return n * np.linspace(0, 1, len(n)) ** 2


SFX = {
    "face": lambda: layer((samp("impactPunch_medium"), 1.0), (thump(90, 14), 0.35)),
    "body": lambda: layer((samp("impactSoft_heavy"), 1.0), (samp("impactPunch_medium", 0.85), 0.45), (thump(60, 10, 0.5), 0.4)),
    "block": lambda: layer((samp("impactSoft_medium", 1.1), 0.8), (samp("impactPlank_medium", 1.2), 0.25)),
    "bigblock": lambda: layer((samp("impactSoft_heavy", 0.9), 1.0), (samp("impactPlank_medium", 0.9), 0.4), (thump(100, 12, 0.4), 0.5)),
    "big": lambda: layer((samp("impactPunch_heavy"), 1.1), (samp("impactSoft_heavy", 0.85), 0.6), (thump(55, 7, 0.7), 0.6)),
    "launch": lambda: layer((samp("impactPunch_heavy", 0.85), 1.2), (samp("impactSoft_heavy", 0.8), 0.7), (thump(50, 6, 0.8), 0.8)),
    "clash": lambda: layer((samp("impactPunch_heavy", 0.8), 1.2), (samp("impactPunch_heavy", 0.7), 0.8), (thump(46, 4, 1.1), 0.9), (ringing(620, 0.9, 5), 0.2)),
    "ko": lambda: layer((samp("impactPunch_heavy", 0.72), 1.4), (samp("impactSoft_heavy", 0.7), 0.9), (thump(42, 3.5, 1.3), 1.0), (ringing(410, 1.2, 4), 0.15)),
    "land": lambda: layer((samp("impactWood_heavy", 0.85), 1.0), (samp("impactSoft_heavy", 0.8), 0.8), (thump(42, 6, 0.8), 0.6)),
    "throwland": lambda: layer((samp("impactWood_heavy", 0.85), 1.0), (samp("impactSoft_heavy", 0.8), 0.8), (thump(42, 6, 0.8), 0.6)),
    "land2": lambda: layer((samp("impactWood_heavy"), 0.6), (samp("impactSoft_medium"), 0.5)),
    "stomp": lambda: layer((samp("footstep_wood", 0.85), 0.9), (thump(70, 14, 0.3), 0.3)),
    "slam": lambda: layer((samp("impactWood_heavy", 0.7), 1.3), (samp("impactPunch_heavy", 0.75), 1.0), (thump(38, 3, 1.2), 1.1), (noise_burst(0.3, 12, hp=False), 0.4)),
    "shove": lambda: layer((samp("impactSoft_heavy", 0.9), 1.0), (samp("impactPunch_medium", 0.8), 0.5)),
    "power": lambda: layer((thump(40, 2.5, 1.5), 1.0), (noise_burst(0.5, 6, hp=False), 0.5)),
}
_OLD_SFX = {
    "face": lambda: layer((thump(95, 14), 0.9), (noise_burst(0.12, 45), 0.6)),
    "body": lambda: layer((thump(60, 10, 0.5), 1.0), (noise_burst(0.1, 50, hp=False), 0.4)),
    "block": lambda: layer((thump(140, 22, 0.25), 0.55), (noise_burst(0.06, 70), 0.35)),
    "bigblock": lambda: layer((thump(110, 12, 0.4), 0.9), (noise_burst(0.12, 40), 0.5)),
    "big": lambda: layer((thump(55, 7, 0.7), 1.2), (noise_burst(0.16, 30), 0.7)),
    "launch": lambda: layer((thump(52, 6, 0.8), 1.3), (noise_burst(0.18, 26), 0.7)),
    "clash": lambda: layer((thump(48, 4, 1.1), 1.3), (noise_burst(0.25, 18), 0.8), (ringing(620, 0.9, 5), 0.25)),
    "ko": lambda: layer((thump(44, 3.5, 1.3), 1.5), (noise_burst(0.3, 14), 0.9), (ringing(410, 1.2, 4), 0.2)),
    "land": lambda: layer((thump(42, 6, 0.8), 1.1), (noise_burst(0.3, 14, hp=False), 0.5)),
    "land2": lambda: layer((thump(46, 8, 0.5), 0.7), (noise_burst(0.2, 18, hp=False), 0.3)),
    "stomp": lambda: layer((thump(70, 14, 0.3), 0.6), (noise_burst(0.08, 40, hp=False), 0.2)),
}
with wave.open(MUSIC) as w:
    music = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, 2).astype(np.float32) / 32768
BAR = 4 * 60 / 87                                           # the loop starts on a downbeat
_off = (-(Fm(tf) - 1) / FPS) % BAR                          # ...so start it where the finisher lands on bar 1
music = music[int(_off * SR):]
print("music offset %.2f s" % _off)
n_total = int(SR * N_OUT / FPS)
mix = np.zeros((n_total, 2), dtype=np.float32)
if len(music) < n_total:                                    # loop the track (with a crossfade) if the fight outlasts it
    xf = int(SR * 0.5)
    lp = int(SR * 8 * 60 / 128)
    while len(music) < n_total:
        tail = music[-lp:].copy()
        fade_in = np.linspace(0, 1, xf)[:, None]
        music[-xf:] = music[-xf:] * (1 - fade_in) + tail[:xf] * fade_in
        music = np.concatenate([music, tail[xf:]])
m_len = min(n_total, len(music))
mix[:m_len] += music[:m_len] * 0.8
# the music ducks under the big moments and fades at the end
env = np.ones(n_total, dtype=np.float32)
for e in events:
    if e["kind"] in ("clash", "ko", "launch"):
        i0 = int((Fm(e["frame"]) - 1) / FPS * SR)
        ln = int((e["hs"] + 10) / FPS * SR)
        env[i0:i0 + ln] *= 0.35
for hit in SLOWMO:                                          # the music sinks while time slows down
    i0 = int((Fm(hit - 22) - 1) / FPS * SR)
    i1 = int((Fm(hit) - 1) / FPS * SR)
    env[i0:i1] *= 0.5
fade = int(SR * 2.5)
m_end = min(n_total, len(music))
env[m_end - fade:m_end] *= np.linspace(1, 0, fade) ** 1.5
env[m_end:] = 0.0
k = np.ones(600) / 600
env = np.convolve(env, k, "same")
mix *= env[:, None]


def put(sig, sec, gain, pan=0.0):
    i = int(sec * SR)
    if i >= n_total or i < 0:
        return
    sig = sig[: n_total - i] * gain
    mix[i:i + len(sig), 0] += sig * math.cos((pan + 1) * math.pi / 4)
    mix[i:i + len(sig), 1] += sig * math.sin((pan + 1) * math.pi / 4)


for hit in SLOWMO:                                          # a deep "vwoom" as time slows
    put(samp("swish", 0.4), (Fm(hit - 26) - 1) / FPS, 0.32, 0.0)
for e in events:
    sec = (Fm(e["frame"]) - 1) / FPS
    pan = 0.3 if e["attacker"] == "G" else -0.3
    k = e["kind"]
    if k == "slowmiss":
        put(samp("swish", 0.5), sec - 0.4, 0.55, pan)
    elif k == "power":
        put(rise(0.7), (Fm(e["frame"] - 42) - 1) / FPS, 0.35, pan)
    elif k not in ("land", "land2", "stomp", "throwland"):
        put(samp("swish", 0.85 if "spin" in e["tags"] or k in ("launch", "ko", "slam") else 1.05),
            (Fm(e["frame"] - 10) - 1) / FPS, 0.4 if k == "miss" else 0.28, pan)
    if "spin" in e["tags"]:
        put(samp("swish", 0.7), (Fm(e["frame"] - 18) - 1) / FPS, 0.3, pan)
    if k in SFX:
        put(SFX[k](), sec, 0.6, pan if k not in ("clash", "slam", "power") else 0.0)
# footsteps whenever a foot comes back down onto the canvas
for f, pan in ((G, 0.3), (P, -0.3)):
    for side_ in ("footL", "footR"):
        last, up = -99, False
        for fr in range(2, N + 1):
            z_ = f.rec[side_][fr].z - TOP
            if z_ > 0.07:
                up = True
            elif up and z_ < 0.025:
                up = False
                if fr - last > 6:
                    put(samp("footstep_wood", 1.1), (Fm(fr) - 1) / FPS, 0.12, pan)
                    last = fr
# the bell after the knockout
for i in range(3):
    put(samp("impactBell_heavy", 1.0), (Fm(tl + 40 + i * 16) - 1) / FPS, 0.3, 0.0)
# ...and the downed fighter is out cold: z-z-z
with wave.open(os.path.join(SFXDIR, "ko_zzz.wav")) as w_:
    zzz = np.frombuffer(w_.readframes(w_.getnframes()), dtype="<i2").astype(np.float32) / 32768
zzz = zzz / (np.abs(zzz).max() + 1e-6)
zzz = np.convolve(zzz, np.ones(5) / 5, "same")             # a touch softer, like it's across the ring
# it comes from where he lies: panned to his place on screen, quieter the further the camera is
from bpy_extras.object_utils import world_to_camera_view
z_start = Fm(tl + 44)
head_pt = P.rec["head"][min(N, tl + 60)]
step = int(SR * 0.2)
cent, gl, gr = [], [], []
for i in range(0, len(zzz), step):
    fo = z_start + i / SR * FPS
    if fo > N_OUT:
        break
    scene.frame_set(int(fo))
    cam = scene.camera
    v = world_to_camera_view(scene, cam, head_pt)
    pan_ = clamp((v.x - 0.5) * 1.7, -0.9, 0.9)
    dist_ = (cam.matrix_world.translation - head_pt).length
    g_ = 0.3 * clamp(8.0 / max(dist_, 1.0), 0.35, 1.0) * (0.6 if v.z < 0 else 1.0)
    cent.append(i)
    gl.append(g_ * math.cos((pan_ + 1) * math.pi / 4))
    gr.append(g_ * math.sin((pan_ + 1) * math.pi / 4))
idx = np.arange(len(zzz))
GL, GR = np.interp(idx, cent, gl), np.interp(idx, cent, gr)
i0 = int((z_start - 1) / FPS * SR)
nz = max(0, min(len(zzz), n_total - i0))
mix[i0:i0 + nz, 0] += zzz[:nz] * GL[:nz]
mix[i0:i0 + nz, 1] += zzz[:nz] * GR[:nz]
peak = np.abs(mix).max()
if peak > 0.95:
    mix *= 0.95 / peak
with wave.open(OUT_WAV, "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes((mix * 32767).astype("<i2").tobytes())
print("audio:", OUT_WAV)

scene["fight_events"] = [f"{e['frame']}:{e['kind']}" for e in events]
scene["dance_out"] = [int(round(Fm(td))), int(round(Fm(tdance_end))), int(round(Fm(tpose)))]
print("DANCE OUT", list(scene["dance_out"]), "N_OUT", N_OUT)
# hits in output frames, for the HUD overlay (health bars) built at mux time
_hud = dict(fps=FPS, n_out=N_OUT, ko=int(round(Fm(tf))), power=int(round(Fm(t_power))),
            dance=[int(round(Fm(td))), int(round(Fm(tpose)))],
            events=[dict(f=int(round(Fm(e["frame"]))), kind=e["kind"], by=e["attacker"], power=round(float(e["power"]), 3),
                         tags=list(e.get("tags", []))) for e in sorted(events, key=lambda e: e["frame"])])
import json as _j2
with open(os.path.join(os.path.dirname(os.path.abspath(OUT)), "fight_keyed_hud.json"), "w") as _fh:
    _j2.dump(_hud, _fh)
scene.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=OUT)
print("Saved", OUT)
