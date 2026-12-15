"""
Life: secondary motion laid over the choreography, so the 15 body parts never move as one block.

    follow-through   the chest trails the hips, the head trails the chest, the free arm trails everything
                     (damped springs driven by how hard the part below accelerates), overshooting and settling
    weight           knees absorb landings and lunges (the hips dip), hits snap the head
    breathing        the chest rises and falls; faster and heavier the harder the fighter has been working,
                     panting after a knockdown
    moving holds     slow sway, weight shifts and small head adjustments whenever the body is nearly still
    asymmetry        left and right elbows get their own drift, so the arms never mirror

Contacts stay exact: around every story event the sword hands are pinned to where the choreography put them in
the world (their blades keep their world direction), so clashes, blocks and hits still land.

Per-character settings, in project.json:  "characters": [{..., "life": {"drag": 1.0, "sway": 1.0,
"breath": 3.4, "breath_amp": 1.0}}].  A project turns it on with  "life": true  (fight v2 doesn't).
"""
import math
import random

import numpy as np
from mathutils import Vector

from .core import clamp

DEFAULT = dict(drag=1.0, sway=1.0, breath=3.4, breath_amp=1.0)
SCALARS = ("ctw", "clean", "croll", "h", "hpitch", "hyaw", "hroll", "roll", "ptw")
HIT_KINDS = ("face", "body", "big", "launch", "ko")


def _spring(drive, hz, zeta, fps, imp=None, lim=None):
    """A follower hanging off a moving parent: x'' = -w^2 x - 2 zeta w x' - drive (per frame). Returns x."""
    w = 2 * math.pi * hz / fps
    x = np.zeros_like(drive)
    xv = 0.0
    xp = 0.0
    for t in range(len(drive)):
        if imp is not None:
            xv += imp[t]
        xv += -w * w * xp - 2 * zeta * w * xv - drive[t]
        xp += xv
        if lim is not None:
            xp = max(-lim, min(lim, xp))
        x[t] = xp
    return x


def _acc(a, smooth=3):
    v = np.gradient(a)
    if smooth > 1:
        k = np.ones(smooth) / smooth
        v = np.convolve(v, k, "same")
    g = np.gradient(v)
    if smooth > 1:
        g = np.convolve(g, k, "same")
    return v, g


def _noise(n, rng, fps, lo=0.12, hi=0.45, parts=3):
    t = np.arange(n) / fps
    out = np.zeros(n)
    for _ in range(parts):
        f = rng.uniform(lo, hi)
        out += np.sin(2 * math.pi * f * t + rng.uniform(0, 2 * math.pi)) / parts
    return out / max(1e-6, np.abs(out).max())


class Life:
    def __init__(self, f, N):
        self.N = N
        self.off = {k: np.zeros(N + 2) for k in SCALARS}
        self.offv = {k: np.zeros((N + 2, 3)) for k in ("Le", "Re", "Lh", "Rh")}
        self.lock = np.zeros(N + 2)          # 1 = sword hands pinned in the world (contacts)
        self.hands = ()                      # which hands hold blades
        self.free_hand = None

    def apply(self, f, p, t):
        """p: the choreographed pose at frame t (edited in place)."""
        t = max(1, min(self.N, t))
        q0 = None
        w = self.lock[t]
        if w > 0 and self.hands:
            q0 = f.torso(p)
            fists = {s: q0["ut"] + q0["Qc"] @ f.o_sh[s] + q0["Qc"] @ (p[s + "h"] * f.ARM) for s in self.hands}
            dirs = {s: q0["Qc"] @ p[s + "g"] for s in self.hands}
        for k in SCALARS:
            p[k] += self.off[k][t]
        p["h"] = min(p["h"], 1.0)
        for k, arr in self.offv.items():
            if arr[t].any():
                p[k] = p[k] + Vector(arr[t])
        if q0 is not None:
            q1 = f.torso(p)
            Qi = q1["Qc"].inverted()
            for s in self.hands:
                if p[s + "wk"] > 0:
                    continue
                h_lock = Qi @ (fists[s] - q1["ut"] - q1["Qc"] @ f.o_sh[s]) / f.ARM
                if h_lock.length > 0.98:
                    h_lock = h_lock.normalized() * 0.98
                p[s + "h"] = p[s + "h"].lerp(h_lock, w)
                p[s + "g"] = p[s + "g"].lerp(Qi @ dirs[s], w)
        return p


