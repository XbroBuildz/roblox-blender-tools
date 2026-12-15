"""Reusable poses (dicts of pose channels). Any move or choreography can key these directly:
    F.K(frame, "io", **RELAX)"""
from .core import GUARD, V

RELAX = dict(h=0.99, lean=0, roll=0, ptw=-8, clean=2, croll=0, ctw=0, hpitch=0, hyaw=0, hroll=0, look=1,
             Lh=V((0.06, 0.10, -0.86)), Rh=V((-0.06, 0.08, -0.86)), Le=V((-0.3, -1, -0.3)), Re=V((0.3, -1, -0.3)),
             Lf=V((-0.2, 0.06, 0)), Rf=V((0.2, -0.06, 0)), Lfy=6, Rfy=-14, Lwk=0, Rwk=0, free=0, air=0, fz=0)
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
# airborne / downed
FLOAT = dict(free=1.0, look=0.0, hpitch=-30, hyaw=0, hroll=0, clean=-18, croll=0, ctw=0, ptw=0, roll=0, fz=0,
             Lh=V((-0.35, 0.3, 0.55)), Rh=V((0.35, 0.3, 0.55)), Le=V((-1, -0.5, 0)), Re=V((1, -0.5, 0)),
             Lk=V((-0.2, 0.42, -0.82)), Rk=V((0.2, 0.2, -0.93)))
JUMP = dict(free=1.0, Lk=V((-0.22, 0.45, -0.6)), Rk=V((0.22, 0.2, -0.75)))
LYING = dict(free=1.0, look=0.0, lean=-88, clean=-2, croll=0, ctw=0, ptw=0, roll=0, hpitch=-6, hyaw=24, hroll=8,
             Lh=V((-0.72, -0.05, 0.25)), Rh=V((0.62, -0.05, -0.2)), Le=V((-1, -0.4, 0)), Re=V((1, -0.4, 0)),
             Lk=V((-0.24, 0.03, -0.97)), Rk=V((0.3, 0.12, -0.9)))
VICTORY_V = dict(free=0.0, h=1.0, lean=-8, clean=-10, roll=0, ptw=0, ctw=0, croll=0, hpitch=-14, hroll=0, hyaw=0,
                 Lh=V((-0.35, 0.1, 0.95)), Rh=V((0.35, 0.1, 0.95)), Le=V((-1, -0.2, 0.3)), Re=V((1, -0.2, 0.3)),
                 Lk=GUARD["Lk"], Rk=GUARD["Rk"])


def lying(f, **ch):
    """Flat on the back on the canvas (hip height fitted to this character)."""
    d = dict(free=1.0, look=0.0, lean=-88, clean=-2, croll=0, ctw=0, ptw=0, roll=0, hpitch=-6, hyaw=0, hroll=0,
             h=0.52 / f.pelH, air=0.0, fz=0.0, Lwk=0.0, Rwk=0.0,
             Lh=V((-0.72, -0.05, 0.25)), Rh=V((0.62, -0.05, -0.2)), Le=V((-1, -0.4, 0)), Re=V((1, -0.4, 0)),
             Lk=V((-0.24, 0.03, -0.97)), Rk=V((0.3, 0.12, -0.9)))
    d.update(ch)
    return d


# push poses further from the neutral guard: bigger twists, leans and dips (the "anime" exaggeration)
ANGLES = ("ptw", "ctw", "lean", "clean", "croll", "roll", "hpitch", "hyaw", "hroll", "h")


def exaggerate(d, k):
    for a in ANGLES:
        if a in d:
            d[a] = GUARD[a] + (d[a] - GUARD[a]) * k
