"""
Sword moves, built on the props system. Every move keys BOTH fighters and logs a story event, like the boxing
moves, so effects, camera shake, impact frames, sound and the HUD all follow automatically.

    sw = Swords(pr)
    sw.arm(G, katana, "R")                 # Kindred holds the katana in her right hand (two-handed)
    sw.arm(P, greatsword, "L")             # you hold the greatsword left-handed: every move mirrors itself
    sw.stance(G, 1, x=-4, y=0)
    sw.swing(P, b(6), "down", "parry")     # overhead cut, Kindred parries it high: blade clash
    sw.swing(G, b(7), "horiz", "hit")      # her answer lands across your chest
    sw.swing(P, b(8), "thrust", "dodge", dodge="hop")
    sw.clash(b(9.5))                       # both swing at once, blades meet in the middle and grind
    sw.dash(G, b(11))                      # dashes straight past you, cutting as she passes; you react late
    sw.disarm(G, b(13))                    # knocks your sword out of your hands

Swings: down (overhead), diag (shoulder to hip), rising (low to high), horiz (side cut), thrust.
Results: "hit", "parry" (the defender's blade meets it), "dodge" (duck / slipL / slipR / sway / hop / side).
Templates are written for a right-handed fighter; left-handed fighters get mirror images.
"""
import math
import random

from mathutils import Vector

from ..core import GUARD, V, clamp
from ..poses import STAGGER, lying
from ..production import aim_dir, xy
from .boxing import DODGE, RECOIL

# ================================================================ mirroring (templates are right-handed)
_SIDED = ("h", "e", "w", "wk", "f", "fy", "k", "g", "gk", "gr")
_NEG = ("ptw", "ctw", "roll", "croll", "hyaw", "hroll", "twoh")


def mirror(ch):
    out = {}
    for k, v in ch.items():
        if len(k) >= 2 and k[0] in "LR" and k[1:] in _SIDED:
            k2 = ("R" if k[0] == "L" else "L") + k[1:]
            if isinstance(v, Vector):
                v = Vector((-v.x, v.y, v.z))
            elif k[1:] in ("fy", "gr"):
                v = -v
            out[k2] = v
        elif k in _NEG:
            out[k] = -v
        else:
            out[k] = v.copy() if isinstance(v, Vector) else v
    return out


def _side_name(name, main):
    """Target names on the body (shL, cheekR...) swap sides for a left-handed attacker."""
    if main == "L" and name[-1:] in ("L", "R") and name[:-1] in ("sh", "cheek", "fist", "elbow", "foot"):
        return name[:-1] + ("R" if name[-1] == "L" else "L")
    return name


def _for(main, ch):
    """A right-handed template, as the fighter holding with `main` ("R" / "L") does it."""
    return dict(ch) if main == "R" else mirror(ch)


# ================================================================ templates (right hand leads, left hand joins)
FEET = dict(Rf=V((0.24, 0.34, 0)), Lf=V((-0.22, -0.34, 0)), Rfy=-8.0, Lfy=-30.0)
STANCE = {
    "mid": dict(Rh=V((-0.42, 0.62, -0.3)), Rg=V((0.12, 0.45, 0.88)), Rgk=1.0, Rgr=0.0, twoh=1.0,
                Re=V((0.7, -0.3, -1)), Le=V((-0.7, -0.3, -1)), h=0.86, lean=8, clean=4, ptw=-12, ctw=0, roll=0, croll=0,
                hpitch=4, hyaw=0, hroll=0, air=0.0, fz=0.0, free=0.0, **FEET),
    "high": dict(Rh=V((-0.32, 0.3, 0.72)), Rg=V((0.0, -0.3, 0.95)), Rgk=1.0, Rgr=0.0, twoh=1.0,
                 Re=V((0.8, -0.2, -0.4)), Le=V((-0.8, -0.2, -0.4)), h=0.88, lean=2, clean=-2, ptw=-10, ctw=0, roll=0,
                 croll=0, hpitch=2, hyaw=0, hroll=0, air=0.0, fz=0.0, free=0.0, **FEET),
    "low": dict(Rh=V((-0.36, 0.55, -0.4)), Rg=V((0.62, 0.72, -0.3)), Rgk=1.0, Rgr=0.0, twoh=1.0,
                Re=V((0.7, -0.3, -1)), Le=V((-0.7, -0.3, -1)), h=0.82, lean=12, clean=6, ptw=-14, ctw=0, roll=0,
                croll=0, hpitch=8, hyaw=0, hroll=0, air=0.0, fz=0.0, free=0.0, **FEET),
    "side": dict(Rh=V((0.05, 0.2, -0.5)), Rg=V((0.5, -0.8, -0.3)), Rgk=1.0, Rgr=0.0, twoh=1.0,
                 Re=V((0.6, -0.5, -0.8)), Le=V((-0.6, -0.3, -1)), h=0.8, lean=14, clean=6, ptw=-35, ctw=-10, roll=0,
                 croll=0, hpitch=6, hyaw=0, hroll=0, air=0.0, fz=0.0, free=0.0, **FEET),
}
# ---- real guards (long-sword / dual-wield stances), whole body including the off hand ("_own"): wide, deep, side-on
WIDE = dict(Rf=V((0.3, 0.5, 0)), Lf=V((-0.3, -0.5, 0)), Rfy=-12.0, Lfy=-48.0)
_B = dict(Rgk=1.0, Rgr=0.0, twoh=0.0, roll=0, croll=0, hyaw=0, hroll=0, air=0.0, fz=0.0, free=0.0, _own=True, **WIDE)
_ONE = dict(Lh=V((-0.42, 0.05, -0.5)), Le=V((-1, 0.1, -0.5)), Lgk=0.0)          # free hand low and back, for balance
_TWO = dict(Lgk=1.0, Lgr=0.0)
STANCE.update({
    # one sword
    "ox": dict(_B, **_ONE, Rh=V((0.0, 0.32, 0.55)), Rg=V((-0.2, 0.85, -0.48)), Re=V((0.9, -0.2, 0.1)),
               h=0.8, lean=8, clean=2, ptw=-28, ctw=-6, hpitch=4),
    "plow": dict(_B, **_ONE, Rh=V((-0.02, 0.48, -0.42)), Rg=V((-0.12, 0.78, 0.62)), Re=V((0.8, -0.3, -0.8)),
                 h=0.78, lean=12, clean=4, ptw=-30, ctw=-6, hpitch=6),
    "long": dict(_B, **_ONE, Rh=V((-0.12, 0.95, -0.08)), Rg=V((-0.05, 0.98, 0.15)), Re=V((0.9, -0.1, -0.4)),
                 h=0.8, lean=14, clean=6, ptw=-24, ctw=-4, hpitch=4),
    "tail": dict(_B, **_ONE, Rh=V((0.38, -0.22, -0.55)), Rg=V((0.3, -0.85, -0.42)), Re=V((0.7, 0.4, -0.6)),
                 h=0.76, lean=16, clean=8, ptw=-42, ctw=-14, hpitch=8),
    "roof": dict(_B, **_ONE, Rh=V((0.08, 0.12, 0.85)), Rg=V((0.12, -0.5, 0.86)), Re=V((0.9, -0.2, 0.2)),
                 h=0.82, lean=4, clean=-4, ptw=-26, ctw=-6, hpitch=2),
    # two swords (right hand leads)
    "jedi": dict(_B, **_TWO, Rh=V((-0.08, 0.62, 0.12)), Rg=V((-0.42, 0.52, 0.74)), Re=V((0.9, -0.3, -0.4)),
                 Lh=V((0.05, 0.32, -0.42)), Lg=V((-0.32, 0.9, -0.22)), Le=V((-0.9, -0.2, -0.6)),
                 h=0.76, lean=12, clean=6, ptw=-30, ctw=-8, hpitch=6),
    "dual_x": dict(_B, **_TWO, Rh=V((-0.25, 0.58, 0.05)), Rg=V((-0.62, 0.42, 0.66)), Re=V((0.9, -0.3, -0.5)),
                   Lh=V((0.25, 0.58, 0.05)), Lg=V((0.62, 0.42, 0.66)), Le=V((-0.9, -0.3, -0.5)),
                   h=0.78, lean=10, clean=6, ptw=-14, ctw=-2, hpitch=6),
    "dual_low": dict(_B, **_TWO, Rh=V((0.3, 0.02, -0.42)), Rg=V((0.45, -0.84, -0.12)), Re=V((0.8, 0.3, -0.5)),
                     Lh=V((-0.3, 0.02, -0.42)), Lg=V((-0.45, -0.84, -0.12)), Le=V((-0.8, 0.3, -0.5)),
                     h=0.72, lean=18, clean=10, ptw=-16, ctw=-4, hpitch=12),
    # relaxed dual-wield: shoulders down, elbows tucked, hands just ahead of the hips, both blades angled forward
    # and down a little outward (a calm, natural way to walk with two swords)
    "dual_ready": dict(_B, **_TWO, Rh=V((0.2, 0.34, -0.74)), Rg=V((0.32, 0.82, -0.47)), Re=V((0.35, -0.45, -1.0)),
                       Lh=V((-0.2, 0.34, -0.74)), Lg=V((-0.32, 0.82, -0.47)), Le=V((-0.35, -0.45, -1.0)),
                       h=0.86, lean=7, clean=3, ptw=-10, ctw=-2, hpitch=8),
    # both blades held out and down at the sides, chest up, elbows wide: an open "wings" silhouette
    "dual_wing": dict(_B, **_TWO, Rh=V((0.55, 0.32, -0.18)), Rg=V((0.62, 0.58, -0.52)), Re=V((1.0, -0.2, -0.2)),
                      Lh=V((-0.55, 0.32, -0.18)), Lg=V((-0.62, 0.58, -0.52)), Le=V((-1.0, -0.2, -0.2)),
                      h=0.8, lean=6, clean=0, ptw=-12, ctw=-2, hpitch=0),
})
LUNGE = dict(Rf=V((0.24, 0.62, 0)), Lf=V((-0.22, -0.52, 0)))


