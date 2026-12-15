"""
Mixamo -> Roblox R15 retargeting and fight helpers (used by the fight scripts).

load_clip(path)          import a Mixamo FBX, sample its bones per frame, remove it again
retarget(clip, rig)      per-frame R15 pose (bone quaternions + hip offset) for one fighter
strike_frames(clip)      frames where a punch/kick reaches full extension
react_frame(clip)        frame where a hit reaction snaps hardest

Torso, legs, feet and head copy how far the Mixamo bone turned away from its rest pose.
Arms and hands aim along the Mixamo limb direction (Mixamo rests in a T-pose; R15 rests arms-down).
"""

import bpy
from mathutils import Matrix, Quaternion, Vector

P = "mixamorig:"
DELTA = {
    "LowerTorso": "Hips", "UpperTorso": "Spine2", "Head": "Head",
    "LeftUpperLeg": "LeftUpLeg", "LeftLowerLeg": "LeftLeg", "LeftFoot": "LeftFoot",
    "RightUpperLeg": "RightUpLeg", "RightLowerLeg": "RightLeg", "RightFoot": "RightFoot",
}
DIRECT = {
    "LeftUpperArm": ("LeftArm", "LeftForeArm"), "LeftLowerArm": ("LeftForeArm", "LeftHand"),
    "LeftHand": ("LeftHand", "LeftHandMiddle1"),
    "RightUpperArm": ("RightArm", "RightForeArm"), "RightLowerArm": ("RightForeArm", "RightHand"),
    "RightHand": ("RightHand", "RightHandMiddle1"),
}
ORDER = ["LowerTorso", "UpperTorso", "Head",
         "LeftUpperArm", "LeftLowerArm", "LeftHand", "RightUpperArm", "RightLowerArm", "RightHand",
         "LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "RightUpperLeg", "RightLowerLeg", "RightFoot"]
NEEDED = sorted(set(DELTA.values()) | {n for pair in DIRECT.values() for n in pair}
                | {"LeftToeBase", "RightToeBase"})

_cache = {}


def _forward(left, right):
    """Facing direction from the left and right hip positions (horizontal, unit)."""
    v = left - right
    v.z = 0
    return v.normalized().cross(Vector((0, 0, 1)))     # (left - right) x up = forward


def load_clip(path):
    if path in _cache:
        return _cache[path]
    scene = bpy.context.scene
    before = set(bpy.data.objects)
    acts_before = set(bpy.data.actions)
    bpy.ops.import_scene.fbx(filepath=path, use_anim=True)
    new = [o for o in bpy.data.objects if o not in before]
    src = next(o for o in new if o.type == "ARMATURE")
    act = src.animation_data.action
    a, b = (int(round(x)) for x in act.frame_range)
    rest = {n: (src.matrix_world @ src.data.bones[P + n].matrix_local).copy() for n in NEEDED}
    frames = []
    keep = scene.frame_current
    for f in range(a, b + 1):
        scene.frame_set(f)
        frames.append({n: (src.matrix_world @ src.pose.bones[P + n].matrix).copy() for n in NEEDED})
    scene.frame_set(keep)
    for o in new:
        data = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if isinstance(data, bpy.types.Armature):
            bpy.data.armatures.remove(data)
    for ac in set(bpy.data.actions) - acts_before:
        bpy.data.actions.remove(ac)
    clip = {
        "name": path.replace("\\", "/").split("/")[-1][:-4],
        "rest": rest, "frames": frames,
        "fwd": _forward(rest["LeftUpLeg"].translation, rest["RightUpLeg"].translation),
        "hip_h": rest["Hips"].translation.z - min(rest["LeftFoot"].translation.z, rest["RightFoot"].translation.z),
    }
    _cache[path] = clip
    return clip


def rig_info(rig):
    mw = rig.matrix_world
    bones = rig.data.bones
    lh = mw @ bones["LeftUpperLeg"].head_local
    rh = mw @ bones["RightUpperLeg"].head_local
    hip = mw @ bones["LowerTorso"].head_local
    ankle = min((mw @ bones["LeftFoot"].head_local).z, (mw @ bones["RightFoot"].head_local).z)
    return {"fwd": _forward(lh, rh), "hip_h": hip.z - ankle}


def retarget(clip, rig, facing=None):
    """Returns (quats, locs): quats[bone] = [Quaternion per frame] (pose basis), locs = [LowerTorso basis loc]."""
    bones = rig.data.bones
    mw3 = rig.matrix_world.to_3x3().normalized()
    mwi = mw3.inverted()
    info = rig_info(rig)
    tgt_f = facing or info["fwd"]
    A = clip["fwd"].rotation_difference(tgt_f).to_matrix()
    Ai = A.inverted()
    s = info["hip_h"] / clip["hip_h"]
    rest = clip["rest"]
    Rs0i = {n: rest[n].to_3x3().normalized().inverted() for n in NEEDED}
    Rt0 = {b: (mw3 @ bones[b].matrix_local.to_3x3()).normalized() for b in ORDER}
    rel = {}
    for b in ORDER:
        p = bones[b].parent
        rel[b] = (p.matrix_local.inverted() @ bones[b].matrix_local).to_3x3().normalized()
    root_rest = {b: bones[b].parent.matrix_local.to_3x3().normalized() for b in ORDER}
    lt_rest_i = bones["LowerTorso"].matrix_local.to_3x3().normalized().inverted()
    hips0 = clip["frames"][0]["Hips"].translation
    hips_rest_z = rest["Hips"].translation.z

    quats = {b: [] for b in ORDER}
    locs = []
    for fr in clip["frames"]:
        Rw = {}
        for b, n in DELTA.items():
            Rw[b] = A @ fr[n].to_3x3().normalized() @ Rs0i[n] @ Ai @ Rt0[b]
        for b, (n1, n2) in DIRECT.items():
            d = (A @ (fr[n2].translation - fr[n1].translation)).normalized()
            d0 = (Rt0[b] @ Vector((0, 1, 0))).normalized()
            Rw[b] = d0.rotation_difference(d).to_matrix() @ Rt0[b]
        posed = {}
        for b in ORDER:
            Ra = mwi @ Rw[b]
            p = bones[b].parent.name
            parent_rot = posed.get(p, root_rest[b])
            basis = (parent_rot @ rel[b]).inverted() @ Ra
            posed[b] = Ra
            quats[b].append(basis.to_quaternion())
        h = fr["Hips"].translation
        delta_w = A @ Vector((h.x - hips0.x, h.y - hips0.y, h.z - hips_rest_z)) * s
        locs.append(lt_rest_i @ (mwi @ delta_w))
    # keep quaternion signs continuous so blending never takes the long way round
    for b in ORDER:
        q = quats[b]
        for i in range(1, len(q)):
            if q[i].dot(q[i - 1]) < 0:
                q[i] = -q[i]
    return quats, locs


def strike_frames(clip, min_gap=14, rel=0.8):
    """Frames where either hand or foot is furthest out in front (punch/kick contact)."""
    f = clip["fwd"]
    ext = []
    for fr in clip["frames"]:
        chest = fr["Spine2"].translation
        best = 0.0
        for n in ("LeftHand", "RightHand", "LeftToeBase", "RightToeBase"):
            v = fr[n].translation - chest
            best = max(best, v.dot(f) + 0.35 * max(v.z, 0) * (1 if "Hand" in n else 0))
        ext.append(best)
    peak = max(ext)
    base = ext[0]
    hits = []
    for i in range(1, len(ext) - 1):
        if ext[i] >= ext[i - 1] and ext[i] >= ext[i + 1] and ext[i] - base > (peak - base) * rel:
            if not hits or i - hits[-1] >= min_gap:
                hits.append(i)
    return hits


def react_frame(clip, limit=None):
    """Frame (in the first half, or the first `limit` frames) where the head is knocked back fastest."""
    fr = clip["frames"]
    best, at = 0.0, 0
    for i in range(1, max(2, min(limit or len(fr), len(fr) // 2))):
        v = (fr[i]["Head"].translation - fr[i - 1]["Head"].translation).length
        if v > best:
            best, at = v, i
    return max(0, at - 2)
