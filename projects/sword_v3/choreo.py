"""
Sword fight v3: Kindred (fighter_a, katana) vs fighter_c (straight sword), both one-handed.
Style: fast close-range Roblox sword fights - non-stop blocked exchanges on the beat, crescent smears, star flares,
a launch and air slash, a spinning-blade guard, a flash-cut dash, and a silhouette finish.
Music: the ripped showdown track, 160 BPM (one beat = 22.5 frames); it kicks in hard at beat 20 (frame 451).

    py make.py build sword_v3
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from animkit.core import V  # noqa: E402
from animkit.moves.swords import Swords  # noqa: E402
from animkit.production import Production  # noqa: E402

pr = Production(*sys.argv[sys.argv.index("--") + 1:][:3])
G, P = pr["G"], pr["P"]
b, BEAT = pr.b, pr.BEAT
pr.smear = "crescent"
pr.auras = [("Katana", "glitch"), ("Blade", "shine")]
pr.music_align = 1                                   # the track starts on a downbeat at frame 1

sw = Swords(pr, gap=3.0)                             # close range: blades nearly touching
sw.arm(G, pr.prop("Katana", "katana", glow=pr.tint["G"]), "R", grip="one")
sw.arm(P, pr.prop("Blade", "greatsword", glow=pr.tint["P"], length=3.4), "R", grip="one")


def next_beat(fr, extra=0.0):
    return b(math.ceil(pr.binv(fr)) + extra)


# ---- 1. stare-down while the intro plays (bars 1-5), closing in as it builds
sw.stance(G, 1, kind="low", x=-4.6, y=0.0)
sw.stance(P, 1, kind="low", x=4.6, y=0.0)
sw.circle(b(1), b(12), sep=8.4, rot=25, kind="low", every=45)
sw.circle(b(12) + 1, b(19), sep=3.8, rot=10, kind="mid", every=30)

# ---- 2. the music hits: rally 1, an exchange on every beat
R1 = [("G", "diag", "parry"), ("P", "horiz", "parry"), ("G", "down", "parry"), ("P", "rising", "parry"),
      ("G", "thrust", "dodge", {"dodge": "slipR"}), ("P", "diag", "parry"), ("G", "horiz", "parry"),
      ("P", "down", "parry"), ("G", "rising", "parry"), ("P", "thrust", "parry"), ("G", "diag", "parry"),
      ("P", "horiz", "dodge", {"dodge": "duck"}), ("G", "down", "parry"), ("P", "diag", "parry"),
      ("G", "rising", "parry")]
sw.rally(b(20), BEAT, R1)                                         # beats 20-34
sw.swing(G, b(35), "horiz", "hit", power=1.2, lead=5, wind=8)     # Kindred gets through

# ---- 3. Kindred presses: launch, air slash, you hit the canvas... and spring straight back up
apex = sw.launch(G, b(37), power=1.6)
land = sw.air_slash(G, apex + 4)
ready = sw.kipup(P, land + 1, lie=int(BEAT))

# ---- 4. your comeback: a lunge out of the get-up, rally 2 ending in a half-beat flurry, and a cut that lands
k = next_beat(ready)
sw.swing(P, k, "thrust", "dodge", dodge="side", lead=5, wind=6)
k0 = pr.binv(k) + 2
R2 = [("G", "down", "parry"), ("P", "diag", "parry"), ("G", "horiz", "parry"), ("P", "rising", "parry"),
      ("G", "diag", "parry"), ("P", "down", "parry")]
t = sw.rally(b(k0), BEAT, R2)
FL = [("G", "horiz", "parry"), ("P", "diag", "parry"), ("G", "rising", "parry"), ("P", "horiz", "parry"),
      ("G", "down", "parry"), ("P", "thrust", "parry"), ("G", "diag", "parry"), ("P", "rising", "parry")]
t = sw.rally(t, BEAT / 2, FL)                                     # the flurry: twice as fast
k1 = pr.binv(t)
sw.swing(P, b(k1 + 1), "diag", "hit", power=1.4, lead=5, wind=8)

# ---- 5. Kindred spins her blade into a shield; you hammer it and break through
k2 = pr.binv(b(k1 + 1)) + 2
sw.spin_guard(G, b(k2), b(k2 + 4))
for i, kind in enumerate(("horiz", "diag", "down")):
    sw.swing(P, b(k2 + 1 + i), kind, "spin", lead=5, wind=6, recover=4)
sw.swing(P, b(k2 + 5), "down", "parry", power=2.0, hs=8, lead=6, wind=10)

# ---- 6. both swing at once: crossed blades, grind, thrown apart
k3 = k2 + 8
sw.clash(b(k3), kinds=("down", "rising"), power=2.0, hs=10, grind=20)

# ---- 7. Kindred's flash-cut: dashes straight through you, you react a beat late
k4 = pr.binv(max(G.lock, P.lock)) + 3
sw.circle(max(G.lock, P.lock) + 2, b(k4 - 1), sep=4.4, rot=-12, kind="mid", every=30)
sw.dash(G, b(k4), power=1.5, past=3.4)

# ---- 8. the finish: you turn, trade three quick blows, then leap into the last cut
k5 = pr.binv(max(G.lock, P.lock)) + 2
sw.circle(max(G.lock, P.lock) + 2, b(k5), sep=3.8, rot=20, kind="mid", every=30)
t = sw.rally(b(k5 + 1), BEAT / 2, [("G", "diag", "parry"), ("P", "horiz", "parry"), ("G", "down", "parry")])
k6 = math.ceil(pr.binv(t) / 4) * 4 + 4                            # on a downbeat
t_fin = b(k6)
land_ko = sw.finisher(P, t_fin, power=2.6, hs=30)
pr.silhouettes.append((t_fin, t_fin + 30, (0.92, 0.06, 0.05), (1.0, 1.0, 1.0)))

# ---- 9. you stand over her and raise your sword
pv = P.pose_at(land_ko + 20)
P.K(land_ko + 40, "out", h=1.0, lean=-6, clean=-10, hpitch=-12, free=0.0, air=0.0, twoh=0.0,
    Rh=V((-0.1, 0.25, 0.95)), Rg=V((0.0, 0.15, 1.0)), Lh=V((-0.45, 0.05, -0.35)), Re=V((0.9, -0.2, 0.2)))
P.K(land_ko + 80, "io")
END = land_ko + 150

pr.marks = {"hud": {"ko": land_ko}}

# ---- cameras: low side-on medium shots cutting about every bar, face close-ups on the story beats
SIDE = dict(dist=7.8, z=1.9, lookz=0.0, lens=26, follow=0.14)
cuts = [(1, dict(az=(-14, 6), dist=(13.0, 11.0), z=1.6, lookz=0.6, lens=24, follow=0.05)),
        (b(6), dict(anchor="G", look="Ghead", az=40, dist=(6.4, 5.8), z=4.3, lens=48, fstop=2.8)),
        (b(10), dict(anchor="P", look="Phead", az=-40, dist=(6.4, 5.8), z=4.3, lens=48, fstop=2.8)),
        (b(14), dict(az=(8, -4), dist=(10.0, 8.2), z=1.4, lookz=0.3, lens=24, follow=0.08))]
sgn = 1
for kb in range(20, int(pr.binv(t_fin)) - 2, 4):                # one cut per bar through the fight
    cuts.append((b(kb), dict(SIDE, az=(sgn * 8, sgn * 2), dist=(SIDE["dist"], SIDE["dist"] - 0.6))))
    sgn = -sgn
cuts += [(apex - 14, dict(az=(20, 35), dist=(9.0, 8.0), z=0.6, lookz=1.4, lens=22, follow=0.2)),
         (land - 2, dict(az=(-10, -4), dist=(8.4, 7.8), z=1.2, lookz=-0.4, lens=26, follow=0.1)),
         (ready - 10, dict(anchor="P", look="Phead", az=-35, dist=(5.6, 5.2), z=3.6, lens=45, fstop=2.8)),
         (b(k4) - 16, dict(az=(70, 85), dist=(9.0, 9.5), z=1.4, lookz=0.2, lens=22, follow=0.04)),
         (b(k4) + 26, dict(anchor="P", look="Phead", az=-30, dist=(5.4, 5.0), z=4.0, lens=48, fstop=2.8)),
         (t_fin - 30, dict(az=(-6, 6), dist=(9.5, 8.4), z=1.0, lookz=0.8, lens=24, follow=0.1)),
         (land_ko + 24, dict(anchor="P", look="Phead", az=(-25, -10), dist=(6.0, 6.6), z=(2.6, 3.4), lens=36,
                             fstop=2.8, follow=0.05))]
pr.cuts = sorted(cuts, key=lambda c: c[0])
pr.finish(END)
