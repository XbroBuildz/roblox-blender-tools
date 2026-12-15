"""
Build a choreographed boxing fight on the ring scene: retargeted mocap, beat-synced hits,
jelly follow-through, squash & stretch on impacts, camera cuts with shake, hit sounds.

  blender -b boxing_ring.blend -P fight_build.py -- <variant: A|B> <out.blend> <out_audio.wav>

Variant A: FighterA (red corner) wins by knockout.  Variant B lives in fight_variants.py.
"""

import math
import os
import random
import sys
import wave

import bpy
import numpy as np
from mathutils import Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fight_lib import ORDER, load_clip, react_frame, retarget, strike_frames  # noqa: E402
from fight_variants import VARIANTS  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:]
VARIANT, OUT, OUT_WAV = argv[0], argv[1], argv[2]
MOCAP = os.path.join(os.path.dirname(os.path.abspath(bpy.data.filepath)), "mocap")
MUSIC = os.path.join(os.path.dirname(os.path.abspath(bpy.data.filepath)), "fight_music.wav")

scene = bpy.context.scene
FPS = 60
FRAMES = 1800
BEAT = FPS * 60 / 128                       # 28.125 frames
TOP = scene["ring_top"]
random.seed(3)
scene.render.fps = FPS
scene.frame_start, scene.frame_end = 1, FRAMES

RIGS = [bpy.data.objects[n] for n in scene["rig_order"]]
NAMES = {"G": RIGS[0], "P": RIGS[1]}         # G = fighter_a (red, -X), P = fighter_b (blue, +X)
SIDE = {"G": -1, "P": 1}


def beat(k):
    return int(round(k * BEAT)) + 1


def clip(name):
    path = os.path.join(MOCAP, name + ".fbx")
    if not os.path.isfile(path):
        path = os.path.join(MOCAP, "capoeira", name + ".fbx")
    return load_clip(path)


# ------------------------------------------------------------ per-fighter retarget cache
_rt = {}


def rt(f, name):
    key = (f, name)
    if key not in _rt:
        rig = NAMES[f]
        facing = Vector((-SIDE[f], 0, 0))                      # face the opponent
        _rt[key] = retarget(clip(name), rig, facing=facing)
    return _rt[key]


def guard_frame(c):
    """Frame (first 60 %) where the hands are highest relative to the chest: a block's peak."""
    best, at = -9.0, 0
    for i, fr in enumerate(c["frames"][: int(len(c["frames"]) * 0.6)]):
        chest = fr["Spine2"].translation.z
        h = (fr["LeftHand"].translation.z + fr["RightHand"].translation.z) / 2 - chest
        if h > best:
            best, at = h, i
    return at


def striking_side(c, i):
    fr = c["frames"][i]
    chest = fr["Spine2"].translation
    best, side = -9.0, "Right"
    for s, n in (("Left", "LeftHand"), ("Right", "RightHand"), ("LeftLeg", "LeftToeBase"), ("RightLeg", "RightToeBase")):
        d = (fr[n].translation - chest).dot(c["fwd"])
        if d > best:
            best, side = d, s
    return side


# ------------------------------------------------------------ timeline
class Track:
    def __init__(self, f):
        self.f = f
        self.segs = []          # dicts: name, start, cin, cout, blend, loop

    def add(self, name, start, cin=0, cout=None, blend=10, loop=False, travel=1.0):
        """travel scales the clip's own horizontal hip movement (0 = on the spot)."""
        n = len(clip(name)["frames"])
        self.segs.append({"name": name, "start": int(start), "cin": cin, "cout": (cout if cout is not None else n - 1),
                          "blend": blend, "loop": loop, "travel": travel})


tracks = {"G": Track("G"), "P": Track("P")}
events = []          # (frame, kind) for sounds and squash
moves = {"G": [], "P": []}      # (frame, dx) object X offsets (stepping in / knocked back)
spec = VARIANTS[VARIANT]


def idle(f, start, name="Bouncing Fight Idle", blend=14):
    tracks[f].add(name, start, blend=blend, loop=True)


