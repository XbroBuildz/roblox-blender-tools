"""
Auto-rig a Roblox R15 avatar exported from Studio ("Export Selection" -> .obj).

Builds an R15 armature (Root + 15 bones) from the body parts' positions and
binds every mesh to it with an Armature modifier:
  * body parts and rigid accessories -> 100% weight on one bone
  * layered clothing                 -> smooth weights from the nearest body parts

Run headless:
  blender -b -P rig_roblox_avatar.py -- <avatar.obj> <output.blend>
Or open it in Blender's Scripting tab, set OBJ_PATH / OUT_PATH below, and Run.

Works best after running studio_prep.lua in Studio, which names each
accessory Acc_<Name>__<BodyPart> or Layered_<Name>__<BodyPart>.
"""

import re
import sys

import bpy
from mathutils import Vector

OBJ_PATH = ""   # used when run from Blender's UI
OUT_PATH = ""   # optional; leave empty to just rig the open scene

# Which way the character faces after import. Studio spawns avatars facing -Z,
# which Blender's OBJ importer turns into +Y.
FACING = "+Y"

# Force an accessory onto one bone ("Head", "UpperTorso", ...) or "clothing".
# Keys are object names as imported, e.g. {"Handle2": "LowerTorso"}.
ACCESSORY_OVERRIDES = {}

# bone -> parent bone
R15_PARENTS = {
    "LowerTorso": "Root",
    "UpperTorso": "LowerTorso",
    "Head": "UpperTorso",
    "LeftUpperArm": "UpperTorso",
    "LeftLowerArm": "LeftUpperArm",
    "LeftHand": "LeftLowerArm",
    "RightUpperArm": "UpperTorso",
    "RightLowerArm": "RightUpperArm",
    "RightHand": "RightLowerArm",
    "LeftUpperLeg": "LowerTorso",
    "LeftLowerLeg": "LeftUpperLeg",
    "LeftFoot": "LeftLowerLeg",
    "RightUpperLeg": "LowerTorso",
    "RightLowerLeg": "RightUpperLeg",
    "RightFoot": "RightLowerLeg",
}
BODY_PARTS = list(R15_PARENTS)
# bones that point up from the joint (torso/head); limbs point down
UPWARD = {"LowerTorso", "UpperTorso", "Head"}

ACC_RE = re.compile(r"(Acc|Layered)_(.+?)__([A-Za-z]+)")


def world_bbox(obj):
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def merge_bbox(boxes):
    lo = Vector((min(b[0].x for b in boxes), min(b[0].y for b in boxes), min(b[0].z for b in boxes)))
    hi = Vector((max(b[1].x for b in boxes), max(b[1].y for b in boxes), max(b[1].z for b in boxes)))
    return lo, hi


def body_part_of(name):
    """Return the R15 part a mesh name refers to, or None. Longest names first."""
    if ACC_RE.search(name):
        return None
    for part in sorted(BODY_PARTS, key=len, reverse=True):
        if re.search(part + r"(?![a-z])", name):
            return part
    return None


def point_box_distance(p, box):
    lo, hi = box
    dx = max(lo.x - p.x, 0.0, p.x - hi.x)
    dy = max(lo.y - p.y, 0.0, p.y - hi.y)
    dz = max(lo.z - p.z, 0.0, p.z - hi.z)
    return (dx * dx + dy * dy + dz * dz) ** 0.5


def import_obj(path):
    before = set(bpy.data.objects)
    bpy.ops.wm.obj_import(filepath=path, use_split_objects=True, use_split_groups=True)
    return [o for o in bpy.data.objects if o not in before and o.type == "MESH"]


