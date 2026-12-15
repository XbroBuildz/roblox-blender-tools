"""
Fight v2: Kindred (fighter_a, G) vs fighter_c (P). Kindred wins.

Only the choreography lives here: who does what, when (in beats), and the project's camera cuts,
slow-mo moments and special sounds. Everything else (baking, effects, cameras, look, slow-mo,
sound, HUD data) is the shared animkit pipeline.

    py make.py build fight_v2
"""
import math
import os
import sys
import wave

import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from animkit.core import GUARD, V, clamp, copy_pose
from animkit.camera import SIDE
from animkit.motion import MotionClip
from animkit.moves.boxing import STRIKES, Boxing, place
from animkit.poses import FLOAT, JUMP, LYING, RELAX
from animkit.production import Production, aim_dir, xy

pr = Production(*sys.argv[sys.argv.index("--") + 1:][:3])
G, P = pr["G"], pr["P"]
b, binv, BEAT, TOP = pr.b, pr.binv, pr.BEAT, pr.top
box = Boxing(pr)
strike, spin_kick, grab_throw, ground_slam, bounce = box.strike, box.spin_kick, box.grab_throw, box.ground_slam, box.bounce
events = pr.events

# ================================================================ opening: stare-down, snap into guard, close in
G.K(1, **RELAX, x=-5.4, y=0.4)
P.K(1, **RELAX, x=5.4, y=-0.4)
G.K(b(1.2), "io")
G.K(b(1.7), "io", hroll=20, hyaw=-8)                     # Kindred cracks her neck
G.K(b(2.2), "out", hroll=-16, hyaw=6)
G.K(b(2.7), "io", hroll=0, hyaw=0)
P.K(b(1.0), "io")
for i in range(4):                                         # you bounce on your toes, shake out your arms
    P.K(b(1.0) + 12 + i * 14, "io", h=0.955 + 0.03 * (i % 2), Lh=V((0.08, 0.14, -0.80 - 0.04 * (i % 2))),
        Rh=V((-0.08, 0.12, -0.84 + 0.04 * (i % 2))))
for f in (G, P):
    f.K(b(3) - 9, "io")
    f.K(b(3) - 4, "out", h=0.84, lean=10)                  # dip...
    f.guard(b(3) + 3, "back", meta={"replant": True})      # ...and snap up into the guard
pr.event(b(3) + 1, "stomp", Vector((0, 0, TOP)), Vector((1, 0, 0)), "G", 0.5, 0, "L", Vector((0, 0, 1)))
bounce(b(3) + 10, b(5.6), sep=5.6, rot=24, shift=(0.3, -0.5))

# ================================================================ first chain: something lands every half beat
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

# ================================================================ the clash: both lunge with a cross, fists meet
tc = b(12.25)
mid, ang, sep = pr.stage(tc - 16)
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
pr.event(tc, "clash", Vector((mid.x, mid.y, TOP + 3.85)), ax.copy(), "G", 2.0, 9, "R", ax.copy())
bounce(tc + 84, tc + 88, sep=5.2, rot=-10)

# ================================================================ the flurry; Kindred ends it with a spinning backfist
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

# ================================================================ Kindred presses, grabs and throws, then the ground slam
strike(G, b(20.25), "jab", "block", power=0.7)
strike(G, b(20.75), "bodyR", "hit", power=0.9)
strike(P, b(21.25), "hookL", "dodge", dodge="duck")
strike(G, b(21.75), "upperR", "hit", power=1.1, kb=0.5)
tg = b(22.5)
tland, land_xy = grab_throw(G, tg)
_al = (land_xy - xy(G.pose_at(tland))).normalized()
ts = b(24.25)
t_up = ground_slam(G, ts, land_xy, Vector((-_al.y, _al.x, 0)))

# ================================================================ second wind: you get up, and the aura flares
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
pr.event(t_power, "power", Vector((xy(P.pose_at(t_power)).x, xy(P.pose_at(t_power)).y, TOP)), _away.copy(), "P", 2.0,
         0, "R", Vector((0, 0, 1)), [])

# ================================================================ the comeback chain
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