def attack(f, name, impact, which=-1, react=None, react_name=None, block=False, cut_after=40):
    """f throws `name`; its strike `which` lands at frame `impact`. The other fighter reacts."""
    c = clip(name)
    hits = strike_frames(c) or [len(c["frames"]) // 2]
    k = hits[which]
    start = impact - k
    tracks[f].add(name, start, 0, min(len(c["frames"]) - 1, hits[-1] + cut_after), blend=8, travel=0.0)
    side = striking_side(c, k)
    o = "P" if f == "G" else "G"
    if react_name:
        rc = clip(react_name)
        rk = guard_frame(rc) if block else react_frame(rc, limit=40 if react in ("ko",) else None)
        rout = len(rc["frames"]) - 1 if react in ("ko",) else min(len(rc["frames"]) - 1, rk + (40 if block else 70))
        tracks[o].add(react_name, impact - rk, 0, rout, blend=6,
                      travel=0.25 if react_name == "Dying" else 0.0 if react not in ("ko", "big") else 1.0)
    events.append({"frame": impact, "kind": "block" if block else react or "face", "attacker": f,
                   "side": side, "clip": name, "strike": k})
    return impact


spec(beat, idle, attack, tracks, events, moves)

# knockout: when does the body hit the canvas? (lowest hips in the KO clip)
for e in events:
    if e["kind"] == "ko":
        d = "P" if e["attacker"] == "G" else "G"
        seg = next(s for s in tracks[d].segs if s["start"] <= e["frame"] and s["name"] in ("Knocked Out", "Dying"))
        fr = clip(seg["name"])["frames"]
        low = min(range(len(fr)), key=lambda i: fr[i]["Hips"].translation.z)
        e["fall"] = seg["start"] + low

# ------------------------------------------------------------ evaluate tracks -> per-frame pose
def compose(f):
    segs = sorted(tracks[f].segs, key=lambda s: s["start"])
    data = {s["name"]: rt(f, s["name"]) for s in segs}
    q_out = {b: [None] * (FRAMES + 1) for b in ORDER}
    l_out = [Vector()] * (FRAMES + 1)
    offsets = []
    prev_loc = Vector()
    for t in range(1, FRAMES + 1):
        pose_q, pose_l = None, None
        for si, s in enumerate(segs):
            if s["start"] > t:
                break
            nxt = segs[si + 1]["start"] + segs[si + 1]["blend"] if si + 1 < len(segs) else FRAMES + 1
            if t > nxt:
                continue
            span = max(1, s["cout"] - s["cin"])
            li = t - s["start"]
            i = s["cin"] + (li % span if s["loop"] else min(li, span))
            qd, ld = data[s["name"]]
            if len(offsets) <= si:
                base = (pose_l if pose_l is not None else prev_loc)
                # every move starts from the fighter's own mark (stepping is done on the object), so
                # the small hip shifts inside each clip never pile up into drift
                offsets.append(Vector())
            w = 1.0 if pose_q is None else min(1.0, (li + 1) / max(1, s["blend"]))
            q = {b: qd[b][i] for b in ORDER}
            l = ld[i] + offsets[si]
            if s["travel"] != 1.0:                 # LowerTorso local X/Z are horizontal, Y is height
                l = Vector((l.x * s["travel"], l.y, l.z * s["travel"]))
            if pose_q is None:
                pose_q, pose_l = q, l
            else:
                pose_q = {b: pose_q[b].slerp(q[b], w) for b in ORDER}
                pose_l = pose_l.lerp(l, w)
        if pose_q is None:
            continue
        for b in ORDER:
            q_out[b][t] = pose_q[b]
        l_out[t] = pose_l
        prev_loc = pose_l
    for b in ORDER:
        first = next(q for q in q_out[b][1:] if q is not None)
        for t in range(1, FRAMES + 1):
            if q_out[b][t] is None:
                q_out[b][t] = first
    return q_out, l_out


# ------------------------------------------------------------ jelly: damped springs on every joint
SPRING = {   # bone: (frequency Hz, damping ratio)   lower freq / damping = more wobble
    "UpperTorso": (3.2, 0.42), "Head": (2.6, 0.36),
    "LeftUpperArm": (4.5, 0.5), "RightUpperArm": (4.5, 0.5),
    "LeftLowerArm": (4.0, 0.45), "RightLowerArm": (4.0, 0.45),
    "LeftHand": (3.0, 0.4), "RightHand": (3.0, 0.4),
    "LeftUpperLeg": (7.0, 0.8), "RightUpperLeg": (7.0, 0.8),
    "LeftLowerLeg": (7.0, 0.8), "RightLowerLeg": (7.0, 0.8),
}


def jelly(q_track, freq, zeta):
    dt = 1 / FPS
    w0 = 2 * math.pi * freq
    cur = q_track[1].copy()
    vel = Vector()
    out = [None, cur.copy()]
    for t in range(2, len(q_track)):
        tgt = q_track[t]
        if tgt.dot(cur) < 0:
            tgt = -tgt
        err = (tgt @ cur.inverted()).to_axis_angle()
        e = err[0] * err[1]
        vel += (e * w0 * w0 - vel * (2 * zeta * w0)) * dt
        ang = vel.length * dt
        if ang > 1e-8:
            cur = Quaternion(vel.normalized(), ang) @ cur
        cur.normalize()
        out.append(cur.copy())
    return out


# ------------------------------------------------------------ write animation onto the rigs
def write_action(f, q, l, scale_keys):
    rig = NAMES[f]
    rig.animation_data_create()
    act = bpy.data.actions.new(f"Fight{VARIANT}_{f}")
    rig.animation_data.action = act
    for b in ORDER:
        rig.pose.bones[b].rotation_mode = "QUATERNION"
    frames = np.arange(1, FRAMES + 1, dtype=np.float32)

    def curve(path, idx, values, group):
        fc = act.fcurves.new(path, index=idx, action_group=group)
        fc.keyframe_points.add(len(values))
        co = np.empty(len(values) * 2, dtype=np.float32)
        co[0::2] = frames[: len(values)]
        co[1::2] = values
        fc.keyframe_points.foreach_set("co", co)
        fc.keyframe_points.foreach_set("interpolation", [2] * len(values))   # LINEAR
        fc.update()

    for b in ORDER:
        arr = np.array([[x.w, x.x, x.y, x.z] for x in q[b][1:]], dtype=np.float32)
        for k in range(4):
            curve(f'pose.bones["{b}"].rotation_quaternion', k, arr[:, k], b)
    larr = np.array([[v.x, v.y, v.z] for v in l[1:]], dtype=np.float32)
    for k in range(3):
        curve('pose.bones["LowerTorso"].location', k, larr[:, k], "LowerTorso")
    for b, vals in scale_keys.items():
        for k in range(3):
            curve(f'pose.bones["{b}"].scale', k, vals[:, k], b)


def squash_curves():
    """Per fighter: squash/stretch scale per frame for UpperTorso, Head and striking arms."""
    keys = {f: {} for f in NAMES}

    def bump(f, bone, frame, axis_len, amount, length=22):
        arr = keys[f].setdefault(bone, np.ones((FRAMES, 3), dtype=np.float32))
        for d in range(-3, length):
            t = frame + d - 1
            if not 0 <= t < FRAMES:
                continue
            x = (d + 3) / FPS
            s = amount * math.exp(-x * 9) * math.cos(x * 34)            # wobble that settles
            if d < 0:
                s = amount * (d + 3) / 3 * 0.6                           # quick build-up into the hit
            arr[t, axis_len] *= 1 - s
            for ax in (0, 2) if axis_len == 1 else (1,):
                arr[t, ax] *= 1 + s * 0.6

    for e in events:
        a = e["attacker"]
        d = "P" if a == "G" else "G"
        big = 1.0 if e["kind"] in ("ko", "big") else 0.7 if e["kind"] != "block" else 0.35
        if e["kind"] != "miss":
            bump(d, "UpperTorso", e["frame"], 1, 0.16 * big)
            bump(d, "Head", e["frame"], 1, 0.2 * big)
        if e["side"] in ("Left", "Right"):
            bump(a, f"{e['side']}LowerArm", e["frame"], 1, -0.18, length=12)      # punching arm stretches
        bump(a, "UpperTorso", e["frame"], 1, 0.06)
    return keys


# ------------------------------------------------------------ fighters' positions on the canvas
def make_orbit():
    """An empty both fighters ride on: it turns (they circle each other) and drifts around the ring
    in the gaps between exchanges, and holds still while punches land."""
    orbit = bpy.data.objects.new("RingOrbit", None)
    scene.collection.objects.link(orbit)
    for rig in NAMES.values():
        rig.parent = orbit
    rng = random.Random(11 if VARIANT == "A" else 23)
    hits = sorted(e["frame"] for e in events)
    ang, cen, sign = 0.0, Vector((0, 0, 0)), 1 if VARIANT == "A" else -1

    def key(fr):
        orbit.rotation_euler.z = math.radians(ang)
        orbit.location = cen
        orbit.keyframe_insert("rotation_euler", index=2, frame=fr)
        orbit.keyframe_insert("location", frame=fr)

    key(1)
    ang += 40 * sign                                  # opening: they circle in from their corners
    cen = Vector((rng.uniform(-2, 2), rng.uniform(-2, 2), 0))
    key(hits[0] - 40)
    for a, b in zip(hits, hits[1:]):
        t0, t1 = a + 48, b - 40
        if t1 - t0 < 16:
            continue
        key(t0)
        sign = -sign if rng.random() < 0.45 else sign
        ang += sign * rng.uniform(28, 58)
        step = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), 0)) * 3.8
        cen = cen + step
        if cen.length > 6.0:                          # stay away from the ropes
            cen = cen.normalized() * 6.0
        key(t1)
    for fc in orbit.animation_data.action.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"
            kp.easing = "EASE_IN_OUT"
    return orbit


