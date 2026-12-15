"""
Sword fight A: Kindred (fighter_a) in the 1x1x1x1 role vs fighter_c in the Shedletsky role. Kindred wins.
Paced on the reference video's own fight (its 41-82 s): the soundtrack plays from 41 s, and every blade contact in
the fight sections lands on one of the track's own accents (see animkit/music.py), densest in the climax
(63.8-77.1 s) that leads to your defeat. T(s) = our frame for second s of the original video. See REFERENCE.md.

Kindred: two katanas (glitch auras), alternating hands. You: one solid purple blade (shine), free hand for balance.
Spacing: bodies stay about one sword apart (Swords gap 4.4); only clashes and knockdowns close it.

    py make.py build sword_a
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402

from animkit import drop, poses  # noqa: E402
from animkit.core import V  # noqa: E402
from animkit.moves.swords import Swords  # noqa: E402
from animkit.production import Production  # noqa: E402

pr = Production(*sys.argv[sys.argv.index("--") + 1:][:3])
G, P = pr["G"], pr["P"]
START = pr.cfg["music"]["segments"][0][0]


def T(s):
    return int(round((s - START) * 60)) + 1


def busy(gap=2):
    return max(G.lock, P.lock) + gap


pr.smear = "crescent"
pr.tails = [("G", "Handle2"),                       # Kindred's tail swings with her (tail.py)
            ("P", "Handle8", dict(anchor="UpperTorso", root_at="tail", prefix="Cape", back_only=True, floor=True,
                                  glue=0.12, bones=4, stiff=0.3, damp=0.8, sway=0.03, gravity=0.003, max_bend=16))]
                                                     # ...and your cloak hangs from your shoulders and trails you
pr.auras = [("Katana", "glitch"), ("Katana2", "glitch"), ("Blade", "shine")]
sw = Swords(pr, gap=4.4)
sw.arm(G, pr.prop("Katana", "katana", glow=pr.tint["G"]), "R", grip="dual",
       off=pr.prop("Katana2", "katana", glow=pr.tint["G"]))
sw.arm(P, pr.prop("Blade", "greatsword", glow=pr.tint["P"], length=3.4), "R", grip="one")
PARRY = {"hs": 3}                                    # rally blocks: a 3-frame hold, then straight into the next


def exchange(beats):
    """beats: [(second, attacker, swing kind, result, {extra}), ...] - one blade contact on each listed second
    (the seconds are the track's accents, from animkit.music.Track.accents)."""
    last = 0
    for b in beats:
        s, tag, kind, result = b[:4]
        kw = dict(b[4]) if len(b) > 4 else {}
        if result == "parry":
            kw = {**PARRY, **kw}
        t = T(s)
        assert t > last, (s, "beats must be in order")
        sw.fast(pr[tag], t, kind, result, **kw)
        last = t
    return last


# ================================================================ 41-46.9: you open, she blocks with both blades
# formal guards only where they square up (opening, stand-offs); mid-exchange they flow through a loose ready
sw.stance(G, 1, kind="jedi", x=-2.8, y=0.0)
sw.stance(P, 1, kind="plow", x=2.8, y=0.0)
exchange([
    (41.44, "P", "diag", "parry"),
    (42.08, "P", "horiz", "parry"),
    (42.50, "G", "thrust", "parry", {"hand": "R"}),
    (43.03, "P", "down", "parry", {"power": 1.6, "hs": 6, "lead": 6, "wind": 10}),
    (43.45, "G", "diag", "parry", {"hand": "L"}),
    (43.98, "G", "thrust", "dodge", {"hand": "R", "dodge": "side"}),
    (44.40, "P", "rising", "parry"),
])
sw.clash(max(T(44.82), busy(8)), kinds=("down", "rising"), power=1.9, hs=10, grind=14)

# ---- 46.3: she cuts you down (the reference's first knockdown)
land1 = sw.knockdown(G, max(T(46.30), busy(4)), "horiz", power=2.0)

# ================================================================ 48-63.6: the break - you get up, she stalks you
ready = sw.kipup(P, land1 + 1, lie=max(0, T(48.0) - land1))
ready_stalk = ready
STALK = {"G": "dual_ready", "P": "tail"}            # she stalks, shoulders down, both blades low; you hide yours low
sw.circle(ready + 2, T(54.8), sep=8.2, rot=32, kind=STALK, every=50)
sw.circle(T(54.8) + 1, T(59.0), sep=6.0, rot=-24, kind={"G": "dual_x", "P": "long"}, every=44)
# 59.2-63.4: no more waiting - they close in and trade on every beat, into the kick at 63.8
exchange([
    (59.19, "P", "thrust", "parry", {"power": 1.2}),
    (59.61, "G", "diag", "parry", {"hand": "R"}),
    (60.03, "P", "horiz", "parry"),
    (60.45, "G", "rising", "parry", {"hand": "L"}),
    (60.87, "P", "diag", "parry"),
    (61.30, "G", "thrust", "dodge", {"hand": "R", "dodge": "side"}),
    (61.72, "P", "down", "parry", {"power": 1.3}),
    (62.14, "G", "horiz", "parry", {"hand": "L"}),
    (62.56, "P", "rising", "parry"),
    (62.99, "G", "diag", "parry", {"hand": "R"}),
    (63.41, "P", "horiz", "parry", {"power": 1.3}),
])

# ================================================================ 63.8-77.1: the music kicks off - non-stop
# rally 1: she leads, alternating blades; you answer every other accent
exchange([
    (63.83, "G", "diag", "parry", {"hand": "R"}),
    (64.04, "P", "horiz", "parry"),
    (64.46, "G", "rising", "parry", {"hand": "L"}),
    (64.68, "P", "diag", "parry"),
    (65.20, "G", "down", "parry", {"hand": "R"}),
    (65.52, "P", "rising", "parry"),
    (66.15, "G", "horiz", "parry", {"hand": "L"}),
    (66.37, "P", "down", "parry", {"power": 1.3}),
])
# 66.6: she launches you, 67.2: cuts you out of the air, 67.7: you spring up, 68.06: lunge straight back in
sw.use(G, "R")
apex = sw.launch(G, max(T(66.58), busy(2)), power=1.9, height=2.4)
land2 = sw.air_slash(G, max(apex + 4, T(67.21)))
ready = sw.kipup(P, land2 + 1, lie=max(0, T(67.60) - land2 - 1))
# you hop back out of her reach... then blur straight back in on the beat, leaving afterimages
gp_, pp_ = G.pose_at(ready), P.pose_at(ready)
toward = Vector((gp_["x"] - pp_["x"], gp_["y"] - pp_["y"], 0)).normalized()
sw.stance(P, ready + 9, "out", "tail", x=pp_["x"] - toward.x * 2.4, y=pp_["y"] - toward.y * 2.4, h=0.72, lean=-6,
          clean=-8)
P.lock = ready + 9
t_dash = max(T(68.37), ready + 24)
sw.fast(P, t_dash, "thrust", "parry", power=1.5, lead=9, wind=4, hs=5)
pr.extra_ghosts += [("P", t_dash - o_) for o_ in (8, 6, 4, 2)]
# rally 2: faster, both ways; one of hers gets through (70.38) and she presses
exchange([
    (68.58, "P", "diag", "parry"),
    (68.79, "G", "rising", "parry", {"hand": "L"}),
    (69.11, "P", "down", "parry"),
    (69.43, "G", "diag", "parry", {"hand": "R"}),
    (69.74, "P", "horiz", "parry"),
    (69.96, "G", "thrust", "parry", {"hand": "L"}),
    (70.38, "G", "diag", "hit", {"hand": "R", "power": 1.1}),
    (70.70, "G", "horiz", "parry", {"hand": "L"}),
    (70.91, "P", "rising", "parry"),
    (71.22, "G", "down", "parry", {"hand": "R"}),
    (71.43, "P", "diag", "parry"),
    (71.65, "G", "rising", "parry", {"hand": "L"}),
    (71.96, "P", "horiz", "parry"),
])
# 72.17: you duck under her cut... 72.81: and she floors you again
sw.fast(G, max(T(72.17), busy(1)), "horiz", "dodge", hand="R", dodge="duck")
sw.use(G, "L")
land3 = sw.knockdown(G, max(T(72.81), busy(4)), "down", power=2.2, hs=8)
ready = sw.kipup(P, land3 + 1, lie=2)
# 73.8-74.8: you're up just in time for three huge blocks (star bursts)
for s, kind, hand in ((73.76, "diag", "R"), (74.50, "horiz", "L"), (74.81, "down", "R")):
    sw.swing(G, max(T(s), busy(2)), kind, "parry", power=1.9, hs=6, lead=6, wind=9, hand=hand)
# rally 3: the last exchange; her final cut gets through and you stagger
exchange([
    (75.02, "P", "diag", "parry"),
    (75.34, "G", "horiz", "parry", {"hand": "L"}),
    (75.66, "P", "rising", "parry"),
    (75.98, "G", "diag", "parry", {"hand": "R"}),
    (76.29, "P", "down", "parry"),
    (76.50, "G", "rising", "parry", {"hand": "L"}),
    (76.71, "P", "horiz", "parry"),
    (77.14, "G", "diag", "hit", {"hand": "R", "power": 1.5, "kb": 1.6}),
])

# ================================================================ 77.2-79: you drop to a knee; she sets both blades together
t_kneel = max(T(77.45), P.lock + 4)
P.K(t_kneel, "out", h=0.6, lean=18, clean=10, hpitch=10, free=0.0, Lgk=0.0,
    Rh=V((0.25, 0.35, -0.4)), Rg=V((0.4, 0.55, 0.73)), Lh=V((-0.2, 0.4, -0.55)))
P.K(t_kneel + 14, "out", h=0.5, lean=12, clean=6, hpitch=4)
P.K(T(78.6), "io", h=0.5, lean=4, clean=-4, hpitch=-20)                     # looking up at her, can't move
P.K(T(79.0), "io", h=0.5, lean=2, clean=-6, hpitch=-24)
P.lock = T(79.0)
sw.use(G, "R")
sw.grip["G"] = "two"                                 # both hands on one line: the two blades stacked as one
t_set = max(T(78.05), G.lock + 6)
G.K(t_set, "io", h=0.78, lean=10, clean=6, hpitch=6, twoh=1.0, Rgk=1.0, Lgk=1.0, ptw=-50, ctw=-25,
    Rh=V((0.45, -0.1, 0.05)), Rg=V((0.7, -0.7, 0.12)), Rf=V((0.3, 0.5, 0)), Lf=V((-0.3, -0.5, 0)))
G.K(T(78.75), "io", h=0.76, lean=12, clean=8, ptw=-58, ctw=-30)              # the coil before the cut
G.lock = T(78.75)

# ================================================================ 79.04: one cut, at the neck - red, white, black
t_fin = T(79.04)
HOLD = 45                                            # extra frames the execution freezes for (the ending moves later)


def Tx(s):
    """A time after the execution, pushed back by the freeze."""
    return T(s) + HOLD


sw.swing(G, t_fin, "horiz", "hit", power=2.8, hs=30 + HOLD, kb=0.0, ev_kind="ko", target="head", lead=8, wind=12,
         recover=40, tags=("finish",))
land_ko = t_fin
pr.silhouettes.append((t_fin, t_fin + 30 + HOLD, (0.92, 0.02, 0.02), (0.92, 0.02, 0.02), {"fx": False}))
P.K(Tx(79.5), "out", **poses.lying(P))                                      # (you're done)
P.lock = Tx(79.5)
# she straightens up over you, both blades lowered... then hears something, and looks up
G.K(Tx(79.95), "out", h=1.0, lean=-2, clean=-4, hpitch=6, free=0.0, air=0.0, twoh=0.0,
    Rh=V((0.15, 0.3, -0.5)), Rg=V((0.35, 0.78, -0.42)), Lh=V((-0.15, 0.3, -0.5)), Lg=V((-0.35, 0.78, -0.42)))
G.K(Tx(80.55), "io", hpitch=-8)
G.K(Tx(80.85), "out", hpitch=-38, clean=-10, lean=-6)                       # ...and sees it
G.lock = Tx(81.9)

# ================================================================ 79.9-81.75: a nuke falls out of the blood moon
TOP = pr.top
MOON = Vector((20.0, 200.0, TOP + 70.0))
gp, pp = G.pose_at(Tx(79.9)), P.pose_at(Tx(79.9))
GZ = Vector(((gp["x"] + pp["x"]) / 2, (gp["y"] + pp["y"]) / 2, TOP))
NUKE0 = MOON + (GZ - MOON).normalized() * 24.0                              # out of the moon's face
t_n0, t_boom = Tx(79.9), Tx(81.75)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
drop.falling(pr, os.path.join(ROOT, "Blender Project", "sword_a", "nuke", "nuke_obj.obj"),
             NUKE0, GZ + Vector((0, 0, 1.0)), t_n0, t_boom, length=44.0, name="Nuke", body=(0.42, 0.43, 0.46))
away = Vector((GZ.x - MOON.x, GZ.y - MOON.y, 0)).normalized()               # from the moon toward the fight
side = Vector((-away.y, away.x, 0))


def whistle(snd):
    """The cartoon bomb whistle: a falling tone over the whole drop."""
    a, b = (snd.Fm(t_n0) - 1) / snd.FPS, (snd.Fm(t_boom) - 1) / snd.FPS
    n = int((b - a) * snd.SR)
    t = np.arange(n) / snd.SR
    f = 2100.0 * (420.0 / 2100.0) ** (t / max(t[-1], 1e-3)) * (1 + 0.006 * np.sin(2 * np.pi * 6 * t))
    sig = np.sin(2 * np.pi * np.cumsum(f) / snd.SR) * np.minimum(1, t / 0.15) * (0.6 + 0.4 * t / t[-1])
    snd.put(sig.astype(np.float32), a, 0.22, 0.0)


pr.sound_cues.append(whistle)
END = t_boom + 1                                     # the moment it lands: cut to the explosion clip (make.py)
pr.marks = {"hud": {"ko": land_ko}}

# ================================================================ cameras: wide side-on takes, few cuts
SIDE = dict(dist=10.5, z=1.9, lookz=0.2, lens=26, follow=0.1)
pr.cuts = sorted([
    (1, dict(SIDE, az=(-12, 4), dist=(12.5, 10.5))),
    (land1 - 26, dict(az=(25, 40), dist=(10.5, 9.5), z=0.8, lookz=1.0, lens=24, follow=0.15)),
    (land1 + 20, dict(anchor="G", look="Ghead", az=40, dist=(8.8, 8.0), z=3.4, lens=32, fstop=4.0, follow=0.05)),
    (T(51.5), dict(anchor="P", look="Phead", az=-40, dist=(8.8, 8.2), z=3.2, lens=32, fstop=4.0, follow=0.05)),
    (T(55.0), dict(az=(35, -25), dist=(15.0, 12.5), z=2.4, lookz=0.4, lens=24, follow=0.04)),
    (T(59.8), dict(SIDE, az=(-6, 6))),
    (T(64.95), dict(az=(8, 22), dist=(3.0, 2.6), z=(10.5, 9.5), lookz=0.0, lens=20, follow=0.25)),  # straight down on it
    (apex - 16, dict(az=(20, 35), dist=(11.5, 10.5), z=0.7, lookz=1.4, lens=22, follow=0.2)),
    (land2 - 2, dict(SIDE, az=(-10, -2))),
    (T(70.2), dict(SIDE, az=(-32, -20), z=3.0, dist=(11.0, 10.0))),
    (T(72.1), dict(az=(-30, -15), dist=(10.5, 9.8), z=0.8, lookz=0.6, lens=24, follow=0.12)),
    (T(73.5), dict(SIDE, az=(4, -4))),
    (T(75.55), dict(az=(-22, -10), dist=(7.6, 7.0), z=0.22, lookz=2.2, lens=20, follow=0.15)),  # from the floor, up at them
    (T(76.6), dict(SIDE, az=(6, -2))),
    (T(77.25), dict(az=(-8, 6), dist=(12.5, 9.5), z=1.5, lookz=0.5, lens=28, follow=0.08)),
    (T(78.15), dict(anchor="P", look="Phead", az=(-55, -48), dist=(5.2, 4.6), z=2.2, lens=34, fstop=2.8,
                    follow=0.05)),                    # you, on one knee, looking up at her
    (T(78.75), dict(az=(-6, 4), dist=(11.0, 10.0), z=1.2, lookz=0.8, lens=26, follow=0.06)),
    (t_fin, dict(az=0, dist=11.5, z=1.2, lookz=0.9, lens=30, follow=0.0, calm=True)),  # the cut: side-on, both full-length
    (Tx(79.6), dict(SIDE, az=(-4, 4), dist=(9.5, 9.0))),                   # her, standing over you
    (t_n0 + 6, dict(anchor="G", look="mid", lens=22, fstop=11.0, follow=0.0,             # low in front of her, up past
                    at=tuple(GZ + away * 7.0 + side * 2.5 + Vector((0, 0, 0.8))),          # her at the moon: it's coming
                    lookat=tuple(GZ + (MOON - GZ) * 0.22 + Vector((0, 0, 2.0))))),
    (Tx(80.95), dict(anchor="mid", look="mid", lens=18, fstop=11.0, follow=0.0,            # far side-on: the whole drop
                     at=tuple(GZ + side * 55.0 + Vector((0, 0, 8.0))),
                     lookat=tuple(GZ - away * 20.0 + Vector((0, 0, 16.0))))),
], key=lambda c: c[0])
# ---- polish: the two biggest clashes get a speed ramp (rush in, slow right before contact, snap on the hit)
_big = [e for e in pr.events if e["kind"] == "clash" or (e["kind"] == "bladeclash" and e["power"] >= 1.85)]
pr.ramps = sorted({min(_big, key=lambda e: abs(e["frame"] - T(44.82)))["frame"],
                   min(_big, key=lambda e: abs(e["frame"] - T(73.76)))["frame"]})
# the music falls away just before the cut, so the hit lands in near silence, then swells back for the nuke
pr.hush = [(t_fin - 40, t_fin + 72, 0.06)]
# the stalk: eye contact - she holds your gaze and tilts her head, slowly, while she circles
pr.overlays = [("G", ready_stalk + 40, T(51.3), {"hroll": 11.0, "hpitch": -3.0}),
               ("P", ready_stalk + 40, T(52.4), {"hpitch": -2.0})]
pr.tails.append(("G", "Handle8", dict(pair=True, anchor="Head", root_at="tail", prefix="Ear", bones=2, stiff=0.42,
                                      damp=0.74, sway=0.012, gravity=0.0012, max_bend=16.0, glue=0.3)))  # her ears flick
pr.finish(END)