def prepare(pr):
    """Work out every fighter's secondary motion from its keyed choreography (run before baking)."""
    N, fps = pr.N, pr.fps
    cfg_chars = {c["tag"]: c for c in pr.cfg.get("characters", [])}
    for f in pr.order:
        prof = dict(DEFAULT)
        prof.update(cfg_chars.get(f.tag, {}).get("life", {}))
        rng = random.Random(sum(map(ord, f.tag)) * 31 + 17)
        L = Life(f, N)
        P = [f.pose_at(t) for t in range(0, N + 2)]
        ch = lambda k: np.array([p[k] for p in P], dtype=np.float64)
        x, y, yaw = ch("x"), ch("y"), ch("yaw")
        lean, clean, roll, croll = ch("lean"), ch("clean"), ch("roll"), ch("croll")
        ptw, ctw, h, air, free = ch("ptw"), ch("ctw"), ch("h"), ch("air"), ch("free")
        _, ax = _acc(x)
        _, ay = _acc(y)
        vx, _ = _acc(x)
        vy, _ = _acc(y)
        th = np.radians(yaw)
        fwd_a = ax * np.cos(th) + ay * np.sin(th)
        side_a = ax * np.sin(th) - ay * np.cos(th)
        _, a_air = _acc(air)
        _, a_lean = _acc(lean + 0.0)
        _, a_tpitch = _acc(lean + clean)
        _, a_ptw = _acc(ptw)
        _, a_twist = _acc(ptw + ctw)
        _, a_roll = _acc(roll)
        _, a_troll = _acc(roll + croll)
        down = np.clip((0.75 - h) / 0.25, 0, 1)            # crouched / lying
        upright = (1 - free) * (1 - down) * np.clip(1 - air / 0.5, 0, 1)
        drag = prof["drag"]

        # ---- impulses: hits snap the head (back for face hits, forward for body hits), landings jolt it
        imp_p = np.zeros(N + 2)
        imp_r = np.zeros(N + 2)
        for e in pr.events:
            t = int(e["frame"])
            if not 1 <= t <= N:
                continue
            mine = e.get("attacker") == f.tag
            if not mine and e["kind"] in HIT_KINDS:
                hs = int(e.get("hs", 0) or 0)
                tt = min(N, t + hs + 1)                     # after the hit-stop
                pw = float(e.get("power", 1.0))
                body = "body" in e["kind"] or any(k in e.get("tags", []) for k in ("dash",))
                imp_p[tt] += (1.6 if body else -2.4) * min(2.0, pw)
                imp_r[tt] += rng.choice((-1, 1)) * 1.2 * min(2.0, pw)
            if e["kind"] in ("land", "land2") and not mine:
                imp_p[min(N, t + 1)] += 2.0

        # ---- hand-placed overlays: pr.overlays = [(tag, f0, f1, {"hroll": 10, ...}), ...] (eased in and out)
        for spec in getattr(pr, "overlays", []):
            tag_, f0, f1, ch_ = spec
            if tag_ != f.tag:
                continue
            ramp = max(4, min(18, (f1 - f0) // 3))
            w = np.zeros(N + 2)
            for t in range(max(0, f0), min(N + 2, f1 + 1)):
                w[t] = min(1.0, (t - f0) / ramp, (f1 - t) / ramp)
            w = w * w * (3 - 2 * w)
            L.extra = getattr(L, "extra", [])
            L.extra.append((w, ch_))

        # ---- follow-through springs (degrees)
        L.off["ctw"] = _spring(a_ptw * 0.30 * drag, 2.6, 0.5, fps, lim=12) * upright
        L.off["clean"] = _spring((a_lean * 0.26 + fwd_a * 9.0) * drag, 2.4, 0.45, fps, lim=10) * upright
        L.off["croll"] = _spring((a_roll * 0.26 - side_a * 7.0) * drag, 2.4, 0.45, fps, lim=8) * upright
        L.off["hpitch"] = _spring((a_tpitch * 0.34 + a_air * 6.0) * drag, 3.0, 0.42, fps, imp=imp_p, lim=16) * \
            np.maximum(upright, 0.5)
        L.off["hyaw"] = _spring(a_twist * 0.30 * drag, 3.0, 0.45, fps, lim=14) * upright
        # the eyes lead: the head turns toward where the body is about to face, a few frames early
        yu = np.unwrap(np.radians(yaw))
        ln_ = 7
        ahead = np.concatenate([yu[ln_:], np.repeat(yu[-1:], ln_)])
        L.off["hyaw"] += np.clip(np.degrees(ahead - yu) * 0.75, -30, 30) * upright
        L.off["hroll"] = _spring((a_troll * 0.30 - side_a * 8.0) * drag, 3.0, 0.42, fps, imp=imp_r, lim=12) * \
            np.maximum(upright, 0.5)
        # knees absorb landings and lunges: the hips dip and come back
        lunge = np.abs(fwd_a) * 0.9 + np.abs(side_a) * 0.5
        L.off["h"] = np.clip(_spring((a_air / f.pelH * 0.9 + lunge) * drag, 2.2, 0.55, fps), -0.09, 0.02) * \
            (1 - free) * (1 - down)

        # ---- effort: how hard this fighter has been working (drives breathing)
        speed = np.hypot(vx, vy)
        act = np.clip(speed * 9 + np.abs(np.gradient(ptw)) * 0.06 + np.abs(np.gradient(lean)) * 0.06, 0, 1.5)
        for e in pr.events:                                   # getting hit / knocked down takes it out of you
            if e.get("attacker") != f.tag and e["kind"] in HIT_KINDS + ("land",):
                t = int(e["frame"])
                if 1 <= t <= N:
                    act[t] += 25.0 if e["kind"] in ("land", "launch", "ko") else 8.0
        eff = np.zeros(N + 2)
        e_ = 0.0
        for t in range(N + 2):
            a_ = min(1.0, act[t])
            k_ = 1 / (fps * 1.6) if a_ > e_ else 1 / (fps * 5.0)
            e_ += (a_ - e_) * k_ + (act[t] - 1.0) * 0.004 * (act[t] > 1.0)
            e_ = min(1.0, max(0.0, e_))
            eff[t] = e_
        # breathing: phase advances faster with effort; amplitude grows with it
        ph = np.zeros(N + 2)
        acc = rng.uniform(0, 2 * math.pi)
        for t in range(N + 2):
            period = prof["breath"] / (1 + 1.4 * eff[t])
            acc += 2 * math.pi / (period * fps)
            ph[t] = acc
        A = (0.9 + 2.8 * eff) * prof["breath_amp"]
        br = np.sin(ph)
        L.off["clean"] += -A * br * (0.7 + 0.3 * upright)                 # inhale: chest lifts and opens
        L.off["hpitch"] += 0.45 * A * np.sin(ph - 0.7)
        lift = (0.018 * A * (br + 1) / 2)[:, None] * np.array([0, 0, 1.0])
        L.offv["Le"] += lift
        L.offv["Re"] += lift

        # ---- moving holds: sway and weight shifts when nearly still
        calm = np.clip(1 - act * 2.5, 0, 1)
        calm = np.convolve(calm, np.ones(31) / 31, "same") * (1 - free) * (1 - down)
        sw = prof["sway"]
        L.off["roll"] += 1.6 * sw * calm * _noise(N + 2, rng, fps)
        L.off["ptw"] += 2.6 * sw * calm * _noise(N + 2, rng, fps)
        L.off["hyaw"] += 3.2 * sw * calm * _noise(N + 2, rng, fps, 0.2, 0.6)
        L.off["hroll"] += 2.0 * sw * calm * _noise(N + 2, rng, fps, 0.15, 0.5)
        L.off["h"] += -0.012 * sw * calm * (1 + _noise(N + 2, rng, fps, 0.1, 0.3)) / 2
        # elbows drift on their own (never mirrored), and trail the chest's twist
        tw = _spring(a_twist * 0.30 * drag, 2.2, 0.4, fps, lim=14)
        for s, sg in (("Le", 1), ("Re", -1)):
            n1 = _noise(N + 2, rng, fps, 0.15, 0.5)
            L.offv[s][:, 1] += -0.018 * tw * sg + 0.12 * sw * calm * n1
            L.offv[s][:, 2] += 0.10 * sw * calm * _noise(N + 2, rng, fps, 0.15, 0.5)

        # ---- the free hand (one-handed fighters): trails the body, then catches up
        armed = sorted({d[1] for pp in getattr(pr, "props", []) for _, kind, d in pp.timeline
                        if kind == "hold" and d[0] == f.tag})
        L.hands = tuple(armed)
        if len(armed) == 1:
            s = "L" if armed[0] == "R" else "R"
            L.free_hand = s
            sg = 1 if s == "L" else -1
            ft = _spring(a_twist * 0.35 * drag, 1.9, 0.35, fps, lim=18)
            fp = _spring((a_tpitch * 0.3 + fwd_a * 10) * drag, 1.9, 0.35, fps, lim=14)
            gk = ch(s + "gk")
            loose = (1 - np.clip(gk, 0, 1)) * (1 - np.clip(np.abs(ch("twoh")), 0, 1)) * upright
            L.offv[s + "h"][:, 0] += 0.010 * ft * sg * loose
            L.offv[s + "h"][:, 1] += -0.012 * ft * loose
            L.offv[s + "h"][:, 2] += -0.010 * fp * loose

        # ---- pins: around every event the sword hands hold their choreographed world position
        lock = np.zeros(N + 2)
        for e in pr.events:
            t = int(e["frame"])
            hs = int(e.get("hs", 0) or 0)
            for tt in range(t - 14, t + hs + 9):
                if 0 <= tt <= N + 1:
                    if t - 7 <= tt <= t + hs + 2:
                        w = 1.0
                    elif tt < t - 7:
                        w = (tt - (t - 14)) / 7
                    else:
                        w = 1 - (tt - (t + hs + 2)) / 7
                    lock[tt] = max(lock[tt], clamp(w, 0, 1))
        L.lock = lock
        for w, ch_ in getattr(L, "extra", []):                # the hand-placed overlays go on last
            for k, v in ch_.items():
                if k in L.off:
                    L.off[k] += w * float(v)
        f.life = L
        n_lock = int((lock > 0.99).sum())
        print(f"life {f.tag}: drag {drag} sway {sw} breath {prof['breath']}s; "
              f"chest lag up to {np.abs(L.off['ctw']).max():.1f} deg, head up to {np.abs(L.off['hpitch']).max():.1f} "
              f"deg, hips dip up to {-L.off['h'].min():.3f}; effort peak {eff.max():.2f}; "
              f"hands pinned on {n_lock} frames")
