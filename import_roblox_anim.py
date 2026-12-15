"""
Roblox -> Blender: load a Roblox R15 animation (a KeyframeSequence saved as .rbxmx,
e.g. from Moon Animator 2 or Studio's Animation Editor) onto an R15 rig in a .blend,
as a normal Blender action you can render, edit or reuse in animkit.

Usage:
  blender -b scene.blend -P import_roblox_anim.py -- ANIM.rbxmx [--rig R15_Rig]
          [--start 1] [--fps 60] [--action Name] [--loops 1] [--save out.blend]

This is the exact inverse of export_roblox_anim.py:
  * every Pose CFrame is the Motor6D Transform of that joint (child part relative to
    its parent part, about the joint pivot);
  * the Root joint (HumanoidRootPart -> LowerTorso) also carries body movement;
  * Roblox space (-Z forward, Y up) maps back to Blender (+Y forward, Z up).
Keyframes may be sparse (only some joints keyed, as Moon Animator and the Animation
Editor write them); each joint is interpolated between its own keys with the Pose's
EasingStyle/EasingDirection, which in Roblox apply to the segment *after* that pose.

Only .rbxmx (XML) is read. In Studio, right-click the KeyframeSequence ->
"Save to File..." and pick the .rbxmx type.
"""
import bpy, sys, os, math
import xml.etree.ElementTree as ET
from mathutils import Matrix, Vector, Quaternion

PARENTS = {
    "LowerTorso": "HumanoidRootPart",
    "UpperTorso": "LowerTorso",
    "Head": "UpperTorso",
    "LeftUpperArm": "UpperTorso", "LeftLowerArm": "LeftUpperArm", "LeftHand": "LeftLowerArm",
    "RightUpperArm": "UpperTorso", "RightLowerArm": "RightUpperArm", "RightHand": "RightLowerArm",
    "LeftUpperLeg": "LowerTorso", "LeftLowerLeg": "LeftUpperLeg", "LeftFoot": "LeftLowerLeg",
    "RightUpperLeg": "LowerTorso", "RightLowerLeg": "RightUpperLeg", "RightFoot": "RightLowerLeg",
}
PARTS = list(PARENTS)          # parent-first order

C = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))   # Blender -> Roblox
C_INV = C.inverted()

# Roblox enums: PoseEasingStyle / PoseEasingDirection
STYLE = {0: "Linear", 1: "Constant", 2: "Elastic", 3: "Cubic", 4: "Bounce", 5: "CubicV2"}
DIRECTION = {0: "In", 1: "Out", 2: "InOut"}


# ---------------------------------------------------------------- parsing
def _num(el, default=0.0):
    try:
        return float(el.text)
    except (TypeError, ValueError, AttributeError):
        return default


def _prop(props, tag, name):
    for el in props.findall(tag):
        if el.get("name") == name:
            return el
    return None


def _cframe(el):
    v = {c.tag: _num(c) for c in el}
    m = Matrix.Identity(4)
    for a in range(3):
        for b in range(3):
            m[a][b] = v.get(f"R{a}{b}", 1.0 if a == b else 0.0)
    m[0][3], m[1][3], m[2][3] = v.get("X", 0.0), v.get("Y", 0.0), v.get("Z", 0.0)
    return m


