"""
Sword test (not a real video): Kindred (katana, right-handed) vs fighter_c (greatsword, left-handed),
written with the sword move library. Every move type once: parry, hit, dodge, mutual clash, dash-through, disarm.

    py make.py build sword_test
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from animkit.moves.swords import Swords  # noqa: E402
from animkit.production import Production  # noqa: E402

pr = Production(*sys.argv[sys.argv.index("--") + 1:][:3])
G, P = pr["G"], pr["P"]
sw = Swords(pr)
sw.arm(G, pr.prop("Katana", "katana", glow=pr.tint["G"]), "R")
sw.arm(P, pr.prop("Greatsword", "greatsword", glow=pr.tint["P"]), "L")

sw.stance(G, 1, x=-4.2, y=0.0)
sw.stance(P, 1, x=4.2, y=0.0)
sw.circle(10, 60, sep=7.0, rot=20)

sw.swing(P, 90, "down", "parry")                  # your overhead cut, Kindred parries high
sw.swing(G, 128, "horiz", "hit")                  # her answer lands across your chest
sw.swing(P, 180, "thrust", "dodge", dodge="hop")  # your thrust; she hops back out of range
sw.swing(G, 226, "diag", "parry")                 # her diagonal; you parry it on your side
sw.swing(P, 268, "rising", "hit", power=1.3)      # your rising cut catches her
sw.circle(300, 320, sep=6.4, rot=-10)
sw.clash(352)                                     # both swing at once: blades meet, grind, both thrown back
sw.circle(400, 420, sep=7.0, rot=15)
sw.dash(G, 452)                                   # she dashes straight past you, cutting; you react late
sw.disarm(G, 560)                                 # turns, and knocks the greatsword out of your hands
END = 640

pr.cuts = [(1, dict(az=0, dist=14.0, z=2.2, lookz=0.5, lens=24, follow=0.1)),
           (200, dict(az=(15, 25), dist=13.0, z=2.6, lookz=0.4, lens=24, follow=0.1)),
           (430, dict(az=(-10, 10), dist=14.0, z=3.0, lookz=0.3, lens=22, follow=0.12))]
pr.finish(END)