def place_fighters():
    make_orbit()
    for f, rig in NAMES.items():
        rig.animation_data_create()
    for f, rig in NAMES.items():
        base = rig.location.copy()
        pts = sorted(moves[f])
        xs = [(1, 0.0)] + pts
        for fr, dx in xs:
            rig.location.x = base.x + dx
            rig.keyframe_insert("location", index=0, frame=fr)
        rig.location = base
        act = rig.animation_data.action
        for fc in act.fcurves:
            if fc.data_path == "location":
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER"
                    kp.handle_left_type = kp.handle_right_type = "AUTO_CLAMPED"
        rig["obj_action"] = act.name


q_all, l_all = {}, {}
for f in NAMES:
    q, l = compose(f)
    for b, (fq, z) in SPRING.items():
        q[b] = jelly(q[b], fq, z)
    q_all[f], l_all[f] = q, l
sq = squash_curves()
place_fighters()
obj_actions = {f: NAMES[f].animation_data.action for f in NAMES}
for f in NAMES:
    write_action(f, q_all[f], l_all[f], sq[f])
    # merge the object-level location curves into the same action
    oa = obj_actions[f]
    act = NAMES[f].animation_data.action
    for fc in oa.fcurves:
        nf = act.fcurves.new(fc.data_path, index=fc.array_index, action_group="Object")
        for kp in fc.keyframe_points:
            nk = nf.keyframe_points.insert(kp.co.x, kp.co.y)
            nk.interpolation = "BEZIER"
            nk.handle_left_type = nk.handle_right_type = "AUTO_CLAMPED"
    bpy.data.actions.remove(oa)
