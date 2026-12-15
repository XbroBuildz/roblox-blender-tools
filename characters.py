"""
Per-character animation helpers for the swing scene (works for one or two riders).

give_ice_cream(...)  a cone in one hand; the scoop is aimed at the mouth on each bite and shrinks
liven_body(...)      legs pump slightly ahead of the swing, small natural head motion
glance(...)          head turns toward the partner during the given frame windows
"""

import math

import bpy
from mathutils import Matrix, Vector


def _upd():
    bpy.context.view_layer.update()


def _remove_curves(arm, bones, index=None):
    act = arm.animation_data.action
    for bone in bones:
        for fc in [f for f in act.fcurves if f.data_path == f'pose.bones["{bone}"].rotation_euler'
                   and (index is None or f.array_index == index)]:
            act.fcurves.remove(fc)


def _fwd_signs(arm, names):
    pb = arm.pose.bones
    out = {}
    for name in names:
        pb[name].rotation_mode = "XYZ"
        pb[name].rotation_euler = (0, 0, 0)
    _upd()
    for name in names:
        ys = []
        for sgn in (1, -1):
            pb[name].rotation_euler.x = math.radians(10) * sgn
            _upd()
            ys.append(pb[name].tail.y)
            pb[name].rotation_euler.x = 0
        out[name] = 1 if ys[0] > ys[1] else -1
    _upd()
    return out


def _cone_materials(new_mat, flavor, color):
    cone_m = bpy.data.materials.get("WaffleCone")
    if cone_m is None:
        cone_m, n, L, b = new_mat("WaffleCone")
        cw = n.new("ShaderNodeTexWave"); cw.wave_type = "BANDS"; cw.bands_direction = "DIAGONAL"
        cw.inputs["Scale"].default_value = 9
        cw2 = n.new("ShaderNodeTexWave"); cw2.wave_type = "BANDS"; cw2.bands_direction = "DIAGONAL"
        cw2.inputs["Scale"].default_value = 9
        ct = n.new("ShaderNodeTexCoord"); cmp = n.new("ShaderNodeMapping")
        cmp.inputs["Scale"].default_value = (-1, 1, 1)
        L(ct.outputs["Object"], cw.inputs["Vector"]); L(ct.outputs["Object"], cmp.inputs["Vector"])
        L(cmp.outputs[0], cw2.inputs["Vector"])
        cmx = n.new("ShaderNodeMath"); cmx.operation = "MINIMUM"
        L(cw.outputs["Fac"], cmx.inputs[0]); L(cw2.outputs["Fac"], cmx.inputs[1])
        cb = n.new("ShaderNodeBump"); cb.inputs["Strength"].default_value = 0.5
        L(cmx.outputs[0], cb.inputs["Height"]); L(cb.outputs["Normal"], b.inputs["Normal"])
        b.inputs["Base Color"].default_value = (0.75, 0.48, 0.2, 1)
    cream_m, n, L, b = new_mat(f"{flavor}Scoop")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = 0.35
    b.inputs["Subsurface Weight"].default_value = 0.4
    b.inputs["Subsurface Radius"].default_value = (0.3, 0.15, 0.15)
    b.inputs["Coat Weight"].default_value = 0.3
    return cone_m, cream_m