# ================================================================ the finish: slow slip, liver shot, launcher, jump slam
th = b(kf)
strike(P, th, "overR", "dodge", dodge="slipL", lead=20, wind=10, ease="in2", dodge_lead=20, recover=20)
events[-1]["kind"] = "slowmiss"
strike(G, b(kf + 0.9), "bodyL", "hit", power=1.2, kb=0.3)
t_body = b(kf + 0.9)
tu = b(kf + 1.8)
strike(G, tu, "upperR", "hit", power=1.6, hs=9, kb=0.5, big=True)
events[-1]["kind"] = "launch"
# you leave the canvas
hs_u = 9
pp = P.pose_at(tu + hs_u + 3)
al = aim_dir(G, tu)
P.K(tu + hs_u + 4, "lin")
tf = tu + 48                                              # the hammer lands here
P.K(tu + hs_u + 16, "out", meta={"keep_yaw": True}, x=pp["x"] + al.x * 0.7, y=pp["y"] + al.y * 0.7,
    air=1.5, lean=-26, h=1.0, **FLOAT)
P.K(tf, "io", meta={"keep_yaw": True}, x=pp["x"] + al.x * 0.95, y=pp["y"] + al.y * 0.95, air=2.0, lean=-40,
    Lk=V((-0.2, 0.3, -0.9)), Rk=V((0.2, 0.45, -0.8)))
P.lock = tf - 1
# Kindred crouches, leaps above you and hammers you into the canvas with both fists
side_f = Vector((al.y, -al.x, 0))
G.K(tu + hs_u + 4, "out")
gp = G.pose_at(tu + hs_u + 4)
pb_ = xy(P.pose_at(tf))
jx = pb_ - al * 1.3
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
pr.event(tf, "ko", hit_pt.copy(), Vector((0, 0, -1)), "G", 2.5, HS_F, "R", al.copy(), [])
# driven straight down into the canvas
P.K(tf + HS_F, "lin", meta={"keep_yaw": True}, clean=10, hpitch=26, Lh=V((-0.2, 0.6, 0.5)), Rh=V((0.2, 0.6, 0.5)),
    Lk=V((-0.2, 0.55, -0.75)), Rk=V((0.2, 0.6, -0.7)))
P.jitter.append((tf, tf + HS_F, 0.045))
P.bump("UpperTorso", tf, True, 0.16, decay=14)
hl = 0.52 / P.pelH
down = pb_ + al * 0.7
tl = tf + HS_F + 6                                           # crashes onto the canvas
P.K(tl, "in2", meta={"keep_yaw": True}, x=down.x, y=down.y, air=0.0, h=hl, **LYING)
P.K(tl + 8, "out", meta={"keep_yaw": True}, x=down.x + al.x * 0.25, y=down.y + al.y * 0.25, air=0.38, lean=-78,
    Lk=V((-0.24, 0.3, -0.9)), Rk=V((0.3, 0.36, -0.85)), Lh=V((-0.6, 0.3, 0.3)), Rh=V((0.5, 0.3, 0.0)))
P.K(tl + 16, "in2", meta={"keep_yaw": True}, x=down.x + al.x * 0.35, y=down.y + al.y * 0.35, air=0.0, **LYING)
P.K(tl + 44, "out", meta={"keep_yaw": True})
P.K(tl + 80, "io", meta={"keep_yaw": True}, hyaw=30, hroll=12, Rh=V((0.6, -0.08, -0.3)))    # goes limp
pr.event(tl, "land", Vector((down.x, down.y, TOP)), al.copy(), "G", 1.9, 0, "R", al.copy(), [])
pr.event(tl + 16, "land2", Vector((down.x, down.y, TOP)), al.copy(), "G", 0.8, 0, "R", al.copy(), [])
# Kindred follows through and drops back to the canvas, fists down
gland = down - al * 2.6
G.K(tf + HS_F + 4, "out", air=2.3, lean=46, clean=36, Lw=hit_pt - side_f * 0.16 - Vector((0, 0, 0.8)),
    Rw=hit_pt + side_f * 0.16 - Vector((0, 0, 0.8)))
G.K(tl + 4, "in2", meta={"replant": True}, x=gland.x, y=gland.y, air=0.0, free=0.0, h=0.64, lean=28, clean=20,
    hpitch=10, Lwk=0.0, Rwk=0.0, Lh=V((0.25, 0.55, -0.65)), Rh=V((-0.25, 0.55, -0.65)), Lk=GUARD["Lk"],
    Rk=GUARD["Rk"])
pr.event(tl + 4, "stomp", Vector((gland.x, gland.y, TOP)), al.copy(), "G", 0.8, 0, "R", al.copy(), [])
G.K(tl + 22, "out", h=0.8, lean=14, clean=10, hpitch=4)