print(f"fight {VARIANT}: {len(events)} hits, segments G={len(tracks['G'].segs)} P={len(tracks['P'].segs)}")

# ------------------------------------------------------------ cameras: cuts on the beat, shake on hits
cams_col = bpy.data.collections.new("FightCameras")
scene.collection.children.link(cams_col)


def hips_world(f, t):
    scene.frame_set(t)
    rig = NAMES[f]
    return rig.matrix_world @ rig.pose.bones["LowerTorso"].head


aim = bpy.data.objects.new("FightCenter", None)
cams_col.objects.link(aim)
shake = bpy.data.objects.new("AimShake", None)
cams_col.objects.link(shake)
shake.parent = aim
track_pts = {}
for t in range(1, FRAMES + 1, 6):
    g, p = hips_world("G", t), hips_world("P", t)
    track_pts[t] = (g, p)
    aim.location = ((g + p) / 2) + Vector((0, 0, 1.4))
    aim.keyframe_insert("location", frame=t)
for e in events:
    amp = 0.16 if e["kind"] in ("ko", "big") else 0.0 if e["kind"] == "miss" else 0.09 if e["kind"] != "block" else 0.04
    for d, m in ((0, 0), (1, 1), (3, -0.7), (6, 0.4), (10, -0.15), (16, 0)):
        shake.location = Vector((random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(-1, 1))) * amp * m
        shake.keyframe_insert("location", frame=e["frame"] + d)


def fighter_at(f, t):
    near = min(track_pts, key=lambda k: abs(k - t))
    return track_pts[near][0 if f == "G" else 1]


def make_cam(name, lens, target, loc0, loc1, t0, t1, fstop=2.8):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.dof.use_dof = True
    cd.dof.focus_object = target
    cd.dof.aperture_fstop = fstop
    cam = bpy.data.objects.new(name, cd)
    cams_col.objects.link(cam)
    c = cam.constraints.new("TRACK_TO")
    c.target = target
    c.track_axis = "TRACK_NEGATIVE_Z"
    c.up_axis = "UP_Y"
    for fr, loc in ((t0, loc0), (t1, loc1)):
        cam.location = loc
        cam.keyframe_insert("location", frame=fr)
    m = scene.timeline_markers.new(name, frame=t0)
    m.camera = cam
    return cam