def give_ice_cream(arm, side, bites, frames, pivot, collection, new_mat, put,
                   flavor="Strawberry", color=(1.0, 0.62, 0.7), tag=""):
    """side: "Left" or "Right" hand. bites: frames where the scoop reaches the mouth."""
    pb = arm.pose.bones
    UA, LA, HAND = side + "UpperArm", side + "LowerArm", side + "Hand"
    _remove_curves(arm, (UA, LA))
    bpy.context.scene.frame_set(1)
    fwd = _fwd_signs(arm, (UA, LA))
    body_x = pb["LowerTorso"].head.x

    # which upper-arm axis/sign brings this arm in toward the body
    in_axis, in_sign, best_dx = 2, 1, 0.0
    for axis in (1, 2):
        for sgn in (1, -1):
            pb[UA].rotation_euler = (math.radians(60) * fwd[UA], 0, 0)
            e = pb[UA].rotation_euler
            e[axis] = math.radians(30) * sgn
            _upd()
            dx = abs(pb[UA].head.x - body_x) - abs(pb[HAND].tail.x - body_x)
            if dx > best_dx:
                in_axis, in_sign, best_dx = axis, sgn, dx
    pb[UA].rotation_euler = (0, 0, 0)

    def set_arm(up, lo, inw=0):
        e = [math.radians(up) * fwd[UA], 0.0, 0.0]
        e[in_axis] = math.radians(inw) * in_sign
        pb[UA].rotation_euler = e
        pb[LA].rotation_euler = (math.radians(lo) * fwd[LA], 0, 0)
        _upd()

    head = pb["Head"]
    mouth = head.head + (head.tail - head.head) * 0.35 + Vector((0, 0.7, 0))
    best = None
    for up in range(0, 125, 6):
        for lo in range(0, 155, 6):
            for inw in range(0, 75, 8):
                set_arm(up, lo, inw)
                d = (pb[HAND].tail - mouth).length
                if best is None or d < best[0]:
                    best = (d, up, lo, inw)
    hold = (max(best[1] - 30, 10), max(best[2] - 50, 40), best[3] * 0.35)

    # cone at the hand in the hold pose, attached to the hand bone
    set_arm(*hold)
    hand_pt = arm.matrix_world @ pb[HAND].tail
    up_dir = (pivot.matrix_world.to_3x3() @ Vector((0, 0, 1))).normalized()
    cone_m, cream_m = _cone_materials(new_mat, flavor, color)
    bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.02, radius2=0.33, depth=1.05)
    cone = put(bpy.context.object, collection)
    cone.name = f"IceCreamCone{tag}"
    cone.data.materials.append(cone_m)
    bpy.ops.object.shade_smooth()
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=0.4, location=(0, 0, 0.62))
    scoop = put(bpy.context.object, collection)
    scoop.name = f"IceCreamScoop{tag}"
    scoop.data.materials.append(cream_m)
    bpy.ops.object.shade_smooth()
    sd = scoop.modifiers.new("Melty", "DISPLACE")
    stx = bpy.data.textures.new("Melt", "CLOUDS"); stx.noise_scale = 0.25
    sd.texture = stx
    sd.strength = 0.06
    scoop.parent = cone
    scoop.location = (0, 0, 0.45)
    _upd()
    cone.parent = arm
    cone.parent_type = "BONE"
    cone.parent_bone = HAND
    _upd()
    # size the cone to the avatar: a standard R15 arm (upper + lower + hand) is ~2.5 studs
    arm_len = sum(arm.pose.bones[n].bone.length for n in (UA, LA, HAND)) * arm.matrix_world.to_scale().x
    k = max(0.45, min(1.3, arm_len / 2.5))
    cone.matrix_world = (Matrix.Translation(hand_pt + up_dir * 0.35 * k)
                         @ up_dir.to_track_quat("Z", "Y").to_matrix().to_4x4() @ Matrix.Scale(k, 4))
    _upd()
    print(f"ice cream {flavor}: cone size x{k:.2f} (arm {arm_len:.2f} studs)")

    # aim the scoop (not the hand) at the mouth
    hand_m = arm.matrix_world @ pb[HAND].matrix
    scoop_local = hand_m.inverted() @ scoop.matrix_world.translation
    face_mouth = head.head + (head.tail - head.head) * 0.32 + Vector((0, 0.95, 0))
    best = None
    for up in range(0, 130, 4):
        for lo in range(0, 160, 4):
            for inw in range(0, 80, 6):
                set_arm(up, lo, inw)
                d = ((pb[HAND].matrix @ scoop_local) - face_mouth).length
                if best is None or d < best[0]:
                    best = (d, up, lo, inw)
    bite = best[1:]
    print(f"ice cream {flavor} ({arm.name} {side} hand): scoop-to-mouth miss {best[0]:.2f}")

    def blend(a, b, t):
        return tuple(x + (y - x) * t for x, y in zip(a, b))

    def key(frame, pose):
        set_arm(*pose)
        for name in (UA, LA):
            pb[name].keyframe_insert("rotation_euler", frame=frame)

    key(1, hold)
    for f in bites:
        key(f - 16, hold)
        key(f - 11, blend(hold, bite, -0.08))
        key(f - 2, blend(hold, bite, 1.06))
        key(f + 3, bite)
        key(f + 9, blend(hold, bite, 0.97))
        key(f + 20, blend(hold, bite, -0.05))
        key(f + 26, hold)
    key(frames, hold)
    for fc in arm.animation_data.action.fcurves:
        if UA in fc.data_path or LA in fc.data_path:
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"
                kp.handle_left_type = kp.handle_right_type = "AUTO_CLAMPED"

    scoop.scale = (1, 1, 1)
    scoop.keyframe_insert("scale", frame=1)
    for k, f in enumerate(bites):
        left = 1.0 - 0.6 * (k + 1) / len(bites)
        scoop.scale = (left ** 0.5, left ** 0.5, left)
        scoop.keyframe_insert("scale", frame=f + 3)
    for fc in scoop.animation_data.action.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT"
    return cone