def read_sequences(path):
    """-> list of dicts {name, loop, keys: {part: [(time, Matrix, style, direction)]}, length}"""
    root = ET.parse(path).getroot()
    seqs = []
    for item in root.iter("Item"):
        if item.get("class") != "KeyframeSequence":
            continue
        props = item.find("Properties")
        name_el = _prop(props, "string", "Name")
        loop_el = _prop(props, "bool", "Loop")
        keys = {p: [] for p in PARTS}
        length = 0.0

        def walk_pose(pose, t):
            pp = pose.find("Properties")
            pname = _prop(pp, "string", "Name").text
            weight = _prop(pp, "float", "Weight")
            cf = _prop(pp, "CoordinateFrame", "CFrame")
            st = _prop(pp, "token", "EasingStyle")
            di = _prop(pp, "token", "EasingDirection")
            keyed = weight is None or _num(weight, 1.0) > 0.0
            if pname in keys and keyed and cf is not None:
                keys[pname].append((t, _cframe(cf),
                                    STYLE.get(int(_num(st, 0)), "Linear"),
                                    DIRECTION.get(int(_num(di, 0)), "In")))
            for child in pose.findall("Item"):
                if child.get("class") == "Pose":
                    walk_pose(child, t)

        for kf in item.findall("Item"):
            if kf.get("class") != "Keyframe":
                continue
            t = _num(_prop(kf.find("Properties"), "float", "Time"))
            length = max(length, t)
            for pose in kf.findall("Item"):
                if pose.get("class") == "Pose":
                    walk_pose(pose, t)
        for p in keys:
            keys[p].sort(key=lambda k: k[0])
        seqs.append({"name": name_el.text if name_el is not None else os.path.basename(path),
                     "loop": loop_el is not None and loop_el.text == "true",
                     "keys": keys, "length": length})
    return seqs


# ---------------------------------------------------------------- easing
def _bounce_out(u):
    n, d = 7.5625, 2.75
    if u < 1 / d:
        return n * u * u
    if u < 2 / d:
        u -= 1.5 / d
        return n * u * u + 0.75
    if u < 2.5 / d:
        u -= 2.25 / d
        return n * u * u + 0.9375
    u -= 2.625 / d
    return n * u * u + 0.984375


def _elastic_out(u):
    if u in (0.0, 1.0):
        return u
    return 2 ** (-10 * u) * math.sin((u * 10 - 0.75) * (2 * math.pi / 3)) + 1


def ease(u, style, direction):
    u = min(max(u, 0.0), 1.0)
    if style == "Constant":
        return 0.0 if u < 1.0 else 1.0
    if style == "Linear":
        return u
    out = {"Cubic": lambda x: 1 - (1 - x) ** 3, "CubicV2": lambda x: 1 - (1 - x) ** 3,
           "Bounce": _bounce_out, "Elastic": _elastic_out}[style]
    if style == "Cubic":
        # legacy Cubic has In/Out swapped in Roblox; CubicV2 is the corrected one
        direction = {"In": "Out", "Out": "In"}.get(direction, direction)
    if direction == "Out":
        return out(u)
    if direction == "In":
        return 1 - out(1 - u)
    return (1 - out(1 - 2 * u)) / 2 if u < 0.5 else (1 + out(2 * u - 1)) / 2


def sample(keys, t):
    """Roblox-space Transform of one joint at time t (None if the joint is never keyed)."""
    if not keys:
        return None
    if t <= keys[0][0]:
        return keys[0][1]
    if t >= keys[-1][0]:
        return keys[-1][1]
    for (t0, m0, st, di), (t1, m1, _, _) in zip(keys, keys[1:]):
        if t0 <= t <= t1:
            u = ease((t - t0) / (t1 - t0) if t1 > t0 else 1.0, st, di)
            q = m0.to_quaternion().slerp(m1.to_quaternion(), u)
            loc = m0.to_translation().lerp(m1.to_translation(), u)
            return Matrix.Translation(loc) @ q.to_matrix().to_4x4()
    return keys[-1][1]