def STANCE_OF(sw, f):
    """The stance template this fighter returns to (its home guard)."""
    return STANCE[getattr(sw, "home", {}).get(f.tag, "mid")]
SWINGS = {
    "down": dict(antic=dict(Rh=V((-0.32, 0.22, 0.8)), Rg=V((0.0, -0.45, 0.9)), h=0.9, lean=-6, clean=-8, ptw=-10),
                 g=V((0.0, 0.92, -0.38)), hit=dict(h=0.8, lean=22, clean=14, ptw=-4, ctw=0, **LUNGE),
                 follow=dict(Rh=V((-0.4, 0.75, -0.3)), Rg=V((0.0, 0.82, -0.5)), lean=22),
                 target="head", lift=0.35, recoil="face", side="center", parry="high", dodge="side"),
    "diag": dict(antic=dict(Rh=V((0.1, 0.25, 0.65)), Rg=V((0.55, -0.45, 0.7)), ptw=-45, ctw=-20, lean=-4, h=0.88),
                 g=V((-0.6, 0.72, -0.35)), hit=dict(ptw=15, ctw=25, lean=16, h=0.82, **LUNGE),
                 follow=dict(Rh=V((-0.95, 0.45, -0.35)), Rg=V((-0.85, 0.3, -0.38)), ptw=30, ctw=30),
                 target="shL", lift=0.0, recoil="hookR", side="left", parry="left", dodge="sway"),
    "rising": dict(antic=dict(Rh=V((-0.15, 0.35, -0.45)), Rg=V((0.6, -0.55, -0.35)), ptw=-40, ctw=-20, h=0.8),
                   g=V((-0.45, 0.65, 0.62)), hit=dict(ptw=20, ctw=20, h=0.95, lean=6, **LUNGE),
                   follow=dict(Rh=V((-0.3, 0.5, 0.85)), Rg=V((-0.2, 0.0, 1.0)), lean=-4),
                   target="chest", lift=0.0, recoil="upper", side="center", parry="low", dodge="sway"),
    "horiz": dict(antic=dict(Rh=V((0.3, 0.15, 0.1)), Rg=V((0.75, -0.65, 0.1)), ptw=-55, ctw=-25, h=0.84),
                  g=V((-0.62, 0.78, 0.02)), hit=dict(ptw=15, ctw=30, lean=14, h=0.82, **LUNGE),
                  follow=dict(Rh=V((-1.0, 0.4, -0.05)), Rg=V((-0.85, -0.45, 0.0)), ptw=35, ctw=35),
                  target="chest", lift=0.0, recoil="body", side="left", parry="left", dodge="duck"),
    "thrust": dict(antic=dict(Rh=V((-0.25, 0.2, -0.1)), Rg=V((0.0, 1.0, 0.05)), h=0.84, lean=4, ptw=-20),
                   g=V((0.0, 1.0, 0.0)), hit=dict(lean=24, h=0.78, ptw=-6, **LUNGE),
                   follow=dict(), target="belly", lift=0.0, recoil="body", side="center", parry="deflect",
                   dodge="slipL"),
}
PARRY = {          # the defender's blade, for an attack coming from its left / right / overhead / low / straight
    "high": dict(Rh=V((-0.3, 0.45, 0.62)), Rg=V((-1.0, 0.12, 0.12)), h=0.82, lean=4, clean=-6, ptw=-8),
    "left": dict(Rh=V((-0.85, 0.55, 0.0)), Rg=V((-0.12, 0.3, 0.95)), h=0.85, ptw=10, ctw=15),
    "right": dict(Rh=V((0.1, 0.55, 0.0)), Rg=V((0.12, 0.3, 0.95)), h=0.85, ptw=-25, ctw=-15),
    "low": dict(Rh=V((-0.45, 0.62, -0.12)), Rg=V((-0.82, 0.45, -0.34)), h=0.8, lean=10),
    "deflect": dict(Rh=V((-0.35, 0.7, -0.1)), Rg=V((-0.75, 0.6, 0.3)), h=0.84, ptw=5),
}
_FLIP = {"left": "right", "right": "left"}
# one-handed: the free hand stays out for balance on guard and flings back on a swing (right-handed, free hand = L)
OFF_GUARD = dict(Lh=V((-0.3, 0.32, -0.42)), Le=V((-1, -0.3, -0.6)), Lgk=0.0)
OFF_SWING = dict(Lh=V((-0.5, -0.28, -0.22)), Le=V((-1, 0.3, -0.2)), Lgk=0.0)
# dual-wield: the other hand holds a second blade - low and out on guard, trailing back on a swing
DUAL_GUARD = dict(Lh=V((-0.25, 0.32, -0.45)), Lg=V((-0.45, 0.18, 0.87)), Le=V((-1, -0.3, -0.6)), Lgk=1.0, Lgr=0.0)
DUAL_SWING = dict(Lh=V((-0.48, -0.1, -0.22)), Lg=V((-0.35, -0.93, 0.06)), Le=V((-1, 0.2, -0.3)), Lgk=1.0, Lgr=0.0)
_FEET_KEYS = ("Lf", "Rf", "Lfy", "Rfy")