def liven_body(arm, lead=6, skip=()):
    """Legs pump a little ahead of the swing; small natural head motion."""
    for fc in arm.animation_data.action.fcurves:
        if any(s in fc.data_path for s in skip):
            continue
        if any(k in fc.data_path for k in ("UpperLeg", "LowerLeg", "UpperTorso", "UpperArm", "LowerArm", '"Head"')):
            for kp in fc.keyframe_points:
                kp.co.x -= lead
                kp.handle_left.x -= lead
                kp.handle_right.x -= lead
        if '"Head"' in fc.data_path and fc.array_index in (1, 2):
            nm = fc.modifiers.new("NOISE")
            nm.scale = 45
            nm.strength = 0.12
            nm.phase = 3 + fc.array_index + len(arm.name)


def glance(arm, partner, windows, degrees=32):
    """Turn the head toward the partner during each (start, end) frame window."""
    pb = arm.pose.bones
    head = pb["Head"]
    _remove_curves(arm, ("Head",), index=1)
    bpy.context.scene.frame_set(1)
    head.rotation_mode = "XYZ"
    # which yaw sign turns the face (front = +Y) toward the partner
    to_partner = (partner.matrix_world.translation - arm.matrix_world.translation).x
    face_rest = head.bone.matrix_local.inverted() @ (head.head + Vector((0, 0.7, 0)))
    sign = 1
    for sgn in (1, -1):
        head.rotation_euler[1] = math.radians(20) * sgn
        _upd()
        moved = (head.matrix @ face_rest).x - head.head.x
        if moved * to_partner > 0:
            sign = sgn
    head.rotation_euler[1] = 0

    def key(frame, deg):
        head.rotation_euler[1] = math.radians(deg) * sign
        head.keyframe_insert("rotation_euler", index=1, frame=frame)

    key(1, 0)
    for a, b in windows:
        key(a, 0)
        key(a + 10, degrees)
        key(b - 10, degrees)
        key(b, 0)
    fc = next(f for f in arm.animation_data.action.fcurves
              if f.data_path == 'pose.bones["Head"].rotation_euler' and f.array_index == 1)
    for kp in fc.keyframe_points:
        kp.interpolation = "BEZIER"
        kp.handle_left_type = kp.handle_right_type = "AUTO_CLAMPED"
    nm = fc.modifiers.new("NOISE")
    nm.scale = 40
    nm.strength = 0.06