def build_armature(part_boxes, ground_z):
    bpy.ops.object.select_all(action="DESELECT")
    arm_data = bpy.data.armatures.new("R15_Rig")
    arm = bpy.data.objects.new("R15_Rig", arm_data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    arm.show_in_front = True
    bpy.ops.object.mode_set(mode="EDIT")

    lt_lo, lt_hi = part_boxes["LowerTorso"]
    hips = (lt_lo + lt_hi) / 2
    size = max((lt_hi - lt_lo).length, 0.1)

    root = arm_data.edit_bones.new("Root")
    root.head = Vector((hips.x, hips.y, ground_z))
    root.tail = root.head + Vector((0, size * 0.75, 0))

    bones = {"Root": root}
    for part in BODY_PARTS:  # parents appear before children in this order
        lo, hi = part_boxes[part]
        c = (lo + hi) / 2
        top, bottom = Vector((c.x, c.y, hi.z)), Vector((c.x, c.y, lo.z))
        b = arm_data.edit_bones.new(part)
        b.head, b.tail = (bottom, top) if part in UPWARD else (top, bottom)
        if (b.tail - b.head).length < 1e-4:
            b.tail = b.head + Vector((0, 0, 0.05))
        b.parent = bones[R15_PARENTS[part]]
        # chain the spine/neck so they move as one piece
        b.use_connect = part in ("UpperTorso",) and (b.head - b.parent.tail).length < 1e-3
        bones[part] = b

    bpy.ops.object.mode_set(mode="OBJECT")
    return arm


def bind_rigid(obj, arm, bone):
    obj.vertex_groups.clear()
    vg = obj.vertex_groups.new(name=bone)
    vg.add(range(len(obj.data.vertices)), 1.0, "REPLACE")
    add_armature_modifier(obj, arm)


def bind_smooth(obj, arm, part_boxes):
    """Weight each vertex to its two nearest body parts, so clothing bends at joints."""
    obj.vertex_groups.clear()
    groups = {p: obj.vertex_groups.new(name=p) for p in BODY_PARTS}
    mw = obj.matrix_world
    for v in obj.data.vertices:
        p = mw @ v.co
        dists = sorted((point_box_distance(p, box), part) for part, box in part_boxes.items())
        (d0, p0), (d1, p1) = dists[0], dists[1]
        w0, w1 = 1.0 / (d0 + 0.02) ** 4, 1.0 / (d1 + 0.02) ** 4
        total = w0 + w1
        groups[p0].add([v.index], w0 / total, "ADD")
        groups[p1].add([v.index], w1 / total, "ADD")
    add_armature_modifier(obj, arm)


def add_armature_modifier(obj, arm):
    for m in [m for m in obj.modifiers if m.type == "ARMATURE"]:
        obj.modifiers.remove(m)
    mod = obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm
    obj.parent = arm
    obj.matrix_parent_inverse = arm.matrix_world.inverted()


def classify_by_position(objs):
    """Studio's OBJ export drops part names, so sort the 15 body pieces by position.
    Torso + head run up the middle, legs sit just off-center, arms are furthest out."""
    cen = {}
    for o in objs:
        lo, hi = world_bbox(o)
        cen[o] = (lo + hi) / 2
    xs = [c.x for c in cen.values()]
    mid_x = (min(xs) + max(xs)) / 2
    by_lateral = sorted(objs, key=lambda o: abs(cen[o].x - mid_x))

    spine = sorted(by_lateral[:3], key=lambda o: cen[o].z)
    result = {"LowerTorso": [spine[0]], "UpperTorso": [spine[1]], "Head": [spine[2]]}
    right_sign = 1 if FACING == "+Y" else -1  # character's right is +X when facing +Y
    for side, sign in (("Right", right_sign), ("Left", -right_sign)):
        side_objs = [o for o in by_lateral[3:] if (cen[o].x - mid_x) * sign > 0]
        if len(side_objs) != 6:
            raise SystemExit(f"Expected 6 {side.lower()}-side limb pieces, found {len(side_objs)}")
        side_objs.sort(key=lambda o: abs(cen[o].x - mid_x))
        legs = sorted(side_objs[:3], key=lambda o: -cen[o].z)
        arms = sorted(side_objs[3:], key=lambda o: -cen[o].z)
        for suffix, o in zip(("UpperLeg", "LowerLeg", "Foot"), legs):
            result[side + suffix] = [o]
        for suffix, o in zip(("UpperArm", "LowerArm", "Hand"), arms):
            result[side + suffix] = [o]
    return result


LIMB_CHAIN = {p: p.replace("Upper", "").replace("Lower", "").replace("Hand", "Arm").replace("Foot", "Leg")
              for p in BODY_PARTS if p.startswith(("Left", "Right"))}


def bind_accessory(o, arm, part_boxes):
    """Pick weights for an accessory from where its vertices sit.
    Spans two or more limbs (coat, pants) -> clothing that bends everywhere.
    Mostly off the body (tail, wings) -> follows the part it's attached to.
    Otherwise it follows the body part holding most of it."""
    override = ACCESSORY_OVERRIDES.get(o.name)
    if override == "clothing":
        bind_smooth(o, arm, part_boxes)
        return "clothing (override)"
    if override:
        bind_rigid(o, arm, override)
        return f"follows {override} (override)"

    mw = o.matrix_world
    counts = {}
    base_counts = {}  # only vertices touching the body: where it's attached
    for v in o.data.vertices:
        p = mw @ v.co
        dist, near = min((point_box_distance(p, part_boxes[part]), part) for part in part_boxes)
        counts[near] = counts.get(near, 0) + 1
        if dist < 0.3:
            base_counts[near] = base_counts.get(near, 0) + 1
    n = max(len(o.data.vertices), 1)
    print(f"    [{o.name}] on-body {sum(base_counts.values()) / n:.0%}, by part: "
          + ", ".join(f"{p} {c / n:.0%}" for p, c in sorted(counts.items(), key=lambda kv: -kv[1])[:4]))

    # mostly hanging off the body (tail, wings, cape): stiff, follows where it's attached
    if sum(base_counts.values()) / n < 0.5:
        target = max(base_counts, key=base_counts.get) if base_counts else max(counts, key=counts.get)
        bind_rigid(o, arm, target)
        return f"follows {target} (hangs off the body)"

    chains = {}
    for part, c in counts.items():
        if part in LIMB_CHAIN:
            chains[LIMB_CHAIN[part]] = chains.get(LIMB_CHAIN[part], 0) + c
    if sum(1 for c in chains.values() if c / n >= 0.10) >= 2:
        bind_smooth(o, arm, part_boxes)
        return "clothing, bends with the whole body"

    # like in Roblox: a rigid accessory follows the one body part it sits on
    target = max(counts, key=counts.get)
    bind_rigid(o, arm, target)
    return f"follows {target}"


def rig(meshes):
    # drop the invisible root part if it was exported
    for o in list(meshes):
        if "HumanoidRootPart" in o.name:
            meshes.remove(o)
            bpy.data.objects.remove(o, do_unlink=True)

    body = {}
    others = []
    for o in meshes:
        part = body_part_of(o.name)
        if part:
            body.setdefault(part, []).append(o)
        else:
            others.append(o)

    if not body:
        # Studio export: body pieces are named after the model, accessories "Handle<N>"
        candidates = [o for o in others if not re.match(r"(Handle|Acc_|Layered_)", o.name)]
        if len(candidates) == 15:
            body = classify_by_position(candidates)
            others = [o for o in others if o not in candidates]
            for part, objs in body.items():
                objs[0].name = part

    missing = [p for p in BODY_PARTS if p not in body]
    if missing:
        names = ", ".join(sorted(o.name for o in meshes))
        raise SystemExit(
            "Could not find body parts: " + ", ".join(missing) + "\nMesh names in file: " + names
        )

    part_boxes = {p: merge_bbox([world_bbox(o) for o in objs]) for p, objs in body.items()}
    ground_z = min(world_bbox(o)[0].z for o in meshes)
    arm = build_armature(part_boxes, ground_z)

    report = []
    for part, objs in body.items():
        for o in objs:
            bind_rigid(o, arm, part)
    for o in others:
        m = ACC_RE.search(o.name)
        if m and m.group(1) == "Layered":
            bind_smooth(o, arm, part_boxes)
            how = "clothing, bends with the whole body"
        elif m and m.group(3) in R15_PARENTS:
            bind_rigid(o, arm, m.group(3))
            how = f"follows {m.group(3)}"
        else:
            how = bind_accessory(o, arm, part_boxes)
        report.append(f"  {o.name}: {how}")

    rig_col = bpy.data.collections.new("Avatar")
    bpy.context.scene.collection.children.link(rig_col)
    for o in [arm] + meshes:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        rig_col.objects.link(o)

    print(f"Rigged {sum(len(v) for v in body.values())} body meshes and {len(others)} accessories")
    print("\n".join(report))
    return arm


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    obj_path = argv[0] if argv else OBJ_PATH
    out_path = argv[1] if len(argv) > 1 else OUT_PATH
    if not obj_path:
        raise SystemExit("Give the .obj path: blender -b -P rig_roblox_avatar.py -- avatar.obj out.blend")

    if bpy.app.background:
        bpy.ops.wm.read_factory_settings(use_empty=True)
    meshes = import_obj(obj_path)
    if not meshes:
        raise SystemExit("No meshes imported from " + obj_path)
    rig(meshes)
    if out_path:
        bpy.ops.wm.save_as_mainfile(filepath=out_path)
        # keep texture links relative so the project folder can be moved
        bpy.ops.file.make_paths_relative()
        bpy.ops.wm.save_mainfile()
        print("Saved", out_path)


main()