class Swords:
    def __init__(self, pr, gap=2.7):
        """gap: how close a lunge may bring two bodies (studs). Around 2.4 is close-range, blades nearly touching."""
        self.pr = pr
        self.gap = gap
        self.grip = {}             # tag -> "two" / "one"
        self.last = {}             # details of the last swing (contact point, hit-stop, direction)
        if not hasattr(pr, "spin_discs"):
            pr.spin_discs = []     # (tag, f0, f1): spinning-blade guard discs, drawn by sword_fx
        self.armed = {}            # tag -> (prop, main hand)
        self.hands = {}            # tag -> main hand, kept after a disarm
        self.plan = []             # (frame, tag, point the blade was keyed to pass through)

    # ------------------------------------------------------------ setup / stances
    def arm(self, f, prop, hand="R", frame=1, grip="two", off=None):
        """grip: "two" (both hands on the hilt), "one" (the free hand out for balance) or "dual" (`off` is a second
        blade in the other hand; pass hand="L"/"R" to swing() to strike with either)."""
        self.grip[f.tag] = grip
        prop.hold(frame, f, hand)
        self.armed[f.tag] = (prop, hand)
        self.hands[f.tag] = hand
        self.props = getattr(self, "props", {})
        self.props[f.tag] = prop
        if not hasattr(self, "dual"):
            self.dual = {}
        if grip == "dual":
            assert off is not None, "dual grip needs off=<second prop>"
            other = "L" if hand == "R" else "R"
            off.hold(frame, f, other)
            self.dual[f.tag] = {hand: prop, other: off}

    def use(self, f, hand):
        """A dual-wielder leads with `hand` from now on (its blade is the one that strikes / parries)."""
        if hand is None or f.tag not in getattr(self, "dual", {}) or f.tag not in self.armed:
            return
        prop = self.dual[f.tag][hand]
        self.armed[f.tag] = (prop, hand)
        self.hands[f.tag] = hand
        self.props[f.tag] = prop

    def main(self, f):
        return self.hands[f.tag]

    def _blade(self, f):
        p = self.props[f.tag]
        return p, p.base.y, p.tip.y

    def _t(self, f, ch, phase="guard"):
        """A right-handed template as this fighter does it: mirrored for left hands, free hand out if one-handed."""
        ch = dict(ch)
        own = ch.pop("_own", False)                                   # a full-body guard: keep its own off hand
        grip = self.grip.get(f.tag)
        if own:
            if grip == "dual":
                ch["Lgk"] = 1.0
            pass
        elif grip in ("one", "dual"):
            ch["twoh"] = 0.0
            if grip == "one":
                ch.update(OFF_GUARD if phase == "guard" else OFF_SWING)
            else:
                ch.update(DUAL_GUARD if phase == "guard" else DUAL_SWING)
            if phase == "guard" and "Rh" in ch:
                ch["Rh"] = ch["Rh"] + V((0.2, 0.0, 0.0))          # sword hand held more to its own side
        if own and grip != "dual":
            for k in ("Lg", "Lgr"):
                ch.pop(k, None)
        out = _for(self.main(f), ch)
        if grip == "dual" and self.main(f) == "L":                   # switching hands doesn't switch the stance
            for k in _FEET_KEYS:
                if k in ch:
                    out[k] = ch[k]
        return out

    def stance(self, f, frame, ease="io", kind=None, meta=None, **ch):
        """kind None = this fighter's home guard (sw.home = {"G": "jedi", "P": "ox"}), else a STANCE name."""
        if isinstance(kind, dict):
            kind = kind.get(f.tag)
        if kind is None:
            kind = getattr(self, "home", {}).get(f.tag, "mid")
        st = self._t(f, STANCE[kind], "swing" if kind == "side" else "guard")    # side: the other hand trails too
        st.update(ch)
        return f.K(frame, ease, meta, **st)

    def circle(self, t0, t1, sep=None, rot=0.0, shift=(0, 0), every=40, kind=None, center=None):
        """Both hold their stance and circle / close / open the distance (feet step on their own)."""
        A, B = self.pr.order
        t0 = max(t0, A.lock + 1, B.lock + 1)
        mid0, a0, s0 = self.pr.stage(t0)
        sep = s0 if sep is None else sep
        t1 = max(t1, t0 + 4)
        ts = list(range(t0, t1, every)) + [t1]
        rng = random.Random(t0 * 7 + 3)
        for i in range(1, len(ts) - 1):                              # uneven timing: nobody steps like a metronome
            ts[i] += rng.randint(-every // 5, every // 5)
        prev_pos = {}
        for i, t in enumerate(ts):
            u = (t - t0) / max(1, t1 - t0)
            u = u * u * (3 - 2 * u)
            ang = a0 + math.radians(rot) * u
            goal = mid0 * 0.35 + Vector((shift[0], shift[1], 0)) if center is None else \
                Vector((math.cos(a0 + math.radians(rot)), math.sin(a0 + math.radians(rot)), 0)) * center
            mid = mid0.lerp(goal, u)
            s = s0 + (sep - s0) * u
            ax = Vector((math.cos(ang), math.sin(ang), 0))
            for f, sg in ((A, -1), (B, 1)):
                pos = mid + ax * (sg * s / 2)
                bob = 0.012 if (i + (f is B)) % 2 else -0.01
                k_ = kind.get(f.tag) if isinstance(kind, dict) else kind
                k_ = k_ or getattr(self, "home", {}).get(f.tag, "mid")
                extra, meta = {}, None
                last = i == len(ts) - 1
                mode = (i + (f is B)) % 3 if 0 < i and not last else 0
                if mode and f.tag in prev_pos:
                    yaw = math.atan2(-sg * ax.y, -sg * ax.x)                 # facing the other one
                    right = Vector((math.sin(yaw), -math.cos(yaw), 0))
                    lat = (pos - prev_pos[f.tag]).dot(right)
                    if mode == 1 and abs(lat) > 0.25:                        # a crossover step the way it moves
                        extra = dict(Lf=V((0.14, -0.22, 0))) if lat > 0 else dict(Rf=V((-0.1, 0.28, 0)))
                        meta = {"replant": True}
                    elif mode == 1:                                          # a quick shuffle: two short slides
                        tp = t - min(10, every // 3)
                        if tp > max(t0, ts[i - 1] + 4):
                            q = prev_pos[f.tag].lerp(pos, 0.55)
                            self.stance(f, tp, "out", k_, meta={"slide": True}, x=q.x, y=q.y,
                                        h=STANCE[k_]["h"] - 0.03)
                        meta = {"slide": True}
                    else:                                                    # the hips pivot on planted feet
                        extra = dict(ptw=STANCE[k_].get("ptw", 0.0) + (11.0 if (i // 3) % 2 else -9.0))
                self.stance(f, t, "io", k_, meta=meta, x=pos.x, y=pos.y, h=STANCE[k_]["h"] + bob, **extra)
                prev_pos[f.tag] = pos.copy()

    # ------------------------------------------------------------ geometry
    def _blade_at(self, f, pose, C, g_chest, frac, along=None, frame=None, max_shift=2.6, at=None, gap=2.7):
        """Edit `pose` so f's blade passes through world point C, pointing along g_chest (chest frame), with C at
        `frac` of the blade. The fist is placed to make it so; if it can't reach, the hips lunge along `along`."""
        s = self.main(f)
        _, b0, b1 = self._blade(f)
        g = g_chest.normalized()
        if frac is None:                 # the defender: meet C wherever along the blade keeps the hand comfortable
            t_ = f.torso(pose)
            F0 = t_["ut"] + t_["Qc"] @ f.o_sh[s] + t_["Qc"] @ (pose[s + "h"] * f.ARM)
            dist = clamp((C - F0).dot(t_["Qc"] @ g), b0 + 0.2 * (b1 - b0), b0 + 0.8 * (b1 - b0))
        else:
            dist = b0 + frac * (b1 - b0)
        moved = 0.0
        for _ in range(8):
            if frame is not None:                                    # keep facing the opponent while lunging
                y = f.bearing(frame, pose)
                while y - pose["yaw"] > 180:
                    y -= 360
                while y - pose["yaw"] < -180:
                    y += 360
                pose["yaw"] = y
            t_ = f.torso(pose)
            Qc = t_["Qc"]
            sh = t_["ut"] + Qc @ f.o_sh[s]
            fist = C - (Qc @ g) * dist
            v = fist - sh
            over = v.length / f.ARM - 0.95
            if over <= 0 or along is None or moved >= max_shift:
                break
            step = min(over * f.ARM, max_shift - moved)
            if at is not None:                   # never lunge into the opponent's body (the blade has the reach)
                o = f.opp.pose_at(at)
                rel = Vector((o["x"] - pose["x"], o["y"] - pose["y"], 0))
                ahead = rel.dot(along)
                side2 = max(0.0, rel.length ** 2 - ahead ** 2)
                room = ahead - math.sqrt(max(0.0, gap ** 2 - side2)) if gap ** 2 > side2 else 99.0
                step = min(step, max(0.0, room))
                if step <= 1e-3:
                    break
            pose["x"] += along.x * step
            pose["y"] += along.y * step
            moved += step
        Qi = Qc.inverted()
        h = Qi @ v / f.ARM
        if h.length > 0.95:                      # out of reach: take the nearest reachable fist...
            h = h.normalized() * 0.95
        F = sh + Qc @ (h * f.ARM)
        to_c = C - F
        lo, hi = b0 + 0.12 * (b1 - b0), b0 + 0.92 * (b1 - b0)
        if to_c.length < lo:                     # ...C would sit on the hilt: pull the fist back along the blade
            F = C - (Qc @ g) * lo
            v = F - sh
            h = Qi @ v / f.ARM
            if h.length > 0.95:
                h = h.normalized() * 0.95
            F = sh + Qc @ (h * f.ARM)
            to_c = C - F
        if to_c.length > 1e-4 and frac is not None:   # ...and swing the blade so it still passes through C
            g = Qi @ to_c.normalized()                   # (a blocking blade keeps its angle instead)
        pose[s + "h"] = h
        pose[s + "g"] = g
        return pose

    def _blade_line(self, f, t):
        """Where f's blade will be at frame t (from its keys, before baking): fist, direction, base, tip distances."""
        p = f.pose_at(t)
        s = self.main(f)
        pts = f.points(p)
        d = (f.torso(p)["Qc"] @ p[s + "g"]).normalized()
        _, b0, b1 = self._blade(f)
        return pts["fist" + s], d, b0, b1

    def _key_blade(self, f, t, ease, C, tmpl_g, frac, along=None, meta=None, gap=None, **ch):
        p = f.K(t, ease, meta, **ch)
        auto = f.keys[-1][3].get("auto")
        self._blade_at(f, p, C, tmpl_g, frac, along, frame=t if auto else None, at=t,
                       gap=self.gap if gap is None else gap)
        self.plan.append((t, f.tag, C.copy()))
        return p

    # ------------------------------------------------------------ the swing
    def swing(self, a, t, kind="down", result="hit", dodge=None, power=1.0, hs=None, lead=7, wind=12, kb=None,
              recover=18, frac=None, target=None, jump=False, ev_kind=None, tags=(), hand=None):
        """a swings `kind`, the blade arriving at frame t. The opponent is hit, parries, dodges, or (result "spin")
        is spinning his blade as a shield. jump: leap into an overhead cut. ev_kind overrides the event kind.
        hand: for a dual-wielder, which blade strikes ("L" / "R"; default: the one it led with last)."""
        pr, d = self.pr, a.opp
        self.use(a, hand)
        S = SWINGS[kind]
        am = self.main(a)
        prop = self.armed[a.tag][0]
        if hs is None:
            hs = {"hit": int(round(3 + 3 * power)), "parry": 6, "dodge": 0, "spin": 3}[result]
        t0 = max(a.lock + 1, t - lead - wind)
        ta = max(t0 + 1, t - lead)
        along = aim_dir(a, t0)
        side = Vector((along.y, -along.x, 0))                       # the attacker's right
        dp0 = d.pose_at(t)
        tgt = d.points(dp0)[_side_name(target or S["target"], am)] + Vector((0, 0, S["lift"]))
        incoming = S["side"] if am == "R" else _FLIP.get(S["side"], S["side"])

        # ---- the defender
        if result == "parry":
            if d.tag in getattr(self, "dual", {}) and incoming in ("left", "right"):
                self.use(d, "L" if incoming == "left" else "R")      # block on that side with that side's blade
            dm = self.main(d)
            ptype = S["parry"] if S["parry"] not in ("left",) else incoming
            tmpl = self._t(d, PARRY[_FLIP[ptype] if (ptype in _FLIP and dm == "L") else ptype])
            C = tgt - along * 1.9 + (Vector((0, 0, 0.45)) if ptype == "high" else Vector())   # well clear of him
            ds = max(d.lock + 1, t - 10)
            d.K(ds, "io")
            g_ = tmpl.pop(dm + "g")
            self._key_blade(d, t - 1, "out", C, g_, None, **tmpl)
            fist, dv, b0, b1 = self._blade_line(d, t - 1)              # meet the block where it really is
            u = clamp((C - fist).dot(dv), b0 + 0.3 * (b1 - b0), b0 + 0.85 * (b1 - b0))
            C = fist + dv * u
            d.K(t + hs, "lin")
            back = (kb if kb is not None else 0.45) * power
            dp = d.pose_at(t + hs)
            heavy = {}
            if power >= 1.4:                                         # a heavy block: it shoves him back
                back *= 1.5
                heavy = dict(lean=dp["lean"] - 7, clean=dp["clean"] - 5, h=dp["h"] - 0.07)
                if self.grip.get(d.tag) == "one":                    # the free arm flings out for balance
                    off = "L" if dm == "R" else "R"
                    heavy[off + "h"] = V((-0.92 if off == "L" else 0.92, -0.22, -0.02))
            d.K(t + hs + 5, "out", meta={"slide": True}, x=dp["x"] + along.x * back, y=dp["y"] + along.y * back,
                **heavy)
            self.stance(d, t + hs + (26 if heavy else 20))
            d.lock = t + hs
            d.jitter.append((t, t + hs, 0.025 * power))
        elif result == "dodge":
            dodge = dodge or S["dodge"]
            ds = max(d.lock + 1, t - 10)
            d.K(ds, "io")
            dp = d.pose_at(ds)
            dside = Vector((-along.y, along.x, 0))                   # the defender's right
            if dodge == "hop":
                mv, body = along * 1.7, dict(lean=-14, clean=-12, h=0.92)
            elif dodge == "side":
                mv, body = dside * 1.4, dict(roll=10, croll=14, h=0.84, lean=6)
            else:
                mv = dside * {"slipL": -0.3, "slipR": 0.3}.get(dodge, 0.0) + (along * 0.6 if dodge == "sway" else
                                                                             Vector())
                body = dict(DODGE[dodge])
            d.K(max(ds + 1, t - 2), "out", meta={"slide": dodge in ("hop", "side")}, x=dp["x"] + mv.x,
                y=dp["y"] + mv.y, **body)
            d.K(t + 6, "lin")
            self.stance(d, t + 20)
            C = tgt + along * 0.4
        elif result == "spin":                                       # strikes the spinning disc in front of him
            dpp = d.pose_at(t)
            C = d.points(dpp)["fist" + self.main(d)] - along * 0.5 + Vector((0, 0, 0.5))
        else:
            C = tgt

        # ---- the attacker: wind-up -> swing -> impact -> follow-through -> recover
        a.K(t0, "io")
        antic = self._t(a, S["antic"], "swing")
        if jump:
            antic.update(air=1.5, h=0.95, free=1.0)
        pa = a.pose_at(t0)
        if not jump and ta - t0 >= 4:                                # load the legs before it goes
            antic["h"] = min(antic.get("h", pa["h"]), pa["h"]) - 0.025 - 0.02 * min(2.0, power)
        a.K(ta, "out", x=pa["x"] - along.x * 0.15, y=pa["y"] - along.y * 0.15, **antic)
        frac = frac if frac is not None else {"hit": 0.55, "parry": 0.78, "dodge": 0.55, "spin": 0.6}[result]
        hit_ch = self._t(a, S["hit"], "swing")
        if jump:
            hit_ch.update(air=0.25, free=0.0)
        pi = self._key_blade(a, t, "in", C, _for(am, dict(Rg=S["g"]))[am + "g"], frac, along, **hit_ch)
        mid = (ta + t) // 2                                          # a mid-swing key keeps the blade on an arc
        pm = a.pose_at(mid)
        ga = antic.get(am + "g", pm[am + "g"])
        gm = (ga.normalized() + pi[am + "g"].normalized())
        if gm.length < 0.3:
            gm = pi[am + "g"] + Vector((0, 0, 0.6))
        a.K(mid, "in2", **{am + "g": gm.normalized(), am + "h": (antic.get(am + "h", pm[am + "h"]) +
                                                                 pi[am + "h"]) * 0.5 * 1.08})
        a.K(t, "in", x=pi["x"], y=pi["y"], **{k: pi[k] for k in (am + "h", am + "g")}, **hit_ch)
        if hs:
            a.K(t + hs, "lin")
        if result == "parry":                    # the blade bounces back the way it came (never through the block)
            gb = (pi[am + "g"].normalized() * 0.35 + ga.normalized() * 0.65)
            if gb.length < 0.3:
                gb = pi[am + "g"] + Vector((0, -0.2, 0.9))
            a.K(t + hs + 5, "out", **{am + "g": gb.normalized(), "lean": pi["lean"] * 0.5, "clean": -4})
        elif S["follow"]:
            fo = self._t(a, S["follow"], "swing")
            if jump:
                fo["air"] = 0.0
            a.K(t + hs + 6, "out", **fo)
        if not hasattr(self, "_rng"):
            self._rng = random.Random(41)
        r_ = self._rng
        self.stance(a, t + hs + 6 + recover, "back", lean=STANCE_OF(self, a).get("lean", 0) + r_.uniform(-4, 4),
                    ptw=STANCE_OF(self, a).get("ptw", 0) + r_.uniform(-9, 9),
                    h=STANCE_OF(self, a).get("h", 0.8) + r_.uniform(-0.035, 0.015))
        a.lock = t + hs

        if result == "hit":
            dp = d.K(max(d.lock + 1, t), "lin")
            R = RECOIL[S["recoil"]]
            up = {}
            if d.tag in self.armed:
                dm = self.main(d)
                up = {dm + "g": (dp[dm + "g"].normalized() + Vector((0, 0, 0.9))).normalized()}
            d.K(t + hs, "lin", **{k: dp[k] + (v - dp[k]) * 0.3 for k, v in R.items() if k not in ("Lh", "Rh")})
            push = (kb if kb is not None else 1.2) * power
            d.K(t + hs + 3, "out", meta={"slide": True}, x=dp["x"] + along.x * push * 0.5,
                y=dp["y"] + along.y * push * 0.5,
                **{k: dp[k] + (v - dp[k]) * min(1.25, 0.8 + 0.3 * power) for k, v in R.items() if k not in ("Lh", "Rh")},
                **up)
            d.K(t + hs + 14, "out", x=dp["x"] + along.x * push, y=dp["y"] + along.y * push,
                **{k: v for k, v in STAGGER.items() if k not in ("Lh", "Rh")})
            if d.tag in self.armed:
                self.stance(d, t + hs + 30)
            else:
                d.guard(t + hs + 30, "io")
            d.lock = t + hs
            d.jitter.append((t, t + hs, 0.03 * power))
            low = S["target"] in ("belly", "chest")
            d.bump("UpperTorso" if low else "Head", t, True, 0.08 * power, decay=12)
        kind_ev = ev_kind or {"hit": "big" if power >= 1.25 else ("body" if S["target"] in ("belly", "chest") else "face"),
                              "parry": "bladeclash", "dodge": "miss", "spin": "bladeclash"}[result]
        thru = (a.torso(pi)["Qc"] @ pi[am + "g"]).normalized()          # the way the blade is travelling through
        self.pr.event(t, kind_ev, C.copy(), along.copy(), a.tag, power, hs, "blade:" + prop.name, thru,
                      ["blade", kind] + list(tags) + (["spin"] if result == "spin" else []))
        self.last = dict(C=C, hs=hs, along=along, t=t)
        return C

    # ------------------------------------------------------------ both at once
    def clash(self, t, kinds=("down", "rising"), power=2.0, hs=10, grind=18):
        """Both swing at the same moment (one high, one low, so the blades cross in an X); they meet in the middle,
        grind, and both are thrown back."""
        A, B = self.pr.order
        mid, ang, sep = self.pr.stage(t - 14)
        C = Vector((mid.x, mid.y, self.pr.top + 3.4))
        for f, kind in zip((A, B), kinds):
            S = SWINGS[kind]
            m = self.main(f)
            along = aim_dir(f, t - 14)
            t0 = max(f.lock + 1, t - 20)
            f.K(t0, "io")
            pa = f.pose_at(t0)
            f.K(t - 8, "out", x=pa["x"] - along.x * 0.2, y=pa["y"] - along.y * 0.2, **self._t(f, S["antic"], "swing"))
            pi = self._key_blade(f, t, "in", C, _for(m, dict(Rg=S["g"]))[m + "g"], 0.75, along, meta={"slide": True},
                                 **self._t(f, S["hit"], "swing"))
            f.K(t + hs, "lin")
            self._key_blade(f, t + hs + grind, "lin", C, _for(m, dict(Rg=S["g"]))[m + "g"], 0.75,      # leaning into
                            lean=pi["lean"] + 6, h=pi["h"] - 0.04, x=pi["x"], y=pi["y"])             # the bind
            f.jitter.append((t, t + hs + grind, 0.03))
            f.K(t + hs + grind + 8, "out", meta={"slide": True}, x=pi["x"] - along.x * 1.6, y=pi["y"] - along.y * 1.6,
                lean=-10, clean=-10, h=0.88, **{m + "g": (pi[m + "g"] + Vector((0, -0.3, 0.8))).normalized()})
            self.stance(f, t + hs + grind + 24)
            f.lock = t + hs + grind
        self.pr.grapple.append((t - 6, t + hs + grind + 4))            # blades locked: bodies are meant to be close
        prop = self.armed[A.tag][0]
        self.pr.event(t, "bladeclash", C.copy(), aim_dir(A, t), A.tag, power, hs, "blade:" + prop.name,
                      Vector((0, 0, 1)), ["blade", "clash"])
        self.pr.event(t + hs + grind, "bladeclash", C.copy(), aim_dir(A, t), A.tag, 0.8, 2, "blade:" + prop.name,
                      Vector((0, 0, 1)), ["blade", "grind"])

    # ------------------------------------------------------------ dash through
    def dash(self, a, t, power=1.5, hs=8, past=3.2, react=18):
        """a dashes straight past the opponent, cutting across his body on the way; he only reacts after."""
        d, pr = a.opp, self.pr
        m = self.main(a)
        t0 = max(a.lock + 1, t - 24)
        a.K(t0, "io")
        p0 = a.pose_at(t0)
        along = aim_dir(a, t0)
        right = Vector((along.y, -along.x, 0)) * (1 if m == "R" else -1)    # pass on the sword side
        heading = math.degrees(math.atan2(along.y, along.x))
        D = xy(d.pose_at(t))
        self.stance(a, t - 10, "out", "side", x=p0["x"] - along.x * 0.3, y=p0["y"] - along.y * 0.3, h=0.74, lean=24)
        pass_pt = D + right * 1.35
        C = d.points(d.pose_at(t))["belly"]
        g = _for(m, dict(Rg=V((-1.0, 0.15, 0.0))))[m + "g"]
        p = a.K(t, "in", meta={"slide": True, "keep_yaw": True}, yaw=heading, x=pass_pt.x, y=pass_pt.y,
                **self._t(a, dict(h=0.76, lean=26, clean=10, ptw=20, ctw=25, hyaw=-20, Lf=V((-0.22, 0.6, 0)),
                               Rf=V((0.24, -0.6, 0)))))
        self._blade_at(a, p, C, g, 0.5)
        p["yaw"] = heading
        a.K(t + hs, "lin", meta={"keep_yaw": True})
        end = D + along * past + right * 0.9
        a.K(t + hs + 10, "out", meta={"slide": True, "keep_yaw": True}, yaw=heading, x=end.x, y=end.y, h=0.8,
            lean=10, **self._t(a, dict(Rh=V((0.45, 0.3, -0.3)), Rg=V((0.8, -0.45, -0.3)), ptw=-10, ctw=-10)))
        a.K(t + hs + 30, "io", meta={"keep_yaw": True}, yaw=heading, h=0.9, lean=2)       # the pause, back turned
        self.stance(a, t + hs + 52)
        a.lock = t + hs + 30
        # the opponent freezes... then it lands
        d.K(max(d.lock + 1, t), "lin")
        d.K(t + hs + react, "lin")
        dp = d.pose_at(t + hs + react)
        R = RECOIL["body"]
        d.K(t + hs + react + 4, "out", meta={"slide": True}, x=dp["x"] - right.x * 0.6, y=dp["y"] - right.y * 0.6,
            **{k: v for k, v in R.items() if k not in ("Lh", "Rh")})
        d.K(t + hs + react + 18, "out", **{k: v for k, v in STAGGER.items() if k not in ("Lh", "Rh")})
        if d.tag in self.armed:
            self.stance(d, t + hs + react + 36)
        else:
            d.guard(t + hs + react + 36, "io")
        d.lock = t + hs + react
        d.jitter.append((t + hs + react, t + hs + react + 6, 0.03 * power))
        pr.grapple.append((t - 14, t + hs + 12))                     # passing through his space is the point
        prop = self.armed[a.tag][0]
        pr.event(t, "big", C.copy(), along.copy(), a.tag, power, hs, "blade:" + prop.name, -right,
                 ["blade", "dash", "flashcut"])
        pr.event(t + hs + react, "body", C.copy(), -right, a.tag, 0.6, 0, "blade:" + prop.name, -right,
                 ["blade", "delayed"])

    # ------------------------------------------------------------ disarm
    def disarm(self, a, t, kind="rising", power=2.0, hs=8, land=36, toss=(1.0, 2.2)):
        """a strikes the opponent's blade near the hilt; it flies out of his hands and lands on the floor."""
        d, pr = a.opp, self.pr
        m = self.main(a)
        prop_d, dm = self.armed[d.tag]
        S = SWINGS[kind]
        t0 = max(a.lock + 1, t - 7 - 12)
        along = aim_dir(a, t0)
        d.K(max(d.lock + 1, t), "lin")
        fist, dv, b0, b1 = self._blade_line(d, t)
        C = fist + dv * (b0 + 0.35 * (b1 - b0))
        a.K(t0, "io")
        pa = a.pose_at(t0)
        a.K(t - 7, "out", x=pa["x"] - along.x * 0.15, y=pa["y"] - along.y * 0.15, **self._t(a, S["antic"], "swing"))
        pi = self._key_blade(a, t, "in", C, _for(m, dict(Rg=S["g"]))[m + "g"], 0.6, along, **self._t(a, S["hit"], "swing"))
        a.K(t + hs, "lin")
        if S["follow"]:
            a.K(t + hs + 6, "out", **self._t(a, S["follow"], "swing"))
        self.stance(a, t + hs + 26)
        a.lock = t + hs
        d.K(t + hs, "lin")
        side = Vector((along.y, -along.x, 0))
        at = xy(d.pose_at(t)) + along * toss[0] + side * toss[1]
        prop_d.drop(t + hs + 1, t + hs + land, at=at, yaw=math.degrees(math.atan2(side.y, side.x)))
        d.K(t + hs + 10, "out", **{dm + "gk": 0.0}, twoh=0.0, Lh=V((0.35, 0.45, 0.35)), Rh=V((-0.35, 0.45, 0.35)),
            Le=V((-1, -0.3, -0.2)), Re=V((1, -0.3, -0.2)), lean=-12, clean=-10, hpitch=-14, h=0.9)
        d.lock = t + hs + 10
        del self.armed[d.tag]
        prop = self.armed[a.tag][0]
        pr.event(t, "bladeclash", C.copy(), along.copy(), a.tag, power, hs, "blade:" + prop.name,
                 Vector((0, 0, 1)), ["blade", "disarm"])

    # ------------------------------------------------------------ fast exchanges
    def fast(self, a, t, kind="diag", result="parry", **kw):
        """A quick swing for rallies: short wind-up, short hit-stop, straight back to guard."""
        kw.setdefault("lead", 5)
        kw.setdefault("wind", 7)
        kw.setdefault("recover", 6)
        if result == "parry":
            kw.setdefault("hs", 4)
        return self.swing(a, t, kind, result, **kw)

    def rally(self, t0, step, moves):
        """A chain of fast exchanges, one every `step` frames (a beat or half beat).
        moves: [(attacker_tag, kind, result), ...] or (attacker_tag, kind, result, {extra swing args})."""
        t = t0
        for mv in moves:
            tag, kind, result = mv[:3]
            kw = dict(mv[3]) if len(mv) > 3 else {}
            self.fast(self.pr[tag], int(round(t)), kind, result, **kw)
            t += step
        return int(round(t))

    # ------------------------------------------------------------ spinning-blade guard
    def spin_guard(self, d, t0, t1, rate=3.0):
        """d spins his blade in front of him like a shield (draw it with sword_fx's disc); strike it with
        swing(..., result="spin")."""
        t0 = max(t0, d.lock + 1)
        d.K(t0, "io")
        ang = 0.0
        for t in range(t0 + 3, t1 + 1, 3):
            ang += 360.0 * rate * 3 / self.pr.fps
            r = math.radians(ang)
            dn = max(0.0, -math.cos(r) - 0.35)                 # on the way down it tips forward, clear of the floor
            g = V((math.sin(r), 0.12 + 1.6 * dn, max(math.cos(r), -0.35))).normalized()
            ch = self._t(d, dict(Rh=V((-0.15, 0.82, 0.12)), Rg=g, h=0.84, lean=6,
                                 clean=4, ptw=-6, ctw=0, Re=V((0.8, -0.3, -0.6))))
            d.K(t, "lin", **ch)
        self.stance(d, t1 + 8)
        d.lock = t1
        self.pr.spin_discs.append((d.tag, t0 + 2, t1))

    # ------------------------------------------------------------ launch -> air slash -> knockdown -> get up
    def launch(self, a, t, kind="rising", power=1.6, height=2.6):
        """A rising cut that throws the opponent into the air. Returns the frame he hangs highest."""
        d = a.opp
        self.swing(a, t, kind, "hit", power=power, ev_kind="launch", kb=0.0, tags=("launch",))
        hs, along = self.last["hs"], self.last["along"]
        dp = d.pose_at(t + hs)
        d.K(t + hs + 1, "lin")
        tuck = dict(Lk=V((-0.2, 0.6, -0.7)), Rk=V((0.2, 0.5, -0.8)), free=1.0, look=0.0)
        d.K(t + hs + 10, "out", meta={"slide": True}, x=dp["x"] + along.x * 1.2, y=dp["y"] + along.y * 1.2,
            air=height * 0.85, lean=-36, clean=-18, hpitch=-30, h=0.95, **tuck)
        apex = t + hs + 22
        d.K(apex, "io", meta={"slide": True}, x=dp["x"] + along.x * 1.6, y=dp["y"] + along.y * 1.6, air=height,
            lean=-55, clean=-12, hpitch=-16, **tuck)
        d.lock = apex
        self.pr.grapple.append((t - 4, apex + 40))
        return apex

    def air_slash(self, a, t, power=1.8, fall=10):
        """a leaps up to the airborne opponent and cuts him down; he lands flat on his back. Returns the landing frame."""
        d, pr = a.opp, self.pr
        m = self.main(a)
        prop = self.armed[a.tag][0]
        dp = d.pose_at(t)
        along = aim_dir(a, t)
        t0 = max(a.lock + 1, t - 24)
        a.K(t0, "io")
        pa = a.pose_at(t0)
        a.K(t - 13, "out", h=0.72, lean=16, clean=10, air=0.0)                                   # crouch to jump
        up = self._t(a, SWINGS["down"]["antic"], "swing")
        up.update(air=dp["air"] * 0.75, free=1.0, h=0.95)
        a.K(t - 5, "out", meta={"slide": True}, x=pa["x"] + along.x * 0.6, y=pa["y"] + along.y * 0.6, **up)
        C = d.points(dp)["chest"]
        hit = self._t(a, dict(lean=26, clean=18, h=0.9, air=dp["air"] * 0.6, free=1.0), "swing")
        pi = self._key_blade(a, t, "in", C, _for(m, dict(Rg=SWINGS["down"]["g"]))[m + "g"], 0.55, along,
                             gap=1.6, **hit)
        hs = int(round(3 + 3 * power))
        a.K(t + hs, "lin")
        land = t + hs + fall
        down = self._t(a, SWINGS["down"]["follow"], "swing")
        down.update(air=0.0, free=0.0, h=0.72, lean=20)
        a.K(t + hs + 12, "in", **down)
        self.stance(a, t + hs + 30)
        a.lock = t + hs + 12
        d.K(t, "lin")
        d.K(t + hs, "lin")
        dm = self.main(d)
        dq = d.pose_at(t + hs)
        spot = Vector((dq["x"], dq["y"], 0)) + along * 1.3
        d.K(land, "in", meta={"slide": True}, **lying(d, x=spot.x, y=spot.y, **{dm + "g": V((0.0, 0.3, 1.0))}))
        d.lock = land
        d.jitter.append((t, t + hs, 0.04))
        pr.grapple.append((t - 24, land + 6))
        thru = (a.torso(pi)["Qc"] @ pi[m + "g"]).normalized()
        pr.event(t, "big", C.copy(), along.copy(), a.tag, power, hs, "blade:" + prop.name, thru, ["blade", "air"])
        pr.event(land, "land", Vector((spot.x, spot.y, pr.top)), along.copy(), a.tag, 1.3, 0, "R", Vector((0, 0, 1)),
                 ["pillar"])
        self.last = dict(C=C, hs=hs, along=along, t=t, land=land)
        return land

    def kipup(self, d, t, lie=0):
        """From flat on his back, springs straight back up into a low guard. Returns the frame he's ready."""
        t = max(t, d.lock + 1)
        d.K(t, "lin")
        if lie:
            d.K(t + lie, "lin")
            t += lie
        d.K(t + 7, "out", h=0.55, lean=38, clean=22, hpitch=12, air=0.0, free=1.0, look=1.0,
            Lk=V((-0.25, 0.55, -0.75)), Rk=V((0.25, 0.55, -0.75)))
        self.stance(d, t + 14, "out", "low", free=0.0)
        d.lock = t + 14
        return t + 14

    def knockdown(self, a, t, kind="horiz", power=2.0, fly=2.2, hs=None):
        """A cut that lands and throws the opponent flat on his back (not the end: kipup gets him up).
        Returns the landing frame."""
        d, pr = a.opp, self.pr
        self.swing(a, t, kind, "hit", power=power, ev_kind="big", kb=0.0, hs=hs, tags=("knockdown",))
        hs, along = self.last["hs"], self.last["along"]
        dm = self.main(d)
        dp = d.pose_at(t + hs)
        d.K(t + hs + 1, "lin")
        d.K(t + hs + 8, "out", meta={"slide": True}, x=dp["x"] + along.x * fly * 0.5, y=dp["y"] + along.y * fly * 0.5,
            air=0.6, lean=-45, clean=-18, hpitch=-26, free=1.0, look=0.0)
        land = t + hs + 18
        spot = Vector((dp["x"], dp["y"], 0)) + along * fly
        d.K(land, "in", meta={"slide": True}, **lying(d, x=spot.x, y=spot.y, **{dm + "g": V((0.0, 0.3, 1.0))}))
        d.lock = land
        pr.grapple.append((t - 6, land + 6))
        pr.event(land, "land", Vector((spot.x, spot.y, pr.top)), along.copy(), a.tag, 1.2, 0, "R", Vector((0, 0, 1)),
                 ["pillar"])
        self.last.update(land=land)
        return land

    # ------------------------------------------------------------ the finish
    def finisher(self, a, t, kind="down", power=2.6, fly=2.8, hs=30):
        """A leaping cut that ends it: the opponent is thrown down flat (a "ko" event). Returns the landing frame."""
        d, pr = a.opp, self.pr
        self.swing(a, t, kind, "hit", power=power, ev_kind="ko", kb=0.0, jump=True, hs=hs, tags=("finish",))
        hs, along = self.last["hs"], self.last["along"]
        dm = self.main(d)
        dp = d.pose_at(t + hs)
        d.K(t + hs + 1, "lin")
        d.K(t + hs + 9, "out", meta={"slide": True}, x=dp["x"] + along.x * fly * 0.5, y=dp["y"] + along.y * fly * 0.5,
            air=0.9, lean=-50, clean=-20, hpitch=-30, free=1.0, look=0.0)
        land = t + hs + 20
        spot = Vector((dp["x"], dp["y"], 0)) + along * fly
        d.K(land, "in", meta={"slide": True}, **lying(d, x=spot.x, y=spot.y, **{dm + "g": V((0.0, 0.3, 1.0))}))
        d.lock = land + 999
        pr.grapple.append((t - 6, land + 10))
        pr.event(land, "land", Vector((spot.x, spot.y, pr.top)), along.copy(), a.tag, 1.6, 0, "R", Vector((0, 0, 1)),
                 ["pillar"])
        self.last.update(land=land)
        return land