# ================================================================ victory: stands, turns away from you... and dances
te = tl + 36
G.K(te, "io", **RELAX)
gy = G.pose_at(te)["yaw"]
ge = xy(G.pose_at(te))
G.K(te + 18, "io", meta={"keep_yaw": True}, hpitch=10, clean=6)               # breath out
away = Vector((math.cos(math.radians(gy + 180)), math.sin(math.radians(gy + 180)), 0))
G.K(te + 44, "io", yaw=gy + 175, x=ge.x + away.x * 0.6, y=ge.y + away.y * 0.6, hpitch=0, clean=2)
G.K(te + 70, "io", yaw=gy + 180, x=ge.x + away.x * 1.7, y=ge.y + away.y * 1.7, h=0.97)
DY = gy + 180
dbase = ge + away * 1.7
td = te + 84                                                  # the dance starts on this frame
G.K(td - 6, "io", yaw=DY, x=dbase.x, y=dbase.y, **{**RELAX, "h": 0.95})
# the real default dance, retargeted from the motion file
dance = MotionClip(pr.path("default_dance_motion.json"))
tdance_end = dance.apply(G, td, yaw=DY, x=dbase.x, y=dbase.y, first=41, fps=pr.fps)
tpose = tdance_end + 16
G.K(tpose, "back", meta={"replant": True}, yaw=DY, x=dbase.x, y=dbase.y, free=0.0, h=1.0, lean=-8, clean=-10,
    roll=0, ptw=0, ctw=0, croll=0, hpitch=-14, hroll=0, hyaw=0, Lh=V((-0.35, 0.1, 0.95)), Rh=V((0.35, 0.1, 0.95)),
    Le=V((-1, -0.2, 0.3)), Re=V((1, -0.2, 0.3)), Lk=GUARD["Lk"], Rk=GUARD["Rk"])     # ...and the V to finish
END = tpose + 70

# ================================================================ project hooks for the pipeline
pr.grapple = [(tg - 14, tland + 6), (ts - 30, ts + 12), (tu - 10, tl + 24)]     # bodies may touch here
pr.rising = [(t_power, t_shove + 30, "P"), (th - 10, tf + HS_F + 30, "G")]       # aura embers
pr.extra_ghosts = [("P", tg + o_) for o_ in (8, 12, 16)]                      # the thrown fighter's arc
pr.aura_keys["P"] += [(t_power - 2, 0.0), (t_power + 1, 3.2), (t_power + 16, 1.1), (t_shove + 16, 1.1),
                      (t_shove + 44, 0.0)]
pr.aura_keys["G"] += [(th - 24, 0.0), (th - 8, 0.9), (tf - 1, 0.9), (tf + 1, 3.2), (tf + HS_F + 20, 0.9),
                      (te + 40, 0.6), (te + 80, 0.0)]
pr.slowmo = [t_spin1, tc, tg, ts, t_power, t_spin2, t_shove, tu, tf]
pr.music_align = tf                                           # the finisher lands on bar 1 of the music
pr.marks = {"scene": {"dance_out": [td, tdance_end, tpose]},
            "hud": {"ko": tf, "power": t_power, "dance": [td, tpose]}}
t_clash, t_ko, t_launch = tc, tf, tu
pr.cuts = [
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


def bell_and_zzz(s):
    """After the knockout: the bell, then a z-z-z that comes from where you lie (panned, quieter further away)."""
    from bpy_extras.object_utils import world_to_camera_view
    put, samp, Fm, FPS, SR, mix, scene = s.put, s.samp, s.Fm, s.FPS, s.SR, s.mix, s.scene
    N, N_OUT, n_total = s.N, s.N_OUT, s.n_total
    for i in range(3):
        put(samp("impactBell_heavy", 1.0), (Fm(tl + 40 + i * 16) - 1) / FPS, 0.3, 0.0)
    with wave.open(os.path.join(s.SFXDIR, "ko_zzz.wav")) as w_:
        zzz = np.frombuffer(w_.readframes(w_.getnframes()), dtype="<i2").astype(np.float32) / 32768
    zzz = zzz / (np.abs(zzz).max() + 1e-6)
    zzz = np.convolve(zzz, np.ones(5) / 5, "same")             # a touch softer, like it's across the ring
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


pr.sound_cues = [bell_and_zzz]
pr.finish(END)
