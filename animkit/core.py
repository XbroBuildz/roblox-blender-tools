"""
Pose-to-pose animation engine for the R15 rigs (no mocap).

A fighter is posed from a handful of readable channels (where the hips are, how the hips / chest /
head twist and lean, where each fist is, how the feet stand) and the engine solves the rest:
arm and leg IK, planted feet that step instead of sliding, fists that land on exact world points.
Keys are interpolated with snappy easing curves, then baked to bone rotations.

Body frame: +X = the fighter's right, +Y = forward, +Z = up (this is also the rigs' armature space).
"""
import math
import random

import bpy
import numpy as np
from mathutils import Matrix, Vector

V = Vector
PARENT = {
    "LowerTorso": None, "UpperTorso": "LowerTorso", "Head": "UpperTorso",
    "LeftUpperArm": "UpperTorso", "LeftLowerArm": "LeftUpperArm", "LeftHand": "LeftLowerArm",
    "RightUpperArm": "UpperTorso", "RightLowerArm": "RightUpperArm", "RightHand": "RightLowerArm",
    "LeftUpperLeg": "LowerTorso", "LeftLowerLeg": "LeftUpperLeg", "LeftFoot": "LeftLowerLeg",
    "RightUpperLeg": "LowerTorso", "RightLowerLeg": "RightUpperLeg", "RightFoot": "RightLowerLeg",
}
ORDER = list(PARENT)
SIDE = {"L": "Left", "R": "Right"}


def Rx(d):
    return Matrix.Rotation(math.radians(d), 3, "X")


def Ry(d):
    return Matrix.Rotation(math.radians(d), 3, "Y")


def Rz(d):
    return Matrix.Rotation(math.radians(d), 3, "Z")


def clamp(x, a, b):
    return max(a, min(b, x))


def smooth(u):
    u = clamp(u, 0.0, 1.0)
    return u * u * (3 - 2 * u)


def _back(u, s=1.9):
    u -= 1
    return 1 + (s + 1) * u ** 3 + s * u ** 2


EASE = {
    "lin": lambda u: u,
    "in": lambda u: u ** 3,                    # slow start, slams into the key (strikes)
    "in2": lambda u: u ** 2,
    "out": lambda u: 1 - (1 - u) ** 3,         # fast start, settles (recoil, anticipation)
    "snap": lambda u: 1 - (1 - u) ** 5,
    "io": smooth,
    "back": _back,                             # overshoots the key a little, then settles
    "hold": lambda u: 0.0 if u < 1 else 1.0,
}

# ---------------------------------------------------------------- the pose channels
# Fists are placed relative to their own shoulder, in the chest's frame, in arm lengths.
# Feet are placed relative to the hips' ground point, in the facing frame, in leg lengths.
GUARD = dict(
    x=0.0, y=0.0, yaw=0.0,
    h=0.93, air=0.0, fz=0.0,                   # hip height (1 = straight legs), jump height, feet lift
    lean=6.0, roll=0.0, ptw=-30.0,             # hips: forward lean, lean to own right, twist (+ = to own left)
    clean=10.0, croll=0.0, ctw=-6.0,           # chest relative to hips
    look=1.0, hyaw=0.0, hpitch=6.0, hroll=0.0,  # head: look=1 keeps the face on the opponent
    Lh=V((0.44, 0.50, 0.14)), Rh=V((-0.60, 0.30, 0.12)),
    Le=V((-0.45, -0.25, -1.0)), Re=V((0.55, -0.35, -1.0)),          # elbow directions
    Lw=V((0, 0, 0)), Rw=V((0, 0, 0)), Lwk=0.0, Rwk=0.0,             # world-space fist target + weight
    Lf=V((-0.20, 0.27, 0)), Rf=V((0.22, -0.27, 0)), Lfy=8.0, Rfy=-42.0,
    free=0.0, Lk=V((-0.12, 0.10, -0.95)), Rk=V((0.12, 0.10, -0.95)),  # free legs: ankles in the hips' frame
    # held props: where the blade / grip points out of each fist (chest frame) + weight, roll of the hand
    # around that axis (degrees, turns the edge), and twoh: > 0 the left hand joins the right hand's grip
    # (two-handed), < 0 the right joins the left. Weights at 0 leave the hands following the forearms.
    Lg=V((0.0, 0.0, 1.0)), Rg=V((0.0, 0.0, 1.0)), Lgk=0.0, Rgk=0.0, Lgr=0.0, Rgr=0.0, twoh=0.0,
)
GRIP = ("Lg", "Rg", "Lgk", "Rgk", "Lgr", "Rgr", "twoh")
GUARD_BODY = {k: v for k, v in GUARD.items() if k not in ("x", "y", "yaw", "Lw", "Rw") + GRIP}