# ---------------------------------------------------------------- apply to a rig
def apply(rig, seq, start=1, fps=None, action_name=None, loops=1):
    """Bake `seq` onto `rig` as a new action. Returns (first_frame, last_frame)."""
    scene = bpy.context.scene
    fps = fps or scene.render.fps / scene.render.fps_base
    missing = [p for p in PARTS if p not in rig.data.bones]
    if missing:
        raise SystemExit(f"{rig.name} is not an R15 rig (missing {', '.join(missing)})")
    rest = {b.name: b.matrix_local.copy() for b in rig.data.bones}
    pivot = {p: Matrix.Translation(rig.data.bones[p].head_local) for p in PARTS}

    if rig.animation_data is None:
        rig.animation_data_create()
    act = bpy.data.actions.new(action_name or seq["name"])
    rig.animation_data.action = act
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"

    length = max(seq["length"], 1e-6)
    n = int(round(length * fps * loops))
    order = [b for b in rig.data.bones]            # Blender keeps parents before children
    order.sort(key=lambda b: len(b.parent_recursive))
    curves = {}

    def fc(bone, path, i):
        k = (bone, path, i)
        if k not in curves:
            curves[k] = act.fcurves.new(f'pose.bones["{bone}"].{path}', index=i, action_group=bone)
        return curves[k]

    prev_q = {}
    for f in range(n + 1):
        t = f / fps
        if seq["loop"] or loops > 1:
            t = math.fmod(t, length) if f < n else length
        G = {"HumanoidRootPart": Matrix.Identity(4)}
        for p in PARTS:
            P = sample(seq["keys"][p], t)
            T = C_INV @ P @ C if P is not None else Matrix.Identity(4)
            if PARENTS[p] == "HumanoidRootPart":
                G[p] = pivot[p] @ T @ pivot[p].inverted()
            else:
                G[p] = G[PARENTS[p]] @ pivot[p] @ T @ pivot[p].inverted()
        # armature-space pose matrices, then matrix_basis from Blender's own parenting
        M = {}
        for b in order:
            name = b.name
            want = G[name] @ rest[name] if name in G and name != "HumanoidRootPart" else None
            par = b.parent
            if par is not None:
                inherited = M[par.name] @ rest[par.name].inverted() @ rest[name]
            else:
                inherited = rest[name]
            if want is None:
                M[name] = inherited
                continue
            M[name] = want
            basis = inherited.inverted() @ want
            loc, q, _ = basis.decompose()
            if name in prev_q and prev_q[name].dot(q) < 0:   # keep quaternions continuous
                q.negate()
            prev_q[name] = q
            frame = start + f
            for i in range(4):
                fc(name, "rotation_quaternion", i).keyframe_points.insert(frame, q[i], options={"FAST"})
            if loc.length > 1e-5 or (name, "location", 0) in curves:
                for i in range(3):
                    fc(name, "location", i).keyframe_points.insert(frame, loc[i], options={"FAST"})
    for c in curves.values():
        for kp in c.keyframe_points:
            kp.interpolation = "LINEAR"
        c.update()
    return start, start + n


# ---------------------------------------------------------------- CLI
if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if not argv:
        raise SystemExit("usage: blender -b scene.blend -P import_roblox_anim.py -- ANIM.rbxmx "
                         "[--rig R15_Rig] [--start 1] [--fps 60] [--action Name] [--loops 1] [--save out.blend]")
    path = os.path.abspath(argv[0])
    opts = {"--rig": None, "--start": "1", "--fps": None, "--action": None, "--loops": "1", "--save": None}
    i = 1
    while i < len(argv):
        if argv[i] in opts:
            opts[argv[i]] = argv[i + 1]
            i += 2
        else:
            i += 1
    if not path.lower().endswith(".rbxmx"):
        raise SystemExit("Only .rbxmx (XML) files can be read. In Studio: right-click the "
                         "KeyframeSequence -> Save to File... and choose .rbxmx.")
    seqs = read_sequences(path)
    if not seqs:
        raise SystemExit("no KeyframeSequence found in " + path)
    if opts["--rig"]:
        rig = bpy.data.objects[opts["--rig"]]
    else:
        rig = next(o for o in bpy.data.objects
                   if o.type == "ARMATURE" and all(p in o.data.bones for p in PARTS))
    seq = seqs[0]
    keyed = sum(1 for p in PARTS if seq["keys"][p])
    f0, f1 = apply(rig, seq, int(opts["--start"]), float(opts["--fps"]) if opts["--fps"] else None,
                   opts["--action"], int(opts["--loops"]))
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = f0, max(sc.frame_end, f1) if opts["--save"] is None else f1
    print(f"IMPORTED {seq['name']} onto {rig.name}: {seq['length']:.2f} s, {keyed}/15 joints keyed, "
          f"frames {f0}-{f1}, loop={seq['loop']}")
    if opts["--save"]:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(opts["--save"]))
        print("SAVED", opts["--save"])
