"""
Boxing / brawling moves. Each move keys BOTH characters (attacker and defender), handles timing
(anticipation -> impact -> hit-stop -> follow-through -> recover) and logs a story event that the
effects, camera, sound and HUD stages react to.

    box = Boxing(pr)
    box.strike(P, b(6), "jab", "dodge", dodge="slipL")
"""
import math

from mathutils import Vector

from ..core import GUARD, V, copy_pose, smooth
from ..poses import BLOCK, LOOSE, STAGGER, exaggerate, lying
from ..poses import DODGE as _DODGE
from ..poses import RECOIL as _RECOIL
from ..production import aim_dir, xy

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
# boxing is played big: exaggerated strikes, dodges and recoils, and a wide planted stance on every hit
BIG = 1.3
DODGE = {k: dict(v) for k, v in _DODGE.items()}
RECOIL = {k: dict(v) for k, v in _RECOIL.items()}
for _S in STRIKES.values():
    exaggerate(_S["antic"], BIG)
    exaggerate(_S["hit"], BIG)
    _S["hit"].update(Lf=V((-0.25, 0.50, 0)), Rf=V((0.32, -0.52, 0)))
for _d in list(DODGE.values()) + list(RECOIL.values()):
    exaggerate(_d, BIG)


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


class Boxing:
    def __init__(self, pr):
        self.pr = pr

    # ------------------------------------------------------------ punches (and the spinning backfist / shove)
    def strike(self, a, t, name, result="hit", dodge="slipL", power=1.0, lead=None, wind=None, hs=None, kb=None,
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
        self.pr.event(t, kind, tgt.copy(), along.copy(), a.tag, power, hs, hand, thru.copy(),
                      ["spin"] if spin else [])
        return tgt

    # ------------------------------------------------------------ kicks
    def spin_kick(self, a, t, power=1.4, kb=1.6, hs=None, kick="R", target="belly"):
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
        pi.update(yaw=y0 + 180, lean=40, clean=10, ptw=0, ctw=0, roll=0, croll=8, look=0.0, hyaw=-72, hpitch=10,
                  hroll=-8, free=1.0, air=0.0, fz=0.0, Lwk=0.0, Rwk=0.0, **ARMS)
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
        a.K(tc_, "in2", **{k: pc[k] for k in ("x", "y", "yaw", "h", "lean", "clean", "ptw", "ctw", "roll", "croll",
                                             "look", "hyaw", "hpitch", "hroll", "free", st + "k", kick + "k", "Lh",
                                             "Rh", "Le", "Re")})
        # ---- the kick
        a.K(t, "snap", **{k: pi[k] for k in ("x", "y", "yaw", "h", "lean", "clean", "croll", "hyaw", "hpitch", "hroll",
                                            st + "k", kick + "k")})
        a.K(t + hs, "lin")
        # ---- re-chamber, then land and keep turning to face him again
        pr_ = copy_pose(a.pose_at(t + hs))
        pr_.update(yaw=y0 + 205, lean=12, clean=6, hyaw=-40)
        pr_[st + "k"] = _stand(a, pr_, st, plant)
        a.K(t + hs + 6, "out", yaw=pr_["yaw"], lean=pr_["lean"], clean=pr_["clean"], hyaw=pr_["hyaw"], h=pr_["h"],
            **{st + "k": pr_[st + "k"], kick + "k": V((0.16 if kick == "R" else -0.16, 0.05, -0.5))})
        a.K(t + hs + 14, "in2", meta={"replant": True}, yaw=y0 + 300, free=0.0, h=0.88, lean=6, clean=6, look=1.0,
            hyaw=0, hpitch=6, hroll=0, croll=0, Lk=GUARD["Lk"], Rk=GUARD["Rk"])
        a.guard(t + hs + 24, "out")
        a.lock = t + hs + 14
        a.bump("UpperTorso", t - 1, True, -0.12, attack=3, decay=4)
        self.pr.event(t, "big", tgt.copy(), along.copy(), a.tag, power, hs, "footR" if kick == "R" else "footL",
                      side.copy(), ["spin", "kick"])
        return tgt

    # ------------------------------------------------------------ grappling
    def grab_throw(self, a, tg, arc_deg=150.0, radius=2.6):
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
        self.pr.event(tland, "throwland", Vector((land.x, land.y, self.pr.top)), along.copy(), a.tag, 1.4, 4, "R",
                      Vector((0, 0, -1)), [])
        return tland, land

    def ground_slam(self, a, ts, target, roll_dir):
        """a leaps and hammers both fists into the canvas where the opponent lies; he rolls away just in time."""
        TOP = self.pr.top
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
        self.get_up(d, ts + 72)
        # the attacker gets up off the canvas, backs off and waits for him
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
        self.pr.event(ts, "slam", Vector((target.x, target.y, TOP)), along.copy(), a.tag, 2.0, 6, "R",
                      Vector((0, 0, -1)), [])
        return ts + 170

    def get_up(self, d, t):
        """From flat on the back: up onto an elbow (t), sit, one knee, push up unsteadily (t + 80), guard (t + 98)."""
        d.K(t, "io", meta={"keep_yaw": True}, free=1.0, h=0.5 / d.pelH, lean=-52, clean=14, roll=-14, hpitch=14,
            Lh=V((-0.55, -0.35, -0.35)), Rh=V((0.4, 0.1, 0.1)), Lk=V((-0.2, 0.55, -0.6)), Rk=V((0.25, 0.75, -0.45)))
        # sitting, hand on the canvas
        d.K(t + 20, "io", meta={"keep_yaw": True}, free=1.0, h=0.62 / d.pelH, lean=-14, clean=16, roll=0, hpitch=26,
            Lh=V((-0.45, -0.1, -0.75)), Rh=V((0.35, 0.3, -0.45)), Lk=V((-0.25, 0.75, -0.25)), Rk=V((0.25, 0.6, -0.5)))
        # onto one knee
        d.K(t + 42, "io", meta={"keep_yaw": True}, free=1.0, h=0.62, lean=22, clean=18, hpitch=24,
            Lh=V((0.05, 0.45, -0.5)), Rh=V((-0.2, 0.2, -0.75)), Lk=V((-0.22, 0.42, -0.82)), Rk=V((0.25, -0.62, -0.5)))
        d.K(t + 60, "io", meta={"keep_yaw": True}, free=1.0, h=0.66, lean=16, clean=14, hpitch=12,
            Lh=V((0.05, 0.42, -0.45)), Rh=V((-0.15, 0.25, -0.7)), Lk=V((-0.22, 0.4, -0.84)), Rk=V((0.25, -0.6, -0.52)))
        # pushes up, unsteady
        d.K(t + 80, "out", meta={"replant": True}, free=0.0, h=0.86, lean=18, clean=12, hpitch=20, roll=4,
            Lh=V((0.25, 0.25, -0.6)), Rh=V((-0.25, 0.25, -0.65)), Lk=GUARD["Lk"], Rk=GUARD["Rk"])
        d.K(t + 98, "io", h=0.9, lean=8, clean=6, hpitch=12, roll=-3)
        d.lock = t + 100

    # ------------------------------------------------------------ footwork
    def bounce(self, t0, t1, sep=None, rot=0.0, shift=(0, 0), every=30, amp=0.022, center=None):
        """Both hold their guard, bouncing on their toes, while they circle / close / open the distance."""
        G, P = self.pr.order
        t0 = max(t0, G.lock + 1, P.lock + 1)
        mid0, a0, s0 = self.pr.stage(t0)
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