def copy_pose(p):
    return {k: (v.copy() if isinstance(v, Vector) else v) for k, v in p.items()}


def ik2(S, T, L1, L2, pole):
    """Two-bone IK. Returns unit directions of both bones, the reach axis, the pole (perpendicular)."""
    v = T - S
    d = v.length
    a = v / d if d > 1e-6 else Vector((0, 0, -1))
    d = clamp(d, abs(L1 - L2) + 1e-3, (L1 + L2) * 0.999)
    ep = pole - a * pole.dot(a)
    if ep.length < 1e-5:
        ep = a.orthogonal()
    ep.normalize()
    cosA = clamp((L1 * L1 + d * d - L2 * L2) / (2 * L1 * d), -1.0, 1.0)
    sinA = math.sqrt(1 - cosA * cosA)
    elbow = S + a * (L1 * cosA) + ep * (L1 * sinA)
    end = S + a * d
    return (elbow - S).normalized(), (end - elbow).normalized(), a, ep, end


def grip_frame(g, u, roll=0.0):
    """Hand orientation holding a grip that points along g, fingers continuing the forearm u.
    Canonical hand frame: -Z along the hand, +Y = the grip / blade axis (thumb side of a guard fist)."""
    y = g.normalized()
    z = -(u - y * u.dot(y))
    if z.length < 1e-4:
        z = y.orthogonal()
    z.normalize()
    x = y.cross(z)
    m = Matrix((x, y, z))
    m.transpose()
    if roll:
        m = Matrix.Rotation(math.radians(roll), 3, y) @ m
    return m


def limb_frame(u, x):
    """Orientation of a limb part that hangs along -Z at rest: -Z -> u, +X -> hinge axis x."""
    z = -u
    x = x - z * x.dot(z)
    if x.length < 1e-6:
        x = z.orthogonal()
    x.normalize()
    y = z.cross(x)
    m = Matrix((x, y, z))
    m.transpose()
    return m


