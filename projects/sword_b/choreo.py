"""
Sword fight B: fighter_c in the Shedletsky role vs Kindred (fighter_a) in the 1x1x1x1 role. You win.
Paced on the reference "FINAL SHOWDOWN" (its own soundtrack, music_b_hq.wav): video 0-30 s (the walk-in, the
stare-down, the first clash on the 7.5 s drop, the long rally) then 60-95 s (your slashes, her dash, you on one
knee, the second blade, the dual-wield comeback, the last clash and your finishing dash-through on white).
Every contact sits on the 160 BPM beat grid (or its half beats in the flurries). No ground slams: nobody gets
launched or slammed; the finish is a cut, and she sinks to her knees. Vt(s) = our frame for second s of the video.

Look: The Tempest in the white / purple mood. Kindred: two katanas (glitch), tail physics. You: purple blade (shine),
a second one appears in your left hand at 70.6 s.

    py make.py build sword_b
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from mathutils import Vector  # noqa: E402

from animkit.core import V  # noqa: E402
from animkit.moves.swords import Swords  # noqa: E402
from animkit.production import Production  # noqa: E402

pr = Production(*sys.argv[sys.argv.index("--") + 1:][:3])
G, P = pr["G"], pr["P"]
SEGS = pr.cfg["music"]["segments"]
TRACK0 = 0.023                                       # the track runs 0.023 s ahead of the video
BEAT0, BEAT = 0.138, 60 / 160                        # first beat (video seconds), beat length


def Vt(s):
    """Our frame for second s of the original video (inside one of the kept segments)."""
    r, acc = s + TRACK0, 0.0
    for s0, s1 in SEGS:
        if s0 - 0.05 <= r <= s1 + 0.01:
            return int(round((acc + max(0.0, r - s0)) * pr.fps)) + 1
        acc += s1 - s0
    raise ValueError(f"{s} s is not in the kept music")


def b(k):
    """Video second of beat k."""
    return BEAT0 + k * BEAT


def busy(gap=2):
    return max(G.lock, P.lock) + gap


pr.smear = "crescent"
pr.auras = [("Katana", "glitch"), ("Katana2", "glitch"), ("Blade", "shine"), ("Blade2", "shine")]
pr.tails = [("G", "Handle2")]
sw = Swords(pr, gap=4.4)
sw.arm(G, pr.prop("Katana", "katana", glow=pr.tint["G"]), "R", grip="dual",
       off=pr.prop("Katana2", "katana", glow=pr.tint["G"]))
blade = pr.prop("Blade", "greatsword", glow=pr.tint["P"], length=3.4)
blade2 = pr.prop("Blade2", "greatsword", glow=pr.tint["P"], length=3.2)
sw.arm(P, blade, "R", grip="one")
# formal guards only where they square up (stare-down, stand-offs); mid-exchange a loose ready
blade2.hold(1, P, "L").hide(1)                       # in your left hand all along, unseen until 70.6 s


def exchange(beats):
    """[(video second, attacker, kind, result, {extra}), ...]: one contact per entry."""
    last = 0
    for e in beats:
        s, tag, kind, result = e[:4]
        kw = dict(e[4]) if len(e) > 4 else {}
        if result == "parry":
            kw = {"hs": 3, **kw}
        t = Vt(s)
        assert t > last, s
        sw.fast(pr[tag], t, kind, result, **kw)
        last = t
    return last


def alternating(k0, k1, first, kinds, step=1.0, p_hands=False, extra=None):
    """Beats k0..k1 (step 1 = every beat, 0.5 = half beats), attackers alternating from `first`; Kindred (and you,
    once you have two blades) alternate hands."""
    out, tag, hands, i, k = [], first, {"G": "R", "P": "R"}, 0, k0
    while k <= k1 + 1e-6:
        kind = kinds[i % len(kinds)]
        kw = {}
        if tag == "G" or p_hands:
            kw["hand"] = hands[tag]
            hands[tag] = "L" if hands[tag] == "R" else "R"
        kw.update((extra or {}).get(i, {}))
        res = kw.pop("result", "parry")
        out.append((b(k), tag, kind, res, kw))
        tag = "P" if tag == "G" else "G"
        i += 1
        k += step
    return out


KINDS = ["horiz", "down", "rising", "diag", "horiz", "thrust", "down", "diag", "rising"]

# ================================================================ 0-2.5: you walk in out of the dark
WALK = dict(Rh=V((0.2, 0.25, -0.75)), Rg=V((0.6, 0.78, -0.12)), Rgk=1.0, twoh=0.0, Lgk=0.0, h=0.97, lean=4, clean=2,
            ptw=-8, ctw=0, hpitch=4, roll=0, croll=0, free=0.0)
sw.stance(G, 1, kind="dual_low", x=-2.9, y=0.0, h=0.62, lean=34, clean=20, hpitch=32)          # she waits, head down
x, t, step_i = 15.0, 1, 0
P.K(1, "io", x=x, y=0.6, **WALK)
while t < Vt(5.4):
    t += 27
    x = max(4.6, x - 0.95)
    sw_ = 0.22 if step_i % 2 else -0.22
    P.K(t, "io", x=x, y=0.6 - 0.6 * min(1.0, t / Vt(5.4)), h=0.97 - (0.025 if step_i % 2 else 0.0),
        Lh=V((-0.2, sw_, -0.82)), roll=2.0 if step_i % 2 else -2.0)
    step_i += 1
sw.stance(P, Vt(6.6), "io", "plow", x=2.9, y=0.0)                                         # into guard
P.lock = Vt(6.6)

# ---- 3.8-5: she rises; 5-6: her eyes; 6-7.4: the stare-down
sw.stance(G, Vt(3.9), "io", "dual_low", h=0.62, lean=34, clean=20, hpitch=32)
sw.stance(G, Vt(4.9), "out", "dual_x")
sw.stance(G, Vt(6.4), "io", "jedi")
G.lock = Vt(6.4)

# ================================================================ 7.54: the drop - your first cut, she blocks it
exchange([(7.54, "P", "diag", "parry", {"power": 1.6, "hs": 8, "lead": 6, "wind": 10})])

# ---- 8-14: the long rally, one action per beat
exchange(alternating(21, 37, "G", KINDS, extra={5: {"result": "dodge", "dodge": "side"},
                                                10: {"result": "dodge", "dodge": "hop"}}))

# ---- 14.4-15.9: you spin your blade into a shield; she hits it three times
sw.spin_guard(P, max(Vt(b(38)), busy(1)), Vt(b(42)))
for k, kind, hand in ((39, "horiz", "L"), (40, "diag", "R"), (41, "down", "L")):
    sw.swing(G, Vt(b(k)), kind, "spin", lead=5, wind=6, recover=4, hand=hand)

# ---- 16.3-21.5: the rally picks up, then half-beat flurry, ending in a bind
exchange(alternating(43, 51, "P", KINDS[3:] + KINDS[:3]))
exchange(alternating(52, 57, "G", KINDS, step=0.5))
sw.clash(max(Vt(22.26), busy(6)), kinds=("down", "rising"), power=2.0, hs=10, grind=18)

# ---- 22.8-30: she backs off and circles; two quick tests before the music jumps
sw.circle(busy(4), Vt(26.9), sep=8.0, rot=-35, kind={"G": "dual_low", "P": "tail"}, every=50)
exchange([(b(73), "G", "thrust", "parry", {"hand": "R"}), (b(74), "P", "diag", "parry"),
          (b(76), "G", "horiz", "parry", {"hand": "L"}), (b(77), "P", "down", "parry", {"power": 1.4, "hs": 6})])
sw.circle(busy(4), Vt(29.9), sep=6.0, rot=10, kind={"G": "dual_low", "P": "tail"}, every=40)

# ================================================================ 60-64: (the music jumps) your purple slashes
exchange([(b(161), "P", "diag", "parry", {"power": 1.3}), (b(162), "P", "horiz", "parry", {"power": 1.3}),
          (b(163), "P", "rising", "parry", {"power": 1.3}),
          (b(164), "P", "down", "hit", {"power": 1.6, "kb": 1.4}),
          (b(166), "G", "diag", "parry", {"hand": "R"}), (b(167), "P", "horiz", "parry"),
          (b(168), "G", "rising", "parry", {"hand": "L"}), (b(169), "P", "diag", "parry"),
          (b(170), "G", "down", "parry", {"hand": "R"})])

# ---- 65: she dashes through you... and you drop to one knee
sw.use(G, "L")
sw.dash(G, max(Vt(b(173)), busy(4)), power=1.6, hs=8, past=3.4, react=14)
t_knee = P.lock + 16
P.K(t_knee, "out", h=0.52, lean=24, clean=14, hpitch=18, free=0.0, Rh=V((0.2, 0.45, -0.45)),
    Rg=V((0.35, 0.55, 0.76)), Lh=V((-0.15, 0.35, -0.75)), Lgk=0.0)
P.K(Vt(68.8), "io", h=0.5, lean=28, clean=16, hpitch=24)                                   # catching your breath
sw.stance(G, max(G.lock + 30, Vt(66.4)), "io", "dual_low")                                     # she turns, waits
sw.stance(P, Vt(69.7), "out", "plow")                                                       # back up

# ---- 70.6: a second blade in your left hand
t_b2 = Vt(b(188))
blade2.show(t_b2)
sw.arm(P, blade, "R", frame=t_b2, grip="dual", off=blade2)
pr.event(t_b2, "power", P.points(P.pose_at(t_b2))["chest"], Vector((0, 0, 1)), "P", 1.0, 0, "R", Vector((0, 0, 1)),
         ["power"])
sw.stance(P, t_b2 + 30, "io", "dual_x")
P.lock = t_b2 + 30

# ================================================================ 72-79: the comeback, both blades
exchange(alternating(192, 202, "P", KINDS[1:] + KINDS[:1], p_hands=True,
                     extra={7: {"result": "dodge", "dodge": "slipL"}}))
exchange(alternating(204, 209.5, "P", KINDS[4:] + KINDS[:4], step=0.5, p_hands=True))
exchange([(b(210), "P", "diag", "hit", {"hand": "R", "power": 1.5, "kb": 1.4})])

# ---- 79.6-84: she throws everything; one more bind; you hold
exchange([(b(212), "G", "down", "parry", {"hand": "R", "power": 1.4, "hs": 5}),
          (b(213), "G", "horiz", "parry", {"hand": "L"}), (b(214), "P", "diag", "parry", {"hand": "L"}),
          (b(215), "G", "rising", "parry", {"hand": "R"})])
sw.clash(max(Vt(b(217)), busy(6)), kinds=("rising", "down"), power=2.2, hs=12, grind=16)
exchange([(b(220), "P", "horiz", "parry", {"hand": "R"}), (b(221), "G", "diag", "parry", {"hand": "L"}),
          (b(222), "P", "rising", "parry", {"hand": "L"}),
          (b(223), "G", "thrust", "dodge", {"hand": "R", "dodge": "side"}),
          (b(224), "P", "down", "parry", {"hand": "R", "power": 1.5, "hs": 6})])

# ================================================================ 85.26: "it's over" - you cut straight through her
sw.use(P, "R")
t_fin = max(Vt(b(227)), busy(4))
sw.dash(P, t_fin, power=2.4, hs=12, past=3.6, react=20)
pr.silhouettes.append((t_fin, t_fin + 80, (1.0, 1.0, 1.0), (1.0, 1.0, 1.0)))
# she drops both blades and sinks to her knees (no slam)
tk = G.lock + 6
gp = G.pose_at(tk)
for prop, side in (("Katana", 1.0), ("Katana2", -1.0)):
    q = next(p for p in pr.props if p.name == prop)
    q.drop(tk, tk + 26, at=(gp["x"] + 0.6, gp["y"] + 1.2 * side), yaw=20.0 * side)
G.K(tk, "out", h=0.62, lean=26, clean=16, hpitch=20, Rgk=0.0, Lgk=0.0, twoh=0.0,
    Rh=V((0.25, 0.35, -0.7)), Lh=V((-0.25, 0.35, -0.7)))
G.K(tk + 22, "out", h=0.46, lean=38, clean=22, hpitch=30)
G.K(tk + 90, "io", h=0.44, lean=50, clean=26, hpitch=40)
G.lock = tk + 90
# you, back turned, lower both blades
P.K(t_fin + 12 + 40, "io", meta={"keep_yaw": True}, h=0.98, lean=2, clean=-2, hpitch=-4,
    Rh=V((0.3, 0.3, -0.6)), Rg=V((0.4, 0.6, -0.45)), Lh=V((-0.3, 0.3, -0.6)), Lg=V((-0.4, 0.6, -0.45)))
total = sum(s1 - s0 for s0, s1 in SEGS)
END = int(total * pr.fps)
pr.marks = {"hud": {"ko": t_fin}}

# ================================================================ cameras: close-ups 1.2 s at most, wide fighting
SIDE = dict(dist=10.5, z=1.9, lookz=0.2, lens=26, follow=0.1)
pr.cuts = sorted([
    (1, dict(anchor="P", look="P", az=(-75, -45), dist=4.6, z=0.6, lookz=-1.8, lens=30, follow=0.3, fstop=2.8)),
    (Vt(2.5), dict(anchor="P", look="Phead", az=-25, dist=(3.8, 3.4), z=3.8, lens=40, fstop=2.8, follow=0.1)),
    (Vt(3.7), dict(anchor="G", look="G", az=30, dist=6.0, z=0.5, lookz=1.5, lens=26, follow=0.1)),
    (Vt(4.9), dict(anchor="G", look="Ghead", az=35, dist=(3.8, 3.4), z=3.4, lens=40, fstop=2.8, follow=0.1)),
    (Vt(5.8), dict(SIDE, az=(-15, -5), dist=(9.5, 8.5))),
    (Vt(7.25), dict(anchor="P", look="Phead", az=-30, dist=4.6, z=3.2, lens=32, fstop=2.8, follow=0.15)),
    (Vt(7.85), dict(SIDE, az=(-8, 4))),
    (Vt(11.0), dict(SIDE, az=(20, 8), dist=10.0)),
    (Vt(14.2), dict(az=(15, 25), dist=8.2, z=2.4, lookz=0.3, lens=28, follow=0.1)),
    (Vt(16.1), dict(SIDE, az=(8, -8))),
    (Vt(19.5), dict(SIDE, az=(-20, -10), z=3.0, dist=9.6)),
    (Vt(22.0), dict(az=(-6, 6), dist=8.2, z=1.2, lookz=0.6, lens=26, follow=0.1)),
    (Vt(23.0), dict(az=(30, -20), dist=(14.0, 12.0), z=2.4, lookz=0.4, lens=24, follow=0.05)),
    (Vt(27.3), dict(SIDE, az=(-5, 5))),
    (Vt(60.0), dict(az=(-30, -20), dist=7.4, z=2.6, lookz=0.3, lens=28, follow=0.12)),
    (Vt(62.1), dict(SIDE, az=(6, -6))),
    (Vt(64.5), dict(az=(25, 40), dist=10.5, z=0.8, lookz=1.0, lens=24, follow=0.15)),
    (Vt(66.2), dict(anchor="P", look="Phead", az=-40, dist=(6.0, 5.4), z=2.4, lens=32, fstop=2.8, follow=0.05)),
    (Vt(67.3), dict(anchor="G", look="Ghead", az=35, dist=6.4, z=3.0, lens=32, fstop=2.8, follow=0.05)),
    (Vt(68.4), dict(anchor="P", look="P", az=(-25, -10), dist=(5.6, 7.2), z=2.2, lens=30, follow=0.08)),
    (Vt(71.6), dict(SIDE, az=(-8, 6))),
    (Vt(74.3), dict(SIDE, az=(25, 10), z=3.0, dist=10.0)),
    (Vt(76.1), dict(SIDE, az=(-8, 8))),
    (Vt(79.2), dict(az=(-30, -15), dist=10.0, z=0.9, lookz=0.8, lens=24, follow=0.12)),
    (Vt(81.2), dict(az=(-5, 5), dist=8.2, z=1.2, lookz=0.6, lens=26, follow=0.1)),
    (Vt(82.4), dict(SIDE, az=(6, -4))),
    (Vt(84.9), dict(az=(-6, 8), dist=12.0, z=1.0, lookz=1.0, lens=24, follow=0.1)),
    (t_fin + 82, dict(az=(35, 15), dist=(9.0, 10.5), z=(2.0, 2.8), lookz=0.4, lens=28, follow=0.05)),
], key=lambda c: c[0])
pr.tails.append(("G", "Handle8", dict(pair=True, anchor="Head", root_at="tail", prefix="Ear", bones=2, stiff=0.42,
                                      damp=0.74, sway=0.012, gravity=0.0012, max_bend=16.0, glue=0.3)))  # her ears flick
pr.finish(END)