def focus_on(f, name):
    e = bpy.data.objects.new(name, None)
    cams_col.objects.link(e)
    e.parent = NAMES[f]
    e.parent_type = "BONE"
    e.parent_bone = "UpperTorso"
    return e


fG, fP = focus_on("G", "FocusG"), focus_on("P", "FocusP")
scene.timeline_markers.clear()
for i, (t0, t1, kind) in enumerate(spec.shots(beat)):
    g, p = fighter_at("G", t0), fighter_at("P", t0)
    u = Vector((p.x - g.x, p.y - g.y, 0)).normalized()
    v = Vector((0, 0, 1)).cross(u)
    c = Vector(((g.x + p.x) / 2, (g.y + p.y) / 2, TOP))

    def W(base, du, dv, dz):
        return base + u * du + v * dv + Vector((0, 0, dz))

    if kind == "wide":
        make_cam(f"Cam{i}_wide", 22, shake, W(c, -19, -19, 12), W(c, -15, -15.5, 9), t0, t1, 5.6)
    elif kind == "side":
        make_cam(f"Cam{i}_side", 28, shake, W(c, -1.0, -12.4, 4.0), W(c, 1.0, -12.0, 3.6), t0, t1, 4.0)
    elif kind == "side_far":
        make_cam(f"Cam{i}_side", 28, shake, W(c, 1.0, 12.4, 4.4), W(c, -1.0, 12.0, 3.8), t0, t1, 4.0)
    elif kind == "ots_G":       # behind FighterA's shoulder, looking at fighter_b
        make_cam(f"Cam{i}_otsG", 32, fP, W(g, -8.0, -5.6, 4.6), W(g, -7.2, -5.0, 4.2), t0, t1, 3.2)
    elif kind == "ots_P":
        make_cam(f"Cam{i}_otsP", 32, fG, W(p, 8.0, 5.6, 4.6), W(p, 7.2, 5.0, 4.2), t0, t1, 3.2)
    elif kind == "low":
        make_cam(f"Cam{i}_low", 24, shake, W(c, -3.0, -11.8, 1.4), W(c, 2.0, -11.4, 1.6), t0, t1, 4.0)
    elif kind == "ko":
        make_cam(f"Cam{i}_ko", 24, fP, W(c, 0.5, -11.6, 1.3), W(c, 3.0, -10.6, 1.1), t0, t1, 4.0)
    elif kind == "ko_G":
        make_cam(f"Cam{i}_koG", 24, fG, W(c, -0.5, 11.6, 1.3), W(c, -3.0, 10.6, 1.1), t0, t1, 4.0)
    elif kind == "hero_G":
        make_cam(f"Cam{i}_heroG", 28, fG, W(g, -1.0, -8.5, 1.0), W(g, -4.0, -7.0, 1.2), t0, t1, 2.8)
    elif kind == "hero_P":
        make_cam(f"Cam{i}_heroP", 28, fP, W(p, 1.0, 8.5, 1.0), W(p, 4.0, 7.0, 1.2), t0, t1, 2.8)
for o in cams_col.objects:
    if o.type == "CAMERA" and o.animation_data:
        for fc in o.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"
                kp.easing = "EASE_IN_OUT"
scene.camera = next(o for o in cams_col.objects if o.type == "CAMERA")

# ------------------------------------------------------------ lighting tweaks: softbox over the ring, gentle rims
lc = bpy.data.collections.get("Lights")
sb = bpy.data.lights.new("RingSoftbox", "AREA")
sb.shape = "RECTANGLE"
sb.size, sb.size_y = 7, 7
sb.energy = 2600
sb.color = (1.0, 0.9, 0.78)
sbo = bpy.data.objects.new("RingSoftbox", sb)
sbo.location = (0, 0, TOP + 12.5)
lc.objects.link(sbo)
for nm, x, col in (("RimRed", -1, (1.0, 0.75, 0.6)), ("RimBlue", 1, (0.65, 0.78, 1.0))):
    rd = bpy.data.lights.new(nm, "AREA")
    rd.size = 4
    rd.energy = 380
    rd.color = col
    ro = bpy.data.objects.new(nm, rd)
    ro.location = (x * 11, x * -8, TOP + 7)
    ro.rotation_euler = (Vector((0, 0, TOP + 3)) - ro.location).to_track_quat("-Z", "Y").to_euler()
    lc.objects.link(ro)