class Fighter:
    def __init__(self, tag, rig, ground, nframes, fps=60):
        self.tag, self.rig, self.ground, self.N, self.fps = tag, rig, ground, nframes, fps
        self.M = rig.matrix_world.copy()
        self.Minv = self.M.inverted()
        self.Rinv = self.M.to_3x3().inverted()
        b = rig.data.bones
        H = {n: b[n].head_local.copy() for n in ORDER}
        self.H = H
        self.rest = {n: b[n].matrix_local.to_3x3() for n in ORDER}
        self.rest_inv = {n: m.inverted() for n, m in self.rest.items()}
        self.o_ut = H["UpperTorso"] - H["LowerTorso"]
        self.o_head = H["Head"] - H["UpperTorso"]
        self.o_sh = {s: H[SIDE[s] + "UpperArm"] - H["UpperTorso"] for s in "LR"}
        self.o_hip = {s: H[SIDE[s] + "UpperLeg"] - H["LowerTorso"] for s in "LR"}
        self.L1 = (H["LeftLowerArm"] - H["LeftUpperArm"]).length
        self.L2w = (H["LeftHand"] - H["LeftLowerArm"]).length
        self.hand = b["LeftHand"].length
        self.L2 = self.L2w + self.hand * 0.5            # elbow -> middle of the fist
        self.ARM = self.L1 + self.L2
        self.grip_gap = 1.0                             # two fists stacked on one hilt (R15 hands are 1 stud wide)
        self.T1 = (H["LeftLowerLeg"] - H["LeftUpperLeg"]).length
        self.T2 = (H["LeftFoot"] - H["LeftLowerLeg"]).length
        self.footh = b["LeftFoot"].length
        self.LEG = self.T1 + self.T2
        floor = H["LeftFoot"].z - self.footh
        self.pelH = H["LowerTorso"].z - floor              # hips' pivot above the floor when standing
        self.head_len = b["Head"].length
        self.head_r = self.head_len * 0.46
        self.chest_h = b["UpperTorso"].length
        self.keys = []            # [frame, pose, ease, meta]
        self.lock = 0             # last frame a move still owns (hit-stop holds)
        self.jitter = []          # (f0, f1, amplitude) shakes during hit-stop
        self.scale = {}           # bone -> (N+1, 3) array of squash/stretch
        self.opp = None
        self.offset = None        # optional (N+2, 2) array: per-frame push applied to the hips (keeps bodies apart)
        self.rec = {}             # per-frame world positions after baking
        self.rng = random.Random(7 if tag == "G" else 13)

    # ------------------------------------------------------------ keys
    def pose_at(self, t):
        ks = self.keys
        if not ks:
            return copy_pose(GUARD)
        if t <= ks[0][0]:
            return copy_pose(ks[0][1])
        if t >= ks[-1][0]:
            return copy_pose(ks[-1][1])
        lo, hi = 0, len(ks) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if ks[mid][0] <= t:
                lo = mid
            else:
                hi = mid
        f0, p0, _, _ = ks[lo]
        f1, p1, ease, _ = ks[hi]
        e = EASE[ease]((t - f0) / (f1 - f0))
        return {k: p0[k] + (p1[k] - p0[k]) * e for k in p0}

    def bearing(self, t, pose=None):
        p = pose or self.pose_at(t)
        o = self.opp.pose_at(t)
        return math.degrees(math.atan2(o["y"] - p["y"], o["x"] - p["x"]))

    def K(self, frame, ease="out", meta=None, aim=None, **ch):
        """Add a key at `frame`: the pose there, plus the changed channels. Later keys are dropped.
        aim={"R": world_point}: point that hand's held blade (grip channel Rg / Lg) at a point in the world."""
        frame = int(round(frame))
        meta = dict(meta or {})
        base = self.pose_at(frame)
        prev_yaw = self.keys[-1][1]["yaw"] if self.keys else None
        self.keys = [k for k in self.keys if k[0] < frame]
        for k, v in ch.items():
            if k not in base:
                raise KeyError(k)
            base[k] = v.copy() if isinstance(v, Vector) else float(v)
        if "yaw" in ch or meta.get("keep_yaw"):
            meta["auto"] = False
        else:
            meta["auto"] = True
            base["yaw"] = self.bearing(frame, base)
        if prev_yaw is not None:                           # never spin the long way round
            while base["yaw"] - prev_yaw > 180:
                base["yaw"] -= 360
            while base["yaw"] - prev_yaw < -180:
                base["yaw"] += 360
        self.keys.append([frame, base, ease, meta])
        if aim:
            Qc_inv = self.torso(base)["Qc"].inverted()
            pts = self.points(base)
            for s, tgt in aim.items():
                d = Vector(tgt) - pts["fist" + s]
                if d.length > 1e-4:
                    base[s + "g"] = Qc_inv @ d.normalized()
        return base

    def guard(self, frame, ease="io", meta=None, **ch):
        g = copy_pose(GUARD_BODY)
        g.update(ch)
        return self.K(frame, ease, meta, **g)

    def fix_yaw(self):
        """Re-aim every auto-facing key at where the opponent really is at that frame."""
        prev = None
        for k in self.keys:
            if k[3].get("auto"):
                k[1]["yaw"] = self.bearing(k[0], k[1])
            if prev is not None:
                while k[1]["yaw"] - prev > 180:
                    k[1]["yaw"] -= 360
                while k[1]["yaw"] - prev < -180:
                    k[1]["yaw"] += 360
            prev = k[1]["yaw"]

    # ------------------------------------------------------------ body solve
    def torso(self, p):
        Qp = Rz(p["yaw"] - 90) @ Rz(p["ptw"]) @ Ry(p["roll"]) @ Rx(-p["lean"])
        pel = Vector((p["x"], p["y"], self.ground + self.pelH * p["h"] + p["air"]))
        Qc = Qp @ Rz(p["ctw"]) @ Ry(p["croll"]) @ Rx(-p["clean"])
        ut = pel + Qp @ self.o_ut
        hd = ut + Qc @ self.o_head
        facing = clamp(-(p["ptw"] + p["ctw"]) * p["look"], -80, 80)
        Qh = Qc @ Rz(facing + p["hyaw"]) @ Ry(p["hroll"]) @ Rx(-p["hpitch"])
        return dict(Qp=Qp, Qc=Qc, Qh=Qh, pel=pel, ut=ut, hd=hd)

    def points(self, p):
        """Where to hit this fighter (world space) in pose p."""
        t = self.torso(p)
        Qc, Qh, ut, hd = t["Qc"], t["Qh"], t["ut"], t["hd"]
        r = self.head_r
        hc = hd + Qh @ Vector((0, 0, self.head_len * 0.5))
        out = dict(
            head=hc,
            face=hc + Qh @ Vector((0, r, 0)),
            chin=hd + Qh @ Vector((0, r * 0.7, self.head_len * 0.12)),
            cheekL=hc + Qh @ Vector((-r, r * 0.35, 0)),
            cheekR=hc + Qh @ Vector((r, r * 0.35, 0)),
            chest=ut + Qc @ Vector((0, 0.5, self.chest_h * 0.62)),
            belly=ut + Qc @ Vector((0, 0.5, self.chest_h * 0.2)),
            liver=ut + Qc @ Vector((0.45, 0.42, self.chest_h * 0.25)),
            spleen=ut + Qc @ Vector((-0.45, 0.42, self.chest_h * 0.25)),
        )
        for s in "LR":
            out["fist" + s] = ut + Qc @ self.o_sh[s] + Qc @ (p[s + "h"] * self.ARM)
            out["sh" + s] = ut + Qc @ self.o_sh[s]
        out.update(t)
        return out

    def stance_foot(self, p, s):
        th = math.radians(p["yaw"])
        fwd = Vector((math.cos(th), math.sin(th), 0))
        right = Vector((math.sin(th), -math.cos(th), 0))
        o = p[s + "f"] * self.LEG
        return Vector((p["x"], p["y"], self.ground)) + right * o.x + fwd * o.y, p["yaw"] + p[s + "fy"]

    def plan_feet(self):
        """Feet stay planted until the body has moved far enough to need a step."""
        cur = {}
        self.fkeys = {"L": [], "R": []}
        for fr, p, ease, meta in self.keys:
            for s in "LR":
                W, yaw = self.stance_foot(p, s)
                if s in cur and not meta.get("replant") and p["free"] < 0.5:
                    tol = meta.get("tol", 0.36) * self.LEG
                    d = W - cur[s][0]
                    if d.length < tol and abs(yaw - cur[s][1]) < 50:
                        W, yaw = cur[s]
                    elif d.length >= tol:                  # a real step: stride a little past the stance spot
                        W = W + d.normalized() * min(0.14 * self.LEG, d.length * 0.3)
                cur[s] = (W, yaw)
                self.fkeys[s].append((fr, W.copy(), yaw))

    def feet_at(self, t):
        ks = self.keys
        i = 0
        lo, hi = 0, len(ks) - 1
        if t >= ks[-1][0]:
            i = len(ks) - 2
        elif t > ks[0][0]:
            while hi - lo > 1:
                mid = (lo + hi) // 2
                if ks[mid][0] <= t:
                    lo = mid
                else:
                    hi = mid
            i = lo
        f0, f1 = ks[i][0], ks[i + 1][0]
        ease, meta = ks[i + 1][2], ks[i + 1][3]
        u = clamp((t - f0) / max(1, f1 - f0), 0.0, 1.0)
        root0 = Vector((ks[i][1]["x"], ks[i][1]["y"], 0))
        root1 = Vector((ks[i + 1][1]["x"], ks[i + 1][1]["y"], 0))
        travel = root1 - root0
        A = {s: self.fkeys[s][i] for s in "LR"}
        B = {s: self.fkeys[s][i + 1] for s in "LR"}
        moving = [s for s in "LR" if (B[s][1] - A[s][1]).length > 1e-4 or abs(B[s][2] - A[s][2]) > 1e-3]
        first = None
        if len(moving) == 2:
            proj = {s: (A[s][1] - Vector((root0.x, root0.y, self.ground))).dot(travel) for s in "LR"}
            first = max("LR", key=lambda s: proj[s])
        out = {}
        for s in "LR":
            if s not in moving:
                out[s] = (A[s][1].copy(), A[s][2])
                continue
            dist = (B[s][1] - A[s][1]).length
            if meta.get("slide"):
                w, lift = EASE[ease](u), 0.0
            elif f1 - f0 < 6:
                w = smooth(u)
                lift = min(0.12, 0.2 * dist) * math.sin(math.pi * w)
            else:
                if len(moving) == 1:
                    a0, a1 = 0.05, 0.9
                elif s == first:
                    a0, a1 = 0.0, 0.6
                else:
                    a0, a1 = 0.4, 1.0
                w = smooth((u - a0) / (a1 - a0))
                lift = min(0.5, 0.1 + 0.22 * dist) * math.sin(math.pi * w)
            pos = A[s][1].lerp(B[s][1], w) + Vector((0, 0, lift))
            out[s] = (pos, A[s][2] + (B[s][2] - A[s][2]) * w)
        return out

    def solve(self, p, feet):
        """Pose channels + feet -> world orientation (3x3) of every part, plus useful points."""
        t = self.torso(p)
        Qp, Qc, Qh, pel = t["Qp"], t["Qc"], t["Qh"], t["pel"]
        free = clamp(p["free"], 0.0, 1.0)
        # planted ankles
        ank, Qf = {}, {}
        for s in "LR":
            pos, yaw = feet[s]
            Qf[s] = Rz(yaw - 90)
            ank[s] = pos + Vector((0, 0, p["fz"] + self.footh))
        # sink the hips if a planted leg cannot reach (deep lunges)
        if free < 1.0:
            drop = 0.0
            for s in "LR":
                hj = pel + Qp @ self.o_hip[s]
                r = math.hypot(hj.x - ank[s].x, hj.y - ank[s].y)
                maxdz = math.sqrt(max(0.02, (self.LEG * 0.985) ** 2 - r * r))
                drop = max(drop, (hj.z - ank[s].z) - maxdz)
            pel = pel - Vector((0, 0, drop * (1 - free)))
        ut = pel + Qp @ self.o_ut
        hd = ut + Qc @ self.o_head
        Q = {"LowerTorso": Qp, "UpperTorso": Qc, "Head": Qh}
        pts = {"pel": pel, "ut": ut, "head": hd + Qh @ Vector((0, 0, self.head_len * 0.5)),
               "chest": ut + Qc @ Vector((0, 0, self.chest_h * 0.6))}
        for s in "LR":
            S = ut + Qc @ self.o_sh[s]
            T = S + Qc @ (p[s + "h"] * self.ARM)
            wk = clamp(p[s + "wk"], 0.0, 1.0)
            if wk > 0:
                T = T.lerp(p[s + "w"], wk)
            u1, u2, a, ep, end = ik2(S, T, self.L1, self.L2, Qc @ p[s + "e"])
            x = ep.cross(a)
            Q[SIDE[s] + "UpperArm"] = limb_frame(u1, x)
            Q[SIDE[s] + "LowerArm"] = limb_frame(u2, x)
            Q[SIDE[s] + "Hand"] = Q[SIDE[s] + "LowerArm"]
            gk = clamp(p[s + "gk"], 0.0, 1.0)
            if gk > 0:
                Hg = grip_frame(Qc @ p[s + "g"], u2, p[s + "gr"])
                Q[SIDE[s] + "Hand"] = Q[SIDE[s] + "LowerArm"].to_quaternion().slerp(Hg.to_quaternion(), gk).to_matrix()
            pts["fist" + s] = end
            pts["elbow" + s] = S + u1 * self.L1
            # legs
            hj = pel + Qp @ self.o_hip[s]
            fa = hj + Qp @ (p[s + "k"] * self.LEG)                 # free ankle
            A = ank[s].lerp(fa, free)
            fwd = Qp @ Vector((0, 1, 0)) + Qf[s] @ Vector((0, 1, 0)) * (1 - free)
            fwd += Qp @ Vector((0.25 if s == "R" else -0.25, 0, 0))
            u1, u2, a, ep, end = ik2(hj, A, self.T1, self.T2, fwd)
            x = a.cross(ep)
            Q[SIDE[s] + "UpperLeg"] = limb_frame(u1, x)
            Qll = limb_frame(u2, x)
            Q[SIDE[s] + "LowerLeg"] = Qll
            if free <= 0:
                Q[SIDE[s] + "Foot"] = Qf[s]
            elif free >= 1:
                Q[SIDE[s] + "Foot"] = Qll
            else:
                Q[SIDE[s] + "Foot"] = Qf[s].to_quaternion().slerp(Qll.to_quaternion(), free).to_matrix()
            pts["foot" + s] = end - Vector((0, 0, self.footh))
        th = clamp(abs(p["twoh"]), 0.0, 1.0)
        if th > 0:
            m, o = ("R", "L") if p["twoh"] > 0 else ("L", "R")
            gdir = Q[SIDE[m] + "Hand"] @ Vector((0, 1, 0))
            S = ut + Qc @ self.o_sh[o]
            T = S + Qc @ (p[o + "h"] * self.ARM)
            T = T.lerp(pts["fist" + m] - gdir * self.grip_gap, th)          # just below the main hand on the hilt
            u1, u2, a, ep, end = ik2(S, T, self.L1, self.L2, Qc @ p[o + "e"])
            x = ep.cross(a)
            Q[SIDE[o] + "UpperArm"] = limb_frame(u1, x)
            Q[SIDE[o] + "LowerArm"] = limb_frame(u2, x)
            Hg = grip_frame(gdir, u2, p[m + "gr"])
            Q[SIDE[o] + "Hand"] = Q[SIDE[o] + "LowerArm"].to_quaternion().slerp(Hg.to_quaternion(), th).to_matrix()
            pts["fist" + o] = end
            pts["elbow" + o] = S + u1 * self.L1
        pts["handL"], pts["handR"] = Q["LeftHand"].copy(), Q["RightHand"].copy()
        return Q, pts

    # ------------------------------------------------------------ bake to the rig
    def bake(self, action_name):
        self.fix_yaw()
        self.plan_feet()
        N = self.N
        quats = {b: np.zeros((N, 4), dtype=np.float32) for b in ORDER}
        locs = np.zeros((N, 3), dtype=np.float32)
        rec = {k: [None] * (N + 2) for k in ("pel", "ut", "head", "chest", "fistL", "fistR", "footL", "footR",
                                             "elbowL", "elbowR", "handL", "handR")}
        prev = {}
        for t in range(1, N + 1):
            p = self.pose_at(t)
            for f0, f1, amp in self.jitter:
                if f0 <= t <= f1:
                    p["x"] += self.rng.uniform(-amp, amp)
                    p["y"] += self.rng.uniform(-amp, amp)
            if getattr(self, "life", None) is not None:          # secondary motion (life.py)
                self.life.apply(self, p, t)
            if self.offset is not None:
                ox, oy = self.offset[t]
                p["x"] += ox
                p["y"] += oy
                oo = self.opp.offset
                if oo is not None:                         # punches follow the opponent if he was pushed
                    for s_ in "LR":
                        if p[s_ + "wk"] > 0:
                            p[s_ + "w"] = p[s_ + "w"] + Vector((oo[t][0], oo[t][1], 0))
            Q, pts = self.solve(p, self.feet_at(t))
            for k in rec:
                rec[k][t] = pts[k]
            D = {b: self.Rinv @ Q[b] for b in ORDER}
            for b in ORDER:
                par = PARENT[b]
                m = self.rest_inv[b] @ (D[par].inverted() @ D[b] if par else D[b]) @ self.rest[b]
                q = m.to_quaternion()
                if b in prev and prev[b].dot(q) < 0:
                    q.negate()
                prev[b] = q
                quats[b][t - 1] = (q.w, q.x, q.y, q.z)
            l = self.rest_inv["LowerTorso"] @ ((self.Minv @ pts["pel"]) - self.H["LowerTorso"])
            locs[t - 1] = l
        for k in rec:
            rec[k][0] = rec[k][1]
            rec[k][N + 1] = rec[k][N]
        self.rec = rec

        rig = self.rig
        rig.animation_data_clear()
        rig.animation_data_create()
        act = bpy.data.actions.new(action_name)
        rig.animation_data.action = act
        frames = np.arange(1, N + 1, dtype=np.float32)

        def curve(path, idx, values, group):
            fc = act.fcurves.new(path, index=idx, action_group=group)
            fc.keyframe_points.add(N)
            co = np.empty(N * 2, dtype=np.float32)
            co[0::2] = frames
            co[1::2] = values
            fc.keyframe_points.foreach_set("co", co)
            fc.keyframe_points.foreach_set("interpolation", [1] * N)      # LINEAR
            fc.update()

        for b in ORDER:
            pb = rig.pose.bones[b]
            pb.rotation_mode = "QUATERNION"
            for k in range(4):
                curve(f'pose.bones["{b}"].rotation_quaternion', k, quats[b][:, k], b)
        for k in range(3):
            curve('pose.bones["LowerTorso"].location', k, locs[:, k], "LowerTorso")
        for b, arr in self.scale.items():
            for k in range(3):
                curve(f'pose.bones["{b}"].scale', k, arr[1:N + 1, k], b)
        return act

    def bump(self, bone, frame, along, amount, attack=2, decay=10):
        """Squash (amount > 0) or stretch (< 0) a bone along its length around `frame`."""
        arr = self.scale.setdefault(bone, np.ones((self.N + 1, 3), dtype=np.float32))
        for d in range(-attack, decay + 1):
            t = frame + d
            if not 1 <= t <= self.N:
                continue
            s = amount * ((d + attack) / attack if d < 0 else math.exp(-d / (decay * 0.3)) * math.cos(d * 0.9))
            arr[t, 1] *= (1 - s) if along else (1 + s * 0.6)
            for ax in (0, 2):
                arr[t, ax] *= (1 + s * 0.6) if along else (1 - s)
