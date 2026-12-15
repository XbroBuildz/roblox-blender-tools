"""
Motion clips: real motion (mocap / dance files) retargeted onto any R15 character as pose channels,
so it mixes freely with hand-keyed moves.

A clip is a JSON dump of a source skeleton (see tools/dump_motion.py): per frame the world positions of
shoulders / elbows / hands / hips / knees / ankles and the rotations of the pelvis, chest and head.

    clip = MotionClip(pr.path("default_dance_motion.json"))
    end = clip.apply(G, t0, yaw=DY, x=..., y=..., first=41)
"""
import json
import math

from mathutils import Matrix, Vector

from .core import GUARD

_Z180 = Matrix.Rotation(math.pi, 3, "Z")              # source motions face -Y; our characters face +Y


def _cv(v):
    return _Z180 @ Vector(v)


def _eul(m):
    e = m.to_euler("XYZ")
    return math.degrees(e.x), math.degrees(e.y), math.degrees(e.z)


class MotionClip:
    def __init__(self, path):
        self.data = d = json.load(open(path, encoding="utf-8"))
        self.frames = d["frames"]
        self.fps = d.get("fps", 30)
        rp = d["restpos"]
        self.rest = {k: Matrix(v) for k, v in d["rest"].items()}
        self.arm = {s: (Vector(rp["el" + s]) - Vector(rp["sh" + s])).length
                    + (Vector(rp["mid" + s]) - Vector(rp["el" + s])).length for s in "LR"}
        self.leg = {s: (Vector(rp["kn" + s]) - Vector(rp["hip" + s])).length
                    + (Vector(rp["an" + s]) - Vector(rp["kn" + s])).length for s in "LR"}

    def _delta(self, fr, k):
        d = Matrix(fr["R" + k]) @ self.rest[k].inverted()
        return _Z180 @ d @ _Z180.transposed()

    def pose(self, i, f):
        """Sample i of the clip -> pose channels for character f (feet kept on the floor)."""
        fr = self.frames[i]
        Rp, Rc, Rh = self._delta(fr, "P"), self._delta(fr, "C"), self._delta(fr, "H")
        ex, ey, ez = _eul(Rp)
        cx, cy, cz = _eul(Rp.inverted() @ Rc)
        hx, hy, hz = _eul(Rc.inverted() @ Rh)
        ch = dict(lean=-ex, roll=ey, ptw=ez, clean=-cx, croll=cy, ctw=cz, hpitch=-hx, hroll=hy, hyaw=hz, look=0,
                  free=1.0, air=0.0, fz=0.0, Lwk=0.0, Rwk=0.0)
        Rci, Rpi = Rc.inverted(), Rp.inverted()
        zmin = 1e9
        for s in "LR":
            sh, el, mid = Vector(fr["sh" + s]), Vector(fr["el" + s]), Vector(fr["mid" + s])
            ch[s + "h"] = Rci @ _cv(mid - sh) / self.arm[s]
            e_ = Rci @ _cv(el - (sh + mid) * 0.5)
            ch[s + "e"] = e_.normalized() if e_.length > 1e-4 else GUARD[s + "e"]
            k_ = Rpi @ _cv(Vector(fr["an" + s]) - Vector(fr["hip" + s])) / self.leg[s]
            ch[s + "k"] = k_
            zmin = min(zmin, (Rp @ f.o_hip[s]).z + (Rp @ (k_ * f.LEG)).z)
        ch["h"] = (f.footh - zmin) / f.pelH          # the lower foot stands on the floor (tiptoes would float)
        return ch

    def apply(self, f, t0, yaw, x, y, first=0, last=None, fps=60):
        """Key the clip onto f from frame t0 (scene at `fps`), samples first..last. Returns the last frame."""
        last = len(self.frames) - 1 if last is None else last
        step = int(round(fps / self.fps))
        for i in range(first, last + 1):
            f.K(t0 + (i - first) * step, "io" if i == first else "lin", yaw=yaw, x=x, y=y, **self.pose(i, f))
        return t0 + (last - first) * step