# soft key lights from both camera sides (like big bounce boards), so dark outfits still read
for nm, y in (("KeyFront", -1), ("KeyBack", 1)):
    kd = bpy.data.lights.new(nm, "AREA")
    kd.shape = "RECTANGLE"
    kd.size, kd.size_y = 10, 5
    kd.energy = 1500 if y < 0 else 700
    kd.color = (1.0, 0.93, 0.85)
    ko = bpy.data.objects.new(nm, kd)
    ko.location = (0, y * 15, TOP + 7.5)
    ko.rotation_euler = (Vector((0, 0, TOP + 3)) - ko.location).to_track_quat("-Z", "Y").to_euler()
    lc.objects.link(ko)
for o in bpy.data.objects:
    if o.type == "LIGHT" and o.name.startswith("Pendant"):
        o.data.energy *= 1.35
scene.view_settings.exposure = 0.6
scene.render.use_motion_blur = True
scene.render.motion_blur_shutter = 0.5
scene.render.resolution_x, scene.render.resolution_y = 1280, 720
scene.eevee.taa_render_samples = 16

# ------------------------------------------------------------ sound: music + hit sounds
SR = 44100
rng = np.random.default_rng(5)


def tt(sec):
    return np.arange(int(SR * sec)) / SR


def thump(f0, dec, sec=0.4):
    t = tt(sec)
    return np.sin(2 * np.pi * np.cumsum(f0 + f0 * 1.5 * np.exp(-t * 40)) / SR) * np.exp(-t * dec)


def noise_burst(sec, dec, hp=True):
    n = rng.normal(size=int(SR * sec))
    if hp:
        n = np.diff(np.concatenate([[0], n]))
    return n * np.exp(-tt(sec) * dec)


def whoosh(sec=0.22):
    n = rng.normal(size=int(SR * sec))
    k = np.ones(25) / 25
    n = np.convolve(n, k, "same")
    env = np.sin(np.linspace(0, np.pi, len(n))) ** 2
    return n * env


def layer(*parts):
    """Sum sounds of different lengths."""
    n = max(len(x) for x, _ in parts)
    out = np.zeros(n)
    for x, g in parts:
        out[: len(x)] += x * g
    return out


SFX = {
    "face": lambda: layer((thump(95, 14), 0.9), (noise_burst(0.12, 45), 0.55)),
    "body": lambda: layer((thump(60, 10, 0.5), 1.0), (noise_burst(0.1, 50, hp=False), 0.35)),
    "block": lambda: layer((thump(140, 22, 0.25), 0.55), (noise_burst(0.06, 70), 0.3)),
    "big": lambda: layer((thump(55, 7, 0.7), 1.1), (noise_burst(0.16, 30), 0.6)),
    "ko": lambda: layer((thump(50, 5, 0.9), 1.2), (noise_burst(0.2, 22), 0.7)),
    "fall": lambda: layer((thump(42, 6, 0.8), 1.0), (noise_burst(0.3, 14, hp=False), 0.4)),
}
with wave.open(MUSIC) as w:
    music = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, 2).astype(np.float32) / 32768
n_total = int(SR * FRAMES / FPS)
mix = np.zeros((n_total, 2), dtype=np.float32)
mix[: min(n_total, len(music))] += music[:n_total] * 0.85


def put(sig, sec, gain, pan=0.0):
    i = int(sec * SR)
    if i >= n_total:
        return
    sig = sig[: n_total - i] * gain
    mix[i:i + len(sig), 0] += sig * math.cos((pan + 1) * math.pi / 4)
    mix[i:i + len(sig), 1] += sig * math.sin((pan + 1) * math.pi / 4)


for e in events:
    sec = (e["frame"] - 1) / FPS
    pan = 0.3 if e["attacker"] == "G" else -0.3
    put(whoosh(), sec - 0.2, 0.3 if e["kind"] == "miss" else 0.18, pan)
    if e["kind"] != "miss":
        put(SFX.get(e["kind"], SFX["face"])(), sec, 0.5, pan)
    if e.get("fall"):
        put(SFX["fall"](), (e["fall"] - 1) / FPS, 0.55, pan)
peak = np.abs(mix).max()
if peak > 0.95:
    mix *= 0.95 / peak
with wave.open(OUT_WAV, "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes((mix * 32767).astype("<i2").tobytes())
print("audio:", OUT_WAV)

scene.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=OUT)
print("Saved", OUT)
